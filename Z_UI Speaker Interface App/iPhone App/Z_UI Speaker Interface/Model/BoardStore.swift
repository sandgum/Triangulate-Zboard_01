//
//  BoardStore.swift
//  Z_UI Speaker Interface
//
//  The single source of truth the views read from. Changes show at once
//  (optimistic) and are sent to the board, throttled while the wheel spins.
//

import Foundation
import Observation
import MediaPlayer
import UIKit

enum LinkStatus: Equatable {
    case demo, connecting, connected, offline
}

@Observable
final class BoardStore {
    var state = BoardState()
    /// The board's track position and power draw, as they stream in.
    let live = LiveReading()
    private(set) var status: LinkStatus = .demo
    private(set) var discovered: [DiscoveredBoard] = []
    private(set) var isScanning = false
    private(set) var bluetoothNote: String?
    private(set) var connectedID: UUID?
    /// The phone's Music app: the track shown and controlled when no board is connected.
    let phone = PhoneMusic()

    @ObservationIgnored private let ble = BLEBoardLink()
    private(set) var updating = false
    private(set) var updateNote = ""

    func installFirmware(_ url: URL) {
        guard !isDemo, !updating else { return }
        let id = connectedID
        updating = true
        updateNote = "Reading firmware…"
        Task {
            let bytes = await Task.detached { () -> Data? in
                let scoped = url.startAccessingSecurityScopedResource()
                defer { if scoped { url.stopAccessingSecurityScopedResource() } }
                guard let file = try? FileHandle(forReadingFrom: url) else { return nil }
                defer { try? file.close() }
                return try? file.read(upToCount: 0x7f0001)
            }.value
            guard !isDemo, connectedID == id, let bytes, (256...0x7f0000).contains(bytes.count),
                  bytes.first == 0xe9 else {
                updateNote = "Check the connection and select zboard_01.bin."
                updating = false
                return
            }
            ble.update(bytes)
        }
    }
    @ObservationIgnored private var demo: DemoBoardLink?
    @ObservationIgnored private var throttles: [String: Task<Void, Never>] = [:]
    @ObservationIgnored private var lastLocalEdit: [String: Date] = [:]
    /// While scrubbing: where the wheel has taken the track. Shown at once, and sent as one
    /// seek when the wheel comes to rest (`commitScrub`), so the player isn't asked to jump on
    /// every click. Belongs to the track it was started on.
    private(set) var scrubTarget: Double?
    @ObservationIgnored private var scrubTitle = ""
    private static let lastBoardKey = "lastBoardID"

    init(startInDemo: Bool = true) {
        ble.onPatch = { [weak self] patch in self?.receive(patch) }
        ble.onUpdate = { [weak self] message, active in
            self?.updateNote = message
            self?.updating = active
        }
        ble.onDiscover = { [weak self] board in self?.found(board) }
        ble.onEvent = { [weak self] event in self?.handle(event) }
        if startInDemo { startDemo() }
        if let saved = UserDefaults.standard.string(forKey: Self.lastBoardKey), let id = UUID(uuidString: saved) {
            status = .connecting
            ble.connect(to: id)
        }
    }

    private var active: (any BoardLink)? { status == .connected ? ble : demo }

    /// No real board: the demo's made-up values, and a made-up room for calibration.
    var isDemo: Bool { status != .connected }

    /// Room calibration's commands go out as they are, in order, never throttled.
    func send(_ command: BoardCommand) { active?.send(command) }

    /// Room correction in use, or bypassed.
    func setCalibration(on: Bool) {
        guard state.calStored else { return }
        state.calOn = on
        active?.send(.calOn(on))
    }

    func removeCalibration() {
        state.calStored = false
        state.calOn = false
        active?.send(.calClear)
    }

    // MARK: Connection

    func startDemo() {
        ble.disconnect()
        connectedID = nil
        demo?.stop()
        state.custom = []
        let d = DemoBoardLink(state: state)
        d.onPatch = { [weak self] patch in self?.receive(patch, fromDemo: true) }
        demo = d
        status = .demo
        d.start()
    }

    func scan() {
        discovered.removeAll()
        ble.startScan()
    }

    func stopScan() { ble.stopScan() }

    func connect(_ board: DiscoveredBoard) {
        status = .connecting
        ble.connect(to: board.id)
    }

    func disconnect() {
        UserDefaults.standard.removeObject(forKey: Self.lastBoardKey)
        startDemo()
    }

    private func found(_ board: DiscoveredBoard) {
        if let i = discovered.firstIndex(where: { $0.id == board.id }) {
            discovered[i] = board
        } else {
            discovered.append(board)
        }
    }

