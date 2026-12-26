// The first thing Z_UI shows (SetupGuide.swift): which board it is, what it's for, and then where
// everything goes on it, on the 3D model. What it says is in model/Setup.kt.
package triangulate.zui.ui

import android.provider.Settings
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.absoluteOffset
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.sizeIn
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathOperation
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.asAndroidPath
import androidx.compose.ui.graphics.asComposePath
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import triangulate.zui.design.CornerRadii
import triangulate.zui.design.DisplayCorners
import triangulate.zui.design.Duo
import triangulate.zui.design.Haptics
import triangulate.zui.design.Insets
import triangulate.zui.design.LaunchOptions
import triangulate.zui.design.LocalHaptics
import triangulate.zui.design.PressButton
import triangulate.zui.design.Z
import triangulate.zui.design.ZFont
import triangulate.zui.design.glass
import triangulate.zui.design.rememberPlainBackdrop
import triangulate.zui.model.BoardBox
import triangulate.zui.model.BoardLabel
import triangulate.zui.model.BoardStore
import triangulate.zui.model.ChannelMode
import triangulate.zui.model.LinkStatus
import triangulate.zui.model.SetupPage
import triangulate.zui.model.SetupPlan
import triangulate.zui.model.SetupStep
import triangulate.zui.model.SetupUse

@Composable
fun SetupGuide(store: BoardStore, places: SetupPlaces, done: (finished: Boolean) -> Unit) {
    val z = Z.colors
    val haptics = LocalHaptics.current
    val context = LocalContext.current
    val still = remember { Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f }
    val tour = remember { BoardTour() }
    var plan by remember { mutableStateOf(LaunchOptions.setupPlan) }
    var step by remember { mutableStateOf(LaunchOptions.setup ?: SetupStep.Product) }
    var forward by remember { mutableStateOf(true) }
    var panelHeight by remember { mutableFloatStateOf(0f) }
    val page = plan.page(step, inTwoWay = store.status == LinkStatus.Connected && store.state.channel == ChannelMode.TwoWay)
    val clear = places.clear(panelHeight, labels = page != null)

    fun go(by: Int) {
        val steps = plan.steps
        val next = steps.indexOf(step) + by
        forward = by > 0
        if (next in steps.indices) step = steps[next]
        else if (by > 0) {
            store.wantsTwoWay = plan.use.isMono && plan.twoWay
            done(true)
        }
    }

    BackHandler(step != plan.steps.first() || store.guideCloses) { if (step == plan.steps.first()) done(false) else go(-1) }
    LaunchedEffect(step, panelHeight, places) {
        if (panelHeight > 0) tour.go(page?.shot ?: SetupPlan.whole, places.size, clear, places.type, still)
    }
    LaunchedEffect(step) { if (step == SetupStep.Switches) tour.flick(plan.powerLeft, plan.outputLeft) }
    LaunchedEffect(tour.flicks) { if (tour.flicks > 0) haptics?.play(Haptics.Kind.Pick) }

    // The card underneath gets none of the guide's touches.
    Box(Modifier.fillMaxSize().background(z.background).pointerInput(Unit) {}) {
        BoardStage(tour, Modifier.fillMaxSize())
        if (page != null) key(step) {
            // They come in once the board is still, and are gone before it moves.
            val shown = animateFloatAsState(if (tour.arrived) 1f else 0f, if (tour.arrived) tween(350) else snap(), label = "marks")
            BoardMarks(
                page, BoardCamera.of(page.shot, places.size, clear, places.type), places.size, places.type, clear, places.obstacles,
                Modifier.fillMaxSize().graphicsLayer { alpha = shown.value },
            )
        }
        val frame = places.panel(panelHeight)
        val density = LocalDensity.current
        val r = places.radii
        val shape = RoundedCornerShape(r.topLeading.dp, r.topTrailing.dp, r.bottomTrailing.dp, r.bottomLeading.dp)
        Column(
            Modifier
                .absoluteOffset(frame.left.dp, frame.top.dp)
                .width(frame.width.dp)
                .heightIn(max = places.tallest.dp)
                .onSizeChanged { panelHeight = with(density) { it.height.toDp().value } }
                .graphicsLayer { alpha = if (panelHeight > 0) 1f else 0f }
                .glass(shape, z, tint = z.shell.copy(alpha = 0.85f), backdrop = rememberPlainBackdrop(z.shell))
                // It scrolls only if big type makes it taller than there's room for.
                .verticalScroll(rememberScrollState())
                .padding(places.pad.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Header(store, plan, step, page, places.type, { go(-1) }, { done(false) })
            AnimatedContent(
                step, label = "step",
                transitionSpec = {
                    val from = if (forward) 24 else -24
                    (fadeIn(tween(300, 80)) + slideInHorizontally(tween(400, easing = FastOutSlowInEasing)) { (from * density.density).roundToInt() })
                        .togetherWith(fadeOut(tween(120)))
                },
            ) { shown ->
                when (shown) {
                    SetupStep.Product -> Option("Zboard_01", "Bluetooth, USB and line-in amplifier", places.type) { go(1) }
                    SetupStep.Use -> Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        SetupUse.entries.forEach { use ->
                            Option(use.title, use.detail, places.type(rows = SetupUse.entries.size)) {
                                if (use == SetupUse.Custom) done(true)
                                else {
                                    plan = SetupPlan(use, plan.twoWay && use.isMono)
                                    go(1)
                                }
                            }
                        }
                    }
                    SetupStep.Ways -> Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Option("1-way", "One full-range driver", places.type) { plan = plan.copy(twoWay = false); go(1) }
                        Option("2-way", "A woofer and a tweeter", places.type) { plan = plan.copy(twoWay = true); go(1) }
                    }
                    else -> plan.page(shown)?.let { Explained(if (shown == step && page != null) page else it, shown == plan.steps.last(), places.type) { go(1) } }
                }
            }
        }
    }
}

