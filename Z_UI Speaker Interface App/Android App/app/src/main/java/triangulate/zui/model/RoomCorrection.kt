// Room correction, ported from the SF_01 app (RoomCorrection.swift): turns the phone
// microphone's recording of the board's measurement sweep into a frequency response, and a
// response into correction filters.
//
// Pure maths — no audio, no Bluetooth, no UI — so it runs off the main thread.
//
// Why this is simple: the board plays an exponential sweep (BLE_PROTOCOL.md §8), which puts
// the same energy into every octave. Sum the recording's spectrum into constant-percentage
// bands and each band has received the same excitation, so the band levels are the response.
// There is no reference to divide by, and since only magnitudes are used the recording does
// not have to be time-aligned with the sweep.
package triangulate.zui.model

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.ln
import kotlin.math.log10
import kotlin.math.log2
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

// MARK: - Filters

/** One peaking (bell) filter of a correction, as the TAS5825M's biquads run it. */
data class PeakFilter(val frequency: Double, val q: Double, val gainDB: Double)

/** RBJ cookbook biquads: the same the board runs, so the maths matches what you hear. */
data class Biquad(
    val b0: Double = 1.0,
    val b1: Double = 0.0,
    val b2: Double = 0.0,
    val a1: Double = 0.0,
    val a2: Double = 0.0,
) {
    /** |H(e^jw)| in dB at `freq`. */
    fun magnitudeDB(freq: Double, sampleRate: Double): Double {
        val w = 2 * PI * freq / sampleRate
        val cw = cos(w)
        val c2w = cos(2 * w)
        val num = b0 * b0 + b1 * b1 + b2 * b2 + 2 * (b0 * b1 + b1 * b2) * cw + 2 * b0 * b2 * c2w
        val den = 1 + a1 * a1 + a2 * a2 + 2 * (a1 + a1 * a2) * cw + 2 * a2 * c2w
        if (den <= 0 || num < 0) return 0.0
        return 10 * log10(maxOf(num / den, 1e-12))
    }

    companion object {
        fun peaking(f0: Double, q: Double, gainDB: Double, fs: Double): Biquad {
            val a = 10.0.pow(gainDB / 40)
            val w = 2 * PI * f0 / fs
            val cw = cos(w)
            val alpha = sin(w) / (2 * q)
            val a0 = 1 + alpha / a
            return Biquad(
                b0 = (1 + alpha * a) / a0,
                b1 = (-2 * cw) / a0,
                b2 = (1 - alpha * a) / a0,
                a1 = (-2 * cw) / a0,
                a2 = (1 - alpha / a) / a0,
            )
        }

        fun highShelf(f0: Double, q: Double, gainDB: Double, fs: Double): Biquad {
            val a = 10.0.pow(gainDB / 40)
            val w = 2 * PI * f0 / fs
            val cw = cos(w)
            val alpha = sin(w) / (2 * q)
            val sq = 2 * sqrt(a) * alpha
            val a0 = (a + 1) - (a - 1) * cw + sq
            return Biquad(
                b0 = (a * ((a + 1) + (a - 1) * cw + sq)) / a0,
                b1 = (-2 * a * ((a - 1) + (a + 1) * cw)) / a0,
                b2 = (a * ((a + 1) + (a - 1) * cw - sq)) / a0,
                a1 = (2 * ((a - 1) - (a + 1) * cw)) / a0,
                a2 = ((a + 1) - (a - 1) * cw - sq) / a0,
            )
        }

        fun lowPass(f0: Double, q: Double, fs: Double): Biquad {
            val w = 2 * PI * f0 / fs
            val cw = cos(w)
            val alpha = sin(w) / (2 * q)
            val a0 = 1 + alpha
            return Biquad(
                b0 = ((1 - cw) / 2) / a0, b1 = (1 - cw) / a0,
                b2 = ((1 - cw) / 2) / a0, a1 = (-2 * cw) / a0,
                a2 = (1 - alpha) / a0,
            )
        }

        fun highPass(f0: Double, q: Double, fs: Double): Biquad {
            val w = 2 * PI * f0 / fs
            val cw = cos(w)
            val alpha = sin(w) / (2 * q)
            val a0 = 1 + alpha
            return Biquad(
                b0 = ((1 + cw) / 2) / a0, b1 = (-(1 + cw)) / a0,
                b2 = ((1 + cw) / 2) / a0, a1 = (-2 * cw) / a0,
                a2 = (1 - alpha) / a0,
            )
        }
    }
}

