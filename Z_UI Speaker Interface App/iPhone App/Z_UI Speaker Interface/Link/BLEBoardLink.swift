//
//  BLEBoardLink.swift
//  Z_UI Speaker Interface
//
//  Talks to the ESP32 on the board over Bluetooth LE. Protocol: BLE_PROTOCOL.md.
//

import CoreBluetooth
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
    private var wantsScan = false
    private var wantsConnect: UUID?
    private var buffer = Data()

    private func ensureCentral() {
        guard central == nil else { return }
        central = CBCentralManager(delegate: self, queue: .main,
                                   options: [CBCentralManagerOptionShowPowerAlertKey: false])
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
        peripheral = p
        p.delegate = self
        stopScan()
        central.connect(p)
    }

    func disconnect() {
        wantsConnect = nil
        if let p = peripheral { central?.cancelPeripheralConnection(p) }
        peripheral = nil
        commandChar = nil
    }

    func stop() { disconnect() }

    func send(_ command: BoardCommand) {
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

    fileprivate func discovered(_ p: CBPeripheral, name: String, rssi: Int) {
        known[p.identifier] = p
        onDiscover?(DiscoveredBoard(id: p.identifier, name: name, rssi: rssi))
    }

    fileprivate func didConnect(_ p: CBPeripheral) {
        buffer.removeAll()
        p.discoverServices([ZboardGATT.service])
    }

    fileprivate func found(characteristics: [CBCharacteristic], on p: CBPeripheral) {
        for c in characteristics {
            if c.uuid == ZboardGATT.state {
                p.setNotifyValue(true, for: c)
                p.readValue(for: c)
            } else if c.uuid == ZboardGATT.command {
                commandChar = c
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
        commandChar = nil
        onEvent?(.disconnected)
    }
}

extension BLEBoardLink: CBCentralManagerDelegate {
    nonisolated func centralManagerDidUpdateState(_ central: CBCentralManager) {
        let state = central.state
        MainActor.assumeIsolated { self.stateChanged(state) }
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
            peripheral.discoverCharacteristics([ZboardGATT.state, ZboardGATT.command], for: service)
        }
    }

    nonisolated func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        MainActor.assumeIsolated {
            self.found(characteristics: service.characteristics ?? [], on: peripheral)
        }
    }

    nonisolated func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        guard let data = characteristic.value else { return }
        MainActor.assumeIsolated { self.received(data) }
    }
}
