//
//  Glyphs.swift
//  Z_UI Speaker Interface
//
//  The design's outline icons, drawn from their 24 × 24 paths.
//

import SwiftUI

nonisolated enum Glyph: Sendable {
    case back, forward, left, right, pause, play, volume
}

nonisolated struct GlyphShape: Shape {
    var glyph: Glyph

    nonisolated func path(in rect: CGRect) -> Path {
        var p = Path()
        switch glyph {
        case .back:
            p.addLines([CGPoint(x: 19, y: 20), CGPoint(x: 9, y: 12), CGPoint(x: 19, y: 4)])
            p.closeSubpath()
            p.move(to: CGPoint(x: 5, y: 19))
            p.addLine(to: CGPoint(x: 5, y: 5))
        case .forward:
            p.addLines([CGPoint(x: 5, y: 4), CGPoint(x: 15, y: 12), CGPoint(x: 5, y: 20)])
            p.closeSubpath()
            p.move(to: CGPoint(x: 19, y: 5))
            p.addLine(to: CGPoint(x: 19, y: 19))
        case .left:
            p.addLines([CGPoint(x: 15, y: 4), CGPoint(x: 7, y: 12), CGPoint(x: 15, y: 20)])
        case .right:
            p.addLines([CGPoint(x: 9, y: 4), CGPoint(x: 17, y: 12), CGPoint(x: 9, y: 20)])
        case .pause:
            p.addRect(CGRect(x: 6, y: 4, width: 4, height: 16))
            p.addRect(CGRect(x: 14, y: 4, width: 4, height: 16))
        case .play:
            p.addLines([CGPoint(x: 6, y: 4), CGPoint(x: 20, y: 12), CGPoint(x: 6, y: 20)])
            p.closeSubpath()
        case .volume:
            p.addLines([CGPoint(x: 11, y: 5), CGPoint(x: 6, y: 9), CGPoint(x: 2, y: 9),
                        CGPoint(x: 2, y: 15), CGPoint(x: 6, y: 15), CGPoint(x: 11, y: 19)])
            p.closeSubpath()
            p.move(to: CGPoint(x: 15.54, y: 8.46))
            p.addArc(center: CGPoint(x: 12, y: 12), radius: 5,
                     startAngle: .degrees(-45), endAngle: .degrees(45), clockwise: false)
        }
        return p.applying(fitTransform(width: 24, height: 24, in: rect))
    }
}

/// The Triangulate mark, traced from "Triangulate triangle.svg" (its 1000 × 1000 artboard
/// cropped to the drawing). Fill it with `FillStyle(eoFill: true)` so the middle stays open.
nonisolated struct TriangulateLogo: Shape {
    static let aspect: CGFloat = 890.81 / 630.44

    nonisolated func path(in rect: CGRect) -> Path {
        var p = Path()
        // Outer edge of the triangle
        p.move(to: CGPoint(x: 845.61, y: 630.43))
        p.addLine(to: CGPoint(x: 45.09, y: 630.43))
        p.addCurve(to: CGPoint(x: 7.28, y: 607.34), control1: CGPoint(x: 29.15, y: 630.43), control2: CGPoint(x: 14.56, y: 621.51))
        p.addCurve(to: CGPoint(x: 10.56, y: 563.16), control1: CGPoint(x: 0, y: 593.16), control2: CGPoint(x: 1.27, y: 576.1))
        p.addLine(to: CGPoint(x: 401.93, y: 17.72))
        p.addCurve(to: CGPoint(x: 436.01, y: 0), control1: CGPoint(x: 409.82, y: 6.72), control2: CGPoint(x: 422.48, y: 0.14))
        p.addCurve(to: CGPoint(x: 436.46, y: 0), control1: CGPoint(x: 436.16, y: 0), control2: CGPoint(x: 436.31, y: 0))
        p.addCurve(to: CGPoint(x: 470.46, y: 17), control1: CGPoint(x: 449.83, y: 0), control2: CGPoint(x: 462.43, y: 6.29))
        p.addLine(to: CGPoint(x: 879.6, y: 562.43))
        p.addCurve(to: CGPoint(x: 883.62, y: 606.94), control1: CGPoint(x: 889.26, y: 575.31), control2: CGPoint(x: 890.81, y: 592.54))
        p.addCurve(to: CGPoint(x: 845.61, y: 630.44), control1: CGPoint(x: 876.42, y: 621.34), control2: CGPoint(x: 861.7, y: 630.44))
        p.closeSubpath()
        // Inner edge
        p.move(to: CGPoint(x: 127.9, y: 545.43))
        p.addLine(to: CGPoint(x: 760.6, y: 545.43))
        p.addLine(to: CGPoint(x: 437.23, y: 114.34))
        p.addLine(to: CGPoint(x: 127.9, y: 545.43))
        p.closeSubpath()
        // The stroke inside
        p.move(to: CGPoint(x: 624.55, y: 511.95))
        p.addCurve(to: CGPoint(x: 597.45, y: 498.18), control1: CGPoint(x: 614.21, y: 511.95), control2: CGPoint(x: 604.01, y: 507.18))
        p.addLine(to: CGPoint(x: 418.27, y: 252.44))
        p.addCurve(to: CGPoint(x: 425.6, y: 205.64), control1: CGPoint(x: 407.37, y: 237.49), control2: CGPoint(x: 410.65, y: 216.53))
        p.addCurve(to: CGPoint(x: 472.4, y: 212.97), control1: CGPoint(x: 440.55, y: 194.74), control2: CGPoint(x: 461.51, y: 198.02))
        p.addLine(to: CGPoint(x: 651.58, y: 458.71))
        p.addCurve(to: CGPoint(x: 644.25, y: 505.51), control1: CGPoint(x: 662.48, y: 473.66), control2: CGPoint(x: 659.2, y: 494.62))
        p.addCurve(to: CGPoint(x: 624.54, y: 511.94), control1: CGPoint(x: 638.3, y: 509.85), control2: CGPoint(x: 631.39, y: 511.94))
        p.closeSubpath()
        return p.applying(fitTransform(width: 890.81, height: 630.44, in: rect))
    }
}

nonisolated func fitTransform(width: CGFloat, height: CGFloat, in rect: CGRect) -> CGAffineTransform {
    let s = min(rect.width / width, rect.height / height)
    return CGAffineTransform(translationX: rect.midX - width * s / 2, y: rect.midY - height * s / 2)
        .scaledBy(x: s, y: s)
}

extension View {
    /// Strokes a glyph the way the design does: 1.75 units in a 24-unit box.
    func glyphStroke(_ size: CGFloat) -> StrokeStyle {
        StrokeStyle(lineWidth: 1.75 * size / 24, lineCap: .round, lineJoin: .round)
    }
}
