// The board's 3D model on a slow turntable (DeviceSheet.swift's BoardModelView), drawn with
// Filament. Drag sideways to spin it: it coasts, then eases back to the turntable's pace. The
// camera stands back far enough that no corner ever leaves the frame. A drag that's more down
// than sideways is left to the sheet, so it can be swiped away here too.
package triangulate.zui.ui

import android.content.Context
import android.opengl.Matrix
import android.view.Choreographer
import android.view.Surface
import android.view.TextureView
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.viewinterop.AndroidView
import com.google.android.filament.Camera
import com.google.android.filament.Engine
import com.google.android.filament.EntityManager
import com.google.android.filament.IndirectLight
import com.google.android.filament.LightManager
import com.google.android.filament.Renderer
import com.google.android.filament.Scene
import com.google.android.filament.SwapChain
import com.google.android.filament.View
import com.google.android.filament.Viewport
import com.google.android.filament.android.DisplayHelper
import com.google.android.filament.android.UiHelper
import com.google.android.filament.gltfio.AssetLoader
import com.google.android.filament.gltfio.FilamentAsset
import com.google.android.filament.gltfio.ResourceLoader
import com.google.android.filament.gltfio.UbershaderProvider
import com.google.android.filament.utils.Utils
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.tan

@Composable
fun BoardModelView(modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val board = remember { BoardRenderer(context) }
    DisposableEffect(board) { onDispose { board.destroy() } }
    // It comes into view once it's been drawn, and doesn't just appear.
    val shown = animateFloatAsState(if (board.drawn) 1f else 0f, tween(600, easing = FastOutSlowInEasing), label = "board")
    Box(
        modifier
            .semantics { contentDescription = "3D model of the Zboard_01" }
            .pointerInput(Unit) {
                val tracker = VelocityTracker()
                var dx = 0f
                // Only a drag that's more sideways than up or down: the sheet keeps the rest.
                detectHorizontalDragGestures(
                    onDragStart = {
                        dx = 0f
                        tracker.resetTracking()
                    },
                    onDragEnd = {
                        board.turntable.release(tracker.calculateVelocity().x / density * 0.012f)
                    },
                    onDragCancel = { board.turntable.release(0f) },
                ) { change, amount ->
                    change.consume()
                    tracker.addPosition(change.uptimeMillis, change.position)
                    dx += amount / density
                    board.turntable.drag(dx * 0.012f)
                }
            },
    ) {
        AndroidView(
            { board.attach(TextureView(it)) },
            Modifier.fillMaxSize().graphicsLayer {
                alpha = shown.value
                scaleX = 0.92f + 0.08f * shown.value
                scaleY = scaleX
            },
        )
    }
}

/** The board as a tour shows it, filling the view: the setup guide's. */
@Composable
fun BoardStage(tour: BoardTour, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val board = remember { BoardRenderer(context, tour) }
    DisposableEffect(board) { onDispose { board.destroy() } }
    val shown = animateFloatAsState(if (board.drawn) 1f else 0f, tween(700, easing = FastOutSlowInEasing), label = "board")
    Box(
        modifier
            .semantics { contentDescription = "3D model of the Zboard_01" }
            .pointerInput(Unit) {
                val tracker = VelocityTracker()
                var dx = 0f
                detectHorizontalDragGestures(
                    onDragStart = {
                        dx = 0f
                        tracker.resetTracking()
                    },
                    onDragEnd = { tour.release(tracker.calculateVelocity().x / density * 0.012f) },
                    onDragCancel = { tour.release(0f) },
                ) { change, amount ->
                    change.consume()
                    tracker.addPosition(change.uptimeMillis, change.position)
                    dx += amount / density
                    tour.drag(dx * 0.012f)
                }
            },
    ) {
        AndroidView(
            { board.attach(TextureView(it)) },
            Modifier.fillMaxSize().graphicsLayer {
                alpha = shown.value
                scaleX = 0.94f + 0.06f * shown.value
                scaleY = scaleX
            },
        )
    }
}

