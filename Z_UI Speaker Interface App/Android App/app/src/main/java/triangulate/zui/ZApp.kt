package triangulate.zui

import android.app.Application
import triangulate.zui.model.BoardStore

/** Holds the one BoardStore, so the board link outlives the activity (a fold, a turn, a trip to Settings). */
class ZApp : Application() {
    /** Built on first use, once the activity is up to ask for Bluetooth. */
    val store: BoardStore by lazy { BoardStore(this) }
}