// MARK: - The panel

@Composable
private fun Header(store: BoardStore, plan: SetupPlan, step: SetupStep, page: SetupPage?, type: Float, back: () -> Unit, done: () -> Unit) {
    val z = Z.colors
    val i = plan.steps.indexOf(step)
    val leads = i > 0 || store.guideCloses
    Row(
        Modifier.fillMaxWidth().height(36.dp).padding(start = if (leads) 0.dp else 8.dp, end = 8.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        if (leads) {
            PressButton(
                { if (i > 0) back() else done() },
                Modifier.size(36.dp).background(z.ink.copy(alpha = 0.08f), CircleShape)
                    .semantics { contentDescription = if (i > 0) "Back" else "Close" },
            ) {
                Canvas(Modifier.size(14.dp)) {
                    val s = Stroke(2.2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round)
                    val w = size.width
                    val path = Path()
                    if (i > 0) {
                        path.moveTo(w * 0.66f, w * 0.1f)
                        path.lineTo(w * 0.26f, w * 0.5f)
                        path.lineTo(w * 0.66f, w * 0.9f)
                    } else {
                        path.moveTo(w * 0.15f, w * 0.15f)
                        path.lineTo(w * 0.85f, w * 0.85f)
                        path.moveTo(w * 0.85f, w * 0.15f)
                        path.lineTo(w * 0.15f, w * 0.85f)
                    }
                    drawPath(path, z.ink, style = s)
                }
            }
        }
        BasicText(
            when (step) {
                SetupStep.Product -> "Which board is it?"
                SetupStep.Use -> "What’s it for?"
                SetupStep.Ways -> "How many drivers?"
                else -> page?.title ?: ""
            },
            Modifier.weight(1f).semantics { heading() },
            style = ZFont.orbitron(21f * type).copy(color = z.ink), maxLines = 1, softWrap = false,
            autoSize = TextAutoSize.StepBased(ZFont.fixed(14f * type), ZFont.fixed(21f * type), ZFont.fixed(0.5f)),
        )
        // How long it is depends on the answers, so it counts once they're in.
        if (page != null) Text("${i + 1} of ${plan.steps.size}", style = ZFont.plain(15f * type), color = z.muted, maxLines = 1)
    }
}

/** Its corners are concentric with the panel's, a row's half height round. */
@Composable
private fun Option(name: String, detail: String, type: Float, action: () -> Unit) {
    val z = Z.colors
    val shape = RoundedCornerShape(Z.rowHeight / 2)
    PressButton(
        action,
        Modifier.fillMaxWidth().heightIn(min = 60.dp)
            .background(z.ink.copy(alpha = 0.07f), shape)
            .border(1.dp, z.ink.copy(alpha = 0.12f), shape),
        scale = 0.97f,
    ) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = Z.rowTextInset, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(name, style = ZFont.inter(20f * type), color = z.ink, maxLines = 1)
                Text(detail, style = ZFont.plain(16f * type), color = z.ink.copy(alpha = 0.75f), maxLines = 2)
            }
            Canvas(Modifier.size(12.dp)) {
                val w = size.width
                val path = Path()
                path.moveTo(w * 0.34f, w * 0.05f)
                path.lineTo(w * 0.78f, w * 0.5f)
                path.lineTo(w * 0.34f, w * 0.95f)
                drawPath(path, z.muted, style = Stroke(2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
            }
        }
    }
}

