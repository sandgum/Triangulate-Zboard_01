// Foldables: where everything goes, with the iPhone Duo's layouts (DuoGeometry.swift). Only
// foldables use these; every other phone keeps RootView's own layouts.
//
// The iPhone Duo's front display is 466 × 678 points, its hinge-side corners nearly square (8)
// and its outer ones round (59). The inner one is 669 × 951, every corner 55, and folds
// across its long side. On both, the card runs to the screen's edges in light mode as in dark
// and takes 60% of the screen's length; the wheel is as big as fits in the strip the card
// leaves. Part folded, it fills the half the card isn't on.
//
// On Android the same layouts take what the system reports instead of the Duo's numbers: the
// display's corners, its cutouts and status bar as the things no text may sit under, and the
// fold from Jetpack WindowManager. Part folded, the card and wheel split along the fold, which
// way it runs (a book-style foldable's runs down its inner screen, a flip's across).
package triangulate.zui.design

import androidx.compose.runtime.Immutable
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import kotlin.math.PI
import kotlin.math.acos
import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin

enum class Axis { Vertical, Horizontal }

@Immutable
data class CornerRadii(val topLeading: Float, val bottomLeading: Float, val bottomTrailing: Float, val topTrailing: Float) {
    constructor(all: Float) : this(all, all, all, all)
}

/** The click wheel's measures, against a 316-point wheel's (ClickWheel.swift's statics). */
object WheelMetrics {
    /** Room the volume arc needs above the wheel. */
    fun topBand(d: Float) = 22 * d / 316
    fun height(d: Float) = d + topBand(d)
    /** The wheel's centre, as a fraction down its frame (the frame includes the arc's band on top). */
    fun centreFraction(d: Float) = (topBand(d) + d / 2) / height(d)
    /** The largest wheel whose arc fits in `h` points of height. */
    fun diameter(fittingHeight: Float) = fittingHeight * 316 / (316 + 22)

    /** Expanded mode: how much of the wheel goes below the screen. */
    const val HIDDEN_FRACTION = 0.6f
    const val SIDE_KEY_INSET = 20f
    const val PLAY_KEY_INSET = 26f

    /**
     * How far round from the top the side keys go, so they sit clear above whatever covers the
     * wheel below them: `clearance` is how far that cover's top edge is above the wheel's centre.
     */
    fun keySpread(diameter: Float, clearance: Float): Double {
        val s = diameter / 316
        val radius = diameter / 2 - SIDE_KEY_INSET * s
        val above = clearance + 10 * s + 4
        // At least 16° (clear of play), at most 32° (still toward the top).
        return min(32.0, max(16.0, acos(min(1.0, (above / radius).toDouble())) * 180 / PI))
    }
}

/**
 * The view bar along an edge whose corners are `a` and `b`: as tall as it can be while 8
 * points or more from the edge, each end concentric with the display's corner beside it. On a
 * display with small corners it's at least 56 tall, its ends following the corners.
 */
@Immutable
data class BarShape(val inset: Float, val height: Float, val left: Float, val right: Float) {
    val top: Float get() = inset + height

    companion object {
        fun along(a: Float, b: Float): BarShape {
            val r = max(a, b)
            if (r <= 0f) return BarShape(8f, 64f, 32f, 32f)
            val inset = max(8f, r - 34)
            val height = max(56f, 2 * (r - inset))
            fun end(c: Float) = min(height / 2, max(12f, c - inset))
            return BarShape(inset, height, end(a), end(b))
        }
    }
}

/**
 * The wheel flattened into a band: `body` wide at the right of a view `size` big, its right
 * corners `top` and `bottom` round (the display's). The volume line runs from `lineBottom` up
 * to `lineTop` beside it; the keys sit at the heights given.
 */
@Immutable
data class WheelBand(
    val size: Size,
    val body: Float,
    val top: Float,
    val bottom: Float,
    val lineTop: Float,
    val lineBottom: Float,
    val next: Float,
    val play: Float,
    val previous: Float,
)

