//
//  Theme.swift
//  Z_UI Speaker Interface
//
//  Design tokens taken from the Juice "Zboard_01 — Now Playing" design.
//

import SwiftUI
import UIKit
import CoreText

/// Palette. Monochrome on purpose: the only colour on screen comes from artwork. Every colour
/// has a dark-mode and a light-mode value; light mode is dark mode inverted.
enum Z {
    /// The screen behind everything: black, or white in light mode.
    static let background = Color(dark: 0x000000, light: 0xFFFFFF)
    static let page = Color(dark: 0x050304, light: 0xFBFAFB)      // --bg-page (also text on the ink-coloured cursor)
    static let shell = Color(dark: 0x0B0A0B, light: 0xF4F3F4)     // phone shell background
    static let wheel = Color(dark: 0x131113, light: 0xE9E7E9)     // --bg-wheel
    static let rim = Color(dark: 0xE0DCE0, light: 0x2E2B2E)       // --rim-wheel
    static let ink = Color(dark: 0xF5F3F5, light: 0x0F0D0F)       // --ink-primary
    static let muted = Color(dark: 0xAAA5AA, light: 0x5C575D)     // --ink-muted
    static let secondary = Color(dark: 0x969198, light: 0x6A656C) // --ink-secondary
    static let dim = Color(dark: 0x8C878E, light: 0x7A757C)       // --ink-dim
    static let ring = Color(dark: 0x777777, light: 0x8C8C8C)      // --ink-ring
    static let tickIdle = Color(dark: 0x858187, light: 0x8E8A90)  // --tick-idle
    static let tickActive = Color(dark: 0xEEEEEE, light: 0x161416) // --tick-active
    /// Shadows: deep on black, faint on white.
    static func shade(_ darkOpacity: Double, light lightOpacity: Double) -> Color {
        Color(dark: 0x000000, darkOpacity, light: 0x000000, lightOpacity)
    }

    // Shapes. Option rows are capsules; a card's corners are concentric with the rows inset
    // inside it: card radius = inset + half a row.
    static let rowHeight: CGFloat = 50
    static let cardInset: CGFloat = 16
    static let cardRadius: CGFloat = cardInset + rowHeight / 2
    /// Text inside a row's capsule sits this far in from the capsule's ends. Loose text and
    /// readouts in a card get the same, so they clear the card's corners like the rows do.
    static let rowTextInset: CGFloat = 18
}

extension Color {
    init(hex: UInt32, opacity: Double = 1) {
        self.init(.sRGB,
                  red: Double((hex >> 16) & 0xFF) / 255,
                  green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255,
                  opacity: opacity)
    }

    /// `dark` in dark mode, `light` in light mode.
    init(dark: UInt32, _ darkOpacity: Double = 1, light: UInt32, _ lightOpacity: Double = 1) {
        self.init(uiColor: UIColor { traits in
            let isLight = traits.userInterfaceStyle == .light
            let hex = isLight ? light : dark
            return UIColor(red: CGFloat((hex >> 16) & 0xFF) / 255,
                           green: CGFloat((hex >> 8) & 0xFF) / 255,
                           blue: CGFloat(hex & 0xFF) / 255,
                           alpha: isLight ? lightOpacity : darkOpacity)
        })
    }
}

/// Type: Orbitron, the wide face from the wheel, for everything, in one weight per mode:
/// Medium on black, a step heavier (SemiBold) on white, where thin strokes look thinner. The
/// weights asked for here don't change it, so hierarchy comes from size and colour. It runs
/// wide, so the old reading and readout sizes are scaled down to match their old widths. The
/// font is variable (Regular to Black in one file); each weight is named like a face of its own.
enum ZFont {
    /// The face in use. The root sets it when the phone's light or dark setting changes, just
    /// before it lays itself out again for that setting. (SwiftUI's `fontWeight` can't reach a
    /// custom font's other weights, so it's picked by name.)
    static var face = "Orbitron-Medium"

    static func face(light: Bool) -> String { light ? "Orbitron-SemiBold" : "Orbitron-Medium" }

    static func orbitron(_ size: CGFloat) -> Font {
        FontRegistry.ensure()
        return .custom(face, fixedSize: size)
    }

    /// Reading text (was Inter). Scales with Dynamic Type.
    static func inter(_ size: CGFloat, _ weight: Font.Weight = .regular) -> Font {
        FontRegistry.ensure()
        return .custom(face, size: size * 0.8)
    }

    /// Labels and readouts (was SF Mono).
    static func mono(_ size: CGFloat, _ weight: Font.Weight = .regular) -> Font {
        FontRegistry.ensure()
        return .custom(face, fixedSize: size * 0.86)
    }
}

