//
//  FirmwareUpdates.swift
//  Z_UI Speaker Interface
//
//  Keeps the board's firmware up to date. Each time the app opens it looks for a newer release
//  on the project's GitHub page, downloads it, and installs it over Bluetooth (BLE_PROTOCOL.md
//  §10). Releases are signed, and the board checks the signature itself, so nobody has to hold
//  its buttons; older firmware still asks for them. Music isn't cut off: an update waits until
//  it stops, or until it's told not to.
//

import CryptoKit
import Foundation
import Observation

/// Three numbers, as in "0.6.0". Anything after them is ignored.
struct FirmwareVersion: Comparable, Hashable, CustomStringConvertible {
    let parts: [Int]

    init?(_ text: String) {
        let numbers = text.prefix { $0.isNumber || $0 == "." }.split(separator: ".").compactMap { Int($0) }
        guard numbers.count == 3 else { return nil }
        parts = numbers
    }

    var description: String { parts.map(String.init).joined(separator: ".") }

    static func < (a: Self, b: Self) -> Bool { a.parts.lexicographicallyPrecedes(b.parts) }
}

/// A release on GitHub: what it says about itself, and where its image is.
struct FirmwareRelease: Codable, Equatable {
    var tag: String
    var notes: String
    var size: Int
    var sha256: String
    var signature: Data
    var image: URL

    var version: FirmwareVersion? { FirmwareVersion(tag.replacing("firmware-", with: "")) }

    func matches(_ bytes: Data) -> Bool {
        bytes.count == size
            && SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined() == sha256.lowercased()
    }
}

@Observable
final class FirmwareUpdates {
    enum Phase: Equatable {
        /// Nothing to say: no newer release, or none looked for yet.
        case idle
        /// Newer firmware is here, and installs when the user says so.
        case ready
        /// Newer firmware is here, and installs once nothing is playing.
        case waitingForMusic
        /// Newer firmware is here, but this board only takes it with its buttons held.
        case needsButtons
        /// How much of the image has gone over, 0…1.
        case installing(Double)
        /// The board has it all, and is starting it.
        case restarting
        case installed
        case failed(String)

        var isBusy: Bool {
            switch self {
            case .installing, .restarting: true
            default: false
            }
        }
    }

    private(set) var phase = Phase.idle
    /// The newest release on GitHub.
    private(set) var release: FirmwareRelease?
    private(set) var isChecking = false
    /// What the last look on GitHub came to, for someone who asked.
    private(set) var checkNote = ""
    /// Installs new firmware by itself; off, it only says there is some.
    var automatic: Bool = UserDefaults.standard.object(forKey: "firmwareAutomatic") as? Bool ?? true {
        didSet {
            UserDefaults.standard.set(automatic, forKey: "firmwareAutomatic")
            consider(after: 0)
        }
    }

    /// The board, as far as an update cares. Nil while none is connected.
    struct Board: Equatable {
        var id: UUID
        var firmware: String
        /// It takes signed releases without its buttons.
        var takesReleases: Bool
        /// It's playing, or could be: an update would cut the sound off.
        var playing: Bool
    }

    private(set) var board: Board?
    /// Starts sending an image: the bytes, their release's signature if it can be used, and
    /// whether this board takes the faster transfer.
    @ObservationIgnored var send: ((Data, Data?, Bool) -> Void)?
    /// The app mustn't sleep while an image is going over.
    @ObservationIgnored var onBusy: ((Bool) -> Void)?
    /// The board's messages also wake the app in the background. An update only starts with it open,
    /// where the user sees why the board restarts.
    @ObservationIgnored var isOpen: () -> Bool = { true }

    @ObservationIgnored private var checked = Date.distantPast
    @ObservationIgnored private var considering: Task<Void, Never>?
    @ObservationIgnored private var restart: Task<Void, Never>?
    /// The version the board should come back with; nil for a file whose version isn't known.
    @ObservationIgnored private var expected: FirmwareVersion?
    /// How often each release has failed. After two it isn't tried again by itself until the app
    /// is next opened.
    @ObservationIgnored private var failures: [String: Int] = [:]

