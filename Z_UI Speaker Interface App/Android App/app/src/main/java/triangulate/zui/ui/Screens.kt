// What the glass display card shows for each view (Screens.swift).
package triangulate.zui.ui

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.Crossfade
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.Shadow
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.LayoutCoordinates
import androidx.compose.ui.layout.layout
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import triangulate.zui.design.AsRow
import triangulate.zui.design.Insets
import triangulate.zui.design.Kicker
import triangulate.zui.design.Logo
import triangulate.zui.design.MenuRow
import triangulate.zui.design.MiniSwitch
import triangulate.zui.design.PressButton
import triangulate.zui.design.PullRole
import triangulate.zui.design.PullStack
import triangulate.zui.design.RowCursor
import triangulate.zui.design.StatusDot
import triangulate.zui.design.Symbol
import triangulate.zui.design.SymbolIcon
import triangulate.zui.design.TickRow
import triangulate.zui.design.TickRowDefaults
import triangulate.zui.design.Z
import triangulate.zui.design.ZFont
import triangulate.zui.design.animatedCursor
import triangulate.zui.design.capsuleWell
import triangulate.zui.design.cursorHighlight
import triangulate.zui.design.PillGlass
import triangulate.zui.design.cursorShape
import triangulate.zui.design.mix
import triangulate.zui.design.padding
import triangulate.zui.design.pulled
import triangulate.zui.design.rowInset
import triangulate.zui.design.tall
import triangulate.zui.design.zspring
import triangulate.zui.model.AppView
import triangulate.zui.model.BoardState
import triangulate.zui.model.Crossover
import triangulate.zui.model.CustomControl
import triangulate.zui.model.EQBands
import triangulate.zui.model.EQPreset
import triangulate.zui.model.InputSource
import triangulate.zui.model.LiveReading
import triangulate.zui.model.DriverLevel
import triangulate.zui.model.ModeRow
import triangulate.zui.model.NowPlaying
import triangulate.zui.model.PowerSource
import triangulate.zui.model.Speaker
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** A tap with no ripple: the design's rows answer with the cursor, not a splash. */
fun Modifier.tap(onTap: () -> Unit): Modifier = clickable(interactionSource = null, indication = null, role = Role.Button, onClick = onTap)

// MARK: - Play

/**
 * The board's power, on the Now Playing card: solid while it's on, and a ring while it's off. It fills the
 * header row's round end, which is concentric with the card's corner. Without glass, which would have to be
 * drawn again on every frame of a pull.
 */
@Composable
private fun PowerButton(on: Boolean, modifier: Modifier = Modifier, onTap: () -> Unit) {
    val z = Z.colors
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val press by animateFloatAsState(if (pressed) 0.9f else 1f, zspring(0.25, 0.6), label = "press")
    val lit by animateFloatAsState(if (on) 1f else 0f, tween(200), label = "power")
    Box(
        modifier.size(Z.rowHeight)
            .toggleable(on, source, indication = null, role = Role.Switch) { onTap() }
            .semantics { contentDescription = "Board power" },
        contentAlignment = Alignment.Center,
    ) {
        Box(
            Modifier.graphicsLayer { scaleX = press; scaleY = press }.size(44.dp)
                .background(lerp(z.page.copy(alpha = 0.45f), z.ink, lit), CircleShape)
                .border(1.5.dp, z.ink.copy(alpha = 0.7f * (1 - lit)), CircleShape),
            contentAlignment = Alignment.Center,
        ) { SymbolIcon(Symbol.Power, lerp(z.ink, z.page, lit), 21.dp) }
    }
}

val cardInsets = Insets(Z.cardInset.value, Z.cardInset.value, Z.cardInset.value, Z.cardInset.value)