object PeakResponse {
    fun biquad(f: PeakFilter, sampleRate: Double): Biquad =
        Biquad.peaking(f.frequency.coerceIn(20.0, sampleRate * 0.45), f.q.coerceIn(0.1, 10.0), f.gainDB, sampleRate)

    fun db(f: PeakFilter, freq: Double, sampleRate: Double): Double =
        biquad(f, sampleRate).magnitudeDB(freq, sampleRate)

    /** A set's combined response in dB: the sum of every filter. */
    fun totalDB(filters: List<PeakFilter>, freq: Double, sampleRate: Double): Double =
        filters.sumOf { db(it, freq, sampleRate) }
}

// MARK: - Measuring

data class ResponseCurve(
    /** Band centres, 1/12 octave apart. */
    val freqs: List<Double>,
    /** Level in each band, dB. Only differences along the curve mean anything. */
    val db: List<Double>,
    /** How far each band stands above the room noise, dB. */
    val snr: List<Double>,
)

object SweepAnalysis {
    const val POINTS_PER_OCTAVE = 12.0
    const val LOWEST_CENTRE = 40.0
    const val HIGHEST_CENTRE = 18_000.0

    val centres: List<Double>
        get() {
            val n = floor(log2(HIGHEST_CENTRE / LOWEST_CENTRE) * POINTS_PER_OCTAVE).toInt()
            return (0..n).map { LOWEST_CENTRE * 2.0.pow(it / POINTS_PER_OCTAVE) }
        }

    /**
     * |FFT|² of `x`, zero-padded to a power of two. Returns bins 0 until n/2. Scaled as vDSP's
     * real FFT is (twice the DFT), so the numbers match the iPhone app's.
     */
    fun powerSpectrum(x: FloatArray): Pair<DoubleArray, Int> {
        var n = 1024
        while (n < x.size) n = n shl 1

        // Remove any DC offset so it cannot leak into the lowest bands.
        var mean = 0.0
        for (v in x) mean += v
        if (x.isNotEmpty()) mean /= x.size
        val re = DoubleArray(n)
        val im = DoubleArray(n)
        for (i in x.indices) re[i] = x[i] - mean

        fft(re, im)
        val power = DoubleArray(n / 2)
        for (k in 1 until n / 2) power[k] = 4 * (re[k] * re[k] + im[k] * im[k])
        power[0] = 0.0        // DC, not a real band
        return power to n
    }

    /** In-place iterative radix-2 FFT. `re.size` must be a power of two. */
    private fun fft(re: DoubleArray, im: DoubleArray) {
        val n = re.size
        var j = 0
        for (i in 1 until n) {
            var bit = n shr 1
            while (j and bit != 0) {
                j = j xor bit
                bit = bit shr 1
            }
            j = j xor bit
            if (i < j) {
                var t = re[i]; re[i] = re[j]; re[j] = t
                t = im[i]; im[i] = im[j]; im[j] = t
            }
        }
        // One table of twiddles for the largest stage; smaller stages stride through it.
        val half = n / 2
        val cosT = DoubleArray(half) { cos(2 * PI * it / n) }
        val sinT = DoubleArray(half) { -sin(2 * PI * it / n) }
        var len = 2
        while (len <= n) {
            val step = n / len
            val h = len / 2
            var start = 0
            while (start < n) {
                var k = 0
                for (m in 0 until h) {
                    val wr = cosT[k]
                    val wi = sinT[k]
                    val a = start + m
                    val b = a + h
                    val xr = re[b] * wr - im[b] * wi
                    val xi = re[b] * wi + im[b] * wr
                    re[b] = re[a] - xr
                    im[b] = im[a] - xi
                    re[a] += xr
                    im[a] += xi
                    k += step
                }
                start += len
            }
            len = len shl 1
        }
    }