    private func handle(_ event: BLEBoardLink.Event) {
        switch event {
        case .unavailable(let why):
            bluetoothNote = why
            isScanning = false
            if status == .connecting { status = demo != nil ? .demo : .offline }
        case .ready:
            bluetoothNote = nil
        case .scanning(let on):
            isScanning = on
        case .connected(let id, let name):
            demo?.stop()
            demo = nil
            connectedID = id
            state.name = name
            // Custom controls are the firmware's: this board's come with its sync reply.
            state.custom = []
            status = .connected
            UserDefaults.standard.set(id.uuidString, forKey: Self.lastBoardKey)
        case .disconnected:
            if status == .connected || status == .connecting { status = .offline }
        case .failed:
            status = demo != nil ? .demo : .offline
        }
    }

    private func receive(_ patch: BoardPatch, fromDemo: Bool = false) {
        if fromDemo && status == .connected { return }
        var p = patch
        // Don't let an echo of an older value fight the finger on the wheel.
        if recentlyEdited("vol") { p.vol = nil }
        if recentlyEdited("eq") { p.eq = nil }
        if recentlyEdited("led") { p.led = nil }
        if recentlyEdited("pos") { p.pos = nil }
        if recentlyEdited("karaoke") { p.karaoke = nil }
        p.ctl = p.ctl?.map { c in
            var c = c
            if recentlyEdited(Self.controlKey(c.id)) { c.value = nil }
            return c
        }
        // The readings that stream in go to `live`, and only when they change. The rest goes
        // to `state` only if it changes it: every screen reads `state`, and redraws when it's set.
        if let v = p.pos {
            if live.position != v { live.position = v }
            p.pos = nil
        }
        if let v = p.v {
            if live.volts != v { live.volts = v }
            p.v = nil
        }
        if let v = p.i {
            if live.amps != v { live.amps = v }
            p.i = nil
        }
        var next = state
        next.apply(p)
        if next != state { state = next }
    }

    private func recentlyEdited(_ key: String) -> Bool {
        guard let t = lastLocalEdit[key] else { return false }
        return Date.now.timeIntervalSince(t) < 0.5
    }

