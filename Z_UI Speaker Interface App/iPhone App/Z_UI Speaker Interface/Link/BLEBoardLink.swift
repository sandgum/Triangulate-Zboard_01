//
//  BLEBoardLink.swift
//  Z_UI Speaker Interface
//
//  Talks to the ESP32 on the board over Bluetooth LE. Protocol: BLE_PROTOCOL.md.
//

import CoreBluetooth
import CryptoKit
import Foundation

struct DiscoveredBoard: Identifiable, Equatable {
    let id: UUID
    var name: String
    var rssi: Int
}

enum ZboardGATT {
    static let service = CBUUID(string: "5A0B0001-7A1D-4C3B-9E21-0B0A2D5E0001")
    /// Notify + read: JSON state patches from the board.
    static let state = CBUUID(string: "5A0B0002-7A1D-4C3B-9E21-0B0A2D5E0001")
    /// Write: JSON commands to the board.
    static let command = CBUUID(string: "5A0B0003-7A1D-4C3B-9E21-0B0A2D5E0001")
    static let update = CBUUID(string: "5A0B0004-7A1D-4C3B-9E21-0B0A2D5E0001")
}

final class BLEBoardLink: NSObject, BoardLink {
    enum Event {
        case unavailable(String)
        case ready
        case scanning(Bool)
        case connected(UUID, String)
        case disconnected
        case failed
    }

    var onPatch: ((BoardPatch) -> Void)?
    var onDiscover: ((DiscoveredBoard) -> Void)?
    var onEvent: ((Event) -> Void)?

    private var central: CBCentralManager?
    private var known: [UUID: CBPeripheral] = [:]
    private var peripheral: CBPeripheral?
    private var commandChar: CBCharacteristic?
    private var updateChar: CBCharacteristic?

    /// An update's progress (BLE_PROTOCOL.md §10).
    enum Update {
        /// The share of the image sent, 0…1.
        case sent(Double)
        case accepted
        case failed(String)
    }

    var onUpdate: ((Update) -> Void)?
    private var image: Data?
    private var offset = 0
    private var finishing = false
    private var signed = false
    /// Most of the image goes without an answer to each piece, which takes a quarter of the time.
    private var fast = false
    private var timeout: Task<Void, Never>?
    private static let run = 7

    /// Sends an image. `signature`: its release's, for a board that takes those without its
    /// buttons held.
    func update(_ bytes: Data, signature: Data?, fast: Bool) {
        guard image == nil else { return }
        // Each frame goes whole, in one packet.
        guard let p = peripheral, p.state == .connected, updateChar != nil,
              p.maximumWriteValueLength(for: .withoutResponse) >= (signature == nil ? 37 : 101) else {
            onUpdate?(.failed("This connection can't carry an update. Reconnect and try again."))
            return
        }
        image = bytes
        offset = 0
        finishing = false
        signed = signature != nil
        self.fast = fast
        var begin = Data([signature == nil ? 1 : 6])
        withUnsafeBytes(of: UInt32(bytes.count).littleEndian) { begin.append(contentsOf: $0) }
        begin.append(contentsOf: SHA256.hash(data: bytes))
        if let signature { begin.append(signature) }
        frame(begin)
    }

    private func frame(_ data: Data) {
        guard let p = peripheral, let c = updateChar else {
            endUpdate(.failed("The board disconnected."))
            return
        }
        timeout?.cancel()
        timeout = Task { @MainActor [weak self] in
            try? await Task.sleep(for: .seconds(35))
            guard !Task.isCancelled, let self, let p = self.peripheral else { return }
            self.endUpdate(.failed("The transfer stalled. It will start again next time."))
            self.central?.cancelPeripheralConnection(p)
        }
        p.writeValue(data, for: c, type: .withResponse)
    }

