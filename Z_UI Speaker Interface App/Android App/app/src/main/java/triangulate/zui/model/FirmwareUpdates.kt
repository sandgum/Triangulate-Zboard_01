// Keeps the board's firmware up to date (FirmwareUpdates.swift). Each time the app opens it looks
// for a newer release on the project's GitHub page, downloads it, and installs it over Bluetooth
// (BLE_PROTOCOL.md §10). Releases are signed, and the board checks the signature itself, so nobody
// has to hold its buttons; older firmware still asks for them. Music isn't cut off: an update waits
// until it stops, or until it's told not to.
package triangulate.zui.model

import android.content.Context
import android.net.Uri
import android.os.SystemClock
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.edit
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import triangulate.zui.design.LaunchOptions
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.Base64

/** Three numbers, as in "0.6.0". Anything after them is ignored. */
data class FirmwareVersion(val major: Int, val minor: Int, val patch: Int) : Comparable<FirmwareVersion> {
    override fun toString() = "$major.$minor.$patch"

    override fun compareTo(other: FirmwareVersion) =
        compareValuesBy(this, other, { it.major }, { it.minor }, { it.patch })

    companion object {
        fun of(text: String): FirmwareVersion? {
            val n = text.takeWhile { it in '0'..'9' || it == '.' }.split(".").filter { it.isNotEmpty() }.map { it.toIntOrNull() }
            if (n.size != 3) return null
            return FirmwareVersion(n[0] ?: return null, n[1] ?: return null, n[2] ?: return null)
        }
    }
}

/** A release on GitHub: what it says about itself, and where its image is. */
class FirmwareRelease(
    val tag: String,
    val notes: String,
    val size: Int,
    val sha256: String,
    val signature: ByteArray,
    val image: String,
) {
    val version: FirmwareVersion? = FirmwareVersion.of(tag.removePrefix(TAG))

    fun matches(bytes: ByteArray): Boolean = bytes.size == size &&
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) } == sha256.lowercase()

    fun json(): String = JSONObject()
        .put("tag", tag).put("notes", notes).put("size", size).put("sha256", sha256)
        .put("signature", Base64.getEncoder().encodeToString(signature)).put("image", image).toString()

    companion object {
        const val TAG = "firmware-"

        fun of(json: String): FirmwareRelease {
            val o = JSONObject(json)
            return FirmwareRelease(
                o.getString("tag"), o.getString("notes"), o.getInt("size"), o.getString("sha256"),
                Base64.getDecoder().decode(o.getString("signature")), o.getString("image"),
            )
        }
    }
}

class FirmwareUpdates(private val context: Context, private val scope: CoroutineScope) {
    sealed interface Phase {
        /** Nothing to say: no newer release, or none looked for yet. */
        data object Idle : Phase
        /** Newer firmware is here, and installs when the user says so. */
        data object Ready : Phase
        /** Newer firmware is here, and installs once nothing is playing. */
        data object WaitingForMusic : Phase
        /** Newer firmware is here, but this board only takes it with its buttons held. */
        data object NeedsButtons : Phase
        /** How much of the image has gone over, 0…1. */
        data class Installing(val share: Double) : Phase
        /** The board has it all, and is starting it. */
        data object Restarting : Phase
        data object Installed : Phase
        data class Failed(val why: String) : Phase

        val isBusy: Boolean get() = this is Installing || this == Restarting
    }

    /** What to say about the phase: a title, a line under it, and what can be done. */
    data class Words(val title: String, val detail: String, val action: String?)

    /** The board, as far as an update cares. */
    data class Board(
        val id: String,
        val firmware: String,
        /** It takes signed releases without its buttons. */
        val takesReleases: Boolean,
        /** It's playing, or could be: an update would cut the sound off. */
        val playing: Boolean,
    )

    private val prefs = context.getSharedPreferences("zboard", Context.MODE_PRIVATE)

    var phase by mutableStateOf<Phase>(Phase.Idle); private set
    /** The newest release on GitHub. */
    private var release by mutableStateOf<FirmwareRelease?>(null)
    var isChecking by mutableStateOf(false); private set
    /** What the last look on GitHub came to, for someone who asked. */
    var checkNote by mutableStateOf(""); private set
    private var auto by mutableStateOf(prefs.getBoolean(AUTOMATIC_KEY, true))
    /** Installs new firmware by itself; off, it only says there is some. */
    var automatic: Boolean
        get() = auto
        set(on) {
            auto = on
            prefs.edit { putBoolean(AUTOMATIC_KEY, on) }
            consider(0.0)
        }

