// The design's outline icons, drawn from their 24 × 24 paths (Glyphs.swift), the Triangulate
// mark, and small stand-ins for the SF Symbols the iPhone app uses.
package triangulate.zui.design

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathFillType
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.Dp
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

enum class Glyph { Back, Forward, Left, Right, Pause, Play, Volume }

/** Maps a `w` × `h` drawing, centred and scaled to fit, into `size`. */
class Fit(w: Float, h: Float, size: Size) {
    private val s = min(size.width / w, size.height / h)
    private val dx = size.width / 2 - w * s / 2
    private val dy = size.height / 2 - h * s / 2
    fun x(v: Float) = dx + v * s
    fun y(v: Float) = dy + v * s
    fun len(v: Float) = v * s
}

fun glyphPath(glyph: Glyph, size: Size): Path {
    val f = Fit(24f, 24f, size)
    val p = Path()
    fun m(x: Float, y: Float) = p.moveTo(f.x(x), f.y(y))
    fun l(x: Float, y: Float) = p.lineTo(f.x(x), f.y(y))
    when (glyph) {
        Glyph.Back -> {
            m(19f, 20f); l(9f, 12f); l(19f, 4f); p.close()
            m(5f, 19f); l(5f, 5f)
        }
        Glyph.Forward -> {
            m(5f, 4f); l(15f, 12f); l(5f, 20f); p.close()
            m(19f, 5f); l(19f, 19f)
        }
        Glyph.Left -> { m(15f, 4f); l(7f, 12f); l(15f, 20f) }
        Glyph.Right -> { m(9f, 4f); l(17f, 12f); l(9f, 20f) }
        Glyph.Pause -> {
            p.addRect(Rect(f.x(6f), f.y(4f), f.x(10f), f.y(20f)))
            p.addRect(Rect(f.x(14f), f.y(4f), f.x(18f), f.y(20f)))
        }
        Glyph.Play -> { m(6f, 4f); l(20f, 12f); l(6f, 20f); p.close() }
        Glyph.Volume -> {
            m(11f, 5f); l(6f, 9f); l(2f, 9f); l(2f, 15f); l(6f, 15f); l(11f, 19f); p.close()
            m(15.54f, 8.46f)
            p.arcTo(Rect(f.x(7f), f.y(7f), f.x(17f), f.y(17f)), -45f, 90f, false)
        }
    }
    return p
}

/** Strokes a glyph the way the design does: 1.75 units in a 24-unit box. */
fun DrawScope.strokeGlyph(glyph: Glyph, color: Color, alpha: Float = 1f) {
    drawPath(
        glyphPath(glyph, size), color, alpha,
        style = Stroke(width = 1.75f * size.minDimension / 24f, cap = StrokeCap.Round, join = StrokeJoin.Round),
    )
}

@Composable
fun GlyphIcon(glyph: Glyph, color: Color, box: Dp, modifier: Modifier = Modifier) {
    Canvas(modifier.size(box)) { strokeGlyph(glyph, color) }
}

/**
 * The Triangulate mark, traced from "Triangulate triangle.svg" (its 1000 × 1000 artboard
 * cropped to the drawing). Filled even-odd, so the middle stays open.
 */
object TriangulateLogo {
    const val ASPECT = 890.81f / 630.44f

