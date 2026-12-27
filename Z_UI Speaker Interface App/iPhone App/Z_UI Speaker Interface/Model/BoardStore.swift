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
    var state = BoardState() { didSet { tellActivity() } }
    /// The board's track position and power draw, as they stream in.
    let live = LiveReading()
    private(set) var status: LinkStatus = .demo { didSet { tellActivity() } }
    private(set) var discovered: [DiscoveredBoard] = []
    private(set) var isScanning = false
    private(set) var bluetoothNote: String?
    private(set) var connectedID: UUID?
    /// What to say about the board lowering the speakers' levels.
    private(set) var clampNotes = ClampNotes(note: LaunchOptions.clamp)
    private static let clampsKey = "clampsSeen."
    /// The phone's Music app: the track shown and controlled when no board is connected.
    let phone = PhoneMusic()
    @ObservationIgnored private let audio = PhoneAudio()
    /// The board on the lock screen and in the Dynamic Island.
    @ObservationIgnored private let activity = LiveActivity()
    /// Where it's shown. With neither, there's none.
    var onIsland = UserDefaults.standard.object(forKey: BoardStore.islandKey) as? Bool ?? true {
        didSet { UserDefaults.standard.set(onIsland, forKey: Self.islandKey); tellActivity() }
    }
    var onLockScreen = UserDefaults.standard.object(forKey: BoardStore.lockScreenKey) as? Bool ?? true {
        didSet { UserDefaults.standard.set(onLockScreen, forKey: Self.lockScreenKey); tellActivity() }
    }
    private static let islandKey = "showOnIsland", lockScreenKey = "showOnLockScreen"

    @ObservationIgnored private let ble = BLEBoardLink()
    /// The board's firmware, kept up to date from GitHub.
    let updates = FirmwareUpdates()
    @ObservationIgnored private var demo: DemoBoardLink?
    @ObservationIgnored private var throttles: [String: Task<Void, Never>] = [:]
    @ObservationIgnored private var lastLocalEdit: [String: Date] = [:]
    /// While scrubbing: where the wheel has taken the track. Shown at once, and sent as one
    /// seek when the wheel comes to rest (`commitScrub`), so the player isn't asked to jump on
    /// every click. Belongs to the track it was started on.
    private(set) var scrubTarget: Double?
    @ObservationIgnored private var scrubTitle = ""
    private static let lastBoardKey = "lastBoardID"

    /// The setup guide is open: by itself the first time the app is (staged screenshots leave it
    /// out), and later when it's asked for, when it can be closed again.
    var guiding = LaunchOptions.setup != nil
        || !(LaunchOptions.demoTrack || UserDefaults.standard.bool(forKey: BoardStore.guidedKey))
    private(set) var guideCloses = false
    private static let guidedKey = "setupGuided"
    /// The setup guide was told of a tweeter on speaker B: the next board to connect is put in Mono
    /// 2-way, which keeps the bass off it, before anything else changes that.
    var wantsTwoWay = UserDefaults.standard.bool(forKey: BoardStore.wantsTwoWayKey) {
        didSet {
            if LaunchOptions.setup == nil { UserDefaults.standard.set(wantsTwoWay, forKey: Self.wantsTwoWayKey) }
            setTwoWay()
        }
    }
    private static let wantsTwoWayKey = "wantsTwoWay"

    init(startInDemo: Bool = true) {
        ble.onPatch = { [weak self] patch in self?.receive(patch) }
        ble.onUpdate = { [weak self] step in
            switch step {
            case .sent(let share): self?.updates.sent(share)
            case .accepted: self?.updates.accepted()
            case .failed(let why): self?.updates.fail(why)
            }
        }
        updates.send = { [weak self] bytes, signature, fast in
            self?.ble.update(bytes, signature: signature, fast: fast)
        }
        audio.onChange = { [weak self] in self?.introduce() }
        BoardPower.turn = { [weak self] on in await self?.turn(on) }
        updates.isOpen = { UIApplication.shared.applicationState != .background }
        updates.onBusy = { UIApplication.shared.isIdleTimerDisabled = $0 }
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

    // MARK: The setup guide

    func openGuide() {
        guideCloses = true
        guiding = true
    }

    func closeGuide() {
        guiding = false
        if LaunchOptions.setup == nil { UserDefaults.standard.set(true, forKey: Self.guidedKey) }
    }

    /// Once the board has said that it can.
    private func setTwoWay() {
        guard wantsTwoWay, status == .connected, state.crossover != nil else { return }
        if state.channel != .twoWay { select(.twoWay) }
        wantsTwoWay = false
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
        tellUpdates()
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
        defer { tellUpdates() }
        switch event {
        case .unavailable(let why):
            bluetoothNote = why
            isScanning = false
            if status == .connecting { status = demo != nil ? .demo : .offline }
            // Bluetooth was turned off, which ends connections without a word for each. The board is
            // asked for again now, and connects once Bluetooth is back.
            if status == .connected, let id = connectedID {
                status = .offline
                ble.connect(to: id)
            }
        case .ready:
            bluetoothNote = nil
        case .scanning(let on):
            isScanning = on
        case .connected(let id, let name):
            demo?.stop()
            demo = nil
            connectedID = id
            state.name = name
            // Custom controls, the crossover, the bass and the chimes' volume are the firmware's: they come
            // with its sync reply.
            state.custom = []
            state.crossover = nil
            state.chime = nil
            state.lowBass = nil
            state.levels = nil
            state.levelsClamped = false
            if LaunchOptions.clamp == nil {
                clampNotes = ClampNotes(seen: UserDefaults.standard.object(forKey: Self.clampsKey + id.uuidString) as? Int)
            }
            state.eqMost = EQBands.most
            state.speaker = nil
            state.canSwitch = false
            state.mostAmps = nil
            state.music = nil
            state.musicFrom = ""
            live.peak = nil
            state.takesReleases = false
            state.firmware = "–"
            state.isOn = true
            status = .connected
            introduced = nil
            UserDefaults.standard.set(id.uuidString, forKey: Self.lastBoardKey)
        case .disconnected:
            if status == .connected || status == .connecting { status = .offline }
            // Out of range, off, or restarting: it's picked up again as soon as it's back.
            if status == .offline, let id = connectedID { ble.connect(to: id) }
        case .failed:
            status = demo != nil ? .demo : .offline
        }
    }

    /// What an update cares about: which board, its firmware, and whether it's playing.
    private func tellUpdates() {
        guard status == .connected, let id = connectedID else {
            updates.boardIs(nil)
            return
        }
        // Only over Bluetooth does the board know whether anything plays: on its other inputs it
        // may be, as long as it's on.
        let playing = state.isOn && (state.input != .bluetooth || state.nowPlaying.isPlaying)
        updates.boardIs(.init(id: id, firmware: state.firmware, takesReleases: state.takesReleases, playing: playing))
    }

    private func receive(_ patch: BoardPatch, fromDemo: Bool = false) {
        if fromDemo && status == .connected { return }
        var p = patch
        // Don't let an echo of an older value fight the finger on the wheel.
        if recentlyEdited("vol") { p.vol = nil }
        if recentlyEdited("eq") { p.eq = nil }
        if recentlyEdited("lbass") { p.lbass = nil }
        if recentlyEdited("drv") { p.drv = nil; p.drvauto = nil }
        if recentlyEdited("led") { p.led = nil }
        if recentlyEdited("chime") { p.chime = nil }
        if recentlyEdited("xo") { p.xo = nil }
        if recentlyEdited("pos") { p.pos = nil }
        if recentlyEdited("karaoke") { p.karaoke = nil }
        if recentlyEdited("on") { p.on = nil }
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
        if let v = p.ipk {
            if live.peak != v { live.peak = v }
            p.ipk = nil
        }
        var next = state
        next.apply(p)
        let changed = next != state
        if changed {
            state = next
            tellUpdates()
        }
        setTwoWay()
        // The power readings come twice a second, too often to ask the phone each time. But "other"
        // may be this phone, just connected and not yet playing through the board.
        if changed || introduced == nil || state.music == .other { introduce() }
        if let clamps = p.clamps { heardClamps(clamps) }
        tellActivity()
    }

    /// The board says how often it has lowered the speakers' levels. If it did while the app was away,
    /// that's still worth saying.
    private func heardClamps(_ clamps: Int) {
        guard status == .connected, let id = connectedID else { return }
        clampNotes.count(clamps)
        UserDefaults.standard.set(clamps, forKey: Self.clampsKey + id.uuidString)
    }

    func putClampNoteAway() { clampNotes.putAway() }

    // MARK: The music's own connection

    /// What the board was last told of this phone, on this connection.
    @ObservationIgnored private var introduced: String?

    /// Tells the board which phone this is, once it says that it listens, and again when the phone
    /// plays through something else. Knowing it, the board connects this phone's music by itself.
    private func introduce() {
        guard status == .connected, state.music != nil else { return }
        let speaker = audio.speaker
        guard introduced != speaker else { return }
        introduced = speaker
        ble.send(.phone(id: PhoneAudio.id, speaker: speaker))
    }

    /// Asks the board to connect this phone's music.
    func linkMusic() {
        if state.music == .off { state.music = .joining }
        active?.send(.link)
    }

    /// Bluetooth is the input, but this phone's music isn't what the board would play. Nil while it
    /// is, on the other inputs, in standby, and without a board that can tell.
    var musicMissing: MusicLink? {
        guard status == .connected || LaunchOptions.music != nil, state.isOn, state.input == .bluetooth,
              let music = state.music, music != .this else { return nil }
        return music
    }

    /// Who the board's music comes from.
    var musicSource: String {
        switch state.music {
        case .this: "This iPhone"
        case .other: state.musicFrom.isEmpty ? "Another device" : state.musicFrom
        case .joining: "Connecting…"
        case .off, .pair, nil: "Not connected"
        }
    }

    // MARK: The Live Activity

    private func tellActivity() { activity.follow(glance) }

    /// What the lock screen and the Dynamic Island say. Nil without a board of the user's.
    private var glance: BoardGlance? {
        guard onIsland || onLockScreen else { return nil }
        let link: BoardGlance.Link
        if let staged = LaunchOptions.activity {
            link = staged == .on && !state.isOn ? .standby : staged
        } else {
            switch status {
            case .connected: link = state.isOn ? .on : .standby
            case .connecting, .offline: link = .lost
            case .demo: return nil
            }
        }
        // Short enough for three beside each other.
        var modes = [BoardGlance.Mode(name: state.input == .usb ? "USB-C" : state.input.name, symbol: state.input.symbol),
                     BoardGlance.Mode(name: state.channel.short, symbol: state.channel.symbol)]
        if state.karaoke { modes.append(.init(name: "Karaoke", symbol: "music.mic")) }
        let music: String? = switch musicMissing {
        case .other: "Music from " + (state.musicFrom.isEmpty ? "another device" : state.musicFrom)
        case .joining: "Connecting the music…"
        case .off, .pair: "Connected, but not the music"
        case .this, nil: nil
        }
        return BoardGlance(link: link, name: state.name, volume: state.volume, modes: modes, music: music,
                           hasSwitch: state.hasSwitch, watts: Int(live.watts.rounded()),
                           mostWatts: state.mostAmps.map { Int(($0 * live.volts.rounded()).rounded()) },
                           hides: !onIsland ? .island : !onLockScreen ? .lockScreen : nil)
    }

    // MARK: The echo window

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

    /// The next output mode: Stereo, Mono, then two-way if the board has a crossover.
    var nextChannel: ChannelMode {
        switch state.channel {
        case .stereo: .mono
        case .mono: state.crossover == nil ? .stereo : .twoWay
        case .twoWay: .stereo
        }
    }

    func select(_ channel: ChannelMode) {
        state.channel = channel
        active?.send(.channel(channel))
    }

    /// The one speaker that plays in Mono 1-way.
    func swapSpeaker() {
        guard let now = state.speaker else { return }
        state.speaker = now.other
        active?.send(.speaker(now.other))
    }

    /// Standby, as with the board's own button. Its Bluetooth stays on, so this brings it back.
    func setPower(_ on: Bool) {
        guard state.canSwitch else { return }
        state.isOn = on
        lastLocalEdit["on"] = .now
        active?.send(.power(on))
    }

    /// The board can be turned on and off from here just now.
    var hasSwitch: Bool { state.hasSwitch && (status == .connected || status == .demo) }

    /// The Live Activity's power button. iOS may have just started the app for it, so the board gets a
    /// moment to connect. Either way the activity then says how it is, or the button would stay as pressed.
    private func turn(_ on: Bool) async {
        for _ in 0..<80 where !hasSwitch { try? await Task.sleep(for: .milliseconds(100)) }
        if hasSwitch, state.isOn != on { setPower(on) }
        await activity.catchUp()
    }

    func nudgeCrossover(_ delta: Int) -> WheelResult {
        guard let hz = state.crossover else { return .ignored }
        let v = min(Crossover.range.upperBound, max(Crossover.range.lowerBound, hz + delta))
        guard v != hz else { return .blocked }
        state.crossover = v
        throttled("xo") { [unowned self] in .crossover(self.state.crossover ?? v) }
        return .moved
    }

    /// Karaoke mode is the ESP32's: the app switches it, and the board's reply is the truth.
    func toggleKaraoke() {
        state.karaoke.toggle()
        lastLocalEdit["karaoke"] = .now
        active?.send(.karaoke(state.karaoke))
    }

    func nudgeEQ(band: Int, by delta: Int) -> WheelResult {
        let g = min(state.eqMost, max(-state.eqMost, state.eq[band] + delta))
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

    func nudgeLowBass(_ delta: Int) -> WheelResult {
        guard let now = state.lowBass else { return .ignored }
        let v = min(100, max(0, now + delta))
        guard v != now else { return .blocked }
        state.lowBass = v
        throttled("lbass") { [unowned self] in .lowBass(self.state.lowBass ?? v) }
        return .moved
    }

    /// Set by hand, the levels are the user's again, until the music goes over the limit once more.
    func nudgeLevel(of speaker: Speaker, by delta: Int) -> WheelResult {
        guard var levels = state.levels else { return .ignored }
        let i = speaker == .a ? 0 : 1
        let v = min(DriverLevel.range.upperBound, max(DriverLevel.range.lowerBound, levels[i] + delta))
        guard v != levels[i] else { return .blocked }
        levels[i] = v
        state.levels = levels
        state.levelsClamped = false
        clampNotes.settle()
        throttled("drv") { [unowned self] in .levels(self.state.levels ?? levels) }
        return .moved
    }

    func nudgeLED(_ delta: Int) -> WheelResult {
        let v = min(100, max(0, state.led + delta))
        guard v != state.led else { return .blocked }
        state.led = v
        throttled("led") { [unowned self] in .led(self.state.led) }
        return .moved
    }

    /// The board plays its sound once the wheel rests, so the new volume is heard.
    func nudgeChime(_ delta: Int) -> WheelResult {
        guard let now = state.chime else { return .ignored }
        let v = min(100, max(0, now + delta))
        guard v != now else { return .blocked }
        state.chime = v
        throttled("chime") { [unowned self] in .chime(self.state.chime ?? v) }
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
