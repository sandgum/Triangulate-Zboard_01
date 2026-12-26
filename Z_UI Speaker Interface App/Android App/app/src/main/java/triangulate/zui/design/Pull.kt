// Pulling the card bigger, as on iOS. A pull moves nearly everything on the screen, so what it
// touches each frame is kept small: its position is state that's read only while laying out and
// drawing (the modifiers below), so nothing is composed again, and the cards out of sight keep
// still (`CardStrip`).
package triangulate.zui.design

import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.MotionDurationScale
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.layout.layout
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.constrainHeight
import androidx.compose.ui.unit.constrainWidth
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.offset
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * How far the card is pulled: 0 at rest, 1 pulled, and a little past either end. It has weight.
 * A finger, or letting go, only says where it should be, and a spring takes it there, keeping
 * its speed from one to the other. A foldable's fold is kept here too: it moves the same things,
 * and can be under way with a pull.
 *
 * Read `at` and `folded` while laying out or drawing, not in a composable's body: they change
 * every frame.
 */
@Stable
class Pull(at: Float, private val scope: CoroutineScope) {
    /** Where it is now. */
    var at by mutableFloatStateOf(at)
        private set
    /** How far a foldable's layout has gone from open to part folded, 0…1. */
    var folded by mutableFloatStateOf(0f)
        private set

    private val card = Sprung(at)
    private val fold = Sprung(0f)
    private var clock: Job? = null

    /** The finger is at `p`. */
    fun follow(p: Float) {
        card.go(p, WEIGHT)
        run()
    }

    /** Let go, toward `p`. */
    fun settle(p: Float) {
        card.go(p, LANDING)
        run()
    }

    /** At `p` at once. */
    fun jump(p: Float) {
        card.jump(p)
        at = p
    }

    /** Waits until nothing is moving. */
    suspend fun still() {
        clock?.join()
    }

    /** The hinge moved: to 1, part folded, or 0, open. */
    fun fold(to: Float, animated: Boolean) {
        if (animated) {
            fold.go(to, FOLD)
            run()
        } else {
            fold.jump(to)
            folded = to
        }
    }

    /** Runs frame by frame while something is moving: one clock, however many times a finger moves. */
    private fun run() {
        if (clock?.isActive == true || !(card.moving || fold.moving)) return
        // The phone's own animation speed. Off, everything is simply there.
        val slower = scope.coroutineContext[MotionDurationScale]?.scaleFactor ?: 1f
        clock = scope.launch {
            var last = 0L
            while (card.moving || fold.moving) {
                val now = withFrameNanos { it }
                val dt = if (last == 0L) 1f / 60 else min((now - last) / 1e9f, 1f / 20)
                last = now
                for (it in arrayOf(card, fold)) if (slower > 0) it.step(dt / slower) else it.land()
                at = card.at
                folded = fold.at
            }
        }
    }

    private companion object {
        /** Behind a finger: about a tenth of a second late at a steady pull, and never past it. */
        val WEIGHT = Way(0.34, 1.0)
        /** Let go: on to one end, with the slightest bounce. */
        val LANDING = Way(0.46, 0.84)
        val FOLD = Way(0.5, 0.86)
    }
}

/** A spring, as SwiftUI has them: `response` in seconds, and a damping ratio of 1 or less. */
private class Way(response: Double, val damping: Double) {
    val pace = 2 * PI / response
}

/** A value on its way to another by a spring, keeping its speed when it's sent elsewhere. */
private class Sprung(at: Float) {
    var at = at
        private set
    private var aim = at
    private var speed = 0f
    private var way = Way(1.0, 1.0)

    val moving: Boolean get() = at != aim || speed != 0f

    fun go(to: Float, by: Way) {
        aim = to
        way = by
    }

    fun jump(to: Float) {
        aim = to
        land()
    }

    fun land() {
        at = aim
        speed = 0f
    }

    /** `dt` seconds on: the spring's own path, however long the frame was. */
    fun step(dt: Float) {
        if (!moving) return
        val w = way.pace
        val z = way.damping
        val x = (at - aim).toDouble()
        val fade = exp(-z * w * dt)
        if (z >= 1) {
            val c = speed + w * x
            at = (aim + (x + c * dt) * fade).toFloat()
            speed = ((speed - w * c * dt) * fade).toFloat()
        } else {
            val swing = w * sqrt(1 - z * z)
            val c = (speed + z * w * x) / swing
            val cos = cos(swing * dt)
            val sin = sin(swing * dt)
            at = (aim + (x * cos + c * sin) * fade).toFloat()
            speed = ((speed * cos - (x * swing + z * w * c) * sin) * fade).toFloat()
        }
        // Close enough that no edge is a tenth of a pixel off.
        if (abs(at - aim) < 0.0001f && abs(speed) < 0.002f) land()
    }
}

// MARK: - Laid out by a pull

// Each reads where things are while laying out, so what a pull or a fold moves is placed again
// and not composed again.

/** Puts this at `at`, in its parent's points, however big it is: Compose would centre a child that outgrows its slot. */
fun Modifier.placed(at: () -> Rect): Modifier = layout { measurable, _ ->
    val r = at()
    val p = measurable.measure(Constraints.fixed(r.width.dp.roundToPx(), r.height.dp.roundToPx()))
    layout(0, 0) { p.place(r.left.dp.roundToPx(), r.top.dp.roundToPx()) }
}

/** `points()` wide. */
fun Modifier.wide(points: () -> Float): Modifier = layout { measurable, constraints ->
    val w = constraints.constrainWidth(points().dp.roundToPx())
    val p = measurable.measure(constraints.copy(minWidth = w, maxWidth = w))
    layout(p.width, p.height) { p.place(0, 0) }
}

/** `points()` tall. */
fun Modifier.tall(points: () -> Float): Modifier = layout { measurable, constraints ->
    val h = constraints.constrainHeight(points().dp.roundToPx())
    val p = measurable.measure(constraints.copy(minHeight = h, maxHeight = h))
    layout(p.width, p.height) { p.place(0, 0) }
}

/** In from its edges by `insets()`. */
fun Modifier.padding(insets: () -> Insets): Modifier = layout { measurable, constraints ->
    val i = insets()
    val x = i.leading.dp.roundToPx()
    val y = i.top.dp.roundToPx()
    val across = x + i.trailing.dp.roundToPx()
    val down = y + i.bottom.dp.roundToPx()
    val p = measurable.measure(constraints.offset(-across, -down))
    layout(constraints.constrainWidth(p.width + across), constraints.constrainHeight(p.height + down)) { p.placeRelative(x, y) }
}

/** There, and drawn, only while `there()`. It's ready all the same: coming back costs no more than drawing it. */
fun Modifier.placedWhile(there: () -> Boolean): Modifier = layout { measurable, constraints ->
    val p = measurable.measure(constraints)
    layout(p.width, p.height) { if (there()) p.place(0, 0) }
}
