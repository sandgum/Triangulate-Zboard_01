// The board as a Live Update: a notification that stays at the top and on the lock screen, with a chip
// in the status bar. It's Android's counterpart of the iPhone's Live Activity (LiveActivity.swift).
package triangulate.zui.model

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Paint
import android.os.Build
import android.os.IBinder
import android.os.SystemClock
import androidx.core.app.NotificationChannelCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.core.content.edit
import androidx.core.graphics.createBitmap
import androidx.core.graphics.drawable.IconCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import triangulate.zui.R
import triangulate.zui.ZApp
import kotlin.math.roundToInt

/** The little that it says about the board. */
data class BoardGlance(
    val link: Link,
    val name: String,
    val volume: Int,
    /** What the board is set to: its input, its output, karaoke. */
    val modes: List<String>,
    /** About the music's own connection, while it isn't this phone's. */
    val music: String?,
    /** The power that it draws, averaged over the last few seconds. */
    val watts: Int = 0,
    /** It can be turned on and off from here. */
    val hasSwitch: Boolean = false,
    /** Where the user wants it: the status bar's chip, and the lock screen. */
    val chip: Boolean = true,
    val lockScreen: Boolean = true,
) {
    /** All but the power, which never quite stands still. */
    val besidesPower: BoardGlance get() = copy(watts = 0)

    /** `Lost`: just gone, and maybe back in a moment, as when it restarts. */
    enum class Link { On, Standby, Lost }

    val words: String
        get() = when (link) {
            Link.On -> music ?: "Connected"
            Link.Standby -> "Standby"
            Link.Lost -> "Looking for the board…"
        }
}

/**
 * Keeps the notification in step with the app. A service holds it, which also keeps the app running
 * in the background, where the board's messages can change it. Android starts one only while the app
 * is open.
 */
class LiveUpdate(private val app: Context, private val scope: CoroutineScope) {
    private val prefs = app.getSharedPreferences("zboard", Context.MODE_PRIVATE)
    private val manager = NotificationManagerCompat.from(app)
    /** What it should say. Null without a board of the user's. */
    private var wanted: BoardGlance? = null
    private var shown: BoardGlance? = null
    var running = false; private set
    /** Swiped away: it stays away until the app is next opened. */
    private var away = false
    /** The app is on the screen. */
    var isOpen = false; private set
    private var soon: Job? = null
    private var soonAt = 0L
    private var shownAt = 0L
    private var leaving: Job? = null

    companion object {
        const val ID = 1
        private const val CHANNEL = "board"
        private const val ASKED_KEY = "askedNotifications"
        /** How long a board may be gone before the notification goes too. */
        private const val PATIENCE = 20_000L
        /** The power alone changes what's shown only this often, since each time costs some battery. */
        private const val POWER_EVERY = 5_000L

        private val boards = intArrayOf(
            R.drawable.board_00, R.drawable.board_01, R.drawable.board_02, R.drawable.board_03, R.drawable.board_04,
            R.drawable.board_05, R.drawable.board_06, R.drawable.board_07, R.drawable.board_08, R.drawable.board_09,
            R.drawable.board_10, R.drawable.board_11, R.drawable.board_12, R.drawable.board_13, R.drawable.board_14,
            R.drawable.board_15, R.drawable.board_16, R.drawable.board_17, R.drawable.board_18, R.drawable.board_19,
            R.drawable.board_20,
        )
        private val smallBoards = intArrayOf(
            R.drawable.board_small_00, R.drawable.board_small_01, R.drawable.board_small_02, R.drawable.board_small_03,
            R.drawable.board_small_04, R.drawable.board_small_05, R.drawable.board_small_06, R.drawable.board_small_07,
            R.drawable.board_small_08, R.drawable.board_small_09, R.drawable.board_small_10, R.drawable.board_small_11,
            R.drawable.board_small_12, R.drawable.board_small_13, R.drawable.board_small_14, R.drawable.board_small_15,
            R.drawable.board_small_16, R.drawable.board_small_17, R.drawable.board_small_18, R.drawable.board_small_19,
            R.drawable.board_small_20,
        )
    }

