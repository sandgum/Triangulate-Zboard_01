//
//  RoomCalibration.swift
//  Z_UI Speaker Interface
//
//  Runs a room calibration, as the SF_01 app does: three sweeps, and the decisions between them.
//    1. Sweep the bare speaker and fit correction filters to what the phone's microphone heard.
//    2. Sweep again through those filters, to see what they really did rather than what the
//       maths predicted, and refine them.
//    3. Sweep a third time through the refined set.
//  Whichever set measured flatter is kept, and its level matched to the bare speaker's.
//
//  The board holds each candidate as a "staged" set that only measurement sweeps play through,
//  so nothing you listen to changes until you choose to keep the result. The correction sits
//  underneath the graphic EQ: the EQ's bands and presets start from the corrected response.
//
//  The demo board has no speaker to measure, so there the room is made up (DemoRoom) and no
//  microphone is used; everything else runs as it would on a board.
//

import Foundation
import Observation

@Observable
final class RoomCalibration {
    enum Phase: Equatable {
        case idle
        case sweeping(step: Int, title: String)
        case finished
        case failed(String)
    }

    static let sweepCount = 3

    private(set) var phase: Phase = .idle
    private(set) var before: ResponseCurve?
    private(set) var after: ResponseCurve?
    private(set) var result: CalibrationResult?
    /// True once the result has been kept on the board.
    private(set) var kept = false
    /// When the sweep under way started, for its progress bar.
    private(set) var sweepStarted: Date?

    @ObservationIgnored private let recorder = MicRecorder()
    @ObservationIgnored private var task: Task<Void, Never>?

    var isRunning: Bool {
        if case .sweeping = phase { return true }
        return false
    }

    var flatnessBefore: Flatness? {
        guard let before, let band = result?.band else { return nil }
        return Calibrator.flatness(before, in: band)
    }

    var flatnessAfter: Flatness? {
        guard let after, let band = result?.band else { return nil }
        return Calibrator.flatness(after, in: band)
    }

    /// How long one step takes: a second of room noise, the sweep, and a tail for Bluetooth
    /// latency and the room's decay. The demo's made-up room takes a moment, not a sweep.
    func stepSeconds(_ store: BoardStore) -> Double {
        store.isDemo ? Self.demoStep : 1 + store.state.sweepSeconds + 1.6
    }

    private static let demoStep = 2.4

    func start(with store: BoardStore) {
        guard !isRunning else { return }
        before = nil; after = nil; result = nil; kept = false
        task = Task { await run(store) }
    }

    func cancel(with store: BoardStore) {
        task?.cancel()
        task = nil
        recorder.stop()
        store.send(.measure(0))
        store.send(.calDrop)
        phase = .idle
        sweepStarted = nil
    }

    /// Makes the measured correction the board's own, in use from now on.
    func keep(with store: BoardStore) {
        guard result != nil, !kept else { return }
        store.send(.calKeep)
        store.state.calStored = true
        store.state.calOn = true
        kept = true
    }

    func discard(with store: BoardStore) {
        store.send(.calDrop)
        reset()
    }

    /// Clears the result off the screen once it has been kept.
    func reset() {
        before = nil; after = nil; result = nil; kept = false
        phase = .idle
    }

    // MARK: The run

    private struct Problem: Error { let message: String }