    fun path(size: Size): Path {
        val f = Fit(890.81f, 630.44f, size)
        val p = Path()
        p.fillType = PathFillType.EvenOdd
        fun m(x: Float, y: Float) = p.moveTo(f.x(x), f.y(y))
        fun l(x: Float, y: Float) = p.lineTo(f.x(x), f.y(y))
        fun c(x: Float, y: Float, x1: Float, y1: Float, x2: Float, y2: Float) =
            p.cubicTo(f.x(x1), f.y(y1), f.x(x2), f.y(y2), f.x(x), f.y(y))
        // Outer edge of the triangle
        m(845.61f, 630.43f)
        l(45.09f, 630.43f)
        c(7.28f, 607.34f, 29.15f, 630.43f, 14.56f, 621.51f)
        c(10.56f, 563.16f, 0f, 593.16f, 1.27f, 576.1f)
        l(401.93f, 17.72f)
        c(436.01f, 0f, 409.82f, 6.72f, 422.48f, 0.14f)
        c(436.46f, 0f, 436.16f, 0f, 436.31f, 0f)
        c(470.46f, 17f, 449.83f, 0f, 462.43f, 6.29f)
        l(879.6f, 562.43f)
        c(883.62f, 606.94f, 889.26f, 575.31f, 890.81f, 592.54f)
        c(845.61f, 630.44f, 876.42f, 621.34f, 861.7f, 630.44f)
        p.close()
        // Inner edge
        m(127.9f, 545.43f)
        l(760.6f, 545.43f)
        l(437.23f, 114.34f)
        l(127.9f, 545.43f)
        p.close()
        // The stroke inside
        m(624.55f, 511.95f)
        c(597.45f, 498.18f, 614.21f, 511.95f, 604.01f, 507.18f)
        l(418.27f, 252.44f)
        c(425.6f, 205.64f, 407.37f, 237.49f, 410.65f, 216.53f)
        c(472.4f, 212.97f, 440.55f, 194.74f, 461.51f, 198.02f)
        l(651.58f, 458.71f)
        c(644.25f, 505.51f, 662.48f, 473.66f, 659.2f, 494.62f)
        c(624.54f, 511.94f, 638.3f, 509.85f, 631.39f, 511.94f)
        p.close()
        return p
    }
}

@Composable
fun Logo(color: Color, width: Dp, modifier: Modifier = Modifier) {
    Canvas(modifier.size(width, width / TriangulateLogo.ASPECT)) {
        drawPath(TriangulateLogo.path(size), color)
    }
}

// MARK: Stand-ins for SF Symbols

enum class Symbol { MusicNote, Connector, Sliders, Gear, Chevron, Warning, Check, More, Power }