@Composable
private fun Explained(page: SetupPage, last: Boolean, type: Float, next: () -> Unit) {
    val z = Z.colors
    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        val body = ZFont.plain(18.5f * type)
        Text(page.text, Modifier.padding(horizontal = 8.dp), style = body.copy(lineHeight = body.fontSize * 1.42f), color = z.ink)
        // Three across, or two rows of two.
        if (page.specs.isNotEmpty()) Column(Modifier.padding(horizontal = 8.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            page.specs.chunked(if (page.specs.size == 3) 3 else 2).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    row.forEach { spec ->
                        Column(
                            Modifier.weight(1f).semantics(mergeDescendants = true) {},
                            verticalArrangement = Arrangement.spacedBy(4.dp),
                        ) {
                            Text(spec.name, style = ZFont.plain(15f * type), color = z.ink.copy(alpha = 0.75f), maxLines = 1, softWrap = false)
                            Text(spec.value, style = ZFont.orbitron(22f * type), color = z.ink, maxLines = 1, softWrap = false)
                        }
                    }
                }
            }
        }
        PressButton(next, Modifier.fillMaxWidth().height(Z.rowHeight).background(z.ink, CircleShape), scale = 0.97f) {
            Text(if (last) "Done" else "Next", style = ZFont.inter(20f * type), color = z.page)
        }
    }
}

// MARK: - Where it all goes

/**
 * The panel goes under the board, or beside it on a screen that's wider than tall. Part folded, a
 * foldable has the board on one side of the hinge and the panel on the other. All in dp.
 */
data class SetupPlaces(
    val size: Size, val safe: Insets, val corners: DisplayCorners, val duo: Duo.Posture?, val obstacles: List<Rect>,
) {
    private val half: Rect? = if (duo?.half == true) duo.fold else null
    private val beside = half?.let { it.height > it.width } ?: (size.width > size.height)

    /** The panel's distance from the screen's edges, and its corners, concentric with the display's. */
    private val roundest = maxOf(corners.topLeft, corners.topRight, corners.bottomLeft, corners.bottomRight)
        .let { if (it < 30f) 47f else it }
    private val margin = max(10f, roundest - 45)

    /** In from the panel's edges to its rows, whose corners are half a row round. */
    val pad = min(20f, max(12f, roundest - margin - 25))

    /** The camera in the bottom right corner of a front display on its side: the panel goes left. */
    private val panelLeft = obstacles.any { it.left > size.width / 2 && it.top > size.height / 2 }

    /** How much bigger the type is than a phone's, where there's room. */
    val type = if (min(size.width, size.height) < 600) 1f else if (beside) 1.18f else 1.3f

    val radii: CornerRadii
        get() {
            val r = roundest - margin
            if (beside) return CornerRadii(r)
            fun end(corner: Float) = if (corner < 1f && corners.isSquare) r else min(r, max(12f, corner - margin))
            return CornerRadii(r, end(corners.bottomLeft), end(corners.bottomRight), r)
        }

    /** The most the panel may take. */
    val tallest: Float
        get() = when {
            beside -> size.height - safe.top - max(margin, safe.bottom) - margin
            half != null -> size.height - half.bottom - 2 * margin
            else -> size.height * 0.62f
        }

    /**
     * The type for a list of so many options: smaller than `type` if it would have to scroll, but
     * never than a phone's.
     */
    fun type(rows: Int): Float {
        val room = tallest - 2 * pad - 50 - 6 * (rows - 1)
        return min(type, max(1f, (room / rows - 16) / 50))
    }

    fun panel(height: Float): Rect {
        val w = size.width
        val h = size.height
        fun box(x: Float, y: Float, width: Float) = Rect(x, y, x + width, y + height)
        if (!beside) return box(margin, h - max(margin, safe.bottom) - height, w - 2 * margin)
        val top = max(max(margin, safe.top), (h - height) / 2)
        if (half != null) {
            val width = min(420f, w - half.right - 2 * margin)
            return box(half.right + (w - half.right - width) / 2, top, width)
        }
        val side = maxOf(margin, safe.trailing, safe.leading)
        val width = min(440f, w * 0.46f)
        return box(if (panelLeft) side else w - side - width, top, width)
    }

    /**
     * The part of the screen the board has to itself. `labels`: with something to read on it, out
     * from beside the front display's status capsule, on an iPhone Duo.
     */
    fun clear(height: Float, labels: Boolean): Rect {
        val w = size.width
        val h = size.height
        val p = panel(height)
        val gap = 12f
        if (!beside) {
            val top = max(20f, safe.top)
            val end = if (half != null) min(p.top, half.top) else p.top
            val taken = if (labels) obstacles.filter { it.height > 100 && it.width < 100 }.maxOfOrNull { w - it.left } ?: 0f else 0f
            return Rect(12f, top, w - 12 - taken, top + max(80f, end - gap - top))
        }
        val side = max(16f, safe.leading)
        val top = max(16f, safe.top)
        if (panelLeft) return Rect(p.right + gap, top, w - side, h - 16)
        val end = if (half != null) min(p.left, half.left) else p.left
        return Rect(side, top, side + max(80f, end - gap - side), h - 16)
    }
}

