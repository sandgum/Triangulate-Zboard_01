// What the setup guide asks and says (Setup.swift). The board's facts come from its schematic, its
// circuit board file, the firmware's README and the parts' datasheets.
package triangulate.zui.model

import androidx.compose.runtime.Immutable
import triangulate.zui.design.Insets
import kotlin.math.PI

/** What the board is going to be. */
enum class SetupUse(val title: String, val detail: String) {
    Amplifier("Stereo amplifier", "For ready-made speakers"),
    Usb("Mono USB-C speaker", "One speaker, on a USB-C charger"),
    Battery("Mono battery speaker", "One speaker, on a battery pack"),
    StereoBattery("Stereo battery speaker", "Left and right, on a battery pack"),
    Custom("Custom build", "Skip this, I know the board");

    val isMono: Boolean get() = this == Usb || this == Battery
    val onBattery: Boolean get() = this == Battery || this == StereoBattery
}

enum class SetupStep { Product, Use, Ways, Switches, Power, Speakers, Buttons, Pins }

/** A figure to stay inside of. */
@Immutable
data class SetupSpec(val name: String, val value: String)

/** A point or a direction in the model's space, or on the board. */
@Immutable
data class Vec3(val x: Float, val y: Float, val z: Float) {
    operator fun plus(o: Vec3) = Vec3(x + o.x, y + o.y, z + o.z)
    operator fun minus(o: Vec3) = Vec3(x - o.x, y - o.y, z - o.z)
    operator fun times(k: Float) = Vec3(x * k, y * k, z * k)
    fun dot(o: Vec3) = x * o.x + y * o.y + z * o.z
}

/** The board, and where things are on it. Places are in the circuit board file's millimetres. */
object BoardPlaces {
    /** Its longest side in millimetres, which the model is scaled to 1 by. */
    const val SIDE = 65.4f

    /**
     * A place on the board, `up` from its component side, in the model's own space: standing up and
     * facing you, the terminals along its top.
     */
    fun place(x: Float, y: Float, up: Float = 0f) = Vec3((x - 147.2f) / SIDE, (101.12f - y) / SIDE, (up - 4.51f) / SIDE)
}

/** Something on the board to look at. */
@Immutable
data class BoardShot(
    /** What's in the middle. */
    val at: Vec3,
    /** What has to fit about it, in millimetres. */
    val width: Float,
    val height: Float,
    /** The board's turn, and how far the camera is above it (or below), in radians. */
    val turn: Float = 0f,
    val rise: Float = 0f,
    /** Kept free about it for labels, in points. */
    val room: Insets = Insets(),
    /** On its turntable: it goes round, and a finger can spin it. */
    val spins: Boolean = false,
)

/** Something picked out on the board, in the circuit board file's millimetres. */
@Immutable
data class BoardBox(val x0: Float, val x1: Float, val y0: Float, val y1: Float, val up0: Float, val up1: Float) {
    val corners: List<Vec3>
        get() = listOf(x0, x1).flatMap { x -> listOf(y0, y1).flatMap { y -> listOf(up0, up1).map { BoardPlaces.place(x, y, it) } } }
}

/** A label on the board. */
@Immutable
data class BoardLabel(
    val text: String,
    val at: Vec3,
    val side: Side,
    val detail: String? = null,
    /** How far off the label stands, in points, and whether a line joins it up. */
    val gap: Float = 22f,
    /** Where that's measured from, when it isn't the end of the line. */
    val past: Vec3? = null,
    val line: Boolean = true,
    /** The one to go by, filled in. */
    val strong: Boolean = true,
    /** Which way to slide: an arrow on that side of the text. */
    val arrow: Side? = null,
) {
    enum class Side { Above, Below, Left, Right }
}

/** A step that shows something on the board. */
@Immutable
data class SetupPage(
    val title: String,
    val text: String,
    val shot: BoardShot,
    val specs: List<SetupSpec> = emptyList(),
    val boxes: List<BoardBox> = emptyList(),
    val labels: List<BoardLabel> = emptyList(),
)

/** The answers so far, and what follows from them. */
@Immutable
data class SetupPlan(val use: SetupUse = SetupUse.Amplifier, val twoWay: Boolean = false) {
    val steps: List<SetupStep>
        get() = SetupStep.entries.filter { it != SetupStep.Ways || use.isMono }