    /**
     * Smoothing width in octaves at a given frequency.
     *
     * Room resonances in the bass are narrow and are exactly what a correction should catch,
     * so the bass is resolved to 1/6 octave. Higher up, narrow features are single reflections
     * that change if the phone moves a hand's width; 1/3 octave keeps the filters from chasing them.
     */
    fun smoothingWidth(f: Double): Double {
        val narrow = 1.0 / 6.0
        val wide = 1.0 / 3.0
        if (f <= 200) return narrow
        if (f >= 400) return wide
        return narrow + (wide - narrow) * log2(f / 200)
    }

    /** Band energy per octave of bandwidth, so that bands of different widths can sit on one curve. */
    private fun density(power: DoubleArray, fftSize: Int, sampleRate: Double, centres: List<Double>): List<Double> {
        if (power.isEmpty()) return centres.map { 0.0 }
        val cumulative = DoubleArray(power.size + 1)
        for (i in power.indices) cumulative[i + 1] = cumulative[i] + power[i]

        val binsPerHz = fftSize / sampleRate
        return centres.map { fc ->
            val width = smoothingWidth(fc)
            val half = 2.0.pow(width / 2)
            val lo = (fc / half * binsPerHz).roundedAway().toInt().coerceIn(1, power.size - 1)
            val hi = (fc * half * binsPerHz).roundedAway().toInt().coerceIn(lo + 1, power.size)
            (cumulative[hi] - cumulative[lo]) / fftSize / width
        }
    }

    /**
     * @param recording microphone samples spanning the whole sweep (silence before and after is
     *   fine and expected).
     * @param noise room noise captured just before the sweep, same conditions.
     */
    fun response(recording: FloatArray, noise: FloatArray, sampleRate: Double): ResponseCurve {
        val fc = centres
        val (p, n) = powerSpectrum(recording)
        val signal = density(p, n, sampleRate, fc)

        // Noise energy the recording would contain in each band: the noise sample's band power,
        // scaled up to the recording's length.
        var expectedNoise = List(fc.size) { 0.0 }
        if (noise.size >= 1024) {
            val (np, nn) = powerSpectrum(noise)
            expectedNoise = density(np, nn, sampleRate, fc).map { it / noise.size * recording.size }
        }

        val db = ArrayList<Double>(fc.size)
        val snr = ArrayList<Double>(fc.size)
        for (i in fc.indices) {
            val s = maxOf(signal[i], 1e-20)
            db.add(10 * log10(s))
            snr.add(if (expectedNoise[i] > 0) 10 * log10(s / expectedNoise[i]) else 99.0)
        }
        return ResponseCurve(fc, db, snr)
    }
}

// MARK: - Fitting

data class CalibrationResult(
    /** Peaking filters, in slot order. */
    val filters: List<PeakFilter>,
    /**
     * Level trim, dB, chosen so the calibrated speaker is exactly as loud as the bare one.
     * Calibration should change the tone, not the volume.
     */
    val preampDB: Double,
    /**
     * The range that was corrected. Below it the speaker has simply stopped producing output
     * and no filter should try to fix that.
     */
    val band: ClosedFloatingPointRange<Double>,
)

data class Flatness(
    /** RMS deviation from the mean level across the band, dB. */
    val rms: Double,
    /** Largest deviation either way, dB. */
    val peak: Double,
)