    fun opened() {
        isOpen = true
        away = false
        show(500)
    }

    /** It comes into view as the app leaves it. */
    fun closed() {
        showNow()
        isOpen = false
    }

    fun follow(glance: BoardGlance?) {
        val was = wanted
        if (glance == was) return
        wanted = glance
        // With the app open it's hardly seen, so it waits for the wheel to rest.
        if (glance?.besidesPower != was?.besidesPower) show(if (isOpen) 1000 else 250)
        else if (!isOpen) show(maxOf(250, POWER_EVERY - (SystemClock.elapsedRealtime() - shownAt)))
    }

    /** One at a time, the soonest: a later change meanwhile is picked up when it gets there. */
    private fun show(after: Long) {
        val due = SystemClock.elapsedRealtime() + after
        if (soon != null && due >= soonAt) return
        soon?.cancel()
        soonAt = due
        soon = scope.launch {
            delay(after)
            soon = null
            showNow()
        }
    }

    private fun showNow() {
        val glance = wanted ?: return end()
        if (glance.link == BoardGlance.Link.Lost) leave() else stay()
        if (running) {
            if (glance != shown) post(glance)
        } else if (isOpen && !away && glance.link != BoardGlance.Link.Lost) {
            start(glance)
        }
    }

    private fun start(glance: BoardGlance) {
        // Android only runs this kind of service for an app that may use Bluetooth.
        if (!Permissions.granted(app, Permissions.bluetooth)) return
        if (!allowed()) return ask()
        manager.createNotificationChannel(
            NotificationChannelCompat.Builder(CHANNEL, NotificationManagerCompat.IMPORTANCE_DEFAULT)
                .setName("Connected board")
                .setDescription("Its volume and modes, while Z_UI is connected to it")
                .setSound(null, null)
                .setVibrationEnabled(false)
                .setShowBadge(false)
                .build(),
        )
        shown = glance
        shownAt = SystemClock.elapsedRealtime()
        running = try {
            ContextCompat.startForegroundService(app, Intent(app, BoardService::class.java))
            true
        } catch (_: IllegalStateException) {
            false // the app has just left the screen
        }
    }

    private fun allowed() = manager.areNotificationsEnabled() &&
        (Build.VERSION.SDK_INT < 33 || Permissions.granted(app, arrayOf(Manifest.permission.POST_NOTIFICATIONS)))

    /** Once ever. After that it's in the phone's settings. */
    private fun ask() {
        if (Build.VERSION.SDK_INT < 33 || prefs.getBoolean(ASKED_KEY, false) || Permissions.asker == null) return
        prefs.edit { putBoolean(ASKED_KEY, true) }
        Permissions.ensure(app, arrayOf(Manifest.permission.POST_NOTIFICATIONS)) { ok -> if (ok) show(0) }
    }

    @SuppressLint("MissingPermission") // looked at in `allowed`
    private fun post(glance: BoardGlance) {
        shown = glance
        shownAt = SystemClock.elapsedRealtime()
        if (allowed()) manager.notify(ID, notification())
    }

    // MARK: The board has gone

    private fun leave() {
        if (leaving != null || !running) return
        leaving = scope.launch {
            delay(PATIENCE)
            leaving = null
            end()
        }
    }

    private fun stay() {
        leaving?.cancel()
        leaving = null
    }

    private fun end() {
        stay()
        if (!running) return
        running = false
        shown = null
        app.stopService(Intent(app, BoardService::class.java))
        manager.cancel(ID)
    }

    /** The user swiped it away, or closed the app. */
    fun putAway() {
        away = true
        end()
    }

    // MARK: What it looks like

