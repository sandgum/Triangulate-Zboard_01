// The glass click wheel, with the volume arc around its top (ClickWheel.swift).
//   Turn it: every click is exactly one step of whatever the screen shows, and each screen
//   sets how far apart the clicks are and how hard they feel (WheelFeel). Where clicks are far
//   apart the card's row cursor slides with the wheel (WheelMotion); there the wheel never
//   coasts, and landing on the last option plays the end stop as its click. On sliders, flick
//   it and it coasts on, still clicking and stepping, until it slows to a stop or hits an end
//   stop. Touch it to catch it. On the Play screen the volume arc turns exactly as far as the wheel.
//   Under the pulled card it has sunk out of reach and doesn't turn: the volume arc grows a knob
//   and is a slider.
//   Press its edges: it rocks toward your finger. The left and right keys skip tracks, or step
//   sideways through a card's own choices where it has them (SideKeys).
//   The centre: tap it for the screen's own action, named under the little capsule of view
//   icons on its face. Swipe from it and it opens into the menu capsule: each view's card shows
//   the moment you reach it, and the capsule closes when you let go.
//   The Triangulate mark at the top, with the link status under it, opens the board sheet.
// The lettering turns while music plays and coasts to a stop when it pauses.
package triangulate.zui.ui

import android.graphics.BlurMaskFilter
import android.provider.Settings
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.VectorConverter
import androidx.compose.animation.core.animate
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.requiredSize
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.layout.layout
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.draw.scale
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.BlurEffect
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.Paint
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.TileMode
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale as scaleBy
import androidx.compose.ui.graphics.nativePaint
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.setProgress
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import triangulate.zui.design.Glyph
import triangulate.zui.design.GlassKind
import androidx.compose.foundation.layout.fillMaxSize
import triangulate.zui.design.slotShape
import triangulate.zui.design.PillGlass
import com.kyant.backdrop.backdrops.rememberLayerBackdrop
import com.kyant.backdrop.backdrops.layerBackdrop
import com.kyant.backdrop.Backdrop
import triangulate.zui.design.Duo
import triangulate.zui.design.Haptics
import triangulate.zui.design.LaunchOptions
import triangulate.zui.design.LocalHaptics
import triangulate.zui.design.Palette
import triangulate.zui.design.RowCursor
import triangulate.zui.design.SlideTrack
import triangulate.zui.design.Symbol
import triangulate.zui.design.TriangulateLogo
import triangulate.zui.design.WheelTrack
import triangulate.zui.design.WheelMetrics
import triangulate.zui.design.Z
import triangulate.zui.design.ZFont
import triangulate.zui.design.animatedCursor
import triangulate.zui.design.drawSymbol
import triangulate.zui.design.glass
import triangulate.zui.design.mix
import triangulate.zui.design.placed
import triangulate.zui.design.slotHighlight
import triangulate.zui.design.zspring
import triangulate.zui.model.AppView
import triangulate.zui.model.WheelResult
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.asin
import kotlin.math.atan2
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin

/** What the wheel's left and right keys do on this card: skip tracks, or step through the card's own choices. */
sealed interface SideKeys {
    data object Tracks : SideKeys
    data class Arrows(val what: String) : SideKeys
}

enum class WheelKey { Center, Previous, Next, PlayPause, Menu }

/** How the wheel feels for what it's changing: how far apart its clicks are, and how hard. */
@Immutable
data class WheelFeel(
    /** Clicks in a full turn. */
    val clicks: Int,
    val strength: Strength,
    /** The card's row cursor follows the wheel between clicks, for clicks far apart. */
    val cursorFollows: Boolean = false,
    /** Clicks once the turn is past halfway to the next option, and the cursor snaps onto it. */
    val snapsAtHalf: Boolean = false,
    /** A flick keeps the wheel turning after the finger lets go. */
    val coasts: Boolean = true,
) {
    enum class Strength { Hard, Medium, Soft }

    /** The turn between clicks, in radians. */
    val detent: Double get() = 2 * PI / clicks

    companion object {
        /** A few options, like inputs or menu rows: firm, an option every 22.5°, no coasting. */
        val options = WheelFeel(16, Strength.Hard, cursorFollows = true, snapsAtHalf = true, coasts = false)
        /** EQ gain: closer and softer. */
        val eq = WheelFeel(24, Strength.Medium)
        /** Volume and LED brightness: 5° a click, so a 5% volume step turns the 100° arc as far as the wheel. */
        val fine = WheelFeel(72, Strength.Soft)
    }
}

/** How far the wheel has turned toward its next click, -1…1, for cards whose row cursor slides along. */
@Stable
class WheelMotion {
    var progress by mutableDoubleStateOf(0.0)
}

object ClickWheelSpec {
    const val RING_TEXT = "ZBOARD_01 · STEREO SPEAKER AMPLIFIER · BLUETOOTH & WI-FI"
    const val SPIN_SPEED = 6.0     // degrees a second: a turn a minute
    const val SPIN_RAMP = 1.4      // seconds to come up to speed, or to coast to a stop
    // Coast: how hard a flick must be to coast, how quickly it slows, when it stops (radians/s).
    const val FLING_MINIMUM = 4.0
    const val FLING_MAXIMUM = 20.0
    const val FRICTION = 4.0
    const val COAST_STOP = 1.0
    /** The centre button's diameter. */
    const val HUB_SIZE = 134f
    /** Inside this radius is the centre button: the wheel doesn't turn there. */
    const val HUB_RADIUS = HUB_SIZE / 2 + 2
}

/** The wheel's frame-by-frame state, kept out of Compose's so it can change every frame. */
private class WheelEngine {
    var frame = 0
    var lastClickFrame = -1
    var coastVelocity = 0.0         // radians a second
    var isCoasting = false
    var blockedDirection = 0
    var clock: Job? = null
    val isRunning get() = clock?.isActive == true
}

private class Drag(
    var angle: Double,
    var time: Long,
    val ignored: Boolean,
    var velocity: Double = 0.0,
    var pending: Double = 0.0,
    /** The finger is over the centre button, where the wheel holds still. */
    var overHub: Boolean = false,
)

/** A finger on the volume line. */
private class Slide(
    /**
     * What's between the finger's place along the line and the volume, since it can take hold
     * anywhere: the volume moves as far as the finger does, and never jumps to it.
     */
    val offset: Double,
    /** Where the knob is, between whole percents too. */
    val level: Double,
    /**
     * The step it last clicked at. Until the first click it's where the finger took hold, so the
     * next step either way clicks, and trembling about one doesn't click again.
     */
    val step: Double,
)

private enum class Target { None, Hub, Key }

/**
 * What the wheel and its arc are drawn by, in its view's points: a phone's `diameter`, and its
 * arc's room to either side with the card pulled; or a foldable's `stage`. A phone's stays the same through a pull, which only scales it, so what's
 * drawn by this alone isn't drawn again.
 */
@Immutable
private data class WheelFace(val stage: Duo.Wheel?, val diameter: Float, val labelRoom: Float) {
    val d = stage?.diameter ?: diameter
    /**
     * The size of the keys, strokes and lettering, against a 316-point wheel's: not the wheel's
     * own on a foldable, whose sunk wheel grows far more than its keys do.
     */
    val s = stage?.detail ?: (d / 316)
    val edge: Rect
    val corner: Float
    init {
        val (rect, radius) = stage?.outline ?: (Rect(0f, 0f, d, d) to d / 2)
        edge = rect
        corner = radius
    }
    val centre: Offset = edge.center
    /** What it turns, tilts and scales about, in the view it's drawn in: its own square, or a foldable's whole screen. */
    val pivot = (stage?.screen ?: Size(d, d)).let { TransformOrigin(centre.x / it.width, centre.y / it.height) }
    /** How far a foldable's wheel has flattened into a band. */
    val flat = (stage?.flat ?: 0f).coerceIn(0f, 1f)
    /** The band lies along the bottom. */
    val bottom = stage?.band?.bottom == true
    /** Set once a foldable's wheel turns as a band. */
    val band: Duo.Band? = stage?.band?.takeIf { flat >= 0.5f }
    /** Rocking and shaking, less on a wheel much bigger than its keys, and none on a band. */
    val calm = min(1f, s * 316 / d) * (1 - flat)
    /** Degrees clockwise: the mark, the lettering and the arc go round with a foldable's wheel as it sinks. */
    val turn = stage?.turn ?: 0.0
    /** The lettering fits in it, and stays a circle while the wheel stretches. */
    val across = min(edge.width, edge.height)