object Calibrator {
    /** The TAS5825M has 15 biquads a channel: 5 are the graphic EQ, 8 the correction, 2 spare. */
    const val MAX_FILTERS = 8
    /** Boosts cost amplifier headroom and driver excursion; cuts cost nothing. */
    const val MAX_BOOST = 6.0
    const val MAX_CUT = -12.0
    /**
     * In the bass the correction only ever cuts. A phone microphone tends to under-read low
     * frequencies, and "fixing" that would mean boosting bass the speaker already has — the one
     * mistake here that can overdrive small woofers. Cutting a boomy resonance is safe whatever
     * the microphone does.
     */
    const val BASS_BOOST_BELOW = 120.0
    const val MAX_BASS_BOOST = 0.0

    fun boostLimit(f: Double) = if (f < BASS_BOOST_BELOW) MAX_BASS_BOOST else MAX_BOOST

    const val LOWEST_CORRECTED = 60.0
    /** A phone microphone is not trustworthy enough above this to correct to. */
    const val HIGHEST_CORRECTED = 10_000.0
    const val MINIMUM_SNR = 10.0

    /** Bounds on the level trim; the upper one matches the firmware's. */
    val preampRange = -12.0..6.0

    enum class Failure { TooQuiet, NoUsableBand }

    class FitException(val failure: Failure) : Exception(failure.name)

    // MARK: loudness

    /**
     * ITU-R BS.1770 "K" weighting, the standard for programme loudness: close to flat, a little
     * more weight above 2 kHz, none on deep bass.
     */
    private val kHigh = Biquad.highPass(38.1, 0.5, 48_000.0)
    private val kShelf = Biquad.highShelf(1682.0, 0.707, 4.0, 48_000.0)

    private fun kWeighting(f: Double): Double =
        kHigh.magnitudeDB(f, 48_000.0) + kShelf.magnitudeDB(f, 48_000.0)

    /**
     * How loud a response would make music, as one number in dB.
     *
     * The sweep puts equal energy in every octave — the long-term spectrum of music, near
     * enough — and the curve's points are evenly spaced in octaves, so summing their energy is
     * the loudness of that programme through this response. Only the difference between two
     * curves recorded the same way means anything.
     */
    fun loudness(db: List<Double>, freqs: List<Double>, counting: List<Boolean>): Double {
        var sum = 0.0
        for (i in freqs.indices) if (counting[i]) sum += 10.0.pow((db[i] + kWeighting(freqs[i])) / 10)
        return 10 * log10(maxOf(sum, 1e-30))
    }

    private fun clampTrim(trim: Double, filters: List<PeakFilter>, fs: Double): Double {
        // Also keep the largest combined boost within what the speaker allows.
        var peak = 0.0
        var f = 20.0
        while (f <= 20_000) {
            peak = maxOf(peak, correction(filters, f, fs))
            f *= 2.0.pow(1.0 / 24.0)
        }
        val limited = minOf(maxOf(trim, preampRange.start), minOf(preampRange.endInclusive, 9 - peak))
        return (limited * 10).roundedAway() / 10
    }

    /**
     * Re-level a set from a sweep measured through it: whatever loudness difference from the
     * bare speaker is still there gets cancelled.
     */
    fun matchLoudness(result: CalibrationResult, measured: ResponseCurve, bare: ResponseCurve, fs: Double): CalibrationResult {
        val counting = bare.freqs.indices.map { bare.snr[it] >= MINIMUM_SNR && measured.snr[it] >= MINIMUM_SNR }
        val difference = loudness(bare.db, bare.freqs, counting) - loudness(measured.db, measured.freqs, counting)
        return result.copy(preampDB = clampTrim(result.preampDB + difference, result.filters, fs))
    }

    fun correction(filters: List<PeakFilter>, f: Double, sampleRate: Double): Double =
        PeakResponse.totalDB(filters, f, sampleRate)