object Duo {
    enum class Screen { Front, Inner }

    @Immutable
    data class Posture(
        val screen: Screen,
        val landscape: Boolean,
        /** The inner display, part folded: the card on one half, the wheel on the other, and no pulling. */
        val half: Boolean = false,
        /** The Duo's front display in landscape: the camera's corner is the top left (else the bottom right). */
        val cameraTopLeft: Boolean = true,
        /** Part folded: the fold, in screen points. */
        val fold: Rect? = null,
    ) {
        /** The fold runs down the screen: part folded, the card goes left of it and the wheel right. */
        val foldVertical: Boolean get() = fold?.let { it.height > it.width } ?: landscape
    }

    val frontSize = Size(466f, 678f)
    val innerSize = Size(669f, 951f)

    /**
     * The fold's screen: its width at rest and the corners its view bar runs between. The Duo's
     * own, or a foldable's as best known (its front width, when showing the inner display, is
     * guessed as half the long side, or the short side if that's less).
     */
    class Spec(val frontWidth: Float, barA: Float, barB: Float) {
        val frontBar = BarShape.along(barA, barB)

        /**
         * The pulled-down wheel, the same on every display: sunk until only a cap of it shows,
         * as tall as the view bar with a row of keys over it, and so big round that the front
         * display's view bar fits inside its rim. Its arc is shortened to fit across the front
         * display. `radius` and `cap` in points; `span` in degrees.
         */
        val sunkRadius: Float
        val sunkCap: Float
        val sunkSpan: Double
        /** The sunk wheel's previous, next and play keys, from the middle of the edge it sinks into: x along it, y up. */
        val sunkKeys: List<Offset>

        init {
            val w = frontWidth
            val b = frontBar
            val top = b.inset + b.height                // the bar's top, up from the screen's edge
            val s = SUNK_DETAIL
            val cap = top + 6 + 37 * s
            val rim = 6 * s + 6
            // Each end's farthest point from the wheel's centre is on the arc of its top corner.
            data class End(val x: Float, val up: Float, val r: Float)
            val ends = listOf(End(b.inset + b.left, top - b.left, b.left), End(w - b.inset - b.right, top - b.right, b.right))
            fun fits(radius: Float) = ends.all { hypot(it.x - w / 2, radius - cap + it.up) + it.r + rim <= radius }
            var lo = cap
            var hi = 5000f
            repeat(40) {
                val mid = (lo + hi) / 2
                if (fits(mid)) hi = mid else lo = mid
            }
            sunkRadius = hi
            sunkCap = cap
            sunkSpan = 2 * asin(((w / 2 - 12) / (hi + 14 * s)).toDouble().coerceIn(-1.0, 1.0)) * 180 / PI

            val k = hi - 20 * s
            val a = asin((85 / k).toDouble().coerceIn(-1.0, 1.0))
            val below = hi - cap                         // the wheel's centre, under the edge
            val side = Offset((k * sin(a)).toFloat(), (k * cos(a)).toFloat() - below)
            sunkKeys = listOf(Offset(-side.x, side.y), side, Offset(0f, cap - 26 * s))
        }
    }

    /** The iPhone Duo's own. */
    val duo = Spec(frontSize.width, 8f, 59f)

    /** The fold, when the system hasn't said: across the middle of the long side. */
    fun middleFold(size: Size): Rect =
        if (size.width > size.height) Rect(size.width / 2 - 12, 0f, size.width / 2 + 12, size.height)
        else Rect(0f, size.height / 2 - 12, size.width, size.height / 2 + 12)

    /** The Duo's display corners (used for the emulation). */
    fun duoCorners(p: Posture): DisplayCorners = when (p.screen) {
        Screen.Inner -> DisplayCorners(55f, 55f, 55f, 55f)
        Screen.Front -> {
            val hinge = 8f
            val outer = 59f
            when {
                !p.landscape -> DisplayCorners(hinge, outer, hinge, outer)
                p.cameraTopLeft -> DisplayCorners(outer, outer, hinge, hinge)
                else -> DisplayCorners(hinge, hinge, outer, outer)
            }
        }
    }

