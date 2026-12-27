//
//  BoardLink.swift
//  Z_UI Speaker Interface
//
//  A connection to a board: the real one over Bluetooth LE, or the demo.
//

import Foundation

protocol BoardLink: AnyObject {
    var onPatch: ((BoardPatch) -> Void)? { get set }
    func send(_ command: BoardCommand)
    func stop()
}

/// A simulated board so the app is fully usable without hardware (and in the Simulator).
final class DemoBoardLink: BoardLink {
    var onPatch: ((BoardPatch) -> Void)?

    private var s: BoardState
    private var track = 0
    private var phase = 0.0
    private var recent: [Double] = []
    private var timer: Task<Void, Never>?

    private static let tracks: [(title: String, artist: String, album: String, length: Double)] = [
        ("Lilac Static", "Demo Signal", "Copper Pour", 222),
        ("Ground Plane", "Demo Signal", "Copper Pour", 197),
        ("Spread Spectrum", "Demo Signal", "Copper Pour", 254),
        ("Class D", "Demo Signal", "Copper Pour", 181),
    ]

    init(state: BoardState) {
        s = state
        s.firmware = "demo"
        s.power = LaunchOptions.battery ? .battery : .usbPD
        s.volts = 20.0
        s.available = Set(InputSource.allCases)
        s.crossover = s.crossover ?? 3_000
        s.chime = s.chime ?? 50
        s.lowBass = s.lowBass ?? 50
        s.eqMost = 24
        s.levels = LaunchOptions.clamp == nil ? s.levels ?? [0, 0] : [-6, -6]
        s.levelsClamped = LaunchOptions.clamp != nil
        s.speaker = s.speaker ?? .a
        s.canSwitch = true
        s.isOn = true
        s.mostAmps = 2.87
        s.music = .this
        // What a changed firmware might add: the demo shows a few, so there's something to try.
        s.custom = [
            CustomControl(id: "loud", kind: .toggle, name: "Loudness", isOn: true),
            CustomControl(id: "bass", kind: .slider, name: "Bass boost", level: 30),
            CustomControl(id: "night", kind: .toggle, name: "Night mode"),
            CustomControl(id: "tone", kind: .button, name: "Test tone"),
        ]
        load(track: 0, at: 158, playing: true)
    }

