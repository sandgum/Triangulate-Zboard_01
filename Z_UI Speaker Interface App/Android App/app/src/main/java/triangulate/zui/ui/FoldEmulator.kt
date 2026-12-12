// Stands in for an iPhone Duo display on any phone, for screenshots: the root laid out at the
// Duo display's size, with its corners, and red outlines where its camera, status capsule and
// fold are, scaled to fit.
//   adb shell am start -n triangulate.zui/.MainActivity --es ZDuo front|inner|half
//     [--es ZDuoLandscape YES] [--es ZDuoCamera tl|br] [--es ZDuoRotate YES]
package triangulate.zui.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.requiredSize
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.dp
import triangulate.zui.design.DuoEmulation
import triangulate.zui.design.LaunchOptions
import kotlin.math.min

@Composable
fun DuoFrame(e: DuoEmulation, content: @Composable () -> Unit) {
    // Turned a quarter, a landscape display fits a portrait phone bigger.
    val rotate = LaunchOptions.bool("ZDuoRotate")
    val c = e.corners
    val shape = RoundedCornerShape(
        topStart = c.topLeft.dp, topEnd = c.topRight.dp, bottomEnd = c.bottomRight.dp, bottomStart = c.bottomLeft.dp,
    )
    BoxWithConstraints(Modifier.fillMaxSize().background(Color(0xFF202020)), contentAlignment = Alignment.Center) {
        val frame = if (rotate) Size(e.size.height, e.size.width) else e.size
        val fit = min((maxWidth.value - 12) / frame.width, (maxHeight.value - 12) / frame.height)
        Box(
            Modifier
                .requiredSize(e.size.width.dp, e.size.height.dp)
                .graphicsLayer {
                    scaleX = fit
                    scaleY = fit
                    rotationZ = if (rotate) 90f else 0f
                }
                .clip(shape),
        ) {
            content()
            Canvas(Modifier.fillMaxSize()) {
                val red = Color(0xFFFF3B30)
                val stroke = Stroke(1.5f * density)
                for (o in e.obstacles) {
                    drawRoundRect(
                        red, Offset(o.left * density, o.top * density), Size(o.width * density, o.height * density),
                        androidx.compose.ui.geometry.CornerRadius(min(o.width, o.height) / 2 * density), style = stroke,
                    )
                }
                e.posture.fold?.let { f ->
                    drawRect(red.copy(alpha = 0.5f), Offset(f.left * density, f.top * density), Size(f.width * density, f.height * density), style = stroke)
                }
            }
        }
    }
}
