package triangulate.zui.model

import kotlin.math.abs

/**
 * A speaker's own level, whatever the volume is: in dB under full output. The board lowers them by
 * itself when the music goes over its current limit, and remembers them for each power supply.
 */
object DriverLevel {
    const val MIN = -30
    const val MAX = 0

    /** "−6 dB", with a real minus. */
    fun text(db: Int): String = if (db == 0) "0 dB" else "−${abs(db)} dB"
    /** Along the slider, 0–100. */
    fun percent(db: Int): Int = (db - MIN) * 100 / (MAX - MIN)
}

/**
 * Which words to show when the board has lowered the speakers' levels. The first time says so. If it
 * goes on, one note takes its place and stays the only one, until the music has kept within the
 * limit for a while or the levels are set by hand.
 */
data class ClampNotes(
    val note: Note? = null,
    /** The board's own count of how often it did, as last heard. Null until a board says one. */
    val seen: Int? = null,
    private val last: Long? = null,
    private val said: Boolean = false,
) {
    enum class Note { Clamped, Further }

    /** The board reported its count, at `now` in milliseconds. It starts again at 0 if its memory is wiped. */
    fun count(clamps: Int, now: Long): ClampNotes {
        if (clamps == seen) return this
        val next = copy(seen = clamps)
        if (seen == null || clamps <= 0) return next
        return if (last != null && now - last < TOGETHER) {
            next.copy(note = if (said) note else Note.Further, said = true, last = now)
        } else {
            next.copy(note = Note.Clamped, said = false, last = now)
        }
    }

    fun putAway(): ClampNotes = copy(note = null)

    /** The levels were set by hand: what happens next is news again. */
    fun settle(): ClampNotes = ClampNotes(seen = seen)

    companion object {
        /** Clamps closer together than this belong together. */
        const val TOGETHER = 600_000L
    }
}
