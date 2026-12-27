//
//  GlanceViews.swift
//  Z_UI Live Activity
//
//  What the lock screen and the Dynamic Island show of the board, in Z_UI's own look: one colour,
//  thin ticks, Orbitron for titles and large figures, and Oxanium for small type.
//

import AppIntents
import SwiftUI

/// The app's palette, as far as it's needed here (Theme.swift).
struct GlanceInk {
    let ink, muted, dim, tickIdle, paper: Color

    init(_ scheme: ColorScheme) {
        func grey(_ hex: UInt32) -> Color {
            Color(.sRGB, red: Double(hex >> 16) / 255, green: Double(hex >> 8 & 0xFF) / 255, blue: Double(hex & 0xFF) / 255)
        }
        let light = scheme == .light
        ink = grey(light ? 0x0F0D0F : 0xF5F3F5)
        muted = grey(light ? 0x5C575D : 0xAAA5AA)
        dim = grey(light ? 0x7A757C : 0x8C878E)
        tickIdle = ink.opacity(0.28)
        paper = light ? .white : .black
    }
}

enum GlanceFont {
    static func title(_ size: CGFloat) -> Font { .custom("Orbitron-Medium", fixedSize: size) }
    static func small(_ size: CGFloat, strong: Bool = false) -> Font {
        .custom(strong ? "Oxanium-SemiBold" : "Oxanium-Medium", fixedSize: size)
    }
}

extension BoardGlance {
    /// `stale`: the app hasn't been heard from for a while, so this may be out of date.
    func words(stale: Bool) -> String {
        switch link {
        case .gone: "Not connected"
        case _ where stale: "Open Z_UI to refresh"
        case .lost: "Looking for the board…"
        case .standby: "Standby"
        case .on: music ?? "Connected"
        }
    }

    /// Everything, for VoiceOver.
    func spoken(stale: Bool) -> String {
        var parts = [name, words(stale: stale)]
        if isHere, !stale { parts += ["Volume \(volume) percent"] + modes.map(\.name) }
        if link == .on, !stale, let watts { parts.append("\(watts) watts") }
        return parts.joined(separator: ", ")
    }
}

// MARK: - The board

/// The board's 3D model, which turns as its volume does: quiet faces one way, loud the other. A Live
/// Activity can't draw in 3D, so these are pictures of the app's own model, in 21 steps of its turn.
/// It loses its colour while the board isn't there.
struct TurningBoard: View {
    let glance: BoardGlance
    var stale = false
    /// The Dynamic Island's, which may be no bigger than the space it goes in.
    var small = false
    @Environment(\.isLuminanceReduced) private var dimmed

    var body: some View {
        let here = glance.isHere && !stale
        let step = min(20, max(0, Int((Double(glance.volume) / 5).rounded())))
        Image("\(small ? "BoardSmall" : "Board")-\(step < 10 ? "0" : "")\(step)")
            .resizable()
            .scaledToFit()
            .saturation(here ? 1 : 0)
            .opacity(!here ? 0.45 : glance.link == .standby ? 0.6 : dimmed ? 0.75 : 1)
            .accessibilityHidden(true)
    }
}

// MARK: - The volume

/// The app's row of ticks, lit as far as the volume.
struct VolumeTicks: View {
    let glance: BoardGlance
    var stale = false
    @Environment(\.colorScheme) private var scheme
    private static let count = 45

    var body: some View {
        let colors = GlanceInk(scheme)
        let lit = glance.link == .on && !stale ? Int((Double(glance.volume) / 100 * Double(Self.count)).rounded()) : 0
        HStack(spacing: 0) {
            ForEach(0..<Self.count, id: \.self) { i in
                RoundedRectangle(cornerRadius: 1)
                    .fill(i < lit ? colors.ink : colors.tickIdle)
                    .frame(width: 2, height: i < lit ? 10 : 8)
                if i < Self.count - 1 { Spacer(minLength: 0) }
            }
        }
        .frame(height: 10)
        .accessibilityHidden(true)
    }
}

