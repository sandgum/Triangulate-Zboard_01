// The board picker and room correction, as sheets over the cards (DeviceSheet.swift, RoomSheet.swift),
// and the strip that says how a firmware update is going.
package triangulate.zui.ui

import android.content.Intent
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.Crossfade
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.absoluteOffset
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.requiredSize
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.layout
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.LineBreak
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.DpOffset
import androidx.compose.ui.unit.dp
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlinx.coroutines.delay
import triangulate.zui.design.Axis
import triangulate.zui.design.Haptics
import triangulate.zui.design.Insets
import triangulate.zui.design.Kicker
import triangulate.zui.design.LaunchOptions
import triangulate.zui.design.LocalBackdrop
import triangulate.zui.design.LocalHaptics
import triangulate.zui.design.MenuRow
import triangulate.zui.design.MiniSwitch
import triangulate.zui.design.PressButton
import triangulate.zui.design.StatusDot
import triangulate.zui.design.Symbol
import triangulate.zui.design.SymbolIcon
import triangulate.zui.design.TickRow
import triangulate.zui.design.TickRowDefaults
import triangulate.zui.design.Z
import triangulate.zui.design.ZFont
import triangulate.zui.design.capsuleWell
import triangulate.zui.design.glass
import triangulate.zui.design.rememberDisplayInfo
import triangulate.zui.design.rememberPlainBackdrop
import triangulate.zui.model.BoardState
import triangulate.zui.model.ClampNotes
import triangulate.zui.model.DriverLevel
import triangulate.zui.model.BoardStore
import triangulate.zui.model.ChannelMode
import triangulate.zui.model.FirmwareUpdates
import triangulate.zui.model.InputSource
import triangulate.zui.model.LinkStatus
import triangulate.zui.model.MusicLink
import triangulate.zui.model.ResponseCurve
import triangulate.zui.model.RoomCalibration

/**
 * A sheet in the app's colours, with a grabber. `medium`: it opens half up first, as on iOS,
 * where that's tall enough. The content gets the whole sheet as it stands, its size and what the
 * system keeps clear of in it, and is laid out again as the sheet is pulled up or down.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Suppress("DEPRECATION")
@Composable
private fun ZSheet(onDismiss: () -> Unit, medium: Boolean = false, content: @Composable (Size, Insets) -> Unit) {
    val z = Z.colors
    val window = LocalWindowInfo.current.containerDpSize
    val halves = medium && window.height.value >= HALF_FROM
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = !halves)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = state,
        containerColor = z.shell,
        contentColor = z.ink,
        scrimColor = z.shade(0.5f, 0.25f),
        dragHandle = { Box(Modifier.padding(top = 6.dp, bottom = 4.dp).size(36.dp, 4.dp).background(z.dim, CircleShape)) },
        contentWindowInsets = { WindowInsets(0) },
        content = {
            val safe = rememberDisplayInfo().safe
            BoxWithConstraints(
                Modifier.layout { measurable, constraints ->
                    // The sheet stops under the status bar. Half up, only its upper part is on
                    // the screen, and the content fits that; going away, it slides out as it is.
                    val top = (safe.top * density).roundToInt()
                    val whole = constraints.maxHeight - top
                    val least = if (halves) (constraints.maxHeight - 14.dp.roundToPx()) / 2 else whole
                    val offset = runCatching { state.requireOffset() }.getOrNull()
                    val seen = if (offset == null) least else (constraints.maxHeight - offset.roundToInt()).coerceIn(least, whole)
                    val p = measurable.measure(Constraints.fixed(constraints.maxWidth, seen))
                    layout(p.width, whole) { p.place(0, 0) }
                },
            ) {
                // A sheet narrower than the screen stands clear of its sides already.
                val beside = (window.width - maxWidth).value / 2
                val inset = Insets(
                    leading = max(0f, safe.leading - beside), trailing = max(0f, safe.trailing - beside), bottom = safe.bottom,
                )
                // The buttons' glass shows the sheet under it.
                CompositionLocalProvider(LocalBackdrop provides rememberPlainBackdrop(z.shell)) {
                    content(Size(maxWidth.value, maxHeight.value), inset)
                }
            }
        },
    )
}

/** A window shorter than this has no room for half a sheet. */
private const val HALF_FROM = 600f

/** The buttons at a sheet's foot: concentric with the display's bottom corners, 24 points in from them. */
@Composable
private fun footShape(): RoundedCornerShape {
    val corners = rememberDisplayInfo().corners
    val r = max(16f, (corners?.let { max(it.bottomLeft, it.bottomRight) } ?: 0f) - 24)
    return RoundedCornerShape(r.dp)
}

