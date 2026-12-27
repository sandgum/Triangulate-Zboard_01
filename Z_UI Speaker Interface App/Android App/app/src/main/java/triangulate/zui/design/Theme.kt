// Design tokens (Theme.swift): the palette, the shapes' sizes, the type and the launch options.
package triangulate.zui.design

import android.content.Intent
import androidx.compose.animation.core.AnimationSpec
import androidx.compose.animation.core.SpringSpec
import androidx.compose.animation.core.spring
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import triangulate.zui.R
import triangulate.zui.model.AppView
import triangulate.zui.model.LinkStatus
import kotlin.math.PI

/** `0xRRGGBB` and an opacity. */
fun hex(rgb: Long, alpha: Float = 1f): Color = Color(0xFF000000 or rgb).copy(alpha = alpha)

/**
 * Palette. Monochrome on purpose: the only colour on screen comes from artwork. Every colour
 * has a dark-mode and a light-mode value; light mode is dark mode inverted.
 */
@Immutable
data class Palette(val light: Boolean) {
    private fun pick(dark: Long, light: Long) = if (this.light) hex(light) else hex(dark)

    /** `dark` in dark mode, `light` in light mode, each with its own opacity. */
    fun of(dark: Long, darkAlpha: Float, light: Long, lightAlpha: Float): Color =
        if (this.light) hex(light, lightAlpha) else hex(dark, darkAlpha)

    /** The screen behind everything: black, or white in light mode. */
    val background = pick(0x000000, 0xFFFFFF)
    val page = pick(0x050304, 0xFBFAFB)       // also text on the ink-coloured cursor
    val shell = pick(0x0B0A0B, 0xF4F3F4)
    val wheel = pick(0x131113, 0xE9E7E9)
    val rim = pick(0xE0DCE0, 0x2E2B2E)
    val ink = pick(0xF5F3F5, 0x0F0D0F)
    val muted = pick(0xAAA5AA, 0x5C575D)
    val secondary = pick(0x969198, 0x6A656C)
    val dim = pick(0x8C878E, 0x7A757C)
    val ring = pick(0x777777, 0x8C8C8C)
    val tickIdle = pick(0x858187, 0x8E8A90)
    val tickActive = pick(0xEEEEEE, 0x161416)

    /** Shadows: deep on black, faint on white. */
    fun shade(darkAlpha: Float, lightAlpha: Float) = Color.Black.copy(alpha = if (light) lightAlpha else darkAlpha)

    companion object {
        val Dark = Palette(false)
        val Light = Palette(true)
    }
}

val LocalPalette = staticCompositionLocalOf { Palette.Dark }

/** Shapes. Option rows are capsules; a card's corners are concentric with the rows inset inside it. */
object Z {
    val rowHeight = 50.dp
    val cardInset = 16.dp
    /** Card radius = inset + half a row. */
    val cardRadius = cardInset + rowHeight / 2
    /**
     * Text inside a row's capsule sits this far in from the capsule's ends. Loose text and
     * readouts in a card get the same, so they clear the card's corners like the rows do.
     */
    val rowTextInset = 18.dp

    val colors: Palette
        @Composable @ReadOnlyComposable get() = LocalPalette.current
}

/** SwiftUI's mix(with:by:). */
fun Color.mix(other: Color, by: Double): Color = lerp(this, other, by.toFloat().coerceIn(0f, 1f))
fun Color.mix(other: Color, by: Float): Color = lerp(this, other, by.coerceIn(0f, 1f))

/** A SwiftUI spring (`response`, `dampingFraction`) as Compose's. */
fun <T> zspring(response: Double, damping: Double, visibilityThreshold: T? = null): SpringSpec<T> {
    val w = 2 * PI / response
    return spring(dampingRatio = damping.toFloat(), stiffness = (w * w).toFloat(), visibilityThreshold = visibilityThreshold)
}

object Springs {
    /** The cursor's landing on a new option: quick, with the slightest bounce. */
    fun <T> landing(): AnimationSpec<T> = zspring(0.3, 0.84)
    /** The cursor following the wheel (or a pick the finger). */
    fun <T> following(): AnimationSpec<T> = zspring(0.16, 0.9)
}

/**
 * Type: Orbitron, the wide face from the wheel, for titles and lettering, and Oxanium for small
 * type that has to be read right (`plain`, `small`). Orbitron comes in one weight per mode:
 * Medium on black, a step heavier (SemiBold) on white, where thin strokes look thinner. The
 * font is variable; each weight is its own family here.
 */
