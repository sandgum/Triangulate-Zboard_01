//
//  Setup.swift
//  Z_UI Speaker Interface
//
//  What the setup guide asks and says. The board's facts come from its schematic, its circuit
//  board file, the firmware's README and the parts' datasheets.
//

import SwiftUI

/// What the board is going to be.
enum SetupUse: String, CaseIterable, Identifiable {
    case amplifier, usb, battery, stereoBattery, custom

    var id: String { rawValue }

    var name: String {
        switch self {
        case .amplifier: "Stereo amplifier"
        case .usb: "Mono USB-C speaker"
        case .battery: "Mono battery speaker"
        case .stereoBattery: "Stereo battery speaker"
        case .custom: "Custom build"
        }
    }

    var detail: String {
        switch self {
        case .amplifier: "For ready-made speakers"
        case .usb: "One speaker, on a USB-C charger"
        case .battery: "One speaker, on a battery pack"
        case .stereoBattery: "Left and right, on a battery pack"
        case .custom: "Skip this, I know the board"
        }
    }

    var isMono: Bool { self == .usb || self == .battery }
    var onBattery: Bool { self == .battery || self == .stereoBattery }
}

enum SetupStep: String {
    case product, use, ways, switches, power, speakers, buttons, pins
}

/// The answers so far, and what follows from them.
struct SetupPlan: Equatable {
    var use = SetupUse.amplifier
    var twoWay = false

    var steps: [SetupStep] {
        [.product, .use] + (use.isMono ? [.ways] : []) + [.switches, .power, .speakers, .buttons, .pins]
    }
}

/// A figure to stay inside of.
struct SetupSpec: Hashable {
    var name: String
    var value: String
}

/// Something picked out on the board, in the circuit board file's millimetres.
struct BoardBox: Hashable {
    var x: ClosedRange<Float>
    var y: ClosedRange<Float>
    var up: ClosedRange<Float>

    var corners: [SIMD3<Float>] {
        [x.lowerBound, x.upperBound].flatMap { x in
            [y.lowerBound, y.upperBound].flatMap { y in
                [up.lowerBound, up.upperBound].map { BoardModel.place(x, y, up: $0) }
            }
        }
    }
}

/// A label on the board.
struct BoardLabel: Hashable {
    enum Side { case above, below, left, right }

    var text: String
    var detail: String?
    var at: SIMD3<Float>
    var side: Side
    /// How far off the label stands, in points, and whether a line joins it up.
    var gap: CGFloat = 22
    /// Where that's measured from, when it isn't the end of the line.
    var past: SIMD3<Float>?
    var line = true
    /// The one to go by, filled in.
    var strong = true
    /// Which way to slide: an arrow on that side of the text.
    var arrow: Side?
}

/// A step that shows something on the board.
struct SetupPage {
    var title: String
    var text: String
    var specs: [SetupSpec] = []
    var shot: BoardShot
    var boxes: [BoardBox] = []
    var labels: [BoardLabel] = []
}

extension SetupPlan {
    /// The whole board on its turntable.
    static let whole = BoardShot(at: BoardModel.place(147.2, 101.12, up: 4.51), size: CGSize(width: 74, height: 74),
                                 rise: 14 * .pi / 180, spins: true)

    /// `inTwoWay`: a board is connected, and plays its tweeter's half on B.
    func page(_ step: SetupStep, inTwoWay: Bool = false) -> SetupPage? {
        switch step {
        case .product, .use, .ways: nil
        case .switches: switches
        case .power: use.onBattery ? battery : usbPower
        case .speakers: speakers(inTwoWay: inTwoWay)
        case .buttons: Self.buttons
        case .pins: Self.pins
        }
    }

    /// SW1 is to the left for a battery, SW5 to the left for mono.
    var leversLeft: (power: Bool, output: Bool) { (use.onBattery, use.isMono) }