/// Registers the bundled fonts once, for the app and for Xcode previews.
enum FontRegistry {
    private static let registered: Bool = {
        // Orbitron-VF holds every weight of Orbitron. (Orbitron-Medium.ttf, the older Medium-only
        // file, is no longer loaded.)
        for name in ["Orbitron-VF", "Inter-Regular", "Inter-Medium", "Inter-SemiBold", "Inter-Bold"] {
            let url = Bundle.main.url(forResource: name, withExtension: "ttf")
                ?? Bundle.main.url(forResource: name, withExtension: "ttf", subdirectory: "Fonts")
            if let url {
                CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
            }
        }
        return true
    }()

    static func ensure() { _ = registered }
}

/// Launch arguments, handy for screenshots: `-ZStartView eq`, `-ZShowDevices YES`, `-ZPress next`.
enum LaunchOptions {
    static var startView: AppView {
        switch UserDefaults.standard.string(forKey: "ZStartView") {
        case "input": .input
        case "eq": .eq
        case "mode": .mode
        default: .play
        }
    }

    static var showDevices: Bool { UserDefaults.standard.bool(forKey: "ZShowDevices") }
    /// Opens the room correction sheet, and starts measuring in it, for screenshots.
    static var showRoom: Bool { UserDefaults.standard.bool(forKey: "ZShowRoom") }
    static var roomAutoStart: Bool { UserDefaults.standard.bool(forKey: "ZRoomStart") }
    /// Starts with karaoke mode on, for screenshots.
    static var karaoke: Bool { UserDefaults.standard.bool(forKey: "ZKaraoke") }
    /// Starts in the expanded card mode.
    static var expanded: Bool { UserDefaults.standard.bool(forKey: "ZExpanded") }
    /// Keeps the card's pull bar showing.
    static var showGrabber: Bool { UserDefaults.standard.bool(forKey: "ZGrabber") }
    /// Starts with the wheel scrubbing the track, for screenshots.
    static var scrub: Bool { UserDefaults.standard.bool(forKey: "ZScrub") }
    /// Keeps light mode's type at the dark mode's weight, for comparing.
    static var plainLight: Bool { UserDefaults.standard.bool(forKey: "ZPlainLight") }
    /// Shows the demo board's made-up track and cover instead of the Music app's, for screenshots.
    static var demoTrack: Bool { UserDefaults.standard.bool(forKey: "ZDemoTrack") }
    /// Prints the display's corner radii as read from the system, for checking.
    static var logCorners: Bool { UserDefaults.standard.bool(forKey: "ZLogCorners") }

    static var debugPress: WheelKey? {
        UserDefaults.standard.string(forKey: "ZPress").flatMap(WheelKey.init(rawValue:))
    }

    /// Stages the wheel's part-turn toward its next click (-1…1), for screenshots of the row cursor.
    static var cursorProgress: Double? {
        UserDefaults.standard.object(forKey: "ZCursor") == nil ? nil : UserDefaults.standard.double(forKey: "ZCursor")
    }

    /// Starts the Mode card's cursor on this row, for screenshots of the custom controls.
    static var modeCursor: Int? {
        UserDefaults.standard.object(forKey: "ZModeCursor") == nil ? nil : UserDefaults.standard.integer(forKey: "ZModeCursor")
    }

    /// Stages the cards part-way pulled down (0…1), for screenshots of the rows on their way.
    static var pull: CGFloat? {
        UserDefaults.standard.object(forKey: "ZPull") == nil ? nil : CGFloat(UserDefaults.standard.double(forKey: "ZPull"))
    }

    /// Stages a finger on the view switchers (the wheel's open menu and the view bar), in
    /// options from the shown view, for screenshots of their pick.
    static var pickFinger: Double? {
        UserDefaults.standard.object(forKey: "ZPick") == nil ? nil : UserDefaults.standard.double(forKey: "ZPick")
    }

    /// Stages a sideways pull on the cards, in points, for screenshots of the card strip.
    static var pageDrag: CGFloat? {
        UserDefaults.standard.object(forKey: "ZPageDrag") == nil ? nil : CGFloat(UserDefaults.standard.double(forKey: "ZPageDrag"))
    }

    /// Stages the wheel's link status ("connected", "connecting"…) without a board, for screenshots.
    static var linkPreview: LinkStatus? {
        switch UserDefaults.standard.string(forKey: "ZLink") {
        case "connected": .connected
        case "connecting": .connecting
        case "offline": .offline
        default: nil
        }
    }
}
