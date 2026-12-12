// Runs a room calibration, as the SF_01 app does (RoomCalibration.swift): three sweeps, and
// the decisions between them.
//   1. Sweep the bare speaker and fit correction filters to what the phone's microphone heard.
//   2. Sweep again through those filters, to see what they really did rather than what the
//      maths predicted, and refine them.
//   3. Sweep a third time through the refined set.
// Whichever set measured flatter is kept, and its level matched to the bare speaker's.
//
// The board holds each candidate as a "staged" set that only measurement sweeps play through,
// so nothing you listen to changes until you choose to keep the result. The correction sits
// underneath the graphic EQ: the EQ's bands and presets start from the corrected response.
//
// The demo board has no speaker to measure, so there the room is made up (DemoRoom) and no
// microphone is used; everything else runs as it would on a board.
package triangulate.zui.model

import android.content.Context
import android.os.SystemClock
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlin.coroutines.resume
import kotlin.math.abs

class RoomCalibration(context: Context) {
    sealed interface Phase {
        data object Idle : Phase
        data class Sweeping(val step: Int, val title: String) : Phase
        data object Finished : Phase
        data class Failed(val message: String) : Phase
    }

    companion object {
        const val SWEEP_COUNT = 3
        private const val DEMO_STEP = 2.4
    }

    private val app = context.applicationContext
    private val scope = MainScope()

    var phase by mutableStateOf<Phase>(Phase.Idle); private set
    var before by mutableStateOf<ResponseCurve?>(null); private set
    var after by mutableStateOf<ResponseCurve?>(null); private set
    var result by mutableStateOf<CalibrationResult?>(null); private set
    /** True once the result has been kept on the board. */
    var kept by mutableStateOf(false); private set
    /** When the sweep under way started (`SystemClock.uptimeMillis`), for its progress bar. */
    var sweepStarted by mutableStateOf<Long?>(null); private set

    private val recorder = MicRecorder(app)
    private var task: Job? = null

    val isRunning: Boolean get() = phase is Phase.Sweeping

    val flatnessBefore: Flatness?
        get() {
            val b = before ?: return null
            val band = result?.band ?: return null
            return Calibrator.flatness(b, band)
        }

    val flatnessAfter: Flatness?
        get() {
            val a = after ?: return null
            val band = result?.band ?: return null
            return Calibrator.flatness(a, band)
        }

    /**
     * How long one step takes: a second of room noise, the sweep, and a tail for Bluetooth
     * latency and the room's decay. The demo's made-up room takes a moment, not a sweep.
     */
    fun stepSeconds(store: BoardStore): Double =
        if (store.isDemo) DEMO_STEP else 1 + store.state.sweepSeconds + 1.6

    fun start(store: BoardStore) {
        if (isRunning) return
        before = null; after = null; result = null; kept = false
        task = scope.launch { run(store) }
    }

    fun cancel(store: BoardStore) {
        task?.cancel()
        task = null
        recorder.stop()
        store.send(BoardCommand.Measure(0))
        store.send(BoardCommand.CalDrop)
        phase = Phase.Idle
        sweepStarted = null
    }

    /** Makes the measured correction the board's own, in use from now on. */
    fun keep(store: BoardStore) {
        if (result == null || kept) return
        store.send(BoardCommand.CalKeep)
        store.state = store.state.copy(calStored = true, calOn = true)
        kept = true
    }

    fun discard(store: BoardStore) {
        store.send(BoardCommand.CalDrop)
        reset()
    }

    /** Clears the result off the screen once it has been kept. */
    fun reset() {
        before = null; after = null; result = null; kept = false
        phase = Phase.Idle
    }

    // MARK: The run

    private class Problem(message: String) : Exception(message)

    private suspend fun microphoneAllowed(): Boolean = suspendCancellableCoroutine { k ->
        Permissions.ensure(app, Permissions.microphone) { ok -> if (k.isActive) k.resume(ok) }
    }