    /** The volume line's outline, outside the wheel's edge, and how big round it is. */
    val arcRadius = d / 2 + 14 * s
    private val track: WheelTrack by lazy(LazyThreadSafetyMode.NONE) { stage?.track(14 * s) ?: arc(50.0) }
    private fun arc(half: Double) =
        WheelTrack(Rect(centre, arcRadius), arcRadius, (180 - half) / 360, (180 + half) / 360)

    /**
     * Half the arc, in degrees, with the card pulled by `e`. As a phone's wheel grows and sinks its
     * ends draw in, so that they stay on the screen and in reach, with the labels over them.
     */
    fun half(e: Float): Double {
        if (stage != null) return stage.span / 2
        if (!labelRoom.isFinite()) return 50.0
        val outer = arcRadius + 21 * s              // the labels' outer edge, over the arc
        val fits = asin(min(1.0, (labelRoom / outer).toDouble())) * 180 / PI
        return 50 + (min(50.0, fits) - 50) * e
    }

    /** The volume line, with the card pulled by `e`. */
    fun track(e: Float): WheelTrack = if (stage != null || e <= 0) track else arc(half(e))
    /** Where the line runs, with room for its glow: a foldable's screen is a lot to blur. */
    val arcBox: Rect by lazy(LazyThreadSafetyMode.NONE) {
        val on = (0..24).map { track.point(track.from + (track.to - track.from) * it / 24) }
        Rect(on.minOf { it.x }, on.minOf { it.y }, on.maxOf { it.x }, on.maxOf { it.y }).inflate(30 * s)
    }
}

/**
 * Where the wheel's parts are now, worked out afresh as the card is pulled or a foldable folds.
 * Read, as `face` is, while laying out, drawing and touching, never while composing, so the wheel
 * moves without being built again. `keySpread` is a phone's.
 */
private class WheelPlaces(private val face: WheelFace, keySpread: Double, expansion: Float) {
    val e = expansion.coerceIn(0f, 1f)
    /** How far the volume line has become a slider, 0…1: over the last of the pull. */
    val sliding = ((e - 0.6f) / 0.4f).coerceIn(0f, 1f)
    val d = face.d
    val s = face.s
    val edge = face.edge
    val corner = face.corner
    val centre = face.centre
    val band = face.band
    /**
     * The wheel turns, and its centre and mark take touches: not in the expanded mode. Sunk, its
     * volume line is a slider instead.
     */
    val atRest = e < 0.5f
    /** How much of the centre and the mark shows. A foldable's keys cross the middle on their way, so they go sooner. */
    val shown = if (face.stage == null) 1 - e else max(0f, 1 - 4 * e)
    /** How much of the lettering does. A foldable's wheel grows far past its size, and loses it sooner, before it's huge. */
    val lettering = if (face.stage == null) 1 - e else max(0f, 1 - 2.5f * e)
    val menuWidth = d - 44 * s

    /** Previous, next and play. */
    val keys: List<Offset> = face.stage?.keys ?: run {
        fun polar(deg: Double, r: Float) = Offset(d / 2 + r * cos(deg * PI / 180).toFloat(), d / 2 + r * sin(deg * PI / 180).toFloat())
        fun along(a0: Double, a1: Double): Offset {
            val r0 = d / 2 - 48 * s
            val r1 = d / 2 - WheelMetrics.SIDE_KEY_INSET * s
            return polar(a0 + (a1 - a0) * e, r0 + (r1 - r0) * e)
        }
        listOf(
            along(180.0, 270 - keySpread), along(0.0, -90 + keySpread),
            Offset(d / 2, (d - 48 * s) + (WheelMetrics.PLAY_KEY_INSET * s - (d - 48 * s)) * e),
        )
    }

    /** The mark, at the wheel's top, inside the lettering. */
    val logo: Offset = (face.across / 2 - 55 * s).let { up ->
        val turn = face.turn * PI / 180
        centre + Offset((up * sin(turn)).toFloat(), (-up * cos(turn)).toFloat())
    }

    /** On the wheel, or within a finger's slack of its edge. */
    fun contains(p: Offset): Boolean {
        val x = abs(p.x - centre.x) - (edge.width / 2 - corner)
        val y = abs(p.y - centre.y) - (edge.height / 2 - corner)
        return hypot(max(x, 0f), max(y, 0f)) + min(max(x, y), 0f) - corner < 12
    }

    fun at(k: WheelKey): Offset? = when (k) {
        WheelKey.Previous -> keys[0]
        WheelKey.Next -> keys[1]
        WheelKey.PlayPause -> keys[2]
        WheelKey.Menu -> if (atRest) logo else null
        WheelKey.Center -> null
    }

    /** How far round the finger is, in radians clockwise from the right. */
    fun angle(p: Offset): Double = atan2((p.y - centre.y).toDouble(), (p.x - centre.x).toDouble())

    val track: WheelTrack by lazy(LazyThreadSafetyMode.NONE) { face.track(e) }

    /** How far round the volume line a finger at `p` is, wherever it is across it. */
    private fun beside(p: Offset): Double = when {
        band == null -> track.toward(p)
        band.bottom -> track.topSide(p.x)
        else -> track.leftSide(p.y)
    }

    /** The volume a finger at `p` is level with: past 0 and 100 beyond the line's ends. */
    fun volume(p: Offset): Double = (beside(p) - track.from) / (track.to - track.from) * 100

    /** A finger at `p` takes hold of the slider: it's near the line, and not on a key. */
    fun onSlider(p: Offset): Boolean {
        if (e < 0.95f || keys.any { (p - it).getDistance() < 22 * s }) return false
        val on = track.point(beside(p).coerceIn(track.from, track.to))
        return (p - on).getDistance() < 20 * s
    }
}

/**
 * `size` points big, its middle at `at` in its parent, scaled by `scale` and as opaque as `shown`:
 * what's in it is set once, and only its layer moves. At nothing, it isn't there.
 */
private fun Modifier.pinned(size: Size, at: () -> Offset, scale: () -> Float, shown: () -> Float = { 1f }): Modifier =
    layout { measurable, _ ->
        val p = measurable.measure(Constraints.fixed(size.width.dp.roundToPx(), size.height.dp.roundToPx()))
        layout(0, 0) { if (shown() > 0) p.place(0, 0) }
    }.graphicsLayer {
        val o = at()
        translationX = (o.x - size.width / 2).dp.roundToPx().toFloat()
        translationY = (o.y - size.height / 2).dp.roundToPx().toFloat()
        scaleX = scale()
        scaleY = scaleX
        alpha = shown()
        // Without a layer of its own, which would cut a shadow off square, and blur what's scaled up.
        compositingStrategy = CompositingStrategy.ModulateAlpha
    }

