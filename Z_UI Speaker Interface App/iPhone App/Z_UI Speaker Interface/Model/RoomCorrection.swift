//
//  RoomCorrection.swift
//  Z_UI Speaker Interface
//
//  Room correction, ported from the SF_01 app: turns the phone microphone's recording of the
//  board's measurement sweep into a frequency response, and a response into correction filters.
//
//  Pure maths — no audio session, no Bluetooth, no UI — so it runs off the main thread.
//
//  Why this is simple: the board plays an exponential sweep (BLE_PROTOCOL.md §8), which puts
//  the same energy into every octave. Sum the recording's spectrum into constant-percentage
//  bands and each band has received the same excitation, so the band levels are the response.
//  There is no reference to divide by, and since only magnitudes are used the recording does
//  not have to be time-aligned with the sweep.
//

import Foundation
import Accelerate

// MARK: - Filters

/// One peaking (bell) filter of a correction, as the TAS5825M's biquads run it.
nonisolated struct PeakFilter: Equatable {
    var frequency: Double
    var q: Double
    var gainDB: Double
}

/// RBJ cookbook biquads: the same the board runs, so the maths matches what you hear.
nonisolated struct Biquad {
    var b0 = 1.0, b1 = 0.0, b2 = 0.0, a1 = 0.0, a2 = 0.0

    /// |H(e^jw)| in dB at `freq`.
    func magnitudeDB(at freq: Double, sampleRate: Double) -> Double {
        let w = 2 * .pi * freq / sampleRate
        let cw = cos(w), c2w = cos(2 * w)
        let num = b0*b0 + b1*b1 + b2*b2 + 2*(b0*b1 + b1*b2)*cw + 2*b0*b2*c2w
        let den = 1 + a1*a1 + a2*a2 + 2*(a1 + a1*a2)*cw + 2*a2*c2w
        guard den > 0, num >= 0 else { return 0 }
        return 10 * log10(max(num / den, 1e-12))
    }

    static func peaking(_ f0: Double, _ q: Double, _ gainDB: Double, _ fs: Double) -> Biquad {
        let A = pow(10, gainDB / 40)
        let w = 2 * .pi * f0 / fs
        let cw = cos(w), alpha = sin(w) / (2 * q)
        let a0 = 1 + alpha / A
        return Biquad(b0: (1 + alpha * A) / a0,
                      b1: (-2 * cw) / a0,
                      b2: (1 - alpha * A) / a0,
                      a1: (-2 * cw) / a0,
                      a2: (1 - alpha / A) / a0)
    }

    static func highShelf(_ f0: Double, _ q: Double, _ gainDB: Double, _ fs: Double) -> Biquad {
        let A = pow(10, gainDB / 40)
        let w = 2 * .pi * f0 / fs
        let cw = cos(w), alpha = sin(w) / (2 * q)
        let sq = 2 * sqrt(A) * alpha
        let a0 = (A + 1) - (A - 1) * cw + sq
        return Biquad(b0: (A * ((A + 1) + (A - 1) * cw + sq)) / a0,
                      b1: (-2 * A * ((A - 1) + (A + 1) * cw)) / a0,
                      b2: (A * ((A + 1) + (A - 1) * cw - sq)) / a0,
                      a1: (2 * ((A - 1) - (A + 1) * cw)) / a0,
                      a2: ((A + 1) - (A - 1) * cw - sq) / a0)
    }

    static func lowPass(_ f0: Double, _ q: Double, _ fs: Double) -> Biquad {
        let w = 2 * .pi * f0 / fs
        let cw = cos(w), alpha = sin(w) / (2 * q)
        let a0 = 1 + alpha
        return Biquad(b0: ((1 - cw) / 2) / a0, b1: (1 - cw) / a0,
                      b2: ((1 - cw) / 2) / a0, a1: (-2 * cw) / a0,
                      a2: (1 - alpha) / a0)
    }

    static func highPass(_ f0: Double, _ q: Double, _ fs: Double) -> Biquad {
        let w = 2 * .pi * f0 / fs
        let cw = cos(w), alpha = sin(w) / (2 * q)
        let a0 = 1 + alpha
        return Biquad(b0: ((1 + cw) / 2) / a0, b1: (-(1 + cw)) / a0,
                      b2: ((1 + cw) / 2) / a0, a1: (-2 * cw) / a0,
                      a2: (1 - alpha) / a0)
    }
}