    /** What the Duo shows over its displays: the front camera, and the status bar's capsule. */
    fun duoObstacles(p: Posture, size: Size): List<Rect> {
        val w = size.width
        val h = size.height
        fun r(x: Float, y: Float, width: Float, height: Float) = Rect(x, y, x + width, y + height)
        return when (p.screen to p.landscape) {
            // The status capsule runs down the top right, round the camera.
            Screen.Front to false -> listOf(r(w - 70, 22f, 50f, 134f))
            // No status bar in landscape: just the camera.
            Screen.Front to true -> listOf(if (p.cameraTopLeft) r(26f, 22f, 42f, 42f) else r(w - 68, h - 64, 42f, 42f))
            Screen.Inner to false -> listOf(r(w - 131, 44f, 91f, 46f))
            else -> listOf(r(w - 76, 22f, 56f, 78f))
        }
    }

    // MARK: The wheel

    /** How much of the screen's length the resting card takes. The wheel has the rest. */
    const val CARD_SHARE = 0.6f
    fun restCard(length: Float) = (length * CARD_SHARE).roundToInt().toFloat()

    /** The biggest wheel, labels and all, inside `width` × `height`. */
    fun fitting(width: Float = Float.POSITIVE_INFINITY, height: Float): Float =
        // Its frame: 8 strokes wider than the wheel, 22 taller for the labels over its arc.
        min(width * 316 / (316 + 8), WheelMetrics.diameter(height))

    /** The Duo front display's resting wheel, in portrait. */
    val diameter = fitting(height = frontSize.height - restCard(frontSize.height) - 16)
    /** The sunk wheel's keys and strokes: a big iPhone's. The wheel itself grows far more. */
    const val SUNK_DETAIL = 1.1f

    // MARK: Layout

    @Immutable
    data class Layout(
        val card: Rect,
        val radii: CornerRadii,
        /** The card's content: in far enough from each corner to stay concentric with it, and below what the system shows over its top. */
        val content: Insets = Insets(),
        /** Clear of what the system shows over the card's side: a list card's whole content, but only the Now Playing card's top line. */
        val aside: Insets = Insets(),
        /** Which way the card is pulled to grow it; null where it isn't. */
        val pull: Axis? = null,
        /** How far the card's free edge moves, pulled all the way. */
        val travel: Float = 0f,
        val wheel: Wheel,
        val band: Band? = null,
        val bar: Bar? = null,
        /** The card spans the screen: cards slide off its edges (else they're clipped to it). */
        val bleeds: Boolean,
        /** Open, with the wheel under the card: the buttons beside it that slide it to a corner. */
        val slides: Slides? = null,
    )

    /**
     * The two small buttons either side of the resting wheel, on a level with its middle: `left`
     * and `right` are their centres. Each fades out once the wheel is as far its way as it goes.
     */
    @Immutable
    data class Slides(val y: Float, val left: Float, val right: Float, val leftOpacity: Float, val rightOpacity: Float)

    /** The slide buttons' size, and their gap from the wheel. */
    const val SLIDE_BUTTON = 40f
    const val SLIDE_GAP = 14f

    @Immutable
    data class Wheel(
        val centre: Offset,
        val diameter: Float,
        val detail: Float,
        /** Degrees clockwise. */
        val turn: Double = 0.0,
        val span: Double = 100.0,
        /** Previous, next and play, on the screen. */
        val keys: List<Offset>,
        val labelsInward: Boolean,
        /** Its size at rest, which its lettering is set for. */
        val rest: Float = Duo.diameter,
        val scale: Float = 1f,
        val opacity: Float = 1f,
        val live: Boolean = true,
    )

