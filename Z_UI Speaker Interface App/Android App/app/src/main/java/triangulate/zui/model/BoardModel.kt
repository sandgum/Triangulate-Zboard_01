// What the app knows about a Zboard_01 and how it talks about it (BoardModel.swift).
package triangulate.zui.model

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONObject
import java.math.BigDecimal
import kotlin.math.floor

/** Rounds half away from zero, as Swift's `rounded()` does. */
fun Double.roundedAway(): Double = if (this >= 0) floor(this + 0.5) else -floor(-this + 0.5)

/** The four screens behind the buttons on top of the click wheel. */
enum class AppView(val label: String, val kicker: String) {
    Play("Play", "Now Playing"),
    Input("Input", "Input Select"),
    Eq("EQ", "Graphic EQ"),
    Mode("Mode", "Mode");

    companion object {
        fun of(index: Int): AppView? = entries.getOrNull(index)
    }
}

/** Audio sources on the board: the ESP32 radios, the PCM1862 line-in and USB-C audio. */
enum class InputSource(val wire: String, val title: String, val short: String, val detail: String) {
    Bluetooth("bt", "Bluetooth", "BT", "Wireless"),
    Wifi("wifi", "Wi-Fi", "Wi-Fi", "Network"),
    LineIn("line", "Line In", "Line", "3.5 mm"),
    Usb("usb", "USB-C Audio", "USB", "USB-C");

    companion object {
        fun fromWire(s: String): InputSource? = entries.firstOrNull { it.wire == s }
    }
}

/**
 * What the board's two speaker outputs play. Two-way sends the bass to speaker A and the treble
 * to speaker B, split at the crossover. On the wire (BLE_PROTOCOL.md) `ch` stays "mono" for it,
 * so older apps still read it, and `ways` tells the two apart.
 */
enum class ChannelMode(val wire: String, val ways: Int, val title: String, val short: String, val detail: String) {
    Stereo("stereo", 1, "Stereo 1-way", "Stereo", "L / R"),
    Mono("mono", 1, "Mono 1-way", "Mono", "L + R"),
    TwoWay("mono", 2, "Mono 2-way", "2-way", "A low / B high");

    companion object {
        fun fromWire(s: String): ChannelMode? = entries.firstOrNull { it.wire == s }
    }
}

/** The one that plays in Mono 1-way. The other stays silent. */
enum class Speaker(val wire: String, val title: String) {
    A("a", "Speaker A"),
    B("b", "Speaker B");

    val other: Speaker get() = if (this == A) B else A

    companion object {
        fun fromWire(s: String): Speaker? = entries.firstOrNull { it.wire == s }
    }
}

/**
 * Whose music the board is connected to. That's a second Bluetooth connection, apart from the one
 * that Z_UI controls the board with, so it can be another device's.
 */
enum class MusicLink(val wire: String) {
    /** This phone has never played on the board: it's paired once in the phone's own settings. */
    Pair("pair"),
    /** Not connected, but the board can call this phone. */
    Off("off"),
    Joining("joining"),
    This("this"),
    Other("other");

    companion object {
        fun fromWire(s: String): MusicLink? = entries.firstOrNull { it.wire == s }
    }
}

/** Where two-way splits bass from treble, in Hz. */
object Crossover {
    const val MIN = 1_000
    const val MAX = 8_000
    const val STEP = 100

    fun text(hz: Int): String = "%.1f kHz".format(hz / 1_000.0)
}

/** The Mode card's own rows, above the board's custom controls. */
enum class ModeRow { Output, Speaker, Crossover, LevelA, LevelB, Karaoke, LowBass, Leds, Chimes, Power, Board, Guide }

/** Set by the Battery/USB switch on the board; the app only reports it. */
enum class PowerSource(val wire: String, val title: String) {
    UsbPD("pd", "USB-C PD"),
    Battery("bat", "Battery");

    companion object {
        fun fromWire(s: String): PowerSource? = entries.firstOrNull { it.wire == s }
    }
}

data class NowPlaying(
    val title: String = "",
    val artist: String = "",
    val album: String = "",
    val position: Double = 0.0,
    val duration: Double = 0.0,
    val isPlaying: Boolean = false,
)

object EQBands {
    val labels = listOf("60", "250", "1k", "4k", "12k")
    /** The most a band goes up or down, in dB, on firmware before 0.8. Later boards say theirs. */
    const val MOST = 12
    /** dB from one tick to the next, on the card and the wheel. */
    const val STEP = 2
}