object ZFont {
    /** A variable font drawn in `weight`, not in the lightest one it starts from. */
    @OptIn(androidx.compose.ui.text.ExperimentalTextApi::class)
    private fun family(font: Int, weight: FontWeight) =
        FontFamily(Font(font, weight, variationSettings = androidx.compose.ui.text.font.FontVariation.Settings(androidx.compose.ui.text.font.FontVariation.weight(weight.weight))))

    private val medium = family(R.font.orbitron_vf, FontWeight.Medium)
    private val semiBold = family(R.font.orbitron_vf, FontWeight.SemiBold)
    private val plainMedium = family(R.font.oxanium_vf, FontWeight.Medium)
    private val plainSemiBold = family(R.font.oxanium_vf, FontWeight.SemiBold)
    private val plainBold = family(R.font.oxanium_vf, FontWeight.Bold)

    val LocalHeavy = staticCompositionLocalOf { false }

    @Composable
    @ReadOnlyComposable
    fun family(): FontFamily = if (LocalHeavy.current) semiBold else medium

    private val plain = TextStyle(
        lineHeightStyle = LineHeightStyle(LineHeightStyle.Alignment.Center, LineHeightStyle.Trim.None),
    )

    /** `points` as text that doesn't follow the phone's text size (SwiftUI's fixedSize). */
    @Composable
    @ReadOnlyComposable
    fun fixed(points: Float): TextUnit = (points / LocalDensity.current.fontScale).sp

    @Composable
    @ReadOnlyComposable
    fun orbitron(size: Float, tracking: Float = 0f): TextStyle =
        plain.copy(fontFamily = family(), fontSize = fixed(size), letterSpacing = fixed(tracking))

    /** Reading text (was Inter). Follows the phone's text size, up to a point. */
    @Composable
    @ReadOnlyComposable
    fun inter(size: Float, tracking: Float = 0f): TextStyle {
        val scale = LocalDensity.current.fontScale.coerceAtMost(1.3f)
        return plain.copy(
            fontFamily = family(),
            fontSize = fixed(size * 0.8f * scale),
            letterSpacing = fixed(tracking),
        )
    }

    /** Oxanium: squared like Orbitron but with plainer letters and figures. A step heavier on white. */
    @Composable
    @ReadOnlyComposable
    private fun oxanium(strong: Boolean): FontFamily =
        if (strong) (if (LocalHeavy.current) plainBold else plainSemiBold) else if (LocalHeavy.current) plainSemiBold else plainMedium

    /**
     * Sentences and names: the setup guide, a track's artist, room correction's steps. Follows the
     * phone's text size, up to a point.
     */
    @Composable
    @ReadOnlyComposable
    fun plain(size: Float, strong: Boolean = false): TextStyle =
        plain.copy(fontFamily = oxanium(strong), fontSize = fixed(size * LocalDensity.current.fontScale.coerceAtMost(1.3f)))

    /**
     * Readouts, rows' details and notes. As wide as `mono` at the same size, and a quarter bigger
     * to look at.
     */
    @Composable
    @ReadOnlyComposable
    fun small(size: Float, strong: Boolean = false, tracking: Float = 0f): TextStyle =
        plain.copy(fontFamily = oxanium(strong), fontSize = fixed(size * 1.1f), letterSpacing = fixed(tracking))

    /** Lettering, on the wheel and over the cards (was SF Mono). */
    @Composable
    @ReadOnlyComposable
    fun mono(size: Float, tracking: Float = 0f): TextStyle =
        plain.copy(fontFamily = family(), fontSize = fixed(size * 0.86f), letterSpacing = fixed(tracking))
}

/**
 * Launch options, handy for screenshots, as intent extras:
 * `adb shell am start -n triangulate.zui/.MainActivity --es ZStartView eq --es ZShowDevices YES`.
 * Any extra may be given as a string; "YES", "true" and "1" are true.
 */
object LaunchOptions {
    private var extras: Map<String, String> = emptyMap()

    fun load(intent: Intent?) {
        val b = intent?.extras ?: return
        extras = b.keySet().associateWith { k ->
            @Suppress("DEPRECATION")
            b.get(k)?.toString() ?: ""
        }
    }

    fun string(key: String): String? = extras[key]
    fun bool(key: String): Boolean = extras[key]?.lowercase() in setOf("yes", "true", "1")
    fun double(key: String): Double? = extras[key]?.toDoubleOrNull()

    val startView: AppView
        get() = when (string("ZStartView")) {
            "input" -> AppView.Input
            "eq" -> AppView.Eq
            "mode" -> AppView.Mode
            else -> AppView.Play
        }