    /**
     * The part of the spectrum worth correcting: from where the speaker's bass has really
     * arrived (within 3 dB of the midrange) up to the limit of what the microphone can be
     * trusted for, and only where the sweep was clearly above the room noise. Below that the
     * drivers have run out of output, and EQ cannot give it back — it can only overdrive them.
     */
    fun usableBand(c: ResponseCurve): ClosedFloatingPointRange<Double> {
        val mid = c.freqs.indices.filter { c.freqs[it] in 300.0..3000.0 }
        val midValid = mid.filter { c.snr[it] >= MINIMUM_SNR }
        if (midValid.size < mid.size / 2 || midValid.isEmpty()) throw FitException(Failure.TooQuiet)
        val midLevel = midValid.sumOf { c.db[it] } / midValid.size

        val start = c.freqs.indexOfFirst { it >= 200 }
        if (start < 0) throw FitException(Failure.NoUsableBand)
        var lo = start
        while (lo > 0 && c.freqs[lo - 1] >= LOWEST_CORRECTED &&
            c.db[lo - 1] >= midLevel - 3 && c.snr[lo - 1] >= MINIMUM_SNR
        ) lo -= 1

        var hi = c.freqs.indexOfFirst { it >= 5000 }
        if (hi < 0) throw FitException(Failure.NoUsableBand)
        while (hi + 1 < c.freqs.size && c.freqs[hi + 1] <= HIGHEST_CORRECTED &&
            c.db[hi + 1] >= midLevel - 15 && c.snr[hi + 1] >= MINIMUM_SNR
        ) hi += 1

        if (c.freqs[hi] <= c.freqs[lo] * 4) throw FitException(Failure.NoUsableBand)
        return c.freqs[lo]..c.freqs[hi]
    }

    fun flatness(c: ResponseCurve, band: ClosedFloatingPointRange<Double>): Flatness {
        val idx = c.freqs.indices.filter { c.freqs[it] in band }
        if (idx.isEmpty()) return Flatness(0.0, 0.0)
        val mean = idx.sumOf { c.db[it] } / idx.size
        val dev = idx.map { c.db[it] - mean }
        return Flatness(
            rms = sqrt(dev.sumOf { it * it } / dev.size),
            peak = dev.maxOfOrNull { abs(it) } ?: 0.0,
        )
    }

    /** Fit filters to a measurement of the bare speaker. */
    fun fit(curve: ResponseCurve, fs: Double): CalibrationResult {
        val band = usableBand(curve)
        val target = wanted(curve, band, null, fs)
        val filters = finish(solve(target, curve.freqs, band, emptyList(), fs))

        // First estimate of the trim, from what the filters are calculated to do. The
        // verification sweep replaces it with a measurement.
        val counting = curve.snr.map { it >= MINIMUM_SNR }
        val predicted = curve.freqs.indices.map { curve.db[it] + correction(filters, curve.freqs[it], fs) }
        val trim = loudness(curve.db, curve.freqs, counting) - loudness(predicted, curve.freqs, counting)
        return CalibrationResult(filters, clampTrim(trim, filters, fs), band)
    }

    /**
     * Improve a correction using a sweep measured *through* it: whatever unevenness is left is
     * added to what the filters are already doing, and the level is re-matched to the bare
     * speaker from that same sweep.
     */
    fun refine(previous: CalibrationResult, curve: ResponseCurve, bare: ResponseCurve, fs: Double): CalibrationResult {
        val target = wanted(curve, previous.band, previous.filters, fs)
        val filters = finish(solve(target, curve.freqs, previous.band, previous.filters, fs))

        // What this sweep would have recorded through the new filters with no trim at all: take
        // the old set's effect out, put the new one in.
        val counting = bare.freqs.indices.map { bare.snr[it] >= MINIMUM_SNR && curve.snr[it] >= MINIMUM_SNR }
        val untrimmed = curve.freqs.indices.map { i ->
            val f = curve.freqs[i]
            curve.db[i] - previous.preampDB - correction(previous.filters, f, fs) + correction(filters, f, fs)
        }
        val trim = loudness(bare.db, bare.freqs, counting) - loudness(untrimmed, curve.freqs, counting)
        return CalibrationResult(filters, clampTrim(trim, filters, fs), previous.band)
    }

