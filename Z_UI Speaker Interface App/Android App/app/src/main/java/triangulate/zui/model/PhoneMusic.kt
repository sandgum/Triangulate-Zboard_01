// What the phone is playing, read and controlled straight from the phone (PhoneMusic.swift).
package triangulate.zui.model

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.service.notification.NotificationListenerService
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.core.app.NotificationManagerCompat
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.math.abs

/**
 * Lets the app see other apps' media sessions. Android hands an app every player's session
 * only while the user allows it notification access; the service itself does nothing.
 */
class MediaListener : NotificationListenerService()

/**
 * The phone's playing track, artwork and position, and its play, pause and skip controls.
 *
 * Unlike iOS, where only the Music app can be read, Android shows the app whichever player
 * holds the top media session (Spotify, YouTube Music, a podcast app), once the user allows
 * notification access. A board still passes on the track it hears over Bluetooth (AVRCP).
 */
class PhoneMusic(private val context: Context) {
    enum class Access { Unknown, Denied, Authorized }

    var nowPlaying by mutableStateOf(NowPlaying()); private set
    var artwork by mutableStateOf<ImageBitmap?>(null); private set
    /** Whether the app may see the phone's players at all. */
    var access by mutableStateOf(Access.Unknown); private set

    private val main = Handler(Looper.getMainLooper())
    private val scope = MainScope()
    private val sessions = context.getSystemService(MediaSessionManager::class.java)
    private val listener = ComponentName(context, MediaListener::class.java)
    private var controller: MediaController? = null
    private var following = false
    private var ticker: Job? = null
    private var artworkFor: String? = null
    private var soughtAt = 0L

    private val sessionsChanged = MediaSessionManager.OnActiveSessionsChangedListener { list ->
        pick(list.orEmpty())
    }

    private val controllerCallback = object : MediaController.Callback() {
        override fun onMetadataChanged(metadata: MediaMetadata?) = refresh()
        override fun onPlaybackStateChanged(state: PlaybackState?) = refresh()
        override fun onSessionDestroyed() {
            controller?.unregisterCallback(this)
            controller = null
            pick(activeSessions())
        }
    }

    /** Checks for access, then follows the phone's players from here on. Call on every resume. */
    fun start() {
        val allowed = NotificationManagerCompat.getEnabledListenerPackages(context).contains(context.packageName)
        access = if (allowed) Access.Authorized else Access.Denied
        if (allowed) follow() else unfollow()
    }