nonisolated enum PeakResponse {
    static func biquad(for f: PeakFilter, sampleRate: Double) -> Biquad {
        .peaking(min(max(f.frequency, 20), sampleRate * 0.45), min(max(f.q, 0.1), 10), f.gainDB, sampleRate)
    }

    static func db(_ f: PeakFilter, at freq: Double, sampleRate: Double) -> Double {
        biquad(for: f, sampleRate: sampleRate).magnitudeDB(at: freq, sampleRate: sampleRate)
    }

    /// A set's combined response in dB: the sum of every filter.
    static func totalDB(_ filters: [PeakFilter], at freq: Double, sampleRate: Double) -> Double {
        filters.reduce(0) { $0 + db($1, at: freq, sampleRate: sampleRate) }
    }
}

// MARK: - Measuring

nonisolated struct ResponseCurve: Equatable {
    /// Band centres, 1/12 octave apart.
    var freqs: [Double]
    /// Level in each band, dB. Only differences along the curve mean anything.
    var db: [Double]
    /// How far each band stands above the room noise, dB.
    var snr: [Double]
}

nonisolated enum SweepAnalysis {
    static let pointsPerOctave = 12.0
    static let lowestCentre = 40.0
    static let highestCentre = 18_000.0

    static var centres: [Double] {
        let n = Int((log2(highestCentre / lowestCentre) * pointsPerOctave).rounded(.down))
        return (0...n).map { lowestCentre * pow(2, Double($0) / pointsPerOctave) }
    }

    /// |FFT|² of `x`, zero-padded to a power of two. Returns bins 0 ..< n/2.
    static func powerSpectrum(_ x: [Float]) -> (power: [Float], fftSize: Int) {
        var n = 1024
        while n < x.count { n <<= 1 }
        let log2n = vDSP_Length(Int(log2(Double(n)).rounded()))
        guard let setup = vDSP_create_fftsetup(log2n, FFTRadix(kFFTRadix2)) else {
            return ([], n)
        }
        defer { vDSP_destroy_fftsetup(setup) }

        // Remove any DC offset so it cannot leak into the lowest bands.
        var mean: Float = 0
        vDSP_meanv(x, 1, &mean, vDSP_Length(x.count))
        var padded = [Float](repeating: 0, count: n)
        var negMean = -mean
        vDSP_vsadd(x, 1, &negMean, &padded, 1, vDSP_Length(x.count))

        var real = [Float](repeating: 0, count: n / 2)
        var imag = [Float](repeating: 0, count: n / 2)
        var power = [Float](repeating: 0, count: n / 2)
        real.withUnsafeMutableBufferPointer { rp in
            imag.withUnsafeMutableBufferPointer { ip in
                var split = DSPSplitComplex(realp: rp.baseAddress!, imagp: ip.baseAddress!)
                padded.withUnsafeBufferPointer { pp in
                    pp.baseAddress!.withMemoryRebound(to: DSPComplex.self, capacity: n / 2) { cp in
                        vDSP_ctoz(cp, 2, &split, 1, vDSP_Length(n / 2))
                    }
                }
                vDSP_fft_zrip(setup, &split, 1, log2n, FFTDirection(FFT_FORWARD))
                vDSP_zvmags(&split, 1, &power, 1, vDSP_Length(n / 2))
            }
        }
        power[0] = 0        // packed DC/Nyquist term, not a real bin
        return (power, n)
    }

    /// Smoothing width in octaves at a given frequency.
    ///
    /// Room resonances in the bass are narrow and are exactly what a correction should catch,
    /// so the bass is resolved to 1/6 octave. Higher up, narrow features are single reflections
    /// that change if the phone moves a hand's width; 1/3 octave keeps the filters from chasing them.
    static func smoothingWidth(at f: Double) -> Double {
        let narrow = 1.0 / 6.0, wide = 1.0 / 3.0
        if f <= 200 { return narrow }
        if f >= 400 { return wide }
        return narrow + (wide - narrow) * log2(f / 200)
    }

    /// Band energy per octave of bandwidth, so that bands of different widths can sit on one curve.
    private static func density(power: [Float], fftSize: Int, sampleRate: Double,
                                centres: [Double]) -> [Double] {
        guard !power.isEmpty else { return centres.map { _ in 0 } }
        var cumulative = [Double](repeating: 0, count: power.count + 1)
        for i in 0..<power.count { cumulative[i + 1] = cumulative[i] + Double(power[i]) }

        let binsPerHz = Double(fftSize) / sampleRate
        return centres.map { fc in
            let width = smoothingWidth(at: fc)
            let half = pow(2, width / 2)
            let lo = min(max(Int((fc / half * binsPerHz).rounded()), 1), power.count - 1)
            let hi = min(max(Int((fc * half * binsPerHz).rounded()), lo + 1), power.count)
            return (cumulative[hi] - cumulative[lo]) / Double(fftSize) / width
        }
    }

    /// - Parameters:
    ///   - recording: microphone samples spanning the whole sweep (silence before and after is
    ///     fine and expected).
    ///   - noise: room noise captured just before the sweep, same conditions.
    static func response(recording: [Float], noise: [Float], sampleRate: Double) -> ResponseCurve {
        let fc = centres
        let (p, n) = powerSpectrum(recording)
        let signal = density(power: p, fftSize: n, sampleRate: sampleRate, centres: fc)

        // Noise energy the recording would contain in each band: the noise sample's band power,
        // scaled up to the recording's length.
        var expectedNoise = [Double](repeating: 0, count: fc.count)
        if noise.count >= 1024 {
            let (np, nn) = powerSpectrum(noise)
            expectedNoise = density(power: np, fftSize: nn, sampleRate: sampleRate, centres: fc)
                .map { $0 / Double(noise.count) * Double(recording.count) }
        }

        var db = [Double](), snr = [Double]()
        for i in 0..<fc.count {
            let s = max(signal[i], 1e-20)
            db.append(10 * log10(s))
            snr.append(expectedNoise[i] > 0 ? 10 * log10(s / expectedNoise[i]) : 99)
        }
        return ResponseCurve(freqs: fc, db: db, snr: snr)
    }
}

