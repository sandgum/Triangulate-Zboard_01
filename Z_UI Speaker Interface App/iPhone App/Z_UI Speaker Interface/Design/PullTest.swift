//
//  PullTest.swift
//  Z_UI Speaker Interface
//
//  `-ZPullTest YES` pulls the card back and forth the way a finger does, prints how its frames
//  went, and quits. For measuring on a phone: run it with
//  `devicectl device process launch --console`, on a Release build.
//

import UIKit

final class PullTest: NSObject {
    private struct Frame {
        /// Which of the pulls, there and back.
        var pull: Int
        /// Under the finger, or let go.
        var held: Bool
        /// Since the frame before.
        var gap: Double
        /// What the main thread worked in that time.
        var busy: Double
    }

    private let pull: Pull
    private let release: (Bool) -> Void
    private var link: CADisplayLink?
    private var began = 0.0, last = 0.0, spent = 0.0
    private var held = false
    private var frames: [Frame] = []
    private static var running: PullTest?

    private static let drag = 0.5, settle = 0.8, rounds = 4

    /// `release` lets go, toward one end.
    static func run(_ pull: Pull, release: @escaping (Bool) -> Void) {
        running = PullTest(pull, release: release)
        running?.start()
    }

    private init(_ pull: Pull, release: @escaping (Bool) -> Void) {
        self.pull = pull
        self.release = release
    }

    private func start() {
        let link = CADisplayLink(target: self, selector: #selector(tick(_:)))
        link.preferredFrameRateRange = CAFrameRateRange(minimum: 80, maximum: 120, preferred: 120)
        link.add(to: .main, forMode: .common)
        self.link = link
        began = CACurrentMediaTime()
    }

    @objc private func tick(_ link: CADisplayLink) {
        let gap = last == 0 ? 0 : link.timestamp - last
        last = link.timestamp
        let now = Double(clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)) / 1e9, busy = now - spent
        spent = now
        let t = CACurrentMediaTime() - began, one = Self.drag + Self.settle
        let step = Int(t / one), at = t - Double(step) * one, down = step % 2 == 0
        guard step < 2 * Self.rounds else { finish(); return }
        if gap > 0 { frames.append(Frame(pull: step, held: at < Self.drag, gap: gap, busy: busy)) }
        if at < Self.drag {
            if !held { held = true; pull.touch(); pull.take() }
            // Off slowly, then faster, to three fifths of the way.
            let go = at / Self.drag
            let way = 0.6 * go * go * (3 - 2 * go)
            pull.follow(CGFloat(down ? way : -way))
        } else if held {
            held = false
            pull.untouch()
            release(down)
        }
    }

    private func finish() {
        link?.invalidate()
        let frame = 1.0 / Double(max(60, UIScreen.main.maximumFramesPerSecond))
        // Every frame in turn: its gap, in half frames (2 is on time), and its work in ms, both in
        // one character (a is 10). A run of 3s is the display slowing to 80 a second.
        func row(_ f: [Frame], _ value: (Frame) -> Double) -> String {
            f.map { String(min(35, Int(value($0).rounded())), radix: 36) }.joined()
        }
        for n in 0..<(2 * Self.rounds) {
            let held = frames.filter { $0.pull == n && $0.held }, free = frames.filter { $0.pull == n && !$0.held }
            print("PULLTEST gaps \(row(held) { $0.gap / frame * 2 })|\(row(free) { $0.gap / frame * 2 })")
            print("PULLTEST work \(row(held) { $0.busy * 1000 })|\(row(free) { $0.busy * 1000 })")
        }
        for (name, held) in [("finger", true), ("spring", false)] {
            let f = frames.filter { $0.held == held }, busy = f.map(\.busy).sorted()
            guard !busy.isEmpty else { continue }
            let late = f.filter { $0.gap > frame * 1.25 }.count, missed = f.filter { $0.gap > frame * 1.75 }.count
            func ms(_ s: Double) -> String { String(format: "%.1f", s * 1000) }
            print("PULLTEST \(name): \(f.count) frames, \(late) late, \(missed) of them by a whole frame, main thread",
                  "\(ms(busy.reduce(0, +) / Double(busy.count))) ms on average, \(ms(busy[busy.count * 95 / 100]))",
                  "at the 95th percentile, \(ms(busy.last ?? 0)) at worst, of \(ms(frame))")
        }
        print("PULLTEST heat \(ProcessInfo.processInfo.thermalState.rawValue), low power \(ProcessInfo.processInfo.isLowPowerModeEnabled)")
        fflush(stdout)
        exit(0)
    }
}