/** Each in a 24-unit box: filled shapes, or strokes 2 units wide. */
/** Draws `symbol` fitted to `box`, from the scope's origin (the whole scope by default). */
fun DrawScope.drawSymbol(symbol: Symbol, color: Color, box: Size = size) {
    val f = Fit(24f, 24f, box)
    val stroke = Stroke(width = f.len(2.2f), cap = StrokeCap.Round, join = StrokeJoin.Round)
    fun path(build: Path.() -> Unit) = Path().apply(build)
    fun Path.m(x: Float, y: Float) = moveTo(f.x(x), f.y(y))
    fun Path.l(x: Float, y: Float) = lineTo(f.x(x), f.y(y))
    fun oval(x: Float, y: Float, rx: Float, ry: Float) = Rect(f.x(x - rx), f.y(y - ry), f.x(x + rx), f.y(y + ry))
    when (symbol) {
        Symbol.MusicNote -> {
            drawOval(color, topLeft = oval(8f, 18f, 4f, 3.2f).topLeft, size = oval(8f, 18f, 4f, 3.2f).size)
            drawPath(path { m(11.2f, 18f); l(11.2f, 3.5f) }, color, style = stroke)
            drawPath(path {
                m(11.2f, 3.5f)
                cubicTo(f.x(14f), f.y(5.5f), f.x(18f), f.y(6f), f.x(18f), f.y(10.5f))
            }, color, style = stroke)
        }
        Symbol.Connector -> {
            drawPath(path {
                addRoundRect(androidx.compose.ui.geometry.RoundRect(
                    Rect(f.x(6.5f), f.y(8.5f), f.x(17.5f), f.y(16.5f)), f.len(2f), f.len(2f)))
            }, color)
            drawPath(path { m(9.5f, 3.5f); l(9.5f, 8.5f); m(14.5f, 3.5f); l(14.5f, 8.5f); m(12f, 16.5f); l(12f, 21f) }, color, style = stroke)
        }
        Symbol.Sliders -> {
            drawPath(path { m(6f, 3.5f); l(6f, 20.5f); m(12f, 3.5f); l(12f, 20.5f); m(18f, 3.5f); l(18f, 20.5f) },
                color, style = Stroke(width = f.len(1.8f), cap = StrokeCap.Round))
            for ((x, y) in listOf(6f to 14.5f, 12f to 8f, 18f to 12.5f)) {
                drawPath(path {
                    addRoundRect(androidx.compose.ui.geometry.RoundRect(
                        Rect(f.x(x - 3f), f.y(y - 2f), f.x(x + 3f), f.y(y + 2f)), f.len(2f), f.len(2f)))
                }, color)
            }
        }
        Symbol.Gear -> {
            val gear = Path()
            gear.fillType = PathFillType.EvenOdd
            val teeth = 8
            for (i in 0 until teeth * 2) {
                val a0 = (i.toDouble() / (teeth * 2)) * 2 * PI - PI / 2
                val a1 = ((i + 1).toDouble() / (teeth * 2)) * 2 * PI - PI / 2
                val r = if (i % 2 == 0) 10.5 else 8.2
                val x0 = 12 + r * cos(a0 + 0.06); val y0 = 12 + r * sin(a0 + 0.06)
                val x1 = 12 + r * cos(a1 - 0.06); val y1 = 12 + r * sin(a1 - 0.06)
                if (i == 0) gear.moveTo(f.x(x0.toFloat()), f.y(y0.toFloat())) else gear.lineTo(f.x(x0.toFloat()), f.y(y0.toFloat()))
                gear.lineTo(f.x(x1.toFloat()), f.y(y1.toFloat()))
            }
            gear.close()
            gear.addOval(oval(12f, 12f, 3.6f, 3.6f))
            drawPath(gear, color)
        }
        Symbol.Chevron -> drawPath(path { m(9f, 5f); l(16f, 12f); l(9f, 19f) }, color, style = stroke)
        Symbol.More -> for (x in listOf(5f, 12f, 19f)) {
            drawCircle(color, f.len(2f), androidx.compose.ui.geometry.Offset(f.x(x), f.y(12f)))
        }
        Symbol.Power -> {
            // A ring open at the top, with the line in its gap.
            val ring = oval(12f, 13f, 8f, 8f)
            drawArc(color, -50f, 280f, useCenter = false, topLeft = ring.topLeft, size = ring.size, style = stroke)
            drawPath(path { m(12f, 3f); l(12f, 11.5f) }, color, style = stroke)
        }
        Symbol.Warning -> {
            drawPath(path { m(12f, 2.5f); l(22.5f, 21f); l(1.5f, 21f); close() }, color)
            val ink = Stroke(width = f.len(2.4f), cap = StrokeCap.Round)
            drawPath(path { m(12f, 9f); l(12f, 14.5f) }, Color.Black, style = ink, blendMode = androidx.compose.ui.graphics.BlendMode.Clear)
            drawCircle(Color.Black, f.len(1.4f), androidx.compose.ui.geometry.Offset(f.x(12f), f.y(17.8f)),
                blendMode = androidx.compose.ui.graphics.BlendMode.Clear)
        }
        Symbol.Check -> {
            drawCircle(color, f.len(10.5f), androidx.compose.ui.geometry.Offset(f.x(12f), f.y(12f)))
            drawPath(path { m(7f, 12.5f); l(10.5f, 16f); l(17f, 8.5f) }, Color.Black,
                style = Stroke(width = f.len(2.4f), cap = StrokeCap.Round, join = StrokeJoin.Round),
                blendMode = androidx.compose.ui.graphics.BlendMode.Clear)
        }
    }
}

/** Draws into a layer of its own, so a clearing blend cuts only what's drawn here. */
fun Modifier.offscreen(): Modifier =
    graphicsLayer(compositingStrategy = androidx.compose.ui.graphics.CompositingStrategy.Offscreen)

@Composable
fun SymbolIcon(symbol: Symbol, color: Color, box: Dp, modifier: Modifier = Modifier) {
    // Clearing cuts the warning's and check's marks out of their own fill only.
    Canvas(modifier.size(box).then(Modifier.offscreen())) { drawSymbol(symbol, color) }
}