    // MARK: internals

    /** The total correction we want at each point: flat inside the band, and "leave it alone" outside. */
    private fun wanted(
        curve: ResponseCurve,
        band: ClosedFloatingPointRange<Double>,
        existing: List<PeakFilter>?,
        fs: Double,
    ): List<Double> {
        val inBand = curve.freqs.indices.filter { curve.freqs[it] in band }
        val mean = inBand.sumOf { curve.db[it] } / maxOf(inBand.size, 1)
        return curve.freqs.indices.map { i ->
            if (curve.freqs[i] !in band) return@map 0.0
            val already = existing?.let { correction(it, curve.freqs[i], fs) } ?: 0.0
            minOf(maxOf(already + (mean - curve.db[i]), MAX_CUT), boostLimit(curve.freqs[i]))
        }
    }

    private fun response(f: PeakFilter, freqs: List<Double>, fs: Double): DoubleArray =
        DoubleArray(freqs.size) { PeakResponse.db(f, freqs[it], fs) }

    private fun solve(
        target: List<Double>,
        freqs: List<Double>,
        band: ClosedFloatingPointRange<Double>,
        starting: List<PeakFilter>,
        fs: Double,
    ): List<PeakFilter> {
        // Points outside the band still count a little, with a target of zero, so a filter near
        // the edge is not free to wreck what lies beyond it.
        val weight = freqs.map { if (it in band) 1.0 else 0.25 }
        val inBand = freqs.indices.filter { freqs[it] in band }

        val filters = starting.toMutableList()
        val shapes = filters.map { response(it, freqs, fs) }.toMutableList()

        fun total(): DoubleArray {
            val t = DoubleArray(freqs.size)
            for (s in shapes) for (i in t.indices) t[i] += s[i]
            return t
        }

        // A peaking filter's dB response scales almost linearly with its gain, so each gain has
        // a closed-form least-squares optimum given the others. A few rounds of that settle the set.
        fun polishGains(rounds: Int) {
            repeat(rounds) {
                for (j in filters.indices) {
                    val g = filters[j].gainDB
                    val unit = filters[j].copy(gainDB = if (abs(g) >= 0.5) g else 1.0)
                    val unitShape = response(unit, freqs, fs).map { it / unit.gainDB }
                    val all = total()
                    var num = 0.0
                    var den = 0.0
                    for (i in freqs.indices) {
                        val others = all[i] - shapes[j][i]
                        num += weight[i] * (target[i] - others) * unitShape[i]
                        den += weight[i] * unitShape[i] * unitShape[i]
                    }
                    if (den <= 1e-9) continue
                    filters[j] = filters[j].copy(gainDB = minOf(maxOf(num / den, MAX_CUT), boostLimit(filters[j].frequency)))
                    shapes[j] = response(filters[j], freqs, fs)
                }
            }
        }

        polishGains(if (starting.isEmpty()) 0 else 3)

        while (filters.size < MAX_FILTERS) {
            val all = total()
            // Worst remaining error inside the band.
            var worst = -1
            var worstSize = 0.0
            for (i in inBand) if (abs(target[i] - all[i]) > worstSize) {
                worstSize = abs(target[i] - all[i]); worst = i
            }
            if (worst < 0 || worstSize < 1.0) break

            val error = target[worst] - all[worst]

            // Width: how far the error stays on the same side and above half height. That is
            // the definition of a peaking filter's bandwidth.
            var lo = worst
            var hi = worst
            while (lo > 0 && (target[lo - 1] - all[lo - 1]) * error > 0 &&
                abs(target[lo - 1] - all[lo - 1]) > abs(error) / 2
            ) lo -= 1
            while (hi + 1 < freqs.size && (target[hi + 1] - all[hi + 1]) * error > 0 &&
                abs(target[hi + 1] - all[hi + 1]) > abs(error) / 2
            ) hi += 1
            val octaves = maxOf(log2(freqs[hi] / freqs[lo]) + 1.0 / SweepAnalysis.POINTS_PER_OCTAVE, 1.0 / 4.0)
            val q = (sqrt(2.0.pow(octaves)) / (2.0.pow(octaves) - 1)).coerceIn(0.5, 6.0)

            val centre = sqrt(freqs[lo] * freqs[hi])
            val gain = minOf(maxOf(error, MAX_CUT), boostLimit(centre))
            val f = PeakFilter(centre.roundedAway(), (q * 100).roundedAway() / 100, gain)
            filters.add(f)
            shapes.add(response(f, freqs, fs))
            polishGains(2)
        }
        polishGains(4)
        return filters
    }

