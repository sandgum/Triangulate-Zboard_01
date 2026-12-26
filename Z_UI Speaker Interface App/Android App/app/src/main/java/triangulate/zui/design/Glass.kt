// Liquid glass, drawn by Kyant0's Backdrop library (github.com/Kyant0/AndroidLiquidGlass,
// io.github.kyant0:backdrop). Each pane shows what's behind it, blurred and made a little more
// vivid, bent at its rim like the edge of a lens, with a specular rim of light and, in light
// mode, a soft shadow. Android 13 and later bend and light it; Android 12 blurs and tints only.
//
// What a pane shows is a backdrop: a recording of what's behind it. The root records the page
// and the wheel for the cards, the view bar and the slide buttons (`LocalBackdrop`); the wheel
// records its body for its face, and itself for its menu; a list records its rows for its
// cursor (`PillGlass`). Glass never shows a recording it's part of.
package triangulate.zui.design

import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.CornerBasedShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.unit.dp
import kotlin.math.min
import com.kyant.backdrop.Backdrop
import com.kyant.backdrop.backdrops.rememberCanvasBackdrop
import com.kyant.backdrop.drawBackdrop
import com.kyant.backdrop.effects.blur
import com.kyant.backdrop.effects.lens
import com.kyant.backdrop.effects.vibrancy
import com.kyant.backdrop.highlight.Highlight
import com.kyant.backdrop.shadow.Shadow

enum class GlassKind {
    /** Cards, the centre menu, the view bar, buttons: a pane you can see. */
    Regular,
    /** The wheel's face and the cursors: barely there, a rim and a sheen. */
    Clear,
}

/**
 * What glass in this part of the screen shows through. Unset, it shows the plain page. Never
 * provide a recording to glass inside that same recording.
 */
val LocalBackdrop = staticCompositionLocalOf<Backdrop?> { null }

/** A flat colour to show through glass with nothing else behind it. */
@Composable
fun rememberPlainBackdrop(color: Color): Backdrop {
    val draw: DrawScope.() -> Unit = remember(color) { { drawRect(color) } }
    return rememberCanvasBackdrop(draw)
}

/** The pane's own tint over what it shows. */
internal fun glassSurface(kind: GlassKind, light: Boolean): Brush = when (kind) {
    GlassKind.Regular -> if (light) {
        Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.72f), hex(0xF1EFF1, 0.62f)))
    } else {
        Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.085f), Color.White.copy(alpha = 0.045f)))
    }
    GlassKind.Clear -> if (light) {
        Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.30f), Color.White.copy(alpha = 0.08f)))
    } else {
        Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.05f), Color.White.copy(alpha = 0.012f)))
    }
}

/**
 * Glass behind this element, in `shape`: the element's content draws over it, clipped to the
 * shape. `backdrop`: what it shows; by default `LocalBackdrop`, or the plain page. `elevated`
 * gives it light mode's shadow. The lens needs a rounded-rectangle shape; any other is only
 * blurred.
 */
@Composable
fun Modifier.glass(
    shape: Shape,
    palette: Palette,
    kind: GlassKind = GlassKind.Regular,
    tint: Color? = null,
    elevated: Boolean = kind == GlassKind.Regular,
    backdrop: Backdrop? = null,
): Modifier {
    // Read as state: the library keeps its drawing until some it read changes, and a pane can
    // change shape as it moves.
    val shapeNow by rememberUpdatedState(shape)
    return glass({ shapeNow }, palette, kind, tint, elevated, backdrop, bends = shape is CornerBasedShape)
}

/** Glass whose shape is read while drawing, for a pane that changes shape as the card is pulled. `bends`: it's a rounded rectangle, so it has the lens. */
@Composable
fun Modifier.glass(
    shape: () -> Shape,
    palette: Palette,
    kind: GlassKind = GlassKind.Regular,
    tint: Color? = null,
    elevated: Boolean = kind == GlassKind.Regular,
    backdrop: Backdrop? = null,
    bends: Boolean = true,
): Modifier {
    val shown = backdrop ?: LocalBackdrop.current ?: rememberPlainBackdrop(palette.background)
    val light = palette.light
    val surface = glassSurface(kind, light)
    val shapeNow by rememberUpdatedState(shape)
    val regular = kind == GlassKind.Regular
    return drawBackdrop(
        backdrop = shown,
        shape = { shapeNow() },
        effects = {
            vibrancy()
            blur((if (regular) 6.dp else 2.dp).toPx())
            // The rim shows what's a little further in, so it bends no more than a small pane can
            // spare: what's right at its edge is pulled out of sight.
            val m = size.minDimension
            if (bends) lens(min((if (regular) 14.dp else 18.dp).toPx(), m * 0.35f), min((if (regular) 16.dp else 20.dp).toPx(), m * 0.12f))
        },
        highlight = { Highlight(width = 1.dp, alpha = if (light) 0.9f else 0.75f) },
        shadow = if (light && elevated) ({ Shadow(radius = 18.dp, color = Color.Black.copy(alpha = 0.12f)) }) else null,
        onDrawSurface = {
            drawRect(surface)
            if (tint != null) drawRect(tint)
        },
    )
}

/** A capsule of glass, the most common shape. */
@Composable
fun Modifier.glassCapsule(palette: Palette, tint: Color? = null): Modifier = glass(CircleShape, palette, tint = tint)