// MARK: - Fitting

nonisolated struct CalibrationResult: Equatable {
    /// Peaking filters, in slot order.
    var filters: [PeakFilter]
    /// Level trim, dB, chosen so the calibrated speaker is exactly as loud as the bare one.
    /// Calibration should change the tone, not the volume.
    var preampDB: Double
    /// The range that was corrected. Below it the speaker has simply stopped producing output
    /// and no filter should try to fix that.
    var band: ClosedRange<Double>
}

nonisolated struct Flatness: Equatable {
    /// RMS deviation from the mean level across the band, dB.
    var rms: Double
    /// Largest deviation either way, dB.
    var peak: Double
}

nonisolated enum Calibrator {
    /// The TAS5825M has 15 biquads a channel: 5 are the graphic EQ, 8 the correction, 2 spare.
    static let maxFilters = 8
    /// Boosts cost amplifier headroom and driver excursion; cuts cost nothing.
    static let maxBoost = 6.0
    static let maxCut = -12.0
    /// In the bass the correction only ever cuts. A phone microphone tends to under-read low
    /// frequencies, and "fixing" that would mean boosting bass the speaker already has — the one
    /// mistake here that can overdrive small woofers. Cutting a boomy resonance is safe whatever
    /// the microphone does.
    static let bassBoostBelow = 120.0
    static let maxBassBoost = 0.0

    static func boostLimit(at f: Double) -> Double {
        f < bassBoostBelow ? maxBassBoost : maxBoost
    }
    static let lowestCorrected = 60.0
    /// A phone microphone is not trustworthy enough above this to correct to.
    static let highestCorrected = 10_000.0
    static let minimumSNR = 10.0

    /// Bounds on the level trim; the upper one matches the firmware's.
    static let preampRange = -12.0...6.0

    enum Failure: Error { case tooQuiet, noUsableBand }

    // MARK: loudness

    /// ITU-R BS.1770 "K" weighting, the standard for programme loudness: close to flat, a little
    /// more weight above 2 kHz, none on deep bass.
    private static func kWeighting(_ f: Double) -> Double {
        Biquad.highPass(38.1, 0.5, 48_000).magnitudeDB(at: f, sampleRate: 48_000)
            + Biquad.highShelf(1682, 0.707, 4.0, 48_000).magnitudeDB(at: f, sampleRate: 48_000)
    }

    /// How loud a response would make music, as one number in dB.
    ///
    /// The sweep puts equal energy in every octave — the long-term spectrum of music, near
    /// enough — and the curve's points are evenly spaced in octaves, so summing their energy is
    /// the loudness of that programme through this response. Only the difference between two
    /// curves recorded the same way means anything.
    static func loudness(_ db: [Double], freqs: [Double], counting: [Bool]) -> Double {
        var sum = 0.0
        for i in freqs.indices where counting[i] {
            sum += pow(10, (db[i] + kWeighting(freqs[i])) / 10)
        }
        return 10 * log10(max(sum, 1e-30))
    }

    private static func clampTrim(_ trim: Double, filters: [PeakFilter], fs: Double) -> Double {
        // Also keep the largest combined boost within what the speaker allows.
        var peak = 0.0, f = 20.0
        while f <= 20_000 {
            peak = max(peak, correction(filters, at: f, sampleRate: fs))
            f *= pow(2, 1.0 / 24.0)
        }
        let limited = min(max(trim, preampRange.lowerBound), min(preampRange.upperBound, 9 - peak))
        return (limited * 10).rounded() / 10
    }

    /// Re-level a set from a sweep measured through it: whatever loudness difference from the
    /// bare speaker is still there gets cancelled.
    static func matchLoudness(_ result: CalibrationResult, measuredThroughIt measured: ResponseCurve,
                              bare: ResponseCurve, speakerSampleRate fs: Double) -> CalibrationResult {
        let counting = bare.freqs.indices.map { bare.snr[$0] >= minimumSNR && measured.snr[$0] >= minimumSNR }
        let difference = loudness(bare.db, freqs: bare.freqs, counting: counting)
                       - loudness(measured.db, freqs: measured.freqs, counting: counting)
        var out = result
        out.preampDB = clampTrim(result.preampDB + difference, filters: result.filters, fs: fs)
        return out
    }

    static func correction(_ filters: [PeakFilter], at f: Double, sampleRate: Double) -> Double {
        PeakResponse.totalDB(filters, at: f, sampleRate: sampleRate)
    }

    /// The part of the spectrum worth correcting: from where the speaker's bass has really
    /// arrived (within 3 dB of the midrange) up to the limit of what the microphone can be
    /// trusted for, and only where the sweep was clearly above the room noise. Below that the
    /// drivers have run out of output, and EQ cannot give it back — it can only overdrive them.
    static func usableBand(_ c: ResponseCurve) throws -> ClosedRange<Double> {
        let mid = c.freqs.indices.filter { c.freqs[$0] >= 300 && c.freqs[$0] <= 3000 }
        let midValid = mid.filter { c.snr[$0] >= minimumSNR }
        guard midValid.count >= mid.count / 2, !midValid.isEmpty else { throw Failure.tooQuiet }
        let midLevel = midValid.map { c.db[$0] }.reduce(0, +) / Double(midValid.count)

        guard let start = c.freqs.firstIndex(where: { $0 >= 200 }) else { throw Failure.noUsableBand }
        var lo = start
        while lo > 0, c.freqs[lo - 1] >= lowestCorrected,
              c.db[lo - 1] >= midLevel - 3, c.snr[lo - 1] >= minimumSNR { lo -= 1 }

        guard var hi = c.freqs.firstIndex(where: { $0 >= 5000 }) else { throw Failure.noUsableBand }
        while hi + 1 < c.freqs.count, c.freqs[hi + 1] <= highestCorrected,
              c.db[hi + 1] >= midLevel - 15, c.snr[hi + 1] >= minimumSNR { hi += 1 }

        guard c.freqs[hi] > c.freqs[lo] * 4 else { throw Failure.noUsableBand }
        return c.freqs[lo]...c.freqs[hi]
    }

    static func flatness(_ c: ResponseCurve, in band: ClosedRange<Double>) -> Flatness {
        let idx = c.freqs.indices.filter { band.contains(c.freqs[$0]) }
        guard !idx.isEmpty else { return Flatness(rms: 0, peak: 0) }
        let mean = idx.map { c.db[$0] }.reduce(0, +) / Double(idx.count)
        let dev = idx.map { c.db[$0] - mean }
        return Flatness(rms: sqrt(dev.map { $0 * $0 }.reduce(0, +) / Double(dev.count)),
                        peak: dev.map { abs($0) }.max() ?? 0)
    }

    /// Fit filters to a measurement of the bare speaker.
    static func fit(_ curve: ResponseCurve, speakerSampleRate fs: Double) throws -> CalibrationResult {
        let band = try usableBand(curve)
        let target = wanted(curve: curve, band: band, existing: nil, fs: fs)
        let filters = finish(solve(target: target, freqs: curve.freqs, band: band,
                                   starting: [], fs: fs))

        // First estimate of the trim, from what the filters are calculated to do. The
        // verification sweep replaces it with a measurement.
        let counting = curve.snr.map { $0 >= minimumSNR }
        let predicted = curve.freqs.indices.map {
            curve.db[$0] + correction(filters, at: curve.freqs[$0], sampleRate: fs)
        }
        let trim = loudness(curve.db, freqs: curve.freqs, counting: counting)
                 - loudness(predicted, freqs: curve.freqs, counting: counting)
        return CalibrationResult(filters: filters,
                                 preampDB: clampTrim(trim, filters: filters, fs: fs), band: band)
    }

    /// Improve a correction using a sweep measured *through* it: whatever unevenness is left is
    /// added to what the filters are already doing, and the level is re-matched to the bare
    /// speaker from that same sweep.
    static func refine(_ previous: CalibrationResult, measuredThroughIt curve: ResponseCurve,
                       bare: ResponseCurve, speakerSampleRate fs: Double) -> CalibrationResult {
        let target = wanted(curve: curve, band: previous.band, existing: previous.filters, fs: fs)
        let filters = finish(solve(target: target, freqs: curve.freqs, band: previous.band,
                                   starting: previous.filters, fs: fs))

        // What this sweep would have recorded through the new filters with no trim at all: take
        // the old set's effect out, put the new one in.
        let counting = bare.freqs.indices.map { bare.snr[$0] >= minimumSNR && curve.snr[$0] >= minimumSNR }
        let untrimmed = curve.freqs.indices.map { i -> Double in
            let f = curve.freqs[i]
            return curve.db[i] - previous.preampDB
                 - correction(previous.filters, at: f, sampleRate: fs)
                 + correction(filters, at: f, sampleRate: fs)
        }
        let trim = loudness(bare.db, freqs: bare.freqs, counting: counting)
                 - loudness(untrimmed, freqs: curve.freqs, counting: counting)
        return CalibrationResult(filters: filters,
                                 preampDB: clampTrim(trim, filters: filters, fs: fs),
                                 band: previous.band)
    }

    // MARK: internals

    /// The total correction we want at each point: flat inside the band, and "leave it alone"
    /// outside.
    private static func wanted(curve: ResponseCurve, band: ClosedRange<Double>,
                               existing: [PeakFilter]?, fs: Double) -> [Double] {
        let inBand = curve.freqs.indices.filter { band.contains(curve.freqs[$0]) }
        let mean = inBand.map { curve.db[$0] }.reduce(0, +) / Double(max(inBand.count, 1))
        return curve.freqs.indices.map { i in
            guard band.contains(curve.freqs[i]) else { return 0 }
            let already = existing.map { correction($0, at: curve.freqs[i], sampleRate: fs) } ?? 0
            return min(max(already + (mean - curve.db[i]), maxCut), boostLimit(at: curve.freqs[i]))
        }
    }

    private static func response(of f: PeakFilter, freqs: [Double], fs: Double) -> [Double] {
        freqs.map { PeakResponse.db(f, at: $0, sampleRate: fs) }
    }

    private static func solve(target: [Double], freqs: [Double], band: ClosedRange<Double>,
                              starting: [PeakFilter], fs: Double) -> [PeakFilter] {
        // Points outside the band still count a little, with a target of zero, so a filter near
        // the edge is not free to wreck what lies beyond it.
        let weight = freqs.map { band.contains($0) ? 1.0 : 0.25 }
        let inBand = freqs.indices.filter { band.contains(freqs[$0]) }

        var filters = starting
        var shapes = filters.map { response(of: $0, freqs: freqs, fs: fs) }

        func total() -> [Double] {
            var t = [Double](repeating: 0, count: freqs.count)
            for s in shapes { for i in t.indices { t[i] += s[i] } }
            return t
        }

        // A peaking filter's dB response scales almost linearly with its gain, so each gain has
        // a closed-form least-squares optimum given the others. A few rounds of that settle the set.
        func polishGains(rounds: Int) {
            for _ in 0..<rounds {
                for j in filters.indices {
                    let g = filters[j].gainDB
                    var unit = filters[j]
                    unit.gainDB = abs(g) >= 0.5 ? g : 1
                    let unitShape = response(of: unit, freqs: freqs, fs: fs).map { $0 / unit.gainDB }
                    let all = total()
                    var num = 0.0, den = 0.0
                    for i in freqs.indices {
                        let others = all[i] - shapes[j][i]
                        num += weight[i] * (target[i] - others) * unitShape[i]
                        den += weight[i] * unitShape[i] * unitShape[i]
                    }
                    guard den > 1e-9 else { continue }
                    filters[j].gainDB = min(max(num / den, maxCut),
                                            boostLimit(at: filters[j].frequency))
                    shapes[j] = response(of: filters[j], freqs: freqs, fs: fs)
                }
            }
        }

        polishGains(rounds: starting.isEmpty ? 0 : 3)

        while filters.count < maxFilters {
            let all = total()
            // Worst remaining error inside the band.
            var worst = -1, worstSize = 0.0
            for i in inBand where abs(target[i] - all[i]) > worstSize {
                worstSize = abs(target[i] - all[i]); worst = i
            }
            guard worst >= 0, worstSize >= 1.0 else { break }

            let error = target[worst] - all[worst]

            // Width: how far the error stays on the same side and above half height. That is
            // the definition of a peaking filter's bandwidth.
            var lo = worst, hi = worst
            while lo > 0, (target[lo - 1] - all[lo - 1]) * error > 0,
                  abs(target[lo - 1] - all[lo - 1]) > abs(error) / 2 { lo -= 1 }
            while hi + 1 < freqs.count, (target[hi + 1] - all[hi + 1]) * error > 0,
                  abs(target[hi + 1] - all[hi + 1]) > abs(error) / 2 { hi += 1 }
            let octaves = max(log2(freqs[hi] / freqs[lo]) + 1.0 / SweepAnalysis.pointsPerOctave, 1.0 / 4.0)
            let q = min(max(sqrt(pow(2, octaves)) / (pow(2, octaves) - 1), 0.5), 6)

            let centre = sqrt(freqs[lo] * freqs[hi])
            let gain = min(max(error, maxCut), boostLimit(at: centre))
            let f = PeakFilter(frequency: centre.rounded(), q: (q * 100).rounded() / 100, gainDB: gain)
            filters.append(f)
            shapes.append(response(of: f, freqs: freqs, fs: fs))
            polishGains(rounds: 2)
        }
        polishGains(rounds: 4)
        return filters
    }

    /// What the board will actually be sent: gains to 0.1 dB, and anything that rounds to
    /// nothing dropped.
    private static func finish(_ filters: [PeakFilter]) -> [PeakFilter] {
        filters.filter { abs($0.gainDB) >= 0.3 }.map {
            var g = $0
            g.gainDB = ($0.gainDB * 10).rounded() / 10
            return g
        }
    }
}