    /**
     * The flattened wheel: `frame` on the screen, sliding in from its edge by `offset`. `bottom`:
     * along the bottom edge, where `shape` is laid out as the band down the right edge (its
     * length the screen's width) and turned a quarter clockwise into place.
     */
    @Immutable
    data class Band(
        val frame: Rect, val shape: WheelBand, val opacity: Float, val offset: Float, val live: Boolean,
        val bottom: Boolean = false,
    )

    /**
     * A screen near enough square (its longer side at most this many times its shorter) that,
     * pulled, the wheel flattens into a band whichever way the screen is turned.
     */
    const val SQUARISH = 1.2f

    /**
     * The band's body, and the view bar on it: an option 46 points long down the side, and 64
     * along the bottom, where the labels lie along the bar.
     */
    private const val BAND_BODY = 72f
    private const val BAND_BAR_LENGTH = 4 * 46f
    private const val BAND_BAR_ACROSS = 4 * 64f
    private const val BAND_BAR_THICKNESS = 52f

    @Immutable
    data class Bar(
        val frame: Rect,
        val vertical: Boolean,
        val thickness: Float,
        val length: Float,
        /** The end radii: the left (or top) end's, and the right (or bottom) end's. */
        val first: Float,
        val last: Float,
    )

    private fun rect(x: Float, y: Float, w: Float, h: Float) = Rect(x, y, x + w, y + h)

    /** Obstacles across the strip between `from` and `to` along x. */
    private fun inColumn(obstacles: List<Rect>, from: Float, to: Float) =
        obstacles.filter { it.right > from && it.left < to }

    /** Obstacles across the strip between `from` and `to` along y. */
    private fun inRow(obstacles: List<Rect>, from: Float, to: Float) =
        obstacles.filter { it.bottom > from && it.top < to }