    private var switches: SetupPage {
        func pair(_ left: String, _ right: String, y: Float, toLeft: Bool) -> [BoardLabel] {
            [BoardLabel(text: left, at: BoardModel.place(135.2, y, up: 0.8), side: .left, gap: 8, line: false,
                        strong: toLeft, arrow: toLeft ? .left : nil),
             BoardLabel(text: right, at: BoardModel.place(143.25, y, up: 0.8), side: .right, gap: 8, line: false,
                        strong: !toLeft, arrow: toLeft ? nil : .right)]
        }
        let power = leversLeft.power ? "Battery" : "USB", output = leversLeft.output ? "Mono" : "Stereo"
        return SetupPage(
            title: "Set two switches",
            text: "With nothing plugged in, slide them to \(output) and \(power).",
            shot: BoardShot(at: BoardModel.place(139.22, 111, up: 0.7), size: CGSize(width: 8.4, height: 14), rise: 0.3,
                            room: EdgeInsets(top: 0, leading: 124, bottom: 0, trailing: 116)),
            labels: pair("Mono", "Stereo", y: 108.2, toLeft: leversLeft.output)
                + pair("Battery", "USB", y: 114.4, toLeft: leversLeft.power))
    }

    /// What power comes after.
    private var wired: String { use.isMono && !twoWay ? "the speaker" : "the speakers" }

    private var usbPower: SetupPage {
        SetupPage(
            title: "USB-C power",
            text: "Use a USB-C PD charger, up to 100 W. A 5 V one won’t start the board. Plug it in last, after \(wired).",
            specs: [SetupSpec(name: "Min", value: "9 V"), SetupSpec(name: "Max", value: "20 V"), SetupSpec(name: "Max current", value: "5 A")],
            shot: BoardShot(at: BoardModel.place(172.6, 125.4, up: 1), size: CGSize(width: 17, height: 13), turn: -0.25, rise: -0.5,
                            room: EdgeInsets(top: 74, leading: 0, bottom: 0, trailing: 0)),
            boxes: [BoardBox(x: 169.1...178.05, y: 122.35...129.75, up: 0...3.31)],
            labels: [BoardLabel(text: "Power in", detail: "9–20 V, 5 A max", at: BoardModel.place(173.57, 122.35, up: 3.3), side: .above)])
    }

    private var battery: SetupPage {
        SetupPage(
            title: "Battery power",
            text: "Use a 3S to 5S Li-ion or LiPo pack with its own protection. The board can’t charge it. Connect it last, after \(wired).",
            specs: [SetupSpec(name: "Min", value: "9 V"), SetupSpec(name: "Max", value: "21 V"), SetupSpec(name: "Max current", value: "5 A")],
            shot: BoardShot(at: BoardModel.place(147.1, 74, up: 7), size: CGSize(width: 17, height: 18), rise: 0.85,
                            room: EdgeInsets(top: 56, leading: 0, bottom: 0, trailing: 0)),
            boxes: [BoardBox(x: 141.98...152.2, y: 70.47...80.4, up: 0...13.8)],
            labels: [Self.wire("+", 144.52), Self.wire("−", 149.6)])
    }

    /// A screw terminal's label, over the top of its block, joined to the hole the wire goes in.
    private static func wire(_ name: String, _ x: Float) -> BoardLabel {
        BoardLabel(text: name, at: BoardModel.place(x, 70.47, up: 5), side: .above, gap: 16, past: BoardModel.place(x, 70.47),
                   strong: name.hasSuffix("+"))
    }

