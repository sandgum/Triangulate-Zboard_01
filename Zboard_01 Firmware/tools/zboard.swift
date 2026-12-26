// Talks to a Zboard_01 from this Mac over Bluetooth LE. See "Update from a Mac" in the README.
//
//   swiftc -O tools/zboard.swift -o build/zboard
//   build/zboard key update_key.h     make this Mac's key and write its public half for the build
//   build/zboard send zboard_01.bin   update the board
//   build/zboard release zboard_01.bin out   sign an image for a GitHub release
//   build/zboard install out          install such a release, the way Z_UI does
//   build/zboard state                print the board's state
//   build/zboard tell '{"cmd":"vol","value":20}'
import CoreBluetooth
import CryptoKit
import Foundation

func say(_ text: String) { print(text); fflush(stdout) }
func fail(_ text: String) -> Never { say("Error: " + text); exit(1) }

// MARK: - This Mac's key

// The Secure Enclave makes and keeps the private key. The file only holds a wrapped copy that
// no other Mac can use.
enum Key {
    static let file = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/Zboard_01/update-key")

    static func load() -> SecureEnclave.P256.Signing.PrivateKey? {
        guard let data = try? Data(contentsOf: file) else { return nil }
        return try? SecureEnclave.P256.Signing.PrivateKey(dataRepresentation: data)
    }

    static func make() throws -> SecureEnclave.P256.Signing.PrivateKey {
        if let key = load() { return key }
        if FileManager.default.fileExists(atPath: file.path) {
            fail("This Mac can't use \(file.path). Move it away to make a new key.")
        }
        guard SecureEnclave.isAvailable else { fail("This Mac has no Secure Enclave.") }
        let key = try SecureEnclave.P256.Signing.PrivateKey()
        try FileManager.default.createDirectory(at: file.deletingLastPathComponent(),
                                                withIntermediateDirectories: true)
        try key.dataRepresentation.write(to: file, options: .withoutOverwriting)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
        return key
    }

    static func header(_ key: SecureEnclave.P256.Signing.PrivateKey) -> String {
        let bytes = key.publicKey.x963Representation.map { String(format: "0x%02x", $0) }
        let rows = stride(from: 0, to: bytes.count, by: 12).map {
            "    " + bytes[$0..<min($0 + 12, bytes.count)].joined(separator: ",")
        }
        return "// Public half of the P-256 key that may update this board without its buttons.\n"
            + "static const uint8_t update_key[\(bytes.count)] = {\n"
            + rows.joined(separator: ",\n") + "\n};\n"
    }
}

// MARK: - The link

final class Board: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate {
    static let service = CBUUID(string: "5A0B0001-7A1D-4C3B-9E21-0B0A2D5E0001")
    static let state = CBUUID(string: "5A0B0002-7A1D-4C3B-9E21-0B0A2D5E0001")
    static let command = CBUUID(string: "5A0B0003-7A1D-4C3B-9E21-0B0A2D5E0001")
    static let update = CBUUID(string: "5A0B0004-7A1D-4C3B-9E21-0B0A2D5E0001")

    private let queue = DispatchQueue(label: "bluetooth")
    private let event = DispatchSemaphore(value: 0)
    private var central: CBCentralManager!
    private var found: [CBPeripheral] = []
    private var peripheral: CBPeripheral?
    private var parts: [CBUUID: CBCharacteristic] = [:]
    private var done = false, error: Error?

    override init() {
        super.init()
        central = CBCentralManager(delegate: self, queue: queue)
    }

    // Start something on the Bluetooth queue, then wait for its callback to call finish().
    private func wait(_ seconds: Double, _ start: @escaping () -> Void) -> Bool {
        while event.wait(timeout: .now()) == .success {}
        queue.sync { done = false; error = nil; start() }
        guard event.wait(timeout: .now() + seconds) == .success else { return false }
        return queue.sync { done && error == nil }
    }

    private func finish(_ problem: Error? = nil) {
        guard !done else { return }
        done = true
        error = problem
        event.signal()
    }

    var problem: String { queue.sync { error?.localizedDescription ?? "no answer" } }
    var connected: Bool { queue.sync { peripheral?.state == .connected } }