    /** Opens the system page where the user allows the app to see what's playing. */
    fun openAccessSettings() {
        val intent = Intent(Settings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS)
            .putExtra(Settings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, listener.flattenToString())
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            context.startActivity(intent)
        } catch (_: Exception) {
            context.startActivity(
                Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            )
        }
    }

    // MARK: Controls

    fun togglePlay() {
        val c = controller ?: return
        if (c.playbackState?.state == PlaybackState.STATE_PLAYING) {
            c.transportControls.pause()
            nowPlaying = nowPlaying.copy(isPlaying = false)
        } else {
            c.transportControls.play()
            nowPlaying = nowPlaying.copy(isPlaying = true)
        }
    }

    fun next() {
        controller?.transportControls?.skipToNext()
    }

    /** iPod rule: past the first 3 seconds, back to the start of the track; otherwise the one before. */
    fun previous() {
        val c = controller ?: return
        if (position(c) > 3) {
            c.transportControls.seekTo(0)
            nowPlaying = nowPlaying.copy(position = 0.0)
        } else {
            c.transportControls.skipToPrevious()
        }
    }

    /** Jumps to `t` seconds into the track. Scrubbing sends one of these when the wheel rests. */
    fun seek(t: Double) {
        val c = controller ?: return
        if (c.metadata == null) return
        nowPlaying = nowPlaying.copy(position = t)
        soughtAt = SystemClock.elapsedRealtime()
        c.transportControls.seekTo((t * 1000).toLong())
    }

    /** Just scrubbed: the player may not have caught up, so its clock isn't the truth yet. */
    private val justSought: Boolean get() = SystemClock.elapsedRealtime() - soughtAt < 1000

    // MARK: Following the players

    private fun activeSessions(): List<MediaController> = try {
        sessions?.getActiveSessions(listener).orEmpty()
    } catch (_: SecurityException) {
        emptyList()
    }

    private fun follow() {
        if (following) return pick(activeSessions())
        try {
            sessions?.addOnActiveSessionsChangedListener(sessionsChanged, listener, main)
        } catch (_: SecurityException) {
            access = Access.Denied
            return
        }
        following = true
        pick(activeSessions())
        // The position, once a second while playing.
        ticker = scope.launch {
            while (isActive) {
                delay(1000)
                tick()
            }
        }
    }

    private fun unfollow() {
        if (!following) return
        following = false
        sessions?.removeOnActiveSessionsChangedListener(sessionsChanged)
        ticker?.cancel()
        controller?.unregisterCallback(controllerCallback)
        controller = null
        refresh()
    }

    /** The session to show: one that's playing, else the system's top one. */
    private fun pick(list: List<MediaController>) {
        val best = list.firstOrNull { it.playbackState?.state == PlaybackState.STATE_PLAYING } ?: list.firstOrNull()
        if (best?.sessionToken != controller?.sessionToken) {
            controller?.unregisterCallback(controllerCallback)
            controller = best
            best?.registerCallback(controllerCallback, main)
        }
        refresh()
    }

    private fun refresh() {
        val c = controller
        val meta = c?.metadata
        var np = NowPlaying()
        if (c != null && meta != null) {
            np = np.copy(
                title = meta.getString(MediaMetadata.METADATA_KEY_TITLE).orEmpty(),
                artist = (meta.getString(MediaMetadata.METADATA_KEY_ARTIST)
                    ?: meta.getString(MediaMetadata.METADATA_KEY_ALBUM_ARTIST)).orEmpty(),
                album = meta.getString(MediaMetadata.METADATA_KEY_ALBUM).orEmpty(),
                duration = maxOf(0L, meta.getLong(MediaMetadata.METADATA_KEY_DURATION)) / 1000.0,
                position = if (justSought) nowPlaying.position else position(c),
            )
        }
        np = np.copy(isPlaying = c?.playbackState?.state == PlaybackState.STATE_PLAYING)
        if (np != nowPlaying) nowPlaying = np

        val id = if (c != null && meta != null) listOf(c.packageName, np.title, np.artist, np.album).joinToString("|") else null
        if (id != artworkFor) {
            artworkFor = id
            val bmp: Bitmap? = meta?.let {
                it.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART)
                    ?: it.getBitmap(MediaMetadata.METADATA_KEY_ART)
                    ?: it.getBitmap(MediaMetadata.METADATA_KEY_DISPLAY_ICON)
            }
            artwork = bmp?.asImageBitmap()
        }
    }

    private fun tick() {
        val c = controller ?: return
        if (!nowPlaying.isPlaying || justSought) return
        val t = position(c)
        if (abs(t - nowPlaying.position) >= 0.5) nowPlaying = nowPlaying.copy(position = t)
    }

    /** Where the session's track is now: its last report, run on at its speed while playing. */
    private fun position(c: MediaController): Double {
        val s = c.playbackState ?: return 0.0
        var ms = s.position.toDouble()
        if (s.state == PlaybackState.STATE_PLAYING && s.lastPositionUpdateTime > 0) {
            ms += (SystemClock.elapsedRealtime() - s.lastPositionUpdateTime) * s.playbackSpeed
        }
        val dur = c.metadata?.getLong(MediaMetadata.METADATA_KEY_DURATION) ?: 0L
        if (dur > 0) ms = minOf(ms, dur.toDouble())
        return maxOf(0.0, ms / 1000)
    }
}