    fileprivate func acknowledged(_ p: CBPeripheral, _ c: CBCharacteristic, ok: Bool) {
        guard p === peripheral, c === updateChar, let bytes = image else { return }
        guard ok else {
            let why = finishing ? "The board didn't accept this firmware."
                : offset > 0 ? "The transfer was interrupted."
                : signed ? "The board didn't accept this release's signature."
                : "Hold both buttons on the board for 3 seconds, then try again."
            endUpdate(.failed(why))
            return
        }
        if finishing {
            endUpdate(.accepted)
        } else if offset == bytes.count {
            finishing = true
            frame(Data([3]))
        } else {
            // Avoid ATT prepared writes, even when CoreBluetooth offers a 512-byte long write.
            let piece = min(512, p.maximumWriteValueLength(for: .withoutResponse)) - 5
            func next() -> Data {
                let end = min(offset + piece, bytes.count)
                var packet = Data([2])
                withUnsafeBytes(of: UInt32(offset).littleEndian) { packet.append(contentsOf: $0) }
                packet.append(bytes[offset..<end])
                offset = end
                return packet
            }
            onUpdate?(.sent(Double(offset) / Double(bytes.count)))
            // A few without an answer, then one with: it fails if any of them did.
            if fast, let command = commandChar {
                for _ in 0..<Self.run where p.canSendWriteWithoutResponse && offset + piece < bytes.count {
                    p.writeValue(next(), for: command, type: .withoutResponse)
                }
            }
            frame(next())
        }
    }

    private func endUpdate(_ result: Update) {
        timeout?.cancel()
        image = nil
        onUpdate?(result)
    }

    private func clearCharacteristics() {
        if image != nil { endUpdate(.failed("The board disconnected during the update.")) }
        updateChar = nil
        commandChar = nil
    }
    private var wantsScan = false
    private var wantsConnect: UUID?
    private var buffer = Data()

    private func ensureCentral() {
        guard central == nil else { return }
        // With a name to restore it by, iOS opens the app again in the background for the board, if it
        // had to close it to make room. The Live Activity stays right that way.
        central = CBCentralManager(delegate: self, queue: .main,
                                   options: [CBCentralManagerOptionShowPowerAlertKey: false,
                                             CBCentralManagerOptionRestoreIdentifierKey: "zboard"])
    }

    func startScan() {
        ensureCentral()
        wantsScan = true
        guard let central, central.state == .poweredOn else { return }
        central.scanForPeripherals(withServices: [ZboardGATT.service])
        onEvent?(.scanning(true))
    }

    func stopScan() {
        wantsScan = false
        central?.stopScan()
        onEvent?(.scanning(false))
    }

    func connect(to id: UUID) {
        ensureCentral()
        wantsConnect = id
        if central?.state == .poweredOn { connectNow(id) }
    }

    private func connectNow(_ id: UUID) {
        guard let central else { return }
        guard let p = known[id] ?? central.retrievePeripherals(withIdentifiers: [id]).first else {
            wantsConnect = nil
            onEvent?(.failed)
            return
        }
        wantsConnect = nil
        known[id] = p
        clearCharacteristics()
        peripheral = p
        p.delegate = self
        stopScan()
        central.connect(p)
    }

    func disconnect() {
        wantsConnect = nil
        if let p = peripheral { central?.cancelPeripheralConnection(p) }
        peripheral = nil
        clearCharacteristics()
    }

    func stop() { disconnect() }

    func send(_ command: BoardCommand) {
        guard image == nil else { return }
        guard let p = peripheral, p.state == .connected, let c = commandChar else { return }
        var data = command.data
        data.append(0x0A)
        let type: CBCharacteristicWriteType = c.properties.contains(.writeWithoutResponse) ? .withoutResponse : .withResponse
        // Split to the negotiated ATT size; the board reassembles up to the newline.
        let chunk = max(20, p.maximumWriteValueLength(for: type))
        var start = data.startIndex
        while start < data.endIndex {
            let end = data.index(start, offsetBy: chunk, limitedBy: data.endIndex) ?? data.endIndex
            p.writeValue(data.subdata(in: start..<end), for: c, type: type)
            start = end
        }
    }

    // MARK: Main-actor handlers (CoreBluetooth calls back on the main queue)

    fileprivate func stateChanged(_ state: CBManagerState) {
        switch state {
        case .poweredOn:
            onEvent?(.ready)
            if wantsScan { startScan() }
            if let id = wantsConnect { connectNow(id) }
        case .poweredOff: onEvent?(.unavailable("Bluetooth is off"))
        case .unauthorized: onEvent?(.unavailable("Bluetooth permission is off in Settings"))
        case .unsupported: onEvent?(.unavailable("Bluetooth isn't available on this device"))
        default: break
        }
    }