    func connect(within seconds: Double, only id: String? = nil) -> Bool {
        let end = Date().addingTimeInterval(seconds)
        while Date() < end {
            switch queue.sync(execute: { central.state }) {
            case .poweredOn: break
            case .poweredOff: fail("Bluetooth is off on this Mac.")
            case .unauthorized: fail("This app isn't allowed to use Bluetooth. "
                + "Allow it in System Settings, Privacy & Security, Bluetooth.")
            case .unsupported: fail("This Mac has no Bluetooth LE.")
            default: usleep(100_000); continue
            }
            queue.sync {
                found = []
                central.scanForPeripherals(withServices: [Board.service])
            }
            // A moment longer than one advertisement, to notice a second board.
            sleep(2)
            queue.sync { central.stopScan() }
            var boards = queue.sync { found }
            if let id { boards = boards.filter { $0.identifier.uuidString == id } }
            if boards.count > 1 {
                for b in boards { say("  \(b.identifier.uuidString)  \(b.name ?? "?")") }
                fail("More than one board is in range. Choose one with --board <id>.")
            }
            guard let board = boards.first else { continue }
            if open(board) { return true }
            close()
        }
        return false
    }

    private func open(_ board: CBPeripheral) -> Bool {
        queue.sync { peripheral = board; board.delegate = self; parts = [:] }
        return wait(10, { self.central.connect(board) })
            && wait(10, { board.discoverServices([Board.service]) })
            && wait(10, {
                guard let s = board.services?.first(where: { $0.uuid == Board.service }) else { return }
                board.discoverCharacteristics(nil, for: s)
            })
            && queue.sync { parts.count >= 3 }
    }

    func close() {
        guard let board = queue.sync(execute: { peripheral }) else { return }
        if connected { _ = wait(3, { self.central.cancelPeripheralConnection(board) }) }
        queue.sync { central.cancelPeripheralConnection(board); peripheral = nil }
    }

    func read(_ id: CBUUID) -> Data? {
        guard let p = queue.sync(execute: { peripheral }),
              let c = queue.sync(execute: { parts[id] }) else { return nil }
        return wait(5, { p.readValue(for: c) }) ? queue.sync { c.value } : nil
    }

    func write(_ data: Data, to id: CBUUID, within seconds: Double = 10) -> Bool {
        guard connected, let p = queue.sync(execute: { peripheral }),
              let c = queue.sync(execute: { parts[id] }) else { return false }
        return wait(seconds, { p.writeValue(data, for: c, type: .withResponse) })
    }

    // Without a reply, so only for frames that a later write() confirms.
    func pour(_ data: Data, to id: CBUUID) {
        let end = Date().addingTimeInterval(5)
        while connected, Date() < end {
            let sent = queue.sync { () -> Bool in
                guard let p = peripheral, let c = parts[id], p.canSendWriteWithoutResponse else { return false }
                p.writeValue(data, for: c, type: .withoutResponse)
                return true
            }
            if sent { return }
            usleep(1000)
        }
    }

    // The board takes whole frames only, so stay inside one packet.
    var packet: Int { queue.sync { peripheral?.maximumWriteValueLength(for: .withoutResponse) ?? 20 } }

    func state() -> [String: Any]? {
        guard let data = read(Board.state) else { return nil }
        return try? JSONSerialization.jsonObject(with: data) as? [String: Any]
    }

    // The board's random number for this connection, if it trusts any computer.
    func nonce() -> Data? {
        guard write(Data("{\"cmd\":\"nonce\"}\n".utf8), to: Board.command) else { return nil }
        for _ in 0..<10 {
            usleep(100_000)
            guard let hex = state()?["nonce"] as? String, hex.count == 32 else { continue }
            let digits = Array(hex)
            return Data(stride(from: 0, to: 32, by: 2).compactMap { UInt8(String(digits[$0...$0 + 1]), radix: 16) })
        }
        return nil
    }

    func centralManagerDidUpdateState(_ central: CBCentralManager) {}
    func centralManager(_ central: CBCentralManager, didDiscover p: CBPeripheral,
                        advertisementData: [String: Any], rssi: NSNumber) {
        if !found.contains(p) { found.append(p) }
    }
    func centralManager(_ central: CBCentralManager, didConnect p: CBPeripheral) { finish() }
    func centralManager(_ central: CBCentralManager, didFailToConnect p: CBPeripheral, error: Error?) {
        finish(error ?? CBError(.connectionFailed))
    }
    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral p: CBPeripheral, error: Error?) {
        if p === peripheral { finish(error ?? CBError(.peripheralDisconnected)) }
    }
    func peripheral(_ p: CBPeripheral, didDiscoverServices error: Error?) { finish(error) }
    func peripheral(_ p: CBPeripheral, didDiscoverCharacteristicsFor s: CBService, error: Error?) {
        for c in s.characteristics ?? [] { parts[c.uuid] = c }
        finish(error)
    }
    func peripheral(_ p: CBPeripheral, didUpdateValueFor c: CBCharacteristic, error: Error?) { finish(error) }
    func peripheral(_ p: CBPeripheral, didWriteValueFor c: CBCharacteristic, error: Error?) { finish(error) }
}

