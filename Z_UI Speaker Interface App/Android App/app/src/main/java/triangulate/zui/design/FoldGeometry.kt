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
import androidx.compose.ui.graphics.Path
import kotlin.math.PI
import kotlin.math.acos
import kotlin.math.asin
import kotlin.math.atan2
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
 * The volume line along the wheel's edge, or part of it: a rounded rectangle's outline (a circle,
 * where its corners meet), measured clockwise from the middle of its bottom, 0…1.
 */
@Immutable
data class WheelTrack(val rect: Rect, val radius: Float, val from: Double, val to: Double) {
    private val corner: Float get() = PI.toFloat() / 2 * radius
    private val length: Float get() = 2 * (rect.width + rect.height) - 8 * radius + 4 * corner

    /** How far round the left side is at height `y`. */
    fun leftSide(y: Float): Double =
        ((rect.width / 2 - radius + corner + (rect.bottom - radius - y)) / length).toDouble()

    /** How far round the top is at `x`. */
    fun topSide(x: Float): Double =
        ((rect.width / 2 - radius + 2 * corner + (rect.height - 2 * radius) + (x - rect.left - radius)) / length).toDouble()

    /** How far round a circle's line `p` is, by its direction from the middle. */
    fun toward(p: Offset): Double {
        val a = atan2((p.y - rect.center.y).toDouble(), (p.x - rect.center.x).toDouble()) * 180 / PI
        return ((if (a < 90) a + 360 else a) - 90) / 360
    }

    /** One side, from `a` to `b`; or a corner, a quarter circle about `a` starting at `angle` degrees. */
    private class Piece(val a: Offset, val b: Offset?, val angle: Float, val long: Float)

    private fun pieces(): List<Piece> {
        val r = radius
        val x = rect.center.x
        val (x0, y0, x1, y1) = rect
        fun line(ax: Float, ay: Float, bx: Float, by: Float) =
            Piece(Offset(ax, ay), Offset(bx, by), 0f, hypot(bx - ax, by - ay))
        fun turn(cx: Float, cy: Float, from: Float) = Piece(Offset(cx, cy), null, from, corner)
        return listOf(
            line(x, y1, x0 + r, y1), turn(x0 + r, y1 - r, 90f), line(x0, y1 - r, x0, y0 + r),
            turn(x0 + r, y0 + r, 180f), line(x0 + r, y0, x1 - r, y0), turn(x1 - r, y0 + r, 270f),
            line(x1, y0 + r, x1, y1 - r), turn(x1 - r, y1 - r, 0f), line(x1 - r, y1, x, y1),
        ).filter { it.long > 0.001f }
    }

    /** The point `f` of the way round. */
    fun point(f: Double): Offset {
        var left = f.coerceIn(0.0, 1.0).toFloat() * length
        for (p in pieces()) {
            if (left <= p.long) {
                if (p.b != null) return p.a + (p.b - p.a) * (left / p.long)
                val at = p.angle * PI / 180 + left / radius
                return p.a + Offset((radius * cos(at)).toFloat(), (radius * sin(at)).toFloat())
            }
            left -= p.long
        }
        return Offset(rect.center.x, rect.bottom)
    }

    /**
     * The direction of the point `f` of the way round, from the middle: in degrees clockwise from
     * the right, 90 at the start and rising to 450.
     */
    fun angle(f: Double): Double {
        val p = point(f) - rect.center
        val a = atan2(p.y.toDouble(), p.x.toDouble()) * 180 / PI
        return if (a < 90 - 1e-4) a + 360 else a
    }