@Composable
fun NowPlayingScreen(
    np: NowPlaying,
    artwork: ImageBitmap?,
    /** Under "Nothing playing": what to do about it. */
    hint: String,
    /** Karaoke mode is on: the header says so in place of "Now Playing". */
    karaoke: Boolean,
    /** Source and link, shown top right: "Demo · BT · Stereo". */
    status: String,
    trackForward: Boolean,
    /** Whether the board is on, for its power button at the end of the header. Null leaves that out. */
    power: Boolean? = null,
    onPower: () -> Unit = {},
    /** How far in the words sit from the card's edges. Like what the other cards are given of a pull, read while laying out. */
    insets: () -> Insets = { cardInsets },
    /** Further in, for the top line alone: clear of what the system shows over the card's side. */
    headerInsets: () -> Insets = { Insets() },
    /** In the expanded mode, a tap on the art plays or pauses. */
    onTap: (() -> Unit)? = null,
    /** A tap on the hint: opens what it asks for (the notification access setting). */
    onHint: (() -> Unit)? = null,
) {
    val z = Z.colors
    val bg = z.background
    val shadow = with(LocalDensity.current) { Shadow(bg.copy(alpha = 0.35f), Offset.Zero, 8.dp.toPx()) }
    fun TextStyle.shaded() = copy(shadow = shadow)
    Box(
        Modifier
            .fillMaxSize()
            .then(if (onTap != null) Modifier.tap(onTap) else Modifier),
    ) {
        AlbumArt(np.title + "\u001F" + np.album, artwork, np.isPlaying, trackForward)
        // The art fills the whole card. Everything else sits on it, over shaded edges.
        Column(Modifier.fillMaxSize()) {
            Box(
                Modifier.fillMaxWidth().tall { insets().top + 80 }
                    .background(Brush.verticalGradient(listOf(bg.copy(alpha = 0.55f), bg.copy(alpha = 0f)))),
            )
            Spacer(Modifier.weight(1f))
            Box(
                Modifier.fillMaxWidth().height(210.dp).background(
                    Brush.verticalGradient(
                        0f to bg.copy(alpha = 0f), 0.45f to bg.copy(alpha = 0.5f), 1f to bg.copy(alpha = 0.82f),
                    ),
                ),
            )
        }
        Column(Modifier.fillMaxSize().padding(insets)) {
            Box(Modifier.padding(headerInsets)) {
                Box(
                    Modifier.fillMaxWidth().height(Z.rowHeight)
                        .padding(start = Z.rowTextInset, end = if (power == null) Z.rowTextInset else 0.dp),
                    contentAlignment = Alignment.CenterStart,
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Crossfade(karaoke, animationSpec = tween(300), label = "kicker") { k ->
                            Text(
                                if (k) "KARAOKE MODE" else AppView.Play.kicker.uppercase(),
                                style = ZFont.mono(10f, 0.8f).shaded(),
                                color = z.ink.copy(alpha = if (k) 1f else 0.85f), maxLines = 1,
                            )
                        }
                        Box(Modifier.weight(1f).padding(start = 8.dp), contentAlignment = Alignment.CenterEnd) {
                            Crossfade(status, animationSpec = tween(300), label = "status") { s ->
                                Text(
                                    s.uppercase(), style = ZFont.small(10f, tracking = 0.8f).shaded(),
                                    color = z.ink.copy(alpha = 0.75f), maxLines = 1, overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                        if (power != null) PowerButton(power, Modifier.padding(start = 9.dp), onPower)
                    }
                }
            }
            Spacer(Modifier.weight(1f).heightIn(min = 12.dp))
            // In a layer of its own: as the card grows this moves down, and isn't drawn again.
            Column(Modifier.graphicsLayer {}) {
                Column(
                    Modifier.fillMaxWidth().rowInset().padding(bottom = 10.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    val title = np.title.ifEmpty { "Nothing playing" }
                    Crossfade(title, animationSpec = tween(300), label = "title") { t ->
                        Text(
                            t, style = ZFont.inter(24f, -0.4f).shaded(), color = z.ink,
                            maxLines = 2, overflow = TextOverflow.Ellipsis,
                        )
                    }
                    val second = if (np.title.isEmpty()) hint.ifEmpty { " " } else np.artist.ifEmpty { " " }
                    Crossfade(second, animationSpec = tween(300), label = "artist") { a ->
                        val hinting = np.title.isEmpty() && onHint != null && hint.isNotEmpty()
                        Text(
                            a, style = ZFont.plain(15f).shaded(), color = z.ink.copy(alpha = 0.8f), maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = if (hinting) Modifier.tap { onHint?.invoke() } else Modifier,
                        )
                    }
                    Crossfade(np.album.ifEmpty { " " }, animationSpec = tween(300), label = "album") { a ->
                        Text(a, style = ZFont.plain(13f).shaded(), color = z.ink.copy(alpha = 0.6f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                val lit = if (np.duration > 0) (np.position / np.duration * TickRowDefaults.STANDARD).roundToInt() else 0
                TickRow(lit, Modifier.rowInset())
                AsRow {
                    Row(Modifier.fillMaxWidth()) {
                        val style = ZFont.small(11f).shaded()
                        Text(clock(np.position), style = style, color = z.ink.copy(alpha = 0.7f))
                        Spacer(Modifier.weight(1f))
                        Text(clock(np.duration), style = style, color = z.ink.copy(alpha = 0.7f))
                    }
                }
            }
        }
    }
}

private fun clock(t: Double): String {
    val s = max(0, t.toInt())
    return "${s / 60}:" + "%02d".format(s % 60)
}

/**
 * The album art, filling whatever it's given. Dims a little while paused. With no cover, a
 * plain field with the Triangulate mark, faint. A new track slides in from the side it came from.
 */
@Composable
fun AlbumArt(id: String, image: ImageBitmap?, playing: Boolean, forward: Boolean) {
    val z = Z.colors
    val dim by animateFloatAsState(if (playing) 0f else 0.12f, tween(300, easing = FastOutSlowInEasing), label = "dim")
    Box(Modifier.fillMaxSize().clipToBounds()) {
        AnimatedContent(
            targetState = Triple(id + if (image == null) "-blank" else "", image, forward),
            transitionSpec = {
                val dir = if (targetState.third) 1 else -1
                slideInHorizontally(tween(300, easing = FastOutSlowInEasing)) { it * dir } togetherWith fadeOut(tween(300))
            },
            contentKey = { it.first },
            label = "art",
        ) { (_, img, _) ->
            if (img != null) {
                Image(img, null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
            } else {
                Box(Modifier.fillMaxSize().background(z.shell), contentAlignment = Alignment.Center) {
                    Logo(z.ink.copy(alpha = 0.07f), 120.dp)
                }
            }
        }
        // SwiftUI's brightness(-0.12), near enough.
        Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = dim)))
    }
}

// MARK: - Input

@Composable
fun InputScreen(
    active: InputSource,
    available: Set<InputSource>,
    /** Whose music Bluetooth brings, if the board says. */
    music: String? = null,
    cursor: Int,
    /** The wheel's part-turn, while this card is showing. */
    progress: () -> Double,
    /** How far the card is pulled down, 0…1. */
    lift: () -> Float,
    /** What the system shows over the card's side, by its top: only what's beside it keeps clear. */
    aside: () -> Insets = { Insets() },
    head: () -> Insets = { Insets() },
    onTap: (Int) -> Unit,
) {
    val z = Z.colors
    val count = InputSource.entries.size
    val c = animatedCursor(RowCursor.of(cursor, progress(), 0 until count), cursor)
    // The rows sit as far from the card's top as from its sides, so the cursor's ends are
    // concentric with the card's corners, and the title goes underneath. Pulled down, they sit
    // as far from its bottom instead, and the title goes on top.
    PullStack(lift, Modifier.fillMaxSize()) {
        PillGlass(
            { c.glass.toFloat() }, { cursorShape(it, c.position, count, 2.dp.toPx()) }, z,
            // As tall as its rows, whatever room there is, so they aren't measured again as it grows.
            Modifier.pulled(PullRole.Rows, lift).padding { aside().lifted(lift) }.heightIn(max = (ModeLayout.height(count) + 2).dp),
        ) {
            Column(
                Modifier.cursorHighlight({ c }, count, z),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                InputSource.entries.forEachIndexed { index, source ->
                    val ok = source in available
                    MenuRow(
                        source.title, c.lit(index), Modifier.tap { onTap(index) }.semantics {
                            stateDescription = if (source == active) "Selected" else ""
                        },
                        enabled = ok, dot = source == active,
                    ) {
                        Text(if (!ok) "Not connected" else if (source == InputSource.Bluetooth && music != null) music else source.detail, maxLines = 1)
                    }
                }
            }
        }
        AsRow(Modifier.pulled(PullRole.Foot, lift)) { Kicker(AppView.Input.kicker) }
        AsRow(Modifier.pulled(PullRole.Head, lift).padding(head)) { Kicker(AppView.Input.kicker) }
    }
}

// MARK: - EQ

@Composable
fun EQScreen(
    gains: List<Int>,
    /** The most a band goes up or down, in dB. */
    most: Int,
    band: Int,
    onBand: (Int) -> Unit,
    onPreset: (EQPreset) -> Unit,
    onGain: (Int, Int) -> Unit,
    /** Room correction: stored on the board and in use, and opening its sheet. */
    roomOn: Boolean,
    onRoom: () -> Unit,
    /** A control here has the finger: the cards mustn't page under it. */
    onHold: (Boolean) -> Unit,
    /** What the system shows over the card's side, by its top: only what's beside it keeps clear. */
    aside: () -> Insets = { Insets() },
    head: () -> Insets = { Insets() },
) {
    val z = Z.colors
    Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        AsRow(Modifier.padding(head)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Kicker(AppView.Eq.kicker)
                Spacer(Modifier.weight(1f))
                Crossfade(EQPreset.matching(gains)?.title?.uppercase() ?: "CUSTOM", animationSpec = tween(200), label = "preset") {
                    Text(it, style = ZFont.small(10f, tracking = 0.8f), color = z.muted)
                }
            }
        }
        Row(Modifier.weight(1f).fillMaxWidth().padding(aside).rowInset()) {
            for (b in 0 until 5) {
                EQBand(b, gains[b], most, b == band, { onBand(b) }, { onGain(b, it) }, onHold, Modifier.weight(1f).fillMaxHeight())
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            PresetBar(EQPreset.matching(gains), onPreset, Modifier.weight(1f))
            RoomKey(roomOn, onRoom)
        }
    }
}

/**
 * One EQ band: its column of ticks, with its frequency and gain under it. The whole band takes
 * the finger: tap it to choose the band, or drag up and down anywhere on it and the gain follows
 * the finger's height against the column, tick by tick.
 */
@Composable
private fun EQBand(
    index: Int,
    gain: Int,
    most: Int,
    selected: Boolean,
    onSelect: () -> Unit,
    onGain: (Int) -> Unit,
    onHold: (Boolean) -> Unit,
    modifier: Modifier,
) {
    val z = Z.colors
    val select by rememberUpdatedState(onSelect)
    val setGain by rememberUpdatedState(onGain)
    val hold by rememberUpdatedState(onHold)
    val half by rememberUpdatedState(most / EQBands.STEP)
    val box = remember { arrayOfNulls<LayoutCoordinates>(2) }   // the band, and its column
    val scale by animateFloatAsState(if (selected) 1.06f else 1f, tween(200), label = "band")
    val density = LocalDensity.current.density
    Box(
        modifier
            .onGloballyPositioned { box[0] = it }
            .semantics {
                contentDescription = "${EQBands.labels[index]} hertz"
                stateDescription = "$gain decibels"
            }
            .pointerInput(Unit) { detectTapGestures { select() } }
            .pointerInput(Unit) {
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    var claimed: Boolean? = null
                    while (true) {
                        val event = awaitPointerEvent()
                        val ch = event.changes.firstOrNull { it.id == down.id } ?: break
                        if (!ch.pressed) break
                        val d = ch.position - down.position
                        if (claimed == null) {
                            if (hypot(d.x, d.y) / density <= 6) continue
                            val vertical = abs(d.y) > abs(d.x)
                            claimed = vertical
                            if (vertical) hold(true)
                        }
                        if (claimed != true) continue
                        ch.consume()
                        val outer = box[0] ?: continue
                        val column = box[1] ?: continue
                        val r = outer.localBoundingBoxOf(column)
                        if (r.height <= 0) continue
                        // Above or below the column holds at its top or bottom tick.
                        val row = ((ch.position.y - r.top) / r.height * 2 * half).roundToInt().coerceIn(0, 2 * half)
                        setGain((half - row) * EQBands.STEP)
                    }
                    if (claimed == true) hold(false)
                }
            },
        contentAlignment = Alignment.Center,
    ) {
        Column(
            Modifier.fillMaxSize(),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterVertically),
        ) {
            EQColumn(gain, most, selected, Modifier.weight(1f, fill = false).onGloballyPositioned { box[1] = it })
            Column(
                Modifier.graphicsLayer { scaleX = scale; scaleY = scale },
                horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                val ink = if (selected) z.ink else z.dim
                Text(EQBands.labels[index], style = ZFont.small(10f), color = ink)
                Text(if (gain > 0) "+$gain" else "$gain", style = ZFont.small(11f), color = ink)
            }
        }
    }
}

/**
 * Thirteen ticks: 0 dB in the middle, 2 dB per tick up and down. Stretches with the card, so a
 * tall one (pulled down, or a foldable's) isn't left empty.
 */
@Composable
private fun EQColumn(gain: Int, most: Int, selected: Boolean, modifier: Modifier) {
    val z = Z.colors
    val half = most / EQBands.STEP
    val level = Math.round(gain / EQBands.STEP.toDouble()).toInt()
    Column(
        modifier.heightIn(max = 340.dp).fillMaxHeight(),
        verticalArrangement = Arrangement.SpaceBetween,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        for (row in 0..2 * half) {
            val r = half - row
            val on = r == 0 || (level > 0 && r in 1..level) || (level < 0 && r < 0 && r >= level)
            val t by animateFloatAsState(
                if (on) 1f else 0f, tween(160, delayMillis = abs(r) * 60 / half, easing = FastOutSlowInEasing), label = "tick",
            )
            val sel by animateFloatAsState(if (selected) 1f else 0f, tween(200), label = "sel")
            val lit = z.muted.mix(z.tickActive, sel)
            Box(
                // Wider, not taller, when it's chosen: its ticks stay level with the others.
                Modifier
                    .size((18 + 4 * t + 3 * sel).dp, 2.dp)
                    .background(z.tickIdle.copy(alpha = 0.28f).mix(lit, t), CircleShape),
            )
        }
    }
}

/**
 * Beside the presets: room correction, which sits underneath them. Its dot is lit while a
 * correction is in use. A row tall at the card's foot, so it's concentric with the corner.
 */
@Composable
private fun RoomKey(on: Boolean, action: () -> Unit) {
    val z = Z.colors
    PressButton(
        action,
        Modifier
            .height(Z.rowHeight)
            .capsuleWell(z)
            .semantics { contentDescription = "Room correction"; stateDescription = if (on) "On" else "Off" },
    ) {
        Row(
            Modifier.padding(horizontal = Z.rowTextInset),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            StatusDot(on)
            Text("Room", style = ZFont.small(11f, strong = on), color = if (on) z.ink else z.secondary)
        }
    }
}

/**
 * The presets, across the card's foot. A row tall, so its ends are concentric with the card's
 * bottom corners; the white pick is inset the same on every side, so it's concentric too.
 */
@Composable
private fun PresetBar(active: EQPreset?, onPick: (EQPreset) -> Unit, modifier: Modifier) {
    val z = Z.colors
    val at by animateFloatAsState(active?.ordinal?.toFloat() ?: -1f, tween(220, easing = FastOutSlowInEasing), label = "pick")
    val shown by animateFloatAsState(if (active != null) 1f else 0f, tween(220), label = "shown")
    val count = EQPreset.entries.size
    Row(
        modifier
            .height(Z.rowHeight)
            .capsuleWell(z)
            .padding(4.dp)
            .drawWithContent {
                if (shown > 0f && at >= 0f) {
                    val slot = size.width / count
                    drawRoundRect(
                        z.ink, topLeft = Offset(at * slot, 0f), size = androidx.compose.ui.geometry.Size(slot, size.height),
                        cornerRadius = androidx.compose.ui.geometry.CornerRadius(size.height / 2), alpha = shown,
                    )
                }
                drawContent()
            },
    ) {
        for (preset in EQPreset.entries) {
            val on = preset == active
            PressButton({ onPick(preset) }, Modifier.weight(1f).fillMaxHeight()) {
                Text(preset.title, style = ZFont.small(11f, strong = on), color = if (on) z.page else z.secondary, maxLines = 1)
            }
        }
    }
}

// MARK: - Mode

object ModeLayout {
    const val SLACK_TOP = 6f
    const val SLACK_BOTTOM = 14f

    /** Where row `row` sits in the list: the custom rows, from `first` on, come after the separator. */
    fun slot(row: Int, first: Int) = if (row < first) row else row + 1

    /** The list's height for `slots` rows, the separator counted as one. */
    fun height(slots: Int) = slots * Z.rowHeight.value + max(0, slots - 1) * 2
}

/** Lays this out `top` and `bottom` taller than it reports, reaching past its frame (negative padding). */
private fun Modifier.bleed(top: Dp, bottom: Dp): Modifier = layout { measurable, constraints ->
    val t = top.roundToPx()
    val b = bottom.roundToPx()
    val p = measurable.measure(constraints.copy(
        minHeight = constraints.minHeight + t + b,
        maxHeight = if (constraints.hasBoundedHeight) constraints.maxHeight + t + b else constraints.maxHeight,
    ))
    layout(p.width, max(0, p.height - t - b)) { p.place(0, -t) }
}

@Composable
fun ModeScreen(
    state: BoardState,
    /** The power draw, as it streams in. Only the meter's own readout reads it. */
    live: LiveReading,
    /** The board link: "Demo board", "Connecting…", or the board's name. */
    link: String,
    /** The row the cursor is on: the app's own (`modeRows`), then the board's custom controls. */
    cursor: Int,
    /** The wheel is setting the slider under the cursor (the crossover, the bass, the LEDs, the chimes, or a custom slider). */
    editing: Boolean,
    progress: () -> Double,
    /** The expanded mode: sliders are set by dragging along their row. */
    direct: Boolean,
    lift: () -> Float,
    /** What the system shows over the card's side, by its top: only what's beside it keeps clear. */
    aside: () -> Insets = { Insets() },
    head: () -> Insets = { Insets() },
    /** A custom button just pressed, by `id`: its row says so for a moment. */
    pressed: String?,
    /** The cards are being swiped or pulled, or a slider dragged: the list holds still. */
    scrollLocked: Boolean,
    onTap: (Int) -> Unit,
    /** A slider dragged to a level: its row, and the level. */
    onLevel: (Int, Int) -> Unit,
    onHold: (Boolean) -> Unit,
) {
    val z = Z.colors
    val custom = state.custom
    // The first custom control's row. Rows before it are the app's own.
    val first = state.modeRows.size
    val last = first - 1 + custom.size
    val wheel = animatedCursor(RowCursor.of(cursor, progress(), 0..last), cursor)
    val c = if (custom.isEmpty()) wheel else wheel.skippingGap(first - 1)
    val slots = if (custom.isEmpty()) first else first + 1 + custom.size
    val scroll = rememberScrollState()
    val density = LocalDensity.current.density
    val rowStride = (Z.rowHeight.value + 2) * density

    /** Scrolls just enough that slot `slot` is in view. */
    suspend fun reveal(slot: Int) {
        val top = (ModeLayout.SLACK_TOP * density + slot * rowStride).toInt()
        val bottom = top + (Z.rowHeight.value * density).toInt()
        val view = scroll.viewportSize
        if (view <= 0) return
        val target = when {
            top - (ModeLayout.SLACK_TOP * density).toInt() < scroll.value -> top - (ModeLayout.SLACK_TOP * density).toInt()
            bottom + (ModeLayout.SLACK_BOTTOM * density).toInt() > scroll.value + view -> bottom + (ModeLayout.SLACK_BOTTOM * density).toInt() - view
            else -> return
        }
        scroll.animateScrollTo(target.coerceIn(0, scroll.maxValue), tween(220, easing = FastOutSlowInEasing))
    }
    var lastCursor by remember { mutableStateOf(cursor) }
    LaunchedEffect(cursor) {
        // Keep the cursor's row in view, and the next one the way it's going.
        val ahead = if (cursor == lastCursor) min(last, cursor + 1) else min(last, max(0, cursor + if (cursor > lastCursor) 1 else -1))
        lastCursor = cursor
        reveal(ModeLayout.slot(ahead, first))
    }
    // And as the card leaves its resting place, and is back there.
    val cursorSlot by rememberUpdatedState(ModeLayout.slot(cursor, first))
    LaunchedEffect(lift) { snapshotFlow { lift() == 0f }.collect { reveal(cursorSlot) } }

    PullStack(lift, Modifier.fillMaxSize()) {
        // More rows than fit: the list fades out at the edge they're past. How far past changes
        // with every frame of a pull; whether they are seldom does.
        val above by remember { derivedStateOf { scroll.value > 1 } }
        val below by remember { derivedStateOf { scroll.value < scroll.maxValue - 1 } }
        val fadeAbove by animateFloatAsState(if (above) 1f else 0f, tween(200), label = "above")
        val fadeBelow by animateFloatAsState(if (below) 1f else 0f, tween(200), label = "below")
        Box(
            Modifier
                .pulled(PullRole.Rows, lift)
                .padding { aside().lifted(lift) }
                .heightIn(max = ModeLayout.height(slots).dp)
                // A little room past the first and last rows, inside the scroll's clip, for the
                // cursor's give at either end and for the fades.
                .bleed(ModeLayout.SLACK_TOP.dp, ModeLayout.SLACK_BOTTOM.dp)
                .graphicsLayer(compositingStrategy = CompositingStrategy.Offscreen)
                .drawWithContent {
                    drawContent()
                    val topH = ModeLayout.SLACK_TOP * 2 * density
                    val botH = ModeLayout.SLACK_BOTTOM * density
                    drawRect(
                        Brush.verticalGradient(
                            listOf(Color.Black.copy(alpha = 1 - fadeAbove), Color.Black),
                            startY = 0f, endY = topH,
                        ),
                        size = androidx.compose.ui.geometry.Size(size.width, topH), blendMode = BlendMode.DstIn,
                    )
                    drawRect(
                        Brush.verticalGradient(
                            listOf(Color.Black, Color.Black.copy(alpha = 1 - fadeBelow)),
                            startY = size.height - botH, endY = size.height,
                        ),
                        topLeft = Offset(0f, size.height - botH),
                        size = androidx.compose.ui.geometry.Size(size.width, botH), blendMode = BlendMode.DstIn,
                    )
                }
                .verticalScroll(scroll, enabled = !scrollLocked),
        ) {
            PillGlass(
                { c.glass.toFloat() }, { cursorShape(it, c.position, slots, 2.dp.toPx()) }, z,
                Modifier.padding(top = ModeLayout.SLACK_TOP.dp, bottom = ModeLayout.SLACK_BOTTOM.dp),
            ) {
                Column(
                    Modifier.cursorHighlight({ c }, slots, z),
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    state.modeRows.forEachIndexed { row, kind ->
                        androidx.compose.runtime.key(kind) {
                            when (kind) {
                                ModeRow.Output -> MenuRow("Output", c.lit(row), Modifier.tap { onTap(row) }) {
                                    Text(state.channel.detail)
                                    AnimatedContent(
                                        state.channel,
                                        transitionSpec = {
                                            slideInVertically(tween(220)) { it } + fadeIn(tween(220)) togetherWith
                                                slideOutVertically(tween(220)) { -it } + fadeOut(tween(220))
                                        },
                                        modifier = Modifier.clipToBounds(), label = "channel",
                                    ) { Text(it.title) }
                                }
                                ModeRow.Speaker -> MenuRow("Plays on", c.lit(row), Modifier.tap { onTap(row) }) {
                                    val speaker = state.speaker ?: Speaker.A
                                    Text("${speaker.other.title} off")
                                    AnimatedContent(
                                        speaker,
                                        transitionSpec = {
                                            slideInVertically(tween(220)) { it } + fadeIn(tween(220)) togetherWith
                                                slideOutVertically(tween(220)) { -it } + fadeOut(tween(220))
                                        },
                                        modifier = Modifier.clipToBounds(), label = "speaker",
                                    ) { Text(it.title) }
                                }
                                ModeRow.Crossover -> {
                                    val hz = state.crossover ?: Crossover.MIN
                                    MenuRow(
                                        "Crossover", c.lit(row),
                                        Modifier.tap { onTap(row) }
                                            .levelDrag(direct, row, hz, onLevel, onHold, step = 200, range = Crossover.MIN..Crossover.MAX),
                                    ) {
                                        SliderValue(
                                            ((hz - Crossover.MIN) * 100.0 / (Crossover.MAX - Crossover.MIN)).roundToInt(),
                                            open = (editing && cursor == row) || direct, lit = c.lit(row), text = Crossover.text(hz),
                                        )
                                    }
                                }
                                ModeRow.LevelA, ModeRow.LevelB -> {
                                    val speaker = if (kind == ModeRow.LevelA) Speaker.A else Speaker.B
                                    val db = state.level(speaker)
                                    MenuRow(
                                        "${speaker.title} level", c.lit(row),
                                        Modifier.tap { onTap(row) }
                                            .levelDrag(direct, row, db, onLevel, onHold, step = 1, range = DriverLevel.MIN..DriverLevel.MAX),
                                    ) {
                                        if (state.levelsClamped && db < 0) Text("Clamped")
                                        SliderValue(
                                            DriverLevel.percent(db), open = (editing && cursor == row) || direct,
                                            lit = c.lit(row), text = DriverLevel.text(db),
                                        )
                                    }
                                }
                                ModeRow.Karaoke -> MenuRow("Karaoke", c.lit(row), Modifier.tap { onTap(row) }) {
                                    Text(if (state.karaoke) "On" else "Off")
                                    MiniSwitch(state.karaoke, c.lit(row))
                                }
                                ModeRow.LowBass -> {
                                    val level = state.lowBass ?: 0
                                    MenuRow("Low-volume bass", c.lit(row), Modifier.tap { onTap(row) }.levelDrag(direct, row, level, onLevel, onHold)) {
                                        SliderValue(
                                            level, open = (editing && cursor == row) || direct, lit = c.lit(row),
                                            text = if (level == 0) "Off" else "$level%",
                                        )
                                    }
                                }
                                ModeRow.Leds -> MenuRow("LEDs", c.lit(row), Modifier.tap { onTap(row) }.levelDrag(direct, row, state.led, onLevel, onHold)) {
                                    SliderValue(state.led, open = (editing && cursor == row) || direct, lit = c.lit(row))
                                }
                                ModeRow.Chimes -> {
                                    val level = state.chime ?: 0
                                    MenuRow("Chimes", c.lit(row), Modifier.tap { onTap(row) }.levelDrag(direct, row, level, onLevel, onHold)) {
                                        SliderValue(
                                            level, open = (editing && cursor == row) || direct, lit = c.lit(row),
                                            text = if (level == 0) "Off" else "$level%",
                                        )
                                    }
                                }
                                ModeRow.Power -> MenuRow("Power", c.lit(row), Modifier.tap { onTap(row) }) {
                                    Text(if (state.isOn) "On" else "Off")
                                    MiniSwitch(state.isOn, c.lit(row))
                                }
                                ModeRow.Board -> MenuRow("Board", c.lit(row), Modifier.tap { onTap(row) }) {
                                    Crossfade(link, animationSpec = tween(300), label = "link") { Text(it, maxLines = 1) }
                                    SymbolIcon(Symbol.Chevron, androidx.compose.material3.LocalContentColor.current, 11.dp)
                                }
                                ModeRow.Guide -> MenuRow("Setup guide", c.lit(row), Modifier.tap { onTap(row) }) {
                                    SymbolIcon(Symbol.Chevron, androidx.compose.material3.LocalContentColor.current, 11.dp)
                                }
                            }
                        }
                    }
                    if (custom.isNotEmpty()) {
                        Separator()
                        custom.forEachIndexed { k, control ->
                            val row = first + k
                            CustomRow(control, row, c.lit(ModeLayout.slot(row, first)), pressed, editing, cursor, direct, onTap, onLevel, onHold)
                        }
                    }
                }
            }
        }
        Meter(state.power, state.mostAmps, live, Modifier.pulled(PullRole.Foot, lift))
        Meter(state.power, state.mostAmps, live, Modifier.pulled(PullRole.Head, lift).padding(head))
    }
}

/** Between the app's own rows and the board's: a row tall, so the rows keep their rhythm. */
@Composable
private fun Separator() {
    val z = Z.colors
    Row(
        Modifier.fillMaxWidth().height(Z.rowHeight).padding(horizontal = Z.rowTextInset).semantics { heading() },
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Kicker("Custom elements")
        Box(Modifier.weight(1f).height(1.dp).background(z.ink.copy(alpha = 0.12f)))
    }
}

/**
 * A control the board's firmware asked for, set like the app's own rows: a button reads "Press"
 * (and "Sent" once pressed), a toggle like Karaoke, a slider like the LEDs.
 */
@Composable
private fun CustomRow(
    control: CustomControl, row: Int, lit: Double, pressed: String?, editing: Boolean, cursor: Int, direct: Boolean,
    onTap: (Int) -> Unit, onLevel: (Int, Int) -> Unit, onHold: (Boolean) -> Unit,
) {
    when (control.kind) {
        CustomControl.Kind.Button -> MenuRow(control.name, lit, Modifier.tap { onTap(row) }) {
            Crossfade(pressed == control.id, animationSpec = tween(200), label = "sent") { Text(if (it) "Sent" else "Press") }
        }
        CustomControl.Kind.Toggle -> MenuRow(control.name, lit, Modifier.tap { onTap(row) }) {
            Text(if (control.isOn) "On" else "Off")
            MiniSwitch(control.isOn, lit)
        }
        CustomControl.Kind.Slider -> MenuRow(
            control.name, lit, Modifier.tap { onTap(row) }.levelDrag(direct, row, control.level, onLevel, onHold),
        ) {
            SliderValue(control.level, open = (editing && cursor == row) || direct, lit = lit)
        }
    }
}

/** Sideways along a slider's row, in the expanded mode: one `step` for every 10 points, from where it was. */
@Composable
private fun Modifier.levelDrag(
    direct: Boolean, row: Int, level: Int, onLevel: (Int, Int) -> Unit, onHold: (Boolean) -> Unit,
    step: Int = 5, range: IntRange = 0..100,
): Modifier {
    if (!direct) return this
    val now by rememberUpdatedState(level)
    val set by rememberUpdatedState(onLevel)
    val hold by rememberUpdatedState(onHold)
    val density = LocalDensity.current.density
    return pointerInput(row) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false)
            var claimed: Boolean? = null
            var from = now
            while (true) {
                val event = awaitPointerEvent()
                val ch = event.changes.firstOrNull { it.id == down.id } ?: break
                if (!ch.pressed) break
                val d = (ch.position - down.position) / density
                if (claimed == null) {
                    if (hypot(d.x, d.y) <= 4) continue
                    val sideways = abs(d.x) > abs(d.y)
                    claimed = sideways
                    if (sideways) {
                        from = now
                        hold(true)
                    }
                }
                if (claimed != true) continue
                ch.consume()
                val steps = (d.x / 10).roundToInt()
                set(row, ((from / step + steps) * step).coerceIn(range))
            }
            if (claimed == true) hold(false)
        }
    }
}