/** Spins the board model: the finger's drag, its coast, and the turntable's pace. */
class Turntable {
    companion object {
        /**
         * A long lens: up close, the edge turning toward the camera would need room of its own,
         * and the board would come out smaller.
         */
        const val FOV = 20.0
        /** The board's turn about its own normal (KiCad's Z), putting the terminal blocks on top. */
        const val BOARD_TURN = Math.PI.toFloat()
        /** Turntable pace, radians a second. */
        private const val CRUISE = 0.35f
        /**
         * The camera looks 14° down onto the board: enough to see its depth, and little enough
         * that it stays big.
         */
        private const val ELEVATION = 14 * Math.PI / 180
        private const val MARGIN = 1.06

        /**
         * How wide the board comes out in a view `width` by `height`, for choosing a layout: its
         * longest side is 1, it stands 0.974 tall, and turning it sweeps a radius of 0.545.
         */
        fun boardWidth(width: Float, height: Float): Float {
            if (width <= 0 || height <= 0) return 0f
            val away = distance(width.toDouble() / height, 0.545, 0.487)
            return (height / 2 / (tan(FOV / 2 * Math.PI / 180) * away)).toFloat()
        }

        /** How far back the camera must stand to keep all the board sweeps in view. */
        private fun distance(aspect: Double, radius: Double, half: Double): Double {
            val tanV = tan(FOV / 2 * Math.PI / 180) / MARGIN
            val tanH = tanV * aspect
            var distance = 0.0
            for (h in listOf(-half, half)) {
                for (step in 0 until 72) {
                    val a = step / 72.0 * 2 * Math.PI
                    val x = radius * cos(a)
                    val z = radius * sin(a)
                    val along = h * sin(ELEVATION) + z * cos(ELEVATION)
                    val vertical = h * cos(ELEVATION) - z * sin(ELEVATION)
                    distance = max(distance, along + max(abs(x) / tanH, abs(vertical) / tanV))
                }
            }
            return distance
        }
    }

    /** Starts with the component side facing the camera. */
    var angle = Math.PI.toFloat()
        private set
    private var velocity = CRUISE
    private var dragFrom: Float? = null
    private var dragTo = 0f

    fun tick(dt: Float) {
        val from = dragFrom
        if (from != null) {
            val next = from + dragTo
            if (dt > 0) velocity = velocity * 0.6f + (next - angle) / dt * 0.4f
            angle = next
        } else {
            velocity += (CRUISE - velocity) * (1 - exp(-1.4f * dt))
            angle += velocity * dt
        }
    }

    fun drag(radians: Float) {
        if (dragFrom == null) dragFrom = angle
        dragTo = radians
    }

    fun release(v: Float) {
        dragFrom = null
        dragTo = 0f
        velocity = v.coerceIn(-12f, 12f)
    }

    /**
     * Where the camera stands to keep the whole swept disc in view: the board, `radius` round its
     * axis from `low` to `high`. Returns the eye and the target.
     */
    fun frame(radius: Float, low: Float, high: Float, aspect: Double): Pair<DoubleArray, DoubleArray> {
        val distance = distance(aspect, radius.toDouble(), (high - low) / 2.0)
        val target = doubleArrayOf(0.0, (low + high) / 2.0, 0.0)
        val eye = doubleArrayOf(0.0, target[1] + sin(ELEVATION) * distance, cos(ELEVATION) * distance)
        return eye to target
    }
}

/** Filament, drawing the board into a TextureView with a clear background. `tour`: what moves the camera, if not the turntable. */
class BoardRenderer(private val context: Context, private val tour: BoardTour? = null) : UiHelper.RendererCallback {
    companion object {
        init {
            Utils.init()
        }

        /** Metres, in the file's own space. */
        private const val LEVER_RIGHT = -0.0062843f
        private const val LEVER_TRAVEL = 0.0038f
    }

    val turntable = Turntable()
    private val engine = Engine.create()
    private val renderer: Renderer = engine.createRenderer()
    private val scene: Scene = engine.createScene()
    private val view: View = engine.createView()
    private val cameraEntity = EntityManager.get().create()
    private val camera: Camera = engine.createCamera(cameraEntity)
    private val sun = EntityManager.get().create()
    private val ambient: IndirectLight
    private val uiHelper = UiHelper(UiHelper.ContextErrorPolicy.DONT_CHECK)
    private val displayHelper = DisplayHelper(context)
    private val materials = UbershaderProvider(engine)
    private val assetLoader = AssetLoader(engine, materials, EntityManager.get())
    private val resourceLoader = ResourceLoader(engine)
    private var asset: FilamentAsset? = null
    private var swapChain: SwapChain? = null
    private var textureView: TextureView? = null
    private val scope: CoroutineScope = MainScope()
    private var lastFrame = 0L
    private var running = false
    private var destroyed = false
    private var aspect = 1.6