// MARK: - Updating

func little32(_ n: Int) -> Data { withUnsafeBytes(of: UInt32(n).littleEndian) { Data($0) } }

// ESP-IDF puts the version and project name at fixed places in every image.
func describe(_ image: Data) -> (project: String, version: String)? {
    guard image.count > 288, image[0] == 0xE9, image[32..<36] == Data([0x32, 0x54, 0xCD, 0xAB]) else { return nil }
    func text(_ at: Int) -> String {
        String(decoding: image[at..<at + 32].prefix { $0 != 0 }, as: UTF8.self)
    }
    return (text(80), text(48))
}

func firmware(_ path: String) -> (image: Data, version: String) {
    guard let image = try? Data(contentsOf: URL(fileURLWithPath: path)) else { fail("Can't read \(path).") }
    guard let app = describe(image), app.project == "zboard_01" else { fail("\(path) isn't Zboard_01 firmware.") }
    return (image, app.version)
}

// The size and digest that open a transfer, and that signatures cover.
func opening(_ image: Data) -> Data { little32(image.count) + Data(SHA256.hash(data: image)) }

func find(_ id: String?, for version: String) -> Board {
    let board = Board()
    say("Looking for the board…")
    guard board.connect(within: 30, only: id) else {
        fail("No board found. It needs power, and Z_UI must not be connected to it.")
    }
    say("Connected. It runs \(board.state()?["fw"] ?? "?"), and \(version) is ready to send.")
    return board
}

func send(_ path: String, to id: String?) {
    let (image, version) = firmware(path)
    let start = opening(image), board = find(id, for: version)
    var began = false
    if let key = Key.load(), let nonce = board.nonce() {
        let text = Data("zboard_01 update".utf8) + nonce + start
        guard let signature = try? key.signature(for: text) else { fail("This Mac's key can't sign.") }
        began = board.write(Data([0x05]) + start + signature.rawRepresentation, to: Board.update)
        if !began { say("The board doesn't trust this Mac's key.") }
    }
    let trusted = began
    if trusted {
        say("The board trusts this Mac.")
    } else {
        say("Hold both buttons on the board for 3 seconds, until the LEDs turn amber.")
        let end = Date().addingTimeInterval(600)
        while !began {
            if Date() > end { fail("Nobody held the buttons.") }
            if !board.connected, !board.connect(within: 30, only: id) { fail("Lost the board.") }
            began = board.write(Data([0x01]) + start, to: Board.update)
            if !began { usleep(700_000) }
        }
    }
    // Firmware from before signatures needs a reply to each frame.
    transfer(image, version, over: board, only: id, group: trusted ? 8 : 1)
}

// The board has opened its slot. Send the image and see it through the restart.
func transfer(_ image: Data, _ version: String, over board: Board, only id: String?, group: Int) {
    let clock = Date(), size = min(507, board.packet - 5)
    guard size > 0 else { fail("The connection's packets are too small.") }
    say("Sending \(image.count) bytes, \(size) at a time…")
    // The board queues 16 frames. Every eighth one asks for a reply, which also
    // reports a problem with any of the seven before it.
    var offset = 0, shown = 0, count = 0
    while offset < image.count {
        let part = image[offset..<min(offset + size, image.count)]
        let frame = Data([0x02]) + little32(offset) + part
        count += 1
        if count % group != 0, offset + part.count < image.count {
            board.pour(frame, to: Board.command)
        } else if !board.write(frame, to: Board.update) {
            fail("Stopped at byte \(offset): \(board.problem). The board keeps its old firmware.")
        }
        offset += part.count
        if offset * 10 / image.count > shown {
            shown = offset * 10 / image.count
            say("  \(shown * 10)% after \(Int(Date().timeIntervalSince(clock))) s")
        }
    }
    guard board.write(Data([0x03]), to: Board.update, within: 30) else {
        fail("The board turned the image down: \(board.problem). It keeps its old firmware.")
    }
    say("Accepted. The board is restarting…")
    board.close()

    // New firmware confirms itself after 5 seconds, and is rolled back if it can't within 15.
    sleep(12)
    guard board.connect(within: 40, only: id), let now = board.state()?["fw"] as? String else {
        fail("The board hasn't come back yet.")
    }
    board.close()
    guard now == version else { fail("The board came back with \(now), so \(version) was rolled back.") }
    say("Done. The board runs \(now).")
}

