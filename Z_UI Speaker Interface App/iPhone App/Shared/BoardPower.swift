//
//  BoardPower.swift
//  Shared by Z_UI and its Live Activity
//

import AppIntents

/// The Live Activity's power button. iOS runs this in the app, not in the Live Activity, and starts the
/// app in the background for it if it isn't running.
struct BoardPower: LiveActivityIntent {
    static let title: LocalizedStringResource = "Turn the board on or off"
    /// Only for the button: it isn't offered in Shortcuts.
    static let isDiscoverable = false

    @Parameter(title: "On") var on: Bool

    init() {}
    init(on: Bool) { self.on = on }

    /// What the app does about it (`BoardStore`).
    static var turn: ((Bool) async -> Void)?

    func perform() async throws -> some IntentResult {
        await Self.turn?(on)
        return .result()
    }
}
