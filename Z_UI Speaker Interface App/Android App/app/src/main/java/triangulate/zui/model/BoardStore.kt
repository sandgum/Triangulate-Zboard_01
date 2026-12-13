// The single source of truth the views read from (BoardStore.swift). Changes show at once
// (optimistic) and are sent to the board, throttled while the wheel spins.
package triangulate.zui.model

import android.content.Context
import android.graphics.BitmapFactory
import android.os.SystemClock
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.core.content.edit
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import triangulate.zui.R
import triangulate.zui.design.LaunchOptions
import triangulate.zui.link.BleBoardLink
import triangulate.zui.link.BoardLink
import triangulate.zui.link.DemoBoardLink
import triangulate.zui.link.DiscoveredBoard
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor

enum class LinkStatus { Demo, Connecting, Connected, Offline }

/** What a turn of the wheel did: the haptic for it depends on this. */
enum class WheelResult {
    Moved, MovedToEnd, Blocked, Ignored;

    val moved: Boolean get() = this == Moved || this == MovedToEnd
}

class BoardStore(context: Context, startInDemo: Boolean = true) {
    private val app = context.applicationContext
    private val scope = MainScope()

    var state by mutableStateOf(BoardState())
    /** The board's track position and power draw, as they stream in. */
    val live = LiveReading()
    var status by mutableStateOf(LinkStatus.Demo); private set
    var discovered by mutableStateOf(listOf<DiscoveredBoard>()); private set
    var isScanning by mutableStateOf(false); private set
    var bluetoothNote by mutableStateOf<String?>(null); private set
    var connectedID by mutableStateOf<String?>(null); private set
    /** The phone's media: the track shown and controlled when no board is connected. */
    val phone = PhoneMusic(app)

    private val ble = BleBoardLink(app)
    var updating by mutableStateOf(false); private set
    var updateNote by mutableStateOf(""); private set

    fun installFirmware(uri: android.net.Uri) {
        if (isDemo || updating) return
        val id = connectedID
        updating = true
        updateNote = "Reading firmware…"
        scope.launch {
            val bytes = withContext(Dispatchers.IO) {
                runCatching {
                    app.contentResolver.openInputStream(uri)?.use { input ->
                        val out = java.io.ByteArrayOutputStream()
                        val chunk = ByteArray(16384)
                        while (true) {
                            val n = input.read(chunk)
                            if (n < 0) break
                            require(out.size() + n <= 0x7f0000)
                            out.write(chunk, 0, n)
                        }
                        out.toByteArray()
                    }
                }.getOrNull()
            }
            if (isDemo || id != connectedID || bytes == null || bytes.size < 256 || bytes[0] != 0xe9.toByte()) {
                updateNote = "Check the connection and select zboard_01.bin."
                updating = false
            } else ble.update(bytes)
        }
    }
    private var demo: DemoBoardLink? = null
    private val throttles = mutableMapOf<String, Job>()
    private val lastLocalEdit = mutableMapOf<String, Long>()
    /**
     * While scrubbing: where the wheel has taken the track. Shown at once, and sent as one
     * seek when the wheel comes to rest (`commitScrub`), so the player isn't asked to jump on
     * every click. Belongs to the track it was started on.
     */
    var scrubTarget by mutableStateOf<Double?>(null); private set
    private var scrubTitle = ""
    private val prefs = app.getSharedPreferences("zboard", Context.MODE_PRIVATE)
    private val demoArt: ImageBitmap? by lazy {
        BitmapFactory.decodeResource(app.resources, R.drawable.demo_art)?.asImageBitmap()
    }

    private companion object {
        const val LAST_BOARD_KEY = "lastBoardID"
    }

    init {
        ble.onPatch = { receive(it) }
        ble.onUpdate = { note, active -> updateNote = note; updating = active }
        ble.onDiscover = { found(it) }
        ble.onEvent = { handle(it) }
        if (startInDemo) startDemo()
        reconnectSaved()
    }

    /** The board used last time, if there is one: waits for it to come in range. */
    fun reconnectSaved() {
        val saved = prefs.getString(LAST_BOARD_KEY, null) ?: return
        if (status == LinkStatus.Connected) return
        Permissions.ensure(app, Permissions.bluetooth) { ok ->
            if (!ok) {
                bluetoothNote = "Bluetooth permission is off in Settings"
                return@ensure
            }
            status = LinkStatus.Connecting
            ble.connect(saved, auto = true)
        }
    }

