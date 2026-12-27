//
//  BoardLiveActivity.swift
//  Z_UI Live Activity
//
//  The board on the lock screen and in the Dynamic Island, while Z_UI is connected to it. The app
//  keeps it up to date (Model/LiveActivity.swift). Tapping it opens Z_UI.
//

import ActivityKit
import SwiftUI
import WidgetKit

@main
struct ZboardWidgets: WidgetBundle {
    var body: some Widget { BoardLiveActivity() }
}

struct BoardLiveActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: BoardActivity.self) { context in
            OnLockScreen(glance: context.state, stale: context.isStale)
        } dynamicIsland: { context in
            let glance = context.state, stale = context.isStale
            return DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    TurningBoard(glance: glance, stale: stale)
                        .frame(width: 80, height: 80)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    PowerSwitch(glance: glance, stale: stale)
                        .frame(height: 80)
                }
                DynamicIslandExpandedRegion(.center) {
                    BoardTitle(glance: glance, stale: stale, size: 14)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    VStack(alignment: .leading, spacing: 9) {
                        VolumeLine(glance: glance, stale: stale)
                        ModeChips(glance: glance, stale: stale)
                    }
                    .padding(.horizontal, 6)
                }
            } compactLeading: {
                if glance.hides != .island {
                    TurningBoard(glance: glance, stale: stale, small: true)
                        .frame(width: 27, height: 27)
                }
            } compactTrailing: {
                if glance.hides != .island { PowerRing(glance: glance, stale: stale) }
            } minimal: {
                if glance.hides != .island { PowerRing(glance: glance, stale: stale) }
            }
        }
    }
}

/// The app's black or white behind it, with a little of the wallpaper showing through.
private struct OnLockScreen: View {
    let glance: BoardGlance
    let stale: Bool
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        if glance.hides == .lockScreen {
            Color.clear
                .frame(height: 0)
                .activityBackgroundTint(.clear)
        } else {
            LockScreenGlance(glance: glance, stale: stale)
                .activityBackgroundTint(scheme == .light ? .white.opacity(0.72) : .black.opacity(0.62))
                .activitySystemActionForegroundColor(GlanceInk(scheme).ink)
        }
    }
}