    /**
     * Everything's place for posture `p`, pulled `expansion` of the way (0 at rest, 1 pulled; a
     * little past either end while held). `obstacles`: what the system shows over the screen.
     * `slide`: open with the wheel under the card, how far it's slid toward a bottom corner, from
     * -1 (left) to 1 (right).
     */
    fun layout(
        p: Posture,
        size: Size,
        c: DisplayCorners,
        expansion: Float,
        obstacles: List<Rect>,
        spec: Spec,
        slide: Float = 0f,
    ): Layout {
        val w = size.width
        val h = size.height
        val e = if (p.half) 0f else expansion
        val s1 = SUNK_DETAIL
        // The resting wheel, as big as fits in the strip the card leaves: 10 points clear of its
        // sides, 6 over its arc and 10 under it. `lift`: the circle, under the middle of its frame.
        data class Strip(val d: Float, val s: Float, val lift: Float)
        fun strip(width: Float, height: Float): Strip {
            val d = fitting(width - 20, height - 16)
            return Strip(d, d / 316, 11 * d / 316)
        }
        fun mix(a: Float, b: Float) = a + (b - a) * e
        fun mixPoints(a: List<Offset>, b: List<Offset>) = a.zip(b).map { (x, y) -> Offset(mix(x.x, y.x), mix(x.y, y.y)) }
        // The resting keys, out from the centre of a wheel `d` across.
        fun restKeys(o: Offset, d: Float): List<Offset> {
            val k = d / 2 - 48 * d / 316
            return listOf(Offset(o.x - k, o.y), Offset(o.x + k, o.y), Offset(o.x, o.y + k))
        }
        val r = Z.cardRadius.value
        val out: Layout

        if (p.half) {
            // The wheel fills the other half: 10 points clear of the fold and the edges (6 over
            // its arc, as at rest).
            val fold = p.fold ?: middleFold(size)
            out = if (p.foldVertical) {
                val d = fitting(w - fold.right - 20, h - 16)
                val o = Offset((fold.right + w) / 2, h / 2 + 11 * d / 316)
                Layout(
                    card = rect(0f, 0f, fold.left, h),
                    radii = CornerRadii(c.topLeft, c.bottomLeft, r, r),
                    wheel = Wheel(o, d, d / 316, keys = restKeys(o, d), labelsInward = false, rest = d),
                    bleeds = false,
                )
            } else {
                val d = fitting(w - 20, h - fold.bottom - 16)
                val o = Offset(w / 2, (fold.bottom + 6 + h - 10) / 2 + 11 * d / 316)
                Layout(
                    card = rect(0f, 0f, w, fold.top),
                    radii = CornerRadii(c.topLeft, r, r, c.topRight),
                    wheel = Wheel(o, d, d / 316, keys = restKeys(o, d), labelsInward = false, rest = d),
                    bleeds = true,
                )
            }
        } else if (!p.landscape && p.screen == Screen.Inner && max(w, h) <= SQUARISH * min(w, h)) {
            // Inner, portrait, on a screen near enough square: the wheel under the card, as in
            // portrait, sliding to a corner. Pulled, it flattens into a band along the bottom
            // edge, as it does down the side in landscape: the line above it, filling rightward,
            // the view bar at the left, and previous, play and next side by side on the right.
            val body = BAND_BODY
            val line = h - body - 14 * s1
            val rest = restCard(h)
            val (d0, s0, lift) = strip(w, h - rest)
            val pulled = line - 22 * s1 - 6
            val frame = d0 + 8 * s0
            val reach = max(0f, w / 2 - 10 - frame / 2)
            val slides = reach >= SLIDE_GAP + SLIDE_BUTTON + 6
            val o0 = Offset(w / 2 + (if (slides) slide.coerceIn(-1f, 1f) * reach else 0f), (rest + h) / 2 + lift)
            // The round wheel grows and drops away as the band comes in.
            val k = (e / 0.65f).coerceIn(0f, 1f)
            val o = Offset(o0.x, o0.y + 80 * k)
            val keyY = h - body + 6 * s1 + (body - 6 * s1) / 2
            // Clear of whatever the system shows over the band's ends.
            val row = inRow(obstacles, keyY - BAND_BAR_THICKNESS / 2, keyY + BAND_BAR_THICKNESS / 2)
            val clearLeft = row.filter { it.center.x < w / 2 }.maxOfOrNull { it.right } ?: 0f
            val clearRight = row.filter { it.center.x >= w / 2 }.minOfOrNull { it.left } ?: w
            val barLeft = clearLeft + 12
            val play = (barLeft + BAND_BAR_ACROSS + clearRight - 55) / 2
            val width = body + 14 * s1 + 12 * s1 + 10
            // Laid out down the right edge, its length the screen's width: from its top, which
            // turns to the right end, so a point `x` across the screen is `w - x` down it.
            val shape = WheelBand(
                size = Size(width, w), body = body, top = c.bottomRight, bottom = c.bottomLeft,
                lineTop = 40f, lineBottom = w - 40, next = w - (play + 70), play = w - play, previous = w - (play - 70),
            )
            val t = ((e - 0.35f) / 0.65f).coerceIn(0f, 1f)
            out = Layout(
                card = rect(0f, 0f, w, mix(rest, pulled)),
                radii = CornerRadii(c.topLeft, r, r, c.topRight),
                pull = Axis.Vertical, travel = pulled - rest,
                wheel = Wheel(
                    centre = o, diameter = d0, detail = s0, keys = restKeys(o, d0), labelsInward = false,
                    rest = d0, scale = 1 + 0.35f * k, opacity = 1 - k, live = e < 0.5f,
                ),
                slides = if (!slides) null else {
                    val off = frame / 2 + SLIDE_GAP + SLIDE_BUTTON / 2
                    val shown = (1 - 3 * e).coerceIn(0f, 1f)
                    Slides(
                        y = o0.y, left = o0.x - off, right = o0.x + off,
                        leftOpacity = (1 + slide).coerceIn(0f, 1f) * shown,
                        rightOpacity = (1 - slide).coerceIn(0f, 1f) * shown,
                    )
                },
                band = Band(
                    rect(0f, h - width, w, width), shape, opacity = t, offset = (1 - t) * width, live = e >= 0.5f,
                    bottom = true,
                ),
                bar = Bar(
                    frame = rect(barLeft, keyY - BAND_BAR_THICKNESS / 2, BAND_BAR_ACROSS, BAND_BAR_THICKNESS),
                    vertical = false, thickness = BAND_BAR_THICKNESS, length = BAND_BAR_ACROSS,
                    first = BAND_BAR_THICKNESS / 2, last = BAND_BAR_THICKNESS / 2,
                ),
                bleeds = true,
            )
        } else if (!p.landscape) {
            // Portrait: the wheel under the card, in the middle of the strip it leaves. Pulled,
            // it sinks into the bottom edge.
            val rest = restCard(h)
            val (d0, s0, lift) = strip(w, h - rest)
            val pulled = h - spec.sunkCap - 22 * s1 - 6
            // Open, the wheel can slide to either bottom corner, 10 points clear of the side, if
            // there's room for a button beside it on the way.
            val frame = d0 + 8 * s0
            val reach = max(0f, w / 2 - 10 - frame / 2)
            val slides = p.screen == Screen.Inner && reach >= SLIDE_GAP + SLIDE_BUTTON + 6
            val o0 = Offset(w / 2 + (if (slides) slide.coerceIn(-1f, 1f) * reach else 0f), (rest + h) / 2 + lift)
            val o1 = Offset(w / 2, h - spec.sunkCap + spec.sunkRadius)
            val keys = spec.sunkKeys.map { Offset(w / 2 + it.x, h - it.y) }
            val b = BarShape.along(c.bottomLeft, c.bottomRight)
            // On the inner display, the front display's length, so it sits inside the same wheel.
            val longest = spec.frontWidth - 2 * spec.frontBar.inset
            val length = min(w - 2 * b.inset, longest)
            val capped = length < w - 2 * b.inset
            out = Layout(
                card = rect(0f, 0f, w, mix(rest, pulled)),
                radii = CornerRadii(c.topLeft, r, r, c.topRight),
                pull = Axis.Vertical, travel = pulled - rest,
                wheel = Wheel(
                    centre = Offset(mix(o0.x, o1.x), mix(o0.y, o1.y)),
                    diameter = mix(d0, 2 * spec.sunkRadius), detail = mix(s0, s1),
                    span = 100 + (spec.sunkSpan - 100) * e,
                    keys = mixPoints(restKeys(o0, d0), keys), labelsInward = false, rest = d0,
                ),
                slides = if (!slides) null else {
                    val off = frame / 2 + SLIDE_GAP + SLIDE_BUTTON / 2
                    val shown = (1 - 3 * e).coerceIn(0f, 1f)
                    Slides(
                        y = o0.y, left = o0.x - off, right = o0.x + off,
                        leftOpacity = (1 + slide).coerceIn(0f, 1f) * shown,
                        rightOpacity = (1 - slide).coerceIn(0f, 1f) * shown,
                    )
                },
                bar = Bar(
                    frame = rect((w - length) / 2, h - b.inset - b.height, length, b.height),
                    vertical = false, thickness = b.height, length = length,
                    first = if (capped) b.height / 2 else b.left, last = if (capped) b.height / 2 else b.right,
                ),
                bleeds = true,
            )
        } else if (p.screen == Screen.Front) {
            // Front, landscape: the wheel beside the card, on the right. Pulled, it turns a
            // quarter and sinks into the right edge, the portrait wheel on its side.
            val rest = restCard(w)
            val (d0, s0, lift) = strip(w - rest, h)
            val pulled = w - spec.sunkCap - 22 * s1 - 6
            val o0 = Offset((rest + w) / 2, h / 2 + lift)
            val o1 = Offset(w - spec.sunkCap + spec.sunkRadius, h / 2)
            val keys = spec.sunkKeys.map { Offset(w - it.y, h / 2 - it.x) }
            val b = BarShape.along(c.topRight, c.bottomRight)
            // The bar stops short of anything the system shows in its column, round-ended there.
            val column = inColumn(obstacles, w - b.inset - b.height, w - b.inset)
            val above = column.filter { it.center.y < h / 2 }.maxOfOrNull { it.bottom + 6 }
            val below = column.filter { it.center.y >= h / 2 }.minOfOrNull { it.top - 6 }
            val top = max(b.inset, above ?: 0f)
            val bottom = min(h - b.inset, below ?: h)
            out = Layout(
                card = rect(0f, 0f, mix(rest, pulled), h),
                radii = CornerRadii(c.topLeft, c.bottomLeft, r, r),
                pull = Axis.Horizontal, travel = pulled - rest,
                wheel = Wheel(
                    centre = Offset(mix(o0.x, o1.x), mix(o0.y, o1.y)),
                    diameter = mix(d0, 2 * spec.sunkRadius), detail = mix(s0, s1),
                    turn = -90.0 * e, span = 100 + (spec.sunkSpan - 100) * e,
                    // Turning with the wheel on their way, so none cross.
                    keys = mixPoints(restKeys(o0, d0).map { rotate(it, o0, -90.0 * e) }, keys),
                    labelsInward = true, rest = d0,
                ),
                bar = Bar(
                    frame = rect(w - b.inset - b.height, top, b.height, bottom - top),
                    vertical = true, thickness = b.height, length = bottom - top,
                    first = if (above != null) b.height / 2 else b.left,
                    last = if (below != null) b.height / 2 else b.right,
                ),
                bleeds = false,
            )
        } else {
            // Inner, landscape (or open with the hinge down the screen): the wheel beside the
            // card. Pulled, it flattens into a band down the right edge: the arc a straight line
            // beside it, the keys one above another over the view bar, which is at the bottom,
            // in reach of the thumb.
            val body = BAND_BODY
            val line = w - body - 14 * s1
            val rest = restCard(w)
            val (d0, s0, lift) = strip(w - rest, h)
            val pulled = line - 22 * s1 - 6
            val o0 = Offset((rest + w) / 2, h / 2 + lift)
            // The round wheel turns a quarter, grows and moves off as the band comes in.
            val k = (e / 0.65f).coerceIn(0f, 1f)
            val o = Offset(o0.x + 80 * k, o0.y)
            val keys = restKeys(o, d0).map { rotate(it, o, -90.0 * k) }
            val barLength = BAND_BAR_LENGTH
            val barThickness = BAND_BAR_THICKNESS
            val keyX = w - body + 6 * s1 + (body - 6 * s1) / 2
            // Clear of whatever the system shows over the band's top and bottom.
            val column = inColumn(obstacles, keyX - barThickness / 2, keyX + barThickness / 2)
            val clearTop = column.filter { it.center.y < h / 2 }.maxOfOrNull { it.bottom } ?: 0f
            val clearBottom = column.filter { it.center.y >= h / 2 }.minOfOrNull { it.top } ?: h
            val barTop = clearBottom - 12 - barLength
            val play = (clearTop + 55 + barTop) / 2
            val width = body + 14 * s1 + 12 * s1 + 10
            val shape = WheelBand(
                size = Size(width, h), body = body, top = c.topRight, bottom = c.bottomRight,
                lineTop = 40f, lineBottom = h - 40, next = play - 70, play = play, previous = play + 70,
            )
            val t = ((e - 0.35f) / 0.65f).coerceIn(0f, 1f)
            out = Layout(
                card = rect(0f, 0f, mix(rest, pulled), h),
                radii = CornerRadii(c.topLeft, c.bottomLeft, r, r),
                pull = Axis.Horizontal, travel = pulled - rest,
                wheel = Wheel(
                    centre = o, diameter = d0, detail = s0, turn = -90.0 * k, keys = keys,
                    labelsInward = true, rest = d0, scale = 1 + 0.35f * k, opacity = 1 - k, live = e < 0.5f,
                ),
                band = Band(rect(w - width, 0f, width, h), shape, opacity = t, offset = (1 - t) * width, live = e >= 0.5f),
                bar = Bar(
                    frame = rect(keyX - barThickness / 2, barTop, barThickness, barLength),
                    vertical = true, thickness = barThickness, length = barLength,
                    first = barThickness / 2, last = barThickness / 2,
                ),
                bleeds = false,
            )
        }

        val (content, aside) = insets(out.card, out.radii, obstacles)
        return out.copy(content = content, aside = aside)
    }