    private val active: BoardLink? get() = if (status == LinkStatus.Connected) ble else demo

    /** No real board: the demo's made-up values, and a made-up room for calibration. */
    val isDemo: Boolean get() = status != LinkStatus.Connected

    /** Room calibration's commands go out as they are, in order, never throttled. */
    fun send(command: BoardCommand) {
        active?.send(command)
    }

    /** Room correction in use, or bypassed. */
    fun setCalibration(on: Boolean) {
        if (!state.calStored) return
        state = state.copy(calOn = on)
        active?.send(BoardCommand.CalOn(on))
    }

    fun removeCalibration() {
        state = state.copy(calStored = false, calOn = false)
        active?.send(BoardCommand.CalClear)
    }

    // MARK: Connection

    fun startDemo() {
        ble.disconnect()
        connectedID = null
        demo?.stop()
        state = state.copy(custom = emptyList())
        val d = DemoBoardLink(state, scope)
        d.onPatch = { receive(it, fromDemo = true) }
        demo = d
        status = LinkStatus.Demo
        d.start()
    }

    fun scan() {
        discovered = emptyList()
        Permissions.ensure(app, Permissions.bluetooth) { ok ->
            if (ok) ble.startScan() else bluetoothNote = "Bluetooth permission is off in Settings"
        }
    }

    fun stopScan() = ble.stopScan()

    fun connect(board: DiscoveredBoard) {
        status = LinkStatus.Connecting
        ble.connect(board.id)
    }

    fun disconnect() {
        prefs.edit { remove(LAST_BOARD_KEY) }
        startDemo()
    }

    private fun found(board: DiscoveredBoard) {
        val i = discovered.indexOfFirst { it.id == board.id }
        discovered = if (i >= 0) discovered.toMutableList().also { it[i] = board } else discovered + board
    }

    private fun handle(event: BleBoardLink.Event) {
        when (event) {
            is BleBoardLink.Event.Unavailable -> {
                bluetoothNote = event.why
                isScanning = false
                if (status == LinkStatus.Connecting) status = if (demo != null) LinkStatus.Demo else LinkStatus.Offline
            }
            BleBoardLink.Event.Ready -> bluetoothNote = null
            is BleBoardLink.Event.Scanning -> isScanning = event.on
            is BleBoardLink.Event.Connected -> {
                demo?.stop()
                demo = null
                connectedID = event.id
                // Custom controls are the firmware's: this board's come with its sync reply.
                state = state.copy(name = event.name, custom = emptyList())
                status = LinkStatus.Connected
                prefs.edit { putString(LAST_BOARD_KEY, event.id) }
            }
            BleBoardLink.Event.Disconnected -> {
                if (status == LinkStatus.Connected || status == LinkStatus.Connecting) status = LinkStatus.Offline
            }
            BleBoardLink.Event.Failed -> status = if (demo != null) LinkStatus.Demo else LinkStatus.Offline
        }
    }

    private fun receive(patch: BoardPatch, fromDemo: Boolean = false) {
        if (fromDemo && status == LinkStatus.Connected) return
        val p = patch.copy()
        // Don't let an echo of an older value fight the finger on the wheel.
        if (recentlyEdited("vol")) p.vol = null
        if (recentlyEdited("eq")) p.eq = null
        if (recentlyEdited("led")) p.led = null
        if (recentlyEdited("pos")) p.pos = null
        if (recentlyEdited("karaoke")) p.karaoke = null
        p.ctl = p.ctl?.map { c -> if (recentlyEdited(controlKey(c.id))) c.copy(value = null) else c }
        // The readings that stream in go to `live`, and only when they change. The rest goes
        // to `state` only if it changes it: every screen reads `state`, and redraws when it's set.
        p.pos?.let {
            if (live.position != it) live.position = it
            p.pos = null
        }
        p.v?.let {
            if (live.volts != it) live.volts = it
            p.v = null
        }
        p.i?.let {
            if (live.amps != it) live.amps = it
            p.i = null
        }
        val next = state.apply(p)
        if (next != state) state = next
    }