// MARK: - Demo board

/// The demo board has no speaker for the microphone to hear, so it makes up a believable room:
/// a speaker whose bass rolls off below 70 Hz, a boomy room mode, a dip from a floor bounce and
/// a few smaller bumps. Played "through" a staged set, the set's effect is added on, so the
/// whole fit, refine and choose runs on it exactly as on a real measurement.
nonisolated enum DemoRoom {
    static func measure(through set: CalibrationResult?, sampleRate fs: Double, run: Int) -> ResponseCurve {
        var rng = SplitMix(seed: 0x5A0B_0001 &+ UInt64(run) &* 0x9E37_79B9)
        let freqs = SweepAnalysis.centres
        let speaker: [Biquad] = [
            .highPass(68, 0.8, fs), .highPass(68, 0.8, fs),
            .lowPass(15_500, 0.7, fs),
        ]
        let room: [PeakFilter] = [
            PeakFilter(frequency: 92, q: 4.5, gainDB: 7),
            PeakFilter(frequency: 160, q: 3, gainDB: 3.5),
            PeakFilter(frequency: 260, q: 2.5, gainDB: -5.5),
            PeakFilter(frequency: 1_700, q: 1.8, gainDB: 3),
            PeakFilter(frequency: 4_600, q: 2.4, gainDB: -4),
            PeakFilter(frequency: 8_200, q: 3, gainDB: 2.5),
        ]
        var db = [Double](), snr = [Double]()
        for f in freqs {
            var level = 62.0 + speaker.reduce(0) { $0 + $1.magnitudeDB(at: f, sampleRate: fs) }
            level += PeakResponse.totalDB(room, at: f, sampleRate: fs)
            if let set { level += set.preampDB + PeakResponse.totalDB(set.filters, at: f, sampleRate: fs) }
            level += rng.gaussian() * 0.35          // what moves between two sweeps
            db.append(level)
            snr.append(level - (f < 120 ? 30 : 24))   // a quiet room, a little noisier in the bass
        }
        return ResponseCurve(freqs: freqs, db: db, snr: snr)
    }

    private struct SplitMix {
        var state: UInt64
        init(seed: UInt64) { state = seed }
        mutating func next() -> UInt64 {
            state &+= 0x9E37_79B9_7F4A_7C15
            var z = state
            z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
            z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
            return z ^ (z >> 31)
        }
        mutating func uniform() -> Double { Double(next() >> 11) / Double(1 << 53) }
        mutating func gaussian() -> Double {
            let u1 = max(uniform(), 1e-12), u2 = uniform()
            return sqrt(-2 * log(u1)) * cos(2 * .pi * u2)
        }
    }
}