@Composable
private fun RowScope.FootButton(title: String, primary: Boolean = false, enabled: Boolean = true, action: () -> Unit) {
    val z = Z.colors
    val shape = footShape()
    PressButton(
        action,
        Modifier
            .weight(1f)
            .heightIn(min = 52.dp)
            .glass(shape, z)
            .then(if (primary) Modifier.background(z.ink, shape) else Modifier),
        scale = 0.97f,
        enabled = enabled,
    ) {
        Text(
            title, style = ZFont.inter(15f), color = (if (primary) z.page else z.ink).copy(alpha = if (enabled) 1f else 0.4f),
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun SheetTitle(title: String, subtitle: String) {
    val z = Z.colors
    Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(title, style = ZFont.orbitron(16f, 2.4f), color = z.ink)
        Crossfade(subtitle, animationSpec = tween(300), label = "subtitle") {
            Text(it, style = ZFont.small(11f), color = z.muted, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
        }
    }
}

// MARK: - Boards

/** Find and connect to a board, and keep its firmware up to date. The board's own 3D model has most of the sheet. */
@Composable
fun DeviceSheet(store: BoardStore, onDismiss: () -> Unit) {
    val haptics = LocalHaptics.current
    val connected = store.status == LinkStatus.Connected
    var wasConnected by remember { mutableStateOf(connected) }
    LaunchedEffect(connected) {
        if (connected && !wasConnected) haptics?.play(Haptics.Kind.Success)
        wasConnected = connected
    }
    DisposableEffect(Unit) { onDispose { if (store.isScanning) store.stopScan() } }
    // The user asked for a check: its answer shows for a moment.
    var asked by remember { mutableIntStateOf(0) }
    LaunchedEffect(asked) {
        if (asked == 0) return@LaunchedEffect
        delay(6000)
        asked = 0
    }
    var controls by remember { mutableFloatStateOf(Z.rowHeight.value) }
    val shown by animateFloatAsState(controls, tween(350), label = "controls")
    val density = LocalDensity.current.density
    ZSheet(onDismiss, medium = true) { size, inset ->
        val place = SheetPlaces.of(size, inset, shown)
        BoardModelView(
            Modifier.absoluteOffset(place.model.left.dp, place.model.top.dp).requiredSize(place.model.width.dp, place.model.height.dp),
        )
        val c = place.controls
        if (place.beside) {
            // Beside the model: the name level with the board, and the buttons at the sheet's foot.
            Column(
                Modifier.absoluteOffset(c.left.dp, c.top.dp).requiredSize(c.width.dp, c.height.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                Column(
                    Modifier.weight(1f).fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(14.dp, Alignment.CenterVertically),
                ) {
                    BoardTitle(store)
                    SheetNews(store, asked > 0)
                    Boards(store, Modifier.weight(1f, fill = false))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    MainButton(store, Modifier.weight(1f))
                    MoreButton(store, onDismiss) { asked += 1 }
                }
            }
        } else {
            // Under it: the name and the buttons in one row, with news above it.
            Box(Modifier.fillMaxSize().padding(bottom = SheetPlaces.foot(inset).dp), contentAlignment = Alignment.BottomCenter) {
                Column(
                    Modifier.width(c.width.dp).onSizeChanged { controls = it.height / density },
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    SheetNews(store, asked > 0)
                    Boards(store)
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        BoardTitle(store, Modifier.weight(1f))
                        MainButton(store)
                        MoreButton(store, onDismiss) { asked += 1 }
                    }
                }
            }
        }
    }
}

/**
 * Where the board sheet puts its model and its controls. The model gets everything the controls
 * don't need, out to the sheet's edges; they go beside it where that leaves it clearly bigger.
 */
private data class SheetPlaces(val beside: Boolean, val model: Rect, val controls: Rect) {
    companion object {
        /** The controls' distance from the sheet's edges. */
        const val MARGIN = 24f
        private const val GAP = 8f

        /** The room under the controls: the margin, or clear of the navigation bar where it shows. */
        fun foot(inset: Insets): Float = max(MARGIN, inset.bottom + 8)

        /** `height`: how tall the controls are under the model. */
        fun of(size: Size, inset: Insets, height: Float): SheetPlaces {
            val w = size.width
            val h = size.height
            val foot = foot(inset)
            val column = min(300f, max(236f, w * 0.36f))
            // The controls go on the side with nothing in its way: a camera is on the other.
            val right = inset.leading >= inset.trailing
            val taken = column + MARGIN + if (right) inset.trailing else inset.leading
            val side = Size(max(80f, w - taken), h - GAP)
            // Judged with nothing extra showing, so an update coming in doesn't move everything.
            val usual = h - GAP - Z.rowHeight.value - foot
            val beside = Turntable.boardWidth(side.width, side.height) > 1.1f * Turntable.boardWidth(w, usual)
            return if (beside) SheetPlaces(
                true,
                Rect(Offset(if (right) 0f else taken, 0f), side),
                Rect(Offset(if (right) w - taken else taken - column, MARGIN - GAP), Size(column, h - MARGIN + GAP - foot)),
            ) else SheetPlaces(
                false,
                Rect(0f, 0f, w, max(80f, h - GAP - height - foot)),
                Rect(MARGIN, h - foot - height, w - MARGIN, h - foot),
            )
        }
    }
}

@Composable
private fun BoardTitle(store: BoardStore, modifier: Modifier = Modifier) {
    val z = Z.colors
    val connected = store.status == LinkStatus.Connected
    val note = store.bluetoothNote
    val subtitle = when {
        store.isScanning -> "Looking for boards…"
        note != null && !connected -> if (store.status == LinkStatus.Demo) "$note · demo board" else note
        else -> when (store.status) {
            LinkStatus.Demo -> "Demo · no board connected"
            LinkStatus.Connecting -> "Connecting…"
            // Two connections: the app's own, and the music's, which can be another device's.
            LinkStatus.Connected -> if (store.state.music == null) "Connected · ${store.state.firmware}" else {
                val music = when {
                    !store.state.isOn -> "The board is off"
                    store.state.input == InputSource.Bluetooth -> "Music: " + store.musicSource
                    else -> "Playing: " + store.state.input.title
                }
                "Control: this phone · ${store.state.firmware}\n$music"
            }
            LinkStatus.Offline -> "Offline · out of range"
        }
    }
    Column(modifier.semantics(mergeDescendants = true) {}, verticalArrangement = Arrangement.spacedBy(5.dp)) {
        val style = ZFont.orbitron(16f, 1.6f)
        Text(
            store.state.name, style = style, color = z.ink, maxLines = 1, softWrap = false,
            autoSize = TextAutoSize.StepBased(ZFont.fixed(11f), ZFont.fixed(16f), ZFont.fixed(0.5f)),
        )
        Crossfade(subtitle, animationSpec = tween(300), label = "subtitle") {
            Text(it, style = ZFont.small(11f), color = z.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
    }
}

/** The board's firmware: an update, or the answer to a check. */
@Composable
private fun SheetNews(store: BoardStore, asked: Boolean) {
    val z = Z.colors
    if (store.updates.words != null || store.musicMissing != null && !asked) {
        val shape = RoundedCornerShape(Z.rowHeight / 2)
        News(
            store,
            Modifier
                .fillMaxWidth()
                .background(z.ink.copy(alpha = 0.06f), shape)
                .border(1.dp, z.ink.copy(alpha = 0.12f), shape)
                .padding(horizontal = Z.rowTextInset, vertical = 10.dp),
        )
    } else if (asked) {
        Crossfade(store.updates.checkNote, animationSpec = tween(300), label = "check") {
            Text(it, style = ZFont.small(11f), color = z.muted)
        }
    }
}

/** Boards nearby, other than the one that's connected. */
@Composable
private fun Boards(store: BoardStore, modifier: Modifier = Modifier) {
    val z = Z.colors
    val connected = store.status == LinkStatus.Connected
    val others = store.discovered.filter { !connected || it.id != store.connectedID }
    if (others.isEmpty()) return
    val row = 48
    val gap = 8
    // Two at a time; more scroll, the next one showing that there are.
    Column(
        modifier
            .fillMaxWidth()
            .heightIn(max = ((row + gap) * min(2.5f, others.size.toFloat()) - gap).dp)
            .verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(gap.dp),
    ) {
        for (board in others) {
            PressButton(
                { store.connect(board) }, Modifier.fillMaxWidth().height(row.dp).capsuleWell(z), scale = 0.97f,
                enabled = !store.updates.phase.isBusy,
            ) {
                Row(
                    Modifier.fillMaxWidth().padding(horizontal = 18.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    StatusDot(on = false, pulsing = store.status == LinkStatus.Connecting)
                    Text(board.name, Modifier.weight(1f), style = ZFont.inter(15f), color = z.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text("${board.rssi} dBm", style = ZFont.small(10f), color = z.muted)
                }
            }
        }
    }
}

@Composable
private fun MainButton(store: BoardStore, modifier: Modifier = Modifier) {
    val z = Z.colors
    val connected = store.status == LinkStatus.Connected
    val enabled = !store.updates.phase.isBusy
    PressButton(
        {
            if (store.isScanning) store.stopScan()
            else if (connected) store.disconnect()
            else store.scan()
        },
        modifier.height(Z.rowHeight).glass(footShape(), z).padding(horizontal = 20.dp),
        scale = 0.97f, enabled = enabled,
    ) {
        Text(
            if (store.isScanning) "Stop" else if (connected) "Disconnect" else "Find boards",
            style = ZFont.inter(15f), color = z.ink.copy(alpha = if (enabled) 1f else 0.4f), maxLines = 1, softWrap = false,
        )
    }
}

/** Everything that isn't needed often. */
@Composable
private fun MoreButton(store: BoardStore, onClose: () -> Unit, onCheck: () -> Unit) {
    val z = Z.colors
    val firmware = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) store.updates.install(uri)
    }
    var open by remember { mutableStateOf(LaunchOptions.moreMenu) }
    val enabled = !store.updates.phase.isBusy
    val connected = store.status == LinkStatus.Connected
    fun pick(action: () -> Unit): () -> Unit = {
        open = false
        action()
    }
    Box {
        PressButton(
            { open = true },
            Modifier.size(Z.rowHeight).glass(footShape(), z).semantics { contentDescription = "More" },
            scale = 0.97f, enabled = enabled,
        ) { SymbolIcon(Symbol.More, z.ink.copy(alpha = if (enabled) 1f else 0.4f), 20.dp) }
        DropdownMenu(
            open, { open = false }, offset = DpOffset(0.dp, (-8).dp), shape = RoundedCornerShape(24.dp),
            containerColor = z.wheel, border = BorderStroke(1.dp, z.ink.copy(alpha = 0.12f)),
        ) {
            if (connected) MoreItem("Find other boards", pick { store.scan() })
            if (store.status != LinkStatus.Demo && !connected) MoreItem("Use the demo board", pick { store.startDemo() })
            MoreItem("Setup guide", pick {
                onClose()
                store.openGuide()
            })
            Kicker("Show the board", Modifier.padding(start = 20.dp, top = 12.dp, bottom = 6.dp))
            // Android 16 brought the chip.
            if (Build.VERSION.SDK_INT >= 36) {
                MoreItem("In the status bar", { store.inStatusBar = !store.inStatusBar }) { MiniSwitch(store.inStatusBar) }
            }
            MoreItem("On the lock screen", { store.onLockScreen = !store.onLockScreen }) { MiniSwitch(store.onLockScreen) }
            Kicker("Firmware", Modifier.padding(start = 20.dp, top = 12.dp, bottom = 6.dp))
            MoreItem("Check for updates", pick {
                onCheck()
                store.updates.check()
            })
            MoreItem("Update automatically", { store.updates.automatic = !store.updates.automatic }) { MiniSwitch(store.updates.automatic) }
            if (connected) MoreItem("Choose a file…", pick { firmware.launch(arrayOf("*/*")) })
        }
    }
}

@Composable
private fun MoreItem(title: String, action: () -> Unit, trailing: (@Composable () -> Unit)? = null) {
    DropdownMenuItem(
        { Text(title, style = ZFont.inter(15f), color = Z.colors.ink) }, action, trailingIcon = trailing,
        contentPadding = PaddingValues(horizontal = 20.dp),
    )
}

/** The firmware's news, or else whose music the board has: in the banner and in the board sheet. */
@Composable
fun News(store: BoardStore, modifier: Modifier = Modifier) {
    // On its way out it stays what it was.
    val music = remember { booleanArrayOf(false) }
    if (store.updates.words != null) music[0] = false else if (store.musicMissing != null) music[0] = true
    if (music[0]) MusicStrip(store, modifier) else UpdateStrip(store.updates, modifier)
}

/** The music went over the board's current limit, and the board lowered the speakers' levels for it. */
@Composable
fun ClampStrip(note: ClampNotes.Note, state: BoardState, modifier: Modifier = Modifier) {
    val z = Z.colors
    val playing = state.playing
    val levels = playing.map { state.level(it) }
    val now = when {
        playing.size == 1 -> "${playing[0].title} now plays at ${DriverLevel.text(levels[0])}."
        levels[0] == levels[1] -> "Both speakers now play at ${DriverLevel.text(levels[0])}."
        else -> "Speaker A now plays at ${DriverLevel.text(levels[0])} and Speaker B at ${DriverLevel.text(levels[1])}."
    }
    val (title, detail) = when (note) {
        ClampNotes.Note.Clamped -> "Driver levels automatically clamped" to "Your music went over the board’s current limit. $now"
        ClampNotes.Note.Further -> "Further volume increase will continue to clamp the levels" to now
    }
    Column(
        modifier.semantics(mergeDescendants = true) { liveRegion = LiveRegionMode.Polite },
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text(title, style = ZFont.inter(15f).copy(lineBreak = LineBreak.Heading), color = z.ink)
        Text(detail, style = ZFont.plain(13f), color = z.ink.copy(alpha = 0.75f))
    }
}

/**
 * Z_UI controls the board, but the music that the board plays isn't this phone's: whose it is, and
 * what to do about it.
 */
@Composable
private fun MusicStrip(store: BoardStore, modifier: Modifier = Modifier) {
    val z = Z.colors
    val context = LocalContext.current
    val who = store.musicSource
    val last = remember { arrayOf(MusicLink.Off) }
    val link = store.musicMissing?.also { last[0] = it } ?: last[0]
    val (title, detail) = when (link) {
        MusicLink.Other -> "The music is from $who" to
            "This phone only controls the board. Disconnect ${if (who == "Another device") "the other device" else who} to play from here."
        MusicLink.Pair -> "Music isn’t connected yet" to
            "Choose ${store.state.name} in this phone’s Bluetooth settings. After that it connects by itself."
        MusicLink.Joining -> "Connecting this phone’s music" to "Z_UI already controls the board."
        MusicLink.Off, MusicLink.This -> "Music isn’t connected" to
            "This phone controls the board, but its music plays somewhere else."
    }
    Row(
        modifier.semantics(mergeDescendants = true) {},
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(title, style = ZFont.inter(15f), color = z.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(detail, style = ZFont.plain(13f), color = z.ink.copy(alpha = 0.75f))
        }
        val action = when (link) {
            MusicLink.Off -> "Connect"
            MusicLink.Pair -> "Settings"
            else -> return@Row
        }
        PressButton({
            if (link == MusicLink.Off) store.linkMusic()
            else runCatching { context.startActivity(Intent(Settings.ACTION_BLUETOOTH_SETTINGS)) }
        }, Modifier.height(32.dp).background(z.ink, CircleShape).padding(horizontal = 14.dp)) {
            Text(action, style = ZFont.inter(14f), color = z.page, maxLines = 1, softWrap = false)
        }
    }
}

/** How the board's firmware update is going: in the banner over the card, and in the board sheet. */
@Composable
private fun UpdateStrip(updates: FirmwareUpdates, modifier: Modifier = Modifier) {
    val z = Z.colors
    // On its way out it says what it last said.
    val last = remember { arrayOfNulls<FirmwareUpdates.Words>(1) }
    val words = updates.words?.also { last[0] = it } ?: last[0] ?: return
    Column(modifier.semantics(mergeDescendants = true) {}, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(words.title, style = ZFont.inter(15f), color = z.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(words.detail, style = ZFont.small(11f), color = z.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
            words.action?.let { action ->
                PressButton({ updates.install() }, Modifier.height(32.dp).background(z.ink, CircleShape).padding(horizontal = 14.dp)) {
                    Text(action, style = ZFont.inter(14f), color = z.page, maxLines = 1, softWrap = false)
                }
            }
        }
        (updates.phase as? FirmwareUpdates.Phase.Installing)?.let {
            TickRow((it.share * TickRowDefaults.STANDARD).roundToInt(), animated = false)
        }
    }
}

/** Says that there's a click wheel behind the card, and where to push the card back from for it. */
@Composable
fun WheelHint(push: Axis, modifier: Modifier = Modifier) {
    val z = Z.colors
    Row(
        modifier.semantics(mergeDescendants = true) { liveRegion = LiveRegionMode.Polite },
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Box(Modifier.size(32.dp).background(z.ink, CircleShape), contentAlignment = Alignment.Center) {
            Canvas(Modifier.size(14.dp).graphicsLayer { rotationZ = if (push == Axis.Vertical) 0f else -90f }) {
                val w = size.width
                val path = Path()
                path.moveTo(w * 0.5f, w * 0.95f)
                path.lineTo(w * 0.5f, w * 0.05f)
                path.moveTo(w * 0.12f, w * 0.43f)
                path.lineTo(w * 0.5f, w * 0.05f)
                path.lineTo(w * 0.88f, w * 0.43f)
                drawPath(path, z.page, style = Stroke(2.2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
            }
        }
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("Click wheel navigation", style = ZFont.inter(15f), color = z.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(
                if (push == Axis.Vertical) "Drag this card’s bottom bar up." else "Drag this card’s right-hand bar left.",
                style = ZFont.plain(15f), color = z.ink.copy(alpha = 0.75f),
            )
        }
    }
}

// MARK: - Room correction

/**
 * Room correction, opened from the EQ card's Room key: measure the board in its room with the
 * phone's microphone, and keep a correction underneath the graphic EQ.
 */
@Composable
fun RoomSheet(store: BoardStore, onDismiss: () -> Unit) {
    val z = Z.colors
    val context = LocalContext.current
    val haptics = LocalHaptics.current
    val session = remember { RoomCalibration(context) }
    var confirmingRemove by remember { mutableStateOf(false) }
    val phase = session.phase

    LaunchedEffect(Unit) { if (LaunchOptions.roomAutoStart) session.start(store) }
    LaunchedEffect(phase) {
        when (phase) {
            RoomCalibration.Phase.Finished -> haptics?.play(Haptics.Kind.Success)
            is RoomCalibration.Phase.Failed -> haptics?.play(Haptics.Kind.Error)
            else -> Unit
        }
    }
    DisposableEffect(Unit) {
        onDispose {
            // Closing the sheet stops a run, and a result not kept is dropped from the board.
            if (session.isRunning) session.cancel(store)
            else if (session.result != null && !session.kept) session.discard(store)
        }
    }

    val subtitle = when {
        store.isDemo -> "Demo board · a made-up room, no microphone"
        !store.state.canCalibrate -> "This board's firmware can't measure yet"
        !store.state.calStored -> "Not calibrated"
        store.state.calOn -> "In use · under your EQ"
        else -> "Bypassed"
    }

    ZSheet(onDismiss) { _, inset ->
        Column(
            Modifier.fillMaxSize().padding(
                start = (24 + inset.leading).dp, top = 18.dp, end = (24 + inset.trailing).dp, bottom = SheetPlaces.foot(inset).dp,
            ),
            verticalArrangement = Arrangement.spacedBy(18.dp),
        ) {
            SheetTitle("ROOM CORRECTION", subtitle)
            // A short sheet (a phone on its side, a folded one) doesn't hold it all: it scrolls.
            Box(Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState())) {
                AnimatedContent(
                    phase::class to session.kept,
                    transitionSpec = { (fadeIn(tween(350)) + scaleIn(tween(350), 0.97f)) togetherWith fadeOut(tween(350)) },
                    label = "room",
                ) { RoomContent(store, session) }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                when (phase) {
                    RoomCalibration.Phase.Idle -> {
                        if (store.state.calStored) FootButton("Remove") { confirmingRemove = true }
                        FootButton(
                            if (store.state.calStored) "Measure again" else "Start measuring", primary = true,
                            enabled = store.isDemo || store.state.canCalibrate,
                        ) { session.start(store) }
                    }
                    is RoomCalibration.Phase.Sweeping -> FootButton("Cancel") { session.cancel(store) }
                    is RoomCalibration.Phase.Failed -> FootButton("Try again", primary = true) { session.start(store) }
                    RoomCalibration.Phase.Finished -> if (session.kept) {
                        FootButton("Done", primary = true) { session.reset() }
                    } else {
                        FootButton("Discard") { session.discard(store) }
                        FootButton("Keep", primary = true) { session.keep(store) }
                    }
                }
            }
        }
    }

    if (confirmingRemove) {
        AlertDialog(
            onDismissRequest = { confirmingRemove = false },
            containerColor = z.shell,
            titleContentColor = z.ink,
            textContentColor = z.muted,
            title = { Text("Remove the room correction?", style = ZFont.inter(17f)) },
            text = { Text("The board goes back to its uncorrected sound. Your EQ isn't affected.", style = ZFont.plain(16f)) },
            confirmButton = {
                TextButton({
                    confirmingRemove = false
                    store.removeCalibration()
                }) { Text("Remove", style = ZFont.inter(15f), color = androidx.compose.ui.graphics.Color(0xFFFF453A)) }
            },
            dismissButton = {
                TextButton({ confirmingRemove = false }) { Text("Cancel", style = ZFont.inter(15f), color = z.ink) }
            },
        )
    }
}

/** Asked before leaving two-way: the other modes play bass on speaker B, which can burn out a tweeter. */
@Composable
fun LeaveTwoWayDialog(store: BoardStore, onClose: () -> Unit) {
    val z = Z.colors
    AlertDialog(
        onDismissRequest = onClose,
        containerColor = z.shell,
        titleContentColor = z.ink,
        textContentColor = z.muted,
        title = { Text("Is a tweeter on Speaker B?", style = ZFont.inter(17f)) },
        text = {
            Text(
                "The other modes send it bass, which can burn it out. Disconnect the tweeter first.",
                style = ZFont.plain(16f),
            )
        },
        confirmButton = {
            TextButton({
                onClose()
                store.select(ChannelMode.Stereo)
            }) { Text("Switch to Stereo", style = ZFont.inter(15f), color = androidx.compose.ui.graphics.Color(0xFFFF453A)) }
        },
        dismissButton = {
            TextButton(onClose) { Text("Stay in 2-way", style = ZFont.inter(15f), color = z.ink) }
        },
    )
}

@Composable
private fun RoomContent(store: BoardStore, session: RoomCalibration) {
    val z = Z.colors
    when (val phase = session.phase) {
        RoomCalibration.Phase.Idle -> Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            if (store.state.calStored) {
                PressButton(
                    { store.setCalibration(!store.state.calOn) },
                    Modifier.fillMaxWidth().capsuleWell(z).semantics {
                        stateDescription = if (store.state.calOn) "On" else "Off"
                    },
                    scale = 0.98f,
                ) {
                    MenuRow("Use room correction", 0.0) { MiniSwitch(store.state.calOn) }
                }
            }
            Column(Modifier.padding(horizontal = Z.rowTextInset), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Step(1, "Set the volume where you usually listen.")
                Step(2, "Hold the phone where you sit, its bottom edge toward the board.")
                Step(3, "Stay quiet. The board plays three sweeps, about ${(3 * session.stepSeconds(store)).roundToInt()} seconds in all.")
            }
            Note(
                "Music pauses and your EQ is bypassed during the sweeps, so only the speaker and the room are measured. " +
                    "The correction then sits underneath the EQ: your bands and presets start from a flat response.",
            )
        }
        is RoomCalibration.Phase.Sweeping -> Column(
            Modifier.fillMaxWidth().padding(horizontal = Z.rowTextInset),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Crossfade(phase.title, animationSpec = tween(250), label = "step") { Text(it, style = ZFont.inter(17f), color = z.ink) }
            val now by produceState(android.os.SystemClock.uptimeMillis()) {
                while (true) {
                    delay(100)
                    value = android.os.SystemClock.uptimeMillis()
                }
            }
            val length = session.stepSeconds(store)
            val into = session.sweepStarted?.let { min(1.0, (now - it) / 1000.0 / length) } ?: 0.0
            val progress = (phase.step - 1 + into) / RoomCalibration.SWEEP_COUNT
            TickRow((progress * TickRowDefaults.STANDARD).roundToInt())
            Text(
                "Sweep ${phase.step} of ${RoomCalibration.SWEEP_COUNT}. Keep the phone still and the room quiet.",
                style = ZFont.small(11f), color = z.muted,
            )
        }
        is RoomCalibration.Phase.Failed -> Row(
            Modifier.fillMaxWidth().padding(horizontal = Z.rowTextInset),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            SymbolIcon(Symbol.Warning, z.ink, 15.dp, Modifier.padding(top = 2.dp))
            Text(phase.message, style = ZFont.plain(15f), color = z.ink)
        }
        RoomCalibration.Phase.Finished -> {
            val before = session.before
            val result = session.result
            if (before != null && result != null) {
                Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    ResponseChart(before, session.after, result.band)
                    Column {
                        Stat("Before", session.flatnessBefore?.let { "±%.1f dB".format(it.rms) } ?: "–", lit = false)
                        Stat("After, measured", session.flatnessAfter?.let { "±%.1f dB".format(it.rms) } ?: "–", lit = true)
                        Stat("Level trim", "%+.1f dB".format(result.preampDB), lit = false)
                    }
                    val n = result.filters.size
                    Note(
                        "Average unevenness from ${hz(result.band.start)} to ${hz(result.band.endInclusive)}, with $n filter" +
                            (if (n == 1) "" else "s") + ". “After” comes from a sweep played through the correction, " +
                            "not a prediction. Bass below 120 Hz is only ever cut, never boosted, and the trim keeps the board as loud as before.",
                    )
                    AnimatedVisibility(session.kept, enter = fadeIn(), exit = fadeOut()) {
                        Row(
                            Modifier.padding(horizontal = Z.rowTextInset),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            SymbolIcon(Symbol.Check, z.ink, 17.dp)
                            Text("Kept on the board, under your EQ", style = ZFont.plain(15f), color = z.ink)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Step(n: Int, text: String) {
    val z = Z.colors
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Box(Modifier.size(20.dp).background(z.ink, CircleShape), contentAlignment = Alignment.Center) {
            Text("$n", style = ZFont.small(11f), color = z.page)
        }
        Text(text, style = ZFont.plain(15f), color = z.ink)
    }
}

@Composable
private fun Note(text: String) {
    val z = Z.colors
    Text(
        text, Modifier.padding(horizontal = Z.rowTextInset),
        style = ZFont.small(10f).copy(lineHeight = ZFont.fixed(17f)), color = z.dim,
    )
}

@Composable
private fun Stat(title: String, value: String, lit: Boolean) {
    val z = Z.colors
    Row(
        Modifier.fillMaxWidth().height(36.dp).padding(horizontal = Z.rowTextInset),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Box(Modifier.size(14.dp, if (lit) 3.dp else 2.dp).background(if (lit) z.ink else z.muted, CircleShape))
        Text(title, Modifier.weight(1f), style = ZFont.plain(15f), color = if (lit) z.ink else z.muted)
        Text(value, style = ZFont.small(12f), color = z.ink)
    }
}

private fun hz(f: Double): String = if (f >= 1000) "%.1f kHz".format(f / 1000) else "%.0f Hz".format(f)

/**
 * The response before and after, each drawn about its own average level in the corrected range:
 * the shape is what matters, not the loudness. The corrected range is shaded.
 */
@Composable
private fun ResponseChart(before: ResponseCurve, after: ResponseCurve?, band: ClosedFloatingPointRange<Double>) {
    val z = Z.colors
    val measurer = rememberTextMeasurer()
    val label = ZFont.small(8f).copy(color = z.dim)
    val fMin = 40.0
    val fMax = 18_000.0
    val span = 15.0
    Canvas(
        Modifier
            .fillMaxWidth()
            .height(190.dp)
            .padding(horizontal = 4.dp)
            .semantics { contentDescription = "Frequency response before and after room correction" },
    ) {
        fun x(f: Double) = ((log10(f.coerceIn(fMin, fMax)) - log10(fMin)) / (log10(fMax) - log10(fMin))).toFloat() * size.width
        fun y(db: Double) = ((span - db.coerceIn(-span, span)) / (2 * span)).toFloat() * size.height
        fun path(c: ResponseCurve): Path {
            val inBand = c.freqs.indices.filter { c.freqs[it] in band }
            val mean = if (inBand.isEmpty()) 0.0 else inBand.sumOf { c.db[it] } / inBand.size
            val p = Path()
            for (i in c.freqs.indices) {
                val pt = Offset(x(c.freqs[i]), y(c.db[i] - mean))
                if (i == 0) p.moveTo(pt.x, pt.y) else p.lineTo(pt.x, pt.y)
            }
            return p
        }
        // The range that was corrected.
        val lo = x(band.start)
        val hi = x(band.endInclusive)
        drawRect(z.ink.copy(alpha = 0.05f), Offset(lo, 0f), androidx.compose.ui.geometry.Size(hi - lo, size.height))
        for (db in listOf(-10.0, -5.0, 0.0, 5.0, 10.0)) {
            val yy = y(db)
            drawLine(
                z.ink.copy(alpha = if (db == 0.0) 0.3f else 0.1f), Offset(0f, yy), Offset(size.width, yy),
                (if (db == 0.0) 1f else 0.5f) * density,
            )
            if (db != 0.0) {
                val t = measurer.measure("${db.toInt()}", label)
                drawText(t, topLeft = Offset(10 * density - t.size.width / 2f, yy - 6 * density - t.size.height / 2f))
            }
        }
        for ((f, text) in listOf(100.0 to "100", 1_000.0 to "1k", 10_000.0 to "10k")) {
            val xx = x(f)
            drawLine(z.ink.copy(alpha = 0.1f), Offset(xx, 0f), Offset(xx, size.height), 0.5f * density)
            val t = measurer.measure(text, label)
            drawText(t, topLeft = Offset(xx + 10 * density - t.size.width / 2f, size.height - 7 * density - t.size.height / 2f))
        }
        drawPath(path(before), z.muted, style = Stroke(1.5f * density))
        if (after != null) drawPath(path(after), z.ink, style = Stroke(2.5f * density))
    }
}