    /**
     * The board's first frames have been drawn: they take longest, with everything still to be
     * readied for drawing, so it stays out of sight for those.
     */
    var drawn by mutableStateOf(false)
        private set
    private var frames = 0

    // What the board sweeps as it turns: a cylinder round the turntable's axis.
    private var radius = 0.71f
    private var low = -0.1f
    private var high = 0.1f
    private var centre = floatArrayOf(0f, 0f, 0f)
    private var unit = 1f

    private val frameCallback = object : Choreographer.FrameCallback {
        override fun doFrame(frameTimeNanos: Long) {
            if (!running || destroyed) return
            Choreographer.getInstance().postFrameCallback(this)
            val dt = if (lastFrame == 0L) 0f else ((frameTimeNanos - lastFrame) / 1e9f).coerceAtMost(0.1f)
            lastFrame = frameTimeNanos
            render(frameTimeNanos, dt)
        }
    }

    init {
        view.scene = scene
        view.camera = camera
        view.blendMode = View.BlendMode.TRANSLUCENT
        renderer.clearOptions = renderer.clearOptions.apply {
            clear = true
            setClearColor(0.0, 0.0, 0.0, 0.0)
        }
        camera.setExposure(16f, 1f / 125f, 100f)
        LightManager.Builder(LightManager.Type.DIRECTIONAL)
            .color(1f, 0.98f, 0.95f)
            .intensity(90_000f)
            .direction(0.35f, -1f, -0.55f)
            .castShadows(false)
            .build(engine, sun)
        scene.addEntity(sun)
        ambient = IndirectLight.Builder()
            .irradiance(1, floatArrayOf(1f, 1f, 1f))
            .intensity(32_000f)
            .build(engine)
        scene.indirectLight = ambient
        uiHelper.isOpaque = false
        uiHelper.renderCallback = this
    }

    fun attach(tv: TextureView): TextureView {
        textureView = tv
        tv.isOpaque = false
        uiHelper.attachTo(tv)
        if (asset == null) load()
        running = true
        lastFrame = 0L
        Choreographer.getInstance().postFrameCallback(frameCallback)
        return tv
    }

    private fun load() {
        scope.launch {
            val bytes = withContext(Dispatchers.IO) {
                context.assets.open("zboard_01.glb").use { it.readBytes() }
            }
            if (destroyed) return@launch
            val buffer = ByteBuffer.allocateDirect(bytes.size).order(ByteOrder.nativeOrder()).put(bytes)
            buffer.rewind()
            val a = assetLoader.createAsset(buffer) ?: return@launch
            resourceLoader.loadResources(a)
            a.releaseSourceData()
            asset = a
            measure(a)
            scene.addEntities(a.entities)
            frame()
        }
    }

    /** Sizes the model to a unit cube, stood on its edge, and measures the disc it sweeps. */
    private fun measure(a: FilamentAsset) {
        val box = a.boundingBox
        centre = box.center
        val half = box.halfExtent
        val extent = 2 * maxOf(half[0], half[1], half[2])
        unit = 1f / max(extent, 0.0001f)
        // Corners of the box, centred, scaled and stood up as `place` does.
        val stand = FloatArray(16)
        Matrix.setIdentityM(stand, 0)
        Matrix.scaleM(stand, 0, unit, unit, unit)
        Matrix.rotateM(stand, 0, -90f, 1f, 0f, 0f)
        Matrix.rotateM(stand, 0, 180f, 0f, 1f, 0f)
        var r = 0f
        var lo = Float.MAX_VALUE
        var hi = -Float.MAX_VALUE
        val p = FloatArray(4)
        for (sx in listOf(-1f, 1f)) for (sy in listOf(-1f, 1f)) for (sz in listOf(-1f, 1f)) {
            Matrix.multiplyMV(p, 0, stand, 0, floatArrayOf(sx * half[0], sy * half[1], sz * half[2], 1f), 0)
            r = max(r, hypot(p[0], p[2]))
            lo = min(lo, p[1])
            hi = max(hi, p[1])
        }
        radius = r
        low = lo
        high = hi
    }