    /** `inTwoWay`: a board is connected, and plays its tweeter's half on B. */
    fun page(step: SetupStep, inTwoWay: Boolean = false): SetupPage? = when (step) {
        SetupStep.Product, SetupStep.Use, SetupStep.Ways -> null
        SetupStep.Switches -> switches()
        SetupStep.Power -> if (use.onBattery) battery() else usbPower()
        SetupStep.Speakers -> speakers(inTwoWay)
        SetupStep.Buttons -> buttons
        SetupStep.Pins -> pins
    }

    /** SW1 is to the left for a battery, SW5 to the left for mono. */
    val powerLeft: Boolean get() = use.onBattery
    val outputLeft: Boolean get() = use.isMono

    private fun switches(): SetupPage {
        fun pair(left: String, right: String, y: Float, toLeft: Boolean) = listOf(
            BoardLabel(
                left, place(135.2f, y, 0.8f), BoardLabel.Side.Left, gap = 8f, line = false,
                strong = toLeft, arrow = if (toLeft) BoardLabel.Side.Left else null,
            ),
            BoardLabel(
                right, place(143.25f, y, 0.8f), BoardLabel.Side.Right, gap = 8f, line = false,
                strong = !toLeft, arrow = if (toLeft) null else BoardLabel.Side.Right,
            ),
        )
        val power = if (powerLeft) "Battery" else "USB"
        val output = if (outputLeft) "Mono" else "Stereo"
        return SetupPage(
            title = "Set two switches",
            text = "With nothing plugged in, slide them to $output and $power.",
            shot = BoardShot(place(139.22f, 111f, 0.7f), 8.4f, 14f, rise = 0.3f, room = Insets(leading = 124f, trailing = 116f)),
            labels = pair("Mono", "Stereo", 108.2f, outputLeft) + pair("Battery", "USB", 114.4f, powerLeft),
        )
    }

    /** What power comes after. */
    private val wired: String get() = if (use.isMono && !twoWay) "the speaker" else "the speakers"

    private fun usbPower() = SetupPage(
        title = "USB-C power",
        text = "Use a USB-C PD charger, up to 100 W. A 5 V one won’t start the board. Plug it in last, after $wired.",
        shot = BoardShot(place(172.6f, 125.4f, 1f), 17f, 13f, turn = -0.25f, rise = -0.5f, room = Insets(top = 74f)),
        specs = listOf(SetupSpec("Min", "9 V"), SetupSpec("Max", "20 V"), SetupSpec("Max current", "5 A")),
        boxes = listOf(BoardBox(169.1f, 178.05f, 122.35f, 129.75f, 0f, 3.31f)),
        labels = listOf(BoardLabel("Power in", place(173.57f, 122.35f, 3.3f), BoardLabel.Side.Above, detail = "9–20 V, 5 A max")),
    )

    private fun battery() = SetupPage(
        title = "Battery power",
        text = "Use a 3S to 5S Li-ion or LiPo pack with its own protection. The board can’t charge it. Connect it last, after $wired.",
        shot = BoardShot(place(147.1f, 74f, 7f), 17f, 18f, rise = 0.85f, room = Insets(top = 56f)),
        specs = listOf(SetupSpec("Min", "9 V"), SetupSpec("Max", "21 V"), SetupSpec("Max current", "5 A")),
        boxes = listOf(BoardBox(141.98f, 152.2f, 70.47f, 80.4f, 0f, 13.8f)),
        labels = listOf(wire("+", 144.52f), wire("−", 149.6f)),
    )

