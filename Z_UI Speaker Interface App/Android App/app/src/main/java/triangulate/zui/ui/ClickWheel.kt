// The glass click wheel, with the volume arc around its top (ClickWheel.swift).
//   Turn it: every click is exactly one step of whatever the screen shows, and each screen
//   sets how far apart the clicks are and how hard they feel (WheelFeel). Where clicks are far
//   apart the card's row cursor slides with the wheel (WheelMotion); there the wheel never
//   coasts, and landing on the last option plays the end stop as its click. On sliders, flick
//   it and it coasts on, still clicking and stepping, until it slows to a stop or hits an end
//   stop. Touch it to catch it. On the Play screen the volume arc turns exactly as far as the wheel.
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
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.layout.layout
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.blur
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Outline
import androidx.compose.ui.graphics.Paint
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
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
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import triangulate.zui.design.Glyph
import triangulate.zui.design.GlassKind
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.absoluteOffset
import androidx.compose.foundation.shape.AbsoluteRoundedCornerShape
import triangulate.zui.design.slotShape
import triangulate.zui.design.PillGlass
import com.kyant.backdrop.backdrops.rememberLayerBackdrop
import com.kyant.backdrop.backdrops.layerBackdrop
import com.kyant.backdrop.Backdrop
import triangulate.zui.design.Haptics
import triangulate.zui.design.LaunchOptions
import triangulate.zui.design.LocalHaptics
import triangulate.zui.design.Palette
import triangulate.zui.design.RowCursor
import triangulate.zui.design.SlideTrack
import triangulate.zui.design.Springs
import triangulate.zui.design.Symbol
import triangulate.zui.design.TriangulateLogo
import triangulate.zui.design.WheelBand
import triangulate.zui.design.WheelMetrics
import triangulate.zui.design.Z
import triangulate.zui.design.ZFont
import triangulate.zui.design.animatedCursor
import triangulate.zui.design.drawSymbol
import triangulate.zui.design.glass
import triangulate.zui.design.mix
import triangulate.zui.design.slotHighlight
import triangulate.zui.design.strokeGlyph
import triangulate.zui.design.zspring
import triangulate.zui.model.AppView
import triangulate.zui.model.WheelResult
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.asin
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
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

/** The keys' places, in the wheel's own points, in place of their usual ones. */
@Immutable
data class KeySpots(val previous: Offset, val next: Offset, val play: Offset)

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
    /** The band's whole line is the arc's 100°. */
    const val BAND_TURN = 100 * PI / 180
    /** How far the band's body and face run on past the screen's edges, in points. */
    const val BAND_BLEED = 24f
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

