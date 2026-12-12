//
//  BoardModel.swift
//  Z_UI Speaker Interface
//
//  What the app knows about a Zboard_01 and how it talks about it.
//

import Foundation
import Observation

/// The four screens behind the buttons on top of the click wheel.
enum AppView: Int, CaseIterable, Identifiable {
    case play, input, eq, mode

    var id: Int { rawValue }

    var label: String {
        switch self {
        case .play: "Play"
        case .input: "Input"
        case .eq: "EQ"
        case .mode: "Mode"
        }
    }

    /// The view's icon, for the small menu capsule on the wheel's centre.
    var symbol: String {
        switch self {
        case .play: "music.note"
        case .input: "cable.connector"
        case .eq: "slider.vertical.3"
        case .mode: "gearshape.fill"
        }
    }

    var kicker: String {
        switch self {
        case .play: "Now Playing"
        case .input: "Input Select"
        case .eq: "Graphic EQ"
        case .mode: "Mode"
        }
    }
}

/// Audio sources on the board: the ESP32 radios, the PCM1862 line-in and USB-C audio.
enum InputSource: String, CaseIterable, Identifiable, Codable {
    case bluetooth = "bt"
    case wifi
    case lineIn = "line"
    case usb

    var id: String { rawValue }

    var name: String {
        switch self {
        case .bluetooth: "Bluetooth"
        case .wifi: "Wi-Fi"
        case .lineIn: "Line In"
        case .usb: "USB-C Audio"
        }
    }

    var short: String {
        switch self {
        case .bluetooth: "BT"
        case .wifi: "Wi-Fi"
        case .lineIn: "Line"
        case .usb: "USB"
        }
    }

    var detail: String {
        switch self {
        case .bluetooth: "Wireless"
        case .wifi: "Network"
        case .lineIn: "3.5 mm"
        case .usb: "USB-C"
        }
    }
}

enum ChannelMode: String, Codable {
    case stereo, mono

    var name: String { self == .stereo ? "Stereo" : "Mono" }
    var detail: String { self == .stereo ? "L / R" : "L + R" }
    var toggled: ChannelMode { self == .stereo ? .mono : .stereo }
}

/// Set by the Battery/USB switch on the board; the app only reports it.
enum PowerSource: String, Codable {
    case usbPD = "pd"
    case battery = "bat"

    var name: String { self == .usbPD ? "USB-C PD" : "Battery" }
}

struct NowPlaying: Equatable {
    var title = ""
    var artist = ""
    var album = ""
    var position: Double = 0
    var duration: Double = 0
    var isPlaying = false
}

enum EQBands {
    static let labels = ["60", "250", "1k", "4k", "12k"]
    static let names = ["60 HZ", "250 HZ", "1 KHZ", "4 KHZ", "12 KHZ"]
    static let range = -12...12
}

enum EQPreset: String, CaseIterable, Identifiable {
    case flat, bass, vocal, night

    var id: String { rawValue }
    var name: String { rawValue.capitalized }

    var gains: [Int] {
        switch self {
        case .flat: [0, 0, 0, 0, 0]
        case .bass: [6, 4, 0, -1, 0]
        case .vocal: [-2, -1, 3, 4, 1]
        case .night: [-4, -2, 0, 1, -2]
        }
    }

    static func matching(_ gains: [Int]) -> EQPreset? { allCases.first { $0.gains == gains } }
}

/// Everything the board reports. Updated from `BoardPatch`es.
// MARK: - Custom controls

/// A control the board's firmware asks for: a button, a toggle or a slider, named by the
/// firmware. The board firmware is open source, so whoever changes it can add controls of
/// their own; the app lists them on the Mode card under "Custom elements" (BLE_PROTOCOL.md §9).
struct CustomControl: Equatable, Identifiable {
    enum Kind: String {
        case button, toggle, slider
    }

    /// The firmware's own key for it, sent back with every command for it.
    let id: String
    var kind: Kind
    var name: String
    /// A toggle's state.
    var isOn = false
    /// A slider's value, 0–100.
    var level = 0

    /// Takes a value as the board sends it, read the way this kind of control reads it.
    mutating func take(_ value: ControlValue) {
        switch kind {
        case .button: break
        case .toggle: isOn = value.isOn
        case .slider: level = value.level
        }
    }
}

/// A custom control's value on the wire: `true`/`false` for a toggle, a number for a slider.
/// Either is read sensibly as the other.
enum ControlValue: Equatable {
    case bool(Bool)
    case number(Double)

    var isOn: Bool {
        switch self {
        case .bool(let b): b
        case .number(let n): n != 0
        }
    }