    /** Null while none is connected. */
    private var board by mutableStateOf<Board?>(null)
    /**
     * Starts sending an image: the bytes, their release's signature if it can be used, and
     * whether this board takes the faster transfer.
     */
    var send: ((ByteArray, ByteArray?, Boolean) -> Unit)? = null
    /**
     * The app also runs in the background, for its notification. An update only starts with it open,
     * where the user sees why the board restarts.
     */
    var isOpen: () -> Boolean = { true }

    private var checked: Long? = null
    private var considering: Job? = null
    private var restart: Job? = null
    /** The version the board should come back with; null for a file whose version isn't known. */
    private var expected by mutableStateOf<FirmwareVersion?>(null)
    /** How often each release has failed. After two it isn't tried again by itself until the app is next opened. */
    private val failures = mutableMapOf<String, Int>()
    /** One download at a time: asked for again meanwhile, it's there when this one is done. */
    private val downloading = Mutex()

    private val folder = File(context.cacheDir, "Firmware")

    init {
        release = runCatching { FirmwareRelease.of(File(folder, KEPT_NAME).readText()) }.getOrNull()
        LaunchOptions.update?.let { stage(it) }
    }

    /** Newer firmware is on offer for the board that's connected. */
    private val isOffer: Boolean
        get() = phase == Phase.Ready || phase == Phase.WaitingForMusic || phase == Phase.NeedsButtons

    /** The version to install, if it's newer than the board's. */
    val newer: FirmwareVersion?
        get() {
            val new = release?.version ?: return null
            val now = FirmwareVersion.of(board?.firmware ?: return null) ?: return null
            return if (new > now) new else null
        }

    /** Shows one of the phases, for screenshots. */
    private fun stage(name: String) {
        release = FirmwareRelease("firmware-0.6.0", "Chimes have a volume of their own.", 0, "", ByteArray(0), PAGE)
        expected = release?.version
        checked = SystemClock.elapsedRealtime()
        phase = when (name) {
            "ready" -> Phase.Ready
            "music" -> Phase.WaitingForMusic
            "buttons" -> Phase.NeedsButtons
            "installing" -> Phase.Installing(0.43)
            "restarting" -> Phase.Restarting
            "installed" -> Phase.Installed
            "failed" -> Phase.Failed("The transfer was interrupted.")
            else -> Phase.Idle
        }
    }

    // MARK: What to say

    /** The phase in words, for the banner and the board sheet. Null when there's nothing to say. */
    val words: Words?
        get() {
            val name = expected?.let { "to $it" } ?: "the firmware"
            val new = "Firmware ${release?.version ?: ""}"
            return when (val p = phase) {
                Phase.Idle -> null
                Phase.Ready -> Words(new, firstNote ?: "Ready to install", "Install")
                Phase.WaitingForMusic -> Words(new, "Installs once nothing is playing", "Now")
                Phase.NeedsButtons -> Words(new, "Hold both buttons on the board for 3 seconds, then install", "Install")
                is Phase.Installing -> Words("Updating $name", "${(p.share * 100).toInt()}% · keep Z_UI open", null)
                Phase.Restarting -> Words("Updating $name", "The board is restarting", null)
                Phase.Installed -> Words("Updated" + (expected?.let { " to $it" } ?: ""), firstNote ?: "The board is back", null)
                is Phase.Failed -> Words("Update stopped", p.why, if (newer == null) null else "Try again")
            }
        }

    /** The first line of the release's notes, without Markdown's marks. */
    private val firstNote: String?
        get() {
            if (expected != null && expected != release?.version) return null
            return release?.notes?.lineSequence()
                ?.map { it.trimStart('#', '*', '-', ' ').replace("**", "").trim() }
                ?.firstOrNull { it.isNotEmpty() }
        }

    // MARK: GitHub

    /** The app was opened: looks for a release, at most once an hour. */
    fun appOpened() {
        failures.clear()
        val last = checked
        if (last == null || SystemClock.elapsedRealtime() - last > 3_600_000) check() else consider(1.5)
    }

    fun check() {
        if (isChecking) return
        isChecking = true
        checkNote = "Checking for updates…"
        scope.launch {
            try {
                val found = newest()
                checked = SystemClock.elapsedRealtime()
                // One that's been taken down since is forgotten, so it's never installed.
                release = found
                withContext(Dispatchers.IO) {
                    runCatching { if (found == null) folder.deleteRecursively() else keep(KEPT_NAME, found.json().toByteArray()) }
                }
                checkNote = newer?.let { "Firmware $it is available" } ?: "The firmware is up to date"
                // Fetched ahead, for a board last seen with older firmware.
                val last = FirmwareVersion.of(board?.firmware ?: prefs.getString(LAST_KEY, null) ?: "")
                val new = release?.version
                if (new != null && last != null && new > last) imageOrNull()
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                checkNote = "Couldn't reach GitHub"
            } finally {
                isChecking = false
            }
            consider(0.0)
        }
    }

