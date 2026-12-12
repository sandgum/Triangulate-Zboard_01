// The iPod-style layout: a glass display card over the glass click wheel, nothing else
// (ZboardRootView.swift). Swipe from the wheel's centre to change view. Turning the wheel and
// tapping its centre do what the screen needs, one click per step:
//   Play   turn = volume, 5% a click                centre = scrub / volume
//   Input  turn = move cursor                       centre = switch to that input
//   EQ     turn = gain of the chosen band, 2 dB     centre = reset band (tap a band to choose)
//   Mode   turn = move cursor, or LED level 5%      centre = toggle / edit / open the board sheet
// The Triangulate mark at the top of the wheel opens the board sheet.
//
// Phones use the iPhone layouts: light mode keeps clear of the screen's edges and dark mode
// goes edge to edge. Foldables use the iPhone Duo's (FoldGeometry.kt), edge to edge in both.
package triangulate.zui.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.absoluteOffset
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.requiredSize
import androidx.compose.foundation.layout.wrapContentSize
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.layout.layout
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import triangulate.zui.design.PressButton
import triangulate.zui.design.GlyphIcon
import triangulate.zui.design.Glyph
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.offset
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.foundation.layout.BoxScope
import com.kyant.backdrop.backdrops.LayerBackdrop
import com.kyant.backdrop.backdrops.layerBackdrop
import com.kyant.backdrop.backdrops.rememberLayerBackdrop
import triangulate.zui.design.LocalBackdrop
import triangulate.zui.design.PillGlass
import triangulate.zui.design.slotShape
import triangulate.zui.design.Axis
import triangulate.zui.design.BarShape
import triangulate.zui.design.CornerRadii
import triangulate.zui.design.DisplayCorners
import triangulate.zui.design.DisplayInfo
import triangulate.zui.design.Duo
import triangulate.zui.design.DuoEmulation
import triangulate.zui.design.FoldInfo
import triangulate.zui.design.Haptics
import triangulate.zui.design.Insets
import triangulate.zui.design.LaunchOptions
import triangulate.zui.design.LocalHaptics
import triangulate.zui.design.RowCursor
import triangulate.zui.design.SlideTrack
import triangulate.zui.design.TickRowDefaults
import triangulate.zui.design.WheelMetrics
import triangulate.zui.design.Z
import triangulate.zui.design.ZFont
import triangulate.zui.design.animatedCursor
import triangulate.zui.design.glass
import triangulate.zui.design.mix
import triangulate.zui.design.rememberDisplayInfo
import triangulate.zui.design.slotHighlight
import triangulate.zui.design.zspring
import triangulate.zui.model.AppView
import triangulate.zui.model.BoardStore
import triangulate.zui.model.CustomControl
import triangulate.zui.model.EQBands
import triangulate.zui.model.InputSource
import triangulate.zui.model.LinkStatus
import triangulate.zui.model.PhoneMusic
import triangulate.zui.model.WheelResult
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

/** A foldable card's shape, and the room its content keeps (see `Duo.Layout`). */
private data class CardStyle(val radii: CornerRadii, val content: Insets, val aside: Insets) {
    val shape: Shape
        get() = RoundedCornerShape(
            topStart = radii.topLeading.dp, topEnd = radii.topTrailing.dp,
            bottomEnd = radii.bottomTrailing.dp, bottomStart = radii.bottomLeading.dp,
        )
}

/** A foldable's wheels: what they set that a phone's take from their size. */
private data class WheelTune(
    val expansion: Float,
    val detail: Float,
    val arcSpan: Double = 100.0,
    val glyphTurn: Double = 0.0,
    val labelsInward: Boolean,
    val keySpots: KeySpots? = null,
    val band: triangulate.zui.design.WheelBand? = null,
    val restDiameter: Float = Duo.diameter,
)

/** The wheel in the expanded mode: grown just enough that the view bar fits inside it, and sunk until three fifths of it is below the screen. */
private data class Sunk(val scale: Float, val drop: Float, val growth: Float, val spread: Double)