enum class EQPreset(val title: String, val gains: List<Int>) {
    Flat("Flat", listOf(0, 0, 0, 0, 0)),
    Bass("Bass", listOf(6, 4, 0, -1, 0)),
    Vocal("Vocal", listOf(-2, -1, 3, 4, 1)),
    Night("Night", listOf(-4, -2, 0, 1, -2));

    companion object {
        fun matching(gains: List<Int>): EQPreset? = entries.firstOrNull { it.gains == gains }
    }
}

// MARK: - Custom controls

/**
 * A control the board's firmware asks for: a button, a toggle or a slider, named by the
 * firmware (BLE_PROTOCOL.md §9). The app lists them on the Mode card under "Custom elements".
 */
data class CustomControl(
    val id: String,
    val kind: Kind,
    val name: String,
    val isOn: Boolean = false,
    val level: Int = 0,
) {
    enum class Kind(val wire: String) {
        Button("button"), Toggle("toggle"), Slider("slider");

        companion object {
            fun fromWire(s: String): Kind? = entries.firstOrNull { it.wire == s.lowercase() }
        }
    }

    /** Takes a value as the board sends it, read the way this kind of control reads it. */
    fun take(value: ControlValue): CustomControl = when (kind) {
        Kind.Button -> this
        Kind.Toggle -> copy(isOn = value.isOn)
        Kind.Slider -> copy(level = value.level)
    }
}

/** A custom control's value on the wire: true/false for a toggle, a number for a slider. */
sealed interface ControlValue {
    data class Bool(val on: Boolean) : ControlValue
    data class Number(val n: Double) : ControlValue

    val isOn: Boolean
        get() = when (this) {
            is Bool -> on
            is Number -> n != 0.0
        }

    /** 0–100. */
    val level: Int
        get() = when (this) {
            is Bool -> if (on) 100 else 0
            is Number -> if (n.isFinite()) n.roundedAway().toInt().coerceIn(0, 100) else 0
        }
}

/** One control in a `ctl` patch. A new `id` adds a control (it needs a `type`). */
data class ControlPatch(
    val id: String,
    val type: String? = null,
    val name: String? = null,
    val value: ControlValue? = null,
)

/**
 * What the board reports many times a second: where its track is, and the power drawn. Kept
 * apart from BoardState, so each reading redraws only what shows it.
 */
class LiveReading {
    var position by mutableDoubleStateOf(0.0)
    var volts by mutableDoubleStateOf(20.0)
    /** The mean over the last 5 seconds. Firmware before 0.7 sends the current at the moment. */
    var amps by mutableDoubleStateOf(0.0)
    /** The highest in the last 10 seconds. Null from firmware before 0.7. */
    var peak by mutableStateOf<Double?>(null)
    val watts: Double get() = volts * amps
}

