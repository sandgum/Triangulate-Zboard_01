// The board picker and room correction, as sheets over the cards (DeviceSheet.swift, RoomSheet.swift).
package triangulate.zui.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.Crossfade
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.BottomSheetDefaults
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
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import triangulate.zui.design.Haptics
import triangulate.zui.design.LaunchOptions
import triangulate.zui.design.LocalBackdrop
import triangulate.zui.design.LocalHaptics
import triangulate.zui.design.rememberPlainBackdrop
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
import triangulate.zui.design.glassCapsule
import triangulate.zui.design.rememberDisplayInfo
import triangulate.zui.model.BoardStore
import triangulate.zui.model.LinkStatus
import triangulate.zui.model.ResponseCurve
import triangulate.zui.model.RoomCalibration
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** A sheet in the app's colours, with a grabber. `medium`: it opens half up first, as on iOS. */
@OptIn(ExperimentalMaterial3Api::class)
@Suppress("DEPRECATION")
@Composable
private fun ZSheet(onDismiss: () -> Unit, medium: Boolean = false, content: @Composable ColumnScope.() -> Unit) {
    val z = Z.colors
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = !medium),
        containerColor = z.shell,
        contentColor = z.ink,
        scrimColor = z.shade(0.5f, 0.25f),
        dragHandle = { BottomSheetDefaults.DragHandle(color = z.dim) },
        content = {
            // The buttons' glass shows the sheet under it.
            val sheet = this
            CompositionLocalProvider(LocalBackdrop provides rememberPlainBackdrop(z.shell)) { sheet.content() }
        },
    )
}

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
            Text(it, style = ZFont.mono(11f), color = z.muted, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
        }
    }
}

// MARK: - Boards

/** Find and connect to a board. Shows the board's own 3D model. */
@Composable
fun DeviceSheet(store: BoardStore, onDismiss: () -> Unit) {
    val z = Z.colors
    val haptics = LocalHaptics.current
    val connected = store.status == LinkStatus.Connected
    val firmware = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) store.installFirmware(uri)
    }
    LaunchedEffect(connected) { if (connected) haptics?.play(Haptics.Kind.Success) }
    val subtitle = store.bluetoothNote?.takeIf { !connected }?.let { "$it · using the demo board" } ?: when (store.status) {
        LinkStatus.Demo -> "Demo board · no hardware connected"
        LinkStatus.Connecting -> "Connecting…"
        LinkStatus.Connected -> "Connected · firmware ${store.state.firmware}"
        LinkStatus.Offline -> "Offline · the board went out of range"
    }
    ZSheet(onDismiss, medium = true) {
        Column(Modifier.padding(start = 24.dp, end = 24.dp, bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(18.dp)) {
            BoardModelView(Modifier.fillMaxWidth().height(210.dp))
            SheetTitle(store.state.name, subtitle)
            if (store.updateNote.isNotEmpty()) {
                Text(store.updateNote, style = ZFont.mono(11f), color = z.ink, textAlign = TextAlign.Center,
                    modifier = Modifier.fillMaxWidth())
            }
            if (connected && !store.updating) {
                PressButton({ firmware.launch(arrayOf("*/*")) }, Modifier.fillMaxWidth().height(48.dp).glassCapsule(z)) {
                    Text("Update firmware", style = ZFont.inter(15f), color = z.ink)
                }
                Text("Hold both buttons for 3 seconds, then choose a trusted zboard_01.bin. Keep the app open.",
                    style = ZFont.mono(11f), color = z.muted, textAlign = TextAlign.Center)
            }
            Column(Modifier.animateContentSize(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                for (board in if (store.updating) emptyList() else store.discovered) {
                    PressButton({ store.connect(board) }, Modifier.fillMaxWidth().height(48.dp).glassCapsule(z), scale = 0.97f) {
                        Row(
                            Modifier.fillMaxWidth().padding(horizontal = 18.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            StatusDot(on = store.connectedID == board.id, pulsing = store.status == LinkStatus.Connecting)
                            Text(board.name, Modifier.weight(1f), style = ZFont.inter(15f), color = z.ink, maxLines = 1)
                            Text("${board.rssi} dBm", style = ZFont.mono(10f), color = z.muted)
                        }
                    }
                }
                if (store.discovered.isEmpty()) {
                    Box(Modifier.fillMaxWidth().height(44.dp), contentAlignment = Alignment.Center) {
                        Text(
                            if (store.isScanning) "Looking for boards…" else "Tap Find boards to search nearby",
                            style = ZFont.mono(11f), color = z.dim,
                        )
                    }
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                FootButton(if (store.isScanning) "Stop" else "Find boards") {
                    if (store.isScanning) store.stopScan() else store.scan()
                }
                FootButton(if (connected) "Disconnect" else "Demo board") {
                    if (connected) store.disconnect() else store.startDemo()
                }
            }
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

    ZSheet(onDismiss) {
        Column(
            Modifier.fillMaxHeight(0.92f).padding(start = 24.dp, end = 24.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(18.dp),
        ) {
            Box(Modifier.padding(top = 8.dp)) { SheetTitle("ROOM CORRECTION", subtitle) }
            AnimatedContent(
                phase::class to session.kept,
                transitionSpec = { (fadeIn(tween(350)) + scaleIn(tween(350), 0.97f)) togetherWith fadeOut(tween(350)) },
                label = "room",
            ) { RoomContent(store, session) }
            Spacer(Modifier.weight(1f))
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
            text = { Text("The board goes back to its uncorrected sound. Your EQ isn't affected.", style = ZFont.inter(14f)) },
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
                style = ZFont.mono(11f), color = z.muted,
            )
        }
        is RoomCalibration.Phase.Failed -> Row(
            Modifier.fillMaxWidth().padding(horizontal = Z.rowTextInset),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            SymbolIcon(Symbol.Warning, z.ink, 15.dp, Modifier.padding(top = 2.dp))
            Text(phase.message, style = ZFont.inter(15f), color = z.ink)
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
                            Text("Kept on the board, under your EQ", style = ZFont.inter(15f), color = z.ink)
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
            Text("$n", style = ZFont.mono(11f), color = z.page)
        }
        Text(text, style = ZFont.inter(15f), color = z.ink)
    }
}

@Composable
private fun Note(text: String) {
    val z = Z.colors
    Text(
        text, Modifier.padding(horizontal = Z.rowTextInset),
        style = ZFont.mono(10f).copy(lineHeight = ZFont.fixed(10f * 0.86f + 7f)), color = z.dim,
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
        Text(title, Modifier.weight(1f), style = ZFont.inter(15f), color = if (lit) z.ink else z.muted)
        Text(value, style = ZFont.mono(12f), color = z.ink)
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
    val label = ZFont.mono(8f).copy(color = z.dim)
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
