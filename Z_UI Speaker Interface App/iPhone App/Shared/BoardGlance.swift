//
//  BoardGlance.swift
//  Shared by Z_UI and its Live Activity
//
//  The little that the Live Activity and the Dynamic Island say about the board.
//

import Foundation

nonisolated struct BoardGlance: Codable, Hashable {
    enum Link: String, Codable {
        case on, standby
        /// Just gone: out of range, off, or restarting. It may be back in a moment.
        case lost
        /// It hasn't come back.
        case gone
    }

    /// Something the board is set to: its input, its output, karaoke.
    struct Mode: Codable, Hashable {
        var name: String
        /// Its SF Symbol.
        var symbol: String
    }

    var link: Link
    var name: String
    var volume: Int
    var modes: [Mode]
    /// About the music's own connection, while it isn't this phone's.
    var music: String?
    /// It can be turned on and off from here. Not in what an older Z_UI wrote, nor is the rest below.
    var hasSwitch: Bool? = nil
    /// The power that it draws, averaged over the last few seconds, and the most that it may.
    var watts: Int? = nil
    var mostWatts: Int? = nil

    /// Where the user doesn't want it. iOS has no such choice: an activity is in both places or in
    /// neither, so in this one it's left empty.
    enum Place: String, Codable { case island, lockScreen }
    var hides: Place? = nil

    var isHere: Bool { link == .on || link == .standby }

    /// All but the power, which never quite stands still.
    var besidesPower: BoardGlance {
        var rest = self
        rest.watts = nil
        return rest
    }
}
