//
//  LiveActivity.swift
//  Z_UI Speaker Interface
//
//  Keeps the board on the lock screen and in the Dynamic Island in step with the app. What they look
//  like is the Live Activity's own (the "Live Activity" folder).
//

import ActivityKit
import UIKit

/// iOS starts an activity only while the app is open. From then on the board's messages wake the app
/// in the background (`bluetooth-central` in the Info.plist), and each can change what's shown.
final class LiveActivity {
    /// What it should say. Nil without a board of the user's.
    private var wanted: BoardGlance?
    private var shown: BoardGlance?
    private var shownAt = Date.distantPast
    private var activity: Activity<BoardActivity>?
    /// The app is in front. Kept here, since the store is made before the app itself is.
    private var isOpen = false
    /// Looked for one left from the last time that the app ran.
    private var looked = false
    private var soon: Task<Void, Never>?
    private var soonAt = Date.distantPast
    private var leaving: Task<Void, Never>?
    private var overtime = UIBackgroundTaskIdentifier.invalid

    /// Unheard of for this long, it says so itself: iOS may have closed the app.
    private static let trusted: TimeInterval = 180
    /// How long a board may be gone, as it is while it restarts, before the activity ends. iOS gives
    /// an app in the background about 30 seconds.
    private static let patience: TimeInterval = 20
    /// The power alone changes what's shown only this often, since each time costs some battery.
    private static let powerEvery: TimeInterval = 5

    init() {
        let centre = NotificationCenter.default
        func when(_ name: Notification.Name, _ act: @escaping @MainActor () -> Void) {
            centre.addObserver(forName: name, object: nil, queue: .main) { _ in MainActor.assumeIsolated { act() } }
        }
        when(UIApplication.didBecomeActiveNotification) { [weak self] in
            self?.isOpen = true
            self?.show(after: 0.5)
        }
        when(UIApplication.didEnterBackgroundNotification) { [weak self] in self?.isOpen = false }
        // It comes into view as the app leaves it.
        when(UIApplication.willResignActiveNotification) { [weak self] in self?.show(after: 0) }
        when(UIApplication.willTerminateNotification) { Self.endAll() }
    }

    func follow(_ glance: BoardGlance?) {
        let was = wanted, age = Date.now.timeIntervalSince(shownAt)
        wanted = glance
        if glance?.besidesPower != was?.besidesPower {
            // With the app open nobody sees it, so it waits for the wheel to rest.
            show(after: isOpen ? 1 : 0.2)
        } else if glance?.isHere == true, age > Self.trusted / 3 {
            show(after: 0)
        } else if glance != was, !isOpen {
            show(after: max(0.2, Self.powerEvery - age))
        }
    }

    /// At most one at a time, the soonest. A later change meanwhile is picked up when it gets there.
    private func show(after seconds: Double) {
        let due = Date.now + seconds
        guard soon == nil || due < soonAt else { return }
        soon?.cancel()
        soonAt = due
        soon = Task { [weak self] in
            if seconds > 0 { try? await Task.sleep(for: .seconds(seconds)) }
            guard !Task.isCancelled, let self else { return }
            self.soon = nil
            self.show()
        }
    }

    /// Its own button was pressed: says how the board is now, and is done once iOS has it.
    func catchUp() async {
        soon?.cancel()
        soon = nil
        look()
        guard let activity, let glance = wanted else { return }
        shown = glance
        shownAt = .now
        await activity.update(Self.content(glance))
    }

    private func look() {
        guard !looked else { return }
        looked = true
        activity = Activity<BoardActivity>.activities.first { $0.activityState == .active || $0.activityState == .stale }
    }

    private static func content(_ glance: BoardGlance) -> ActivityContent<BoardGlance> {
        ActivityContent(state: glance, staleDate: glance.isHere ? .now + trusted : nil)
    }

    private func show() {
        look()
        if let state = activity?.activityState, state == .ended || state == .dismissed { forget() }
        guard let glance = wanted else {
            stay()
            if let activity { Task { await activity.end(nil, dismissalPolicy: .immediate) } }
            forget()
            return
        }
        if glance.isHere { stay() } else { leave() }
        let content = Self.content(glance)
        if let activity {
            guard glance != shown || Date.now.timeIntervalSince(shownAt) > Self.trusted / 3 else { return }
            Task { await activity.update(content) }
        } else {
            guard glance.isHere, isOpen, ActivityAuthorizationInfo().areActivitiesEnabled else { return }
            // One that ended may still be on the lock screen.
            let old = Activity<BoardActivity>.activities
            activity = try? Activity.request(attributes: BoardActivity(), content: content)
            guard activity != nil else { return }
            Task { for one in old { await one.end(nil, dismissalPolicy: .immediate) } }
        }
        shown = glance
        shownAt = .now
    }

    private func forget() {
        activity = nil
        shown = nil
        shownAt = .distantPast
    }

    // MARK: The board has gone

    /// Ends it unless the board is back in time. It leaves the Dynamic Island at once, and the lock
    /// screen a few minutes later.
    private func leave() {
        guard leaving == nil, activity != nil else { return }
        overtime = UIApplication.shared.beginBackgroundTask { [weak self] in
            MainActor.assumeIsolated { self?.part() }
        }
        leaving = Task { [weak self] in
            try? await Task.sleep(for: .seconds(Self.patience))
            if !Task.isCancelled { self?.part() }
        }
    }

    private func part() {
        guard leaving != nil else { return }
        guard let activity, var last = wanted else { return stay() }
        last.link = .gone
        forget()
        Task {
            await activity.end(ActivityContent(state: last, staleDate: nil), dismissalPolicy: .after(.now + 240))
            stay()
        }
    }

    private func stay() {
        leaving?.cancel()
        leaving = nil
        if overtime != .invalid { UIApplication.shared.endBackgroundTask(overtime) }
        overtime = .invalid
    }

    /// The app is being closed, and nothing would keep it up to date. This has to be done by the time
    /// that it returns.
    private static func endAll() {
        let done = DispatchSemaphore(value: 0)
        Task.detached {
            for activity in Activity<BoardActivity>.activities { await activity.end(nil, dismissalPolicy: .immediate) }
            done.signal()
        }
        _ = done.wait(timeout: .now() + 2)
    }
}