// MARK: - Releases

// What goes beside the image in a GitHub release. Z_UI reads the same file.
struct Release: Codable { var version: String, size: Int, sha256: String, signature: String }

// Signed once, for every board that holds this Mac's key.
func release(_ path: String, to folder: String) {
    let (image, version) = firmware(path)
    let numbers = version.split(separator: ".", omittingEmptySubsequences: false)
    guard numbers.count == 3, numbers.allSatisfy({ !$0.isEmpty && $0.allSatisfy { ("0"..."9").contains($0) } }) else {
        fail("\(version) isn't a release version. Set PROJECT_VER to three numbers, like 0.6.0.")
    }
    guard let key = Key.load() else { fail("This Mac has no key yet. Make one with key <header>.") }
    // Without the key inside, a board that installed this could never take another release.
    guard image.range(of: key.publicKey.x963Representation) != nil else {
        fail("\(path) was built without this Mac's key. Build it with ZBOARD_UPDATE_KEY.")
    }
    let start = opening(image)
    guard let signature = try? key.signature(for: Data("zboard_01 release".utf8) + start) else {
        fail("This Mac's key can't sign.")
    }
    let digest = start.dropFirst(4).map { String(format: "%02x", $0) }.joined()
    let about = """
    {"version":"\(version)","size":\(image.count),"sha256":"\(digest)",\
    "signature":"\(signature.rawRepresentation.base64EncodedString())"}

    """
    let out = URL(fileURLWithPath: folder)
    do {
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        try image.write(to: out.appendingPathComponent("zboard_01.bin"))
        try Data(about.utf8).write(to: out.appendingPathComponent("zboard_01.json"))
    } catch { fail(error.localizedDescription) }
    say("Signed \(version). Attach both files in \(folder) to a release tagged firmware-\(version).")
}

// Does what Z_UI does with a release it has fetched. The board judges the signature.
func install(_ folder: String, on id: String?) {
    let from = URL(fileURLWithPath: folder)
    let (image, version) = firmware(from.appendingPathComponent("zboard_01.bin").path)
    guard let data = try? Data(contentsOf: from.appendingPathComponent("zboard_01.json")),
          let about = try? JSONDecoder().decode(Release.self, from: data),
          let signature = Data(base64Encoded: about.signature), signature.count == 64 else {
        fail("Can't read zboard_01.json in \(folder).")
    }
    let start = opening(image)
    guard about.version == version, about.size == image.count,
          about.sha256 == start.dropFirst(4).map({ String(format: "%02x", $0) }).joined() else {
        fail("zboard_01.json describes another image.")
    }
    let board = find(id, for: version)
    guard board.state()?["rel"] as? Bool == true else { fail("This board's firmware doesn't take releases.") }
    guard board.write(Data([0x06]) + start + signature, to: Board.update) else {
        fail("The board turned the signature down: \(board.problem).")
    }
    say("The board accepts the signature.")
    transfer(image, version, over: board, only: id, group: 8)
}

// MARK: - Commands

var words = Array(CommandLine.arguments.dropFirst())
var chosen: String?
if let i = words.firstIndex(of: "--board"), i + 1 < words.count {
    chosen = words[i + 1]
    words.removeSubrange(i...i + 1)
}
switch (words.first, words.count) {
case ("key", 2):
    do {
        try Key.header(Key.make()).write(toFile: words[1], atomically: true, encoding: .utf8)
        say("Wrote this Mac's public key to \(words[1]).")
    } catch { fail("\(error.localizedDescription)") }
case ("send", 2):
    send(words[1], to: chosen)
case ("release", 3):
    release(words[1], to: words[2])
case ("install", 2):
    install(words[1], on: chosen)
case ("state", 1), ("tell", 2):
    let board = Board()
    guard board.connect(within: 20, only: chosen) else { fail("No board found.") }
    if words[0] == "tell" {
        guard board.write(Data((words[1] + "\n").utf8), to: Board.command) else { fail(board.problem) }
        usleep(300_000)
    }
    guard let state = board.read(Board.state) else { fail(board.problem) }
    say(String(decoding: state, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines))
    board.close()
default:
    fail("Use key <header>, send <image>, release <image> <folder>, install <folder>, state or tell <json>.")
}