    /** Stands the camera back just far enough that the whole swept disc stays in view. */
    private fun frame() {
        if (tour != null) {
            val (eye, target) = tour.camera.pose()
            camera.lookAt(
                eye.x.toDouble(), eye.y.toDouble(), eye.z.toDouble(), target.x.toDouble(), target.y.toDouble(), target.z.toDouble(),
                0.0, 1.0, 0.0,
            )
            camera.setProjection(Turntable.FOV, aspect, 0.01, 50.0, Camera.Fov.VERTICAL)
            return
        }
        val (eye, target) = turntable.frame(radius, low, high, aspect)
        camera.lookAt(eye[0], eye[1], eye[2], target[0], target[1], target[2], 0.0, 1.0, 0.0)
        camera.setProjection(Turntable.FOV, aspect, 0.01, 50.0, Camera.Fov.VERTICAL)
    }

    /**
     * The model's place: centred, a unit across, stood on its edge (the file is the board lying
     * flat, Y its normal), turned half a turn about its normal so the terminal blocks are along
     * the top, then turned on the turntable.
     */
    private fun place(a: FilamentAsset) {
        val m = FloatArray(16)
        Matrix.setIdentityM(m, 0)
        Matrix.rotateM(m, 0, Math.toDegrees(if (tour != null) Math.PI + tour.camera.turn else turntable.angle.toDouble()).toFloat(), 0f, 1f, 0f)
        Matrix.scaleM(m, 0, unit, unit, unit)
        Matrix.rotateM(m, 0, -90f, 1f, 0f, 0f)
        Matrix.rotateM(m, 0, Math.toDegrees(Turntable.BOARD_TURN.toDouble()).toFloat(), 0f, 1f, 0f)
        Matrix.translateM(m, 0, -centre[0], -centre[1], -centre[2])
        val tm = engine.transformManager
        tm.setTransform(tm.getInstance(a.root), m)
        if (tour == null) return
        slide(a, "SW1 lever", tour.powerLeft)
        slide(a, "SW5 lever", tour.outputLeft)
    }

    /**
     * Slides a switch's lever: 0 to the right, where the file has it, 1 to the left. It goes over
     * twice the real one's 1.6 mm, so that there's no mistaking which side it's on.
     */
    private fun slide(a: FilamentAsset, lever: String, left: Float) {
        val entity = a.getFirstEntityByName(lever)
        val tm = engine.transformManager
        val at = tm.getInstance(entity)
        if (entity == 0 || at == 0) return
        val m = tm.getTransform(at, FloatArray(16))
        m[12] = LEVER_RIGHT - LEVER_TRAVEL * left
        tm.setTransform(at, m)
    }

    private fun render(frameTimeNanos: Long, dt: Float) {
        if (!uiHelper.isReadyToRender) return
        if (tour != null) {
            tour.tick(dt)
            frame()
        } else {
            turntable.tick(dt)
        }
        asset?.let { place(it) }
        val chain = swapChain ?: return
        if (renderer.beginFrame(chain, frameTimeNanos)) {
            renderer.render(view)
            renderer.endFrame()
            if (asset != null && !drawn && ++frames == 4) drawn = true
        }
    }

    override fun onNativeWindowChanged(surface: Surface) {
        swapChain?.let { engine.destroySwapChain(it) }
        swapChain = engine.createSwapChain(surface, uiHelper.swapChainFlags)
        textureView?.display?.let { displayHelper.attach(renderer, it) }
    }

    override fun onDetachedFromSurface() {
        displayHelper.detach()
        swapChain?.let {
            engine.destroySwapChain(it)
            engine.flushAndWait()
        }
        swapChain = null
    }

    override fun onResized(width: Int, height: Int) {
        view.viewport = Viewport(0, 0, width, height)
        aspect = width.toDouble() / max(1, height)
        frame()
    }

    fun destroy() {
        if (destroyed) return
        destroyed = true
        running = false
        Choreographer.getInstance().removeFrameCallback(frameCallback)
        scope.cancel()
        uiHelper.detach()
        asset?.let {
            scene.removeEntities(it.entities)
            assetLoader.destroyAsset(it)
        }
        asset = null
        materials.destroyMaterials()
        materials.destroy()
        assetLoader.destroy()
        resourceLoader.destroy()
        engine.destroyEntity(sun)
        engine.destroyIndirectLight(ambient)
        engine.destroyRenderer(renderer)
        engine.destroyView(view)
        engine.destroyScene(scene)
        engine.destroyCameraComponent(cameraEntity)
        EntityManager.get().destroy(cameraEntity)
        EntityManager.get().destroy(sun)
        engine.destroy()
    }
}