    fun notification(): Notification {
        val glance = shown ?: BoardGlance(BoardGlance.Link.Lost, "Zboard_01", 0, emptyList(), null)
        val on = glance.link == BoardGlance.Link.On
        // The 3D model turns as the volume does, as on the iPhone: 21 pictures of it.
        val step = (glance.volume / 5f).roundToInt().coerceIn(0, 20)
        val open = app.packageManager.getLaunchIntentForPackage(app.packageName)
        val swiped = Intent(app, BoardService::class.java).setAction(BoardService.AWAY)
        val builder = NotificationCompat.Builder(app, CHANNEL)
            .setSmallIcon(R.drawable.ic_board)
            .setContentTitle(if (glance.link == BoardGlance.Link.Lost) glance.name else "${glance.name} · Volume ${glance.volume}")
            .setContentText((listOf(glance.words) + if (glance.link == BoardGlance.Link.Lost) emptyList() else glance.modes).joinToString(" · "))
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setShowWhen(false)
            .setCategory(NotificationCompat.CATEGORY_STATUS)
            .setVisibility(if (glance.lockScreen) NotificationCompat.VISIBILITY_PUBLIC else NotificationCompat.VISIBILITY_SECRET)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setRequestPromotedOngoing(glance.chip)
            .setDeleteIntent(PendingIntent.getService(app, 1, swiped, PendingIntent.FLAG_IMMUTABLE))
        if (open != null) builder.setContentIntent(PendingIntent.getActivity(app, 0, open, PendingIntent.FLAG_IMMUTABLE))
        if (glance.hasSwitch && glance.link != BoardGlance.Link.Lost) {
            val switch = Intent(app, BoardService::class.java).setAction(if (on) BoardService.TURN_OFF else BoardService.TURN_ON)
            builder.addAction(0, if (on) "Turn off" else "Turn on", PendingIntent.getService(app, 2, switch, PendingIntent.FLAG_IMMUTABLE))
        }
        if (on) builder.setLargeIcon(IconCompat.createWithResource(app, boards[step]).toIcon(app))
        else builder.setLargeIcon(faded(boards[step], grey = glance.link == BoardGlance.Link.Lost))
        // The chip in the status bar shows this beside the icon.
        when (glance.link) {
            BoardGlance.Link.On -> builder.setShortCriticalText("${glance.watts} W")
            BoardGlance.Link.Standby -> builder.setShortCriticalText("Off")
            BoardGlance.Link.Lost -> builder.setShortCriticalText("…")
        }
        if (on) {
            builder.setStyle(
                NotificationCompat.ProgressStyle()
                    .setProgressSegments(listOf(NotificationCompat.ProgressStyle.Segment(100)))
                    .setProgress(glance.volume)
                    .setProgressTrackerIcon(IconCompat.createWithResource(app, smallBoards[step])),
            )
        }
        return builder.build()
    }

    /** In standby it's dim, and with no board it has no colour either. */
    private fun faded(id: Int, grey: Boolean): Bitmap? {
        val from = BitmapFactory.decodeResource(app.resources, id) ?: return null
        val to = createBitmap(from.width, from.height)
        val paint = Paint().apply {
            alpha = if (grey) 115 else 150
            if (grey) colorFilter = ColorMatrixColorFilter(ColorMatrix().apply { setSaturation(0f) })
        }
        Canvas(to).drawBitmap(from, 0f, 0f, paint)
        return to
    }
}

/** Holds the notification while the board is connected. */
class BoardService : Service() {
    private val live get() = (application as ZApp).store.liveUpdate

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == AWAY) {
            live.putAway()
            stopSelf()
            return START_NOT_STICKY
        }
        // The notification's button.
        if (intent?.action == TURN_ON || intent?.action == TURN_OFF) {
            (application as ZApp).store.setPower(intent.action == TURN_ON)
            if (!live.running) stopSelf()
            return START_NOT_STICKY
        }
        try {
            ServiceCompat.startForeground(
                this, LiveUpdate.ID, live.notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE,
            )
        } catch (_: RuntimeException) {
            stopSelf() // Bluetooth's permission was just taken away
        }
        return START_NOT_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    /** The app was closed from the list of recent ones, so nothing would keep this up to date. */
    override fun onTaskRemoved(rootIntent: Intent?) = live.putAway()

    companion object {
        const val AWAY = "triangulate.zui.AWAY"
        const val TURN_ON = "triangulate.zui.TURN_ON"
        const val TURN_OFF = "triangulate.zui.TURN_OFF"
    }
}