    private suspend fun run(store: BoardStore) {
        val demo = store.isDemo
        try {
            if (!demo && !store.state.canCalibrate) {
                throw Problem("This board's firmware can't play the measurement sweep yet.")
            }
            if (!demo) {
                if (!microphoneAllowed()) {
                    throw Problem("Room correction needs the microphone. Allow it in Settings › Apps › Zboard › Permissions.")
                }
                phase = Phase.Sweeping(1, "Measuring the speaker")
                try {
                    recorder.start()
                } catch (e: Exception) {
                    throw Problem("Couldn't start the microphone: ${e.message}")
                }
            }
            try {
                val rate = store.state.sampleRate
                // The level match compares sweeps, so they must all be played at one volume.
                val volume = store.state.volume
                fun volumeUnchanged() {
                    if (store.state.volume != volume) {
                        throw Problem("The volume changed during the sweeps, so their levels can't be compared. Run it again without touching the volume.")
                    }
                }

                val raw = sweep(1, 1, null, "Measuring the speaker", store)
                val first = try {
                    Calibrator.fit(raw, rate)
                } catch (e: Calibrator.FitException) {
                    throw Problem(
                        if (e.failure == Calibrator.Failure.TooQuiet)
                            "The sweep was too quiet to hear over the room. Turn the board up, or try when it's quieter."
                        else "Too little of the sweep reached the phone. Move it closer and try again.",
                    )
                }
                stage(first, store)

                val check1 = sweep(2, 2, first, "Checking the correction", store)
                volumeUnchanged()
                val second = Calibrator.refine(first, check1, raw, rate)
                stage(second, store)

                val check2 = sweep(3, 2, second, "Checking the refined correction", store)
                volumeUnchanged()

                // Trust the measurements, not the plan: keep whichever set measured flatter. Either
                // way its level is set from a sweep played through that very set, so the corrected
                // speaker is as loud as the bare one.
                val f1 = Calibrator.flatness(check1, first.band)
                val f2 = Calibrator.flatness(check2, first.band)
                val chosen: CalibrationResult
                if (f2.rms <= f1.rms) {
                    chosen = Calibrator.matchLoudness(second, check2, raw, rate)
                    after = check2
                } else {
                    chosen = Calibrator.matchLoudness(first, check1, raw, rate)
                    after = check1
                }
                stage(chosen, store)
                result = chosen
                before = raw
                sweepStarted = null
                phase = Phase.Finished
            } finally {
                recorder.stop()
            }
        } catch (e: CancellationException) {
            recorder.stop()
            sweepStarted = null
            if (isRunning) phase = Phase.Idle
        } catch (p: Problem) {
            fail(p.message ?: "", store)
        } catch (e: Exception) {
            fail(e.message ?: e.toString(), store)
        }
    }

    private fun fail(message: String, store: BoardStore) {
        store.send(BoardCommand.Measure(0))
        store.send(BoardCommand.CalDrop)
        sweepStarted = null
        phase = Phase.Failed(message)
    }

    private fun stage(c: CalibrationResult, store: BoardStore) {
        store.send(BoardCommand.CalSet(c.preampDB, c.filters))
    }

    /**
     * One sweep: a second of room noise, the sweep itself, and a tail for Bluetooth latency
     * and the room's decay.
     */
    private suspend fun sweep(step: Int, mode: Int, set: CalibrationResult?, title: String, store: BoardStore): ResponseCurve {
        phase = Phase.Sweeping(step, title)
        sweepStarted = SystemClock.uptimeMillis()

        if (store.isDemo) {
            delay((DEMO_STEP * 1000).toLong())
            val rate = store.state.sampleRate
            return withContext(Dispatchers.Default) { DemoRoom.measure(set, rate, step) }
        }

        if (store.status != LinkStatus.Connected) throw Problem("The board disconnected.")
        recorder.reset()
        delay(1000)
        val noiseEnd = recorder.count

        store.send(BoardCommand.Measure(mode))
        delay(((store.state.sweepSeconds + 1.6) * 1000).toLong())

        if (store.status != LinkStatus.Connected) throw Problem("The board disconnected.")

        val all = recorder.snapshot()
        val rate = recorder.sampleRate
        if (noiseEnd <= (0.5 * rate).toInt() || all.size <= noiseEnd + (3 * rate).toInt()) {
            throw Problem("The microphone didn't deliver any sound.")
        }
        // The first moments after the microphone opens are not representative.
        val noise = all.copyOfRange((0.25 * rate).toInt(), noiseEnd)
        val recording = all.copyOfRange(noiseEnd, all.size)

        if ((recording.maxOfOrNull { abs(it) } ?: 0f) >= 0.99f) {
            throw Problem("The microphone overloaded. Turn the board down a little, or hold the phone further away.")
        }

        return withContext(Dispatchers.Default) { SweepAnalysis.response(recording, noise, rate) }
    }
}
