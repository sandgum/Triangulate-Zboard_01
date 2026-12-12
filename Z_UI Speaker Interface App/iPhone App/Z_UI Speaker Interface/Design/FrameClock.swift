//
//  FrameClock.swift
//  Z_UI Speaker Interface
//
//  A display-synced tick for motion that has to be simulated frame by frame (the click
//  wheel's coast). Runs at the screen's full rate: 60 Hz, or 120 Hz on ProMotion iPhones
//  (the app's Info.plist sets CADisableMinimumFrameDurationOnPhone).
//

import QuartzCore

final class FrameClock: NSObject {
    private var link: CADisplayLink?
    private var last: CFTimeInterval = 0
    /// Called every frame with the seconds since the last one. Return false to stop.
    private var onFrame: ((Double) -> Bool)?

    var isRunning: Bool { link != nil }

    func start(_ onFrame: @escaping (Double) -> Bool) {
        stop()
        self.onFrame = onFrame
        last = 0
        let link = CADisplayLink(target: self, selector: #selector(tick(_:)))
        link.preferredFrameRateRange = CAFrameRateRange(minimum: 60, maximum: 120, preferred: 120)
        link.add(to: .main, forMode: .common)
        self.link = link
    }

    func stop() {
        link?.invalidate()
        link = nil
        onFrame = nil
    }

    @objc private func tick(_ link: CADisplayLink) {
        let now = link.timestamp
        let dt = last == 0 ? link.duration : now - last
        last = now
        if onFrame?(min(dt, 1.0 / 20)) == false { stop() }
    }
}