@Composable
fun ClickWheel(
    view: AppView,
    onView: (AppView) -> Unit,
    diameter: Float,
    centerAction: String,
    isPlaying: Boolean,
    volume: Int,
    accessibilityValue: String,
    onRotate: (Int) -> WheelResult,
    /** The volume line, which is a slider once the wheel has sunk, has been moved to this. */
    onVolume: (Int) -> Unit,
    onCenter: () -> Unit,
    onPrevious: () -> Unit,
    onNext: () -> Unit,
    onPlayPause: () -> Unit,
    modifier: Modifier = Modifier,
    /** The volume arc's labels sit over the arc's ends, running inward, instead of beyond them. */
    arcLabelsInward: Boolean = false,
    feel: WheelFeel = WheelFeel.fine,
    sideKeys: SideKeys = SideKeys.Tracks,
    /** Turning the wheel changes the volume on this screen. When false the arc greys out. */
    volumeLive: Boolean = true,
    volumePerClick: Double = 5.0,
    /** Brightens the volume arc while the volume is being changed. */
    volumeActive: Boolean = false,
    /** A real board is connected (the mark glows), or a connection is under way (it breathes). */
    linked: Boolean = false,
    linking: Boolean = false,
    linkStatus: String = "",
    motion: WheelMotion? = null,
    /**
     * The expanded card mode, 0…1: the wheel has sunk so only its top shows. The centre, the
     * mark and the lettering fade away, play moves up to where the mark was, and the side keys
     * travel round the wheel toward the top, `keySpread` degrees either side of it. It changes
     * every frame of a pull, so, like `stage`, it's only read while laying out and drawing.
     */
    expansion: () -> Float = { 0f },
    keySpread: Double = 30.0,
    /** Expanded, how far out sideways from the centre the arc's labels may reach and still be on the screen. */
    arcLabelRoom: Float = Float.POSITIVE_INFINITY,
    /**
     * A foldable's wheel (see `Duo`), drawn in place on the whole screen, in its points. Null on
     * every other phone, where the wheel has a frame of its own.
     */
    stage: (() -> Duo.Wheel)? = null,
    /** The same wheel at rest: the sizes its lettering, mark and menu are set at. */
    rest: Duo.Wheel? = null,
    onMenu: () -> Unit = {},
    /** The wheel has come to rest with no finger on it: a screen that holds a change back sends it now. */
    onRest: () -> Unit = {},
) {
    val z = Z.colors
    val haptics = LocalHaptics.current
    val density = LocalDensity.current.density
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val reduceMotion = remember {
        Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f
    }

    // At rest: its size, and its details' (the keys, strokes and lettering) against a 316-point wheel's.
    val d = rest?.diameter ?: diameter
    val s = rest?.detail ?: (d / 316)
    /** The view the wheel is drawn in: its own square, or a foldable's whole screen. */
    val room = rest?.screen ?: Size(d, d)

    // Where everything is now. Nothing here reads it while composing.
    val stageNow by rememberUpdatedState(stage)
    val diameterNow by rememberUpdatedState(diameter)
    val spreadNow by rememberUpdatedState(keySpread)
    val expansionNow by rememberUpdatedState(expansion)
    val roomNow by rememberUpdatedState(arcLabelRoom)
    val face by remember { derivedStateOf { WheelFace(stageNow?.invoke(), diameterNow, roomNow) } }
    val places by remember { derivedStateOf { WheelPlaces(face, spreadNow, expansionNow()) } }

    // Callbacks read from the gesture's coroutine: always the latest.
    val rotateNow by rememberUpdatedState(onRotate)
    val volumeTo by rememberUpdatedState(onVolume)
    val volumeNow by rememberUpdatedState(volume)
    val volumeStep by rememberUpdatedState(volumePerClick)
    val centerNow by rememberUpdatedState(onCenter)
    val previousNow by rememberUpdatedState(onPrevious)
    val nextNow by rememberUpdatedState(onNext)
    val playNow by rememberUpdatedState(onPlayPause)
    val menuNow by rememberUpdatedState(onMenu)
    val restNow by rememberUpdatedState(onRest)
    val viewNow by rememberUpdatedState(view)
    val onViewNow by rememberUpdatedState(onView)
    val feelNow by rememberUpdatedState(feel)
    val motionNow by rememberUpdatedState(motion)

    // Turning
    val engine = remember { WheelEngine() }
    val follow = remember { mutableDoubleStateOf(0.0) }      // lettering, turned by the finger and the coast
    val accum = remember { mutableDoubleStateOf(0.0) }       // radians turned that haven't clicked yet
    var drag by remember { mutableStateOf<Drag?>(null) }
    var settleJob by remember { mutableStateOf<Job?>(null) }
    val shake = remember { Animatable(0f) }                  // nudge when you hit an end stop
    val light = remember { Animatable(Offset(0.3f, 0.25f), Offset.VectorConverter) }
    val touchShown = remember { Animatable(0f) }
    var touch by remember { mutableStateOf<Offset?>(null) }  // where the finger is, while turning (unit)
    var pressedKey by remember { mutableStateOf<WheelKey?>(null) }
    var touchDown by remember { mutableStateOf(false) }
    var turnedThisTouch by remember { mutableStateOf(false) }
    var caughtAt by remember { mutableStateOf(0L) }
    /** Something turned since the wheel last rested: it owes the screen an `onRest`. */
    var unrested by remember { mutableStateOf(false) }

    // The volume line, as a slider
    var slide by remember { mutableStateOf<Slide?>(null) }

    // Centre menu
    var menuOpen by remember { mutableStateOf(false) }
    var menuTrack by remember { mutableStateOf<SlideTrack?>(null) }

    fun now() = System.nanoTime() / 1_000_000

    fun setPressed(k: WheelKey?) {
        val old = pressedKey
        if (k == old) return
        pressedKey = k
        if (k != null) {
            // A press that caught a coast has had its one haptic from the catch.
            if (now() - caughtAt > 150) haptics?.play(Haptics.Kind.Press)
        } else if (old != null) {
            haptics?.play(Haptics.Kind.Release)
        }
    }

    fun publish() {
        val f = feelNow
        motionNow?.progress = if (f.cursorFollows) (accum.doubleValue / f.detent).coerceIn(-1.0, 1.0) else 0.0
    }

    fun animateAccum(target: Double) {
        settleJob?.cancel()
        val from = accum.doubleValue
        settleJob = scope.launch {
            animate(from.toFloat(), target.toFloat(), animationSpec = tween(200, easing = FastOutSlowInEasing)) { v, _ ->
                accum.doubleValue = v.toDouble()
                publish()
            }
        }
    }

    /** Turns the lettering, and the part-click the arc shows, by `d` radians. Clicks come after. */
    fun turn(by: Double) {
        settleJob?.cancel()
        follow.doubleValue += by * 180 / PI
        accum.doubleValue += by
        publish()
    }

    fun clickDue(): Int {
        val f = feelNow
        val x = accum.doubleValue / f.detent
        if (f.snapsAtHalf) return if (x > 0.5) 1 else if (x < -0.5) -1 else 0
        return if (x >= 1) 1 else if (x <= -1) -1 else 0
    }

    /** The end stop: a thud and a little shake, once per push against it. */
    fun hitEnd(direction: Int) {
        if (engine.blockedDirection == direction) return
        engine.blockedDirection = direction
        haptics?.play(Haptics.Kind.Bump)
        scope.launch {
            shake.animateTo(-direction * 2.5f, zspring(0.12, 0.4))
            delay(100)
            shake.animateTo(0f, zspring(0.45, 0.35))
        }
    }

    /** Plays at most one click a frame from what's been turned: one click, one step, one haptic. */
    fun clickOnce() {
        val f = feelNow
        val detent = f.detent
        val direction = clickDue()
        if (direction == 0 || engine.lastClickFrame == engine.frame) return
        engine.lastClickFrame = engine.frame

        val result = rotateNow(direction)
        if (result.moved) {
            if (f.snapsAtHalf) accum.doubleValue = 0.0 else accum.doubleValue -= direction * detent
            publish()
            unrested = true
        }
        when (result) {
            WheelResult.Moved -> {
                haptics?.play(
                    when (f.strength) {
                        WheelFeel.Strength.Hard -> Haptics.Kind.ClickHard
                        WheelFeel.Strength.Medium -> Haptics.Kind.ClickMedium
                        WheelFeel.Strength.Soft -> Haptics.Kind.ClickSoft
                    },
                )
                engine.blockedDirection = 0
            }
            WheelResult.MovedToEnd -> {
                // The last option: its click is the end stop too, so one thud plays.
                engine.isCoasting = false
                hitEnd(direction)
            }
            WheelResult.Blocked -> {
                // An end stop: one thud, the coast ends, and the turn past the stop is dropped.
                engine.isCoasting = false
                hitEnd(direction)
                val a = accum.doubleValue
                animateAccum(if (f.snapsAtHalf) direction * min(abs(a), 0.5 * detent) else a.rem(detent))
            }
            WheelResult.Ignored -> {
                engine.isCoasting = false
                val a = accum.doubleValue
                accum.doubleValue = if (f.snapsAtHalf) direction * min(abs(a), 0.5 * detent) else a.rem(detent)
                publish()
            }
        }
    }

    /** Lets a part-turned click spring back, so the arc rests on the real value and the cursor on its option. */
    fun settle() {
        engine.blockedDirection = 0
        if (accum.doubleValue != 0.0) animateAccum(0.0)
    }

    /** Tells the screen the wheel is at rest, once per turn. */
    fun restIfStill() {
        if (!unrested || drag != null || touchDown || engine.isCoasting) return
        unrested = false
        restNow()
    }

    /** Runs the wheel frame by frame while a finger is on it, it coasts, or clicks are banked. */
    fun runClock() {
        if (engine.isRunning) return
        engine.clock = scope.launch {
            var last = 0L
            while (isActive) {
                val t = androidx.compose.runtime.withFrameNanos { it }
                val dt = if (last == 0L) 1.0 / 60 else min((t - last) / 1e9, 1.0 / 20)
                last = t
                engine.frame += 1
                if (engine.isCoasting) {
                    engine.coastVelocity *= exp(-ClickWheelSpec.FRICTION * dt)
                    turn(engine.coastVelocity * dt)
                    if (abs(engine.coastVelocity) < ClickWheelSpec.COAST_STOP) engine.isCoasting = false
                }
                clickOnce()
                val banked = clickDue() != 0
                if (drag == null && !engine.isCoasting && !banked) {
                    settle()
                    restIfStill()
                    break
                }
            }
        }
    }

    fun dropBanked() {
        accum.doubleValue = accum.doubleValue.rem(feelNow.detent)
        publish()
    }

    /** A finger stops a coasting wheel: one soft haptic, unless a key press plays its own. */
    fun catchCoast(felt: Boolean = true) {
        engine.isCoasting = false
        if (felt) {
            caughtAt = now()
            haptics?.play(Haptics.Kind.Catch)
        }
        dropBanked()
    }

    /** Ends any coast and forgets clicks not yet played, for a new screen or a new feel. */
    fun stopTurning() {
        engine.isCoasting = false
        engine.blockedDirection = 0
        settleJob?.cancel()
        accum.doubleValue = 0.0
        motionNow?.progress = 0.0
        engine.clock?.cancel()
        engine.clock = null
        if (drag != null) runClock()
        if (unrested) {
            unrested = false
            restNow()
        }
    }

    fun fire(key: WheelKey) {
        // A press always acts, unless it was really the end of a turn.
        if (turnedThisTouch) return
        when (key) {
            WheelKey.Center -> centerNow()
            WheelKey.Previous -> previousNow()
            WheelKey.Next -> nextNow()
            WheelKey.PlayPause -> playNow()
            WheelKey.Menu -> menuNow()
        }
    }

    // A turn belongs to the screen, and the feel, it started on.
    LaunchedEffect(view, feel) { stopTurning() }
    LaunchedEffect(Unit) { snapshotFlow { places.atRest }.drop(1).collect { stopTurning() } }
    LaunchedEffect(Unit) {
        when (LaunchOptions.debugPress) {
            "center" -> menuOpen = true
            "previous" -> pressedKey = WheelKey.Previous
            "next" -> pressedKey = WheelKey.Next
            "playPause" -> pressedKey = WheelKey.PlayPause
            "menu" -> pressedKey = WheelKey.Menu
        }
        LaunchOptions.pickFinger?.let { off -> menuTrack = SlideTrack(view.ordinal.toDouble()).move(view.ordinal + off) }
    }

    // MARK: Lettering spin, integrated from a speed that ramps between 0 and SPIN_SPEED.
    // Faded out, the lettering needn't turn: its clock stops until it's back.

    val spin = remember { Spin() }
    val spinAngle = remember { mutableFloatStateOf(0f) }
    LaunchedEffect(isPlaying) {
        spin.set(isPlaying && !reduceMotion)
        // Keep the clock running while it plays, or coasts to a stop.
        while (isActive) {
            if (places.lettering <= 0f) snapshotFlow { places.lettering > 0f }.first { it }
            val t = androidx.compose.runtime.withFrameNanos { it }
            spinAngle.floatValue = spin.angle(t).toFloat()
            if (!isPlaying && spin.settled(t)) break
        }
    }

    // MARK: The gesture: every touch on the wheel, its keys and its centre. It reads the wheel's
    // places as the finger moves, so a wheel that's still settling into place can be turned.

    val gesture = Modifier.pointerInput(density) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false)
            val p0 = down.position / density
            // A foldable's wheel has the whole screen for its view: only its own touches count.
            if (!places.contains(p0) || places.onSlider(p0)) return@awaitEachGesture
            // Every touch starts afresh: it catches a coast, and hasn't turned anything yet.
            touchDown = true
            turnedThisTouch = false
            val onHub = places.let { (p0 - it.centre).getDistance() < ClickWheelSpec.HUB_RADIUS * it.s }
            if (engine.isCoasting && !onHub) catchCoast()

            var target = Target.None
            var key: WheelKey? = null
            if (places.let { it.atRest && (p0 - it.centre).getDistance() < ClickWheelSpec.HUB_SIZE * it.s / 2 }) {
                target = Target.Hub
                if (engine.isCoasting) catchCoast(felt = false)   // the press's haptic is enough
                setPressed(WheelKey.Center)
            } else {
                for (k in listOf(WheelKey.Previous, WheelKey.Next, WheelKey.PlayPause, WheelKey.Menu)) {
                    val at = places.at(k) ?: continue
                    val size = places.s
                    val hit = if (k == WheelKey.Menu) abs(p0.x - at.x) < 33 * size && abs(p0.y - at.y) < 23 * size
                    else (p0 - at).getDistance() < 24 * size
                    if (hit) {
                        target = Target.Key
                        key = k
                        setPressed(k)
                        break
                    }
                }
            }
            var menuMoved = false
            var ended = false
            while (!ended) {
                val event = awaitPointerEvent()
                val ch = event.changes.firstOrNull { it.id == down.id } ?: break
                val p = ch.position / density
                if (!ch.pressed) {
                    ended = true
                    break
                }
                ch.consume()
                if (target == Target.Hub) {
                    if (!menuMoved && (p - p0).getDistance() > 10) {
                        menuMoved = true
                        menuOpen = true
                    }
                    if (!menuMoved) continue
                    val along = places.let { (p.x - (it.centre.x - it.menuWidth / 2)) / (it.menuWidth / 4) }
                    val f = along.toDouble() - 0.5
                    menuTrack = menuTrack?.move(f) ?: SlideTrack(f)
                    val slot = floor(along).toInt()
                    val v = AppView.of(slot.coerceIn(0, AppView.entries.size - 1))
                    if (v != null && v != viewNow) {
                        haptics?.play(Haptics.Kind.ClickHard)
                        onViewNow(v)
                    }
                    continue
                }
                // A key cancels once the finger leaves it.
                if (target == Target.Key && key != null && pressedKey == key) {
                    val at = places.at(key)
                    if (at == null || (p - at).getDistance() > 44 * places.s) setPressed(null)
                }
                // Turning: from 6 points of movement, if it started on the ring.
                if (drag == null) {
                    if ((p - p0).getDistance() < 6) continue
                    val onRing = places.let {
                        val r = (p0 - it.centre).getDistance()
                        it.atRest && r > ClickWheelSpec.HUB_RADIUS * it.s && r < it.d / 2 + 12
                    }
                    drag = Drag(places.angle(p0), ch.uptimeMillis, ignored = !onRing)
                    if (onRing) {
                        turnedThisTouch = true
                        if (target == Target.Key) setPressed(null)
                        runClock()
                    }
                }
                val t = drag ?: continue
                if (t.ignored || !places.atRest) continue
                val a = places.angle(p)
                if (places.let { (p - it.centre).getDistance() < ClickWheelSpec.HUB_RADIUS * it.s }) {
                    // Over the centre button the wheel holds still. Coming onto it, a part-turned
                    // click springs back, so the cursor settles on its option.
                    if (!t.overHub) settle()
                    t.overHub = true
                    t.angle = a
                    t.velocity = 0.0
                    t.pending = 0.0
                    t.time = ch.uptimeMillis
                    continue
                }
                t.overHub = false
                var dA = a - t.angle
                if (dA > PI) dA -= 2 * PI else if (dA < -PI) dA += 2 * PI
                t.angle = a
                t.pending += dA
                val dt = (ch.uptimeMillis - t.time) / 1000.0
                if (dt > 0.004) {
                    t.velocity = t.velocity * 0.5 + (t.pending / dt) * 0.5
                    t.pending = 0.0
                    t.time = ch.uptimeMillis
                }
                val u = places.edge.let { Offset((p.x - it.left) / it.width, (p.y - it.top) / it.height) }
                touch = u
                scope.launch { light.animateTo(u, zspring(0.22, 0.8)) }
                scope.launch { touchShown.animateTo(1f, zspring(0.22, 0.8)) }
                turn(dA)
                clickOnce()
            }

            // The finger lifted (or the touch was taken away).
            val upAt = now()
            when (target) {
                Target.Hub -> {
                    setPressed(null)
                    if (menuMoved) {
                        menuOpen = false
                        menuTrack = null
                    } else if (ended) {
                        fire(WheelKey.Center)
                    }
                }
                Target.Key -> {
                    if (pressedKey == key && key != null) {
                        setPressed(null)
                        if (ended) fire(key)
                    }
                }
                Target.None -> Unit
            }
            drag?.let { t ->
                if (!t.ignored) {
                    val fresh = upAt - t.time < 80
                    val v = if (fresh) t.velocity else 0.0
                    if (feelNow.coasts && abs(v) > ClickWheelSpec.FLING_MINIMUM &&
                        engine.blockedDirection != (if (v > 0) 1 else -1)
                    ) {
                        engine.coastVelocity = v.coerceIn(-ClickWheelSpec.FLING_MAXIMUM, ClickWheelSpec.FLING_MAXIMUM)
                        engine.isCoasting = true
                    }
                }
            }
            touch = null
            scope.launch { touchShown.animateTo(0f, zspring(0.45, 0.7)) }
            drag = null
            touchDown = false
            runClock()
            restIfStill()
        }
    }

    // MARK: The volume slider, once the wheel has sunk. Its line runs outside a phone's wheel, so
    // it's felt for in the whole of the view, before the wheel and its keys.

    val slider = Modifier.pointerInput(density) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
            val corner = face.let { if (it.stage == null) Offset(4 * it.s, 22 * it.s) else Offset.Zero }
            val p0 = down.position / density - corner
            if (!places.onSlider(p0)) return@awaitEachGesture
            down.consume()
            engine.blockedDirection = 0
            val v0 = volumeNow.toDouble()
            slide = Slide(v0 - places.volume(p0), v0, v0 / volumeStep)
            try {
                while (true) {
                    val event = awaitPointerEvent(PointerEventPass.Initial)
                    val ch = event.changes.firstOrNull { it.id == down.id } ?: break
                    ch.consume()
                    if (!ch.pressed) break
                    val was = slide ?: break
                    // As far along the line as the finger went, from wherever it took hold, with the
                    // wheel's soft click every step and its thud at either end.
                    val to = places.volume(ch.position / density - corner) + was.offset
                    val level = to.coerceIn(0.0, 100.0)
                    if (level == was.level && to == level) continue
                    var step = was.step
                    if (level.roundToInt() != volumeNow) volumeTo(level.roundToInt())
                    if (to >= 100 || to <= 0) {
                        step = level / volumeStep
                        hitEnd(if (to >= 100) 1 else -1)
                    } else {
                        engine.blockedDirection = 0
                        val up = floor(level / volumeStep)
                        val back = ceil(level / volumeStep)
                        if (up > step || back < step) {
                            step = if (up > step) up else back
                            haptics?.play(Haptics.Kind.ClickSoft)
                        }
                    }
                    slide = Slide(was.offset, level, step)
                }
            } finally {
                slide = null
            }
        }
    }

    // MARK: Tilt: pressing an edge rocks the wheel toward it; turning tilts it toward the finger.

    val tiltPoint: Offset? = when (pressedKey) {
        WheelKey.Menu -> Offset(0.5f, 0.12f)
        WheelKey.Previous -> Offset(0.12f, 0.5f)
        WheelKey.Next -> Offset(0.88f, 0.5f)
        WheelKey.PlayPause -> Offset(0.5f, 0.88f)
        else -> touch
    }
    val tiltStrength = if (pressedKey != null && pressedKey != WheelKey.Center) 7f else 3.5f
    var tx = 0f
    var ty = 0f
    tiltPoint?.let {
        val nx = (it.x - 0.5f) * 2
        val ny = (it.y - 0.5f) * 2
        val m = min(1f, hypot(nx, ny))
        if (m > 0.02f) {
            val deg = tiltStrength * m
            // The edge under the finger goes in, away from you.
            tx = -ny / m * deg
            ty = nx / m * deg
        }
    }
    val tiltX by animateFloatAsState(tx, zspring(0.3, 0.5), label = "tiltX")
    val tiltY by animateFloatAsState(ty, zspring(0.3, 0.5), label = "tiltY")
    val pressScale by animateFloatAsState(if (pressedKey == WheelKey.Center) 0.985f else 1f, zspring(0.3, 0.5), label = "hub")

    val turned = Modifier.semantics {
        contentDescription = "Click wheel"
        stateDescription = accessibilityValue
        customActions = listOf(
            CustomAccessibilityAction("Turn clockwise") { rotateNow(1); restNow(); true },
            CustomAccessibilityAction("Turn anticlockwise") { rotateNow(-1); restNow(); true },
            CustomAccessibilityAction(centerAction.lowercase().replaceFirstChar { it.uppercase() }) { fire(WheelKey.Center); true },
        )
    }

    // Room for every letter of the arc's labels, which are measured one by one as they're drawn.
    val textMeasurer = rememberTextMeasurer(cacheSize = 64)

    // The wheel, with its arc's band on top; or on a foldable, in its place on the screen.
    val wheelUnder = rememberLayerBackdrop()
    val frame = if (stage == null) Modifier.requiredSize((d + 8 * s).dp, (d + 22 * s).dp)
    else Modifier.requiredSize(room.width.dp, room.height.dp)
    Box(modifier.then(frame).then(slider)) {
        Box(
            Modifier
                .offset(if (stage == null) (4 * s).dp else 0.dp, if (stage == null) (22 * s).dp else 0.dp)
                .requiredSize(room.width.dp, room.height.dp)
                .graphicsLayer {
                    val w = face
                    transformOrigin = w.pivot
                    // At an end stop a band has nowhere to turn, so it slides along itself.
                    val slide = shake.value * 1.5f * w.flat * this.density
                    if (w.bottom) translationX = -slide else translationY = slide
                    scaleX = pressScale
                    scaleY = pressScale
                    rotationX = tiltX * w.calm
                    rotationY = tiltY * w.calm
                    cameraDistance = 6f * this.density * w.d
                }
                .then(gesture),
        ) {
            // The end stop's shake turns everything but the glass, which stays square to the
            // screen. The arc is part of the wheel, and shakes with it.
            val swing = Modifier.matchParentSize().graphicsLayer {
                transformOrigin = face.pivot
                rotationZ = shake.value * face.calm
            }
            // The wheel itself, recorded for the glass of its menu over the middle.
            Box(Modifier.matchParentSize().layerBackdrop(wheelUnder)) {
                WheelBody({ face }, z, lightAt = { light.value }, touchShown = { touchShown.value })
                Box(swing) {
                    // The lettering round the face, turning while music plays.
                    RingLettering(
                        face = { face }, shown = { places.lettering }, base = rest?.rest ?: d, z = z, textMeasurer = textMeasurer,
                        angle = { spinAngle.floatValue + follow.doubleValue.toFloat() + face.turn.toFloat() },
                    )
                    LogoKey(
                        places = { places }, s = s, linked = linked, linking = linking, linkStatus = linkStatus,
                        pressed = pressedKey == WheelKey.Menu,
                    )
                    val sideGlyphPrev = if (sideKeys == SideKeys.Tracks) Glyph.Back else Glyph.Left
                    val sideGlyphNext = if (sideKeys == SideKeys.Tracks) Glyph.Forward else Glyph.Right
                    // As big as they get: sunk, a foldable's grow.
                    val keyDetail = if (rest == null) s else max(s, Duo.SUNK_DETAIL)
                    WheelKeyView(sideGlyphPrev, { places.keys[0] }, keyDetail, { face }, pressedKey == WheelKey.Previous, hidden = menuOpen)
                    WheelKeyView(sideGlyphNext, { places.keys[1] }, keyDetail, { face }, pressedKey == WheelKey.Next, hidden = menuOpen)
                    PlayKeyView({ places.keys[2] }, keyDetail, { face }, isPlaying, pressedKey == WheelKey.PlayPause)
                }
            }
            // Over the wheel, though beside it: under, the wheel's shadow would dull it.
            Box(swing) {
                VolumeArc(
                    places = { places }, face = { face }, slide = { slide?.level }, labelsInward = arcLabelsInward,
                    accum = { accum.doubleValue }, feel = feel, volume = volume, volumeLive = volumeLive,
                    volumePerClick = volumePerClick, volumeActive = volumeActive, textMeasurer = textMeasurer, z = z,
                )
            }
            CenterMenu(
                places = { places }, d = d, s = s, z = z, view = view, centerAction = centerAction, menuOpen = menuOpen,
                menuTrack = menuTrack, under = wheelUnder,
            )
            // The wheel as TalkBack finds it: where it is, and turned a click at a time.
            // Once it has sunk, its volume slider.
            WheelAsRead({ places }, { face.arcBox }, turned, volume, volumePerClick, { volumeTo(it) })
        }
    }
}