/** A slider's trailing side: its level, with its scale beside it while it's being set. */
@Composable
private fun SliderValue(level: Int, open: Boolean, lit: Double, text: String = "$level%") {
    AnimatedVisibility(
        open,
        enter = scaleIn(tween(220), 0.6f, androidx.compose.ui.graphics.TransformOrigin(1f, 0.5f)) + fadeIn(tween(220)),
        exit = scaleOut(tween(220), 0.6f, androidx.compose.ui.graphics.TransformOrigin(1f, 0.5f)) + fadeOut(tween(220)),
    ) {
        TickRow(Math.round(level / 5.0).toInt(), Modifier.width(84.dp), total = 20, onCursor = lit)
    }
    Text(text)
}

/** The title, then the power meter: where the power comes from, and how much is drawn. */
@Composable
private fun Meter(source: PowerSource, most: Double?, live: LiveReading, modifier: Modifier) {
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        AsRow { Kicker(AppView.Mode.kicker) }
        PowerReadout(source, most, live)
    }
}

/**
 * The Mode card's power meter: ticks for the current, with one held at its peak, then the figures.
 * `most`: the most the board may draw, where the ticks end; null from firmware that doesn't say.
 */
@Composable
private fun PowerReadout(source: PowerSource, most: Double?, live: LiveReading) {
    val z = Z.colors
    val full = most ?: 5.0
    fun tick(amps: Double) = ((amps / full).coerceIn(0.0, 1.0) * TickRowDefaults.STANDARD).roundToInt()
    val peak = live.peak
    Column(Modifier.semantics(mergeDescendants = true) {}) {
        TickRow(tick(live.amps), Modifier.rowInset(), animated = false, mark = peak?.let { maxOf(1, tick(it)) - 1 })
        AsRow {
            Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Figures(
                    "%.2f A".format(live.amps) + if (peak == null) "" else " average",
                    if (peak == null) "" else "%.2f A peak in 10 s".format(peak), z.ink,
                )
                Figures(
                    source.title + " · %.1f V".format(live.volts),
                    "%.1f W".format(live.watts) + if (most == null) "" else " · limit %.1f A".format(most), z.muted,
                )
            }
        }
    }
}

@Composable
private fun Figures(left: String, right: String, color: androidx.compose.ui.graphics.Color) {
    Row(Modifier.fillMaxWidth()) {
        val style = ZFont.small(11f)
        Text(left, Modifier.weight(1f), style = style, color = color, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Spacer(Modifier.width(8.dp))
        Text(right, style = style, color = color, maxLines = 1)
    }
}