    /** What the board will actually be sent: gains to 0.1 dB, and anything that rounds to nothing dropped. */
    private fun finish(filters: List<PeakFilter>): List<PeakFilter> =
        filters.filter { abs(it.gainDB) >= 0.3 }.map { it.copy(gainDB = (it.gainDB * 10).roundedAway() / 10) }
}

// MARK: - Demo board

/**
 * The demo board has no speaker for the microphone to hear, so it makes up a believable room:
 * a speaker whose bass rolls off below 70 Hz, a boomy room mode, a dip from a floor bounce and
 * a few smaller bumps. Played "through" a staged set, the set's effect is added on, so the
 * whole fit, refine and choose runs on it exactly as on a real measurement.
 */
object DemoRoom {
    fun measure(set: CalibrationResult?, fs: Double, run: Int): ResponseCurve {
        val rng = SplitMix(0x5A0B_0001UL + run.toULong() * 0x9E37_79B9UL)
        val freqs = SweepAnalysis.centres
        val speaker = listOf(
            Biquad.highPass(68.0, 0.8, fs), Biquad.highPass(68.0, 0.8, fs),
            Biquad.lowPass(15_500.0, 0.7, fs),
        )
        val room = listOf(
            PeakFilter(92.0, 4.5, 7.0),
            PeakFilter(160.0, 3.0, 3.5),
            PeakFilter(260.0, 2.5, -5.5),
            PeakFilter(1_700.0, 1.8, 3.0),
            PeakFilter(4_600.0, 2.4, -4.0),
            PeakFilter(8_200.0, 3.0, 2.5),
        )
        val db = ArrayList<Double>()
        val snr = ArrayList<Double>()
        for (f in freqs) {
            var level = 62.0 + speaker.sumOf { it.magnitudeDB(f, fs) }
            level += PeakResponse.totalDB(room, f, fs)
            if (set != null) level += set.preampDB + PeakResponse.totalDB(set.filters, f, fs)
            level += rng.gaussian() * 0.35          // what moves between two sweeps
            db.add(level)
            snr.add(level - if (f < 120) 30 else 24)   // a quiet room, a little noisier in the bass
        }
        return ResponseCurve(freqs, db, snr)
    }

    private class SplitMix(var state: ULong) {
        fun next(): ULong {
            state += 0x9E37_79B9_7F4A_7C15UL
            var z = state
            z = (z xor (z shr 30)) * 0xBF58_476D_1CE4_E5B9UL
            z = (z xor (z shr 27)) * 0x94D0_49BB_1331_11EBUL
            return z xor (z shr 31)
        }

        fun uniform(): Double = (next() shr 11).toDouble() / (1UL shl 53).toDouble()

        fun gaussian(): Double {
            val u1 = maxOf(uniform(), 1e-12)
            val u2 = uniform()
            return sqrt(-2 * ln(u1)) * cos(2 * PI * u2)
        }
    }
}