/** Everything the root view keeps, and what each turn and press of the wheel does. */
@Stable
private class RootState(
    val store: BoardStore,
    val haptics: Haptics?,
    val scope: CoroutineScope,
    private val prefs: android.content.SharedPreferences,
) {
    var view by mutableStateOf(LaunchOptions.startView)
    var inputCursor by mutableIntStateOf(0)
    var eqBand by mutableIntStateOf(1)
    var modeCursor by mutableIntStateOf(LaunchOptions.modeCursor ?: 0)
    /** The wheel sets the slider under the Mode card's cursor (the LEDs, or a custom slider). */
    var editing by mutableStateOf(false)
    /** A custom button just pressed, for its row's "Sent". */
    var pressedControl by mutableStateOf<String?>(null)
    private var pressedClear: Job? = null
    /** On the Now Playing card, the wheel scrubs the track instead of setting the volume. */
    var scrubbing by mutableStateOf(LaunchOptions.scrub)
        private set
    var showVolume by mutableStateOf(false)
    private var volumeHide: Job? = null
    var trackForward by mutableStateOf(true)
    var showDevices by mutableStateOf(false)
    var showRoom by mutableStateOf(false)
    val appeared = Animatable(0f)

    // The card strip: four cards side by side, moved by the finger or by the wheel's menu.
    val pageDrag = Animatable(LaunchOptions.pageDrag ?: 0f)     // the finger's sideways pull, 1:1
    var paging by mutableStateOf(false)
    val bounce = Animatable(0f)                                  // each menu jump plays the same little bounce
    /** The wheel's part-turn toward its next click, for the cards' row cursors. */
    val motion = WheelMotion()

    // The expanded mode: pull the bar at the card's foot down and the card grows down over the
    // wheel, which sinks. `expansion` runs 0…1, following the finger (a little past either end,
    // held back, while pulled).
    val expansion = Animatable(LaunchOptions.pull ?: if (LaunchOptions.expanded) 1f else 0f)
    var expanded by mutableStateOf(LaunchOptions.expanded)
    var pullFrom by mutableStateOf<Float?>(null)
    var grabberShown by mutableStateOf(LaunchOptions.showGrabber)
    private var grabberHide: Job? = null
    /** A card's own control (an EQ column, a slider row) has the finger: the cards stay put. */
    var holding by mutableStateOf(false)
    /** The finger along the view bar, for its pick. */
    var barTrack by mutableStateOf<SlideTrack?>(null)

    // A foldable open with the wheel under the card: the wheel slides to either bottom corner,
    // for the hand holding that side. -1 left, 0 the middle, 1 right; kept between launches.
    var wheelSide by mutableIntStateOf(
        when (LaunchOptions.string("ZWheelSlide")) {
            "left" -> -1
            "right" -> 1
            "middle" -> 0
            else -> prefs.getInt(WHEEL_SIDE_KEY, 0).coerceIn(-1, 1)
        },
    )
        private set
    val wheelSlide = Animatable(wheelSide.toFloat())

    /** Slides the wheel one place left (-1) or right (1), with one click. */
    fun slideWheel(by: Int) {
        val next = (wheelSide + by).coerceIn(-1, 1)
        if (next == wheelSide) return
        wheelSide = next
        play(Haptics.Kind.Pick)
        prefs.edit().putInt(WHEEL_SIDE_KEY, next).apply()
        scope.launch { wheelSlide.animateTo(next.toFloat(), zspring(0.42, 0.86)) }
    }

    private fun play(kind: Haptics.Kind) = haptics?.play(kind)

    fun switchScrub(on: Boolean) {
        if (on == scrubbing) return
        scrubbing = on
        store.commitScrub()
    }

    // MARK: Labels

    /** Where the sound comes from, for the Now Playing card: "Demo · BT · Stereo". */
    val statusText: String
        get() {
            val base = "${store.state.input.short} · ${store.state.channel.title}"
            return when (store.status) {
                LinkStatus.Demo -> "Demo · $base"
                LinkStatus.Connecting -> "Connecting…"
                LinkStatus.Connected -> base
                LinkStatus.Offline -> "Offline"
            }
        }

    /** The board link as the wheel shows it. A launch option can stage it, for screenshots. */
    val shownLink: LinkStatus get() = LaunchOptions.linkPreview ?: store.status

    val linkStatus: String
        get() = when (shownLink) {
            LinkStatus.Demo -> "DEMO"
            LinkStatus.Connecting -> "CONNECTING"
            LinkStatus.Connected -> "CONNECTED"
            LinkStatus.Offline -> "OFFLINE"
        }

    /** The board link, for the Mode screen's Board row. */
    val linkText: String
        get() = when (store.status) {
            LinkStatus.Demo -> "Demo board"
            LinkStatus.Connecting -> "Connecting…"
            LinkStatus.Connected -> store.state.name
            LinkStatus.Offline -> "Not connected"
        }

    /** One word under the centre's icons: what tapping it does here. */
    val centerAction: String
        get() = when (view) {
            AppView.Play -> if (scrubbing) "VOLUME" else "SCRUB"
            AppView.Input -> {
                val source = InputSource.entries[inputCursor]
                when {
                    source == store.state.input -> "ACTIVE"
                    source in store.state.available -> "SELECT"
                    else -> "UNAVAILABLE"
                }
            }
            AppView.Eq -> "RESET"
            AppView.Mode -> cursorControl?.let { c ->
                when (c.kind) {
                    CustomControl.Kind.Button -> "PRESS"
                    CustomControl.Kind.Toggle -> if (c.isOn) "TURN OFF" else "TURN ON"
                    CustomControl.Kind.Slider -> if (editing) "DONE" else "EDIT"
                }
            } ?: when (modeCursor) {
                0 -> "SWAP"
                1 -> if (store.state.karaoke) "TURN OFF" else "TURN ON"
                2 -> if (editing) "DONE" else "EDIT"
                else -> "BOARDS"
            }
        }

    /** The Mode card's last row: Board, or the last custom control. */
    val modeLastRow: Int get() = ModeLayout.FIRST_CUSTOM - 1 + store.state.custom.size

    fun control(row: Int): CustomControl? = store.state.custom.getOrNull(row - ModeLayout.FIRST_CUSTOM)

    val cursorControl: CustomControl? get() = control(modeCursor)

    /** How far apart the wheel's clicks are, and how hard, for what it's changing. */
    val wheelFeel: WheelFeel
        get() = when (view) {
            AppView.Play -> WheelFeel.fine
            AppView.Input -> WheelFeel.options
            AppView.Eq -> WheelFeel.eq
            AppView.Mode -> if (editing) WheelFeel.fine else WheelFeel.options
        }

    val wheelValue: String
        get() = when (view) {
            AppView.Play -> if (scrubbing) {
                "${spoken(store.nowPlaying.position)} of ${spoken(store.nowPlaying.duration)}"
            } else "Volume ${store.state.volume} percent"
            AppView.Input -> InputSource.entries[inputCursor].title
            AppView.Eq -> "${EQBands.labels[eqBand]} hertz, ${store.state.eq[eqBand]} decibels"
            AppView.Mode -> cursorControl?.let { c ->
                when (c.kind) {
                    CustomControl.Kind.Button -> c.name
                    CustomControl.Kind.Toggle -> "${c.name} ${if (c.isOn) "on" else "off"}"
                    CustomControl.Kind.Slider -> "${c.name} ${c.level} percent"
                }
            } ?: when (modeCursor) {
                0 -> "Output ${store.state.channel.title}"
                1 -> "Karaoke ${if (store.state.karaoke) "on" else "off"}"
                2 -> "LEDs ${store.state.led} percent"
                else -> "Board, $linkText"
            }
        }

    // MARK: Wheel behaviour

    /** One click of the wheel: exactly one step of what the screen shows. */
    fun rotate(step: Int): WheelResult = when (view) {
        AppView.Play -> if (scrubbing) {
            // One tick of the card's track row.
            store.scrub(step, TickRowDefaults.STANDARD)
        } else {
            // The volume arc follows the wheel itself.
            val v = store.state.volume
            val result = store.nudgeVolume(gridStep(v, VOLUME_STEP, step) - v)
            flashVolume()
            result
        }
        AppView.Input -> {
            val next = inputCursor + step
            val rows = InputSource.entries.indices
            if (next !in rows) WheelResult.Blocked else {
                inputCursor = next      // the cursor's own landing spring moves it
                if (next == rows.first || next == rows.last) WheelResult.MovedToEnd else WheelResult.Moved
            }
        }
        AppView.Eq -> {
            val g = store.state.eq[eqBand]
            store.nudgeEQ(eqBand, gridStep(g, EQ_STEP, step) - g)
        }
        AppView.Mode -> if (editing) {
            val c = cursorControl
            if (c != null) {
                if (c.kind != CustomControl.Kind.Slider) WheelResult.Ignored
                else store.nudgeControl(c.id, gridStep(c.level, LED_STEP, step) - c.level)
            } else {
                val l = store.state.led
                store.nudgeLED(gridStep(l, LED_STEP, step) - l)
            }
        } else {
            val next = modeCursor + step
            if (next !in 0..modeLastRow) WheelResult.Blocked else {
                modeCursor = next
                if (next == 0 || next == modeLastRow) WheelResult.MovedToEnd else WheelResult.Moved
            }
        }
    }

    /** The wheel's left and right keys: on the EQ card they step through the bands (a thud at either end); everywhere else they skip tracks. */
    fun side(step: Int) {
        if (view == AppView.Eq && !expanded) {
            val next = eqBand + step
            if (next !in EQBands.labels.indices) {
                play(Haptics.Kind.Bump)
                return
            }
            eqBand = next
            return
        }
        trackForward = step > 0
        if (step > 0) store.next() else store.previous()
    }

    /** The centre's tap, for this screen. Also a tap on the chosen Mode row. */
    fun center() {
        when (view) {
            AppView.Play -> switchScrub(!scrubbing)
            AppView.Input -> chooseInput(inputCursor)
            AppView.Eq -> {
                if (store.state.eq[eqBand] == 0) {
                    play(Haptics.Kind.Bump)
                    return
                }
                store.resetEQ(eqBand)
            }
            AppView.Mode -> {
                val c = cursorControl
                if (c != null) {
                    if (c.kind == CustomControl.Kind.Slider) editing = !editing else act(c)
                    return
                }
                when (modeCursor) {
                    0 -> { play(Haptics.Kind.Thunk); store.toggleChannel() }
                    1 -> { play(Haptics.Kind.Thunk); store.toggleKaraoke() }
                    2 -> editing = !editing
                    else -> showDevices = true
                }
            }
        }
    }

    fun tapInput(index: Int) {
        if (index != inputCursor) inputCursor = index
        chooseInput(index)
    }

    private fun chooseInput(index: Int) {
        val source = InputSource.entries[index]
        if (source !in store.state.available) return run { play(Haptics.Kind.Warning) }
        if (source == store.state.input) return run { play(Haptics.Kind.Selection) }
        play(Haptics.Kind.Success)
        store.select(source)
    }

    fun tapMode(row: Int) {
        if (expanded) {
            // Touched directly, a row acts at once. The LED row's brightness is dragged.
            if (row != modeCursor) modeCursor = row
            val c = control(row)
            if (c != null) {
                if (c.kind == CustomControl.Kind.Slider) play(Haptics.Kind.Selection) else act(c)
                return
            }
            when (row) {
                0 -> { play(Haptics.Kind.Thunk); store.toggleChannel() }
                1 -> { play(Haptics.Kind.Thunk); store.toggleKaraoke() }
                2 -> play(Haptics.Kind.Selection)
                else -> showDevices = true
            }
            return
        }
        if (row != modeCursor) {
            play(Haptics.Kind.Selection)
            modeCursor = row
            editing = false
            return
        }
        center()
    }

    /** Presses a custom button, or switches a custom toggle: one firm haptic, as the app's own rows give. */
    private fun act(c: CustomControl) {
        play(Haptics.Kind.Thunk)
        when (c.kind) {
            CustomControl.Kind.Button -> {
                store.pressControl(c.id)
                pressedControl = c.id
                pressedClear?.cancel()
                pressedClear = scope.launch {
                    delay(1200)
                    pressedControl = null
                }
            }
            CustomControl.Kind.Toggle -> store.toggleControl(c.id)
            CustomControl.Kind.Slider -> Unit
        }
    }

    /** A Mode slider dragged along its row (the expanded mode). */
    fun dragLevel(row: Int, level: Int) {
        if (modeCursor != row) modeCursor = row
        val c = control(row)
        if (c != null) {
            if (c.kind != CustomControl.Kind.Slider || level == c.level) return
            store.nudgeControl(c.id, level - c.level)
        } else {
            val l = store.state.led
            if (level == l) return
            store.nudgeLED(level - l)
        }
        play(Haptics.Kind.Step)
    }

    fun gain(band: Int, gain: Int) {
        if (band != eqBand) eqBand = band
        val g = store.state.eq[band]
        if (gain == g) return
        store.nudgeEQ(band, gain - g)
        play(Haptics.Kind.Step)
    }

    fun pickBand(band: Int) {
        if (band == eqBand) return
        play(Haptics.Kind.Selection)
        eqBand = band
    }

    /** The board can add and take away custom controls at any time: keeps the Mode cursor on a row that's there. */
    fun keepModeCursor() {
        if (modeCursor > modeLastRow) {
            modeCursor = modeLastRow
            editing = false
        }
        if (editing && modeCursor >= ModeLayout.FIRST_CUSTOM && cursorControl?.kind != CustomControl.Kind.Slider) {
            editing = false
        }
    }

    private fun flashVolume() {
        if (!showVolume) showVolume = true
        volumeHide?.cancel()
        volumeHide = scope.launch {
            delay(1400)
            showVolume = false
        }
    }

    /** Makes `next` the current view. The caller decides how the cards move. */
    private fun showView(next: AppView) {
        if (next == AppView.Input) inputCursor = InputSource.entries.indexOf(store.state.input).coerceAtLeast(0)
        editing = false
        if (next != AppView.Play) switchScrub(false)
        view = next
    }

    /** From the wheel's menu or the view bar: the card is there at once, a little in from the side it came from, and bounces into place. */
    fun jump(next: AppView) {
        if (next == view) return
        val from = if (next.ordinal > view.ordinal) 1f else -1f
        showView(next)
        scope.launch {
            pageDrag.snapTo(0f)
            // Starts afresh every jump, so a fast run through the menu bounces each card
            // exactly like a single jump.
            bounce.snapTo(from * 22)
            bounce.animateTo(0f, zspring(0.34, 0.52))
        }
    }

    fun pickBar(v: AppView) {
        if (v == view) return
        play(Haptics.Kind.Pick)
        jump(v)
    }

    // MARK: Paging

    /** The cards follow the finger exactly, and resist past the first and last card. */
    fun dragPage(x: Float, stride: Float) {
        val pastEnd = (x > 0 && view == AppView.entries.first()) || (x < 0 && view == AppView.entries.last())
        val shown = if (pastEnd) x / (1 + abs(x) / stride) * 0.55f else x
        scope.launch { pageDrag.snapTo(shown) }
    }

    /** Let go: the cards carry the finger's speed on to the next card, or back. The same settle every time. */
    fun endPage(x: Float, velocity: Float, stride: Float) {
        paging = false
        val projected = x + velocity * 0.18f
        var target = view.ordinal
        if (projected < -stride * 0.4f) target += 1 else if (projected > stride * 0.4f) target -= 1
        val next = AppView.of(target) ?: view
        val changed = next != view
        scope.launch {
            if (changed) {
                // Keep the strip where it is while the view changes under it, then settle.
                pageDrag.snapTo(pageDrag.value + (next.ordinal - view.ordinal) * stride)
                showView(next)
            }
            pageDrag.animateTo(0f, zspring(0.36, 0.8))
        }
        if (changed) play(Haptics.Kind.Selection)
    }

    fun cancelPage() {
        if (!paging) return
        paging = false
        scope.launch { pageDrag.animateTo(0f, zspring(0.36, 0.8)) }
    }

    // MARK: Expanded mode

    fun touchCard() {
        grabberHide?.cancel()
        grabberShown = true
    }

    fun releaseCard() {
        grabberHide?.cancel()
        if (LaunchOptions.showGrabber) return
        grabberHide = scope.launch {
            delay(1500)
            grabberShown = false
        }
    }

    fun pull(along: Float, travel: Float) {
        val from = pullFrom ?: return
        if (travel <= 0) return
        scope.launch { expansion.snapTo(heldBack(from + along / travel)) }
    }

    fun endPull(projected: Float, travel: Float) {
        val from = pullFrom ?: return
        pullFrom = null
        expandCards(from + projected / max(1f, travel) > 0.5f)
    }

    fun expandCards(on: Boolean) {
        val changed = on != expanded
        expanded = on
        if (changed) editing = false
        if (on) switchScrub(false)          // the centre's gone
        scope.launch { expansion.animateTo(if (on) 1f else 0f, zspring(0.46, 0.84)) }
        if (changed) play(Haptics.Kind.Pull)
    }

    /** Part folded there's no pulling the card bigger: back to the wheel. */
    fun foldFlat() {
        if (!expanded && expansion.value == 0f) return
        expanded = false
        editing = false
        scope.launch { expansion.animateTo(0f, zspring(0.46, 0.84)) }
    }

    companion object {
        const val WHEEL_SIDE_KEY = "wheelSide"
        /** One click's step on each slider: one tick of its scale. */
        const val VOLUME_STEP = 5
        const val EQ_STEP = 2
        const val LED_STEP = 5

        /** "2 minutes 41 seconds", for TalkBack. */
        fun spoken(t: Double): String {
            val s = max(0, t.toInt())
            return "${s / 60} minutes ${s % 60} seconds"
        }

        /** The next mark on a scale of `size` from `value`, `step` marks along. A value between marks first lands on the nearest mark in the direction of the turn. */
        fun gridStep(value: Int, size: Int, step: Int): Int {
            val marks = value.toDouble() / size
            val base = (if (step > 0) floor(marks) else ceil(marks)).toInt()
            return (base + step) * size
        }

        /** Past either end the pull gives less and less. */
        fun heldBack(p: Float): Float {
            val give = 0.1f
            if (p > 1) {
                val over = p - 1
                return 1 + give * over / (over + give)
            }
            if (p < 0) {
                val over = -p
                return -give * over / (over + give)
            }
            return p
        }

        /** `below`: the wheel's usual gap to the bottom of the screen. */
        fun sunk(d: Float, below: Float, screen: Size, bar: BarShape): Sunk {
            val hidden = WheelMetrics.HIDDEN_FRACTION
            val big = max(d, wheelHolding(bar, screen))
            val k = big / d
            val band = WheelMetrics.topBand(d)
            // Its centre ends up `(hidden - 1/2)` of it below the screen.
            val drop = below + d / 2 + (hidden - 0.5f) * big
            val growth = below + d + band - (1 - hidden) * big - k * band
            // The keys are placed on the wheel at its usual size and grow with it.
            val spread = WheelMetrics.keySpread(d, (bar.top + (hidden - 0.5f) * big) / k)
            return Sunk(k, drop, growth, spread)
        }

        /** The smallest sunk wheel with the whole view bar inside its rim, with a little room. */
        private fun wheelHolding(bar: BarShape, screen: Size): Float {
            val hidden = WheelMetrics.HIDDEN_FRACTION
            val barTop = screen.height - bar.top
            data class End(val x: Float, val y: Float, val r: Float)
            val ends = listOf(
                End(bar.inset + bar.left, barTop + bar.left, bar.left),
                End(screen.width - bar.inset - bar.right, barTop + bar.right, bar.right),
            )
            fun fits(radius: Float): Boolean {
                val cx = screen.width / 2
                val cy = screen.height + (2 * hidden - 1) * radius
                val rim = 6 * radius / 158 + 6
                return ends.all { hypot(it.x - cx, it.y - cy) + it.r + rim <= radius }
            }
            var lo = 10f
            var hi = 5000f
            repeat(40) {
                val mid = (lo + hi) / 2
                if (fits(mid)) hi = mid else lo = mid
            }
            return 2 * hi
        }
    }
}