    // No name or address of the user's goes out: a plain request, with nothing kept from it.
    @ObservationIgnored private let web: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.httpAdditionalHeaders = ["User-Agent": "Z_UI", "Accept-Language": "en"]
        c.timeoutIntervalForRequest = 20
        return URLSession(configuration: c)
    }()

    private static let page = URL(string: "https://api.github.com/repos/sandgum/Triangulate-Zboard_01/releases?per_page=10")!
    private static let imageName = "zboard_01.bin", factsName = "zboard_01.json"
    private static let sizes = 256...0x7f0000
    private static var folder: URL { URL.cachesDirectory.appending(path: "Firmware", directoryHint: .isDirectory) }

    init() {
        if let kept = try? Data(contentsOf: Self.folder.appending(path: "release.json")) {
            release = try? JSONDecoder().decode(FirmwareRelease.self, from: kept)
        }
        if let staged = LaunchOptions.update { stage(staged) }
    }

    /// Newer firmware is on offer for the board that's connected.
    private var isOffer: Bool { phase == .ready || phase == .waitingForMusic || phase == .needsButtons }

    /// The version to install, if it's newer than the board's.
    var newer: FirmwareVersion? {
        guard let new = release?.version, let board, let now = FirmwareVersion(board.firmware), new > now else { return nil }
        return new
    }

    /// Shows one of the phases, for screenshots.
    private func stage(_ name: String) {
        release = FirmwareRelease(tag: "firmware-0.6.0", notes: "Chimes have a volume of their own.", size: 0,
                                  sha256: "", signature: Data(), image: Self.page)
        expected = release?.version
        checked = .now
        phase = switch name {
        case "ready": .ready
        case "music": .waitingForMusic
        case "buttons": .needsButtons
        case "installing": .installing(0.43)
        case "restarting": .restarting
        case "installed": .installed
        case "failed": .failed("The transfer was interrupted.")
        default: .idle
        }
    }

    // MARK: What to say

    /// The phase in words, for the banner and the board sheet: a title, a line under it, and
    /// what can be done. Nil when there's nothing to say.
    var words: (title: String, detail: String, action: String?)? {
        let name = expected.map { "to \($0)" } ?? "the firmware"
        let new = "Firmware \(release?.version?.description ?? "")"
        switch phase {
        case .idle: return nil
        case .ready: return (new, firstNote ?? "Ready to install", "Install")
        case .waitingForMusic: return (new, "Installs once nothing is playing", "Now")
        case .needsButtons: return (new, "Hold both buttons on the board for 3 seconds, then install", "Install")
        case .installing(let share): return ("Updating \(name)", "\(Int(share * 100))% · keep Z_UI open", nil)
        case .restarting: return ("Updating \(name)", "The board is restarting", nil)
        case .installed: return ("Updated" + (expected.map { " to \($0)" } ?? ""), firstNote ?? "The board is back", nil)
        case .failed(let why): return ("Update stopped", why, newer == nil ? nil : "Try again")
        }
    }

    /// The first line of the release's notes, without Markdown's marks.
    private var firstNote: String? {
        guard expected == nil || expected == release?.version else { return nil }
        return release?.notes.split(whereSeparator: \.isNewline).lazy
            .map { $0.drop { "#*- ".contains($0) }.replacing("**", with: "").trimmingCharacters(in: .whitespaces) }
            .first { !$0.isEmpty }
    }

    // MARK: GitHub

    /// The app was opened: looks for a release, at most once an hour.
    func appOpened() {
        failures.removeAll()
        if Date.now.timeIntervalSince(checked) > 3600 { check() } else { consider(after: 1.5) }
    }

    func check() {
        guard !isChecking else { return }
        isChecking = true
        checkNote = "Checking for updates…"
        Task {
            defer { isChecking = false }
            do {
                let found = try await newest()
                checked = .now
                // One that's been taken down since is forgotten, so it's never installed.
                release = found
                if found == nil { try? FileManager.default.removeItem(at: Self.folder) }
                if let found {
                    try? FileManager.default.createDirectory(at: Self.folder, withIntermediateDirectories: true)
                    try? JSONEncoder().encode(found).write(to: Self.folder.appending(path: "release.json"))
                }
                checkNote = newer.map { "Firmware \($0) is available" } ?? "The firmware is up to date"
                // Fetched ahead, for a board last seen with older firmware.
                let last = board?.firmware ?? UserDefaults.standard.string(forKey: "lastFirmware") ?? ""
                if let new = release?.version, let old = FirmwareVersion(last), new > old { _ = try? await image() }
                consider(after: 0)
            } catch {
                checkNote = "Couldn't reach GitHub"
                consider(after: 0)
            }
        }
    }

    private struct Listed: Decodable {
        struct Asset: Decodable {
            var name: String
            var browser_download_url: URL
        }
        var tag_name: String
        var body: String?
        var draft: Bool
        var prerelease: Bool
        var assets: [Asset]
    }

    private struct Facts: Decodable {
        var version: String
        var size: Int
        var sha256: String
        var signature: Data
    }

    /// The highest-numbered firmware release that has both its files.
    private func newest() async throws -> FirmwareRelease? {
        let listed = try JSONDecoder().decode([Listed].self, from: try await fetch(Self.page, limit: 4_000_000))
        let ranked = listed
            .filter { !$0.draft && !$0.prerelease && $0.tag_name.hasPrefix("firmware-") }
            .compactMap { r in FirmwareVersion(r.tag_name.replacing("firmware-", with: "")).map { ($0, r) } }
            .sorted { $0.0 > $1.0 }
        for (version, r) in ranked {
            guard let image = r.assets.first(where: { $0.name == Self.imageName }),
                  let facts = r.assets.first(where: { $0.name == Self.factsName }) else { continue }
            let f = try JSONDecoder().decode(Facts.self, from: try await fetch(facts.browser_download_url, limit: 10_000))
            guard FirmwareVersion(f.version) == version, Self.sizes.contains(f.size), f.signature.count == 64 else { continue }
            return FirmwareRelease(tag: r.tag_name, notes: (r.body ?? "").trimmingCharacters(in: .whitespacesAndNewlines),
                                   size: f.size, sha256: f.sha256, signature: f.signature, image: image.browser_download_url)
        }
        return nil
    }

    private func fetch(_ url: URL, limit: Int) async throws -> Data {
        guard url.scheme == "https" else { throw URLError(.badURL) }
        let (data, response) = try await web.data(from: url)
        guard (response as? HTTPURLResponse)?.statusCode == 200, data.count <= limit else { throw URLError(.badServerResponse) }
        return data
    }

    /// The release's image, whole and as described: kept from before, or downloaded now.
    private func image() async throws -> Data {
        guard let release else { throw URLError(.fileDoesNotExist) }
        let kept = Self.folder.appending(path: Self.imageName)
        if let bytes = try? Data(contentsOf: kept), release.matches(bytes) { return bytes }
        let bytes = try await fetch(release.image, limit: Self.sizes.upperBound)
        guard release.matches(bytes) else { throw URLError(.cannotDecodeContentData) }
        try? FileManager.default.createDirectory(at: Self.folder, withIntermediateDirectories: true)
        try? bytes.write(to: kept, options: .atomic)
        return bytes
    }

    // MARK: The board

    /// The board connected, went away, or changed something an update cares about.
    func boardIs(_ now: Board?) {
        guard now != board else { return }
        let before = board
        board = now
        if let now, FirmwareVersion(now.firmware) != nil {
            UserDefaults.standard.set(now.firmware, forKey: "lastFirmware")
            if phase == .restarting { cameBack(with: now.firmware); return }
        }
        if now == nil {
            // An update under way says for itself how it went.
            considering?.cancel()
            if isOffer { settle(.idle) }
        } else {
            // A moment for the rest of the board's state to arrive, and longer after the music
            // stops, in case it's only between two tracks.
            consider(after: before?.playing == true ? 5 : 1.5)
        }
    }

    /// Decides what to do about newer firmware, a little later, if nothing changes meanwhile.
    private func consider(after seconds: Double) {
        considering?.cancel()
        considering = Task {
            if seconds > 0 { try? await Task.sleep(for: .seconds(seconds)) }
            guard !Task.isCancelled, !phase.isBusy, isOpen(), let board else { return }
            guard let release, newer != nil else {
                if isOffer { settle(.idle) }
                return
            }
            guard failures[release.tag, default: 0] < 2 else { return }
            // Downloaded first, so that whatever the app says next can happen at once.
            guard (try? await image()) != nil, !Task.isCancelled, !phase.isBusy, isOpen() else { return }
            if !board.takesReleases {
                settle(.needsButtons)
            } else if !automatic {
                settle(.ready)
            } else if board.playing {
                settle(.waitingForMusic)
            } else {
                install()
            }
        }
    }

    /// Installs the release now. Without signed releases, the board's buttons must be held first.
    func install() {
        guard !phase.isBusy, let board, let release, newer != nil else { return }
        considering?.cancel()
        expected = release.version
        settle(.installing(0))
        Task {
            guard let bytes = try? await image(), self.board?.id == board.id else {
                fail("The update couldn't be downloaded.")
                return
            }
            send?(bytes, board.takesReleases ? release.signature : nil, Self.isFast(board.firmware))
        }
    }

    /// Installs an image the user chose, with the board's buttons held.
    func install(file url: URL) {
        guard !phase.isBusy, let board else { return }
        considering?.cancel()
        expected = nil
        settle(.installing(0))
        Task {
            let bytes = await Task.detached { () -> Data? in
                let scoped = url.startAccessingSecurityScopedResource()
                defer { if scoped { url.stopAccessingSecurityScopedResource() } }
                guard let file = try? FileHandle(forReadingFrom: url) else { return nil }
                defer { try? file.close() }
                return try? file.read(upToCount: 0x7f0001)
            }.value
            guard let bytes, Self.sizes.contains(bytes.count), bytes.first == 0xe9, self.board?.id == board.id else {
                fail("That isn't a firmware image. Choose zboard_01.bin.")
                return
            }
            send?(bytes, nil, Self.isFast(board.firmware))
        }
    }

    /// From 0.4.0 the board takes most of the image without answering each piece.
    private static func isFast(_ firmware: String) -> Bool {
        guard let v = FirmwareVersion(firmware), let first = FirmwareVersion("0.4.0") else { return false }
        return v >= first
    }

    // MARK: Progress

    func sent(_ share: Double) {
        guard case .installing = phase else { return }
        phase = .installing(min(1, max(0, share)))
    }

    /// The board has checked the image and restarts into it.
    func accepted() {
        settle(.restarting)
        restart?.cancel()
        restart = Task {
            try? await Task.sleep(for: .seconds(60))
            guard !Task.isCancelled, phase == .restarting else { return }
            fail("The board hasn't come back yet. Check its power.")
        }
    }

    private func cameBack(with firmware: String) {
        restart?.cancel()
        if let expected, FirmwareVersion(firmware) != expected {
            fail("The board went back to \(firmware): the new firmware didn't start.")
        } else {
            settle(.installed)
        }
    }

    func fail(_ why: String) {
        if let release, newer != nil || expected != nil { failures[release.tag, default: 0] += 1 }
        restart?.cancel()
        settle(.failed(why))
    }

    /// The user has seen it.
    func dismiss() {
        switch phase {
        case .installed, .failed: settle(.idle)
        default: break
        }
    }

    private func settle(_ now: Phase) {
        guard now != phase else { return }
        let was = phase.isBusy
        phase = now
        if now.isBusy != was { onBusy?(now.isBusy) }
    }
}