    /// Kept, or iOS would let go of the connection. The store asks for its board as usual.
    fileprivate func restored(_ peripherals: [CBPeripheral]) {
        for p in peripherals { known[p.identifier] = p }
    }

    fileprivate func discovered(_ p: CBPeripheral, name: String, rssi: Int) {
        known[p.identifier] = p
        onDiscover?(DiscoveredBoard(id: p.identifier, name: name, rssi: rssi))
    }

    fileprivate func didConnect(_ p: CBPeripheral) {
        buffer.removeAll()
        p.discoverServices([ZboardGATT.service])
    }

    fileprivate func found(characteristics: [CBCharacteristic], on p: CBPeripheral) {
        guard p === peripheral else { return }
        for c in characteristics {
            if c.uuid == ZboardGATT.state {
                p.setNotifyValue(true, for: c)
                p.readValue(for: c)
            } else if c.uuid == ZboardGATT.command {
                commandChar = c
            } else if c.uuid == ZboardGATT.update {
                updateChar = c
            }
        }
        if commandChar != nil {
            onEvent?(.connected(p.identifier, p.name ?? "Zboard_01"))
            send(.sync)
        }
    }

    fileprivate func received(_ data: Data) {
        buffer.append(data)
        // Newline-delimited JSON; a notification holding one whole object also works.
        while let nl = buffer.firstIndex(of: 0x0A) {
            let line = Data(buffer[buffer.startIndex..<nl])
            buffer.removeSubrange(buffer.startIndex...nl)
            decode(line)
        }
        if !buffer.isEmpty, let patch = try? JSONDecoder().decode(BoardPatch.self, from: buffer) {
            buffer.removeAll()
            onPatch?(patch)
        }
        if buffer.count > 4096 { buffer.removeAll() }
    }

    private func decode(_ line: Data) {
        guard !line.isEmpty, let patch = try? JSONDecoder().decode(BoardPatch.self, from: line) else { return }
        onPatch?(patch)
    }

    fileprivate func lost(_ p: CBPeripheral) {
        guard p.identifier == peripheral?.identifier else { return }
        clearCharacteristics()
        onEvent?(.disconnected)
    }
}

extension BLEBoardLink: CBCentralManagerDelegate {
    nonisolated func centralManagerDidUpdateState(_ central: CBCentralManager) {
        let state = central.state
        MainActor.assumeIsolated { self.stateChanged(state) }
    }

    nonisolated func centralManager(_ central: CBCentralManager, willRestoreState dict: [String: Any]) {
        let peripherals = dict[CBCentralManagerRestoredStatePeripheralsKey] as? [CBPeripheral] ?? []
        MainActor.assumeIsolated { self.restored(peripherals) }
    }

    nonisolated func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral,
                                    advertisementData: [String: Any], rssi RSSI: NSNumber) {
        let name = (advertisementData[CBAdvertisementDataLocalNameKey] as? String) ?? peripheral.name ?? "Zboard_01"
        let rssi = RSSI.intValue
        MainActor.assumeIsolated { self.discovered(peripheral, name: name, rssi: rssi) }
    }

    nonisolated func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        MainActor.assumeIsolated { self.didConnect(peripheral) }
    }

    nonisolated func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        MainActor.assumeIsolated { self.onEvent?(.failed) }
    }

    nonisolated func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        MainActor.assumeIsolated { self.lost(peripheral) }
    }
}

extension BLEBoardLink: CBPeripheralDelegate {
    nonisolated func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        MainActor.assumeIsolated {
            guard let service = peripheral.services?.first(where: { $0.uuid == ZboardGATT.service }) else { return }
            peripheral.discoverCharacteristics([ZboardGATT.state, ZboardGATT.command, ZboardGATT.update], for: service)
        }
    }

    nonisolated func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        MainActor.assumeIsolated {
            self.found(characteristics: service.characteristics ?? [], on: peripheral)
        }
    }

    nonisolated func peripheral(_ peripheral: CBPeripheral, didWriteValueFor characteristic: CBCharacteristic, error: Error?) {
        let ok = error == nil
        MainActor.assumeIsolated { self.acknowledged(peripheral, characteristic, ok: ok) }
    }

    nonisolated func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        guard let data = characteristic.value else { return }
        MainActor.assumeIsolated { self.received(data) }
    }
}