    private fun now() = SystemClock.elapsedRealtime()

    private fun recentlyEdited(key: String): Boolean {
        val t = lastLocalEdit[key] ?: return false
        return now() - t < 500
    }

    /** Sends at once, then at most every 60 ms with the latest value. */
    private fun throttled(key: String, make: () -> BoardCommand) {
        lastLocalEdit[key] = now()
        if (throttles[key] != null) return
        active?.send(make())
        throttles[key] = scope.launch {
            delay(60)
            throttles.remove(key)
            active?.send(make())
        }
    }

    // MARK: Controls

    fun nudgeVolume(delta: Int): WheelResult {
        val v = (state.volume + delta).coerceIn(0, 100)
        if (v == state.volume) return WheelResult.Blocked
        state = state.copy(volume = v)
        throttled("vol") { BoardCommand.Volume(state.volume) }
        return WheelResult.Moved
    }

    // MARK: Now playing

    /**
     * A connected board hears every app's track over Bluetooth (AVRCP) and passes it on, and
     * plays, pauses and skips whatever app is playing. Without one, or while the board has no
     * track to tell (another input, or firmware without AVRCP), the phone's own media session.
     */
    val trackFromBoard: Boolean
        get() = LaunchOptions.demoTrack || (status == LinkStatus.Connected && state.nowPlaying.title.isNotEmpty())

    /** The track as it plays, before any scrub that's still to be sent. */
    private val playing: NowPlaying get() = if (trackFromBoard) boardTrack else phone.nowPlaying

    /** The board's track, where it is now. */
    private val boardTrack: NowPlaying get() = state.nowPlaying.copy(position = live.position)

    val nowPlaying: NowPlaying
        get() {
            val np = playing
            val t = scrubTarget
            return if (t != null && np.title == scrubTitle) np.copy(position = t) else np
        }

    /**
     * The cover. A board sends none, so a board's track shows the phone's cover when that's the
     * same track.
     */
    val artwork: ImageBitmap?
        get() {
            if (LaunchOptions.demoTrack) return demoArt
            if (!trackFromBoard) return phone.artwork
            val board = state.nowPlaying.title
            if (board.isEmpty() || !board.equals(phone.nowPlaying.title, ignoreCase = true)) return null
            return phone.artwork
        }

    /** Under "Nothing playing": what to do about it. */
    val nothingPlayingHint: String
        get() {
            if (trackFromBoard) return "Play something on your phone"
            return when (phone.access) {
                PhoneMusic.Access.Denied -> "Allow notification access in Settings"
                PhoneMusic.Access.Unknown -> ""
                PhoneMusic.Access.Authorized -> "Play something on your phone"
            }
        }

    fun togglePlay() {
        if (!trackFromBoard) return phone.togglePlay()
        val on = !state.nowPlaying.isPlaying
        state = state.copy(nowPlaying = state.nowPlaying.copy(isPlaying = on))
        active?.send(if (on) BoardCommand.Play else BoardCommand.Pause)
    }

    /**
     * Scrubbing: `step` ticks along the track's tick row of `ticks`, landing on a tick. Only the
     * screen moves while the wheel turns; `commitScrub` sends the place once it rests.
     */
    fun scrub(step: Int, ticks: Int): WheelResult {
        val np = nowPlaying
        if (np.duration <= 0) return WheelResult.Blocked
        val tick = np.duration / ticks
        // The next tick in the turn's direction, as on the other scales.
        val marks = np.position / tick
        val base = if (step > 0) floor(marks + 1e-6) else ceil(marks - 1e-6)
        val end = maxOf(0.0, np.duration - 1)               // the very end would skip the track
        val target = ((base + step) * tick).coerceIn(0.0, end)
        if (abs(target - np.position) <= 0.01) return WheelResult.Blocked

        if (scrubTarget == null || scrubTitle != np.title) scrubTitle = np.title
        scrubTarget = target
        return if (target == 0.0 || target == end) WheelResult.MovedToEnd else WheelResult.Moved
    }