/** Everything the board reports. Updated from `BoardPatch`es. */
data class BoardState(
    val name: String = "Zboard_01",
    val firmware: String = "–",
    /** The amplifier is on, not in standby. */
    val isOn: Boolean = true,
    val volume: Int = 64,
    val input: InputSource = InputSource.Bluetooth,
    val available: Set<InputSource> = InputSource.entries.toSet(),
    val channel: ChannelMode = ChannelMode.Stereo,
    /** Hz. Null until the board reports one: firmware before 0.5 has no crossover. */
    val crossover: Int? = null,
    /** Null until the board reports one: firmware before 0.7 plays mono on both. */
    val speaker: Speaker? = null,
    val power: PowerSource = PowerSource.UsbPD,
    /** The app can switch the board on and off (firmware 0.7). */
    val canSwitch: Boolean = false,
    /** The most current the board lets itself draw, which depends on the power supply. */
    val mostAmps: Double? = null,
    /** Null from firmware before 0.7, which doesn't tell the two connections apart. */
    val music: MusicLink? = null,
    /** The other device's name, while that's the one connected for music. */
    val musicFrom: String = "",
    // Kept in the store's LiveReading instead; the demo board simulates with them.
    val volts: Double = 20.0,
    val amps: Double = 0.0,
    val peak: Double = 0.0,
    val nowPlaying: NowPlaying = NowPlaying(),
    val eq: List<Int> = listOf(0, 0, 0, 0, 0),
    /** The most a band goes up or down, in dB. */
    val eqMost: Int = EQBands.MOST,
    /**
     * How much the bass comes up as the volume goes down, %. At 50 it gives back what the ear
     * loses. Null until the board reports one: firmware before 0.8 doesn't do it.
     */
    val lowBass: Int? = null,
    /**
     * The two speakers' own levels, in dB, for the power supply in use. Null until the board reports
     * them: firmware before 0.9 has none.
     */
    val levels: List<Int>? = null,
    /** The board lowered them last, to keep within its current limit. */
    val levelsClamped: Boolean = false,
    val led: Int = 40,
    /**
     * Volume of the board's own sounds, %, whatever the music's is. Null until the board reports
     * one: firmware before 0.6 plays them as loud as the music last was.
     */
    val chime: Int? = null,
    /** It installs signed releases without its buttons held (BLE_PROTOCOL.md §10). */
    val takesReleases: Boolean = false,
    /** Karaoke mode, run by the ESP32. The app only switches it and shows it. */
    val karaoke: Boolean = false,
    /** Room correction (§8): the firmware can play the sweep, said by reporting its length. */
    val canCalibrate: Boolean = false,
    val calStored: Boolean = false,
    val calOn: Boolean = false,
    val sweepSeconds: Double = 6.0,
    /** The DSP's sample rate, for the correction filters' maths. */
    val sampleRate: Double = 48_000.0,
    /** Controls the firmware has asked for, in the order it first sent them. */
    val custom: List<CustomControl> = emptyList(),
) {
    val watts: Double get() = volts * amps

    /** Its power switch in the app: only on USB power. */
    val hasSwitch: Boolean get() = canSwitch && power == PowerSource.UsbPD

    fun level(speaker: Speaker): Int = levels?.get(speaker.ordinal) ?: 0

    /** The speakers that play. */
    val playing: List<Speaker>
        get() = if (channel == ChannelMode.Mono && speaker != null) listOf(speaker) else Speaker.entries

    /**
     * The crossover's row is there only while there is one to set, the speaker's while only one
     * plays, a level's while its speaker plays, and the bass's and the chimes' if the firmware has them. On a battery, the board's own
     * switch turns it off, so there's no power row.
     */
    val modeRows: List<ModeRow>
        get() = ModeRow.entries.filter {
            when (it) {
                ModeRow.Speaker -> channel == ChannelMode.Mono && speaker != null
                ModeRow.Crossover -> channel == ChannelMode.TwoWay
                ModeRow.LevelA -> levels != null && Speaker.A in playing
                ModeRow.LevelB -> levels != null && Speaker.B in playing
                ModeRow.Power -> hasSwitch
                ModeRow.LowBass -> lowBass != null
                ModeRow.Chimes -> chime != null
                else -> true
            }
        }

    fun apply(p: BoardPatch): BoardState {
        var s = this
        p.name?.let { s = s.copy(name = it) }
        p.fw?.let { s = s.copy(firmware = it) }
        p.on?.let { s = s.copy(isOn = it) }
        p.vol?.let { s = s.copy(volume = it.coerceIn(0, 100)) }
        p.input?.let { s = s.copy(input = it) }
        p.avail?.let { s = s.copy(available = it.toSet()) }
        p.xo?.let { s = s.copy(crossover = it.coerceIn(Crossover.MIN, Crossover.MAX)) }
        p.ch?.let { s = s.copy(channel = if (it == ChannelMode.Mono && p.ways == 2) ChannelMode.TwoWay else it) }
        p.spk?.let { s = s.copy(speaker = it) }
        p.src?.let { s = s.copy(power = it) }
        p.sw?.let { s = s.copy(canSwitch = it) }
        p.imax?.let { if (it > 0) s = s.copy(mostAmps = it) }
        p.aud?.let { s = s.copy(music = it) }
        p.who?.let { s = s.copy(musicFrom = it) }
        p.v?.let { s = s.copy(volts = it) }
        p.i?.let { s = s.copy(amps = it) }
        p.ipk?.let { s = s.copy(peak = it) }
        var np = s.nowPlaying
        p.play?.let { np = np.copy(isPlaying = it) }
        p.title?.let { np = np.copy(title = it) }
        p.artist?.let { np = np.copy(artist = it) }
        p.album?.let { np = np.copy(album = it) }
        p.pos?.let { np = np.copy(position = it) }
        p.dur?.let { np = np.copy(duration = it) }
        if (np != s.nowPlaying) s = s.copy(nowPlaying = np)
        p.eqmax?.let { s = s.copy(eqMost = it.coerceIn(EQBands.STEP, 48)) }
        p.eq?.let { if (it.size == 5) s = s.copy(eq = it.map { g -> g.coerceIn(-s.eqMost, s.eqMost) }) }
        p.lbass?.let { s = s.copy(lowBass = it.coerceIn(0, 100)) }
        p.drv?.let { if (it.size == 2) s = s.copy(levels = it.map { v -> v.coerceIn(DriverLevel.MIN, DriverLevel.MAX) }) }
        p.drvauto?.let { s = s.copy(levelsClamped = it) }
        p.led?.let { s = s.copy(led = it.coerceIn(0, 100)) }
        p.chime?.let { s = s.copy(chime = it.coerceIn(0, 100)) }
        p.rel?.let { s = s.copy(takesReleases = it) }
        p.karaoke?.let { s = s.copy(karaoke = it) }
        p.cal?.let { s = s.copy(calStored = it) }
        p.calon?.let { s = s.copy(calOn = it) }
        p.sweep?.let { if (it > 0) s = s.copy(sweepSeconds = minOf(20.0, it), canCalibrate = true) }
        p.fs?.let { if (it >= 8_000) s = s.copy(sampleRate = it) }
        // Removals first, so one line can take controls away and add new ones.
        var custom = s.custom
        p.ctldel?.let { gone ->
            custom = if ("*" in gone) emptyList() else custom.filterNot { it.id in gone }
        }
        for (c in p.ctl.orEmpty()) if (c.id.isNotEmpty()) custom = merge(custom, c)
        if (custom != s.custom) s = s.copy(custom = custom)
        return s
    }

    /** Adds a new control, or changes the fields given of one already there. */
    private fun merge(list: List<CustomControl>, c: ControlPatch): List<CustomControl> {
        val kind = c.type?.let { CustomControl.Kind.fromWire(it) }
        val name = c.name?.trim()
        val i = list.indexOfFirst { it.id == c.id }
        if (i >= 0) {
            var e = list[i]
            if (kind != null) e = e.copy(kind = kind)
            if (!name.isNullOrEmpty()) e = e.copy(name = name)
            c.value?.let { e = e.take(it) }
            return list.toMutableList().also { it[i] = e }
        }
        kind ?: return list
        var new = CustomControl(id = c.id, kind = kind, name = if (name.isNullOrEmpty()) c.id else name)
        c.value?.let { new = new.take(it) }
        return list + new
    }
}