/// The volume as a large figure.
struct VolumeFigure: View {
    let glance: BoardGlance
    var stale = false
    var size: CGFloat = 24
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        let colors = GlanceInk(scheme), here = glance.isHere && !stale
        Text(here ? "\(glance.volume)" : "–")
            .font(GlanceFont.title(size))
            .foregroundStyle(glance.link == .on && here ? colors.ink : colors.dim)
            .contentTransition(.numericText(value: Double(glance.volume)))
            .lineLimit(1)
            .fixedSize()
            .accessibilityHidden(true)
    }
}

/// "VOL", the ticks and the figure, side by side, as round the app's wheel.
struct VolumeLine: View {
    let glance: BoardGlance
    var stale = false
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        HStack(spacing: 10) {
            Text("VOL")
                .font(GlanceFont.title(9))
                .tracking(1.2)
                .foregroundStyle(GlanceInk(scheme).dim)
                .fixedSize()
                .accessibilityHidden(true)
            VolumeTicks(glance: glance, stale: stale)
            VolumeFigure(glance: glance, stale: stale)
                // As wide as "100", so that the ticks stay where they are.
                .frame(minWidth: 46, alignment: .trailing)
        }
    }
}

// MARK: - The power

/// The power that the board draws, in a ring of the app's ticks, lit as far as the most that it may
/// draw. Small enough for the narrowest Dynamic Island (28 pt, as on iPhone Duo). It has the wheel's gap
/// at its foot, for the unit.
struct PowerRing: View {
    let glance: BoardGlance
    var stale = false
    @Environment(\.colorScheme) private var scheme
    static let size: CGFloat = 27
    private static let count = 21
    private static let sweep = 0.8

    var body: some View {
        let colors = GlanceInk(scheme)
        let on = glance.link == .on && !stale
        let lit = on ? Self.lit(glance) : 0
        ZStack {
            ForEach(0..<Self.count, id: \.self) { i in
                Capsule()
                    .fill(i < lit ? colors.ink : colors.tickIdle)
                    .frame(width: 1.5, height: i < lit ? 4 : 3)
                    // Their outer ends line up, as the feet of the app's do.
                    .frame(height: Self.size, alignment: .top)
                    .rotationEffect(.degrees(360 * Self.sweep * (Double(i) / Double(Self.count - 1) - 0.5)))
            }
            if on {
                Text(glance.watts.map(String.init) ?? "–")
                    .font(GlanceFont.small((glance.watts ?? 0) > 99 ? 8.5 : 11.5, strong: true))
                    .foregroundStyle(colors.ink)
                    .contentTransition(.numericText(value: Double(glance.watts ?? 0)))
                Text("W")
                    .font(GlanceFont.small(7, strong: true))
                    .foregroundStyle(colors.muted)
                    .frame(height: Self.size, alignment: .bottom)
            } else {
                let away = !glance.isHere || stale
                Image(systemName: away ? "antenna.radiowaves.left.and.right.slash" : "power")
                    .font(.system(size: away ? 9 : 10.5, weight: .bold))
                    .foregroundStyle(colors.muted)
            }
        }
        .frame(width: Self.size, height: Self.size)
        .accessibilityElement()
        .accessibilityLabel(glance.spoken(stale: stale))
    }

    private static func lit(_ glance: BoardGlance) -> Int {
        guard let watts = glance.watts, watts > 0, let most = glance.mostWatts, most > 0 else { return 0 }
        return min(count, max(1, Int((Double(watts) / Double(most) * Double(count)).rounded())))
    }
}

// MARK: - The power button

/// Turns the board on and off: solid while it's on, and a ring while it's off, like the app's. iOS shows
/// the change as soon as it's pressed. Not there while the board isn't, nor on battery.
struct PowerSwitch: View {
    let glance: BoardGlance
    var stale = false
    var size: CGFloat = 44