    /**
     * Sends a scrub's place, once: the phone's player jumps there itself, even when a board
     * passes it on. Any other track asks the board, which can only for sources that seek (see
     * BLE_PROTOCOL: AVRCP has no seek). Dropped if the track changed meanwhile.
     */
    fun commitScrub() {
        val target = scrubTarget ?: return
        scrubTarget = null
        val np = playing
        if (np.title != scrubTitle || np.duration <= 0) return

        if (trackFromBoard) {
            live.position = target
            lastLocalEdit["pos"] = now()
            val phoneHasIt = !LaunchOptions.demoTrack && np.title.isNotEmpty() &&
                phone.nowPlaying.title.equals(np.title, ignoreCase = true)
            if (phoneHasIt) phone.seek(target) else active?.send(BoardCommand.Seek(target.roundedAway().toInt()))
        } else {
            phone.seek(target)
        }
    }

    fun next() {
        if (trackFromBoard) active?.send(BoardCommand.Next) else phone.next()
    }

    fun previous() {
        if (trackFromBoard) active?.send(BoardCommand.Previous) else phone.previous()
    }

    fun select(input: InputSource) {
        if (input == state.input) return
        state = state.copy(input = input)
        active?.send(BoardCommand.Input(input))
    }

    fun toggleChannel() {
        state = state.copy(channel = state.channel.toggled)
        active?.send(BoardCommand.Channel(state.channel))
    }

    /** Karaoke mode is the ESP32's: the app switches it, and the board's reply is the truth. */
    fun toggleKaraoke() {
        state = state.copy(karaoke = !state.karaoke)
        lastLocalEdit["karaoke"] = now()
        active?.send(BoardCommand.Karaoke(state.karaoke))
    }

    fun nudgeEQ(band: Int, delta: Int): WheelResult {
        val g = (state.eq[band] + delta).coerceIn(EQBands.range.first, EQBands.range.last)
        if (g == state.eq[band]) return WheelResult.Blocked
        state = state.copy(eq = state.eq.toMutableList().also { it[band] = g })
        throttled("eq") { BoardCommand.Eq(state.eq) }
        return WheelResult.Moved
    }

    fun resetEQ(band: Int) {
        if (state.eq[band] == 0) return
        state = state.copy(eq = state.eq.toMutableList().also { it[band] = 0 })
        throttled("eq") { BoardCommand.Eq(state.eq) }
    }

    fun apply(preset: EQPreset) {
        state = state.copy(eq = preset.gains)
        throttled("eq") { BoardCommand.Eq(state.eq) }
    }

    fun nudgeLED(delta: Int): WheelResult {
        val v = (state.led + delta).coerceIn(0, 100)
        if (v == state.led) return WheelResult.Blocked
        state = state.copy(led = v)
        throttled("led") { BoardCommand.Led(state.led) }
        return WheelResult.Moved
    }

    // MARK: Custom controls (BLE_PROTOCOL.md §9)

    /** Presses a custom button. It has no state: the board does what it does. */
    fun pressControl(id: String) {
        active?.send(BoardCommand.Control(id, null))
    }

    fun toggleControl(id: String) {
        val i = state.custom.indexOfFirst { it.id == id }
        if (i < 0) return
        val c = state.custom[i].copy(isOn = !state.custom[i].isOn)
        state = state.copy(custom = state.custom.toMutableList().also { it[i] = c })
        lastLocalEdit[controlKey(id)] = now()
        active?.send(BoardCommand.Control(id, ControlValue.Bool(c.isOn)))
    }

    /** Moves a custom slider, sent like the LEDs: at once, then at most every 60 ms. */
    fun nudgeControl(id: String, delta: Int): WheelResult {
        val i = state.custom.indexOfFirst { it.id == id }
        if (i < 0) return WheelResult.Ignored
        val v = (state.custom[i].level + delta).coerceIn(0, 100)
        if (v == state.custom[i].level) return WheelResult.Blocked
        val c = state.custom[i].copy(level = v)
        state = state.copy(custom = state.custom.toMutableList().also { it[i] = c })
        throttled(controlKey(id)) {
            BoardCommand.Control(id, ControlValue.Number((state.custom.firstOrNull { it.id == id }?.level ?: v).toDouble()))
        }
        return WheelResult.Moved
    }

    /** The echo window's key for one custom control. */
    private fun controlKey(id: String) = "ctl.$id"
}