private enum class Target { None, Hub, Key }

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
     * travel round the wheel toward the top, `keySpread` degrees either side of it.
     */
    expansion: Float = 0f,
    keySpread: Double = 30.0,
    /** Expanded, how far out sideways from the centre the arc's labels may reach and still be on the screen. */
    arcLabelRoom: Float = Float.POSITIVE_INFINITY,
    /** The size of the keys, strokes and lettering against a 316-point wheel's, where it isn't the wheel's own. */
    detail: Float? = null,
    /** How far round the volume arc goes, in degrees, centred on the top. */
    arcSpan: Double = 100.0,
    /** How many times the finger's turn the wheel counts. */
    turnGain: Double = 1.0,
    /** The keys' glyphs are turned by this many degrees: upright on a wheel that's turned. */
    glyphTurn: Double = 0.0,
    /** The lettering is set for a wheel this size and scaled. */
    restDiameter: Float? = null,
    keySpots: KeySpots? = null,
    /** The wheel flattened into a band down the screen's side. */
    band: WheelBand? = null,
    /** Takes touches. Off while a foldable's wheel morphs away into its band. */
    interactive: Boolean = true,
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

    val d = diameter
    val s = detail ?: (d / 316)
    val radius = d / 2
    val arcRadius = radius + 14 * s
    /** Rocking and shaking, less on a wheel much bigger than its keys. */
    val calm = min(1f, s * 316 / d)
    val arcLayer = d + 64 * s
    val menuWidth = d - 44 * s
    val menuHeight = 78 * s
    val e = expansion.coerceIn(0f, 1f)

    // Callbacks read from the gesture's coroutine: always the latest.
    val rotateNow by rememberUpdatedState(onRotate)
    val centerNow by rememberUpdatedState(onCenter)
    val previousNow by rememberUpdatedState(onPrevious)
    val nextNow by rememberUpdatedState(onNext)
    val playNow by rememberUpdatedState(onPlayPause)
    val menuNow by rememberUpdatedState(onMenu)
    val restNow by rememberUpdatedState(onRest)
    val viewNow by rememberUpdatedState(view)
    val onViewNow by rememberUpdatedState(onView)
    val feelNow by rememberUpdatedState(feel)
    val gainNow by rememberUpdatedState(turnGain)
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

    val spin = remember { Spin() }
    val spinAngle = remember { mutableFloatStateOf(0f) }
    LaunchedEffect(isPlaying) {
        spin.set(isPlaying && !reduceMotion)
        // Keep the clock running while it plays, or coasts to a stop.
        while (isActive) {
            val t = androidx.compose.runtime.withFrameNanos { it }
            spinAngle.floatValue = spin.angle(t).toFloat()
            if (!isPlaying && spin.settled(t)) break
        }
    }

    // MARK: Positions

    fun polar(deg: Double, r: Float) = Offset(radius + r * cos(deg * PI / 180).toFloat(), radius + r * sin(deg * PI / 180).toFloat())
    fun lerpPolar(a0: Double, r0: Float, a1: Double, r1: Float): Offset =
        polar(a0 + (a1 - a0) * e, r0 + (r1 - r0) * e)
    val side = radius - WheelMetrics.SIDE_KEY_INSET * s
    val spots = keySpots ?: KeySpots(
        previous = lerpPolar(180.0, radius - 48 * s, 270 - keySpread, side),
        next = lerpPolar(0.0, radius - 48 * s, -90 + keySpread, side),
        play = Offset(d / 2, (d - 48 * s) + (WheelMetrics.PLAY_KEY_INSET * s - (d - 48 * s)) * e),
    )
    val logoAt = Offset(d / 2, 55 * s)
    val keyX = band?.let { it.size.width - it.body + 6 * s + (it.body - 6 * s) / 2 } ?: 0f
    fun keyAt(k: WheelKey): Offset? = if (band != null) when (k) {
        WheelKey.Next -> Offset(keyX, band.next)
        WheelKey.PlayPause -> Offset(keyX, band.play)
        WheelKey.Previous -> Offset(keyX, band.previous)
        else -> null
    } else when (k) {
        WheelKey.Previous -> spots.previous
        WheelKey.Next -> spots.next
        WheelKey.PlayPause -> spots.play
        WheelKey.Menu -> if (e < 0.5f) logoAt else null
        WheelKey.Center -> null
    }

    /** How far round the finger is, in radians clockwise from the right; on the band, how far up. */
    fun fingerAngle(p: Offset): Double {
        if (band != null) return -p.y * ClickWheelSpec.BAND_TURN / max(1f, band.lineBottom - band.lineTop)
        return atan2((p.y - radius).toDouble(), (p.x - radius).toDouble())
    }

    // MARK: The gesture: every touch on the wheel, its keys and its centre.

    val gesture = Modifier.pointerInput(band, d, s, e < 0.5f) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false)
            val p0 = down.position / density
            val c = Offset(radius, radius)
            // Every touch starts afresh: it catches a coast, and hasn't turned anything yet.
            touchDown = true
            turnedThisTouch = false
            val onHub = band == null && (p0 - c).getDistance() < ClickWheelSpec.HUB_RADIUS * s
            if (engine.isCoasting && !onHub) catchCoast()

            var target = Target.None
            var key: WheelKey? = null
            if (band == null && e < 0.5f && (p0 - c).getDistance() < ClickWheelSpec.HUB_SIZE * s / 2) {
                target = Target.Hub
                if (engine.isCoasting) catchCoast(felt = false)   // the press's haptic is enough
                setPressed(WheelKey.Center)
            } else {
                for (k in listOf(WheelKey.Previous, WheelKey.Next, WheelKey.PlayPause, WheelKey.Menu)) {
                    val at = keyAt(k) ?: continue
                    val hit = if (k == WheelKey.Menu) abs(p0.x - at.x) < 33 * s && abs(p0.y - at.y) < 23 * s
                    else (p0 - at).getDistance() < 24 * s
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
                    val f = ((p.x - (radius - menuWidth / 2)) / (menuWidth / 4)).toDouble() - 0.5
                    menuTrack = menuTrack?.move(f) ?: SlideTrack(f)
                    val slot = floor((p.x - (radius - menuWidth / 2)) / (menuWidth / 4)).toInt()
                    val v = AppView.of(slot.coerceIn(0, AppView.entries.size - 1))
                    if (v != null && v != viewNow) {
                        haptics?.play(Haptics.Kind.ClickHard)
                        onViewNow(v)
                    }
                    continue
                }
                // A key cancels once the finger leaves it.
                if (target == Target.Key && key != null && pressedKey == key) {
                    val at = keyAt(key)
                    if (at == null || (p - at).getDistance() > 44 * s) setPressed(null)
                }
                // Turning: from 6 points of movement, if it started on the ring.
                if (drag == null) {
                    if ((p - p0).getDistance() < 6) continue
                    val r = (p0 - c).getDistance()
                    val onRing = band != null || (r > ClickWheelSpec.HUB_RADIUS * s && r < radius + 12)
                    drag = Drag(fingerAngle(p0), ch.uptimeMillis, ignored = !onRing)
                    if (onRing) {
                        turnedThisTouch = true
                        if (target == Target.Key) setPressed(null)
                        runClock()
                    }
                }
                val t = drag ?: continue
                if (t.ignored) continue
                val a = fingerAngle(p)
                if (band == null && (p - c).getDistance() < ClickWheelSpec.HUB_RADIUS * s) {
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
                dA *= gainNow
                t.pending += dA
                val dt = (ch.uptimeMillis - t.time) / 1000.0
                if (dt > 0.004) {
                    t.velocity = t.velocity * 0.5 + (t.pending / dt) * 0.5
                    t.pending = 0.0
                    t.time = ch.uptimeMillis
                }
                if (band == null) {
                    val u = Offset(p.x / d, p.y / d)
                    touch = u
                    scope.launch { light.animateTo(u, zspring(0.22, 0.8)) }
                    scope.launch { touchShown.animateTo(1f, zspring(0.22, 0.8)) }
                }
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
            val deg = tiltStrength * m * calm
            // The edge under the finger goes in, away from you.
            tx = -ny / m * deg
            ty = nx / m * deg
        }
    }
    val tiltX by animateFloatAsState(tx, zspring(0.3, 0.5), label = "tiltX")
    val tiltY by animateFloatAsState(ty, zspring(0.3, 0.5), label = "tiltY")
    val pressScale by animateFloatAsState(if (pressedKey == WheelKey.Center) 0.985f else 1f, zspring(0.3, 0.5), label = "hub")

    val semantics = Modifier.semantics {
        contentDescription = "Click wheel"
        stateDescription = accessibilityValue
        customActions = listOf(
            CustomAccessibilityAction("Turn clockwise") { rotateNow(1); restNow(); true },
            CustomAccessibilityAction("Turn anticlockwise") { rotateNow(-1); restNow(); true },
            CustomAccessibilityAction(centerAction.lowercase().replaceFirstChar { it.uppercase() }) { fire(WheelKey.Center); true },
        )
    }

    val textMeasurer = rememberTextMeasurer()

    if (band != null) {
        BandWheel(
            b = band, s = s, z = z, accum = { accum.doubleValue }, feel = feel, volume = volume,
            volumeLive = volumeLive, volumePerClick = volumePerClick, volumeActive = volumeActive,
            shake = { shake.value }, textMeasurer = textMeasurer,
            modifier = modifier.then(semantics).then(if (interactive) gesture else Modifier),
        ) {
            WheelKeyView(WheelKey.Next, glyph = if (sideKeys == SideKeys.Tracks) Glyph.Forward else Glyph.Right,
                at = Offset(keyX, band.next), s = s, pressed = pressedKey == WheelKey.Next, glyphTurn = glyphTurn)
            PlayKeyView(Offset(keyX, band.play), s, isPlaying, pressedKey == WheelKey.PlayPause, glyphTurn)
            WheelKeyView(WheelKey.Previous, glyph = if (sideKeys == SideKeys.Tracks) Glyph.Back else Glyph.Left,
                at = Offset(keyX, band.previous), s = s, pressed = pressedKey == WheelKey.Previous, glyphTurn = glyphTurn)
        }
        return
    }

    // The round wheel with its arc's band on top.
    val wheelUnder = rememberLayerBackdrop()
    Box(modifier.requiredSize((d + 8 * s).dp, (d + 22 * s).dp).then(semantics)) {
        Box(
            Modifier
                .offset((4 * s).dp, (22 * s).dp)
                .requiredSize(d.dp)
                .graphicsLayer {
                    // The arc is part of the wheel: it rocks, tilts and shakes with it.
                    rotationZ = shake.value * calm
                    scaleX = pressScale
                    scaleY = pressScale
                    rotationX = tiltX
                    rotationY = tiltY
                    cameraDistance = 6f * this.density * d
                }
                .then(if (interactive) gesture else Modifier),
        ) {
            // Volume arc, behind the wheel in a square of its own.
            VolumeArc(
                d = d, s = s, arcRadius = arcRadius, arcLayer = arcLayer, arcSpan = arcSpan, e = e,
                labelsInward = arcLabelsInward, labelRoom = arcLabelRoom,
                accum = { accum.doubleValue }, feel = feel, volume = volume, volumeLive = volumeLive,
                volumePerClick = volumePerClick, volumeActive = volumeActive, textMeasurer = textMeasurer, z = z,
            )
            // The wheel itself, recorded for the glass of its menu over the middle.
            Box(Modifier.matchParentSize().layerBackdrop(wheelUnder)) {
            WheelBody(d, s, z, lightAt = { light.value }, touchShown = { touchShown.value })
            // The lettering round the face, turning while music plays. Set for `restDiameter` if
            // there is one, and scaled to the wheel.
            RingLettering(
                d = d, s = s, rest = restDiameter, z = z, textMeasurer = textMeasurer,
                angle = { spinAngle.floatValue + follow.doubleValue.toFloat() },
                opacity = if (restDiameter == null) 1 - e else max(0f, 1 - 2.5f * e),
            )
            LogoKey(
                at = logoAt, s = s, linked = linked, linking = linking, linkStatus = linkStatus,
                pressed = pressedKey == WheelKey.Menu, opacity = 1 - e,
            )
            val sideGlyphPrev = if (sideKeys == SideKeys.Tracks) Glyph.Back else Glyph.Left
            val sideGlyphNext = if (sideKeys == SideKeys.Tracks) Glyph.Forward else Glyph.Right
            val keysHidden = menuOpen && e < 0.5f
            WheelKeyView(WheelKey.Previous, sideGlyphPrev, spots.previous, s, pressedKey == WheelKey.Previous, glyphTurn, hidden = keysHidden)
            WheelKeyView(WheelKey.Next, sideGlyphNext, spots.next, s, pressedKey == WheelKey.Next, glyphTurn, hidden = keysHidden)
            PlayKeyView(spots.play, s, isPlaying, pressedKey == WheelKey.PlayPause, glyphTurn)
            }
            CenterMenu(
                d = d, s = s, z = z, view = view, centerAction = centerAction, menuOpen = menuOpen,
                menuTrack = menuTrack, menuWidth = menuWidth, menuHeight = menuHeight, e = e, under = wheelUnder,
            )
        }
    }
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