    /** The part from `from` to `to`, as a path in pixels: `scale` of them to the point. */
    fun path(scale: Float): Path {
        val start = from.toFloat() * length
        val end = to.toFloat() * length
        val path = Path()
        if (end < start) return path
        var at = 0f
        var begun = false
        for (p in pieces()) {
            val lo = max(0f, start - at)
            val hi = min(p.long, end - at)
            at += p.long
            if (hi < lo) continue
            if (p.b != null) {
                val a = (p.a + (p.b - p.a) * (lo / p.long)) * scale
                val b = (p.a + (p.b - p.a) * (hi / p.long)) * scale
                if (!begun) path.moveTo(a.x, a.y)
                path.lineTo(b.x, b.y)
            } else {
                val degrees = 180 / PI.toFloat() / radius
                path.arcTo(Rect(p.a * scale, radius * scale), p.angle + lo * degrees, (hi - lo) * degrees, !begun)
            }
            begun = true
        }
        return path
    }
}

object Duo {
    enum class Screen { Front, Inner }

    @Immutable
    data class Posture(
        val screen: Screen,
        val landscape: Boolean,
        /**
         * The inner display, part folded: the card on one half, the wheel on the other, and no
         * pulling. The layout follows `folded`, which goes there and back on a spring.
         */
        val half: Boolean = false,
        /** The Duo's front display in landscape: the camera's corner is the top left (else the bottom right). */
        val cameraTopLeft: Boolean = true,
        /** The fold, in screen points, part folded or on its way back from it. */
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
            // Its ends 20 points in from the screen's sides, for the knob, and a finger on it.
            sunkSpan = 2 * asin(((w / 2 - 20) / (hi + 14 * s)).toDouble().coerceIn(-1.0, 1.0)) * 180 / PI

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
            Screen.Inner to false -> listOf(r(w - 131, 20f, 111f, 56f))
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
        /** Clear of what the system shows over the card's side, by its top: only what's beside it. */
        val aside: Insets = Insets(),
        /** The card's top line of text: level with the camera and beside it. */
        val head: Insets = Insets(),
        /** Which way the card is pulled to grow it; null where it isn't. */
        val pull: Axis? = null,
        /** How far the card's free edge moves, pulled all the way. */
        val travel: Float = 0f,
        val wheel: Wheel,
        val bar: Bar? = null,
        /** How far into the pull the view bar starts to show. */
        val barFrom: Float = 0.45f,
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

    /** The wheel, in the screen's points: a circle, or on its way to being a band. */
    @Immutable
    data class Wheel(
        /** The screen it's drawn on. */
        val screen: Size,
        val centre: Offset,
        val diameter: Float,
        val detail: Float,
        /** Degrees clockwise. Only the mark, the lettering and the arc turn with it: the keys are placed upright. */
        val turn: Double = 0.0,
        val span: Double = 100.0,
        /** Previous, next and play, on the screen. */
        val keys: List<Offset>,
        /** How far the arc's labels have come in from beyond its ends to over them, 0…1. */
        val inward: Float,
        /** Its size at rest, which its lettering is set for. */
        val rest: Float = Duo.diameter,
        /** The band it can flatten into, and how far it has, 0…1 (a little more, springing past). */
        val band: Band? = null,
        val flat: Float = 0f,
    ) {
        /** Its edge, and the radius of its corners: the circle, stretching as it flattens into the band. */
        val outline: Pair<Rect, Float>
            get() {
                val r = diameter / 2
                val circle = Rect(centre, r)
                if (band == null || flat <= 0) return circle to r
                fun m(a: Float, b: Float) = a + (b - a) * flat
                val past = Band.BLEED
                val rect = Rect(
                    m(circle.left, if (band.bottom) -past else screen.width - band.width),
                    m(circle.top, if (band.bottom) screen.height - band.width else -past),
                    m(circle.right, screen.width + past),
                    m(circle.bottom, screen.height + past),
                )
                return rect to max(1f, minOf(rect.width / 2, rect.height / 2, m(r, past * 0.6f)))
            }

        /**
         * The volume line's outline, `gap` outside the wheel's edge, and where on it the line
         * starts and ends: the arc over the top, sliding round the side to stand straight beside
         * the band, or lying down over one along the bottom.
         */
        fun track(gap: Float): WheelTrack {
            val (edge, r) = outline
            val line = WheelTrack(edge.inflate(gap), r + gap, (180 + turn - span / 2) / 360, (180 + turn + span / 2) / 360)
            if (band == null || flat <= 0) return line
            val (end, endRadius) = copy(flat = 1f).outline
            val straight = WheelTrack(end.inflate(gap), endRadius + gap, 0.0, 1.0)
            fun at(p: Float) = if (band.bottom) straight.topSide(p) else straight.leftSide(p)
            return line.copy(
                from = line.from + (at(band.lineStart) - line.from) * flat,
                to = line.to + (at(band.lineEnd) - line.to) * flat,
            )
        }
    }

    /**
     * The wheel flattened: a band `width` wide down the screen's right edge, or, `bottom`, along
     * its foot. It runs on past the screen's edges, so the display's corners round it and its rim
     * shows only on the side facing the card. The volume line lies beside it and fills from
     * `lineStart` to `lineEnd`: up the side, or rightward along the bottom.
     */
    @Immutable
    data class Band(val width: Float, val lineStart: Float, val lineEnd: Float, val bottom: Boolean = false) {
        companion object {
            const val BLEED = 60f
        }
    }

    /**
     * A screen near enough square (its longer side at most this many times its shorter) that,
     * pulled, the wheel flattens into a band whichever way the screen is turned.
     */
    const val SQUARISH = 1.2f

    /** One option's length on the band's view bar: down the side, and along the bottom, where the labels lie along the bar. */
    private const val BAND_SLOT = 52f
    private const val BAND_SLOT_ACROSS = 64f
    /** Between the middles of the band's keys. */
    private const val BAND_KEYS = 80f

    @Immutable
    data class Bar(
        val frame: Rect,
        /** Down the screen, the first view at the foot. */
        val vertical: Boolean,
        val thickness: Float,
        val length: Float,
        /** The end radii: the left (or top) end's, and the right (or bottom) end's. */
        val first: Float,
        val last: Float,
        /** On the band, the pick fills its part of the bar, but for a small gap. */
        val fills: Boolean = false,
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
     * little past either end while held), and `folded` of the way from open to part folded.
     * `obstacles`: what the system shows over the screen. `slide`: open with the wheel under the
     * card, how far it's slid toward a bottom corner, from -1 (left) to 1 (right).
     */
    fun layout(
        p: Posture,
        size: Size,
        c: DisplayCorners,
        expansion: Float,
        folded: Float,
        obstacles: List<Rect>,
        spec: Spec,
        slide: Float = 0f,
    ): Layout = when {
        folded <= 0 -> open(p, size, c, expansion, obstacles, spec, slide)
        folded >= 1 -> halfFolded(p, size, c, obstacles)
        else -> mix(open(p, size, c, expansion, obstacles, spec, slide), halfFolded(p, size, c, obstacles), folded)
    }

    /**
     * Part folded: the card on one half, and the wheel filling the other, 10 points clear of the
     * fold and the edges (6 over its arc, as at rest). The fold decides which way they split.
     */
    private fun halfFolded(p: Posture, size: Size, c: DisplayCorners, obstacles: List<Rect>): Layout {
        val w = size.width
        val h = size.height
        val r = Z.cardRadius.value
        val fold = p.fold ?: middleFold(size)
        val d: Float
        val o: Offset
        val card: Rect
        val radii: CornerRadii
        if (p.foldVertical) {
            d = fitting(w - fold.right - 20, h - 16)
            o = Offset((fold.right + w) / 2, h / 2 + 11 * d / 316)
            card = rect(0f, 0f, fold.left, h)
            radii = CornerRadii(c.topLeft, c.bottomLeft, r, r)
        } else {
            d = fitting(w - 20, h - fold.bottom - 16)
            o = Offset(w / 2, (fold.bottom + 6 + h - 10) / 2 + 11 * d / 316)
            card = rect(0f, 0f, w, fold.top)
            radii = CornerRadii(c.topLeft, r, r, c.topRight)
        }
        val (content, aside, head) = insets(card, radii, obstacles)
        return Layout(
            card = card, radii = radii, content = content, aside = aside, head = head,
            wheel = Wheel(size, o, d, d / 316, keys = restKeys(o, d), inward = 0f, rest = d),
            bleeds = !p.foldVertical,
        )
    }

    /** The resting keys, out from the centre of a wheel `d` across. */
    private fun restKeys(o: Offset, d: Float): List<Offset> {
        val k = d / 2 - 48 * d / 316
        return listOf(Offset(o.x - k, o.y), Offset(o.x + k, o.y), Offset(o.x, o.y + k))
    }

    /** The front display, or the inner one opened flat. */
    private fun open(
        p: Posture, size: Size, c: DisplayCorners, e: Float, obstacles: List<Rect>, spec: Spec, slide: Float,
    ): Layout {
        val w = size.width
        val h = size.height
        val s1 = SUNK_DETAIL
        val r = Z.cardRadius.value
        // Pulled the wrong way at rest, or springing back past it, the wheel keeps its size and
        // moves with the card's edge. Its growth is so steep that carried on it would shrink the
        // wheel by a quarter.
        val on = max(0f, e)
        val back = min(0f, e)
        // The resting wheel, as big as fits in the strip the card leaves: 10 points clear of its
        // sides, 6 over its arc and 10 under it. `lift`: the circle, under the middle of its frame.
        data class Strip(val d: Float, val s: Float, val lift: Float)
        fun strip(width: Float, height: Float): Strip {
            val d = fitting(width - 20, height - 16)
            return Strip(d, d / 316, 11 * d / 316)
        }
        fun mix(a: Float, b: Float) = a + (b - a) * on
        fun mix(a: Offset, b: Offset) = Offset(mix(a.x, b.x), mix(a.y, b.y))
        fun mix(a: List<Offset>, b: List<Offset>) = a.zip(b) { x, y -> mix(x, y) }
        val out: Layout

        if (!p.landscape) {
            // Portrait: the wheel under the card, in the middle of the strip it leaves. Pulled, it
            // sinks into the bottom edge, or on a screen near enough square, flattens into a band
            // along it, as it does down the side in landscape.
            val banded = p.screen == Screen.Inner && max(w, h) <= SQUARISH * min(w, h)
            val b = BarShape.along(c.bottomLeft, c.bottomRight)
            val axis = h - b.inset - b.height / 2
            val width = 2 * (h - axis) + 6 * s1
            val rest = restCard(h)
            val (d0, s0, lift) = strip(w, h - rest)
            val pulled = h - (if (banded) width + 14 * s1 else spec.sunkCap) - 22 * s1 - 6
            val travel = pulled - rest
            // Open, the wheel can slide to either bottom corner, 10 points clear of the side, if
            // there's room for a button beside it on the way.
            val frame = d0 + 8 * s0
            val reach = max(0f, w / 2 - 10 - frame / 2)
            val slides = p.screen == Screen.Inner && reach >= SLIDE_GAP + SLIDE_BUTTON + 6
            val o0 = Offset(
                w / 2 + (if (slides) slide.coerceIn(-1f, 1f) * reach else 0f), (rest + h) / 2 + lift + back * travel,
            )
            val wheel: Wheel
            val bar: Bar
            if (banded) {
                // The view bar at the left, concentric with the display's corner, and previous,
                // play and next side by side on the right, clear of what the system shows there.
                val row = inRow(obstacles, axis - b.height / 2, axis + b.height / 2)
                val clearLeft = row.filter { it.center.x < w / 2 }.maxOfOrNull { it.right + 6 }
                val clearRight = row.filter { it.center.x >= w / 2 }.minOfOrNull { it.left } ?: w
                val left = max(b.inset, clearLeft ?: 0f)
                val (slot, apart) = bandParts(clearRight - left, BAND_SLOT_ACROSS)
                val length = 4 * slot
                val play = (left + length + clearRight) / 2
                val ends = listOf(Offset(play - apart, axis), Offset(play + apart, axis), Offset(play, axis))
                wheel = Wheel(
                    size, o0, d0, mix(s0, s1), keys = mix(restKeys(o0, d0), ends), inward = 0f, rest = d0,
                    band = Band(width, lineStart = 40f, lineEnd = w - 40, bottom = true), flat = on,
                )
                bar = Bar(
                    rect(left, axis - b.height / 2, length, b.height), vertical = false, thickness = b.height, length = length,
                    first = if (left > b.inset) b.height / 2 else b.left, last = b.height / 2,
                    fills = true,
                )
            } else {
                val o1 = Offset(w / 2, h - spec.sunkCap + spec.sunkRadius)
                val ends = spec.sunkKeys.map { Offset(w / 2 + it.x, h - it.y) }
                wheel = Wheel(
                    size, mix(o0, o1), mix(d0, 2 * spec.sunkRadius), mix(s0, s1), span = 100 + (spec.sunkSpan - 100) * on,
                    keys = mix(restKeys(o0, d0), ends), inward = min(1f, on), rest = d0,
                )
                // On the inner display, the front display's length, so it sits inside the same wheel.
                val longest = spec.frontWidth - 2 * spec.frontBar.inset
                val length = min(w - 2 * b.inset, longest)
                val capped = length < w - 2 * b.inset
                bar = Bar(
                    rect((w - length) / 2, h - b.inset - b.height, length, b.height),
                    vertical = false, thickness = b.height, length = length,
                    first = if (capped) b.height / 2 else b.left, last = if (capped) b.height / 2 else b.right,
                )
            }
            out = Layout(
                card = rect(0f, 0f, w, rest + travel * e),
                radii = CornerRadii(c.topLeft, r, r, c.topRight),
                pull = Axis.Vertical, travel = travel, wheel = wheel, bar = bar, barFrom = if (banded) 0.6f else 0.45f,
                slides = if (!slides) null else {
                    val off = frame / 2 + SLIDE_GAP + SLIDE_BUTTON / 2
                    val shown = (1 - 8 * on).coerceIn(0f, 1f)     // the wheel is soon over them
                    Slides(
                        y = o0.y, left = o0.x - off, right = o0.x + off,
                        leftOpacity = (1 + slide).coerceIn(0f, 1f) * shown,
                        rightOpacity = (1 - slide).coerceIn(0f, 1f) * shown,
                    )
                },
                bleeds = true,
            )
        } else if (p.screen == Screen.Front) {
            // Front, landscape: the wheel beside the card, on the right. Pulled, it turns a
            // quarter and sinks into the right edge, the portrait wheel on its side.
            val rest = restCard(w)
            val (d0, s0, lift) = strip(w - rest, h)
            val pulled = w - spec.sunkCap - 22 * s1 - 6
            val travel = pulled - rest
            val o0 = Offset((rest + w) / 2 + back * travel, h / 2 + lift)
            val o1 = Offset(w - spec.sunkCap + spec.sunkRadius, h / 2)
            val ends = spec.sunkKeys.map { Offset(w - it.y, h / 2 - it.x) }
            val b = BarShape.along(c.topRight, c.bottomRight)
            // The bar stops short of anything the system shows in its column, round-ended there.
            val column = inColumn(obstacles, w - b.inset - b.height, w - b.inset)
            val above = column.filter { it.center.y < h / 2 }.maxOfOrNull { it.bottom + 6 }
            val below = column.filter { it.center.y >= h / 2 }.minOfOrNull { it.top - 6 }
            val top = max(b.inset, above ?: 0f)
            val bottom = min(h - b.inset, below ?: h)
            out = Layout(
                card = rect(0f, 0f, rest + travel * e, h),
                radii = CornerRadii(c.topLeft, c.bottomLeft, r, r),
                pull = Axis.Horizontal, travel = travel,
                wheel = Wheel(
                    size, mix(o0, o1), mix(d0, 2 * spec.sunkRadius), mix(s0, s1),
                    turn = -90.0 * on, span = 100 + (spec.sunkSpan - 100) * on,
                    // Turning with the wheel on their way, so none cross.
                    keys = mix(restKeys(o0, d0).map { rotate(it, o0, -90.0 * on) }, ends),
                    inward = 1f, rest = d0,
                ),
                bar = Bar(
                    rect(w - b.inset - b.height, top, b.height, bottom - top),
                    vertical = true, thickness = b.height, length = bottom - top,
                    first = if (above != null) b.height / 2 else b.left,
                    last = if (below != null) b.height / 2 else b.right,
                ),
                bleeds = false,
            )
        } else {
            // Inner, landscape (or open with the hinge down the screen): the wheel beside the
            // card. Pulled, the circle stretches into a band down the right edge, its arc sliding
            // round its side into a straight line, and its keys one above another. The view bar is
            // portrait's, stood on its end at the band's foot, in reach of the thumb: as far in
            // from the right as from the bottom, so it's concentric with the display's corner. The
            // band is as wide again on its left.
            val b = BarShape.along(c.topRight, c.bottomRight)
            val axis = w - b.inset - b.height / 2
            val width = 2 * (w - axis) + 6 * s1
            val rest = restCard(w)
            val (d0, s0, lift) = strip(w - rest, h)
            val pulled = w - width - 14 * s1 - 22 * s1 - 6
            val travel = pulled - rest
            val o0 = Offset((rest + w) / 2 + back * travel, h / 2 + lift)
            // Clear of whatever the system shows over the band's top and bottom.
            val column = inColumn(obstacles, axis - b.height / 2, axis + b.height / 2)
            val clearTop = column.filter { it.center.y < h / 2 }.maxOfOrNull { it.bottom } ?: 0f
            val clearBottom = column.filter { it.center.y >= h / 2 }.minOfOrNull { it.top - 6 } ?: h
            val foot = min(h - b.inset, clearBottom)
            val (slot, apart) = bandParts(foot - clearTop, BAND_SLOT)
            val length = 4 * slot
            // The keys share the room between the status bar and the view bar.
            val play = (clearTop + foot - length) / 2
            val ends = listOf(Offset(axis, play + apart), Offset(axis, play - apart), Offset(axis, play))
            out = Layout(
                card = rect(0f, 0f, rest + travel * e, h),
                radii = CornerRadii(c.topLeft, c.bottomLeft, r, r),
                pull = Axis.Horizontal, travel = travel,
                wheel = Wheel(
                    size, o0, d0, mix(s0, s1), inward = 1f, rest = d0,
                    keys = mix(restKeys(o0, d0).map { rotate(it, o0, -90.0 * min(1f, on)) }, ends),
                    band = Band(width, lineStart = h - 40, lineEnd = 40f), flat = on,
                ),
                bar = Bar(
                    rect(axis - b.height / 2, foot - length, b.height, length),
                    vertical = true, thickness = b.height, length = length,
                    first = b.height / 2, last = if (foot < h - b.inset) b.height / 2 else b.right, fills = true,
                ),
                barFrom = 0.6f, bleeds = false,
            )
        }

        val (content, aside, head) = insets(out.card, out.radii, obstacles)
        return out.copy(content = content, aside = aside, head = head)
    }

    /**
     * How `room` along the band is shared: the length of one option on its view bar, at most
     * `slot`, and the distance between its keys. Both give way on a short screen (a flip turned on
     * its side).
     */
    private fun bandParts(room: Float, slot: Float): Pair<Float, Float> {
        val option = ((room - 188) / 4).coerceIn(36f, slot)
        return option to min(BAND_KEYS, (room - 4 * option) / 3.2f)
    }

    /** `t` of the way from `a`, open, to `b`, part folded. There's no pulling the card meanwhile. */
    private fun mix(a: Layout, b: Layout, t: Float): Layout {
        fun m(x: Float, y: Float) = x + (y - x) * t
        fun m(x: Offset, y: Offset) = Offset(m(x.x, y.x), m(x.y, y.y))
        fun m(x: Insets, y: Insets) =
            Insets(m(x.top, y.top), m(x.leading, y.leading), m(x.bottom, y.bottom), m(x.trailing, y.trailing))
        val moved = a.wheel.copy(
            centre = m(a.wheel.centre, b.wheel.centre), diameter = m(a.wheel.diameter, b.wheel.diameter),
            detail = m(a.wheel.detail, b.wheel.detail), span = a.wheel.span + (b.wheel.span - a.wheel.span) * t,
            inward = m(a.wheel.inward, b.wheel.inward), rest = m(a.wheel.rest, b.wheel.rest),
        )
        // Coming back from a band, each key keeps its place across the wheel as it widens.
        val from = a.wheel.outline.first
        val to = b.wheel.outline.first
        val now = moved.outline.first
        val keys = a.wheel.keys.zip(b.wheel.keys) { x, y ->
            val p = m(x, y)
            when {
                a.wheel.flat <= 0 -> p
                a.wheel.band?.bottom == true ->
                    p.copy(y = now.top + now.height * m((x.y - from.top) / from.height, (y.y - to.top) / to.height))
                else -> p.copy(x = now.left + now.width * m((x.x - from.left) / from.width, (y.x - to.left) / to.width))
            }
        }
        val fade = max(0f, 1 - 4 * t)
        return a.copy(
            card = Rect(m(a.card.left, b.card.left), m(a.card.top, b.card.top), m(a.card.right, b.card.right), m(a.card.bottom, b.card.bottom)),
            radii = CornerRadii(
                m(a.radii.topLeading, b.radii.topLeading), m(a.radii.bottomLeading, b.radii.bottomLeading),
                m(a.radii.bottomTrailing, b.radii.bottomTrailing), m(a.radii.topTrailing, b.radii.topTrailing),
            ),
            content = m(a.content, b.content), aside = m(a.aside, b.aside), head = m(a.head, b.head), pull = null, travel = 0f,
            wheel = moved.copy(keys = keys),
            slides = a.slides?.let { it.copy(leftOpacity = it.leftOpacity * fade, rightOpacity = it.rightOpacity * fade) },
        )
    }

    /**
     * How far in the card's content goes. From each corner, far enough that a row there is
     * concentric with it (a row's ends are half its height round); then clear of anything the
     * system shows over the card, by going below it or beside it, whichever costs less room.
     * The third is the top line's: it goes beside a lone camera, if that leaves most of the card's
     * width, and level with it. With nothing there, a button at its end is concentric with the card's
     * corner.
     */
    fun insets(card: Rect, radii: CornerRadii, obstacles: List<Rect>): Triple<Insets, Insets, Insets> {
        fun inset(corner: Float) = max(Z.cardInset.value, corner - Z.rowHeight.value / 2)
        var content = Insets(
            top = max(inset(radii.topLeading), inset(radii.topTrailing)),
            leading = max(inset(radii.topLeading), inset(radii.bottomLeading)),
            bottom = max(inset(radii.bottomLeading), inset(radii.bottomTrailing)),
            trailing = max(inset(radii.topTrailing), inset(radii.bottomTrailing)),
        )
        var aside = Insets()
        val margin = 4f
        val over = obstacles.map { it.translate(-card.left, -card.top) }
            .filter { it.overlaps(Rect(0f, 0f, card.width, card.height)) }
        for (local in over) {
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
        val corner = inset(radii.topTrailing) - content.top
        var head = if (over.none { it.top < content.top + Z.rowHeight.value }) aside.copy(top = corner) else aside
        val o = over.singleOrNull()
        if (o != null && o.top < Z.rowHeight.value) {
            val right = o.center.x > card.width / 2
            val beside = max(0f, if (right) card.width - o.left + margin - content.trailing else o.right + margin - content.leading)
            if (beside < card.width / 3) {
                // The camera is in the middle of the status capsule, or in its upper end if it's upright.
                val camera = o.top + min(o.width, o.height) / 2
                // It moves there as the card, pulled sideways, comes in under the capsule.
                val level = camera - content.top - Z.rowHeight.value / 2
                val top = corner + (level - corner) * min(1f, beside / 24)
                head = if (right) head.copy(top = top, trailing = beside) else head.copy(top = top, leading = beside)
            }
        }
        return Triple(content, aside, head)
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