    /// 0–100.
    var level: Int {
        switch self {
        case .bool(let b): b ? 100 : 0
        case .number(let n): n.isFinite ? min(100, max(0, Int(n.rounded()))) : 0
        }
    }
}

/// One control in a `ctl` patch. A new `id` adds a control (it needs a `type`); a known one
/// changes only the fields given. Reads whatever arrives without failing: a control it can't
/// make sense of is skipped, not the rest of the line.
struct ControlPatch: Decodable, Equatable {
    var id: String
    var type: String?
    var name: String?
    var value: ControlValue?

    init(id: String, type: String? = nil, name: String? = nil, value: ControlValue? = nil) {
        self.id = id
        self.type = type
        self.name = name
        self.value = value
    }

    private enum Key: String, CodingKey { case id, type, name, value }

    init(from decoder: Decoder) throws {
        let c = try? decoder.container(keyedBy: Key.self)
        id = (try? c?.decode(String.self, forKey: .id)) ?? ""
        type = try? c?.decode(String.self, forKey: .type)
        name = try? c?.decode(String.self, forKey: .name)
        if let b = try? c?.decode(Bool.self, forKey: .value) {
            value = .bool(b)
        } else if let n = try? c?.decode(Double.self, forKey: .value) {
            value = .number(n)
        }
    }
}

/// What the board reports many times a second: where its track is, and the power drawn. Kept
/// apart from BoardState, so each reading redraws only what shows it, not every screen.
@Observable final class LiveReading {
    var position = 0.0
    var volts = 20.0
    var amps = 0.0

    var watts: Double { volts * amps }
}

struct BoardState: Equatable {
    var name = "Zboard_01"
    var firmware = "–"
    var volume = 64
    var input: InputSource = .bluetooth
    var available: Set<InputSource> = Set(InputSource.allCases)
    var channel: ChannelMode = .stereo
    var power: PowerSource = .usbPD
    // What the board reports many times a second. The store keeps these in its LiveReading
    // instead, and leaves them out of its BoardState; the demo board simulates with them.
    var volts = 20.0          // INA226 bus voltage
    var amps = 0.0            // INA226 current
    var nowPlaying = NowPlaying()
    var eq = [0, 0, 0, 0, 0]  // dB per band
    var led = 40              // WS2812B brightness, %
    /// Karaoke mode, run by the ESP32. The app only switches it and shows it.
    var karaoke = false
    /// Room correction (BLE_PROTOCOL.md §8). `canCalibrate`: the firmware can play the
    /// measurement sweep, which it says by reporting the sweep's length.
    var canCalibrate = false
    var calStored = false
    var calOn = false
    var sweepSeconds = 6.0
    /// The DSP's sample rate, for the correction filters' maths.
    var sampleRate = 48_000.0
    /// Controls the firmware has asked for, in the order it first sent them.
    var custom: [CustomControl] = []

    var watts: Double { volts * amps }

    mutating func apply(_ p: BoardPatch) {
        if let v = p.name { name = v }
        if let v = p.fw { firmware = v }
        if let v = p.vol { volume = min(100, max(0, v)) }
        if let v = p.input { input = v }
        if let v = p.avail { available = Set(v) }
        if let v = p.ch { channel = v }
        if let v = p.src { power = v }
        if let v = p.v { volts = v }
        if let v = p.i { amps = v }
        if let v = p.play { nowPlaying.isPlaying = v }
        if let v = p.title { nowPlaying.title = v }
        if let v = p.artist { nowPlaying.artist = v }
        if let v = p.album { nowPlaying.album = v }
        if let v = p.pos { nowPlaying.position = v }
        if let v = p.dur { nowPlaying.duration = v }
        if let v = p.eq, v.count == 5 { eq = v.map { min(12, max(-12, $0)) } }
        if let v = p.led { led = min(100, max(0, v)) }
        if let v = p.karaoke { karaoke = v }
        if let v = p.cal { calStored = v }
        if let v = p.calon { calOn = v }
        if let v = p.sweep, v > 0 { sweepSeconds = min(20, v); canCalibrate = true }
        if let v = p.fs, v >= 8_000 { sampleRate = v }
        // Removals first, so one line can take controls away and add new ones.
        if let gone = p.ctldel {
            if gone.contains("*") { custom.removeAll() } else { custom.removeAll { gone.contains($0.id) } }
        }
        for c in p.ctl ?? [] where !c.id.isEmpty { merge(c) }
    }