    var body: some View {
        if glance.hasSwitch == true, glance.isHere, !stale {
            Toggle(isOn: glance.link == .on, intent: BoardPower(on: glance.link != .on)) { Text("Board power") }
                .toggleStyle(PowerStyle(size: size))
        }
    }
}

struct PowerStyle: ToggleStyle {
    let size: CGFloat
    @Environment(\.colorScheme) private var scheme

    func makeBody(configuration: Configuration) -> some View {
        let colors = GlanceInk(scheme), on = configuration.isOn
        Image(systemName: "power")
            .font(.system(size: size * 0.41, weight: .semibold))
            .foregroundStyle(on ? colors.paper : colors.ink)
            .frame(width: size, height: size)
            .background(Circle().fill(on ? colors.ink : colors.ink.opacity(0.12)))
            .overlay(Circle().strokeBorder(colors.ink.opacity(on ? 0 : 0.7), lineWidth: 1.5))
            .contentShape(.circle)
    }
}

// MARK: - The connection and the modes

/// The board's name, and whether it's connected.
struct BoardTitle: View {
    let glance: BoardGlance
    var stale = false
    var size: CGFloat = 15
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        let colors = GlanceInk(scheme), on = glance.link == .on && !stale
        VStack(alignment: .leading, spacing: 5) {
            Text(glance.name)
                .font(GlanceFont.title(size))
                .tracking(1)
                .foregroundStyle(colors.ink)
            HStack(spacing: 6) {
                // The app's status dot: filled while connected, and a ring otherwise.
                Circle()
                    .fill(on ? colors.ink : .clear)
                    .overlay(Circle().strokeBorder(on ? .clear : colors.dim, lineWidth: 1))
                    .frame(width: 6, height: 6)
                Text(glance.words(stale: stale))
                    .font(GlanceFont.small(13.5))
                    .foregroundStyle(colors.muted)
            }
        }
        .lineLimit(1)
        .minimumScaleFactor(0.75)
        // It speaks for everything but the power button.
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(glance.spoken(stale: stale))
    }
}

/// The board's modes, side by side.
struct ModeChips: View {
    let glance: BoardGlance
    var stale = false
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        let colors = GlanceInk(scheme), here = glance.isHere && !stale
        // If they don't all fit, the symbols go before the words do.
        ViewThatFits(in: .horizontal) {
            row(colors)
            row(colors, symbols: false)
            row(colors, words: false)
        }
        .opacity(!here ? 0.45 : glance.link == .standby ? 0.7 : 1)
        .accessibilityHidden(true)
    }

    private func row(_ colors: GlanceInk, symbols: Bool = true, words: Bool = true) -> some View {
        HStack(spacing: 6) {
            ForEach(glance.modes, id: \.self) { mode in
                HStack(spacing: 5) {
                    if symbols { Image(systemName: mode.symbol).font(.system(size: 10, weight: .semibold)) }
                    if words { Text(mode.name).font(GlanceFont.small(12.5, strong: true)) }
                }
                .foregroundStyle(colors.ink)
                .lineLimit(1)
                .fixedSize()
                .padding(.horizontal, 10)
                .frame(height: 24)
                .background(Capsule().fill(colors.ink.opacity(0.12)))
            }
        }
    }
}

// MARK: - The lock screen

struct LockScreenGlance: View {
    let glance: BoardGlance
    var stale = false

    var body: some View {
        HStack(spacing: 14) {
            TurningBoard(glance: glance, stale: stale)
                .frame(width: 104, height: 104)
            VStack(alignment: .leading, spacing: 0) {
                HStack(spacing: 8) {
                    BoardTitle(glance: glance, stale: stale)
                    Spacer(minLength: 0)
                    PowerSwitch(glance: glance, stale: stale)
                }
                .frame(height: 44)
                Spacer(minLength: 4)
                VolumeLine(glance: glance, stale: stale)
                Spacer(minLength: 4)
                ModeChips(glance: glance, stale: stale)
            }
            .frame(height: 108)
        }
        .padding(.leading, 10)
        .padding(.trailing, 16)
        .padding(.vertical, 12)
    }
}