    private func run(_ store: BoardStore) async {
        let demo = store.isDemo
        do {
            guard demo || store.state.canCalibrate else {
                throw Problem(message: "This board's firmware can't play the measurement sweep yet.")
            }
            if !demo {
                guard await MicRecorder.requestPermission() else {
                    throw Problem(message: "Room correction needs the microphone. Allow it in Settings › Privacy & Security › Microphone.")
                }
                phase = .sweeping(step: 1, title: "Measuring the speaker")
                do { try recorder.start() }
                catch { throw Problem(message: "Couldn't start the microphone: \(error.localizedDescription)") }
            }
            defer { recorder.stop() }

            let rate = store.state.sampleRate
            // The level match compares sweeps, so they must all be played at one volume.
            let volume = store.state.volume
            func volumeUnchanged() throws {
                guard store.state.volume == volume else {
                    throw Problem(message: "The volume changed during the sweeps, so their levels can't be compared. Run it again without touching the volume.")
                }
            }

            let raw = try await sweep(1, mode: 1, through: nil, title: "Measuring the speaker", store)
            let first: CalibrationResult
            do { first = try Calibrator.fit(raw, speakerSampleRate: rate) }
            catch Calibrator.Failure.tooQuiet {
                throw Problem(message: "The sweep was too quiet to hear over the room. Turn the board up, or try when it's quieter.")
            } catch {
                throw Problem(message: "Too little of the sweep reached the phone. Move it closer and try again.")
            }
            stage(first, store)

            let check1 = try await sweep(2, mode: 2, through: first, title: "Checking the correction", store)
            try volumeUnchanged()
            let second = Calibrator.refine(first, measuredThroughIt: check1, bare: raw, speakerSampleRate: rate)
            stage(second, store)

            let check2 = try await sweep(3, mode: 2, through: second, title: "Checking the refined correction", store)
            try volumeUnchanged()

            // Trust the measurements, not the plan: keep whichever set measured flatter. Either
            // way its level is set from a sweep played through that very set, so the corrected
            // speaker is as loud as the bare one.
            let f1 = Calibrator.flatness(check1, in: first.band)
            let f2 = Calibrator.flatness(check2, in: first.band)
            let chosen: CalibrationResult
            if f2.rms <= f1.rms {
                chosen = Calibrator.matchLoudness(second, measuredThroughIt: check2, bare: raw, speakerSampleRate: rate)
                after = check2
            } else {
                chosen = Calibrator.matchLoudness(first, measuredThroughIt: check1, bare: raw, speakerSampleRate: rate)
                after = check1
            }
            stage(chosen, store)
            result = chosen
            before = raw
            sweepStarted = nil
            phase = .finished
        } catch is CancellationError {
            recorder.stop()
            sweepStarted = nil
            if isRunning { phase = .idle }
        } catch let p as Problem {
            fail(p.message, store)
        } catch {
            fail(error.localizedDescription, store)
        }
    }

    private func fail(_ message: String, _ store: BoardStore) {
        store.send(.measure(0))
        store.send(.calDrop)
        sweepStarted = nil
        phase = .failed(message)
    }

    private func stage(_ c: CalibrationResult, _ store: BoardStore) {
        store.send(.calSet(preampDB: c.preampDB, filters: c.filters))
    }

    /// One sweep: a second of room noise, the sweep itself, and a tail for Bluetooth latency
    /// and the room's decay.
    private func sweep(_ step: Int, mode: Int, through set: CalibrationResult?, title: String,
                       _ store: BoardStore) async throws -> ResponseCurve {
        phase = .sweeping(step: step, title: title)
        sweepStarted = .now

        if store.isDemo {
            try await Task.sleep(for: .seconds(Self.demoStep))
            let rate = store.state.sampleRate
            return await Task.detached(priority: .userInitiated) {
                DemoRoom.measure(through: set, sampleRate: rate, run: step)
            }.value
        }

        guard store.status == .connected else { throw Problem(message: "The board disconnected.") }
        recorder.reset()
        try await Task.sleep(for: .seconds(1.0))
        let noiseEnd = recorder.count

        store.send(.measure(mode))
        try await Task.sleep(for: .seconds(store.state.sweepSeconds + 1.6))

        guard store.status == .connected else { throw Problem(message: "The board disconnected.") }

        let all = recorder.snapshot()
        let rate = recorder.sampleRate
        guard noiseEnd > Int(0.5 * rate), all.count > noiseEnd + Int(3 * rate) else {
            throw Problem(message: "The microphone didn't deliver any sound.")
        }
        // The first moments after the microphone opens are not representative.
        let noise = Array(all[Int(0.25 * rate)..<noiseEnd])
        let recording = Array(all[noiseEnd...])

        if (recording.map { abs($0) }.max() ?? 0) >= 0.99 {
            throw Problem(message: "The microphone overloaded. Turn the board down a little, or hold the phone further away.")
        }

        return await Task.detached(priority: .userInitiated) {
            SweepAnalysis.response(recording: recording, noise: noise, sampleRate: rate)
        }.value
    }
}
