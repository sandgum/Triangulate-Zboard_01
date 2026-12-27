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

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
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
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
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
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.layout
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import triangulate.zui.design.FILLED_CORNER
import triangulate.zui.design.PressButton
import triangulate.zui.design.GlyphIcon
import triangulate.zui.design.Glyph
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Constraints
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
import triangulate.zui.design.Pull
import triangulate.zui.design.padding
import triangulate.zui.design.placed
import triangulate.zui.design.placedWhile
import triangulate.zui.design.tall
import triangulate.zui.design.wide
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
import triangulate.zui.model.ChannelMode
import triangulate.zui.model.Crossover
import triangulate.zui.model.CustomControl
import triangulate.zui.model.EQBands
import triangulate.zui.model.FirmwareUpdates
import triangulate.zui.model.InputSource
import triangulate.zui.model.LinkStatus
import triangulate.zui.model.ClampNotes
import triangulate.zui.model.ModeRow
import triangulate.zui.model.MusicLink
import triangulate.zui.model.PhoneMusic
import triangulate.zui.model.Speaker
import triangulate.zui.model.WheelResult
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/** A card's shape, and the room its content keeps: a phone's, or a foldable's, which can change with a pull or a fold (see `Duo.Layout`). */
@Immutable
private data class CardStyle(
    val radii: CornerRadii = Z.cardRadius.value.let { CornerRadii(it, it, it, it) },
    val content: Insets = cardInsets,
    val aside: Insets = Insets(),
    /** The top line's: beside the camera, and level with it. */
    val head: Insets = Insets(),
) {
    val shape: Shape
        get() = RoundedCornerShape(
            topStart = radii.topLeading.dp, topEnd = radii.topTrailing.dp,
            bottomEnd = radii.bottomTrailing.dp, bottomStart = radii.bottomLeading.dp,
        )
}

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
    /** The wheel sets the slider under the Mode card's cursor (the crossover, the bass, the LEDs, the chimes, or a custom slider). */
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

    // The expanded mode, which the app first opens in, and after that in whichever was last used
    // (`PULLED_DOWN_KEY`): pull the bar at the card's foot down and the card
    // grows down over the wheel, which sinks. `pull` runs 0…1, after the finger (a little past either end, held back,
    // while pulled), and has a foldable's fold too.
    var expanded by mutableStateOf(LaunchOptions.expanded ?: prefs.getBoolean(PULLED_DOWN_KEY, true))
    val pull = Pull(LaunchOptions.pull ?: if (expanded) 1f else 0f, scope)
    /**
     * The same, for the cards out of sight, which are laid out for one or the other. They change
     * once the card has landed, so there's less to do at the moment of letting go, or sooner if
     * they're about to be seen (`readyOthers`).
     */
    var othersExpanded by mutableStateOf(expanded)
        private set
    var pullFrom by mutableStateOf<Float?>(null)
    /** The card's size, as last laid out, for telling where on it a touch is. */
    var card = Size.Zero
    var grabberShown by mutableStateOf(LaunchOptions.showGrabber)
    private var grabberHide: Job? = null
    /** While the layout has no expanded mode: whether the card was in it. */
    private var wasPulled: Boolean? = null
    /** The words about the click wheel are up. They come once, after the setup guide. */
    var hinting by mutableStateOf(false)
        private set
    private var wheelHinted by mutableStateOf(
        !LaunchOptions.wheelHint && (LaunchOptions.demoTrack || prefs.getBoolean(WHEEL_HINTED_KEY, false)),
    )
    /** The fold has been set for the inner display showing now. */
    var foldKnown by mutableStateOf(false)
        private set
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
            val base = "${store.state.input.short} · ${store.state.channel.short}"
            if (!store.state.isOn && store.status != LinkStatus.Offline) return "Board off"
            when (store.musicMissing) {
                MusicLink.Other -> return "From " + store.musicSource
                MusicLink.Joining -> return "Connecting music…"
                MusicLink.Off, MusicLink.Pair -> return "Music not connected"
                MusicLink.This, null -> Unit
            }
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
            LinkStatus.Connected ->
                if (!store.state.isOn) "OFF" else if (store.musicMissing == null) "CONNECTED" else "CONTROL ONLY"
            LinkStatus.Offline -> "OFFLINE"
        }

    /** The board link, for the Mode screen's Board row. */
    val linkText: String
        get() = when (store.status) {
            LinkStatus.Demo -> "Demo board"
            LinkStatus.Connecting -> "Connecting…"
            LinkStatus.Connected -> when (store.musicMissing) {
                MusicLink.Other -> "Music from " + store.musicSource
                MusicLink.Joining -> "Connecting music…"
                MusicLink.Off, MusicLink.Pair -> "Control only"
                MusicLink.This, null -> store.state.name
            }
            LinkStatus.Offline -> "Not connected"
        }

    /** What's happening with the board's firmware, in a few words; null when there's nothing to say. */
    val updateTitle: String? get() = store.updates.words?.title
    /** The update banner was put away, until there's something else to say. */
    var bannerAway by mutableStateOf(false)
    /** Z_UI is connected and this phone's music isn't: worth saying, unless it's on its way. */
    val musicNote: MusicLink? get() = store.musicMissing.takeIf { it != MusicLink.Joining }
    /** The board lowered the speakers' levels, and that hasn't been put away. */
    val clampNote: ClampNotes.Note? get() = store.clampNotes.note
    /** The banner is about the levels: that goes before whose music the board has, and after an update. */
    val bannerClamp: ClampNotes.Note? get() = clampNote.takeIf { updateTitle == null || bannerAway }
    val bannerShown: Boolean
        get() = ((updateTitle != null || musicNote != null) && !bannerAway || clampNote != null) && !showDevices && view == AppView.Play

    /**
     * The setup guide is done: on to finding its board, unless one is connected already. The words
     * about the wheel come once that's put away.
     */
    fun findBoard() {
        if (store.status == LinkStatus.Connected) return
        scope.launch {
            // The guide has mostly faded, and the words haven't come yet.
            delay(450)
            showDevices = true
            store.scan()
        }
    }

    /**
     * The app first opens with the wheel out of the way. Once the setup guide is done, and the board
     * sheet it leads to is put away, a few words say that it's there, and how to bring it out.
     */
    val wheelHintDue: Boolean
        get() = !wheelHinted && !store.guiding && expanded && view == AppView.Play && !showDevices && !showRoom &&
            updateTitle == null && musicNote == null && clampNote == null

    fun showWheelHint(on: Boolean) {
        if (hinting == on) return
        hinting = on
        // The pull bar stays up while there's something said about it.
        if (on) touchCard() else releaseCard()
    }

    fun wheelHintSeen() {
        showWheelHint(false)
        if (wheelHinted) return
        wheelHinted = true
        if (!LaunchOptions.wheelHint) prefs.edit().putBoolean(WHEEL_HINTED_KEY, true).apply()
    }

    /** There has been a banner, so the cards are recorded for its glass from then on. */
    var bannerSeen by mutableStateOf(false)

    fun putBannerAway() {
        if (bannerClamp != null) {
            store.putClampNoteAway()
            return
        }
        bannerAway = true
        if (updateTitle != null) store.updates.dismiss()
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
            } ?: when (modeRow(modeCursor)) {
                ModeRow.Output, ModeRow.Speaker -> "SWAP"
                ModeRow.Power -> if (store.state.isOn) "TURN OFF" else "TURN ON"
                ModeRow.Karaoke -> if (store.state.karaoke) "TURN OFF" else "TURN ON"
                ModeRow.Crossover, ModeRow.LevelA, ModeRow.LevelB, ModeRow.LowBass, ModeRow.Leds, ModeRow.Chimes -> if (editing) "DONE" else "EDIT"
                ModeRow.Guide -> "REPLAY"
                ModeRow.Board, null -> "BOARDS"
            }
        }

    /** The Mode card's last row: Board, or the last custom control. */
    val modeLastRow: Int get() = store.state.modeRows.size - 1 + store.state.custom.size

    /** The app's own row at `row`, or null for a custom control's. */
    private fun modeRow(row: Int): ModeRow? = store.state.modeRows.getOrNull(row)

    /** The speaker whose level is at `row`. */
    private fun levelRow(row: Int): Speaker? = when (modeRow(row)) {
        ModeRow.LevelA -> Speaker.A
        ModeRow.LevelB -> Speaker.B
        else -> null
    }

    private fun spokenLevel(speaker: Speaker) =
        "${speaker.title} level ${store.state.level(speaker)} decibels${if (store.state.levelsClamped) ", clamped" else ""}"

    fun control(row: Int): CustomControl? = store.state.custom.getOrNull(row - store.state.modeRows.size)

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
            } ?: when (modeRow(modeCursor)) {
                ModeRow.Output -> "Output ${store.state.channel.title}"
                ModeRow.Speaker -> "Playing on ${(store.state.speaker ?: Speaker.A).title}"
                ModeRow.Power -> "Power ${if (store.state.isOn) "on" else "off"}"
                ModeRow.Crossover -> "Crossover ${store.state.crossover ?: 0} hertz"
                ModeRow.LevelA -> spokenLevel(Speaker.A)
                ModeRow.LevelB -> spokenLevel(Speaker.B)
                ModeRow.Karaoke -> "Karaoke ${if (store.state.karaoke) "on" else "off"}"
                ModeRow.LowBass -> "Low-volume bass ${store.state.lowBass ?: 0} percent"
                ModeRow.Leds -> "LEDs ${store.state.led} percent"
                ModeRow.Chimes -> "Chimes ${store.state.chime ?: 0} percent"
                ModeRow.Guide -> "Setup guide"
                ModeRow.Board, null -> "Board, ${updateTitle ?: linkText}"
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
            store.nudgeEQ(eqBand, gridStep(g, EQBands.STEP, step) - g)
        }
        AppView.Mode -> if (editing) {
            val c = cursorControl
            if (c != null) {
                if (c.kind != CustomControl.Kind.Slider) WheelResult.Ignored
                else store.nudgeControl(c.id, gridStep(c.level, LED_STEP, step) - c.level)
            } else if (modeRow(modeCursor) == ModeRow.Crossover) {
                val hz = store.state.crossover ?: 0
                store.nudgeCrossover(gridStep(hz, Crossover.STEP, step) - hz)
            } else if (levelRow(modeCursor) != null) {
                store.nudgeLevel(levelRow(modeCursor)!!, step)
            } else if (modeRow(modeCursor) == ModeRow.LowBass) {
                val l = store.state.lowBass ?: 0
                store.nudgeLowBass(gridStep(l, LED_STEP, step) - l)
            } else if (modeRow(modeCursor) == ModeRow.Chimes) {
                val l = store.state.chime ?: 0
                store.nudgeChime(gridStep(l, LED_STEP, step) - l)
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
                when (modeRow(modeCursor)) {
                    ModeRow.Output -> nextOutput()
                    ModeRow.Speaker -> { play(Haptics.Kind.Thunk); store.swapSpeaker() }
                    ModeRow.Power -> { play(Haptics.Kind.Thunk); store.setPower(!store.state.isOn) }
                    ModeRow.Karaoke -> { play(Haptics.Kind.Thunk); store.toggleKaraoke() }
                    ModeRow.Crossover, ModeRow.LevelA, ModeRow.LevelB, ModeRow.LowBass, ModeRow.Leds, ModeRow.Chimes -> editing = !editing
                    ModeRow.Guide -> store.openGuide()
                    ModeRow.Board, null -> showDevices = true
                }
            }
        }
    }

    /** Leaving two-way, which asks first: a tweeter may still be on speaker B. */
    var askLeaveTwoWay by mutableStateOf(false)

    /**
     * The next output mode. Stereo and plain mono play bass on speaker B, which can burn out a
     * tweeter, so two-way is only left after asking.
     */
    private fun nextOutput() {
        if (store.state.channel == ChannelMode.TwoWay) {
            play(Haptics.Kind.Selection)
            askLeaveTwoWay = true
        } else {
            play(Haptics.Kind.Thunk)
            store.select(store.nextChannel)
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
            // Touched directly, a row acts at once. The sliders are dragged.
            if (row != modeCursor) modeCursor = row
            val c = control(row)
            if (c != null) {
                if (c.kind == CustomControl.Kind.Slider) play(Haptics.Kind.Selection) else act(c)
                return
            }
            when (modeRow(row)) {
                ModeRow.Output -> nextOutput()
                ModeRow.Speaker -> { play(Haptics.Kind.Thunk); store.swapSpeaker() }
                ModeRow.Power -> { play(Haptics.Kind.Thunk); store.setPower(!store.state.isOn) }
                ModeRow.Karaoke -> { play(Haptics.Kind.Thunk); store.toggleKaraoke() }
                ModeRow.Crossover, ModeRow.LevelA, ModeRow.LevelB, ModeRow.LowBass, ModeRow.Leds, ModeRow.Chimes -> play(Haptics.Kind.Selection)
                ModeRow.Guide -> store.openGuide()
                ModeRow.Board, null -> showDevices = true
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
        } else if (modeRow(row) == ModeRow.Crossover) {
            val hz = store.state.crossover ?: 0
            if (level == hz) return
            store.nudgeCrossover(level - hz)
        } else if (levelRow(row) != null) {
            val speaker = levelRow(row)!!
            val db = store.state.level(speaker)
            if (level == db) return
            store.nudgeLevel(speaker, level - db)
        } else if (modeRow(row) == ModeRow.LowBass) {
            val l = store.state.lowBass ?: 0
            if (level == l) return
            store.nudgeLowBass(level - l)
        } else if (modeRow(row) == ModeRow.Chimes) {
            val l = store.state.chime ?: 0
            if (level == l) return
            store.nudgeChime(level - l)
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
        if (editing && modeRow(modeCursor) == null && cursorControl?.kind != CustomControl.Kind.Slider) {
            editing = false
        }
    }

    /**
     * The app's own rows changed (the crossover's or the chimes' came or went): the cursor stays
     * on its own row, or goes to the one above if that's gone.
     */
    fun modeRowsChanged(old: List<ModeRow>, new: List<ModeRow>) {
        val kind = old.getOrNull(modeCursor)
        if (kind == null) {
            modeCursor += new.size - old.size
        } else if (kind in new) {
            modeCursor = new.indexOf(kind)
        } else {
            modeCursor = max(0, modeCursor - 1)
            editing = false
        }
        keepModeCursor()
    }

    /** The volume line, a slider under a pulled card, moved to `v`. */
    fun slideVolume(v: Int) {
        store.nudgeVolume(v - store.state.volume)
        flashVolume()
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
        readyOthers()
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

    /** From one card to the next, sideways. */
    val stride: Float get() = card.width + CARD_GAP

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
        if (LaunchOptions.showGrabber || hinting) return
        grabberHide = scope.launch {
            delay(1500)
            grabberShown = false
        }
    }

    /** The cards out of sight are about to be seen. */
    fun readyOthers() {
        othersExpanded = expanded
    }

    fun startPull() {
        pullFrom = pull.at
    }

    fun movePull(along: Float, travel: Float) {
        val from = pullFrom ?: return
        if (travel <= 0) return
        pull.follow(heldBack(from + along / travel))
    }

    fun endPull(projected: Float, travel: Float) {
        val from = pullFrom ?: return
        pullFrom = null
        expandCards(from + projected / max(1f, travel) > 0.5f)
    }

    fun expandCards(on: Boolean) {
        // Not where there's no such mode, which TalkBack could still ask for.
        if (wasPulled != null) return
        val changed = on != expanded
        expanded = on
        if (changed && LaunchOptions.expanded == null) prefs.edit().putBoolean(PULLED_DOWN_KEY, on).apply()
        if (changed) editing = false
        if (on) switchScrub(false)          // the centre's gone
        else if (changed) wheelHintSeen()
        pull.settle(if (on) 1f else 0f)
        scope.launch {
            pull.still()
            readyOthers()
        }
        if (changed) play(Haptics.Kind.Pull)
    }

    /** Where the layout goes with the inner display part folded, or not. A launch option can stop it on the way. */
    fun foldTarget(half: Boolean): Float = LaunchOptions.folded ?: if (half) 1f else 0f

    /**
     * The hinge moved between open and part open: the layout goes from one to the other. The
     * system changes it at once, without an animation of its own. `inner`: the inner display is
     * showing. On coming to it, the layout is simply there.
     */
    fun setFolded(half: Boolean, inner: Boolean) {
        val moves = foldKnown && inner
        foldKnown = inner
        pull.fold(foldTarget(half), animated = moves)
        setPulls(!half, animated = moves)
    }

    /**
     * On a part folded foldable, and on a phone on its side, there's no pulling the card bigger:
     * it's back to the wheel for as long as that lasts, and then to how the card was.
     */
    fun setPulls(can: Boolean, animated: Boolean) {
        val on = if (can) wasPulled ?: return else false
        if (!can && wasPulled != null) return
        wasPulled = if (can) null else expanded
        pullFrom = null
        if (on == expanded) return
        editing = false
        if (on) switchScrub(false)
        expanded = on
        if (animated) pull.settle(if (on) 1f else 0f) else pull.jump(if (on) 1f else 0f)
        readyOthers()
    }

    companion object {
        const val WHEEL_SIDE_KEY = "wheelSide"
        const val WHEEL_HINTED_KEY = "wheelHinted"
        const val PULLED_DOWN_KEY = "pulledDown"
        /** One click's step on each slider: one tick of its scale. */
        const val VOLUME_STEP = 5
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
        LaunchOptions.music?.let {
            store.state = store.state.copy(music = it, musicFrom = if (it == MusicLink.Other) "Pixel 10 Pro" else "")
        }
        LaunchOptions.output?.let { store.state = store.state.copy(channel = it) }
        if (LaunchOptions.showDevices || LaunchOptions.showRoom) {
            delay(600)
            if (LaunchOptions.showDevices) r.showDevices = true
            if (LaunchOptions.showRoom) r.showRoom = true
        }
    }
    LaunchedEffect(store.state.custom) { r.keepModeCursor() }
    val modeRows = store.state.modeRows
    var lastModeRows by remember { mutableStateOf(modeRows) }
    LaunchedEffect(modeRows) {
        if (modeRows != lastModeRows) r.modeRowsChanged(lastModeRows, modeRows)
        lastModeRows = modeRows
    }

    UpdateNews(r)

    CompositionLocalProvider(LocalCards provides rememberLayerBackdrop()) {
    BoxWithConstraints(Modifier.fillMaxSize().background(z.background)) {
        // The window runs edge to edge: these are the whole screen's points.
        val screen = emulation?.size ?: Size(maxWidth.value, maxHeight.value)
        val duo = emulation?.posture ?: androidPosture(fold, foldable, screen)
        val inner = duo?.screen == Duo.Screen.Inner
        LaunchedEffect(inner, duo?.half) { r.setFolded(duo?.half == true, inner) }
        if (duo == null) LaunchedEffect(screen.height < 480) { r.setPulls(screen.height >= 480, animated = false) }
        LaunchedEffect(r.wheelHintDue) {
            if (!r.wheelHintDue) return@LaunchedEffect r.showWheelHint(false)
            delay(1000)
            r.showWheelHint(true)
            // Long enough to read twice, and to try.
            delay(12_000)
            r.wheelHintSeen()
        }
        if (duo != null) {
            val corners = emulation?.corners ?: info.corners ?: DisplayCorners()
            val obstacles = emulation?.obstacles ?: info.obstacles(screen.width)
            val spec = if (emulation != null) Duo.duo else remember(screen, duo.screen, corners) {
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
                // On its side, the card has the banner (`SideCards`).
                Banner(
                    r, { min(screen.width, 440f) - 2 * Z.cardInset.value },
                    Modifier.align(Alignment.TopCenter).padding(top = (info.safe.top + 12).dp), push = Axis.Vertical,
                )
                ViewBar(
                    r, BarShape(0f, bar.height, bar.left, bar.right), screen.width - 2 * bar.inset, vertical = false,
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .padding(bottom = bar.inset.dp)
                        .placedWhile { r.pull.at > 0 }
                        .graphicsLayer {
                            val shown = ((r.pull.at - 0.3f) / 0.7f).coerceIn(0f, 1f)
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
        // Over everything: the first time the app opens, and when it's asked for again.
        androidx.compose.animation.AnimatedVisibility(
            store.guiding, enter = androidx.compose.animation.fadeIn(tween(500)), exit = androidx.compose.animation.fadeOut(tween(500)),
        ) {
            SetupGuide(
                store,
                SetupPlaces(
                    screen, if (duo == null) info.safe else Insets(), emulation?.corners ?: info.corners ?: DisplayCorners(), duo,
                    emulation?.obstacles ?: info.obstacles(screen.width),
                ),
            ) { finished ->
                store.closeGuide()
                if (finished) r.findBoard()
            }
        }
    }

    }

    if (r.showDevices) DeviceSheet(store) { r.showDevices = false }
    if (r.showRoom) RoomSheet(store) { r.showRoom = false }
    if (r.askLeaveTwoWay) LeaveTwoWayDialog(store) { r.askLeaveTwoWay = false }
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
            SideCards(r, Modifier.weight(1f).fillMaxHeight())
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
    val length = { e: Float -> max(120f, card + x.growth * e) }
    Box(Modifier.fillMaxSize()) {
        Scene(scene) {
            Wheel(
                r, d, edgeToEdge = true, spread = x.spread, labelRoom = (screen.width / 2 - 10) / x.scale,
                modifier = Modifier.align(Alignment.BottomCenter).graphicsLayer {
                    val k = 1 + (x.scale - 1) * r.pull.at
                    scaleX = k
                    scaleY = k
                    transformOrigin = TransformOrigin(0.5f, WheelMetrics.centreFraction(d))
                    translationY = x.drop * r.pull.at * density
                },
            )
        }
        Cards(
            r, margin = (screen.width - column) / 2, travel = x.growth, axis = Axis.Vertical,
            length = length(if (r.othersExpanded) 1f else 0f),
            modifier = Modifier
                .align(Alignment.TopCenter)
                .padding(top = top.dp)
                .width(column.dp)
                .tall { length(r.pull.at) },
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
            SideCards(r, Modifier.weight(1f, fill = false).widthIn(max = 420.dp).fillMaxHeight())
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
    val length = { e: Float -> max(120f, card + x.growth * e) }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        Box(Modifier.widthIn(max = 440.dp).fillMaxHeight().padding(horizontal = 20.dp)) {
            Scene(scene) {
                Wheel(
                    r, d, edgeToEdge = false, spread = x.spread, labelRoom = (screen.width / 2 - 10) / x.scale,
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .padding(bottom = bottom.dp)
                        .graphicsLayer {
                            val k = 1 + (x.scale - 1) * r.pull.at
                            scaleX = k
                            scaleY = k
                            transformOrigin = TransformOrigin(0.5f, WheelMetrics.centreFraction(d))
                            translationY = x.drop * r.pull.at * density
                        },
                )
            }
            Cards(
                r, margin = (screen.width - column) / 2 + 20, travel = x.growth, axis = Axis.Vertical,
                length = length(if (r.othersExpanded) 1f else 0f),
                modifier = Modifier
                    .align(Alignment.TopCenter)
                    .padding(top = (inset.top + top).dp)
                    .fillMaxWidth()
                    .tall { length(r.pull.at) },
            )
        }
    }
}

/** The cards of a phone on its side, with the update banner across the top of them. */
@Composable
private fun SideCards(r: RootState, modifier: Modifier) {
    BoxWithConstraints(modifier) {
        val w = maxWidth.value
        Cards(r, margin = null, travel = 0f, axis = Axis.Vertical, length = null, modifier = Modifier.fillMaxSize())
        Banner(r, { w - 2 * Z.cardInset.value }, Modifier.align(Alignment.TopCenter).padding(top = Z.cardInset))
    }
}

/** The shortest a portrait card may be: the Input card's four rows and its title. */
private const val MIN_CARD_HEIGHT = 262f
private const val CARD_GAP = 24f
private const val BAR_PICK_INSET = 6f

// MARK: - Foldables

/**
 * The iPhone Duo's layouts (see `Duo`). The card runs to the screen's edges in light mode as in
 * dark, and pulled, the wheel sinks much further than a phone's, or flattens into a band. It's
 * worked out afresh every frame of a pull or a fold, since the wheel grows, turns and moves at
 * once, but only what lays out or draws by it runs again: nothing here reads `now` while composing.
 */
@Composable
private fun DuoLayout(
    r: RootState, p: Duo.Posture, screen: Size, c: DisplayCorners,
    obstacles: List<androidx.compose.ui.geometry.Rect>, spec: Duo.Spec,
) {
    val target = if (p.screen == Duo.Screen.Inner) r.foldTarget(p.half) else 0f
    val now by remember(r, p, screen, c, obstacles, spec) {
        derivedStateOf {
            val folded = if (r.foldKnown) r.pull.folded else target
            Duo.layout(p, screen, c, r.pull.at, folded, obstacles, spec, slide = r.wheelSlide.value)
        }
    }
    // On its own, since a pull seldom changes it.
    val style by remember(r, p, screen, c, obstacles, spec) { derivedStateOf { now.style } }
    // Where it settles: at rest, and pulled if the cards out of sight are. And open, which has
    // what comes and goes.
    val side = r.wheelSide.toFloat()
    val rest = remember(p, screen, c, obstacles, spec, side) { Duo.layout(p, screen, c, 0f, target, obstacles, spec, side) }
    val end = remember(p, screen, c, obstacles, spec, side, r.othersExpanded) {
        if (r.othersExpanded) Duo.layout(p, screen, c, 1f, target, obstacles, spec, side) else rest
    }
    val open = remember(p, screen, c, obstacles, spec) { Duo.layout(p, screen, c, 0f, 0f, obstacles, spec) }
    val scene = rememberLayerBackdrop()
    Box(Modifier.requiredSize(screen.width.dp, screen.height.dp)) {
        Scene(scene) {
            Wheel(r, rest.wheel.diameter, edgeToEdge = true, spread = 30.0, stage = { now.wheel }, rest = rest.wheel)
        }
        CompositionLocalProvider(LocalBackdrop provides scene) {
            if (open.slides != null) SlideButtons(r) { now.slides }
            Cards(
                r, margin = if (end.bleeds) 0f else null, travel = end.travel,
                axis = end.pull ?: if (p.landscape) Axis.Horizontal else Axis.Vertical,
                length = if (p.landscape) end.card.width else end.card.height, style = { style }, settled = end.style,
                modifier = Modifier.placed { now.card },
            )
            // As wide as the card's own text, so none of it shows beside the banner, and a little
            // further from what the system shows beside it than that has to be.
            Banner(
                r, {
                    val clear = style.content + style.head
                    now.card.width - clear.leading - clear.trailing - if (style.head.trailing > 0) 8 else 0
                },
                Modifier.absoluteOffset {
                    val clear = style.content + style.head
                    IntOffset((now.card.left + clear.leading).dp.roundToPx(), (now.card.top + clear.top).dp.roundToPx())
                },
                push = end.pull,
            )
            open.bar?.let { bar ->
                DuoBar(r, bar) { if (now.bar == null) 0f else ((r.pull.at - open.barFrom) / (1 - open.barFrom)).coerceIn(0f, 1f) }
            }
        }
    }
}

private val Duo.Layout.style: CardStyle get() = CardStyle(radii, content, aside, head)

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

/**
 * Either side of the resting wheel, open: a small glass button that slides it toward that bottom
 * corner, or back to the middle. One click each, and a button goes once the wheel is as far its
 * way as it goes.
 */
@Composable
private fun SlideButtons(r: RootState, slides: () -> Duo.Slides?) {
    val z = Z.colors
    val size = Duo.SLIDE_BUTTON
    val slidesNow by rememberUpdatedState(slides)
    for (by in listOf(-1, 1)) {
        fun opacity() = slidesNow()?.let { if (by < 0) it.leftOpacity else it.rightOpacity } ?: 0f
        val live by remember { derivedStateOf { opacity() > 0.5f && !r.expanded } }
        PressButton(
            { r.slideWheel(by) },
            Modifier
                .placed {
                    val sl = slidesNow()
                    if (sl == null) Rect(0f, 0f, size, size) else Rect(Offset(if (by < 0) sl.left else sl.right, sl.y), size / 2)
                }
                .placedWhile { opacity() > 0.01f }
                .graphicsLayer {
                    alpha = opacity()
                    // Without a layer of its own, which would cut its shadow off square as it fades.
                    compositingStrategy = CompositingStrategy.ModulateAlpha
                }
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

/** The view bar, along the bottom or down the right edge, coming in over the last of the pull. */
@Composable
private fun DuoBar(r: RootState, b: Duo.Bar, shown: () -> Float) {
    ViewBar(
        r, BarShape(0f, b.thickness, b.first, b.last), b.length, vertical = b.vertical, fills = b.fills,
        modifier = Modifier
            .absoluteOffset(b.frame.left.dp, b.frame.top.dp)
            // Ready from the pull's first frame, though it starts to show further in.
            .placedWhile { r.pull.at > 0 }
            .graphicsLayer {
                val shown = shown()
                alpha = shown
                scaleX = 0.92f + 0.08f * shown
                scaleY = scaleX
                transformOrigin = if (b.vertical) TransformOrigin(1f, 0.5f) else TransformOrigin(0.5f, 1f)
                val slide = (1 - shown) * 24 * density
                translationX = if (b.vertical) slide else 0f
                translationY = if (b.vertical) 0f else slide
            },
    )
}

// MARK: - The update banner

/** The card strip, recorded for the glass of the banner over it. */
private val LocalCards = staticCompositionLocalOf<LayerBackdrop> { error("No cards") }

/** What goes with the board's firmware updates, whatever is on the screen: the haptic, the good news putting itself away, and the screen staying on while one runs. */
@Composable
private fun UpdateNews(r: RootState) {
    val updates = r.store.updates
    val title = r.updateTitle
    var last by remember { mutableStateOf(title) }
    LaunchedEffect(r.musicNote) { if (r.updateTitle == null) r.bannerAway = false }
    LaunchedEffect(title) {
        if (title == last) return@LaunchedEffect
        last = title
        r.bannerAway = false
        when (updates.phase) {
            FirmwareUpdates.Phase.Installed -> r.haptics?.play(Haptics.Kind.Success)
            is FirmwareUpdates.Phase.Failed -> r.haptics?.play(Haptics.Kind.Warning)
            else -> Unit
        }
    }
    val installed = updates.phase == FirmwareUpdates.Phase.Installed
    LaunchedEffect(installed) {
        if (!installed || LaunchOptions.update != null) return@LaunchedEffect
        delay(8000)
        updates.dismiss()
    }
    // Android stops a sleeping phone's app before long, and the transfer with it.
    val view = LocalView.current
    val busy = updates.phase.isBusy
    DisposableEffect(view, busy) {
        view.keepScreenOn = busy
        onDispose { view.keepScreenOn = false }
    }
}

/**
 * What's happening with the board's firmware, over the top of the Now Playing card: on the others
 * it would hide rows in use, and the Mode card's Board row says it. Tap it for the board sheet, or
 * flick it up to put it away. Speakers whose levels the board has lowered come here too, and whose music the
 * board has if it isn't this phone's, and the words about the click wheel, on a card that's pulled along `push`.
 */
@Composable
private fun Banner(r: RootState, width: () -> Float, modifier: Modifier, push: Axis? = null) {
    val z = Z.colors
    val pull = remember { Animatable(0f) }
    val scope = rememberCoroutineScope()
    val density = LocalDensity.current.density
    val shown = r.bannerShown
    val hinting = r.hinting && !shown && push != null
    LaunchedEffect(shown || hinting) { if (shown || hinting) r.bannerSeen = true }
    AnimatedVisibility(
        hinting, modifier,
        enter = slideInVertically(zspring(0.46, 0.84)) { -it } + fadeIn(tween(200)),
        exit = slideOutVertically(zspring(0.46, 0.84)) { -it } + fadeOut(tween(200)),
    ) {
        // It has nothing to touch: what's under it does.
        WheelHint(
            push ?: Axis.Vertical,
            Modifier
                .wide(width)
                .glass(RoundedCornerShape(Z.rowHeight / 2), z, tint = z.page.copy(alpha = 0.75f), backdrop = LocalCards.current)
                .padding(horizontal = Z.rowTextInset, vertical = 12.dp),
        )
    }
    AnimatedVisibility(
        shown, modifier,
        enter = slideInVertically(zspring(0.46, 0.84)) { -it } + fadeIn(tween(200)),
        exit = slideOutVertically(zspring(0.46, 0.84)) { -it } + fadeOut(tween(200)),
    ) {
        val shape = RoundedCornerShape(Z.rowHeight / 2)
        // On its way out it stays what it was.
        val clamp = remember { arrayOfNulls<ClampNotes.Note>(1) }
        if (shown) clamp[0] = r.bannerClamp
        // It has said what it had to. The Mode card keeps showing the levels.
        LaunchedEffect(shown, r.bannerClamp) {
            if (!shown || r.bannerClamp == null || LaunchOptions.clamp != null) return@LaunchedEffect
            delay(20_000)
            r.putBannerAway()
        }
        val card =
            Modifier
                .graphicsLayer { translationY = min(0f, pull.value) }
                .wide(width)
                // Tinted, so the artwork and the card's own words don't show through its text.
                .glass(shape, z, tint = z.page.copy(alpha = 0.75f), backdrop = LocalCards.current)
                .clip(shape)
                .draggable(
                    rememberDraggableState { by -> scope.launch { pull.snapTo(pull.value + by) } }, Orientation.Vertical,
                    onDragStopped = { speed ->
                        if (pull.value + speed * 0.2f < -40 * density) r.putBannerAway()
                        pull.animateTo(0f, zspring(0.36, 0.8))
                    },
                )
                // The board sheet has nothing to add about the levels.
                .tap { if (r.bannerClamp != null) r.putBannerAway() else r.showDevices = true }
                .semantics { customActions = listOf(CustomAccessibilityAction("Dismiss") { r.putBannerAway(); true }) }
                .padding(horizontal = Z.rowTextInset, vertical = 12.dp)
        clamp[0]?.let { ClampStrip(it, r.store.state, card) } ?: News(r.store, card)
    }
}

// MARK: - The view bar

/**
 * The four views. Touch one, or slide along, and it shows, with one firm click. `vertical`: down
 * the screen, the first view at the foot. Each end is concentric with the display's corner beside
 * it, and the pick inside is concentric with the bar. `fills`: the pick fills its part of the
 * bar, but for a small gap all round. The order and the filling are the user's (2026-12-25).
 */
@Composable
private fun ViewBar(r: RootState, bar: BarShape, length: Float, vertical: Boolean, modifier: Modifier, fills: Boolean = false) {
    val z = Z.colors
    val count = AppView.entries.size
    val order = if (vertical) AppView.entries.reversed() else AppView.entries
    fun place(position: Double) = if (vertical) count - 1 - position else position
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
    val inset = if (fills) 4.dp else BAR_PICK_INSET.dp
    val firstEnd = max(4f, bar.left - inset.value).dp
    val lastEnd = max(4f, bar.right - inset.value).dp
    val w = if (vertical) thickness else length
    val h = if (vertical) length else thickness
    val touch = if (!r.expanded) Modifier else Modifier.pointerInput(vertical, length) {
        awaitEachGesture {
            val down = awaitFirstDown()
            fun at(p: Offset) {
                val along = (if (vertical) p.y else p.x) / density
                val f = place((along / (length / count)).toDouble() - 0.5)
                r.barTrack = r.barTrack?.move(f) ?: SlideTrack(f)
                val slot = floor(along / (length / count)).toInt().coerceIn(0, count - 1)
                r.pickBar(order[slot])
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
                { pick.copy(position = place(pick.position)) }, count, inset, z,
                firstEnd = firstEnd, lastEnd = lastEnd, vertical = vertical, fills = fills,
            )
            .then(touch)
            .semantics {
                customActions = AppView.entries.map { v -> CustomAccessibilityAction(v.kicker) { r.pickBar(v); true } }
            },
    ) {
        PillGlass(
            { pick.glass.toFloat() },
            { slotShape(it, place(pick.position), count, inset.toPx(), firstEnd.toPx(), lastEnd.toPx(), vertical, fills, FILLED_CORNER.toPx()) },
            // In a layer of its own: the bar's glass is drawn afresh as it comes in, and this isn't.
            z, Modifier.fillMaxSize().graphicsLayer {},
        ) {
            if (vertical) {
                Column(Modifier.fillMaxSize()) {
                    for (v in order) BarLabel(v, pick, Modifier.fillMaxWidth().weight(1f))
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
 * card so cards don't slide over the wheel. `length`, along `axis`, and `settled` are the card's
 * once any pull has settled; `style` is what it's like now, read while laying out and drawing.
 *
 * The cards beside the one in view can't be seen while it's pulled, so they're what they will be
 * once it has settled, all the way there: unless the margin is wide enough to show them.
 */
@Composable
private fun Cards(
    r: RootState, margin: Float?, travel: Float, axis: Axis, length: Float?, modifier: Modifier,
    style: () -> CardStyle = { phoneCard }, settled: CardStyle = phoneCard,
) {
    val recorded = if (r.bannerSeen) Modifier.layerBackdrop(LocalCards.current) else Modifier
    Box(
        modifier.then(recorded).graphicsLayer {
            alpha = r.appeared.value
            translationY = (1 - r.appeared.value) * 18 * density
        },
    ) {
        StripEdges(margin, style) {
            Box(
                Modifier
                    .fillMaxSize()
                    .stripGestures(r, travel, axis)
                    .semantics {
                        customActions = listOf(
                            CustomAccessibilityAction(if (r.expanded) "Shrink card" else "Expand card") {
                                r.expandCards(!r.expanded); true
                            },
                        )
                    },
            ) {
                val hidden = margin == null || margin <= CARD_GAP
                CardStrip(r, margin ?: 0f, axis, length.takeIf { hidden }) {
                    for (v in AppView.entries) {
                        val moves = v == r.view || !hidden
                        Card(
                            r, v, if (moves) style else ({ settled }),
                            lift = if (moves) ({ r.pull.at.coerceIn(0f, 1f) }) else ({ if (r.othersExpanded) 1f else 0f }),
                        )
                    }
                }
                Grabber(r, axis, Modifier.align(if (axis == Axis.Vertical) Alignment.BottomCenter else Alignment.CenterEnd))
            }
        }
    }
}

private val phoneCard = CardStyle()

/**
 * The cards in a row, the one in view as big as the strip, and the others `length` long, if that's
 * given. They aren't drawn (glass would be drawn afresh with every move of the wheel behind it)
 * until they come into sight: in the strip, or the `margin` beside it.
 */
@Composable
private fun CardStrip(r: RootState, margin: Float, axis: Axis, length: Float?, cards: @Composable () -> Unit) {
    // A card's shadow is in sight before the card is.
    val reach = if (margin > 0 && Z.colors.light) margin + 24 else margin
    Layout(cards, Modifier.fillMaxSize()) { measurables, constraints ->
        val w = constraints.maxWidth
        val h = constraints.maxHeight
        r.card = Size(w / density, h / density)
        val long = length?.dp?.roundToPx()
        val away = when {
            long == null -> Constraints.fixed(w, h)
            axis == Axis.Vertical -> Constraints.fixed(w, long)
            else -> Constraints.fixed(long, h)
        }
        val showing = r.view.ordinal
        val placeables = measurables.mapIndexed { i, card -> card.measure(if (i == showing) Constraints.fixed(w, h) else away) }
        layout(w, h) {
            placeables.forEachIndexed { i, card ->
                val x = (((i - showing) * r.stride + r.pageDrag.value + r.bounce.value) * density).toInt()
                if (x < w + reach * density && x + card.width > -reach * density) card.place(x, 0)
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
private fun Card(r: RootState, v: AppView, style: () -> CardStyle, lift: () -> Float) {
    val z = Z.colors
    Box(
        Modifier
            .fillMaxSize()
            .glass({ style().shape }, z)
            .graphicsLayer {
                clip = true
                shape = style().shape
            }
            .then(if (v != r.view) blockTouches else Modifier)
            // The artwork runs to the card's edges.
            .padding { if (v == AppView.Play) Insets() else style().content },
    ) {
        Screen(r, v, style, lift)
    }
}

@Composable
private fun Screen(r: RootState, v: AppView, style: () -> CardStyle, lift: () -> Float) {
    val store = r.store
    val aside = { style().aside }
    val head = { style().head }
    val showing = v == r.view
    val expanded = if (showing) r.expanded else r.othersExpanded
    when (v) {
        AppView.Play -> NowPlayingScreen(
            np = store.nowPlaying, artwork = store.artwork, hint = store.nothingPlayingHint,
            karaoke = store.state.karaoke, status = r.statusText, trackForward = r.trackForward,
            power = if (store.hasSwitch) store.state.isOn else null,
            onPower = { r.haptics?.play(Haptics.Kind.Thunk); store.setPower(!store.state.isOn) },
            insets = { style().content },
            // A button needs more room than text does beside what the system shows there.
            headerInsets = { head().let { if (store.hasSwitch) it + Insets(trailing = min(8f, it.trailing)) else it } },
            onTap = if (expanded) ({ r.haptics?.play(Haptics.Kind.Selection); store.togglePlay() }) else null,
            onHint = if (!store.trackFromBoard && store.phone.access != PhoneMusic.Access.Authorized) {
                { store.phone.openAccessSettings() }
            } else null,
        )
        AppView.Input -> InputScreen(
            active = store.state.input, available = store.state.available, cursor = r.inputCursor,
            music = store.state.music?.let { store.musicSource },
            progress = { if (showing) r.motion.progress else 0.0 }, lift = lift, aside = aside, head = head,
            onTap = { r.tapInput(it) },
        )
        AppView.Eq -> EQScreen(
            gains = store.state.eq, most = store.state.eqMost, band = r.eqBand,
            onBand = { r.pickBand(it) },
            // The preset's button plays the one haptic, as it goes down.
            onPreset = { store.apply(it) },
            onGain = { b, g -> r.gain(b, g) },
            roomOn = store.state.calStored && store.state.calOn,
            onRoom = { r.showRoom = true },
            onHold = { r.holding = it },
            aside = aside, head = head,
        )
        AppView.Mode -> ModeScreen(
            state = store.state, live = store.live, link = r.updateTitle ?: r.linkText, cursor = r.modeCursor, editing = r.editing,
            progress = { if (showing) r.motion.progress else 0.0 },
            direct = expanded, lift = lift, aside = aside, head = head, pressed = r.pressedControl,
            scrollLocked = r.paging || (showing && r.pullFrom != null) || r.holding,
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
    val ink by animateFloatAsState(if (r.hinting) 1f else if (pulling) 0.7f else 0.4f, tween(150), label = "grabInk")
    Box(
        modifier
            .padding(bottom = if (axis == Axis.Vertical) 6.dp else 0.dp, end = if (axis == Axis.Vertical) 0.dp else 6.dp)
            .size(if (axis == Axis.Vertical) 36.dp else 5.dp, if (axis == Axis.Vertical) 5.dp else 36.dp)
            .graphicsLayer { alpha = shown * ink }
            .background(z.ink, CircleShape),
    )
}

/**
 * Every touch on the card shows the pull bar. One that starts on the bar and goes along `axis`
 * (down, or on a foldable in landscape, right) pulls the card: it comes after the finger with a
 * little weight (`Pull`), held back past either end, and on letting go springs to whichever mode
 * the finger was heading for. One that goes sideways pages the cards. A card's own control (an EQ
 * column, a slider) can take the finger first.
 */
@Composable
private fun Modifier.stripGestures(r: RootState, travel: Float, axis: Axis): Modifier {
    // Read as the finger moves, like the card's size, which changes under a pull: starting the
    // gesture over each time it did would drop the finger.
    val travelNow by rememberUpdatedState(travel)
    return pointerInput(axis) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false)
            r.touchCard()
            val tracker = VelocityTracker()
            tracker.addPosition(down.uptimeMillis, down.position)
            val start = down.position / density
            val onBar = if (axis == Axis.Vertical) {
                abs(start.x - r.card.width / 2) < 90 && start.y > r.card.height - 44
            } else {
                abs(start.y - r.card.height / 2) < 90 && start.x > r.card.width - 44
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
                    if (travelNow > 0 && onBar && !r.holding && abs(along) > 6 && abs(along) > abs(across)) {
                        mode = 2
                        r.startPull()
                    } else if (ch.isConsumed || r.holding) {
                        mode = -1
                    } else if (hypot(t.x, t.y) >= 12 && abs(t.x) > abs(t.y)) {
                        mode = 1
                        r.readyOthers()
                        r.paging = true
                    } else if (hypot(t.x, t.y) >= 12) {
                        // Not a tap any more, on what's under it.
                        ch.consume()
                    }
                }
                when (mode) {
                    1 -> if (r.holding) {
                        r.cancelPage()
                        mode = -1
                    } else {
                        ch.consume()
                        r.dragPage(t.x, r.stride)
                    }
                    2 -> {
                        ch.consume()
                        r.movePull(along, travelNow)
                    }
                }
            }
            r.releaseCard()
            val v = tracker.calculateVelocity()
            when (mode) {
                1 -> r.endPage(t.x, v.x / density, r.stride)
                2 -> {
                    val along = if (axis == Axis.Vertical) t.y + v.y / density * 0.2f else t.x + v.x / density * 0.2f
                    r.endPull(along, travelNow)
                }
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
private fun StripEdges(margin: Float?, style: () -> CardStyle, content: @Composable () -> Unit) {
    when {
        margin == null -> Box(
            Modifier.fillMaxSize().graphicsLayer {
                clip = true
                shape = style().shape
            },
        ) { content() }
        margin == 0f -> Box(Modifier.fillMaxSize()) { content() }
        else -> {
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
    /** A foldable's wheel, drawn in its place on the whole screen; and as it is at rest. */
    stage: (() -> Duo.Wheel)? = null,
    rest: Duo.Wheel? = null,
    compact: Boolean = false,
    modifier: Modifier = Modifier,
) {
    val store = r.store
    ClickWheel(
        view = r.view,
        onView = { r.jump(it) },
        diameter = d,
        centerAction = r.centerAction,
        isPlaying = store.nowPlaying.isPlaying,
        volume = store.state.volume,
        accessibilityValue = r.wheelValue,
        onRotate = { r.rotate(it) },
        onVolume = { r.slideVolume(it) },
        onCenter = { r.center() },
        onPrevious = { r.side(-1) },
        onNext = { r.side(1) },
        onPlayPause = { store.togglePlay() },
        modifier = modifier.graphicsLayer {
            val k = 0.86f + 0.14f * r.appeared.value
            scaleX = k
            scaleY = k
            alpha = r.appeared.value
            rest?.let { transformOrigin = TransformOrigin(it.centre.x / it.screen.width, it.centre.y / it.screen.height) }
        },
        // Expanded, beyond the arc's ends is under the view bar.
        arcLabelsInward = edgeToEdge || r.expanded,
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
        expansion = { if (compact) 0f else r.pull.at },
        keySpread = spread,
        arcLabelRoom = labelRoom,
        stage = stage,
        rest = rest,
        onMenu = { r.showDevices = true },
        // A scrub is sent as one seek, once the finger is off and the wheel still.
        onRest = { store.commitScrub() },
    )
}