/** The foldable posture Android reports, laid out as the iPhone Duo's; null on a phone that doesn't fold. */
private fun androidPosture(fold: FoldInfo, foldable: Boolean, screen: Size): Duo.Posture? {
    if (!foldable) return null
    if (!fold.present) return Duo.Posture(Duo.Screen.Front, screen.width > screen.height)
    // The hinge decides, whatever the screen's shape: running down the screen, the wheel goes
    // beside the card; running across, below it. Just as it does part folded, so folding and
    // opening don't move anything round.
    val landscape = fold.vertical
    // A hinge with no gap reports a fold with no width: give it the Duo's.
    val b = fold.bounds?.let {
        when {
            fold.vertical && it.width < 24 -> androidx.compose.ui.geometry.Rect(it.center.x - 12, it.top, it.center.x + 12, it.bottom)
            !fold.vertical && it.height < 24 -> androidx.compose.ui.geometry.Rect(it.left, it.center.y - 12, it.right, it.center.y + 12)
            else -> it
        }
    }
    return Duo.Posture(Duo.Screen.Inner, landscape, half = fold.half, fold = b)
}

@Composable
fun RootView(store: BoardStore, fold: FoldInfo, foldable: Boolean, emulation: DuoEmulation?) {
    val z = Z.colors
    val haptics = LocalHaptics.current
    val scope = rememberCoroutineScope()
    val context = androidx.compose.ui.platform.LocalContext.current
    val r = remember(store) {
        RootState(store, haptics, scope, context.getSharedPreferences("zboard", android.content.Context.MODE_PRIVATE))
    }
    val info = rememberDisplayInfo()

    LaunchedEffect(Unit) {
        delay(50)
        r.appeared.animateTo(1f, zspring(0.8, 0.72))
    }
    LaunchedEffect(Unit) {
        // After the wheel's own start, which settles its turn.
        LaunchOptions.cursorProgress?.let { delay(400); r.motion.progress = it }
        LaunchOptions.pickFinger?.let { off ->
            r.barTrack = SlideTrack(r.view.ordinal.toDouble()).move(r.view.ordinal + off)
        }
        if (LaunchOptions.karaoke) store.state = store.state.copy(karaoke = true)
        if (LaunchOptions.showDevices || LaunchOptions.showRoom) {
            delay(600)
            if (LaunchOptions.showDevices) r.showDevices = true
            if (LaunchOptions.showRoom) r.showRoom = true
        }
    }
    LaunchedEffect(store.state.custom) { r.keepModeCursor() }

    BoxWithConstraints(Modifier.fillMaxSize().background(z.background)) {
        // The window runs edge to edge: these are the whole screen's points.
        val screen = emulation?.size ?: Size(maxWidth.value, maxHeight.value)
        val duo = emulation?.posture ?: androidPosture(fold, foldable, screen)
        LaunchedEffect(duo?.half == true) { if (duo?.half == true) r.foldFlat() }
        if (duo != null) {
            val corners = emulation?.corners ?: info.corners ?: DisplayCorners()
            val obstacles = emulation?.obstacles ?: info.obstacles(screen.width)
            val spec = if (emulation != null) Duo.duo else {
                val short = min(screen.width, screen.height)
                val long = max(screen.width, screen.height)
                Duo.Spec(
                    if (duo.screen == Duo.Screen.Front) short else min(short, long / 2),
                    corners.bottomLeft, corners.bottomRight,
                )
            }
            DuoLayout(r, duo, screen, corners, obstacles, spec)
        } else {
            val corners = info.corners ?: DisplayCorners()
            val bar = BarShape.along(corners.bottomLeft, corners.bottomRight)
            val compact = screen.height < 480
            val scene = rememberLayerBackdrop()
            CompositionLocalProvider(LocalBackdrop provides if (compact) null else scene) {
            if (z.light) InsetLayout(r, screen, info, bar, compact, scene) else EdgeLayout(r, screen, info, bar, compact, scene)
            if (!compact) {
                val e = r.expansion.value
                val shown = ((e - 0.3f) / 0.7f).coerceIn(0f, 1f)
                ViewBar(
                    r, BarShape(0f, bar.height, bar.left, bar.right), screen.width - 2 * bar.inset, vertical = false,
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .padding(bottom = bar.inset.dp)
                        .graphicsLayer {
                            alpha = shown
                            val k = 0.92f + 0.08f * shown
                            scaleX = k
                            scaleY = k
                            transformOrigin = TransformOrigin(0.5f, 1f)
                            translationY = (1 - shown) * 24 * density
                        },
                )
            }
            }
        }
    }

    if (r.showDevices) DeviceSheet(store) { r.showDevices = false }
    if (r.showRoom) RoomSheet(store) { r.showRoom = false }
}

