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
    /** The board's firmware, kept up to date from GitHub. */
    val updates = FirmwareUpdates(app, scope)
    /** Waiting a moment before looking for a board that went away. */
    private var returning: Job? = null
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
        const val GUIDED_KEY = "setupGuided"
        const val WANTS_TWO_WAY_KEY = "wantsTwoWay"
    }

    /**
     * The setup guide is open: by itself the first time the app is (staged screenshots leave it
     * out), and later when it's asked for, when it can be closed again.
     */
    var guiding by mutableStateOf(
        LaunchOptions.setup != null || !(LaunchOptions.demoTrack || prefs.getBoolean(GUIDED_KEY, false)),
    ); private set
    var guideCloses by mutableStateOf(false); private set

    /**
     * The setup guide was told of a tweeter on speaker B: the next board to connect is put in Mono
     * 2-way, which keeps the bass off it, before anything else changes that.
     */
    var wantsTwoWay: Boolean = prefs.getBoolean(WANTS_TWO_WAY_KEY, false)
        set(value) {
            field = value
            if (LaunchOptions.setup == null) prefs.edit { putBoolean(WANTS_TWO_WAY_KEY, value) }
            setTwoWay()
        }

    init {
        ble.onPatch = { receive(it) }
        ble.onUpdate = { step ->
            when (step) {
                is BleBoardLink.Update.Sent -> updates.sent(step.share)
                BleBoardLink.Update.Accepted -> updates.accepted()
                is BleBoardLink.Update.Failed -> updates.fail(step.why)
            }
        }
        updates.send = { bytes, signature, fast -> ble.update(bytes, signature, fast) }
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

    // MARK: The setup guide

    fun openGuide() {
        guideCloses = true
        guiding = true
    }

    fun closeGuide() {
        guiding = false
        if (LaunchOptions.setup == null) prefs.edit { putBoolean(GUIDED_KEY, true) }
    }

    /** Once the board has said that it can. */
    private fun setTwoWay() {
        if (!wantsTwoWay || status != LinkStatus.Connected || state.crossover == null) return
        if (state.channel != ChannelMode.TwoWay) select(ChannelMode.TwoWay)
        wantsTwoWay = false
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
        tellUpdates()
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
        take(event)
        tellUpdates()
    }

    private fun take(event: BleBoardLink.Event) {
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
                returning?.cancel()
                connectedID = event.id
                // Custom controls, the crossover and the chimes' volume are the firmware's: they
                // come with its sync reply.
                state = state.copy(
                    name = event.name, custom = emptyList(), crossover = null, chime = null,
                    takesReleases = false, firmware = "–", isOn = true,
                )
                status = LinkStatus.Connected
                prefs.edit { putString(LAST_BOARD_KEY, event.id) }
            }
            BleBoardLink.Event.Disconnected -> {
                if (status == LinkStatus.Connected || status == LinkStatus.Connecting) status = LinkStatus.Offline
                comeBack()
            }
            BleBoardLink.Event.Failed -> {
                status = if (demo != null) LinkStatus.Demo else LinkStatus.Offline
                comeBack()
            }
        }
    }

    /**
     * Out of range, off, or restarting: the board is picked up again as soon as it's back. Android
     * takes its time to notice one it waits for, so one that restarts after an update is asked for
     * directly first. A try that fails comes here again.
     */
    private fun comeBack() {
        val id = connectedID ?: return
        if (status != LinkStatus.Offline) return
        val restarting = updates.phase == FirmwareUpdates.Phase.Restarting
        returning?.cancel()
        returning = scope.launch {
            delay(if (restarting) 2500 else 1000)
            if (status == LinkStatus.Offline && connectedID == id) ble.connect(id, auto = !restarting)
        }
    }

    /** What an update cares about: which board, its firmware, and whether it's playing. */
    private fun tellUpdates() {
        val id = connectedID
        if (status != LinkStatus.Connected || id == null) return updates.boardIs(null)
        // Only over Bluetooth does the board know whether anything plays: on its other inputs it
        // may be, as long as it's on.
        val playing = state.isOn && (state.input != InputSource.Bluetooth || state.nowPlaying.isPlaying)
        updates.boardIs(FirmwareUpdates.Board(id, state.firmware, state.takesReleases, playing))
    }

    private fun receive(patch: BoardPatch, fromDemo: Boolean = false) {
        if (fromDemo && status == LinkStatus.Connected) return
        val p = patch.copy()
        // Don't let an echo of an older value fight the finger on the wheel.
        if (recentlyEdited("vol")) p.vol = null
        if (recentlyEdited("eq")) p.eq = null
        if (recentlyEdited("led")) p.led = null
        if (recentlyEdited("chime")) p.chime = null
        if (recentlyEdited("xo")) p.xo = null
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
        if (next != state) {
            state = next
            tellUpdates()
        }
        setTwoWay()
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

    /** The next output mode: Stereo, Mono, then two-way if the board has a crossover. */
    val nextChannel: ChannelMode
        get() = when (state.channel) {
            ChannelMode.Stereo -> ChannelMode.Mono
            ChannelMode.Mono -> if (state.crossover == null) ChannelMode.Stereo else ChannelMode.TwoWay
            ChannelMode.TwoWay -> ChannelMode.Stereo
        }

    fun nudgeCrossover(delta: Int): WheelResult {
        val hz = state.crossover ?: return WheelResult.Ignored
        val v = (hz + delta).coerceIn(Crossover.MIN, Crossover.MAX)
        if (v == hz) return WheelResult.Blocked
        state = state.copy(crossover = v)
        throttled("xo") { BoardCommand.SetCrossover(state.crossover ?: v) }
        return WheelResult.Moved
    }

    fun select(channel: ChannelMode) {
        state = state.copy(channel = channel)
        active?.send(BoardCommand.Channel(channel))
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

    /** The board plays its sound once the wheel rests, so the new volume is heard. */
    fun nudgeChime(delta: Int): WheelResult {
        val now = state.chime ?: return WheelResult.Ignored
        val v = (now + delta).coerceIn(0, 100)
        if (v == now) return WheelResult.Blocked
        state = state.copy(chime = v)
        throttled("chime") { BoardCommand.Chime(state.chime ?: v) }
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