/** An inner shadow along a circle's edge: what's outside the circle moved by `dy`, blurred, inside it. */
private fun DrawScope.innerShadow(center: Offset, r: Float, color: Color, blur: Float, dx: Float, dy: Float) {
    val clip = Path().apply { addOval(Rect(center, r)) }
    clipPath(clip) {
        drawIntoCanvas { canvas ->
            val paint = Paint().apply {
                this.color = color
                style = androidx.compose.ui.graphics.PaintingStyle.Stroke
                strokeWidth = blur * 4 + abs(dy) + abs(dx)
            }
            paint.nativePaint.maskFilter = BlurMaskFilter(max(0.5f, blur), BlurMaskFilter.Blur.NORMAL)
            canvas.drawCircle(center + Offset(dx, dy), r + paint.strokeWidth / 2, paint)
        }
    }
}

@Composable
private fun WheelBody(d: Float, s: Float, z: Palette, lightAt: () -> Offset, touchShown: () -> Float) {
    val body = rememberLayerBackdrop()
    Box(Modifier.requiredSize(d.dp)) {
    Canvas(Modifier.matchParentSize().layerBackdrop(body)) {
        val px = size.width / d
        val c = center
        val r = size.width / 2
        // Body: the design's dark radial gradient with its inner highlight and shade.
        val base = Brush.radialGradient(
            0f to z.of(0xFFFFFF, 0.14f, 0xFFFFFF, 1f),
            0.58f to z.of(0x131113, 0.92f, 0xEEECEE, 0.96f),
            1f to z.of(0x0A090A, 0.98f, 0xDCDADC, 0.98f),
            center = Offset(0.3f * size.width, 0.25f * size.height),
            radius = 1.026f * size.width,
        )
        // Its drop shadow.
        drawIntoCanvas { canvas ->
            val paint = Paint().apply { color = Color.Black }
            paint.nativePaint.apply {
                isAntiAlias = true
                setShadowLayer(25 * s * px, 0f, 24 * s * px, z.shade(0.75f, 0.16f).toArgb())
            }
            canvas.drawCircle(c, r - 1, paint)
        }
        drawCircle(base, r)
        innerShadow(c, r, Color.White.copy(alpha = 0.22f), 6 * s * px, 0f, 2 * s * px)
        innerShadow(c, r, z.shade(0.65f, 0.14f), 10 * s * px, 0f, -8 * s * px)

        // A soft light that follows your finger around the glass.
        val shown = touchShown()
        if (shown > 0.001f) {
            val l = lightAt()
            val at = Offset(l.x * size.width, l.y * size.height)
            clipPath(Path().apply { addOval(Rect(c, r)) }) {
                drawCircle(
                    Brush.radialGradient(
                        listOf(z.of(0xFFFFFF, 0.14f, 0x000000, 0.07f), Color.Transparent),
                        center = at, radius = size.width * 0.36f,
                    ),
                    radius = size.width * 0.36f, center = at, alpha = shown,
                    blendMode = if (z.light) BlendMode.SrcOver else BlendMode.Plus,
                )
            }
        }

    }
    // The glass face, inside the bezel, over the body.
    Box(Modifier.align(Alignment.Center).requiredSize((d - 12 * s).dp).glass(CircleShape, z, GlassKind.Clear, backdrop = body))
    // The rim.
    Canvas(Modifier.matchParentSize()) {
        val rim = 6 * s * (size.width / d)
        drawCircle(z.rim.copy(alpha = 0.85f), size.width / 2 - rim / 2, style = Stroke(rim))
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
 * with letters standing outward. Each letter drawn on its own. `angle` in degrees, clockwise
 * from three o'clock; `anchor`: -1 start, 0 centre, 1 end.
 */
private fun DrawScope.arcLabel(
    measurer: TextMeasurer,
    text: String,
    style: TextStyle,
    color: Color,
    advance: Float,
    radius: Float,
    angle: Double,
    anchor: Int,
    alpha: Float = 1f,
) {
    val step = advance / radius * 180 / PI
    val total = step * text.length
    val first = when (anchor) {
        -1 -> angle
        0 -> angle - total / 2
        else -> angle - total
    }
    for ((i, ch) in text.withIndex()) {
        if (ch == ' ') continue
        val a = first + (i + 0.5) * step
        val rad = a * PI / 180
        val at = center + Offset((radius * cos(rad)).toFloat(), (radius * sin(rad)).toFloat())
        val layout = measurer.measure(ch.toString(), style.copy(color = color))
        rotate((a + 90).toFloat(), at) {
            drawText(layout, topLeft = at - Offset(layout.size.width / 2f, layout.size.height / 2f), alpha = alpha)
        }
    }
}

@Composable
private fun VolumeArc(
    d: Float, s: Float, arcRadius: Float, arcLayer: Float, arcSpan: Double, e: Float,
    labelsInward: Boolean, labelRoom: Float, accum: () -> Double, feel: WheelFeel, volume: Int,
    volumeLive: Boolean, volumePerClick: Double, volumeActive: Boolean, textMeasurer: TextMeasurer, z: Palette,
) {
    val active by animateFloatAsState(if (volumeActive) 1f else 0f, tween(250, easing = FastOutSlowInEasing), label = "active")
    val live by animateFloatAsState(if (volumeLive) 1f else 0f, tween(250, easing = FastOutSlowInEasing), label = "live")
    val a0 = -90 - arcSpan / 2
    val a1 = -90 + arcSpan / 2
    val label = ZFont.mono(10f)
    val readoutColor = if (volumeLive && volumeActive) z.ink else z.dim
    fun litAngle(): Double {
        // Between clicks the arc follows the wheel, so its end turns exactly as far as the wheel.
        val between = if (volumeLive) accum() / feel.detent * volumePerClick else 0.0
        val shown = (volume + between).coerceIn(0.0, 100.0)
        return a0 + (a1 - a0) * shown / 100
    }
    // Glow under the lit part, stronger while the volume moves. Gone when greyed out.
    Canvas(
        Modifier
            .requiredSize(arcLayer.dp)
            .blur(((5 + 3 * active) * s).dp, androidx.compose.ui.draw.BlurredEdgeTreatment.Unbounded)
            .alpha(live),
    ) {
        val px = size.width / arcLayer
        val r = arcRadius * px
        val lit = litAngle()
        drawArc(
            z.ink.copy(alpha = 0.42f + 0.38f * active), a0.toFloat(), (lit - a0).toFloat(), false,
            topLeft = center - Offset(r, r), size = Size(2 * r, 2 * r),
            style = Stroke((5 + 3 * active) * s * px, cap = StrokeCap.Round),
        )
    }
    // Bigger than the wheel's box, so laid out centred on it.
    Canvas(Modifier.requiredSize(arcLayer.dp)) {
        val px = size.width / arcLayer
        val r = arcRadius * px
        val topLeft = center - Offset(r, r)
        val box = Size(2 * r, 2 * r)
        val stroke = Stroke(3 * s * px, cap = StrokeCap.Round)
        drawArc(z.ink.copy(alpha = 0.09f), a0.toFloat(), (a1 - a0).toFloat(), false, topLeft, box, style = stroke)
        // The lit strokes never animate a volume change: they sit where the wheel puts them.
        val lit = litAngle()
        val from = ((a0 + 360) / 360).toFloat()
        val to = ((max(lit, a0 + 1) + 360) / 360).toFloat()
        val gradient = Brush.sweepGradient(
            0f to z.ink.copy(alpha = 0.4f), from to z.ink.copy(alpha = 0.4f), to to z.ink, 1f to z.ink,
            center = center,
        )
        if (live > 0) drawArc(gradient, a0.toFloat(), (lit - a0).toFloat(), false, topLeft, box, alpha = live, style = stroke)
        if (live < 1) drawArc(z.dim.copy(alpha = 0.45f), a0.toFloat(), (lit - a0).toFloat(), false, topLeft, box, alpha = 1 - live, style = stroke)

        // The labels. Expanded, the grown wheel would carry them off the screen's sides: they
        // slide up along the arc, toward the top, until they're back on.
        val labelRadius = (if (labelsInward) arcRadius + 12 * s else arcRadius) * px
        val advance = ARC_LETTER * px
        val lift = if (labelRoom.isFinite()) {
            val outer = labelRadius / px + 6 * s
            val fromTop = arcSpan / 2 - 1
            val allowed = asin(min(1.0, (labelRoom / outer).toDouble())) * 180 / PI
            max(0.0, fromTop - allowed) * e
        } else 0.0
        val dimmed = 0.55f + 0.45f * live
        arcLabel(
            textMeasurer, readout(volume), label, readoutColor, advance, labelRadius,
            angle = (if (labelsInward) a0 + 1 else a0 - 3) + lift, anchor = if (labelsInward) -1 else 1, alpha = dimmed,
        )
        arcLabel(
            textMeasurer, "TAS5825M", label, z.dim, advance, labelRadius,
            angle = (if (labelsInward) a1 - 1 else a1 + 3) - lift, anchor = if (labelsInward) 1 else -1, alpha = dimmed,
        )
    }
}

// MARK: - Lettering

@Composable
private fun RingLettering(
    d: Float, s: Float, rest: Float?, z: Palette, textMeasurer: TextMeasurer,
    angle: () -> Float, opacity: Float,
) {
    if (opacity <= 0f) return
    val base = rest ?: d
    val bs = rest?.let { it / 316 } ?: s
    val scale = (base - 20 * bs) / 300
    val style = ZFont.orbitron(8.5f * scale)
    val color = z.ring
    Canvas(
        Modifier
            .requiredSize(d.dp)
            .graphicsLayer {
                rotationZ = angle()
                alpha = opacity
            }
            .drawWithCache {
                val px = size.width / d
                val k = d / base             // set for the rest size, scaled to the wheel
                val r = 134 * scale * k * px
                val tracking = 2 * scale * k * px
                val glyphs = ClickWheelSpec.RING_TEXT.map { ch ->
                    textMeasurer.measure(ch.toString(), style.copy(color = color, letterSpacing = 0.sp))
                }
                val g = k                // the text is measured at the rest size, and scaled to the wheel
                onDrawBehind {
                    var theta = -PI / 2
                    val limit = theta + 2 * PI - 0.04
                    for (layout in glyphs) {
                        val w = layout.size.width * k
                        val advance = (w + tracking) / r
                        if (theta + advance > limit) break
                        val at = center
                        rotate(((theta + w / 2 / r) * 180 / PI).toFloat() + 90f, at) {
                            translate(at.x - w / 2, at.y - r - layout.size.height * k) {
                                scaleBy(g, Offset.Zero) { drawText(layout) }
                            }
                        }
                        theta += advance
                    }
                }
            },
    ) {}
}

// MARK: - Keys

@Composable
private fun WheelKeyView(
    key: WheelKey, glyph: Glyph, at: Offset, s: Float, pressed: Boolean, glyphTurn: Double, hidden: Boolean = false,
) {
    val z = Z.colors
    val scale by animateFloatAsState(if (pressed) 0.92f else 1f, zspring(0.22, 0.55), label = "key")
    val shown by animateFloatAsState(if (hidden) 0f else 1f, tween(200), label = "keyShown")
    val size = 44 * s
    Canvas(
        Modifier
            .offset((at.x - size / 2).dp, (at.y - size / 2).dp)
            .requiredSize(size.dp)
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
                alpha = shown
                rotationZ = glyphTurn.toFloat()
            },
    ) {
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
private fun PlayKeyView(at: Offset, s: Float, isPlaying: Boolean, pressed: Boolean, glyphTurn: Double) {
    val z = Z.colors
    val scale by animateFloatAsState(if (pressed) 0.92f else 1f, zspring(0.22, 0.55), label = "play")
    val t by animateFloatAsState(if (isPlaying) 1f else 0f, zspring(0.35, 0.6), label = "playing")
    val size = 44 * s
    Canvas(
        Modifier
            .offset((at.x - size / 2).dp, (at.y - size / 2).dp)
            .requiredSize(size.dp)
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
                rotationZ = glyphTurn.toFloat()
            },
    ) {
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
private fun LogoKey(at: Offset, s: Float, linked: Boolean, linking: Boolean, linkStatus: String, pressed: Boolean, opacity: Float) {
    if (opacity <= 0f) return
    val z = Z.colors
    val glow = if (linking) {
        val t = rememberInfiniteTransition(label = "breathe")
        t.animateFloat(0f, 1f, infiniteRepeatable(tween(1100, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "g").value
    } else {
        animateFloatAsState(if (linked) 1f else 0f, tween(400), label = "linked").value
    }
    val scale by animateFloatAsState(if (pressed) 0.92f else 1f, zspring(0.22, 0.55), label = "logo")
    val w = 66 * s
    val h = 46 * s
    Column(
        Modifier
            .offset((at.x - w / 2).dp, (at.y - h / 2).dp)
            .requiredSize(w.dp, h.dp)
            .graphicsLayer {
                alpha = opacity * (0.5f + 0.5f * glow)
                scaleX = scale
                scaleY = scale
            }
            .drawBehind {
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

/** The centre button, the menu. It opens into a capsule of the four views. */
@Composable
private fun CenterMenu(
    d: Float, s: Float, z: Palette, view: AppView, centerAction: String, menuOpen: Boolean,
    menuTrack: SlideTrack?, menuWidth: Float, menuHeight: Float, e: Float, under: Backdrop,
) {
    val open by animateFloatAsState(if (menuOpen) 1f else 0f, zspring(0.24, 0.8), label = "menu")
    val hub = ClickWheelSpec.HUB_SIZE * s
    val w = hub + (menuWidth - hub) * open
    val h = hub + (menuHeight - hub) * open
    val outer = 1 - e
    if (outer <= 0f) return
    val shape = RoundedCornerShape(50)
    Box(
        Modifier
            .offset((d / 2 - w / 2).dp, (d / 2 - h / 2).dp)
            .requiredSize(w.dp, h.dp)
            .graphicsLayer {
                alpha = outer
                scaleX = 1 - 0.25f * e
                scaleY = 1 - 0.25f * e
            }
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

// MARK: - Band

/**
 * The wheel flattened into a band down the screen's right edge: its glass face runs straight
 * down, its rim along the side facing the card, and the volume arc is a line beside it that
 * fills upward. Next, play and previous sit one above another. Slide a finger up the band to
 * turn it clockwise. Its body and face run on past the screen's edges (`BAND_BLEED`), so the
 * display's own corners round them off and no rim or rim of light runs along the edges.
 */
@Composable
private fun BandWheel(
    b: WheelBand, s: Float, z: Palette, accum: () -> Double, feel: WheelFeel, volume: Int,
    volumeLive: Boolean, volumePerClick: Double, volumeActive: Boolean, shake: () -> Float,
    textMeasurer: TextMeasurer, modifier: Modifier, keys: @Composable () -> Unit,
) {
    val active by animateFloatAsState(if (volumeActive) 1f else 0f, tween(250), label = "active")
    val live by animateFloatAsState(if (volumeLive) 1f else 0f, tween(250), label = "live")
    val label = ZFont.mono(10f)
    Box(
        modifier
            .requiredSize(b.size.width.dp, b.size.height.dp)
            .graphicsLayer { translationY = shake() * 1.5f * density },
    ) {
        val bandBody = rememberLayerBackdrop()
        Canvas(Modifier.requiredSize(b.size.width.dp, b.size.height.dp).layerBackdrop(bandBody)) {
            val px = size.height / b.size.height
            val x0 = (b.size.width - b.body) * px
            val bodyW = b.body * px
            val bleed = ClickWheelSpec.BAND_BLEED * px
            val shape = RoundRect(
                Rect(x0, -bleed, size.width + bleed, size.height + bleed),
                topRight = CornerRadius(b.top * px), bottomRight = CornerRadius(b.bottom * px),
            )
            val path = Path().apply { addRoundRect(shape) }
            // Its shadow, cast leftward.
            drawIntoCanvas { canvas ->
                val paint = Paint().apply { color = Color.Black }
                paint.nativePaint.setShadowLayer(25 * s * px, -12 * s * px, 0f, z.shade(0.75f, 0.16f).toArgb())
                canvas.drawPath(path, paint)
            }
            drawPath(
                path,
                Brush.horizontalGradient(
                    0f to z.of(0x0A090A, 0.98f, 0xDCDADC, 0.98f),
                    0.45f to z.of(0x131113, 0.92f, 0xEEECEE, 0.96f),
                    1f to z.of(0xFFFFFF, 0.1f, 0xFFFFFF, 1f),
                    startX = x0, endX = x0 + bodyW,
                ),
            )
        }
        // Its face of glass, beside the rim, over the body and on past the screen's edges:
        // placed by hand, as it's bigger than the band.
        val rimW = 6 * s
        Box(
            Modifier
                .layout { measurable, _ ->
                    val face = measurable.measure(
                        Constraints.fixed(
                            (b.body - rimW + ClickWheelSpec.BAND_BLEED).dp.roundToPx(),
                            (b.size.height + 2 * ClickWheelSpec.BAND_BLEED).dp.roundToPx(),
                        ),
                    )
                    layout(0, 0) { face.place((b.size.width - b.body + rimW).dp.roundToPx(), (-ClickWheelSpec.BAND_BLEED).dp.roundToPx()) }
                }
                .glass(
                    AbsoluteRoundedCornerShape(
                        topLeft = 0.dp, topRight = max(0f, b.top - rimW).dp,
                        bottomRight = max(0f, b.bottom - rimW).dp, bottomLeft = 0.dp,
                    ),
                    z, GlassKind.Clear, backdrop = bandBody,
                ),
        )
        Canvas(Modifier.requiredSize(b.size.width.dp, b.size.height.dp)) {
            val px = size.height / b.size.height
            val x0 = (b.size.width - b.body) * px
            val bodyW = b.body * px
            // The rim, down the side facing the card only.
            val rim = 6 * s * px
            val bleed = ClickWheelSpec.BAND_BLEED * px
            drawLine(z.rim.copy(alpha = 0.85f), Offset(x0 + rim / 2, -bleed), Offset(x0 + rim / 2, size.height + bleed), rim)

            // The volume arc, straightened: a line beside the band, lit from the bottom.
            val x = (b.size.width - b.body - 14 * s) * px
            val between = if (volumeLive) accum() / feel.detent * volumePerClick else 0.0
            val shown = (volume + between).coerceIn(0.0, 100.0)
            val bottom = b.lineBottom * px
            val top = b.lineTop * px
            val lit = bottom - (bottom - top) * (shown / 100).toFloat()
            val stroke = Stroke(3 * s * px, cap = StrokeCap.Round)
            val dimmed = 0.55f + 0.45f * live
            drawLine(z.ink.copy(alpha = 0.09f), Offset(x, bottom), Offset(x, top), stroke.width, StrokeCap.Round, alpha = dimmed)
            drawLine(
                Brush.verticalGradient(listOf(z.ink.copy(alpha = 0.4f), z.ink), startY = bottom, endY = min(lit, bottom - 1)),
                Offset(x, bottom), Offset(x, lit), stroke.width, StrokeCap.Round, alpha = live * dimmed,
            )
            drawLine(z.dim.copy(alpha = 0.45f), Offset(x, bottom), Offset(x, lit), stroke.width, StrokeCap.Round, alpha = (1 - live) * dimmed)
            drawLine(
                z.ink.copy(alpha = 0.42f + 0.38f * active), Offset(x, bottom), Offset(x, lit), (5 + 3 * active) * s * px,
                StrokeCap.Round, alpha = 0.35f * live * dimmed,
            )

            // Its labels beside its ends, reading up.
            val labelX = x - 12 * s * px
            fun upright(text: String, y: Float, color: Color) {
                val layout = textMeasurer.measure(text, label.copy(color = color))
                rotate(-90f, Offset(labelX, y)) {
                    drawText(layout, topLeft = Offset(labelX - layout.size.width / 2f, y - layout.size.height / 2f), alpha = dimmed)
                }
            }
            val r = readout(volume)
            val letter = ARC_LETTER * px
            upright(r, bottom - 2 * px - letter * r.length / 2, if (volumeLive && volumeActive) z.ink else z.dim)
            upright("TAS5825M", top + 2 * px + letter * 8 / 2, z.dim)
        }
        keys()
    }
}