// MARK: - Phone layouts

/**
 * Dark mode: on a black screen the display's edges can't be seen, so everything runs to them.
 * In portrait the card starts right under the status bar and spans the screen; the wheel spans
 * the screen's width on its bottom edge; the card takes the height between. In landscape both
 * run top to bottom, each stopping at the camera's side.
 */
@Composable
private fun EdgeLayout(r: RootState, screen: Size, info: DisplayInfo, bar: BarShape, compact: Boolean, scene: LayerBackdrop) {
    if (compact) {
        Row(
            Modifier.fillMaxSize().padding(start = info.safe.leading.dp, end = info.safe.trailing.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Cards(r, margin = null, travel = 0f, style = null, axis = Axis.Vertical, modifier = Modifier.weight(1f).fillMaxHeight())
            Spacer(Modifier.width(10.dp))
            Wheel(r, WheelMetrics.diameter(screen.height), edgeToEdge = true, spread = 30.0, compact = true)
        }
        return
    }
    val top = info.safe.top
    val gap = 6f
    val column = min(screen.width, 440f)
    val d = min(column, WheelMetrics.diameter(screen.height - top - gap - MIN_CARD_HEIGHT))
    val card = screen.height - top - gap - WheelMetrics.height(d)
    val x = remember(d, screen, bar) { RootState.sunk(d, 0f, screen, bar) }
    val e = r.expansion.value
    Box(Modifier.fillMaxSize()) {
        Scene(scene) {
            Wheel(
                r, d, edgeToEdge = true, spread = x.spread, labelRoom = (screen.width / 2 - 10) / x.scale,
                modifier = Modifier.align(Alignment.BottomCenter).graphicsLayer {
                    val k = 1 + (x.scale - 1) * r.expansion.value
                    scaleX = k
                    scaleY = k
                    transformOrigin = TransformOrigin(0.5f, WheelMetrics.centreFraction(d))
                    translationY = x.drop * r.expansion.value * density
                },
            )
        }
        Cards(
            r, margin = (screen.width - column) / 2, travel = x.growth, style = null, axis = Axis.Vertical,
            modifier = Modifier
                .align(Alignment.TopCenter)
                .padding(top = top.dp)
                .size(column.dp, max(120f, card + x.growth * e).dp),
        )
    }
}

/**
 * Light mode: clear of the screen's edges. In portrait the wheel sits as far from the bottom of
 * the screen as from its sides (and clear of the navigation bar), and the card takes the height
 * that's left below the status bar; in landscape both sit inside the safe area.
 */
@Composable
private fun InsetLayout(r: RootState, screen: Size, info: DisplayInfo, bar: BarShape, compact: Boolean, scene: LayerBackdrop) {
    val inset = info.safe
    if (compact) {
        val height = screen.height - inset.top - inset.bottom
        Row(
            Modifier
                .fillMaxSize()
                .padding(start = inset.leading.dp, top = inset.top.dp, end = inset.trailing.dp, bottom = inset.bottom.dp)
                .padding(horizontal = 20.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = androidx.compose.foundation.layout.Arrangement.Center,
        ) {
            Cards(
                r, margin = null, travel = 0f, style = null, axis = Axis.Vertical,
                modifier = Modifier.weight(1f, fill = false).widthIn(max = 420.dp).fillMaxHeight(),
            )
            Spacer(Modifier.width(28.dp))
            Wheel(r, min(340f, WheelMetrics.diameter(height - 12)), edgeToEdge = false, spread = 30.0, compact = true)
        }
        return
    }
    val top = 8f
    val gap = 18f
    val height = screen.height - inset.top
    val column = min(screen.width, 440f)
    val d = minOf(360f, column - 40, WheelMetrics.diameter(height - top - gap - 20 - 230))
    val bottom = max((column - d) / 2, inset.bottom)
    val card = max(200f, height - top - gap - bottom - WheelMetrics.height(d))
    val x = remember(d, bottom, screen, bar) { RootState.sunk(d, bottom, screen, bar) }
    val e = r.expansion.value
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        Box(Modifier.widthIn(max = 440.dp).fillMaxHeight().padding(horizontal = 20.dp)) {
            Scene(scene) {
                Wheel(
                    r, d, edgeToEdge = false, spread = x.spread, labelRoom = (screen.width / 2 - 10) / x.scale,
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .padding(bottom = bottom.dp)
                        .graphicsLayer {
                            val k = 1 + (x.scale - 1) * r.expansion.value
                            scaleX = k
                            scaleY = k
                            transformOrigin = TransformOrigin(0.5f, WheelMetrics.centreFraction(d))
                            translationY = x.drop * r.expansion.value * density
                        },
                )
            }
            Cards(
                r, margin = (screen.width - column) / 2 + 20, travel = x.growth, style = null, axis = Axis.Vertical,
                modifier = Modifier
                    .align(Alignment.TopCenter)
                    .padding(top = (inset.top + top).dp)
                    .fillMaxWidth()
                    .height(max(120f, card + x.growth * e).dp),
            )
        }
    }
}

/** The shortest a portrait card may be: the Input card's four rows and its title. */
private const val MIN_CARD_HEIGHT = 262f
private const val CARD_GAP = 24f
private const val BAR_PICK_INSET = 6f

// MARK: - Foldables

/**
 * The iPhone Duo's layouts (see `Duo`). The card runs to the screen's edges in light mode as in
 * dark, and pulled, the wheel sinks much further than a phone's, or flattens into a band. Laid
 * out afresh every frame of a pull, since the wheel grows, turns and moves at once.
 */
@Composable
private fun DuoLayout(
    r: RootState, p: Duo.Posture, screen: Size, c: DisplayCorners,
    obstacles: List<androidx.compose.ui.geometry.Rect>, spec: Duo.Spec,
) {
    val e = r.expansion.value
    val l = Duo.layout(p, screen, c, e, obstacles, spec, slide = r.wheelSlide.value)
    val scene = rememberLayerBackdrop()
    Box(Modifier.requiredSize(screen.width.dp, screen.height.dp)) {
        Scene(scene) {
            DuoWheel(r, l.wheel, e)
            l.band?.let { DuoBand(r, it) }
        }
        CompositionLocalProvider(LocalBackdrop provides scene) {
            l.slides?.let { SlideButtons(r, it) }
            Cards(
                r, margin = if (l.bleeds) 0f else null, travel = l.travel,
                style = CardStyle(l.radii, l.content, l.aside), axis = l.pull ?: Axis.Vertical,
                modifier = Modifier.absoluteOffset(l.card.left.dp, l.card.top.dp).size(l.card.width.dp, l.card.height.dp),
            )
            l.bar?.let { DuoBar(r, it, e, l.band) }
        }
    }
}

/**
 * The page and what sits on it under the glass (the wheel), recorded as `scene` for the cards,
 * the view bar and the slide buttons to show through. Glass inside shows its own backdrops.
 */
@Composable
private fun BoxScope.Scene(scene: LayerBackdrop, content: @Composable BoxScope.() -> Unit) {
    Box(Modifier.matchParentSize().background(Z.colors.background).layerBackdrop(scene)) {
        CompositionLocalProvider(LocalBackdrop provides null) { content() }
    }
}

/** The round wheel, at rest or on its way to sinking: placed by its circle's centre, its keys where the layout puts them on the screen. */
@Composable
private fun DuoWheel(r: RootState, w: Duo.Wheel, e: Float) {
    val s = w.detail
    val d = w.diameter
    // The wheel turns its points by `turn`; the keys are given on the screen.
    val a = -w.turn * PI / 180
    fun local(p: Offset): Offset {
        val x = (p.x - w.centre.x).toDouble()
        val y = (p.y - w.centre.y).toDouble()
        return Offset(d / 2 + (x * cos(a) - y * sin(a)).toFloat(), d / 2 + (x * sin(a) + y * cos(a)).toFloat())
    }
    val spots = KeySpots(local(w.keys[0]), local(w.keys[1]), local(w.keys[2]))
    val frameW = d + 8 * s
    val frameH = d + 22 * s
    Wheel(
        r, d, edgeToEdge = true, spread = 30.0,
        tune = WheelTune(
            expansion = e, detail = s, arcSpan = w.span, glyphTurn = -w.turn,
            labelsInward = w.labelsInward || e >= 0.5f, keySpots = spots, restDiameter = w.rest,
        ),
        interactive = w.live,
        modifier = Modifier
            .absoluteOffset((w.centre.x - frameW / 2).dp, (w.centre.y - 11 * s - frameH / 2).dp)
            // Sinking, the wheel outgrows the screen: measured as it is, from its top left,
            // rather than centred on a screen-sized slot, so its layers pivot on its own frame.
            .wrapContentSize(Alignment.TopStart, unbounded = true)
            .graphicsLayer {
                rotationZ = w.turn.toFloat()
                scaleX = w.scale
                scaleY = w.scale
                transformOrigin = TransformOrigin(0.5f, (22 * s + d / 2) / frameH)
                alpha = w.opacity
            },
    )
}

/**
 * Either side of the resting wheel, open: a small glass button that slides it toward that bottom
 * corner, or back to the middle. One click each, and a button goes once the wheel is as far its
 * way as it goes.
 */
@Composable
private fun SlideButtons(r: RootState, sl: Duo.Slides) {
    val z = Z.colors
    val size = Duo.SLIDE_BUTTON
    for ((by, x, opacity) in listOf(Triple(-1, sl.left, sl.leftOpacity), Triple(1, sl.right, sl.rightOpacity))) {
        if (opacity <= 0.01f) continue
        val live = opacity > 0.5f && !r.expanded
        PressButton(
            { r.slideWheel(by) },
            Modifier
                .absoluteOffset((x - size / 2).dp, (sl.y - size / 2).dp)
                .size(size.dp)
                .graphicsLayer { alpha = opacity }
                .glass(CircleShape, z)
                .semantics {
                    contentDescription = when {
                        r.wheelSide == 0 -> if (by < 0) "Move the wheel to the left corner" else "Move the wheel to the right corner"
                        else -> "Move the wheel to the middle"
                    }
                },
            scale = 0.9f,
            enabled = live,
        ) {
            GlyphIcon(if (by < 0) Glyph.Left else Glyph.Right, z.ink, 16.dp)
        }
    }
}

/** The wheel flattened into a band down the right edge (the inner display in landscape, pulled). */
@Composable
private fun DuoBand(r: RootState, b: Duo.Band) {
    // Along the bottom it is the band down the right edge turned a quarter clockwise about its
    // middle, which goes on the middle of its frame; its keys turn back to stand upright.
    val size = b.shape.size
    val x = if (b.bottom) b.frame.center.x - size.width / 2 else b.frame.left + b.offset
    val y = if (b.bottom) b.frame.center.y - size.height / 2 + b.offset else b.frame.top
    Wheel(
        r, Duo.diameter, edgeToEdge = true, spread = 30.0,
        tune = WheelTune(
            expansion = 1f, detail = Duo.SUNK_DETAIL, labelsInward = true, band = b.shape,
            glyphTurn = if (b.bottom) -90.0 else 0.0,
        ),
        interactive = b.live,
        modifier = Modifier
            .absoluteOffset(x.dp, y.dp)
            .wrapContentSize(Alignment.TopStart, unbounded = true)
            .graphicsLayer {
                rotationZ = if (b.bottom) 90f else 0f
                alpha = b.opacity
            },
    )
}

/** The view bar, along the bottom or down the right edge. On the band it comes in with it. */
@Composable
private fun DuoBar(r: RootState, b: Duo.Bar, e: Float, band: Duo.Band?) {
    val shown = band?.opacity ?: ((e - 0.3f) / 0.7f).coerceIn(0f, 1f)
    val grow = if (band == null) 0.92f + 0.08f * shown else 1f
    val slide = band?.offset ?: ((1 - shown) * 24)
    ViewBar(
        r, BarShape(0f, b.thickness, b.first, b.last), b.length, vertical = b.vertical,
        modifier = Modifier
            .absoluteOffset(b.frame.left.dp, b.frame.top.dp)
            .graphicsLayer {
                alpha = shown
                scaleX = grow
                scaleY = grow
                transformOrigin = if (b.vertical) TransformOrigin(1f, 0.5f) else TransformOrigin(0.5f, 1f)
                translationX = if (b.vertical) slide * density else 0f
                translationY = if (b.vertical) 0f else slide * density
            },
    )
}

// MARK: - The view bar

/**
 * The four views. Touch one, or slide along, and it shows, with one firm click. `vertical`: down
 * the screen, the first view at the top. Each end is concentric with the display's corner beside
 * it, and the pick inside is concentric with the bar.
 */
@Composable
private fun ViewBar(r: RootState, bar: BarShape, length: Float, vertical: Boolean, modifier: Modifier) {
    val z = Z.colors
    val count = AppView.entries.size
    val thickness = bar.height
    val shape = if (vertical) {
        RoundedCornerShape(topStart = bar.left.dp, topEnd = bar.left.dp, bottomEnd = bar.right.dp, bottomStart = bar.right.dp)
    } else {
        RoundedCornerShape(topStart = bar.left.dp, bottomStart = bar.left.dp, topEnd = bar.right.dp, bottomEnd = bar.right.dp)
    }
    // The pick is the cards' row cursor laid on its side, as on the wheel's menu: it waits on its
    // view as the finger slides off, follows slowly, then faster, turning to glass that bends the
    // labels under it, and lands white on the next view halfway there.
    val target = RowCursor.of(r.view.ordinal, r.barTrack?.pull(r.view.ordinal) ?: 0.0, 0 until count)
    val pick = animatedCursor(target, r.view.ordinal)
    val inset = BAR_PICK_INSET.dp
    val w = if (vertical) thickness else length
    val h = if (vertical) length else thickness
    val touch = if (!r.expanded) Modifier else Modifier.pointerInput(vertical, length) {
        awaitEachGesture {
            val down = awaitFirstDown()
            fun at(p: Offset) {
                val along = (if (vertical) p.y else p.x) / density
                val f = (along / (length / count)).toDouble() - 0.5
                r.barTrack = r.barTrack?.move(f) ?: SlideTrack(f)
                val slot = floor(along / (length / count)).toInt().coerceIn(0, count - 1)
                r.pickBar(AppView.of(slot) ?: r.view)
            }
            at(down.position)
            down.consume()
            while (true) {
                val event = awaitPointerEvent()
                val ch = event.changes.firstOrNull { it.id == down.id } ?: break
                if (!ch.pressed) break
                ch.consume()
                at(ch.position)
            }
            r.barTrack = null
        }
    }
    Box(
        modifier
            .requiredSize(w.dp, h.dp)
            .glass(shape, z)
            .slotHighlight(
                { pick }, count, inset, z,
                firstEnd = max(4f, bar.left - BAR_PICK_INSET).dp, lastEnd = max(4f, bar.right - BAR_PICK_INSET).dp,
                vertical = vertical,
            )
            .then(touch)
            .semantics {
                customActions = AppView.entries.map { v -> CustomAccessibilityAction(v.kicker) { r.pickBar(v); true } }
            },
    ) {
        val firstEnd = max(4f, bar.left - BAR_PICK_INSET).dp
        val lastEnd = max(4f, bar.right - BAR_PICK_INSET).dp
        PillGlass(
            { pick.glass.toFloat() },
            { slotShape(it, pick.position, count, inset.toPx(), firstEnd.toPx(), lastEnd.toPx(), vertical) },
            z, Modifier.fillMaxSize(),
        ) {
            if (vertical) {
                Column(Modifier.fillMaxSize()) {
                    for (v in AppView.entries) BarLabel(v, pick, Modifier.fillMaxWidth().weight(1f))
                }
            } else {
                Row(Modifier.fillMaxSize()) {
                    for (v in AppView.entries) BarLabel(v, pick, Modifier.fillMaxHeight().weight(1f))
                }
            }
        }
    }
}

@Composable
private fun BarLabel(v: AppView, pick: RowCursor, modifier: Modifier) {
    val z = Z.colors
    Box(modifier, contentAlignment = Alignment.Center) {
        Text(
            v.label.uppercase(), style = ZFont.mono(12f, 1f), maxLines = 1, softWrap = false,
            color = z.ink.mix(z.page, pick.lit(v.ordinal)), textAlign = TextAlign.Center,
        )
    }
}

// MARK: - Cards

/**
 * The four cards, each its own glass card, side by side. Drag sideways and the strip follows
 * the finger exactly; let go and it springs on to the next card with the finger's speed, or
 * back. In portrait the cards run to the screen's edges (on a screen wider than the column they
 * fade out over the `margin` beside it); in landscape (no margin) the strip is clipped to the
 * card so cards don't slide over the wheel.
 */
@Composable
private fun Cards(r: RootState, margin: Float?, travel: Float, style: CardStyle?, axis: Axis, modifier: Modifier) {
    BoxWithConstraints(
        modifier.graphicsLayer {
            alpha = r.appeared.value
            translationY = (1 - r.appeared.value) * 18 * density
        },
    ) {
        val w = maxWidth.value
        val h = maxHeight.value
        val stride = w + CARD_GAP
        StripEdges(margin, style?.shape) {
            Box(
                Modifier
                    .fillMaxSize()
                    .stripGestures(r, stride, travel, axis, Size(w, h))
                    .semantics {
                        customActions = listOf(
                            CustomAccessibilityAction(if (r.expanded) "Shrink card" else "Expand card") {
                                r.expandCards(!r.expanded); true
                            },
                        )
                    },
            ) {
                for (v in AppView.entries) {
                    Box(
                        Modifier
                            .requiredSize(w.dp, h.dp)
                            .offset {
                                val x = (v.ordinal - r.view.ordinal) * stride + r.pageDrag.value + r.bounce.value
                                IntOffset((x * density).toInt(), 0)
                            },
                    ) {
                        Card(r, v, style)
                    }
                }
                Grabber(r, axis, Modifier.align(if (axis == Axis.Vertical) Alignment.BottomCenter else Alignment.CenterEnd))
            }
        }
    }
}

/** Takes no touches: a card that isn't showing. Lets the strip's own swipe through. */
private val blockTouches = Modifier.pointerInput(Unit) {
    awaitPointerEventScope {
        while (true) {
            val event = awaitPointerEvent(PointerEventPass.Initial)
            event.changes.forEach { if (it.pressed && !it.previousPressed) it.consume() }
        }
    }
}

@Composable
private fun Card(r: RootState, v: AppView, style: CardStyle?) {
    val z = Z.colors
    val shape = style?.shape ?: RoundedCornerShape(Z.cardRadius)
    val pad = when {
        v == AppView.Play -> Insets()
        style != null -> style.content + style.aside
        else -> Insets(Z.cardInset.value, Z.cardInset.value, Z.cardInset.value, Z.cardInset.value)
    }
    Box(
        Modifier
            .fillMaxSize()
            .glass(shape, z)
            .clip(shape)
            .then(if (v != r.view) blockTouches else Modifier)
            .padding(pad),
    ) {
        Screen(r, v, style)
    }
}

@Composable
private fun Screen(r: RootState, v: AppView, style: CardStyle?) {
    val store = r.store
    val lift = { r.expansion.value.coerceIn(0f, 1f) }
    when (v) {
        AppView.Play -> NowPlayingScreen(
            np = store.nowPlaying, artwork = store.artwork, hint = store.nothingPlayingHint,
            karaoke = store.state.karaoke, status = r.statusText, trackForward = r.trackForward,
            insets = style?.content ?: cardInsets, headerInsets = style?.aside ?: Insets(),
            onTap = if (r.expanded) ({ r.haptics?.play(Haptics.Kind.Selection); store.togglePlay() }) else null,
            onHint = if (!store.trackFromBoard && store.phone.access != PhoneMusic.Access.Authorized) {
                { store.phone.openAccessSettings() }
            } else null,
        )
        AppView.Input -> InputScreen(
            active = store.state.input, available = store.state.available, cursor = r.inputCursor,
            progress = { if (r.view == AppView.Input) r.motion.progress else 0.0 }, lift = lift,
            onTap = { r.tapInput(it) },
        )
        AppView.Eq -> EQScreen(
            gains = store.state.eq, band = r.eqBand,
            onBand = { r.pickBand(it) },
            // The preset's button plays the one haptic, as it goes down.
            onPreset = { store.apply(it) },
            onGain = { b, g -> r.gain(b, g) },
            roomOn = store.state.calStored && store.state.calOn,
            onRoom = { r.showRoom = true },
            onHold = { r.holding = it },
        )
        AppView.Mode -> ModeScreen(
            state = store.state, live = store.live, link = r.linkText, cursor = r.modeCursor, editing = r.editing,
            progress = { if (r.view == AppView.Mode) r.motion.progress else 0.0 },
            direct = r.expanded, lift = lift, pressed = r.pressedControl,
            scrollLocked = r.paging || r.pullFrom != null || r.holding,
            onTap = { r.tapMode(it) },
            onLevel = { row, level -> r.dragLevel(row, level) },
            onHold = { r.holding = it },
        )
    }
}

/** The pull bar: like a sheet's grabber, at the card's foot (or, pulled sideways, its trailing edge). It shows while the card is touched, and for a moment after. */
@Composable
private fun Grabber(r: RootState, axis: Axis, modifier: Modifier) {
    val z = Z.colors
    val pulling = r.pullFrom != null
    val shown by animateFloatAsState(
        if (r.grabberShown || pulling) 1f else 0f, tween(if (pulling) 150 else 250, easing = FastOutSlowInEasing), label = "grab",
    )
    val ink by animateFloatAsState(if (pulling) 0.7f else 0.4f, tween(150), label = "grabInk")
    Box(
        modifier
            .padding(bottom = if (axis == Axis.Vertical) 6.dp else 0.dp, end = if (axis == Axis.Vertical) 0.dp else 6.dp)
            .size(if (axis == Axis.Vertical) 36.dp else 5.dp, if (axis == Axis.Vertical) 5.dp else 36.dp)
            .alpha(shown)
            .background(z.ink.copy(alpha = ink), CircleShape),
    )
}

/**
 * Every touch on the card shows the pull bar. One that starts on the bar and goes along `axis`
 * (down, or on a foldable in landscape, right) pulls the card: it follows the finger, held back
 * past either end, and on letting go springs to whichever mode the finger was heading for. One
 * that goes sideways pages the cards. A card's own control (an EQ column, a slider) can take the
 * finger first.
 */
private fun Modifier.stripGestures(r: RootState, stride: Float, travel: Float, axis: Axis, size: Size): Modifier =
    pointerInput(stride, travel, axis, size) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false)
            r.touchCard()
            val tracker = VelocityTracker()
            tracker.addPosition(down.uptimeMillis, down.position)
            val start = down.position / density
            val onBar = if (axis == Axis.Vertical) {
                abs(start.x - size.width / 2) < 90 && start.y > size.height - 44
            } else {
                abs(start.y - size.height / 2) < 90 && start.x > size.width - 44
            }
            // 0 undecided, 1 paging, 2 pulling, -1 left to the card's own control.
            var mode = 0
            var t = Offset.Zero
            while (true) {
                val event = awaitPointerEvent()
                val ch = event.changes.firstOrNull { it.id == down.id } ?: break
                tracker.addPosition(ch.uptimeMillis, ch.position)
                if (!ch.pressed) break
                t = (ch.position - down.position) / density
                val along = if (axis == Axis.Vertical) t.y else t.x
                val across = if (axis == Axis.Vertical) t.x else t.y
                if (mode == 0) {
                    if (travel > 0 && onBar && !r.holding && abs(along) > 6 && abs(along) > abs(across)) {
                        mode = 2
                        r.pullFrom = r.expansion.value
                    } else if (ch.isConsumed || r.holding) {
                        mode = -1
                    } else if (hypot(t.x, t.y) >= 12 && abs(t.x) > abs(t.y)) {
                        mode = 1
                        r.paging = true
                    }
                }
                when (mode) {
                    1 -> if (r.holding) {
                        r.cancelPage()
                        mode = -1
                    } else {
                        ch.consume()
                        r.dragPage(t.x, stride)
                    }
                    2 -> {
                        ch.consume()
                        r.pull(along, travel)
                    }
                }
            }
            r.releaseCard()
            val v = tracker.calculateVelocity()
            when (mode) {
                1 -> r.endPage(t.x, v.x / density, stride)
                2 -> {
                    val along = if (axis == Axis.Vertical) t.y + v.y / density * 0.2f else t.x + v.x / density * 0.2f
                    r.endPull(along, travel)
                }
            }
        }
    }