    private fun speakers(inTwoWay: Boolean): SetupPage {
        val (a, b, text) = when {
            !use.isMono -> Triple("Left", "Right", "Left speaker to A, right speaker to B. Match + to +.")
            !twoWay -> Triple("Speaker", "Silent", "Your speaker to A, since B is silent. Match + to +. The Mode card can swap the two.")
            else -> Triple(
                "Woofer", "Tweeter",
                "Leave the tweeter off for now: bass can burn it out. Add it once Z_UI has connected and the Mode card says Mono 2-way.",
            )
        }
        val wait = if (inTwoWay && !twoWay) " Your board is in Mono 2-way: change that on the Mode card, with no tweeter on B." else ""
        fun group(name: String, x: Float) =
            BoardLabel(name, place(x, 70.47f), BoardLabel.Side.Above, gap = 52f, line = false, strong = false)
        return SetupPage(
            title = "Speaker wires",
            text = "$text Never connect a speaker wire to ground.$wait",
            shot = BoardShot(place(168.6f, 74f, 7f), 24f, 18f, rise = 0.85f, room = Insets(top = 92f)),
            specs = listOf(SetupSpec("Min load", "4 Ω"), SetupSpec("Max each", "38 W"), SetupSpec("Wire, AWG", "26–14")),
            boxes = listOf(BoardBox(158.1f, 179.1f, 70.47f, 80.4f, 0f, 13.8f)),
            labels = listOf(
                wire("A+", 160.99f), wire("A−", 166.07f), wire("B−", 171.15f), wire("B+", 176.23f),
                group(a, 163.53f), group(b, 173.69f),
            ),
        )
    }

    companion object {
        private fun place(x: Float, y: Float, up: Float = 0f) = BoardPlaces.place(x, y, up)

        /** The whole board on its turntable. */
        val whole = BoardShot(place(147.2f, 101.12f, 4.51f), 74f, 74f, rise = (14 * PI / 180).toFloat(), spins = true)

        /** A screw terminal's label, over the top of its block, joined to the hole the wire goes in. */
        private fun wire(name: String, x: Float) = BoardLabel(
            name, place(x, 70.47f, 5f), BoardLabel.Side.Above, gap = 16f, past = place(x, 70.47f), strong = name.endsWith("+"),
        )

        private val buttons = SetupPage(
            title = "The buttons",
            text = "Hold both volume buttons for 3 seconds to allow a firmware update.",
            shot = BoardShot(place(146f, 120.2f, 2f), 40f, 19f, rise = 0.12f, room = Insets(top = 74f, bottom = 74f)),
            boxes = listOf(
                BoardBox(127f, 133f, 111.38f, 117.38f, 0f, 3.6f), BoardBox(150.1f, 156.1f, 122.92f, 128.92f, 0f, 3.6f),
                BoardBox(159f, 165f, 122.97f, 128.97f, 0f, 3.6f),
            ),
            labels = listOf(
                BoardLabel("Reset", place(130f, 111.38f, 3.6f), BoardLabel.Side.Above, detail = "Restarts it", strong = false),
                BoardLabel("Volume −", place(153.1f, 128.92f, 3.6f), BoardLabel.Side.Below, detail = "Hold: next input"),
                BoardLabel("Volume +", place(162f, 122.97f, 3.6f), BoardLabel.Side.Above, detail = "Press twice: play/pause\nHold: on/off"),
            ),
        )

        private val pins: SetupPage = run {
            fun label(text: String, row: Float, detail: String, left: Boolean = false, strong: Boolean = false) =
                BoardLabel(
                    text, place(if (left) 116.46f else 119f, 73.64f + 2.54f * row, 8.5f),
                    if (left) BoardLabel.Side.Left else BoardLabel.Side.Right, detail = detail, gap = 26f, strong = strong,
                )
            SetupPage(
                title = "Pins of your own",
                text = "21 GPIOs are free for custom features: knobs, buttons, lights, sensors. Never put 5 V on them. Leave pin 12 loose at startup.",
                shot = BoardShot(place(117.73f, 91.42f, 6f), 7f, 42f, rise = 0.1f, room = Insets(leading = 116f, trailing = 140f)),
                specs = listOf(
                    SetupSpec("Min", "0 V"), SetupSpec("Max", "3.3 V"), SetupSpec("Max each pin", "20 mA"),
                    SetupSpec("Max 3.3 V out", "500 mA"),
                ),
                boxes = listOf(BoardBox(115.19f, 120.27f, 74.95f, 102.8f, 2.5f, 8.5f)),
                labels = listOf(
                    label("GND", 0f, "Pins 1, 2, 30"), label("3.3 V out", 1f, "Pins 3, 29", left = true),
                    label("21 GPIOs", 6f, "Pins 4–24", strong = true), label("I2C, UART", 12.5f, "Pins 25–28"),
                ),
            )
        }
    }
}