/** A partial state update. Every key is optional, see BLE_PROTOCOL.md. */
data class BoardPatch(
    var name: String? = null,
    var fw: String? = null,
    /** The amplifier is on, not in standby. */
    var on: Boolean? = null,
    var vol: Int? = null,
    var input: InputSource? = null,
    var avail: List<InputSource>? = null,
    var ch: ChannelMode? = null,
    /** 2 when mono is split between a woofer and a tweeter, and where, in Hz. */
    var ways: Int? = null,
    var xo: Int? = null,
    var spk: Speaker? = null,
    var src: PowerSource? = null,
    /** It can be switched on and off with `on`. */
    var sw: Boolean? = null,
    var v: Double? = null,
    /** The current: its mean, its peak over 10 seconds, and the most the board may draw. */
    var i: Double? = null,
    var ipk: Double? = null,
    var imax: Double? = null,
    /** Whose music is connected, and that device's name if it isn't this phone. */
    var aud: MusicLink? = null,
    var who: String? = null,
    var play: Boolean? = null,
    var title: String? = null,
    var artist: String? = null,
    var album: String? = null,
    var pos: Double? = null,
    var dur: Double? = null,
    var eq: List<Int>? = null,
    var eqmax: Int? = null,
    var lbass: Int? = null,
    /** The speakers' levels, whether the board lowered them, and how often it has so far. */
    var drv: List<Int>? = null,
    var drvauto: Boolean? = null,
    var clamps: Int? = null,
    var led: Int? = null,
    var chime: Int? = null,
    /** It takes signed releases without its buttons held (§10). */
    var rel: Boolean? = null,
    var karaoke: Boolean? = null,
    var cal: Boolean? = null,
    var calon: Boolean? = null,
    var meas: Int? = null,
    var sweep: Double? = null,
    var fs: Double? = null,
    /** Custom controls to add or change (§9). */
    var ctl: List<ControlPatch>? = null,
    /** Custom controls to take away, by id; "*" takes them all. */
    var ctldel: List<String>? = null,
) {
    companion object {
        /** One JSON object, read key by key: a key it can't make sense of is skipped. */
        fun parse(text: String): BoardPatch? {
            val o = try {
                JSONObject(text)
            } catch (_: Exception) {
                return null
            }
            val p = BoardPatch()
            p.name = o.str("name")
            p.fw = o.str("fw")
            p.on = o.bool("on")
            p.vol = o.int("vol")
            p.input = o.str("in")?.let(InputSource::fromWire)
            p.avail = o.optJSONArray("avail")?.let { a ->
                (0 until a.length()).mapNotNull { (a.opt(it) as? String)?.let(InputSource::fromWire) }
            }
            p.ch = o.str("ch")?.let(ChannelMode::fromWire)
            p.ways = o.int("ways")
            p.xo = o.int("xo")
            p.spk = o.str("spk")?.let(Speaker::fromWire)
            p.src = o.str("src")?.let(PowerSource::fromWire)
            p.sw = o.bool("sw")
            p.v = o.num("v")
            p.i = o.num("i")
            p.ipk = o.num("ipk")
            p.imax = o.num("imax")
            p.aud = o.str("aud")?.let(MusicLink::fromWire)
            p.who = o.str("who")
            p.play = o.bool("play")
            p.title = o.str("title")
            p.artist = o.str("artist")
            p.album = o.str("album")
            p.pos = o.num("pos")
            p.dur = o.num("dur")
            p.eq = o.optJSONArray("eq")?.let { a ->
                val g = (0 until a.length()).mapNotNull { (a.opt(it) as? Number)?.toInt() }
                if (g.size == a.length()) g else null
            }
            p.eqmax = o.int("eqmax")
            p.lbass = o.int("lbass")
            p.drv = o.optJSONArray("drv")?.let { a ->
                val g = (0 until a.length()).mapNotNull { (a.opt(it) as? Number)?.toInt() }
                if (g.size == a.length()) g else null
            }
            p.drvauto = o.bool("drvauto")
            p.clamps = o.int("clamps")
            p.led = o.int("led")
            p.chime = o.int("chime")
            p.rel = o.bool("rel")
            p.karaoke = o.bool("karaoke")
            p.cal = o.bool("cal")
            p.calon = o.bool("calon")
            p.meas = o.int("meas")
            p.sweep = o.num("sweep")
            p.fs = o.num("fs")
            p.ctl = o.optJSONArray("ctl")?.let { a ->
                (0 until a.length()).mapNotNull { k ->
                    val c = a.opt(k) as? JSONObject ?: return@mapNotNull null
                    val value: ControlValue? = when (val v = c.opt("value")) {
                        is Boolean -> ControlValue.Bool(v)
                        is Number -> ControlValue.Number(v.toDouble())
                        else -> null
                    }
                    ControlPatch(id = c.str("id") ?: "", type = c.str("type"), name = c.str("name"), value = value)
                }
            }
            p.ctldel = o.optJSONArray("ctldel")?.let { a ->
                (0 until a.length()).mapNotNull { a.opt(it) as? String }
            }
            return p
        }

        private fun JSONObject.str(k: String) = opt(k) as? String
        private fun JSONObject.num(k: String) = (opt(k) as? Number)?.toDouble()
        private fun JSONObject.int(k: String) = (opt(k) as? Number)?.toDouble()?.roundedAway()?.toInt()
        private fun JSONObject.bool(k: String) = opt(k) as? Boolean
    }
}

