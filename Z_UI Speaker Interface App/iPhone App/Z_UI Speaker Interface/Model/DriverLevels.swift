//
//  DriverLevels.swift
//  Z_UI Speaker Interface
//
//  Each speaker's own level, and what to say when the board lowers them.
//

import Foundation

/// A speaker's own level, whatever the volume is: in dB under full output. The board lowers them by
/// itself when the music goes over its current limit, and remembers them for each power supply.
enum DriverLevel {
    static let range = -30...0

    /// "−6 dB", with a real minus.
    static func text(_ db: Int) -> String { db == 0 ? "0 dB" : "−\(abs(db)) dB" }
    /// Along the slider, 0–100.
    static func percent(_ db: Int) -> Int { (db - range.lowerBound) * 100 / (range.upperBound - range.lowerBound) }
}

/// Which words to show when the board has lowered the speakers' levels. The first time says so. If it
/// goes on, one note takes its place and stays the only one, until the music has kept within the
/// limit for a while or the levels are set by hand.
struct ClampNotes: Equatable {
    enum Note: String { case clamped, further }

    private(set) var note: Note?
    /// The board's own count of how often it did, as last heard. Nil until a board says one.
    private(set) var seen: Int?
    private var last: Date?
    private var said = false

    /// Clamps closer together than this belong together.
    static let together: TimeInterval = 600

    init(seen: Int? = nil, note: Note? = nil) {
        self.seen = seen
        self.note = note
    }

    /// The board reported its count. It starts again at 0 if its memory is wiped.
    mutating func count(_ clamps: Int, at now: Date = .now) {
        guard clamps != seen else { return }
        let first = seen == nil
        seen = clamps
        guard !first, clamps > 0 else { return }
        if let last, now.timeIntervalSince(last) < Self.together {
            if !said { note = .further }
            said = true
        } else {
            note = .clamped
            said = false
        }
        last = now
    }

    mutating func putAway() { note = nil }

    /// The levels were set by hand: what happens next is news again.
    mutating func settle() {
        note = nil
        last = nil
        said = false
    }
}