/**
 * The card strip's outer edges. In portrait the cards run out to the screen's edges and fade
 * out across the margin there; in landscape they're clipped to the card's own frame (or a
 * foldable's own card shape).
 */
@Composable
private fun StripEdges(margin: Float?, shape: Shape?, content: @Composable () -> Unit) {
    when {
        margin == null && shape != null -> Box(Modifier.fillMaxSize().clip(shape)) { content() }
        margin == 0f -> Box(Modifier.fillMaxSize()) { content() }
        margin != null -> {
            val m = margin
            val v = 80f
            Box(
                Modifier
                    .fillMaxSize()
                    .bleedAround(m, v)
                    .graphicsLayer(compositingStrategy = CompositingStrategy.Offscreen)
                    .drawWithContent {
                        drawContent()
                        val px = m * density
                        drawRect(
                            Brush.horizontalGradient(
                                0f to Color.Transparent, px / size.width to Color.Black,
                                1 - px / size.width to Color.Black, 1f to Color.Transparent,
                            ),
                            blendMode = BlendMode.DstIn,
                        )
                    }
                    .padding(horizontal = m.dp, vertical = v.dp),
            ) { content() }
        }
        else -> Box(Modifier.fillMaxSize().clip(RoundedCornerShape(Z.cardRadius))) { content() }
    }
}