/** Commands the app sends, each one JSON object with its keys sorted (`cmd` before `value`). */
sealed class BoardCommand {
    data object Sync : BoardCommand()
    data class Volume(val value: Int) : BoardCommand()
    data class Input(val source: InputSource) : BoardCommand()
    data class Channel(val mode: ChannelMode) : BoardCommand()
    /** The two-way crossover, in Hz. */
    data class SetCrossover(val hz: Int) : BoardCommand()
    data class SetSpeaker(val speaker: Speaker) : BoardCommand()
    /** Out of standby, or into it. Its Bluetooth stays on, so that it can come back. */
    data class Power(val on: Boolean) : BoardCommand()
    /**
     * This copy of the app, and the address of the Bluetooth speaker its phone plays through, or
     * nothing. The board learns from it which phone's music to connect (§4).
     */
    data class Phone(val id: String, val speaker: String) : BoardCommand()
    /** Connect this phone's music. */
    data object Link : BoardCommand()
    data object Play : BoardCommand()
    data object Pause : BoardCommand()
    data object Next : BoardCommand()
    data object Previous : BoardCommand()
    /** Jump to this second of the track. */
    data class Seek(val seconds: Int) : BoardCommand()
    data class Eq(val gains: List<Int>) : BoardCommand()
    /** How much the bass comes up as the volume goes down. */
    data class LowBass(val value: Int) : BoardCommand()
    /** The two speakers' own levels, in dB. */
    data class Levels(val db: List<Int>) : BoardCommand()
    data class Led(val value: Int) : BoardCommand()
    /** The volume of the board's own sounds. */
    data class Chime(val value: Int) : BoardCommand()
    data class Karaoke(val on: Boolean) : BoardCommand()
    /** Room correction (§8): play the sweep, 1 bare, 2 through the staged set, 0 stop. */
    data class Measure(val mode: Int) : BoardCommand()
    /** Stage a correction for measurement sweeps only. Nothing you hear changes. */
    data class CalSet(val preampDB: Double, val filters: List<PeakFilter>) : BoardCommand()
    data object CalKeep : BoardCommand()
    data object CalDrop : BoardCommand()
    data class CalOn(val on: Boolean) : BoardCommand()
    data object CalClear : BoardCommand()
    /** A custom control (§9): a button pressed (no value), a toggle switched, a slider set. */
    data class Control(val id: String, val value: ControlValue?) : BoardCommand()