    /// Sends at once, then at most every 60 ms with the latest value.
    private func throttled(_ key: String, _ make: @escaping () -> BoardCommand) {
        lastLocalEdit[key] = .now
        guard throttles[key] == nil else { return }
        active?.send(make())
        throttles[key] = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(60))
            guard let self else { return }
            self.throttles[key] = nil
            self.active?.send(make())
        }
    }

    // MARK: Controls

    func nudgeVolume(_ delta: Int) -> WheelResult {
        let v = min(100, max(0, state.volume + delta))
        guard v != state.volume else { return .blocked }
        state.volume = v
        throttled("vol") { [unowned self] in .volume(self.state.volume) }
        return .moved
    }

    // MARK: Now playing

    /// A connected board hears every app's track over Bluetooth (AVRCP) and passes it on, and
    /// plays, pauses and skips whatever app is playing. Without one, or while the board has no
    /// track to tell (another input, or firmware without AVRCP), the phone's Music app.
    var trackFromBoard: Bool {
        LaunchOptions.demoTrack || (status == .connected && !state.nowPlaying.title.isEmpty)
    }

    /// The track as it plays, before any scrub that's still to be sent.
    private var playing: NowPlaying { trackFromBoard ? boardTrack : phone.nowPlaying }

    /// The board's track, where it is now.
    private var boardTrack: NowPlaying {
        var np = state.nowPlaying
        np.position = live.position
        return np
    }

    var nowPlaying: NowPlaying {
        var np = playing
        if let t = scrubTarget, np.title == scrubTitle { np.position = t }
        return np
    }

    /// The cover. A board sends none, so a board's track shows the Music app's cover when
    /// that's the same track.
    var artwork: UIImage? {
        if LaunchOptions.demoTrack { return UIImage(named: "DemoArt") }
        guard trackFromBoard else { return phone.artwork }
        let board = state.nowPlaying.title, phoneTitle = phone.nowPlaying.title
        guard !board.isEmpty, board.caseInsensitiveCompare(phoneTitle) == .orderedSame else { return nil }
        return phone.artwork
    }

    /// Under "Nothing playing": what to do about it.
    var nothingPlayingHint: String {
        if trackFromBoard { return "Play something on your phone" }
        switch phone.access {
        case .denied, .restricted: return "Allow Media & Apple Music in Settings"
        case .notDetermined: return ""
        default: return "Play something in Music"
        }
    }

    func togglePlay() {
        guard trackFromBoard else { phone.togglePlay(); return }
        state.nowPlaying.isPlaying.toggle()
        active?.send(state.nowPlaying.isPlaying ? .play : .pause)
    }

    /// Scrubbing: `step` ticks along the track's tick row of `ticks`, landing on a tick. Only the
    /// screen moves while the wheel turns; `commitScrub` sends the place once it rests.
    func scrub(_ step: Int, ticks: Int) -> WheelResult {
        let np = nowPlaying
        guard np.duration > 0 else { return .blocked }
        let tick = np.duration / Double(ticks)
        // The next tick in the turn's direction, as on the other scales.
        let marks = np.position / tick
        let base = step > 0 ? (marks + 1e-6).rounded(.down) : (marks - 1e-6).rounded(.up)
        let end = max(0, np.duration - 1)               // the very end would skip the track
        let target = min(end, max(0, (base + Double(step)) * tick))
        guard abs(target - np.position) > 0.01 else { return .blocked }

        if scrubTarget == nil || scrubTitle != np.title { scrubTitle = np.title }
        scrubTarget = target
        return target == 0 || target == end ? .movedToEnd : .moved
    }

    /// Sends a scrub's place, once: the Music app's track jumps there itself, even when a board
    /// passes it on. Any other app's asks the board, which can only for sources that seek (see
    /// BLE_PROTOCOL: AVRCP has no seek). Dropped if the track changed meanwhile.
    func commitScrub() {
        guard let target = scrubTarget else { return }
        scrubTarget = nil
        let np = playing
        guard np.title == scrubTitle, np.duration > 0 else { return }

        if trackFromBoard {
            live.position = target
            lastLocalEdit["pos"] = .now
            let musicHasIt = !LaunchOptions.demoTrack && !np.title.isEmpty
                && phone.nowPlaying.title.caseInsensitiveCompare(np.title) == .orderedSame
            if musicHasIt {
                phone.seek(to: target)
            } else {
                active?.send(.seek(Int(target.rounded())))
            }
        } else {
            phone.seek(to: target)
        }
    }

    func next() { trackFromBoard ? active?.send(.next) : phone.next() }
    func previous() { trackFromBoard ? active?.send(.previous) : phone.previous() }

    func select(_ input: InputSource) {
        guard input != state.input else { return }
        state.input = input
        active?.send(.input(input))
    }

    func toggleChannel() {
        state.channel = state.channel.toggled
        active?.send(.channel(state.channel))
    }

    /// Karaoke mode is the ESP32's: the app switches it, and the board's reply is the truth.
    func toggleKaraoke() {
        state.karaoke.toggle()
        lastLocalEdit["karaoke"] = .now
        active?.send(.karaoke(state.karaoke))
    }

    func nudgeEQ(band: Int, by delta: Int) -> WheelResult {
        let g = min(EQBands.range.upperBound, max(EQBands.range.lowerBound, state.eq[band] + delta))
        guard g != state.eq[band] else { return .blocked }
        state.eq[band] = g
        throttled("eq") { [unowned self] in .eq(self.state.eq) }
        return .moved
    }

    func resetEQ(band: Int) {
        guard state.eq[band] != 0 else { return }
        state.eq[band] = 0
        throttled("eq") { [unowned self] in .eq(self.state.eq) }
    }

    func apply(_ preset: EQPreset) {
        state.eq = preset.gains
        throttled("eq") { [unowned self] in .eq(self.state.eq) }
    }

    func nudgeLED(_ delta: Int) -> WheelResult {
        let v = min(100, max(0, state.led + delta))
        guard v != state.led else { return .blocked }
        state.led = v
        throttled("led") { [unowned self] in .led(self.state.led) }
        return .moved
    }

    // MARK: Custom controls (BLE_PROTOCOL.md §9)

    /// Presses a custom button. It has no state: the board does what it does.
    func pressControl(_ id: String) {
        active?.send(.control(id: id, value: nil))
    }

    func toggleControl(_ id: String) {
        guard let i = state.custom.firstIndex(where: { $0.id == id }) else { return }
        state.custom[i].isOn.toggle()
        lastLocalEdit[Self.controlKey(id)] = .now
        active?.send(.control(id: id, value: .bool(state.custom[i].isOn)))
    }

    /// Moves a custom slider, sent like the LEDs: at once, then at most every 60 ms.
    func nudgeControl(_ id: String, by delta: Int) -> WheelResult {
        guard let i = state.custom.firstIndex(where: { $0.id == id }) else { return .ignored }
        let v = min(100, max(0, state.custom[i].level + delta))
        guard v != state.custom[i].level else { return .blocked }
        state.custom[i].level = v
        throttled(Self.controlKey(id)) { [unowned self] in
            .control(id: id, value: .number(Double(self.state.custom.first { $0.id == id }?.level ?? v)))
        }
        return .moved
    }

    /// The echo window's key for one custom control.
    private static func controlKey(_ id: String) -> String { "ctl." + id }
}