    /**
     * How far in the card's content goes. From each corner, far enough that a row there is
     * concentric with it (a row's ends are half its height round); then clear of anything the
     * system shows over the card, by going below it or beside it, whichever costs less room.
     */
    fun insets(card: Rect, radii: CornerRadii, obstacles: List<Rect>): Pair<Insets, Insets> {
        fun inset(corner: Float) = max(Z.cardInset.value, corner - Z.rowHeight.value / 2)
        var content = Insets(
            top = max(inset(radii.topLeading), inset(radii.topTrailing)),
            leading = max(inset(radii.topLeading), inset(radii.bottomLeading)),
            bottom = max(inset(radii.bottomLeading), inset(radii.bottomTrailing)),
            trailing = max(inset(radii.topTrailing), inset(radii.bottomTrailing)),
        )
        var aside = Insets()
        val margin = 4f
        for (o in obstacles) {
            val local = o.translate(-card.left, -card.top)
            if (!local.overlaps(Rect(0f, 0f, card.width, card.height))) continue
            val below = local.bottom + margin - content.top
            val right = local.center.x > card.width / 2
            val beside = if (right) card.width - local.left + margin - content.trailing
            else local.right + margin - content.leading
            if (below <= beside) {
                content = content.copy(top = max(content.top, local.bottom + margin))
            } else if (right) {
                aside = aside.copy(trailing = max(aside.trailing, beside))
            } else {
                aside = aside.copy(leading = max(aside.leading, beside))
            }
        }
        return content to aside
    }