    /** The highest-numbered firmware release that has both its files. */
    private suspend fun newest(): FirmwareRelease? {
        val listed = JSONArray(String(fetch(PAGE, 4_000_000), Charsets.UTF_8))
        val ranked = (0 until listed.length()).map { listed.getJSONObject(it) }
            .filter { !it.optBoolean("draft") && !it.optBoolean("prerelease") && it.getString("tag_name").startsWith(FirmwareRelease.TAG) }
            .mapNotNull { r -> FirmwareVersion.of(r.getString("tag_name").removePrefix(FirmwareRelease.TAG))?.let { it to r } }
            .sortedByDescending { it.first }
        for ((version, r) in ranked) {
            val assets = r.getJSONArray("assets")
            fun asset(name: String): String? = (0 until assets.length()).map { assets.getJSONObject(it) }
                .firstOrNull { it.getString("name") == name }?.getString("browser_download_url")
            val image = asset(IMAGE_NAME) ?: continue
            val f = JSONObject(String(fetch(asset(FACTS_NAME) ?: continue, 10_000), Charsets.UTF_8))
            val signature = Base64.getDecoder().decode(f.getString("signature"))
            val size = f.getInt("size")
            if (FirmwareVersion.of(f.getString("version")) != version || size !in SIZES || signature.size != 64) continue
            val notes = if (r.isNull("body")) "" else r.optString("body").trim()
            return FirmwareRelease(r.getString("tag_name"), notes, size, f.getString("sha256"), signature, image)
        }
        return null
    }

    /** A plain request: no name or address of the user's goes out, and nothing is kept from it. */
    private suspend fun fetch(url: String, limit: Int): ByteArray = withContext(Dispatchers.IO) {
        if (!url.startsWith("https://")) throw IOException("Not a secure address")
        val c = URL(url).openConnection() as HttpURLConnection
        try {
            c.connectTimeout = 20_000
            c.readTimeout = 20_000
            c.useCaches = false
            c.setRequestProperty("User-Agent", "Z_UI")
            c.setRequestProperty("Accept-Language", "en")
            if (c.responseCode != 200) throw IOException("The server answered ${c.responseCode}")
            c.inputStream.use { it.readUpTo(limit) } ?: throw IOException("More than was expected")
        } finally {
            c.disconnect()
        }
    }

    /** The release's image, whole and as described: kept from before, or downloaded now. */
    private suspend fun image(): ByteArray = downloading.withLock {
        val r = release ?: throw IOException("No release")
        val kept = withContext(Dispatchers.IO) {
            runCatching { File(folder, IMAGE_NAME).readBytes() }.getOrNull()?.takeIf { r.matches(it) }
        }
        if (kept != null) return@withLock kept
        val bytes = fetch(r.image, SIZES.last)
        withContext(Dispatchers.IO) {
            if (!r.matches(bytes)) throw IOException("Not the image it was said to be")
            runCatching { keep(IMAGE_NAME, bytes) }
        }
        bytes
    }

    private suspend fun imageOrNull(): ByteArray? = try {
        image()
    } catch (e: CancellationException) {
        throw e
    } catch (_: Exception) {
        null
    }

    /** Puts a file in the cache, whole or not at all. */
    private fun keep(name: String, bytes: ByteArray) {
        folder.mkdirs()
        val part = File(folder, "$name.part")
        part.writeBytes(bytes)
        if (!part.renameTo(File(folder, name))) part.delete()
    }

    // MARK: The board

    /** The board connected, went away, or changed something an update cares about. */
    fun boardIs(now: Board?) {
        if (now == board) return
        val before = board
        board = now
        if (now != null && FirmwareVersion.of(now.firmware) != null) {
            prefs.edit { putString(LAST_KEY, now.firmware) }
            if (phase == Phase.Restarting) return cameBack(now.firmware)
        }
        if (now == null) {
            // An update under way says for itself how it went.
            considering?.cancel()
            if (isOffer) settle(Phase.Idle)
        } else {
            // A moment for the rest of the board's state to arrive, and longer after the music
            // stops, in case it's only between two tracks.
            consider(if (before?.playing == true) 5.0 else 1.5)
        }
    }

