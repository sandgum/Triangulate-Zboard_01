// A connection to a board: the real one over Bluetooth LE, or the demo (BoardLink.swift).
package triangulate.zui.link

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import triangulate.zui.design.LaunchOptions
import triangulate.zui.model.BoardCommand
import triangulate.zui.model.BoardPatch
import triangulate.zui.model.BoardState
import triangulate.zui.model.ControlPatch
import triangulate.zui.model.ControlValue
import triangulate.zui.model.CustomControl
import triangulate.zui.model.InputSource
import triangulate.zui.model.MusicLink
import triangulate.zui.model.NowPlaying
import triangulate.zui.model.PowerSource
import triangulate.zui.model.Speaker
import kotlin.math.abs
import kotlin.math.pow
import kotlin.math.sin
import kotlin.random.Random

interface BoardLink {
    var onPatch: ((BoardPatch) -> Unit)?
    fun send(command: BoardCommand)
    fun stop()
}

/** A simulated board so the app is fully usable without hardware (and in the emulator). */
class DemoBoardLink(state: BoardState, private val scope: CoroutineScope) : BoardLink {
    override var onPatch: ((BoardPatch) -> Unit)? = null

    private var s: BoardState
    private var track = 0
    private var phase = 0.0
    private var recent = listOf<Double>()
    private var timer: Job? = null

    private data class Track(val title: String, val artist: String, val album: String, val length: Double)

    private companion object {
        val tracks = listOf(
            Track("Lilac Static", "Demo Signal", "Copper Pour", 222.0),
            Track("Ground Plane", "Demo Signal", "Copper Pour", 197.0),
            Track("Spread Spectrum", "Demo Signal", "Copper Pour", 254.0),
            Track("Class D", "Demo Signal", "Copper Pour", 181.0),
        )
    }

    init {
        s = state.copy(
            firmware = "demo",
            power = PowerSource.UsbPD,
            volts = 20.0,
            available = InputSource.entries.toSet(),
            crossover = state.crossover ?: 3_000,
            chime = state.chime ?: 50,
            lowBass = state.lowBass ?: 50,
            eqMost = 24,
            levels = if (LaunchOptions.clamp == null) state.levels ?: listOf(0, 0) else listOf(-6, -6),
            levelsClamped = LaunchOptions.clamp != null,
            speaker = state.speaker ?: Speaker.A,
            canSwitch = true,
            isOn = true,
            mostAmps = 2.87,
            music = MusicLink.This,
            // What a changed firmware might add: the demo shows a few, so there's something to try.
            custom = listOf(
                CustomControl("loud", CustomControl.Kind.Toggle, "Loudness", isOn = true),
                CustomControl("bass", CustomControl.Kind.Slider, "Bass boost", level = 30),
                CustomControl("night", CustomControl.Kind.Toggle, "Night mode"),
                CustomControl("tone", CustomControl.Kind.Button, "Test tone"),
            ),
        )
        load(0, 158.0, true)
    }

    fun start() {
        emitAll()
        timer = scope.launch {
            while (isActive) {
                delay(250)
                tick()
            }
        }
    }

    override fun stop() {
        timer?.cancel()
        timer = null
    }

    override fun send(command: BoardCommand) {
        val p = BoardPatch()
        when (command) {
            BoardCommand.Sync -> { emitAll(); return }
            is BoardCommand.Volume -> { s = s.copy(volume = command.value); p.vol = command.value }
            is BoardCommand.Input -> { s = s.copy(input = command.source); p.input = command.source }
            is BoardCommand.Channel -> { s = s.copy(channel = command.mode); p.ch = command.mode; p.ways = command.mode.ways }
            is BoardCommand.SetCrossover -> { s = s.copy(crossover = command.hz); p.xo = command.hz }
            is BoardCommand.SetSpeaker -> { s = s.copy(speaker = command.speaker); p.spk = command.speaker }
            is BoardCommand.Power -> {
                s = s.copy(isOn = command.on); p.on = command.on
                if (!command.on) { playing(false); p.play = false }
            }
            is BoardCommand.Phone -> return
            BoardCommand.Link -> { s = s.copy(music = MusicLink.This); p.aud = MusicLink.This }
            BoardCommand.Play -> { playing(true); p.play = true }
            BoardCommand.Pause -> { playing(false); p.play = false }
            BoardCommand.Next -> { load(track + 1, 0.0, true); emitTrack(); return }
            BoardCommand.Previous -> {
                if (s.nowPlaying.position > 3) {
                    s = s.copy(nowPlaying = s.nowPlaying.copy(position = 0.0))
                    p.pos = 0.0
                } else {
                    load(track - 1, 0.0, true)
                    emitTrack()
                    return
                }
            }
            is BoardCommand.Seek -> {
                val t = minOf(s.nowPlaying.duration, maxOf(0, command.seconds).toDouble())
                s = s.copy(nowPlaying = s.nowPlaying.copy(position = t))
                p.pos = t
            }
            is BoardCommand.Eq -> { s = s.copy(eq = command.gains); p.eq = command.gains }
            is BoardCommand.Levels -> {
                s = s.copy(levels = command.db, levelsClamped = false)
                p.drv = command.db
                p.drvauto = false
            }
            is BoardCommand.LowBass -> { s = s.copy(lowBass = command.value); p.lbass = command.value }
            is BoardCommand.Led -> { s = s.copy(led = command.value); p.led = command.value }
            is BoardCommand.Chime -> { s = s.copy(chime = command.value); p.chime = command.value }
            is BoardCommand.Karaoke -> { s = s.copy(karaoke = command.on); p.karaoke = command.on }
            // The demo board has no speaker to sweep: the app makes up the room (DemoRoom).
            is BoardCommand.Measure, is BoardCommand.CalSet, BoardCommand.CalDrop -> return
            BoardCommand.CalKeep -> {
                s = s.copy(calStored = true, calOn = true); p.cal = true; p.calon = true
            }
            is BoardCommand.CalOn -> {
                s = s.copy(calOn = command.on && s.calStored); p.calon = s.calOn
            }
            BoardCommand.CalClear -> {
                s = s.copy(calStored = false, calOn = false); p.cal = false; p.calon = false
            }
            is BoardCommand.Control -> {
                val i = s.custom.indexOfFirst { it.id == command.id }
                val value = command.value
                if (i < 0 || value == null) return
                val c = s.custom[i].take(value)
                s = s.copy(custom = s.custom.toMutableList().also { it[i] = c })
                p.ctl = listOf(
                    ControlPatch(
                        id = c.id,
                        value = if (c.kind == CustomControl.Kind.Toggle) ControlValue.Bool(c.isOn)
                        else ControlValue.Number(c.level.toDouble()),
                    ),
                )
            }
        }
        onPatch?.invoke(p)
    }

