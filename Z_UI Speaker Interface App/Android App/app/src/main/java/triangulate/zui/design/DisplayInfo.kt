// What Android says about the display: its corner radii, its cutouts and status bar, and a
// foldable's fold (DisplayCorners.swift, and the hinge and fold readers in DuoGeometry.swift).
package triangulate.zui.design

import android.content.Context
import android.content.pm.PackageManager
import android.util.Log
import android.view.RoundedCorner
import android.view.View
import android.view.ViewTreeObserver
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView

/**
 * The display's four corner radii, in dp, as the screen is turned now (left and right are the
 * screen's). Zero for square corners.
 */
@Immutable
data class DisplayCorners(
    val topLeft: Float = 0f,
    val topRight: Float = 0f,
    val bottomLeft: Float = 0f,
    val bottomRight: Float = 0f,
) {
    val isSquare: Boolean get() = maxOf(topLeft, topRight, bottomLeft, bottomRight) == 0f
}

/** Insets in dp. `leading` and `trailing` are the screen's left and right. */
@Immutable
data class Insets(val top: Float = 0f, val leading: Float = 0f, val bottom: Float = 0f, val trailing: Float = 0f) {
    operator fun plus(o: Insets) = Insets(top + o.top, leading + o.leading, bottom + o.bottom, trailing + o.trailing)

    /** These insets for a card's rows, which leave the card's top as it's pulled (`PullStack`). */
    fun lifted(lift: () -> Float): Insets {
        if (this == Insets()) return this
        val t = 1 - lift().coerceIn(0f, 1f)
        return Insets(top * t, leading * t, bottom * t, trailing * t)
    }
}

/** What the system shows over the app, and the display's shape. All in dp, window coordinates. */
@Immutable
data class DisplayInfo(
    /** Null until the window is up. */
    val corners: DisplayCorners? = null,
    /** The camera cutouts. */
    val cutouts: List<Rect> = emptyList(),
    /** The status bar's height, while it shows. */
    val statusBar: Float = 0f,
    /** The safe insets the cutouts need. */
    val cutoutInsets: Insets = Insets(),
    /** The status bar's and navigation bar's insets, as a phone's safe area. */
    val safe: Insets = Insets(),
) {
    /**
     * What no text may sit under: the camera cutouts, and the status bar's strip across the
     * top (its clock and icons). On the iPhone Duo these are the camera and the status capsule.
     */
    fun obstacles(width: Float): List<Rect> = buildList {
        if (statusBar > 0) add(Rect(0f, 0f, width, statusBar))
        addAll(cutouts)
    }
}

@Composable
fun rememberDisplayInfo(): DisplayInfo {
    val view = LocalView.current
    val density = LocalDensity.current.density
    var info by remember { mutableStateOf(DisplayInfo()) }
    DisposableEffect(view, density) {
        fun update() {
            val now = readDisplay(view, density) ?: return
            if (now != info) {
                if (LaunchOptions.logCorners) Log.i("ZCORNERS", now.toString())
                info = now
            }
        }
        val listener = ViewTreeObserver.OnGlobalLayoutListener { update() }
        view.viewTreeObserver.addOnGlobalLayoutListener(listener)
        update()
        onDispose { view.viewTreeObserver.removeOnGlobalLayoutListener(listener) }
    }
    return info
}

private fun readDisplay(view: View, density: Float): DisplayInfo? {
    val insets = view.rootWindowInsets ?: return null
    fun radius(position: Int) = (insets.getRoundedCorner(position)?.radius ?: 0) / density
    val corners = DisplayCorners(
        topLeft = radius(RoundedCorner.POSITION_TOP_LEFT),
        topRight = radius(RoundedCorner.POSITION_TOP_RIGHT),
        bottomLeft = radius(RoundedCorner.POSITION_BOTTOM_LEFT),
        bottomRight = radius(RoundedCorner.POSITION_BOTTOM_RIGHT),
    )
    val cutout = insets.displayCutout
    val cutouts = cutout?.boundingRects.orEmpty().map {
        Rect(it.left / density, it.top / density, it.right / density, it.bottom / density)
    }
    val bars = insets.getInsets(android.view.WindowInsets.Type.statusBars())
    val nav = insets.getInsets(android.view.WindowInsets.Type.navigationBars())
    return DisplayInfo(
        corners = corners,
        cutouts = cutouts,
        statusBar = bars.top / density,
        cutoutInsets = Insets(
            top = (cutout?.safeInsetTop ?: 0) / density,
            leading = (cutout?.safeInsetLeft ?: 0) / density,
            bottom = (cutout?.safeInsetBottom ?: 0) / density,
            trailing = (cutout?.safeInsetRight ?: 0) / density,
        ),
        safe = Insets(
            top = maxOf(bars.top, cutout?.safeInsetTop ?: 0) / density,
            leading = maxOf(nav.left, cutout?.safeInsetLeft ?: 0) / density,
            bottom = maxOf(nav.bottom, cutout?.safeInsetBottom ?: 0) / density,
            trailing = maxOf(nav.right, cutout?.safeInsetRight ?: 0) / density,
        ),
    )
}

/** A foldable's fold, as Jetpack WindowManager reports it. In dp, window coordinates. */
@Immutable
data class FoldInfo(
    /** The inner display is showing: the window spans the fold. */
    val present: Boolean = false,
    /** Part folded (a book half open, a flip propped up). */
    val half: Boolean = false,
    val bounds: Rect? = null,
    /** The fold runs down the screen, rather than across it. */
    val vertical: Boolean = true,
)

object Foldable {
    private const val SEEN = "foldSeen"

    /** A phone that folds: it has a hinge sensor, or the app has seen its fold before. */
    fun isFoldable(context: Context): Boolean =
        context.packageManager.hasSystemFeature(PackageManager.FEATURE_SENSOR_HINGE_ANGLE) ||
            context.getSharedPreferences("zboard", Context.MODE_PRIVATE).getBoolean(SEEN, false)

    fun sawFold(context: Context) {
        context.getSharedPreferences("zboard", Context.MODE_PRIVATE).edit().putBoolean(SEEN, true).apply()
    }
}
