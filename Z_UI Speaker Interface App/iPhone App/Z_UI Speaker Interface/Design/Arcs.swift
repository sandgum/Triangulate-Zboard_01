//
//  Arcs.swift
//  Z_UI Speaker Interface
//
//  The rings around the click wheel: arcs, their touch area, and lettering set along them.
//  Angles are in degrees, clockwise from three o'clock as on screen:
//  -90 is twelve o'clock, 90 is six o'clock.
//

import SwiftUI
import UIKit

/// An arc around the middle of its frame. Both ends animate.
nonisolated struct ArcShape: Shape {
    var radius: CGFloat
    var start: Double
    var end: Double

    var animatableData: AnimatablePair<Double, Double> {
        get { AnimatablePair(start, end) }
        set { start = newValue.first; end = newValue.second }
    }

    nonisolated func path(in rect: CGRect) -> Path {
        var p = Path()
        p.addArc(center: CGPoint(x: rect.midX, y: rect.midY), radius: radius,
                 startAngle: .degrees(min(start, end)), endAngle: .degrees(max(start, end)),
                 clockwise: false)
        return p
    }
}

/// A slice of a ring, for touch areas.
nonisolated struct AnnularSector: Shape {
    var inner: CGFloat
    var outer: CGFloat
    var start: Double
    var end: Double

    nonisolated func path(in rect: CGRect) -> Path {
        let c = CGPoint(x: rect.midX, y: rect.midY)
        var p = Path()
        p.addArc(center: c, radius: outer, startAngle: .degrees(start), endAngle: .degrees(end), clockwise: false)
        p.addArc(center: c, radius: inner, startAngle: .degrees(end), endAngle: .degrees(start), clockwise: true)
        p.closeSubpath()
        return p
    }
}

/// Monospaced lettering set along a circle around the middle of its frame, upright either way:
/// `.top` reads clockwise with letters standing outward (for the top of a ring),
/// `.bottom` reads anticlockwise with letters standing toward the middle (for the bottom).
/// Each letter is its own Text, so a changing digit rolls in place.
struct ArcLabel: View {
    enum Side { case top, bottom }
    enum Anchor { case start, center, end }

    let text: String
    var size: CGFloat = 10
    var weight: Font.Weight = .regular
    var tracking: CGFloat = 1
    let radius: CGFloat
    /// Where the label sits, in degrees; `anchor` says which part of the label is there.
    let angle: Double
    var anchor: Anchor = .center
    var side: Side = .top
    var color: Color = Z.dim

    var body: some View {
        let chars = Array(text)
        let step = Double(Self.advance(size: size, weight: weight) + tracking) / Double(radius) * 180 / .pi
        let total = step * Double(chars.count)
        let dir: Double = side == .top ? 1 : -1
        let first: Double = switch anchor {
        case .start: angle
        case .center: angle - dir * total / 2
        case .end: angle - dir * total
        }
        GeometryReader { geo in
            let cx = geo.size.width / 2
            let cy = geo.size.height / 2
            ForEach(chars.indices, id: \.self) { i in
                let a = first + dir * (Double(i) + 0.5) * step
                let r = a * .pi / 180
                Text(String(chars[i]))
                    .font(ZFont.mono(size, weight))
                    .foregroundStyle(color)
                    .contentTransition(.numericText())
                    .fixedSize()
                    .rotationEffect(.degrees(side == .top ? a + 90 : a - 90))
                    .position(x: cx + radius * cos(r), y: cy + radius * sin(r))
            }
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    /// Advance of one character of the system monospaced font, which `ZFont.mono` uses.
    static func advance(size: CGFloat, weight: Font.Weight) -> CGFloat {
        let known = Known(size: size, weight: weight)
        if let width = advances[known] { return width }
        let w: UIFont.Weight = switch weight {
        case .medium: .medium
        case .semibold: .semibold
        case .bold, .heavy, .black: .bold
        default: .regular
        }
        let font = UIFont.monospacedSystemFont(ofSize: size, weight: w)
        let width = ("0" as NSString).size(withAttributes: [.font: font]).width
        advances[known] = width
        return width
    }

    private struct Known: Hashable {
        var size: CGFloat
        var weight: Font.Weight
    }
    /// Measured once: the wheel asks every frame of a pull.
    private static var advances: [Known: CGFloat] = [:]

    /// How many degrees a label of `count` characters spans.
    static func span(count: Int, size: CGFloat, weight: Font.Weight = .regular, tracking: CGFloat = 1,
                     radius: CGFloat) -> Double {
        Double(count) * Double(advance(size: size, weight: weight) + tracking) / Double(radius) * 180 / .pi
    }
}