    private fun playing(on: Boolean) {
        s = s.copy(nowPlaying = s.nowPlaying.copy(isPlaying = on))
    }

    private fun load(index: Int, position: Double, playing: Boolean) {
        val n = tracks.size
        track = ((index % n) + n) % n
        val t = tracks[track]
        s = s.copy(nowPlaying = NowPlaying(t.title, t.artist, t.album, position, t.length, playing))
    }

    private fun tick() {
        phase += 0.25
        if (s.nowPlaying.isPlaying) {
            s = s.copy(nowPlaying = s.nowPlaying.copy(position = s.nowPlaying.position + 0.25))
            if (s.nowPlaying.position >= s.nowPlaying.duration) {
                load(track + 1, 0.0, true)
                emitTrack()
            }
        }
        // Music-like current draw: louder volume, bigger peaks.
        val level = (s.volume / 100.0).pow(2)
        val beat = 0.55 + 0.45 * abs(sin(phase * 2.3)) * Random.nextDouble(0.7, 1.0)
        val amps = 0.06 + if (s.nowPlaying.isPlaying) level * 3.0 * beat else 0.0
        // As the board does: the mean over some seconds, and the highest of the last 10.
        val most = s.mostAmps ?: 5.0
        val now = minOf(most, amps)
        recent = recent.takeLast(39) + now * 1.6
        s = s.copy(amps = s.amps + (now - s.amps) * 0.08, peak = minOf(most, recent.max()))
        s = s.copy(volts = 20.0 - s.amps * 0.04 + Random.nextDouble(-0.01, 0.01))

        val p = BoardPatch()
        p.pos = s.nowPlaying.position
        p.play = s.nowPlaying.isPlaying
        p.v = s.volts
        p.i = s.amps
        p.ipk = s.peak
        onPatch?.invoke(p)
    }

    private fun emitTrack() {
        val p = BoardPatch()
        p.title = s.nowPlaying.title
        p.artist = s.nowPlaying.artist
        p.album = s.nowPlaying.album
        p.pos = s.nowPlaying.position
        p.dur = s.nowPlaying.duration
        p.play = s.nowPlaying.isPlaying
        onPatch?.invoke(p)
    }

    private fun emitAll() {
        val p = BoardPatch()
        p.name = s.name
        p.fw = s.firmware
        p.on = s.isOn
        p.vol = s.volume
        p.input = s.input
        p.avail = s.available.toList()
        p.ch = s.channel
        p.ways = s.channel.ways
        p.xo = s.crossover
        p.spk = s.speaker
        p.src = s.power
        p.sw = s.canSwitch
        p.v = s.volts
        p.i = s.amps
        p.ipk = s.peak
        p.imax = s.mostAmps
        p.aud = s.music
        p.who = s.musicFrom
        p.eq = s.eq
        p.eqmax = s.eqMost
        p.lbass = s.lowBass
        p.drv = s.levels
        p.drvauto = s.levelsClamped
        p.led = s.led
        p.chime = s.chime
        p.karaoke = s.karaoke
        p.cal = s.calStored
        p.calon = s.calOn
        p.sweep = s.sweepSeconds
        p.fs = s.sampleRate
        p.ctl = s.custom.map { c ->
            ControlPatch(
                id = c.id, type = c.kind.wire, name = c.name,
                value = when (c.kind) {
                    CustomControl.Kind.Toggle -> ControlValue.Bool(c.isOn)
                    CustomControl.Kind.Slider -> ControlValue.Number(c.level.toDouble())
                    CustomControl.Kind.Button -> null
                },
            )
        }
        onPatch?.invoke(p)
        emitTrack()
    }
}