    /** Decides what to do about newer firmware, a little later, if nothing changes meanwhile. */
    private fun consider(seconds: Double) {
        considering?.cancel()
        considering = scope.launch {
            if (seconds > 0) delay((seconds * 1000).toLong())
            val b = board ?: return@launch
            if (phase.isBusy || !isOpen()) return@launch
            val r = release
            if (r == null || newer == null) {
                if (isOffer) settle(Phase.Idle)
                return@launch
            }
            if ((failures[r.tag] ?: 0) >= 2) return@launch
            // Downloaded first, so that whatever the app says next can happen at once.
            if (imageOrNull() == null || phase.isBusy || !isOpen()) return@launch
            when {
                !b.takesReleases -> settle(Phase.NeedsButtons)
                !automatic -> settle(Phase.Ready)
                b.playing -> settle(Phase.WaitingForMusic)
                else -> install()
            }
        }
    }

    /** Installs the release now. Without signed releases, the board's buttons must be held first. */
    fun install() {
        val b = board ?: return
        val r = release ?: return
        if (phase.isBusy || newer == null) return
        considering?.cancel()
        expected = r.version
        settle(Phase.Installing(0.0))
        scope.launch {
            val bytes = imageOrNull()
            if (bytes == null || board?.id != b.id) return@launch fail("The update couldn't be downloaded.")
            send?.invoke(bytes, if (b.takesReleases) r.signature else null, isFast(b.firmware))
        }
    }

    /** Installs an image the user chose, with the board's buttons held. */
    fun install(file: Uri) {
        val b = board ?: return
        if (phase.isBusy) return
        considering?.cancel()
        expected = null
        settle(Phase.Installing(0.0))
        scope.launch {
            val bytes = withContext(Dispatchers.IO) {
                runCatching { context.contentResolver.openInputStream(file)?.use { it.readUpTo(SIZES.last) } }.getOrNull()
            }
            if (bytes == null || bytes.size !in SIZES || bytes[0] != 0xe9.toByte() || board?.id != b.id) {
                return@launch fail("That isn't a firmware image. Choose zboard_01.bin.")
            }
            send?.invoke(bytes, null, isFast(b.firmware))
        }
    }

    /** From 0.4.0 the board takes most of the image without answering each piece. */
    private fun isFast(firmware: String): Boolean =
        FirmwareVersion.of(firmware)?.let { it >= FirmwareVersion(0, 4, 0) } ?: false

    // MARK: Progress

    fun sent(share: Double) {
        if (phase is Phase.Installing) phase = Phase.Installing(share.coerceIn(0.0, 1.0))
    }

    /** The board has checked the image and restarts into it. */
    fun accepted() {
        settle(Phase.Restarting)
        restart?.cancel()
        restart = scope.launch {
            delay(60_000)
            if (phase == Phase.Restarting) fail("The board hasn't come back yet. Check its power.")
        }
    }

    private fun cameBack(firmware: String) {
        restart?.cancel()
        val e = expected
        if (e != null && FirmwareVersion.of(firmware) != e) {
            fail("The board went back to $firmware: the new firmware didn't start.")
        } else {
            settle(Phase.Installed)
        }
    }

    fun fail(why: String) {
        release?.let { if (newer != null || expected != null) failures[it.tag] = (failures[it.tag] ?: 0) + 1 }
        settle(Phase.Failed(why))
        restart?.cancel()
    }

    /** The user has seen it. */
    fun dismiss() {
        if (phase == Phase.Installed || phase is Phase.Failed) settle(Phase.Idle)
    }

    private fun settle(now: Phase) {
        if (now != phase) phase = now
    }

    private companion object {
        const val PAGE = "https://api.github.com/repos/sandgum/Triangulate-Zboard_01/releases?per_page=10"
        const val IMAGE_NAME = "zboard_01.bin"
        const val FACTS_NAME = "zboard_01.json"
        const val KEPT_NAME = "release.json"
        const val AUTOMATIC_KEY = "firmwareAutomatic"
        const val LAST_KEY = "lastFirmware"
        val SIZES = 256..0x7f0000

        /** All of it, or null if there is more than `limit`. */
        fun InputStream.readUpTo(limit: Int): ByteArray? {
            val out = ByteArrayOutputStream()
            val chunk = ByteArray(16_384)
            while (true) {
                val n = read(chunk)
                if (n < 0) return out.toByteArray()
                if (out.size() + n > limit) return null
                out.write(chunk, 0, n)
            }
        }
    }
}