/** What TalkBack finds: the wheel, `turned`; or sunk, its volume slider. */
@Composable
private fun WheelAsRead(
    places: () -> WheelPlaces, line: () -> Rect, turned: Modifier, volume: Int, step: Double, onVolume: (Int) -> Unit,
) {
    val sunk by remember { derivedStateOf { !places().atRest } }
    if (!sunk) {
        Box(Modifier.placed { places().edge }.then(turned))
        return
    }
    Box(
        Modifier.placed { line() }.semantics {
            contentDescription = "Volume"
            stateDescription = "$volume percent"
            progressBarRangeInfo = ProgressBarRangeInfo(volume.toFloat(), 0f..100f, (100 / step).roundToInt() - 1)
            setProgress { onVolume(it.roundToInt().coerceIn(0, 100)); true }
        },
    )
}

/** The lettering's spin: a speed that ramps between 0 and SPIN_SPEED, integrated. */
private class Spin {
    private var anchor = 0.0
    private var since = System.nanoTime()
    private var from = 0.0
    private var to = 0.0

    private fun speed(t: Long): Double {
        val tau = max(0.0, (t - since) / 1e9)
        return from + (to - from) * min(1.0, tau / ClickWheelSpec.SPIN_RAMP)
    }

    fun angle(t: Long): Double {
        val ramp = ClickWheelSpec.SPIN_RAMP
        val tau = max(0.0, (t - since) / 1e9)
        if (tau < ramp) return anchor + from * tau + (to - from) * tau * tau / (2 * ramp)
        return anchor + (from + to) * ramp / 2 + to * (tau - ramp)
    }