/** Lays this out `h` wider on each side and `v` taller, reaching past its frame. */
private fun Modifier.bleedAround(h: Float, v: Float): Modifier = layout { measurable, constraints ->
    val x = (h * density).toInt()
    val y = (v * density).toInt()
    val p = measurable.measure(constraints.offset(2 * x, 2 * y))
    layout(max(0, p.width - 2 * x), max(0, p.height - 2 * y)) { p.place(-x, -y) }
}

// MARK: - The wheel

@Composable
private fun Wheel(
    r: RootState,
    d: Float,
    edgeToEdge: Boolean,
    spread: Double,
    labelRoom: Float = Float.POSITIVE_INFINITY,
    tune: WheelTune? = null,
    compact: Boolean = false,
    interactive: Boolean = true,
    modifier: Modifier = Modifier,
) {
    val store = r.store
    val arcSpan = tune?.arcSpan ?: 100.0
    ClickWheel(
        view = r.view,
        onView = { r.jump(it) },
        diameter = d,
        centerAction = r.centerAction,
        isPlaying = store.nowPlaying.isPlaying,
        volume = store.state.volume,
        accessibilityValue = r.wheelValue,
        onRotate = { r.rotate(it) },
        onCenter = { r.center() },
        onPrevious = { r.side(-1) },
        onNext = { r.side(1) },
        onPlayPause = { store.togglePlay() },
        modifier = modifier.graphicsLayer {
            val k = 0.86f + 0.14f * r.appeared.value
            scaleX = k
            scaleY = k
            alpha = r.appeared.value
        },
        // Expanded, beyond the arc's ends is under the view bar.
        arcLabelsInward = tune?.labelsInward ?: (edgeToEdge || r.expanded),
        feel = r.wheelFeel,
        // Expanded, the EQ's bands are touched directly: the side keys stay skips.
        sideKeys = if (r.view == AppView.Eq && !r.expanded) SideKeys.Arrows("band") else SideKeys.Tracks,
        // Greyed while the wheel scrubs, as on the other cards.
        volumeLive = r.view == AppView.Play && !r.scrubbing,
        volumePerClick = RootState.VOLUME_STEP.toDouble(),
        volumeActive = r.showVolume,
        linked = r.shownLink == LinkStatus.Connected,
        linking = r.shownLink == LinkStatus.Connecting,
        linkStatus = r.linkStatus,
        motion = r.motion,
        expansion = tune?.expansion ?: if (compact) 0f else r.expansion.value,
        keySpread = spread,
        arcLabelRoom = labelRoom,
        detail = tune?.detail,
        arcSpan = arcSpan,
        turnGain = 100 / arcSpan,
        glyphTurn = tune?.glyphTurn ?: 0.0,
        restDiameter = tune?.restDiameter,
        keySpots = tune?.keySpots,
        band = tune?.band,
        interactive = interactive,
        onMenu = { r.showDevices = true },
        // A scrub is sent as one seek, once the finger is off and the wheel still.
        onRest = { store.commitScrub() },
    )
}