    /// Adds a new control, or changes the fields given of one already there.
    private mutating func merge(_ c: ControlPatch) {
        let kind = c.type.flatMap { CustomControl.Kind(rawValue: $0.lowercased()) }
        let name = c.name?.trimmingCharacters(in: .whitespacesAndNewlines)
        if let i = custom.firstIndex(where: { $0.id == c.id }) {
            if let kind { custom[i].kind = kind }
            if let name, !name.isEmpty { custom[i].name = name }
            if let v = c.value { custom[i].take(v) }
        } else {
            guard let kind else { return }
            var new = CustomControl(id: c.id, kind: kind, name: name.flatMap { $0.isEmpty ? nil : $0 } ?? c.id)
            if let v = c.value { new.take(v) }
            custom.append(new)
        }
    }
}

/// A partial state update. Every key is optional, see BLE_PROTOCOL.md.
struct BoardPatch: Decodable {
    var name: String?
    var fw: String?
    var vol: Int?
    var input: InputSource?
    var avail: [InputSource]?
    var ch: ChannelMode?
    var src: PowerSource?
    var v: Double?
    var i: Double?
    var play: Bool?
    var title: String?
    var artist: String?
    var album: String?
    var pos: Double?
    var dur: Double?
    var eq: [Int]?
    var led: Int?
    var karaoke: Bool?
    var cal: Bool?
    var calon: Bool?
    var meas: Int?
    var sweep: Double?
    var fs: Double?
    /// Custom controls to add or change (BLE_PROTOCOL.md §9).
    var ctl: [ControlPatch]?
    /// Custom controls to take away, by `id`; `"*"` takes them all.
    var ctldel: [String]?

    enum CodingKeys: String, CodingKey {
        case name, fw, vol, input = "in", avail, ch, src, v, i, play, title, artist, album, pos, dur, eq, led, karaoke
        case cal, calon, meas, sweep, fs
        case ctl, ctldel
    }
}

/// Commands the app sends, encoded as one JSON object each.
enum BoardCommand: Equatable {
    case sync
    case volume(Int)
    case input(InputSource)
    case channel(ChannelMode)
    case play, pause, next, previous
    /// Jump to this second of the track.
    case seek(Int)
    case eq([Int])
    case led(Int)
    case karaoke(Bool)
    /// Room correction (BLE_PROTOCOL.md §8). Play the measurement sweep: 1 through the bare
    /// speaker, 2 through the staged set, 0 stop.
    case measure(Int)
    /// Stage a correction for measurement sweeps only. Nothing you hear changes.
    case calSet(preampDB: Double, filters: [PeakFilter])
    /// Keep the staged set: it becomes the board's stored correction, in use.
    case calKeep
    /// Forget the staged set.
    case calDrop
    case calOn(Bool)
    /// Delete the stored correction.
    case calClear
    /// A custom control (BLE_PROTOCOL.md §9): a button pressed (no value), a toggle switched,
    /// or a slider set (0–100).
    case control(id: String, value: ControlValue?)

    var payload: [String: Any] {
        switch self {
        case .sync: ["cmd": "sync"]
        case .volume(let v): ["cmd": "vol", "value": v]
        case .input(let s): ["cmd": "in", "value": s.rawValue]
        case .channel(let c): ["cmd": "ch", "value": c.rawValue]
        case .play: ["cmd": "play"]
        case .pause: ["cmd": "pause"]
        case .next: ["cmd": "next"]
        case .previous: ["cmd": "prev"]
        case .seek(let t): ["cmd": "seek", "value": t]
        case .eq(let g): ["cmd": "eq", "value": g]
        case .led(let v): ["cmd": "led", "value": v]
        case .karaoke(let on): ["cmd": "karaoke", "value": on]
        case .measure(let mode): ["cmd": "measure", "value": mode]
        case .calSet(let pre, let filters):
            ["cmd": "calset", "pre": Self.tenth(pre),
             "value": filters.map { [Int($0.frequency.rounded()), Self.hundredth($0.q), Self.tenth($0.gainDB)] as [Any] }]
        case .calKeep: ["cmd": "calkeep"]
        case .calDrop: ["cmd": "caldrop"]
        case .calOn(let on): ["cmd": "calon", "value": on]
        case .calClear: ["cmd": "calclear"]
        case .control(let id, nil): ["cmd": "ctl", "id": id]
        case .control(let id, .bool(let on)?): ["cmd": "ctl", "id": id, "value": on]
        case .control(let id, let value?): ["cmd": "ctl", "id": id, "value": value.level]
        }
    }

    var data: Data { (try? JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])) ?? Data() }

    // Short numbers on the wire: a Double like 0.1 would otherwise go out as 0.10000000000000001.
    private static func tenth(_ x: Double) -> Decimal { Decimal((x * 10).rounded()) / 10 }
    private static func hundredth(_ x: Double) -> Decimal { Decimal((x * 100).rounded()) / 100 }
}