    fun settled(t: Long) = to == 0.0 && (t - since) / 1e9 > ClickWheelSpec.SPIN_RAMP + 0.1

    fun set(playing: Boolean) {
        val t = System.nanoTime()
        anchor = angle(t).rem(360.0)
        from = speed(t)
        to = if (playing) ClickWheelSpec.SPIN_SPEED else 0.0
        since = t
    }
}

// MARK: - The wheel's body

/** An inner shadow along the wheel's edge: what's outside it moved by `dx`, `dy`, blurred, inside it. */
private fun DrawScope.innerShadow(r: Float, color: Color, blur: Float, dx: Float, dy: Float) {
    val edge = Rect(Offset.Zero, size)
    clipPath(Path().apply { addRoundRect(RoundRect(edge, CornerRadius(r))) }) {
        drawIntoCanvas { canvas ->
            val wide = blur * 4 + abs(dy) + abs(dx)
            val paint = Paint().apply {
                this.color = color
                style = androidx.compose.ui.graphics.PaintingStyle.Stroke
                strokeWidth = wide
            }
            paint.nativePaint.maskFilter = BlurMaskFilter(max(0.5f, blur), BlurMaskFilter.Blur.NORMAL)
            val out = edge.translate(dx, dy).inflate(wide / 2)
            canvas.drawRoundRect(out.left, out.top, out.right, out.bottom, r + wide / 2, r + wide / 2, paint)
        }
    }
}