    private func speakers(inTwoWay: Bool) -> SetupPage {
        let text: String, a: String, b: String
        switch (use.isMono, twoWay) {
        case (false, _):
            (a, b) = ("Left", "Right")
            text = "Left speaker to A, right speaker to B. Match + to +."
        case (true, false):
            (a, b) = ("Speaker", "Silent")
            text = "Your speaker to A, since B is silent. Match + to +. The Mode card can swap the two."
        case (true, true):
            (a, b) = ("Woofer", "Tweeter")
            text = "Leave the tweeter off for now: bass can burn it out. Add it once Z_UI has connected and the Mode card says Mono 2-way."
        }
        let wait = inTwoWay && !twoWay ? " Your board is in Mono 2-way: change that on the Mode card, with no tweeter on B." : ""
        func group(_ name: String, _ x: Float) -> BoardLabel {
            BoardLabel(text: name, at: BoardModel.place(x, 70.47), side: .above, gap: 52, line: false, strong: false)
        }
        return SetupPage(
            title: "Speaker wires",
            text: text + " Never connect a speaker wire to ground." + wait,
            specs: [SetupSpec(name: "Min load", value: "4 Ω"), SetupSpec(name: "Max each", value: "38 W"), SetupSpec(name: "Wire, AWG", value: "26–14")],
            shot: BoardShot(at: BoardModel.place(168.6, 74, up: 7), size: CGSize(width: 24, height: 18), rise: 0.85,
                            room: EdgeInsets(top: 92, leading: 0, bottom: 0, trailing: 0)),
            boxes: [BoardBox(x: 158.1...179.1, y: 70.47...80.4, up: 0...13.8)],
            labels: [Self.wire("A+", 160.99), Self.wire("A−", 166.07), Self.wire("B−", 171.15), Self.wire("B+", 176.23),
                     group(a, 163.53), group(b, 173.69)])
    }

    private static let buttons = SetupPage(
        title: "The buttons",
        text: "Hold both volume buttons for 3 seconds to allow a firmware update.",
        shot: BoardShot(at: BoardModel.place(146, 120.2, up: 2), size: CGSize(width: 40, height: 19), rise: 0.12,
                        room: EdgeInsets(top: 74, leading: 0, bottom: 74, trailing: 0)),
        boxes: [BoardBox(x: 127...133, y: 111.38...117.38, up: 0...3.6), BoardBox(x: 150.1...156.1, y: 122.92...128.92, up: 0...3.6),
                BoardBox(x: 159...165, y: 122.97...128.97, up: 0...3.6)],
        labels: [BoardLabel(text: "Reset", detail: "Restarts it", at: BoardModel.place(130, 111.38, up: 3.6), side: .above, strong: false),
                 BoardLabel(text: "Volume −", detail: "Hold: next input", at: BoardModel.place(153.1, 128.92, up: 3.6), side: .below),
                 BoardLabel(text: "Volume +", detail: "Press twice: play/pause\nHold: on/off", at: BoardModel.place(162, 122.97, up: 3.6), side: .above)])

    private static let pins: SetupPage = {
        func label(_ text: String, row n: Float, left: Bool = false, detail: String, strong: Bool = false) -> BoardLabel {
            BoardLabel(text: text, detail: detail, at: BoardModel.place(left ? 116.46 : 119, 73.64 + 2.54 * n, up: 8.5), side: left ? .left : .right,
                       gap: 26, strong: strong)
        }
        return SetupPage(
            title: "Pins of your own",
            text: "21 GPIOs are free for custom features: knobs, buttons, lights, sensors. Never put 5 V on them. Leave pin 12 loose at startup.",
            specs: [SetupSpec(name: "Min", value: "0 V"), SetupSpec(name: "Max", value: "3.3 V"), SetupSpec(name: "Max each pin", value: "20 mA"),
                    SetupSpec(name: "Max 3.3 V out", value: "500 mA")],
            shot: BoardShot(at: BoardModel.place(117.73, 91.42, up: 6), size: CGSize(width: 7, height: 42), rise: 0.1,
                            room: EdgeInsets(top: 0, leading: 116, bottom: 0, trailing: 140)),
            boxes: [BoardBox(x: 115.19...120.27, y: 74.95...102.8, up: 2.5...8.5)],
            labels: [label("GND", row: 0, detail: "Pins 1, 2, 30"), label("3.3 V out", row: 1, left: true, detail: "Pins 3, 29"),
                     label("21 GPIOs", row: 6, detail: "Pins 4–24", strong: true), label("I2C, UART", row: 12.5, detail: "Pins 25–28")])
    }()
}
