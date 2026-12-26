// The camera that flies over the board's 3D model in the setup guide (BoardStage.swift's
// BoardCamera and BoardTour).
package triangulate.zui.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.tan
import triangulate.zui.model.BoardPlaces
import triangulate.zui.model.BoardShot
import triangulate.zui.model.Vec3

/**
 * Where the camera is for a shot, in a view with part of it covered. Everything about it that
 * moves is in `values`: what it looks at (three), the board's turn, the camera's rise, its distance
 * (its logarithm, so that it closes in evenly), and how far what it looks at is from the middle of
 * the view, right and down, as a share of the view's height.
 */
class BoardCamera(val values: FloatArray) {
    companion object {
        private val slope = tan(Turntable.FOV / 2 * PI / 180).toFloat()

        /** `clear`: the part of the view with nothing over it. `type`: how big its labels are. */
        fun of(shot: BoardShot, view: Size, clear: Rect, type: Float = 1f): BoardCamera {
            val h = max(1f, view.height)
            val room = shot.room
            val left = clear.left + room.leading * type
            val top = clear.top + room.top * type
            val width = max(40f, clear.width - (room.leading + room.trailing) * type)
            val height = max(40f, clear.height - (room.top + room.bottom) * type)
            val tall = shot.height / BoardPlaces.SIDE / height
            val wide = shot.width / BoardPlaces.SIDE / width
            val distance = max(tall, wide) * h / (2 * slope)
            return BoardCamera(
                floatArrayOf(
                    shot.at.x, shot.at.y, shot.at.z, shot.turn, shot.rise, ln(distance),
                    (left + width / 2 - view.width / 2) / h, (top + height / 2 - view.height / 2) / h,
                ),
            )
        }
    }

    val turn: Float get() = values[3]
    private val back get() = Vec3(0f, sin(values[4]), cos(values[4]))
    private val up get() = Vec3(0f, cos(values[4]), -sin(values[4]))

    /** Its place, and a point straight ahead of it. */
    fun pose(): Pair<Vec3, Vec3> {
        val d = exp(values[5])
        val across = 2 * d * slope
        val target = turned(Vec3(values[0], values[1], values[2]))
        val from = target + back * d - Vec3(values[6] * across, 0f, 0f) + up * (values[7] * across)
        return from to from - back
    }

    private fun turned(p: Vec3) = Vec3(cos(turn) * p.x + sin(turn) * p.z, p.y, cos(turn) * p.z - sin(turn) * p.x)

    /** Where a place on the board is in the view. */
    fun point(p: Vec3, view: Size): Offset {
        val away = turned(p) - pose().first
        val depth = max(0.001f, -away.dot(back)) * slope
        val half = view.height / 2
        return Offset(view.width / 2 + away.x / depth * half, half - away.dot(up) / depth * half)
    }
}

/** Moves the camera from shot to shot, and the switches' levers. The renderer asks for every frame. */
class BoardTour {
    /** It's where it was sent, and the labels over it are in the right places. */
    var arrived by mutableStateOf(false)
        private set
    /** Counts the levers' slides, for their haptic. */
    var flicks by mutableIntStateOf(0)
        private set

    /** Values on their way to others: critically damped, so they never go past. */
    private class Chase(size: Int) {
        val at = FloatArray(size)
        val speed = FloatArray(size)

        fun step(to: FloatArray, response: Float, dt: Float) {
            val w = 2 * PI.toFloat() / response
            val fall = exp(-w * dt)
            for (i in at.indices) {
                val off = at[i] - to[i]
                val push = speed[i] + w * off
                at[i] = to[i] + (off + push * dt) * fall
                speed[i] = (speed[i] - w * push * dt) * fall
            }
        }

        fun set(to: FloatArray) {
            to.copyInto(at)
            speed.fill(0f)
        }

        fun near(to: FloatArray, by: Float) = at.indices.all { abs(at[it] - to[it]) < by }
    }

    private var aim: FloatArray? = null
    private var spins = false
    /** One chases the other, so it eases away as well as in. */
    private val lead = Chase(8)
    private val now = Chase(8)
    /** Where each lever is and goes, 0 right and 1 left, and how long until it does. */
    private val levers = Chase(2)
    private var leverAim: FloatArray? = null
    private var wait = 0f

    // The turntable: its pace, and a finger on it.
    private val cruise = 0.35f
    private var pace = cruise
    private var dragFrom: Float? = null
    private var dragTo = 0f

    val powerLeft: Float get() = levers.at[0]
    val outputLeft: Float get() = levers.at[1]
    /** The camera as it is now. */
    val camera: BoardCamera get() = BoardCamera(now.at.copyOf())

    /** Off to a shot. `still`: straight there. */
    fun go(shot: BoardShot, view: Size, clear: Rect, type: Float = 1f, still: Boolean = false) {
        val next = BoardCamera.of(shot, view, clear, type).values
        if (shot.spins) {
            next[3] = now.at[3]
        } else {
            // The short way round.
            val whole = 2 * PI.toFloat()
            next[3] += whole * ((now.at[3] - next[3]) / whole).roundToInt()
            if (spins) {
                now.speed[3] = pace
                lead.speed[3] = pace
            }
        }
        if (shot.spins && !spins) pace = 0f
        val first = aim == null
        spins = shot.spins
        aim = next
        if (first || still) {
            lead.set(next)
            now.set(next)
        }
        arrived = false
    }

    /** Shows which way the levers go: from the other side, once the camera is there. */
    fun flick(powerLeft: Boolean, outputLeft: Boolean) {
        val to = floatArrayOf(if (powerLeft) 1f else 0f, if (outputLeft) 1f else 0f)
        levers.set(floatArrayOf(1 - to[0], 1 - to[1]))
        leverAim = to
        wait = 0.55f
    }

    fun tick(time: Float) {
        val aim = aim ?: return
        val dt = min(time, 1 / 20f)
        if (spins) {
            val from = dragFrom
            if (from != null) {
                val next = from + dragTo
                if (dt > 0) pace = pace * 0.6f + (next - now.at[3]) / dt * 0.4f
                now.at[3] = next
            } else {
                pace += (cruise - pace) * (1 - exp(-1.4f * dt))
                now.at[3] += pace * dt
            }
            lead.at[3] = now.at[3]
            aim[3] = now.at[3]
        }
        lead.step(aim, 0.55f, dt)
        now.step(lead.at, 0.55f, dt)
        if (!arrived && now.near(aim, 0.004f)) arrived = true

        val to = leverAim ?: return
        if (arrived) wait -= dt
        if (wait > 0) return
        if (levers.speed.all { it == 0f } && !levers.near(to, 0.002f)) flicks += 1
        levers.step(to, 0.42f, dt)
        if (levers.near(to, 0.002f)) {
            levers.set(to)
            leverAim = null
        }
    }

    fun drag(radians: Float) {
        if (!spins) return
        if (dragFrom == null) dragFrom = now.at[3]
        dragTo = radians
    }

    fun release(v: Float) {
        dragFrom = null
        dragTo = 0f
        pace = v.coerceIn(-12f, 12f)
    }
}