/**
 * The wheel itself: its body, the light under the finger, its face of glass, and its rim. Where
 * it has stretched into a band, down the right edge or along the bottom, its rim runs off the
 * screen on its outer sides.
 */
@Composable
private fun WheelBody(face: () -> WheelFace, z: Palette, lightAt: () -> Offset, touchShown: () -> Float) {
    val body = rememberLayerBackdrop()
    Box(Modifier.placed { face().edge }) {
        Canvas(Modifier.matchParentSize().layerBackdrop(body)) {
            val w = face()
            val d = w.d
            val s = w.s
            val flat = w.flat
            val bottom = w.bottom
            val px = size.width / w.edge.width
            val r = min(w.corner * px, size.minDimension / 2)
            // Its drop shadow: under a wheel, and toward the card from a band.
            drawIntoCanvas { canvas ->
                val paint = Paint().apply { color = Color.Black }
                val toCard = -12 * s * flat
                paint.nativePaint.apply {
                    isAntiAlias = true
                    setShadowLayer(
                        25 * s * px, (if (bottom) 0f else toCard) * px,
                        (24 * s * (1 - flat) + if (bottom) toCard else 0f) * px, z.shade(0.75f, 0.16f).toArgb(),
                    )
                }
                canvas.drawRoundRect(1f, 1f, size.width - 1, size.height - 1, r - 1, r - 1, paint)
            }
            // Body: the design's dark radial gradient with its inner highlight and shade.
            if (flat < 1) {
                val base = Brush.radialGradient(
                    0f to z.of(0xFFFFFF, 0.14f, 0xFFFFFF, 1f),
                    0.58f to z.of(0x131113, 0.92f, 0xEEECEE, 0.96f),
                    1f to z.of(0x0A090A, 0.98f, 0xDCDADC, 0.98f),
                    center = Offset(0.3f * size.width, 0.25f * size.height),
                    radius = 1.026f * d * px,
                )
                drawRoundRect(base, cornerRadius = CornerRadius(r))
                innerShadow(r, Color.White.copy(alpha = 0.22f * (1 - flat)), 6 * s * px, 0f, 2 * s * px)
                val shade = z.shade(0.65f, 0.14f)
                innerShadow(r, shade.copy(alpha = shade.alpha * (1 - flat)), 10 * s * px, 0f, -8 * s * px)
            }
            // A band's: the same colours, straight across it from the side facing the card.
            if (flat > 0) {
                val stops = arrayOf(
                    0f to z.of(0x0A090A, 0.98f, 0xDCDADC, 0.98f),
                    0.45f to z.of(0x131113, 0.92f, 0xEEECEE, 0.96f),
                    1f to z.of(0xFFFFFF, 0.1f, 0xFFFFFF, 1f),
                )
                drawRoundRect(
                    if (bottom) Brush.verticalGradient(*stops) else Brush.horizontalGradient(*stops),
                    cornerRadius = CornerRadius(r), alpha = flat,
                )
                val shine = Color.White.copy(alpha = 0.22f * flat)
                val shade = z.shade(0.65f, 0.14f).let { it.copy(alpha = it.alpha * flat) }
                val x = if (bottom) 0f else 1f
                innerShadow(r, shine, 6 * s * px, 2 * s * px * x, 2 * s * px * (1 - x))
                innerShadow(r, shade, 10 * s * px, -8 * s * px * x, -8 * s * px * (1 - x))
            }

            // A soft light that follows your finger around the glass.
            val shown = touchShown()
            if (shown > 0.001f) {
                val l = lightAt()
                val at = Offset(l.x * size.width, l.y * size.height)
                val reach = d * px * 0.36f
                clipPath(Path().apply { addRoundRect(RoundRect(Rect(Offset.Zero, size), CornerRadius(r))) }) {
                    drawCircle(
                        Brush.radialGradient(
                            listOf(z.of(0xFFFFFF, 0.14f, 0x000000, 0.07f), Color.Transparent), center = at, radius = reach,
                        ),
                        radius = reach, center = at, alpha = shown,
                        blendMode = if (z.light) BlendMode.SrcOver else BlendMode.Plus,
                    )
                }
            }
        }
        // The glass face, inside the bezel, over the body.
        Box(
            Modifier
                .matchParentSize()
                .layout { measurable, constraints ->
                    val w = face()
                    val p = measurable.measure(
                        Constraints.fixed((w.edge.width - 12 * w.s).dp.roundToPx(), (w.edge.height - 12 * w.s).dp.roundToPx()),
                    )
                    layout(constraints.maxWidth, constraints.maxHeight) {
                        p.place(((constraints.maxWidth - p.width) / 2f).roundToInt(), ((constraints.maxHeight - p.height) / 2f).roundToInt())
                    }
                }
                .glass(
                    { face().let { if (it.flat <= 0) CircleShape else RoundedCornerShape(max(0f, it.corner - 6 * it.s).dp) } },
                    z, GlassKind.Clear, backdrop = body,
                ),
        )
        // The rim.
        Canvas(Modifier.matchParentSize()) {
            val w = face()
            val px = size.width / w.edge.width
            val rim = 6 * w.s * px
            val r = min(w.corner * px, size.minDimension / 2) - rim / 2
            drawRoundRect(
                z.rim.copy(alpha = 0.85f), Offset(rim / 2, rim / 2), Size(size.width - rim, size.height - rim),
                CornerRadius(max(0f, r)), Stroke(rim),
            )
        }
    }
}

// MARK: - Volume arc

/** The volume readout: "VOL  64%". */
private fun readout(volume: Int): String {
    val digits = volume.toString()
    return "VOL " + " ".repeat(max(0, 3 - digits.length)) + digits + "%"
}

/**
 * One letter's step along the arc, in points: as on iOS, the advance of a 10-point SF Mono
 * character (0.602 em) plus a point of tracking. The letters themselves are Orbitron.
 */
private const val ARC_LETTER = 0.602f * 10 + 1

/**
 * Monospaced lettering set along a circle, upright: on the top of a ring, reading clockwise
 * with letters standing outward. Each letter drawn on its own. `angle`: where it starts, in
 * degrees clockwise from three o'clock.
 */
private fun DrawScope.arcLabel(
    measurer: TextMeasurer,
    text: String,
    style: TextStyle,
    color: Color,
    advance: Float,
    centre: Offset,
    radius: Float,
    angle: Double,
    alpha: Float,
) {
    val step = advance / radius * 180 / PI
    for ((i, ch) in text.withIndex()) {
        if (ch == ' ') continue
        val a = angle + (i + 0.5) * step
        val rad = a * PI / 180
        val at = centre + Offset((radius * cos(rad)).toFloat(), (radius * sin(rad)).toFloat())
        val layout = measurer.measure(ch.toString(), style.copy(color = color))
        rotate((a + 90).toFloat(), at) {
            drawText(layout, topLeft = at - Offset(layout.size.width / 2f, layout.size.height / 2f), alpha = alpha)
        }
    }
}

