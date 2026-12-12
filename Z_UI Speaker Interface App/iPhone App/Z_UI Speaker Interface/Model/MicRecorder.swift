//
//  MicRecorder.swift
//  Z_UI Speaker Interface
//
//  Captures the phone's built-in microphone for a room measurement. Ported from the SF_01 app.
//

import AVFoundation

/// Records the built-in microphone into memory. The tap runs on the audio thread, so the
/// samples sit behind a lock.
nonisolated final class MicRecorder: @unchecked Sendable {
    private var engine: AVAudioEngine?
    private let lock = NSLock()
    private var samples: [Float] = []
    private var running = false

    /// Rate the microphone is actually delivering, known once started.
    private(set) var sampleRate: Double = 48_000

    enum Failure: LocalizedError {
        case noInput
        var errorDescription: String? { "iOS did not provide a usable microphone." }
    }

    static func requestPermission() async -> Bool {
        await AVAudioApplication.requestRecordPermission()
    }

    func start() throws {
        let session = AVAudioSession.sharedInstance()
        // Measurement mode turns off the gain control, noise suppression and voice EQ that iOS
        // otherwise applies — all of which would be "corrected" into the speaker as if they were
        // its response.
        try session.setCategory(.record, mode: .measurement, options: [])
        // Headphones or a headset would otherwise supply the microphone.
        if let builtIn = session.availableInputs?.first(where: { $0.portType == .builtInMic }) {
            try session.setPreferredInput(builtIn)
        }
        try session.setActive(true)

        // A fresh engine each time: one created before the session was set up can hold on to a
        // stale input format.
        let engine = AVAudioEngine()
        let input = engine.inputNode
        let format = input.outputFormat(forBus: 0)
        // Tapping a node with no real format is a crash, not an error.
        guard format.sampleRate > 0, format.channelCount > 0 else {
            try? session.setActive(false, options: .notifyOthersOnDeactivation)
            throw Failure.noInput
        }
        sampleRate = format.sampleRate
        reset()

        input.installTap(onBus: 0, bufferSize: 4096, format: format) { [weak self] buffer, _ in
            guard let self, let channels = buffer.floatChannelData else { return }
            let chunk = UnsafeBufferPointer(start: channels[0], count: Int(buffer.frameLength))
            self.lock.lock()
            self.samples.append(contentsOf: chunk)
            self.lock.unlock()
        }
        engine.prepare()
        do {
            try engine.start()
        } catch {
            input.removeTap(onBus: 0)
            try? session.setActive(false, options: .notifyOthersOnDeactivation)
            throw error
        }
        self.engine = engine
        running = true
    }

    func stop() {
        guard running else { return }
        running = false
        engine?.inputNode.removeTap(onBus: 0)
        engine?.stop()
        engine = nil
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    /// Drop what has been captured so far and keep recording.
    func reset() {
        lock.lock()
        samples.removeAll(keepingCapacity: true)
        lock.unlock()
    }

    var count: Int {
        lock.lock(); defer { lock.unlock() }
        return samples.count
    }

    func snapshot() -> [Float] {
        lock.lock(); defer { lock.unlock() }
        return samples
    }
}
