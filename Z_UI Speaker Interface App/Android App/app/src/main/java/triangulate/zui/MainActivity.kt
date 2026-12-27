// The one screen: the root view, in the phone's light or dark palette, edge to edge.
package triangulate.zui

import android.app.Activity
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.window.layout.FoldingFeature
import androidx.window.layout.WindowInfoTracker
import androidx.window.layout.WindowLayoutInfo
import kotlinx.coroutines.launch
import triangulate.zui.design.DuoEmulation
import triangulate.zui.design.FoldInfo
import triangulate.zui.design.Foldable
import triangulate.zui.design.Haptics
import triangulate.zui.design.LaunchOptions
import triangulate.zui.design.LocalHaptics
import triangulate.zui.design.LocalPalette
import triangulate.zui.design.Palette
import triangulate.zui.design.ZFont
import triangulate.zui.model.Permissions
import triangulate.zui.ui.DuoFrame
import triangulate.zui.ui.RootView

class MainActivity : ComponentActivity() {
    /** Permission requests, one system prompt at a time. */
    private val queue = ArrayDeque<Pair<Array<String>, (Boolean) -> Unit>>()
    private var asking = false
    private val ask = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { result ->
        val (_, done) = queue.removeFirstOrNull() ?: return@registerForActivityResult
        asking = false
        done(result.isNotEmpty() && result.values.all { it })
        next()
    }

    private var fold by mutableStateOf(FoldInfo())
    private var foldable by mutableStateOf(false)

    override fun onCreate(savedInstanceState: Bundle?) {
        LaunchOptions.load(intent)
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        window.isNavigationBarContrastEnforced = false
        Permissions.asker = { perms, done ->
            queue.addLast(perms to done)
            next()
        }
        foldable = Foldable.isFoldable(this)
        val store = (application as ZApp).store
        val haptics = Haptics(this)

        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                WindowInfoTracker.getOrCreate(this@MainActivity)
                    .windowLayoutInfo(this@MainActivity)
                    .collect { fold = read(it) }
            }
        }

        setContent {
            val light = !isSystemInDarkTheme()
            val emulation = remember { DuoEmulation.launch }
            // Edge to edge: dark mode on a phone, and always on a foldable, as on the iPhone Duo.
            SystemBars(edgeToEdge = !light || foldable || emulation != null, light = light)
            CompositionLocalProvider(
                LocalPalette provides if (light) Palette.Light else Palette.Dark,
                // The type goes a step heavier on white, where thin strokes look thinner.
                ZFont.LocalHeavy provides (light && !LaunchOptions.plainLight),
                LocalHaptics provides haptics,
            ) {
                if (emulation != null) {
                    DuoFrame(emulation) { RootView(store, fold, foldable, emulation) }
                } else {
                    RootView(store, fold, foldable, null)
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        val store = (application as ZApp).store
        store.liveUpdate.opened()
        store.updates.appOpened()
    }

    override fun onStop() {
        (application as ZApp).store.liveUpdate.closed()
        super.onStop()
    }

    override fun onResume() {
        super.onResume()
        // Notification access may have just been allowed in Settings.
        if (!LaunchOptions.demoTrack) (application as ZApp).store.phone.start()
    }

    override fun onDestroy() {
        if (isFinishing) Permissions.asker = null
        super.onDestroy()
    }

    private fun next() {
        if (asking) return
        val (perms, _) = queue.firstOrNull() ?: return
        asking = true
        ask.launch(perms)
    }

    /** The fold, in dp. A fold reported at all means the inner display is showing. */
    private fun read(info: WindowLayoutInfo): FoldInfo {
        val f = info.displayFeatures.filterIsInstance<FoldingFeature>().firstOrNull() ?: return FoldInfo()
        if (!foldable) {
            Foldable.sawFold(this)
            foldable = true
        }
        val d = resources.displayMetrics.density
        val b = f.bounds
        return FoldInfo(
            present = true,
            half = f.state == FoldingFeature.State.HALF_OPENED,
            bounds = Rect(b.left / d, b.top / d, b.right / d, b.bottom / d),
            vertical = f.orientation == FoldingFeature.Orientation.VERTICAL,
        )
    }
}

/**
 * The status bar stays, with icons that suit the palette. The navigation bar hides where the
 * layout runs to the screen's edges (a swipe from the edge brings it back for a moment).
 */
@Composable
private fun SystemBars(edgeToEdge: Boolean, light: Boolean) {
    val view = LocalView.current
    LaunchedEffect(edgeToEdge, light) {
        val window = (view.context as Activity).window
        val c = WindowCompat.getInsetsController(window, view)
        c.isAppearanceLightStatusBars = light
        c.isAppearanceLightNavigationBars = light
        c.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        if (edgeToEdge) c.hide(WindowInsetsCompat.Type.navigationBars()) else c.show(WindowInsetsCompat.Type.navigationBars())
    }
}