/**
 * The volume, along its track outside the wheel's edge: an arc over its top, or the line beside a
 * band. With the card pulled it's a slider, with a knob; `slide` is where a finger has that.
 * `labelsInward`: on a phone, its labels are over its ends, not beyond them.
 */
@Composable
private fun VolumeArc(
    places: () -> WheelPlaces, face: () -> WheelFace, slide: () -> Double?, labelsInward: Boolean, accum: () -> Double, feel: WheelFeel, volume: Int,
    volumeLive: Boolean, volumePerClick: Double, volumeActive: Boolean, textMeasurer: TextMeasurer, z: Palette,
) {
    val held by remember { derivedStateOf { slide() != null } }
    val active by animateFloatAsState(if (volumeActive || held) 1f else 0f, tween(250, easing = FastOutSlowInEasing), label = "active")
    val turns by animateFloatAsState(if (volumeLive) 1f else 0f, tween(250, easing = FastOutSlowInEasing), label = "live")
    /** Greyed while the wheel turns something else. Sunk, it's always the volume's own. */
    fun live() = turns + (1 - turns) * places().sliding
    val grown = animateFloatAsState(if (held) 1.2f else 1f, zspring(0.3, 0.6), label = "knob")
    val label = ZFont.mono(10f)
    /** The lit part: between clicks it follows the wheel, so its end turns exactly as far as the wheel. */
    fun lit(track: WheelTrack): WheelTrack? {
        val between = if (volumeLive) accum() / feel.detent * volumePerClick else 0.0
        val shown = slide() ?: (volume + between).coerceIn(0.0, 100.0)
        return if (shown <= 0) null else track.copy(to = track.from + (track.to - track.from) * shown / 100)
    }
    // Glow under the lit part, stronger while the volume moves. Gone when greyed out.
    Canvas(
        Modifier
            .placed { face().arcBox }
            .graphicsLayer {
                val soft = ((5 + 3 * active) * face().s).dp.toPx()
                renderEffect = BlurEffect(soft, soft, TileMode.Decal)
                alpha = live()
            },
    ) {
        if (live() <= 0) return@Canvas
        val px = density
        val w = face()
        translate(-w.arcBox.left * px, -w.arcBox.top * px) {
            lit(places().track)?.let {
                drawPath(
                    it.path(px), z.ink.copy(alpha = 0.42f + 0.38f * active),
                    style = Stroke((5 + 3 * active) * w.s * px, cap = StrokeCap.Round),
                )
            }
        }
    }
    Canvas(Modifier.placed { face().arcBox }) {
        val px = density
        val w = face()
        val s = w.s
        val track = places().track
        val sliding = places().sliding
        val live = live()
        val flat = w.flat
        val readoutColor = if (live == 1f && (volumeActive || held)) z.ink else z.dim
        translate(-w.arcBox.left * px, -w.arcBox.top * px) {
            val stroke = Stroke(3 * s * px, cap = StrokeCap.Round)
            drawPath(track.path(px), z.ink.copy(alpha = 0.09f), style = stroke)
            // The lit strokes never animate a volume change: they sit where the wheel puts them.
            lit(track)?.let {
                val path = it.path(px)
                val a = track.angle(track.from)
                val from = (a / 360).toFloat().coerceIn(0f, 0.99f)
                val to = (max(track.angle(it.to), a + 1) / 360).toFloat().coerceIn(from, 1f)
                val gradient = Brush.sweepGradient(
                    0f to z.ink.copy(alpha = 0.4f), from to z.ink.copy(alpha = 0.4f), to to z.ink, 1f to z.ink,
                    center = w.centre * px,
                )
                if (live > 0) drawPath(path, gradient, alpha = live, style = stroke)
                if (live < 1) drawPath(path, z.dim.copy(alpha = 0.45f), alpha = 1 - live, style = stroke)
            }
            // The knob, once the wheel has sunk: take hold of it, or of the line anywhere.
            if (sliding > 0) {
                val at = track.point(lit(track)?.to ?: track.from)
                drawCircle(z.ink, 7 * s * grown.value * (0.4f + 0.6f * sliding) * px, at * px, alpha = sliding)
            }

            val dimmed = 0.55f + 0.45f * live
            val volumeText = readout(volume)
            val name = "TAS5825M"
            // The arc's labels, set along it: beyond its ends, or over them, running inward. On the
            // way they rise clear of the arc first. Gone early on the way to a band.
            val onArc = dimmed * max(0f, 1 - 4 * flat)
            if (onArc > 0) {
                val inward = w.stage?.inward ?: if (labelsInward) 1f else 0f
                val top = -90 + w.turn
                val half = w.half(places().e)
                val over = min(1f, 2 * inward)
                val along = max(0f, 2 * inward - 1)
                // Over a slider they stand off further, clear of its knob.
                val labelRadius = w.arcRadius + (12 * over + 3 * sliding) * s
                fun spanOf(text: String) = text.length * ARC_LETTER / labelRadius * 180 / PI
                fun place(beyond: Double, inside: Double) = beyond + (inside - beyond) * along
                fun set(text: String, color: Color, angle: Double) =
                    arcLabel(textMeasurer, text, label, color, ARC_LETTER * px, w.centre * px, labelRadius * px, angle, onArc)
                set(volumeText, readoutColor, place(top - half - 3 - spanOf(volumeText), top - half + 1))
                set(name, z.dim, place(top + half + 3, top + half - 1 - spanOf(name)))
            }
            // A band's, beside its line, by its ends: reading up, or along the bottom.
            val band = w.stage?.band
            val onLine = dimmed * ((flat - 0.75f) / 0.25f).coerceIn(0f, 1f)
            if (band != null && onLine > 0) {
                fun set(text: String, color: Color, along: Float) {
                    val off = (12 + 3 * sliding) * s
                    val at = if (band.bottom) Offset(along, track.rect.top - off) else Offset(track.rect.left - off, along)
                    val layout = textMeasurer.measure(text, label.copy(color = color))
                    rotate(if (band.bottom) 0f else -90f, at * px) {
                        drawText(layout, topLeft = at * px - Offset(layout.size.width / 2f, layout.size.height / 2f), alpha = onLine)
                    }
                }
                val way = if (band.lineEnd > band.lineStart) 1 else -1
                set(volumeText, readoutColor, band.lineStart + way * (2 + ARC_LETTER * volumeText.length / 2))
                set(name, z.dim, band.lineEnd - way * (2 + ARC_LETTER * name.length / 2))
            }
        }
    }
}

// MARK: - Lettering

/** The lettering round the face: set for a wheel `base` across, and scaled to the one it's on. */
@Composable
private fun RingLettering(
    face: () -> WheelFace, shown: () -> Float, base: Float, z: Palette, textMeasurer: TextMeasurer, angle: () -> Float,
) {
    val scale = (base - 20 * base / 316) / 300
    val style = ZFont.orbitron(8.5f * scale)
    val color = z.ring
    Canvas(
        Modifier
            .pinned(Size(base, base), { face().centre }, { face().across / base }, shown)
            .graphicsLayer { rotationZ = angle() }
            .drawWithCache {
                val px = size.width / base
                val r = 134 * scale * px
                val tracking = 2 * scale * px
                val glyphs = ClickWheelSpec.RING_TEXT.map { ch ->
                    textMeasurer.measure(ch.toString(), style.copy(color = color, letterSpacing = 0.sp))
                }
                onDrawBehind {
                    var theta = -PI / 2
                    val limit = theta + 2 * PI - 0.04
                    for (layout in glyphs) {
                        val w = layout.size.width
                        val advance = (w + tracking) / r
                        if (theta + advance > limit) break
                        rotate(((theta + w / 2f / r) * 180 / PI).toFloat() + 90f, center) {
                            drawText(layout, topLeft = Offset(center.x - w / 2f, center.y - r - layout.size.height))
                        }
                        theta += advance
                    }
                }
            },
    ) {}
}

// MARK: - Keys

/** One of the wheel's keys, drawn for details of size `s` and scaled to the wheel's now. `hidden`: the open menu is over it. */
@Composable
private fun WheelKeyView(
    glyph: Glyph, at: () -> Offset, s: Float, face: () -> WheelFace, pressed: Boolean, hidden: Boolean = false,
) {
    val z = Z.colors
    val scale by animateFloatAsState(if (pressed) 0.92f else 1f, zspring(0.22, 0.55), label = "key")
    val shown by animateFloatAsState(if (hidden) 0f else 1f, tween(200), label = "keyShown")
    val size = 44 * s
    Canvas(Modifier.pinned(Size(size, size), at, { scale * face().s / s }, { shown })) {
        if (pressed) drawCircle(z.ink.copy(alpha = 0.08f))
        val g = 20 * s * (this.size.width / size)
        translate((this.size.width - g) / 2, (this.size.height - g) / 2) {
            val box = Size(g, g)
            drawPath(
                triangulate.zui.design.glyphPath(glyph, box), z.ink,
                style = Stroke(1.75f * g / 24, cap = StrokeCap.Round, join = androidx.compose.ui.graphics.StrokeJoin.Round),
            )
        }
    }
}