    /** The fields, each already written as JSON. */
    private fun fields(): Map<String, String> = when (this) {
        Sync -> mapOf("cmd" to q("sync"))
        is Volume -> mapOf("cmd" to q("vol"), "value" to "$value")
        is Input -> mapOf("cmd" to q("in"), "value" to q(source.wire))
        is Channel -> mapOf("cmd" to q("ch"), "value" to q(mode.wire), "ways" to "${mode.ways}")
        is SetCrossover -> mapOf("cmd" to q("xo"), "value" to "$hz")
        is SetSpeaker -> mapOf("cmd" to q("spk"), "value" to q(speaker.wire))
        is Power -> mapOf("cmd" to q("on"), "value" to "$on")
        is Phone -> mapOf("cmd" to q("phone"), "id" to q(id), "value" to q(speaker))
        Link -> mapOf("cmd" to q("link"))
        Play -> mapOf("cmd" to q("play"))
        Pause -> mapOf("cmd" to q("pause"))
        Next -> mapOf("cmd" to q("next"))
        Previous -> mapOf("cmd" to q("prev"))
        is Seek -> mapOf("cmd" to q("seek"), "value" to "$seconds")
        is Eq -> mapOf("cmd" to q("eq"), "value" to gains.joinToString(",", "[", "]"))
        is LowBass -> mapOf("cmd" to q("lbass"), "value" to "$value")
        is Levels -> mapOf("cmd" to q("drv"), "value" to db.joinToString(",", "[", "]"))
        is Led -> mapOf("cmd" to q("led"), "value" to "$value")
        is Chime -> mapOf("cmd" to q("chime"), "value" to "$value")
        is Karaoke -> mapOf("cmd" to q("karaoke"), "value" to "$on")
        is Measure -> mapOf("cmd" to q("measure"), "value" to "$mode")
        is CalSet -> mapOf(
            "cmd" to q("calset"),
            "pre" to tenth(preampDB),
            "value" to filters.joinToString(",", "[", "]") {
                "[${it.frequency.roundedAway().toInt()},${hundredth(it.q)},${tenth(it.gainDB)}]"
            },
        )
        CalKeep -> mapOf("cmd" to q("calkeep"))
        CalDrop -> mapOf("cmd" to q("caldrop"))
        is CalOn -> mapOf("cmd" to q("calon"), "value" to "$on")
        CalClear -> mapOf("cmd" to q("calclear"))
        is Control -> when (value) {
            null -> mapOf("cmd" to q("ctl"), "id" to q(id))
            is ControlValue.Bool -> mapOf("cmd" to q("ctl"), "id" to q(id), "value" to "${value.on}")
            else -> mapOf("cmd" to q("ctl"), "id" to q(id), "value" to "${value.level}")
        }
    }

    fun json(): String = fields().toSortedMap().entries.joinToString(",", "{", "}") { (k, v) -> "${q(k)}:$v" }

    companion object {
        private fun q(s: String): String = JSONObject.quote(s)
        // Short numbers on the wire: 0.1, not 0.10000000000000001.
        private fun tenth(x: Double) = decimal((x * 10).roundedAway(), 10)
        private fun hundredth(x: Double) = decimal((x * 100).roundedAway(), 100)
        private fun decimal(scaled: Double, by: Int): String =
            BigDecimal.valueOf(scaled.toLong()).divide(BigDecimal.valueOf(by.toLong())).stripTrailingZeros().toPlainString()
    }
}
