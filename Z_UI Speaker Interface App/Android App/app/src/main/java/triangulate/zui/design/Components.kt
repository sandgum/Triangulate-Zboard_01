// Small pieces shared by every screen (Components.swift).
package triangulate.zui.design

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.AnimationSpec
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.scale
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Outline
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.layoutId
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import androidx.compose.foundation.shape.AbsoluteRoundedCornerShape
import androidx.compose.foundation.shape.CornerSize
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.ClipOp
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.layout.layout
import androidx.compose.ui.unit.Density
import com.kyant.backdrop.backdrops.layerBackdrop
import com.kyant.backdrop.backdrops.rememberLayerBackdrop
import com.kyant.backdrop.drawBackdrop
import com.kyant.backdrop.effects.lens
import com.kyant.backdrop.highlight.Highlight
import kotlin.math.roundToInt

/** Uppercase label above each screen ("NOW PLAYING"). */
@Composable
fun Kicker(text: String, modifier: Modifier = Modifier) {
    Text(text.uppercase(), modifier, style = ZFont.mono(10f, 0.8f), color = Z.colors.muted, maxLines = 1)
}

/** The glowing status dot. Filled = live; ring = idle; pulses while waiting. */
@Composable
fun StatusDot(on: Boolean, dark: Boolean = false, pulsing: Boolean = false) {
    val z = Z.colors
    val ink = if (dark) z.page else z.ink
    val scale by animateFloatAsState(if (on) 1f else 0.85f, zspring(0.3, 0.5), label = "dot")
    val pulse = if (pulsing) {
        val t = rememberInfiniteTransition(label = "pulse")
        t.animateFloat(0.3f, 1f, infiniteRepeatable(tween(700, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "a").value
    } else 1f
    val ring = if (dark) z.page.copy(alpha = 0.5f) else z.dim
    Canvas(Modifier.size(6.dp).graphicsLayer { alpha = pulse; scaleX = scale; scaleY = scale }) {
        val r = size.minDimension / 2
        if (on) {
            if (!dark) drawCircle(ink.copy(alpha = 0.35f), r * 2.4f)
            drawCircle(ink, r)
        } else {
            drawCircle(ring, r - 0.5.dp.toPx(), style = androidx.compose.ui.graphics.drawscope.Stroke(1.dp.toPx()))
        }
    }
}

/** The design's row of thin ticks (45 by default) used for progress, volume and power. */
object TickRowDefaults {
    /** Ticks in a row: the Now Playing card's track, the Mode card's power. */
    const val STANDARD = 45
}

/**
 * A row of `total` ticks, `lit` of them lit. `animated`: off for a live reading that changes
 * several times a second, so its ticks change in place. `onCursor`: how much of a list's white
 * cursor sits under the row; the ticks darken to match its text.
 */
@Composable
fun TickRow(
    lit: Int,
    modifier: Modifier = Modifier,
    total: Int = TickRowDefaults.STANDARD,
    animated: Boolean = true,
    onCursor: Double = 0.0,
    /** One more tick that's lit by itself, past the others: a peak. */
    mark: Int? = null,
) {
    val z = Z.colors
    val shown by animateFloatAsState(
        lit.toFloat(),
        if (animated) tween(150, easing = FastOutSlowInEasing) else snap(),
        label = "ticks",
    )
    val active = z.tickActive.mix(z.page, onCursor)
    val idle = z.tickIdle.mix(z.page.copy(alpha = 0.3f), onCursor)
    Canvas(modifier.fillMaxWidth().height(12.dp)) {
        val w = 2.dp.toPx()
        val gap = if (total > 1) (size.width - w * total) / (total - 1) else 0f
        for (i in 0 until total) {
            val on = if (i == mark) 1f else (shown - i).coerceIn(0f, 1f)
            val h = (8f + 2f * on).dp.toPx()
            val x = i * (w + gap)
            drawRoundRect(
                androidx.compose.ui.graphics.lerp(idle, active, on),
                topLeft = Offset(x, (size.height - h) / 2),
                size = Size(w, h),
                cornerRadius = CornerRadius(1.dp.toPx()),
            )
        }
    }
}

/** An iPod-style menu row. The cursor is a white pill that slides between rows. */
@Composable
fun MenuRow(
    title: String,
    lit: Double,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    dot: Boolean? = null,
    trailing: @Composable RowScope.() -> Unit,
) {
    val z = Z.colors
    Row(
        modifier.fillMaxWidth().height(Z.rowHeight).padding(horizontal = Z.rowTextInset),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        if (dot != null) StatusDot(on = dot, dark = lit > 0.5)
        Text(
            title,
            Modifier.weight(1f, fill = true),
            style = ZFont.inter(15f),
            color = (if (enabled) z.ink else z.dim).mix(z.page, lit),
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        CompositionLocalProvider(
            LocalContentColor provides z.muted.mix(z.page.copy(alpha = 0.65f), lit),
            LocalTextStyle provides ZFont.small(11f),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                trailing()
            }
        }
    }
}

/** A small on/off switch for a row's trailing side. Its knob is inset evenly in the track, so the two are concentric. */
@Composable
fun MiniSwitch(on: Boolean, lit: Double = 0.0) {
    val z = Z.colors
    val ink = z.ink.mix(z.page, lit)
    val page = z.page.mix(z.ink, lit)
    val t by animateFloatAsState(if (on) 1f else 0f, zspring(0.3, 0.8), label = "switch")
    Canvas(Modifier.size(32.dp, 18.dp)) {
        val r = size.height / 2
        val inset = 2.5.dp.toPx()
        drawRoundRect(ink.copy(alpha = 0.1f + 0.9f * t), cornerRadius = CornerRadius(r))
        if (t < 1f) {
            drawRoundRect(
                ink.copy(alpha = 0.3f * (1 - t)),
                topLeft = Offset(0.5.dp.toPx(), 0.5.dp.toPx()),
                size = Size(size.width - 1.dp.toPx(), size.height - 1.dp.toPx()),
                cornerRadius = CornerRadius(r),
                style = androidx.compose.ui.graphics.drawscope.Stroke(1.dp.toPx()),
            )
        }
        val knob = r - inset
        val x = r + (size.width - 2 * r) * t
        drawCircle(androidx.compose.ui.graphics.lerp(ink.copy(alpha = 0.75f), page, t), knob, Offset(x, r))
    }
}

// MARK: - The row cursor

/** A list's cursor: where it sits, in rows, and how far the wheel has pulled it off its row. */
@Immutable
data class RowCursor(
    /** In rows: the chosen row plus the wheel's part-turn, held back past the first and last. */
    val position: Double,
    /** White on its row; turns to glass as the wheel pulls it toward the next one. */
    val glass: Double,
) {
    /** How much white sits under row `i`. */
    fun lit(i: Int): Double = (1 - glass.coerceIn(0.0, 1.0)) * max(0.0, 1 - abs(i - position))

    /**
     * The same cursor in a list with a row-tall gap after `row` (a separator): rows past it sit
     * one further down. Between `row` and the next, the cursor crosses the gap too.
     */
    fun skippingGap(after: Int): RowCursor {
        val r = after.toDouble()
        val p = when {
            position <= r -> position
            position >= r + 1 -> position + 1
            else -> r + 2 * (position - r)
        }
        return RowCursor(p, glass)
    }

    companion object {
        fun of(cursor: Int, progress: Double, rows: IntRange): RowCursor {
            var p = cursor + pull(progress)
            val lo = rows.first.toDouble()
            val hi = rows.last.toDouble()
            if (p < lo) p = lo - (lo - p) * 0.2
            if (p > hi) p = hi + (p - hi) * 0.2
            // Only the wheel's pull turns it to glass, as soon as the wheel moves.
            val raw = cursor + progress
            val held = when {
                raw < lo -> lo - (lo - raw) * 0.2
                raw > hi -> hi + (raw - hi) * 0.2
                else -> raw
            }
            val glass = min(1.0, 2 * sin(PI * min(0.5, abs(held - cursor))))
            return RowCursor(p, glass)
        }

        /**
         * How far the cursor has moved off its option for the wheel's part-turn `x` (in clicks):
         * slowly at first, as if its option held on to it, then faster, to arrive halfway across
         * just as the wheel clicks and it jumps the rest.
         */
        fun pull(x: Double): Double {
            val u = abs(x) / 0.5                          // 1 at the jump
            val f = if (u <= 1) 0.35 * u + 0.65 * u * u else 1 + (u - 1) * 1.65
            return (if (x < 0) -0.5 else 0.5) * f
        }
    }
}

/**
 * The cursor as shown: it lands on a new row with a quick spring, and follows the wheel between
 * clicks with a shorter one, so a landing still under way carries on into the next turn.
 */
@Composable
fun animatedCursor(target: RowCursor, index: Int): RowCursor {
    val pos = remember { Animatable(target.position.toFloat()) }
    val glass = remember { Animatable(target.glass.toFloat()) }
    var last by remember { mutableIntStateOf(index) }
    LaunchedEffect(target, index) {
        val spec: AnimationSpec<Float> = if (index != last) Springs.landing() else Springs.following()
        last = index
        launch { pos.animateTo(target.position.toFloat(), spec) }
        launch { glass.animateTo(target.glass.toFloat(), spec) }
    }
    return RowCursor(pos.value.toDouble(), glass.value.toDouble())
}

/** The cursor's pill in a list of `rows` rows `spacing` apart, in a box `size` big. */
fun cursorPill(size: Size, position: Double, rows: Int, spacing: Float): Rect {
    val rowHeight = (size.height - spacing * (rows - 1)) / rows
    val top = position.toFloat() * (rowHeight + spacing)
    return Rect(0f, top, size.width, top + rowHeight)
}

/** The cursor's pill with its round ends, for `cursorPill`'s arguments. */
fun cursorShape(size: Size, position: Double, rows: Int, spacing: Float): RoundRect {
    val pill = cursorPill(size, position, rows, spacing)
    return RoundRect(pill, CornerRadius(pill.height / 2))
}

/**
 * The cursor behind a list's chosen row: a row-sized pill, white on its row, fading as the
 * wheel pulls it toward the next, where its glass (`PillGlass`) takes over. Draw it behind
 * the rows.
 */
fun Modifier.cursorHighlight(cursor: () -> RowCursor, rows: Int, palette: Palette, spacing: Dp = 2.dp): Modifier =
    drawBehind {
        val c = cursor()
        val pill = cursorPill(size, c.position, rows, spacing.toPx())
        val g = c.glass.toFloat().coerceIn(0f, 1f)
        if (g < 1f) drawRoundRect(palette.ink, pill.topLeft, pill.size, CornerRadius(pill.height / 2), alpha = 1 - g)
    }

/**
 * Where a `PillGlass` pill is: set as it's laid out, and state, so that its glass is drawn
 * again, in its new shape, whenever it moves.
 */
private class PillPlace {
    var shape: RoundRect by mutableStateOf(RoundRect(Rect.Zero))

    fun outline(): Shape = AbsoluteRoundedCornerShape(
        CornerSize(shape.topLeftCornerRadius.x), CornerSize(shape.topRightCornerRadius.x),
        CornerSize(shape.bottomRightCornerRadius.x), CornerSize(shape.bottomLeftCornerRadius.x),
    )
}

/**
 * Content under a cursor that turns to glass as it moves: a list's rows, a switcher's options.
 * While it's glass (`strength` above 0), what's under the pill is drawn through it by the
 * Backdrop library, bent at its rim, with a sheen and a rim of light; the content shows as it
 * is everywhere else. Resting (0), the content draws as it is. `pill`: the pill, in pixels, for
 * the content's size; read while laying out and drawing, so it can move every frame.
 */
@Composable
fun PillGlass(
    strength: () -> Float,
    pill: Density.(Size) -> RoundRect,
    palette: Palette,
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit,
) {
    val under = rememberLayerBackdrop()
    val place = remember { PillPlace() }
    val surface = glassSurface(GlassKind.Clear, palette.light)
    val tint = palette.ink.copy(alpha = 0.18f)
    // Read through state while laying out and drawing, so the glass follows the cursor: the
    // library keeps its drawing until a state it read changes.
    val strengthNow by rememberUpdatedState(strength)
    val pillNow by rememberUpdatedState(pill)
    fun g() = strengthNow().coerceIn(0f, 1f)
    Box(modifier, propagateMinConstraints = true) {
        // The content, with a hole where the glass is, recorded whole for the glass to show.
        Box(
            Modifier
                .drawWithContent {
                    if (g() <= 0f) drawContent()
                    else clipPath(Path().apply { addRoundRect(pillNow(size)) }, ClipOp.Difference) {
                        this@drawWithContent.drawContent()
                    }
                }
                .layerBackdrop(under),
            propagateMinConstraints = true,
        ) { content() }
        // The pill of glass over the hole.
        Box(
            Modifier
                .matchParentSize()
                .layout { measurable, constraints ->
                    val r = pillNow(Size(constraints.maxWidth.toFloat(), constraints.maxHeight.toFloat()))
                    place.shape = r
                    val p = measurable.measure(Constraints.fixed(max(1, r.width.roundToInt()), max(1, r.height.roundToInt())))
                    layout(constraints.maxWidth, constraints.maxHeight) { p.place(r.left.roundToInt(), r.top.roundToInt()) }
                }
                .drawBackdrop(
                    backdrop = under,
                    shape = { place.outline() },
                    effects = {
                        val k = g()
                        // A gentle bend, as the cursor's lens always had: the rim pulls in what's
                        // a few points further in, so little at its edge is lost.
                        if (k > 0f) lens(min(size.minDimension * 0.35f, 12.dp.toPx()), 4.dp.toPx() * k)
                    },
                    highlight = { if (g() > 0.01f) Highlight(width = 1.dp, alpha = 0.8f * g()) else null },
                    shadow = null,
                    onDrawBackdrop = { draw -> if (g() > 0f) draw() },
                    onDrawSurface = {
                        val k = g()
                        if (k > 0f) {
                            drawRect(surface, alpha = k)
                            drawRect(tint, alpha = k)
                        }
                    },
                ),
        )
    }
}

// MARK: - Pulled-down cards

/** A part of a card that moves as the card is pulled down (`PullStack`). */
enum class PullRole {
    /** The rows: from the card's top to its bottom. */
    Rows,
    /** The title at the top, shown once the card is pulled down. */
    Head,
    /** The title at the bottom, shown until the card is pulled. */
    Foot,
}

/**
 * Places this as one part of a card being pulled down. The titles fade with the pull: the foot
 * is gone a fifth of the way down, and the head comes in over the last fifth.
 */
fun Modifier.pulled(role: PullRole, lift: () -> Float): Modifier = layoutId(role).graphicsLayer {
    alpha = when (role) {
        PullRole.Rows -> 1f
        PullRole.Foot -> max(0f, 1 - lift() / 0.2f)
        PullRole.Head -> max(0f, (lift() - 0.8f) / 0.2f)
    }
}

/**
 * A card's rows and its title, as the card is pulled down. Not pulled (0), the rows sit at the
 * card's top and the title at its foot; pulled down (1), the rows sit at its bottom, nearer
 * the thumb, and the title on top. In between, the rows are exactly as far down as the pull.
 */
@Composable
fun PullStack(lift: () -> Float, modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Layout(content, modifier) { measurables, constraints ->
        val width = constraints.maxWidth
        val free = Constraints(minWidth = width, maxWidth = width)
        val titles = measurables.filter { it.layoutId != PullRole.Rows }.map { it.measure(free) }
        val title = titles.maxOfOrNull { it.height } ?: 0
        val height = if (constraints.hasBoundedHeight) constraints.maxHeight else title
        val room = max(0, height - title)
        val rows = measurables.filter { it.layoutId == PullRole.Rows }
            .map { it.measure(Constraints(minWidth = width, maxWidth = width, maxHeight = room)) }
        val titleRoles = measurables.filter { it.layoutId != PullRole.Rows }.map { it.layoutId }
        layout(width, height) {
            val t = lift().coerceIn(0f, 1f)
            for (r in rows) r.placeRelative(0, (t * max(0, height - r.height)).toInt())
            titles.forEachIndexed { i, p ->
                val y = if (titleRoles[i] == PullRole.Head) 0 else height - p.height
                p.placeRelative(0, y)
            }
        }
    }
}

// MARK: - View switchers

/**
 * A finger sliding along a row of options (the view switchers): where it is, in options (0 is
 * the middle of the first), and which way it's going. A small slack keeps a trembling finger
 * from flipping the direction.
 */
@Immutable
data class SlideTrack(val finger: Double, val direction: Int = 0, private val turn: Double = finger) {
    fun move(f: Double): SlideTrack = when (direction) {
        1 -> if (f > turn) copy(finger = f, turn = f) else if (turn - f > SLACK) SlideTrack(f, -1, f) else copy(finger = f)
        -1 -> if (f < turn) copy(finger = f, turn = f) else if (f - turn > SLACK) SlideTrack(f, 1, f) else copy(finger = f)
        else -> if (abs(f - turn) > SLACK) SlideTrack(f, if (f > turn) 1 else -1, f) else copy(finger = f)
    }

    /**
     * How far past `option`'s middle the finger has gone, the way it's moving: the cursor's pull
     * toward the next option. Coming into an option there's none.
     */
    fun pull(option: Int): Double {
        val off = finger - option
        return when {
            direction > 0 -> max(0.0, off)
            direction < 0 -> min(0.0, off)
            else -> 0.0
        }
    }

    private companion object {
        const val SLACK = 0.04
    }
}

/** The corners of a pick that fills its part of the bar. */
val FILLED_CORNER = 18.dp

/** The pick's rectangle in a switcher `size` big with `count` slots, across it or (`vertical`) down it. */
fun slotPick(size: Size, position: Double, count: Int, inset: Float, vertical: Boolean = false): Rect {
    if (vertical) {
        val slot = size.height / count
        val y = position.toFloat() * slot + inset
        return Rect(inset, y, size.width - inset, y + slot - 2 * inset)
    }
    val slot = size.width / count
    val x = position.toFloat() * slot + inset
    return Rect(x, inset, x + slot - 2 * inset, size.height - inset)
}

/**
 * The pick with its ends: round, except on the first and last options, where its corners
 * follow a tighter end of its bar (`firstEnd`/`lastEnd`, in pixels), turning from one to the
 * other between those options and their neighbours. Down the screen the first end is the top.
 * `fills`: the pick fills its part of the bar, `inset` in from it all round, its corners `corner` round
 * and its ends concentric with the bar's.
 */
fun slotShape(
    size: Size, position: Double, count: Int, inset: Float,
    firstEnd: Float? = null, lastEnd: Float? = null, vertical: Boolean = false, fills: Boolean = false,
    corner: Float = 0f,
): RoundRect {
    // Pulled past an end, one that fills its part is held inside the bar.
    val pick = slotPick(size, position, count, inset, vertical).let { if (fills) it.intersect(Rect(Offset.Zero, size).deflate(inset)) else it }
    val pill = min(if (fills) corner else Float.MAX_VALUE, min(pick.width, pick.height) / 2)
    val p = position.toFloat()
    val left = firstEnd?.let { pill + (it - pill) * (1 - p).coerceIn(0f, 1f) } ?: pill
    val right = lastEnd?.let { pill + (it - pill) * (p - (count - 2)).coerceIn(0f, 1f) } ?: pill
    return if (vertical) RoundRect(
        pick,
        topLeft = CornerRadius(left), topRight = CornerRadius(left),
        bottomRight = CornerRadius(right), bottomLeft = CornerRadius(right),
    ) else RoundRect(
        pick,
        topLeft = CornerRadius(left), topRight = CornerRadius(right),
        bottomRight = CornerRadius(right), bottomLeft = CornerRadius(left),
    )
}

/**
 * A view switcher's pick: the list cursor laid on its side, inset evenly in its slot. White on
 * its option, fading as the finger pulls it toward the next, where its glass (`PillGlass`)
 * takes over. `firstEnd`/`lastEnd`: see `slotShape`.
 */
fun Modifier.slotHighlight(
    cursor: () -> RowCursor,
    count: Int,
    inset: Dp,
    palette: Palette,
    firstEnd: Dp? = null,
    lastEnd: Dp? = null,
    vertical: Boolean = false,
    fills: Boolean = false,
): Modifier = drawBehind {
    val c = cursor()
    val shape = slotShape(size, c.position, count, inset.toPx(), firstEnd?.toPx(), lastEnd?.toPx(), vertical, fills, FILLED_CORNER.toPx())
    val g = c.glass.toFloat().coerceIn(0f, 1f)
    if (g < 1f) drawPath(Path().apply { addRoundRect(shape) }, palette.ink, alpha = 1 - g)
}

// MARK: - Buttons

/** A button that squishes and ticks under the finger (PressScaleStyle). */
@Composable
fun PressButton(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    scale: Float = 0.94f,
    enabled: Boolean = true,
    content: @Composable BoxScope.() -> Unit,
) {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val haptics = LocalHaptics.current
    LaunchedEffect(pressed) { if (pressed) haptics?.play(Haptics.Kind.Light) }
    val s by animateFloatAsState(if (pressed) scale else 1f, zspring(0.25, 0.55), label = "press")
    Box(
        modifier
            .scale(s)
            .clickable(source, indication = null, enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
        content = content,
    )
}

// MARK: - Insets

/** Loose text, a readout or a visualiser in a card: in from the sides as far as a row's own text. */
fun Modifier.rowInset(): Modifier = padding(horizontal = Z.rowTextInset)

/** A loose line set like an invisible row: a row tall, with a row's side padding. */
@Composable
fun AsRow(
    modifier: Modifier = Modifier,
    alignment: Alignment = Alignment.CenterStart,
    content: @Composable BoxScope.() -> Unit,
) {
    Box(
        modifier.fillMaxWidth().height(Z.rowHeight).padding(horizontal = Z.rowTextInset),
        contentAlignment = alignment,
        content = content,
    )
}

/** A capsule's faint fill and outline, as behind the presets and the Room key. */
fun Modifier.capsuleWell(palette: Palette): Modifier =
    background(palette.ink.copy(alpha = 0.06f), CircleShape).border(1.dp, palette.ink.copy(alpha = 0.12f), CircleShape)

@Composable
fun animatedColor(target: Color, millis: Int = 250): Color =
    animateColorAsState(target, tween(millis), label = "color").value

/** A horizontal space, for rows. */
@Composable
fun Gap(width: Dp) = Spacer(Modifier.width(width))