    private fun rotate(p: Offset, about: Offset, degrees: Double): Offset {
        val a = degrees * PI / 180
        val x = (p.x - about.x).toDouble()
        val y = (p.y - about.y).toDouble()
        return Offset(about.x + (x * cos(a) - y * sin(a)).toFloat(), about.y + (x * sin(a) + y * cos(a)).toFloat())
    }
}

/**
 * Stands in for an iPhone Duo on any phone, for screenshots: the root laid out at a Duo
 * display's size, with its corners, camera, status capsule and fold drawn on, scaled to fit.
 *   --es ZDuo front|inner|half   --ez ZDuoLandscape true   --es ZDuoCamera tl|br   --ez ZDuoRotate true
 */
@Immutable
data class DuoEmulation(val posture: Duo.Posture, val size: Size, val corners: DisplayCorners) {
    val obstacles: List<Rect> get() = Duo.duoObstacles(posture, size)

    companion object {
        val launch: DuoEmulation?
            get() {
                val which = LaunchOptions.string("ZDuo") ?: return null
                val landscape = LaunchOptions.bool("ZDuoLandscape")
                val screen = if (which == "front") Duo.Screen.Front else Duo.Screen.Inner
                val base = if (screen == Duo.Screen.Front) Duo.frontSize else Duo.innerSize
                val size = if (landscape) Size(base.height, base.width) else base
                var p = Duo.Posture(screen, landscape, cameraTopLeft = LaunchOptions.string("ZDuoCamera") != "br")
                if (which == "half") p = p.copy(half = true, fold = Duo.middleFold(size))
                return DuoEmulation(p, size, Duo.duoCorners(p))
            }
    }
}