// MARK: - On the board

/** The outlines and labels over the board, placed where the camera sees their parts. */
@Composable
private fun BoardMarks(
    page: SetupPage, camera: BoardCamera, view: Size, type: Float, bounds: Rect, obstacles: List<Rect>, modifier: Modifier,
) {
    val z = Z.colors

    /** Where a label's line ends, and it begins. */
    fun end(label: BoardLabel): Offset {
        val p = camera.point(label.past ?: label.at, view)
        val gap = label.gap * type
        return when (label.side) {
            BoardLabel.Side.Above -> Offset(p.x, p.y - gap)
            BoardLabel.Side.Below -> Offset(p.x, p.y + gap)
            BoardLabel.Side.Left -> Offset(p.x - gap, p.y)
            BoardLabel.Side.Right -> Offset(p.x + gap, p.y)
        }
    }
    Box(modifier) {
        Canvas(Modifier.fillMaxSize()) {
            val halo = z.background.copy(alpha = 0.55f)
            for (box in page.boxes) {
                val path = outline(box, camera, view, density)
                drawPath(path, halo, style = Stroke(5.dp.toPx()))
                drawPath(path, z.ink, style = Stroke(2.dp.toPx()))
            }
            for (label in page.labels) if (label.line) {
                val p = camera.point(label.at, view) * density
                val e = end(label) * density
                drawLine(halo, p, e, 4.dp.toPx())
                drawLine(z.ink, p, e, 1.5.dp.toPx())
                drawCircle(z.ink, 3.5.dp.toPx(), p)
            }
        }
        Layout({ page.labels.forEach { Tag(it, type) } }) { measurables, constraints ->
            val placed = measurables.zip(page.labels).map { (m, label) ->
                val tag = m.measure(Constraints())
                val at = end(label) * density
                val w = tag.width.toFloat()
                val h = tag.height.toFloat()
                var x = when (label.side) {
                    BoardLabel.Side.Above, BoardLabel.Side.Below -> at.x - w / 2
                    BoardLabel.Side.Left -> at.x - w
                    BoardLabel.Side.Right -> at.x
                }
                var y = when (label.side) {
                    BoardLabel.Side.Above -> at.y - h
                    BoardLabel.Side.Below -> at.y
                    else -> at.y - h / 2
                }
                // Kept on the screen, and out from under what the system shows over it.
                x = min(max(x, bounds.left * density), bounds.right * density - w)
                y = min(max(y, bounds.top * density), bounds.bottom * density - h)
                for (o in obstacles) if (o.width < view.width / 2) {
                    val taken = Rect((o.left - 6) * density, (o.top - 6) * density, (o.right + 6) * density, (o.bottom + 6) * density)
                    if (taken.overlaps(Rect(x, y, x + w, y + h))) x = if (o.center.x > bounds.center.x) taken.left - w else taken.right
                }
                Triple(tag, x.roundToInt(), y.roundToInt())
            }
            layout(constraints.maxWidth, constraints.maxHeight) { placed.forEach { (tag, x, y) -> tag.place(x, y) } }
        }
    }
}

