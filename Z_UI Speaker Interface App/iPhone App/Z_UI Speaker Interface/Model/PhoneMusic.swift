//
//  PhoneMusic.swift
//  Z_UI Speaker Interface
//
//  What the phone's Music app is playing, read and controlled straight from the phone.
//

import MediaPlayer
import Observation
import UIKit

/// The Music app's track, artwork and position, and its play, pause and skip controls.
///
/// iOS lets an app read and control only the Music app (Apple Music and the music library)
/// this way: other apps' tracks are private to them. Those reach the app through a board
/// instead, which hears every app's track over Bluetooth (AVRCP) and passes it on.
@Observable
final class PhoneMusic {
    private(set) var nowPlaying = NowPlaying()
    private(set) var artwork: UIImage?
    /// Whether the app may see the Music app at all.
    private(set) var access = MPMediaLibrary.authorizationStatus()

    @ObservationIgnored private let player = MPMusicPlayerController.systemMusicPlayer
    @ObservationIgnored private var observers: [NSObjectProtocol] = []
    @ObservationIgnored private var ticker: Task<Void, Never>?
    @ObservationIgnored private var artworkFor: MPMediaEntityPersistentID?
    @ObservationIgnored private var soughtAt = Date.distantPast

    /// Asks for access the first time, then follows the Music app from here on.
    func start() {
        switch MPMediaLibrary.authorizationStatus() {
        case .authorized:
            access = .authorized
            follow()
        case .notDetermined:
            MPMediaLibrary.requestAuthorization { status in
                Task { @MainActor [weak self] in
                    self?.access = status
                    if status == .authorized { self?.follow() }
                }
            }
        case let status:
            access = status
        }
    }

    // MARK: Controls

    func togglePlay() {
        guard access == .authorized else { return }
        if player.playbackState == .playing {
            player.pause()
            nowPlaying.isPlaying = false
        } else {
            player.play()
            nowPlaying.isPlaying = true
        }
    }

    func next() {
        guard access == .authorized else { return }
        player.skipToNextItem()
    }

    /// iPod rule: past the first 3 seconds, back to the start of the track; otherwise the one before.
    func previous() {
        guard access == .authorized else { return }
        if player.currentPlaybackTime > 3 {
            player.skipToBeginning()
            nowPlaying.position = 0
        } else {
            player.skipToPreviousItem()
        }
    }

    /// Jumps to `t` seconds into the track. Scrubbing sends one of these when the wheel rests.
    func seek(to t: Double) {
        guard access == .authorized, player.nowPlayingItem != nil else { return }
        nowPlaying.position = t
        soughtAt = .now
        player.currentPlaybackTime = t
    }

    /// Just scrubbed: the Music app may not have caught up, so its clock isn't the truth yet.
    private var justSought: Bool { Date.now.timeIntervalSince(soughtAt) < 1 }

    // MARK: Following the Music app

    private func follow() {
        guard observers.isEmpty else { refresh(); return }
        player.beginGeneratingPlaybackNotifications()
        let centre = NotificationCenter.default
        let changed: (Notification) -> Void = { [weak self] _ in
            MainActor.assumeIsolated { self?.refresh() }
        }
        observers = [
            centre.addObserver(forName: .MPMusicPlayerControllerNowPlayingItemDidChange,
                               object: player, queue: .main, using: changed),
            centre.addObserver(forName: .MPMusicPlayerControllerPlaybackStateDidChange,
                               object: player, queue: .main, using: changed),
            // Anything may have changed while the app was away.
            centre.addObserver(forName: UIApplication.didBecomeActiveNotification,
                               object: nil, queue: .main, using: changed),
        ]
        refresh()
        // The position, once a second while playing.
        ticker = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(1))
                self?.tick()
            }
        }
    }

    private func refresh() {
        let item = player.nowPlayingItem
        var np = NowPlaying()
        if let item {
            np.title = item.title ?? ""
            np.artist = item.artist ?? ""
            np.album = item.albumTitle ?? ""
            np.duration = item.playbackDuration
            np.position = justSought ? nowPlaying.position : Self.time(player.currentPlaybackTime)
        }
        np.isPlaying = player.playbackState == .playing
        if np != nowPlaying { nowPlaying = np }

        let id = item?.persistentID
        if id != artworkFor {
            artworkFor = id
            artwork = item?.artwork?.image(at: CGSize(width: 800, height: 800))
        }
    }

    private func tick() {
        guard nowPlaying.isPlaying, !justSought else { return }
        let t = Self.time(player.currentPlaybackTime)
        if abs(t - nowPlaying.position) >= 0.5 { nowPlaying.position = t }
    }

    private static func time(_ t: TimeInterval) -> Double { t.isFinite ? max(0, t) : 0 }
}