    func start() {
        emitAll()
        timer = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .milliseconds(250))
                self?.tick()
            }
        }
    }

    func stop() {
        timer?.cancel()
        timer = nil
    }

    func send(_ command: BoardCommand) {
        var p = BoardPatch()
        switch command {
        case .sync: emitAll(); return
        case .volume(let v): s.volume = v; p.vol = v
        case .input(let i): s.input = i; p.input = i
        case .channel(let c): s.channel = c; p.ch = c == .stereo ? .stereo : .mono; p.ways = c.ways
        case .crossover(let hz): s.crossover = hz; p.xo = hz
        case .speaker(let one): s.speaker = one; p.spk = one
        case .power(let on):
            s.isOn = on
            p.on = on
            if !on { s.nowPlaying.isPlaying = false; p.play = false }
        case .phone: return
        case .link: s.music = .this; p.aud = .this
        case .play: s.nowPlaying.isPlaying = true; p.play = true
        case .pause: s.nowPlaying.isPlaying = false; p.play = false
        case .next: load(track: track + 1, at: 0, playing: true); emitTrack(); return
        case .previous:
            if s.nowPlaying.position > 3 {
                s.nowPlaying.position = 0
                p.pos = 0
            } else {
                load(track: track - 1, at: 0, playing: true)
                emitTrack()
                return
            }
        case .seek(let t):
            s.nowPlaying.position = min(s.nowPlaying.duration, Double(max(0, t)))
            p.pos = s.nowPlaying.position
        case .eq(let g): s.eq = g; p.eq = g
        case .lowBass(let v): s.lowBass = v; p.lbass = v
        case .levels(let v): s.levels = v; s.levelsClamped = false; p.drv = v; p.drvauto = false
        case .led(let v): s.led = v; p.led = v
        case .chime(let v): s.chime = v; p.chime = v
        case .karaoke(let on): s.karaoke = on; p.karaoke = on
        // The demo board has no speaker to sweep: the app makes up the room (DemoRoom).
        case .measure, .calSet, .calDrop: return
        case .calKeep: s.calStored = true; s.calOn = true; p.cal = true; p.calon = true
        case .calOn(let on): s.calOn = on && s.calStored; p.calon = s.calOn
        case .calClear: s.calStored = false; s.calOn = false; p.cal = false; p.calon = false
        case .control(let id, let value):
            guard let i = s.custom.firstIndex(where: { $0.id == id }), let value else { return }
            s.custom[i].take(value)
            p.ctl = [ControlPatch(id: id, value: s.custom[i].kind == .toggle ? .bool(s.custom[i].isOn)
                                                                            : .number(Double(s.custom[i].level)))]
        }
        onPatch?(p)
    }

    private func load(track index: Int, at position: Double, playing: Bool) {
        let n = Self.tracks.count
        track = ((index % n) + n) % n
        let t = Self.tracks[track]
        s.nowPlaying = NowPlaying(title: t.title, artist: t.artist, album: t.album,
                                  position: position, duration: t.length, isPlaying: playing)
    }

    private func tick() {
        phase += 0.25
        if s.nowPlaying.isPlaying {
            s.nowPlaying.position += 0.25
            if s.nowPlaying.position >= s.nowPlaying.duration {
                load(track: track + 1, at: 0, playing: true)
                emitTrack()
            }
        }
        // Music-like current draw: louder volume, bigger peaks.
        let level = pow(Double(s.volume) / 100, 2)
        let beat = 0.55 + 0.45 * abs(sin(phase * 2.3)) * Double.random(in: 0.7...1.0)
        let amps = 0.06 + (s.nowPlaying.isPlaying ? level * 3.0 * beat : 0)
        // As the board does: the mean over some seconds, and the highest of the last 10.
        let now = min(s.mostAmps ?? 5, amps)
        s.amps += (now - s.amps) * 0.08
        recent = recent.suffix(39) + [now * 1.6]
        s.peak = min(s.mostAmps ?? 5, recent.max() ?? now)
        s.volts = 20.0 - s.amps * 0.04 + Double.random(in: -0.01...0.01)

        var p = BoardPatch()
        p.pos = s.nowPlaying.position
        p.play = s.nowPlaying.isPlaying
        p.v = s.volts
        p.i = s.amps
        p.ipk = s.peak
        onPatch?(p)
    }

    private func emitTrack() {
        var p = BoardPatch()
        p.title = s.nowPlaying.title
        p.artist = s.nowPlaying.artist
        p.album = s.nowPlaying.album
        p.pos = s.nowPlaying.position
        p.dur = s.nowPlaying.duration
        p.play = s.nowPlaying.isPlaying
        onPatch?(p)
    }

    private func emitAll() {
        var p = BoardPatch()
        p.name = s.name
        p.fw = s.firmware
        p.on = s.isOn
        p.vol = s.volume
        p.input = s.input
        p.avail = Array(s.available)
        p.ch = s.channel == .stereo ? .stereo : .mono
        p.ways = s.channel.ways
        p.xo = s.crossover
        p.spk = s.speaker
        p.src = s.power
        p.sw = s.canSwitch
        p.v = s.volts
        p.i = s.amps
        p.ipk = s.peak
        p.imax = s.mostAmps
        p.aud = s.music
        p.who = s.musicFrom
        p.eq = s.eq
        p.eqmax = s.eqMost
        p.lbass = s.lowBass
        p.drv = s.levels
        p.drvauto = s.levelsClamped
        p.led = s.led
        p.chime = s.chime
        p.karaoke = s.karaoke
        p.cal = s.calStored
        p.calon = s.calOn
        p.sweep = s.sweepSeconds
        p.fs = s.sampleRate
        p.ctl = s.custom.map { c in
            ControlPatch(id: c.id, type: c.kind.rawValue, name: c.name,
                         value: c.kind == .toggle ? .bool(c.isOn) : c.kind == .slider ? .number(Double(c.level)) : nil)
        }
        onPatch?(p)
        emitTrack()
    }
}