/** Round a part as the camera sees it, a little off it. */
private fun outline(box: BoardBox, camera: BoardCamera, view: Size, density: Float): Path {
    val points = box.corners.map { camera.point(it, view) * density }.sortedWith(compareBy({ it.x }, { it.y }))
    // One side of what holds them all, and then the other (Andrew's monotone chain).
    fun side(points: List<Offset>): List<Offset> {
        val hull = mutableListOf<Offset>()
        for (p in points) {
            while (hull.size > 1) {
                val a = hull[hull.size - 2]
                val b = hull.last()
                if ((b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x) > 0) break
                hull.removeAt(hull.lastIndex)
            }
            hull += p
        }
        return hull.dropLast(1)
    }
    val hull = side(points) + side(points.reversed())
    val inside = Path()
    hull.forEachIndexed { i, p -> if (i == 0) inside.moveTo(p.x, p.y) else inside.lineTo(p.x, p.y) }
    inside.close()
    val pen = android.graphics.Paint().apply {
        style = android.graphics.Paint.Style.STROKE
        strokeWidth = 14 * density
        strokeJoin = android.graphics.Paint.Join.ROUND
    }
    val rim = android.graphics.Path()
    pen.getFillPath(inside.asAndroidPath(), rim)
    return Path().apply { op(inside, rim.asComposePath(), PathOperation.Union) }
}

@Composable
private fun Tag(label: BoardLabel, type: Float) {
    val z = Z.colors
    val ink = if (label.strong) z.page else z.ink
    val shape = RoundedCornerShape(16.dp)
    Column(
        Modifier
            .shadow(5.dp, shape)
            .background(if (label.strong) z.ink else z.shell, shape)
            .border(1.dp, z.ink.copy(alpha = if (label.strong) 0f else 0.35f), shape)
            .sizeIn(minWidth = (32 * type).dp, minHeight = (32 * type).dp)
            .padding(horizontal = 10.dp, vertical = if (label.detail == null) 5.dp else 7.dp)
            .semantics(mergeDescendants = true) {},
        horizontalAlignment = when (label.side) {
            BoardLabel.Side.Left -> Alignment.End
            BoardLabel.Side.Right -> Alignment.Start
            else -> Alignment.CenterHorizontally
        },
        verticalArrangement = Arrangement.Center,
    ) {
        Row(Modifier.align(Alignment.CenterHorizontally.takeIf { label.detail == null } ?: when (label.side) {
            BoardLabel.Side.Left -> Alignment.End
            BoardLabel.Side.Right -> Alignment.Start
            else -> Alignment.CenterHorizontally
        }), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
            if (label.arrow == BoardLabel.Side.Left) Arrow(ink, type, left = true)
            Text(label.text, style = ZFont.plain(18f * type, strong = true), color = ink, maxLines = 1, softWrap = false)
            if (label.arrow == BoardLabel.Side.Right) Arrow(ink, type, left = false)
        }
        if (label.detail != null) {
            Spacer(Modifier.height(3.dp))
            Text(label.detail, style = ZFont.plain(15.5f * type), color = ink, textAlign = TextAlign.Center, softWrap = false)
        }
    }
}

@Composable
private fun Arrow(color: androidx.compose.ui.graphics.Color, type: Float, left: Boolean) {
    Canvas(Modifier.size((14 * type).dp)) {
        fun x(f: Float) = size.width * (if (left) 1 - f else f)
        val h = size.height
        val path = Path()
        path.moveTo(x(0.05f), h / 2)
        path.lineTo(x(0.95f), h / 2)
        path.moveTo(x(0.58f), h * 0.14f)
        path.lineTo(x(0.95f), h / 2)
        path.lineTo(x(0.58f), h * 0.86f)
        drawPath(path, color, style = Stroke((2.2f * type).dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
    }
}
