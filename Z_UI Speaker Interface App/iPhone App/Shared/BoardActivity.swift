//
//  BoardActivity.swift
//  Shared by Z_UI and its Live Activity
//

import ActivityKit

/// There's one activity for the board that's connected, and everything about it can change.
nonisolated struct BoardActivity: ActivityAttributes {
    typealias ContentState = BoardGlance
}