    val showDevices get() = bool("ZShowDevices")
    /**
     * `ZSetup product|use|ways|switches|power|speakers|buttons|pins` opens the setup guide there, for
     * the use in `ZSetupUse amplifier|usb|battery|stereoBattery` and, with `ZSetupTwoWay YES`, two ways.
     */
    val setup: triangulate.zui.model.SetupStep?
        get() = triangulate.zui.model.SetupStep.entries.firstOrNull { it.name.equals(string("ZSetup"), ignoreCase = true) }
    val setupPlan: triangulate.zui.model.SetupPlan
        get() = triangulate.zui.model.SetupPlan(
            triangulate.zui.model.SetupUse.entries.firstOrNull { it.name.equals(string("ZSetupUse"), ignoreCase = true) }
                ?: triangulate.zui.model.SetupUse.Amplifier,
            bool("ZSetupTwoWay"),
        )
    /** Opens the board sheet with its "More" menu showing, for screenshots. */
    val moreMenu get() = bool("ZMore")
    /** Stages a firmware update: ready, music, buttons, installing, restarting, installed, failed. */
    val update: String? get() = string("ZUpdate")
    /** Opens the room correction sheet, and starts measuring in it, for screenshots. */
    val showRoom get() = bool("ZShowRoom")
    val roomAutoStart get() = bool("ZRoomStart")
    /** `ZClamp clamped|further` says that the board lowered the speakers' levels. */
    val clamp get() = string("ZClamp")?.let { s ->
        triangulate.zui.model.ClampNotes.Note.entries.firstOrNull { it.name.equals(s, ignoreCase = true) }
    }
    /** `ZActivity on|standby|lost` puts the demo board in the notification. */
    val activity get() = string("ZActivity")?.let { s ->
        triangulate.zui.model.BoardGlance.Link.entries.firstOrNull { it.name.equals(s, ignoreCase = true) }
    }
    /** `ZMusic pair|off|joining|this|other` stages whose music the board has. */
    val music get() = string("ZMusic")?.let(triangulate.zui.model.MusicLink::fromWire)
    /** Starts with karaoke mode on, for screenshots. */
    val karaoke get() = bool("ZKaraoke")
    /** Starts in this output mode (stereo, mono or twoWay), for screenshots. */
    val output: triangulate.zui.model.ChannelMode?
        get() = triangulate.zui.model.ChannelMode.entries.firstOrNull { it.name.equals(string("ZOutput"), ignoreCase = true) }
    /** 0…1: stops a foldable's layout part way between open and part folded. */
    val folded: Float? get() = double("ZFolded")?.toFloat()?.coerceIn(0f, 1f)
    /**
     * `ZExpanded YES` starts pulled down and `ZExpanded NO` with the wheel, as does staging something
     * of the wheel's, or the pull itself. Null if nothing's staged: the app opens as it was last used.
     */
    val expanded: Boolean?
        get() = when {
            string("ZExpanded") != null -> bool("ZExpanded")
            pull != null || scrub || cursorProgress != null -> false
            demoTrack -> true
            else -> null
        }
    /** Shows the words about the click wheel, for screenshots. */
    val wheelHint get() = bool("ZWheelHint")
    /** Keeps the card's pull bar showing. */
    val showGrabber get() = bool("ZGrabber")
    /** Starts with the wheel scrubbing the track, for screenshots. */
    val scrub get() = bool("ZScrub")
    /** Keeps light mode's type at the dark mode's weight, for comparing. */
    val plainLight get() = bool("ZPlainLight")
    /** Shows the demo board's made-up track and cover instead of the phone's, for screenshots. */
    val demoTrack get() = bool("ZDemoTrack")
    /** Logs the display's corner radii and cutouts as read from the system, for checking. */
    val logCorners get() = bool("ZLogCorners")

    /** "center", "previous", "next", "playPause" or "menu". */
    val debugPress: String? get() = string("ZPress")

    /** Stages the wheel's part-turn toward its next click (-1…1), for screenshots of the row cursor. */
    val cursorProgress get() = double("ZCursor")
    /** Starts the Mode card's cursor on this row, for screenshots of the custom controls. */
    val modeCursor get() = double("ZModeCursor")?.toInt()
    /** Stages the cards part-way pulled down (0…1). */
    val pull get() = double("ZPull")?.toFloat()
    /** Stages a finger on the view switchers, in options from the shown view. */
    val pickFinger get() = double("ZPick")
    /** Stages a sideways pull on the cards, in points. */
    val pageDrag get() = double("ZPageDrag")?.toFloat()

    /** Stages the wheel's link status without a board, for screenshots. */
    val linkPreview: LinkStatus?
        get() = when (string("ZLink")) {
            "connected" -> LinkStatus.Connected
            "connecting" -> LinkStatus.Connecting
            "offline" -> LinkStatus.Offline
            else -> null
        }
}