@Composable
private fun PlayKeyView(at: () -> Offset, s: Float, face: () -> WheelFace, isPlaying: Boolean, pressed: Boolean) {
    val z = Z.colors
    val scale by animateFloatAsState(if (pressed) 0.92f else 1f, zspring(0.22, 0.55), label = "play")
    val t by animateFloatAsState(if (isPlaying) 1f else 0f, zspring(0.35, 0.6), label = "playing")
    val size = 44 * s
    Canvas(Modifier.pinned(Size(size, size), at, { scale * face().s / s })) {
        if (pressed) drawCircle(z.ink.copy(alpha = 0.08f))
        val g = 22 * s * (this.size.width / size)
        val c = center
        val stroke = Stroke(1.75f * g / 24, cap = StrokeCap.Round, join = androidx.compose.ui.graphics.StrokeJoin.Round)
        // Pause comes in as play turns away, and back.
        rotate(-90 * (1 - t), c) {
            scaleBy(0.4f + 0.6f * t, c) {
                translate(c.x - g / 2, c.y - g / 2) {
                    drawPath(triangulate.zui.design.glyphPath(Glyph.Pause, Size(g, g)), z.ink, alpha = t.coerceIn(0f, 1f), style = stroke)
                }
            }
        }
        rotate(90 * t, c) {
            scaleBy(1 - 0.6f * t, c) {
                translate(c.x - g / 2, c.y - g / 2) {
                    drawPath(triangulate.zui.design.glyphPath(Glyph.Play, Size(g, g)), z.ink, alpha = (1 - t).coerceIn(0f, 1f), style = stroke)
                }
            }
        }
    }
}

/**
 * The Triangulate mark, set into the glass where an iPod has MENU, with the board link under
 * it. It glows when a board is connected and breathes while one connects.
 */
@Composable
private fun LogoKey(places: () -> WheelPlaces, s: Float, linked: Boolean, linking: Boolean, linkStatus: String, pressed: Boolean) {
    val z = Z.colors
    // Read while drawing: it breathes for as long as the board is being looked for.
    val glowing = if (linking) {
        val t = rememberInfiniteTransition(label = "breathe")
        t.animateFloat(0f, 1f, infiniteRepeatable(tween(1100, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "g")
    } else {
        animateFloatAsState(if (linked) 1f else 0f, tween(400), label = "linked")
    }
    val scale by animateFloatAsState(if (pressed) 0.92f else 1f, zspring(0.22, 0.55), label = "logo")
    Column(
        Modifier
            .pinned(
                Size(66 * s, 46 * s), { places().logo }, { scale * places().s / s },
                { places().shown * (0.5f + 0.5f * glowing.value) },
            )
            .drawBehind {
                val glow = glowing.value
                if (glow > 0.01f) {
                    drawCircle(
                        Brush.radialGradient(listOf(z.ink.copy(alpha = 0.22f * glow), Color.Transparent)),
                        radius = size.minDimension * 0.75f,
                    )
                }
            },
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy((5 * s).dp, Alignment.CenterVertically),
    ) {
        Canvas(Modifier.size((21 * s).dp, (21 * s / TriangulateLogo.ASPECT).dp)) {
            drawPath(TriangulateLogo.path(size), z.ink)
        }
        Text(linkStatus, style = ZFont.mono(7f * s, 1.4f * s), color = z.ink, maxLines = 1, softWrap = false)
    }
}

// MARK: - Centre menu

/** The four views as small icons, for the centre's face. */
private fun symbolFor(v: AppView) = when (v) {
    AppView.Play -> Symbol.MusicNote
    AppView.Input -> Symbol.Connector
    AppView.Eq -> Symbol.Sliders
    AppView.Mode -> Symbol.Gear
}

/** The centre button, the menu, set for a resting wheel `d` across with details of size `s`. It opens into a capsule of the four views. */
@Composable
private fun CenterMenu(
    places: () -> WheelPlaces, d: Float, s: Float, z: Palette, view: AppView, centerAction: String, menuOpen: Boolean,
    menuTrack: SlideTrack?, under: Backdrop,
) {
    val menuWidth = d - 44 * s
    val menuHeight = 78 * s
    val open by animateFloatAsState(if (menuOpen) 1f else 0f, zspring(0.24, 0.8), label = "menu")
    val hub = ClickWheelSpec.HUB_SIZE * s
    val w = hub + (menuWidth - hub) * open
    val h = hub + (menuHeight - hub) * open
    val shape = RoundedCornerShape(50)
    Box(
        Modifier
            .pinned(Size(w, h), { places().centre }, { places().let { it.s / s * (1 - 0.25f * it.e) } }, { places().shown })
            .glass(shape, z, backdrop = under)
            .clip(shape),
        contentAlignment = Alignment.Center,
    ) {
        // Closed: the mini menu and the action's word.
        Column(
            Modifier.graphicsLayer {
                alpha = 1 - open
                scaleX = 1 - 0.2f * open
                scaleY = 1 - 0.2f * open
            }.padding(top = (2.4f * s).dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy((13 * s).dp),
        ) {
            MiniMenu(view, s, z)
            androidx.compose.animation.Crossfade(centerAction, animationSpec = tween(200), label = "action") { word ->
                Text(
                    word, style = ZFont.orbitron(13 * s, 1.8f * s), color = z.ink, maxLines = 1, softWrap = false,
                    textAlign = TextAlign.Center,
                )
            }
        }
        // Open: the views, with the pick the cards' row cursor laid on its side.
        if (open > 0.01f) {
            val target = RowCursor.of(view.ordinal, menuTrack?.pull(view.ordinal) ?: 0.0, 0..AppView.entries.size - 1)
            val pick = animatedCursor(target, view.ordinal)
            val count = AppView.entries.size
            PillGlass(
                { pick.glass.toFloat() }, { slotShape(it, pick.position, count, (6 * s).dp.toPx()) }, z,
                Modifier
                    .requiredSize(menuWidth.dp, menuHeight.dp)
                    .graphicsLayer {
                        alpha = open
                        scaleX = 0.5f + 0.5f * open
                        scaleY = 0.5f + 0.5f * open
                    },
            ) {
                Row(
                    Modifier.fillMaxSize().slotHighlight({ pick }, count, (6 * s).dp, z),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    for (v in AppView.entries) {
                        Text(
                            v.label, Modifier.weight(1f), style = ZFont.mono(12 * s), textAlign = TextAlign.Center,
                            color = z.ink.mix(z.page, pick.lit(v.ordinal)), maxLines = 1, softWrap = false,
                        )
                    }
                }
            }
        }
    }
}

/** The small capsule on the centre's face: the four views as icons, this one lit. */
@Composable
private fun MiniMenu(view: AppView, s: Float, z: Palette) {
    val at by animateFloatAsState(view.ordinal.toFloat(), zspring(0.26, 0.9), label = "mini")
    val cellW = 23 * s
    val cellH = 20.4f * s
    val pad = 2.4f * s
    Canvas(
        Modifier.size((cellW * 4 + 2 * pad).dp, (cellH + 2 * pad).dp),
    ) {
        val px = size.height / (cellH + 2 * pad)
        val r = size.height / 2
        drawRoundRect(z.ink.copy(alpha = 0.08f), cornerRadius = CornerRadius(r))
        drawRoundRect(
            z.ink.copy(alpha = 0.14f), topLeft = Offset(0.45f * s * px, 0.45f * s * px),
            size = Size(size.width - 0.9f * s * px, size.height - 0.9f * s * px),
            cornerRadius = CornerRadius(r), style = Stroke(0.9f * s * px),
        )
        // The lit view's capsule, inset in its cell.
        val x = (pad + at * cellW + pad) * px
        val pillH = (cellH - 2 * pad) * px
        drawRoundRect(
            z.ink, topLeft = Offset(x, 2 * pad * px), size = Size((cellW - 2 * pad) * px, pillH),
            cornerRadius = CornerRadius(pillH / 2),
        )
        for (v in AppView.entries) {
            val on = v == view
            val icon = 10 * s * px
            val cx = (pad + v.ordinal * cellW + cellW / 2) * px
            translate(cx - icon / 2, size.height / 2 - icon / 2) {
                val box = Size(icon, icon)
                drawSymbol(symbolFor(v), if (on) z.page else z.muted, box)
            }
        }
    }
}
