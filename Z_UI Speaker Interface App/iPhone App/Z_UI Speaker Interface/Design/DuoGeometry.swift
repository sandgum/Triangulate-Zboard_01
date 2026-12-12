//
//  DuoGeometry.swift
//  Z_UI Speaker Interface
//
//  iPhone Duo: where everything goes on its two displays. Only the Duo uses these layouts;
//  every other iPhone keeps ZboardRootView's own.
//
//  The front display is 466 × 678 points, its hinge-side corners nearly square (8) and its
//  outer ones round (59). The inner one is 669 × 951, every corner 55, and folds across its
//  long side, so each half is about the front display's size. On both, the card runs to the
//  screen's edges in light mode as in dark and takes 60% of the screen's length; the wheel is
//  as big as fits in the strip the card leaves. Part folded, it fills the half the card
//  isn't on.
//

import SwiftUI
import UIKit

enum Duo {
    enum Screen { case front, inner }

    struct Posture: Equatable {
        var screen: Screen
        var landscape: Bool
        /// The inner display, part folded: the card on one half, the wheel on the other, and no
        /// pulling the card bigger.
        var half = false
        /// The front display in landscape: the camera's corner is the top left (else the bottom
        /// right).
        var cameraTopLeft = true
        /// Part folded: the fold, in screen points.
        var fold: CGRect?
    }

    static let frontSize = CGSize(width: 466, height: 678)
    static let innerSize = CGSize(width: 669, height: 951)

    /// Which of the Duo's displays a screen of `size` is, and whether it's turned; nil on any
    /// other iPhone.
    static func display(_ size: CGSize) -> (screen: Screen, landscape: Bool)? {
        guard UIDevice.current.userInterfaceIdiom == .phone else { return nil }
        func near(_ a: CGSize, _ b: CGSize) -> Bool {
            abs(a.width - b.width) < 1.5 && abs(a.height - b.height) < 1.5
        }
        for (screen, s) in [(Screen.front, frontSize), (Screen.inner, innerSize)] {
            if near(size, s) { return (screen, false) }
            if near(size, CGSize(width: s.height, height: s.width)) { return (screen, true) }
        }
        return nil
    }

    /// The posture for a screen of `size`: `partlyOpen` from the hinge, `fold` from the
    /// system's division region, `corners` as read from the display.
    static func posture(size: CGSize, partlyOpen: Bool, fold: CGRect?, corners: DisplayCorners?) -> Posture? {
        guard let shown = display(size) else { return nil }
        var p = Posture(screen: shown.screen, landscape: shown.landscape)
        if shown.screen == .inner, partlyOpen {
            p.half = true
            p.fold = fold ?? middleFold(size)
        }
        // The camera's end of the front display has the round corners.
        if shown.screen == .front, shown.landscape, let c = corners, !c.isSquare {
            p.cameraTopLeft = c.topLeft >= c.bottomLeft
        }
        return p
    }

    /// The fold, when the system hasn't said: across the middle of the long side.
    static func middleFold(_ size: CGSize) -> CGRect {
        size.width > size.height
            ? CGRect(x: size.width / 2 - 12, y: 0, width: 24, height: size.height)
            : CGRect(x: 0, y: size.height / 2 - 12, width: size.width, height: 24)
    }

    /// The display's corners: as read, or, until they are, the Duo's own.
    static func corners(_ p: Posture, read: DisplayCorners?) -> DisplayCorners {
        if let read, !read.isSquare { return read }
        switch p.screen {
        case .inner:
            return DisplayCorners(topLeft: 55, topRight: 55, bottomLeft: 55, bottomRight: 55)
        case .front:
            let hinge: CGFloat = 8, outer: CGFloat = 59
            if !p.landscape {
                return DisplayCorners(topLeft: hinge, topRight: outer, bottomLeft: hinge, bottomRight: outer)
            }
            return p.cameraTopLeft
                ? DisplayCorners(topLeft: outer, topRight: outer, bottomLeft: hinge, bottomRight: hinge)
                : DisplayCorners(topLeft: hinge, topRight: hinge, bottomLeft: outer, bottomRight: outer)
        }
    }

    /// What the system shows over the display, which no text may run under: the front camera,
    /// and the status bar's capsule. Measured from the Duo simulator, in screen points.
    static func obstacles(_ p: Posture, size: CGSize) -> [CGRect] {
        let W = size.width, H = size.height
        switch (p.screen, p.landscape) {
        case (.front, false):
            // The status capsule runs down the top right, round the camera.
            return [CGRect(x: W - 70, y: 22, width: 50, height: 134)]
        case (.front, true):
            // No status bar in landscape: just the camera.
            return [p.cameraTopLeft ? CGRect(x: 26, y: 22, width: 42, height: 42)
                                    : CGRect(x: W - 68, y: H - 64, width: 42, height: 42)]
        case (.inner, false):
            return [CGRect(x: W - 131, y: 44, width: 91, height: 46)]
        case (.inner, true):
            return [CGRect(x: W - 76, y: 22, width: 56, height: 78)]
        }
    }

    // MARK: The wheel

    /// How much of the screen's length the resting card takes. The wheel has the rest.
    static let cardShare: CGFloat = 0.6
    /// The resting card's length along a screen side `length` long.
    static func restCard(_ length: CGFloat) -> CGFloat { (length * cardShare).rounded() }
    /// The front display's resting wheel, in portrait: as big as fits in the strip the card
    /// leaves, 6 points over its arc and 10 under it. (Each screen's own is `strip`'s.)
    static let diameter = fitting(height: frontSize.height - restCard(frontSize.height) - 16)
    /// The biggest wheel, labels and all, inside `width` × `height`.
    static func fitting(width: CGFloat = .infinity, height: CGFloat) -> CGFloat {
        // Its frame: 8 strokes wider than the wheel, 22 taller for the labels over its arc.
        min(width * 316 / (316 + 8), ClickWheel.diameter(fittingHeight: height))
    }
    /// The resting wheel's keys and strokes, against a 316-point wheel's.
    static var restDetail: CGFloat { diameter / 316 }
    /// The sunk wheel's keys and strokes: a big iPhone's. The wheel itself grows far more.
    static let sunkDetail: CGFloat = 1.1

    /// The view bar along an edge whose corners are `a` and `b`, as ZboardRootView sets it on
    /// an iPhone: as tall as it can be while 8 points or more from the edge, each end
    /// concentric with the display's corner beside it.
    static func bar(_ a: CGFloat, _ b: CGFloat) -> (inset: CGFloat, height: CGFloat, first: CGFloat, last: CGFloat) {
        let r = max(a, b)
        let inset = max(8, r - 34)
        let height = 2 * (r - inset)
        func end(_ c: CGFloat) -> CGFloat { min(height / 2, max(12, c - inset)) }
        return (inset, height, end(a), end(b))
    }

    /// The pulled-down wheel, the same on every display: sunk until only a cap of it shows, as
    /// tall as the view bar with a row of keys over it, and so big round that the front
    /// display's view bar fits inside its rim. Its arc is shortened to fit across the front
    /// display. `radius` and `cap` in points; `span` in degrees.
    static let sunk: (radius: CGFloat, cap: CGFloat, span: Double) = {
        let W = frontSize.width
        let b = bar(8, 59)
        let top = b.inset + b.height                // the bar's top, up from the screen's edge
        let s = sunkDetail
        let cap = top + 6 + 37 * s
        let rim = 6 * s + 6
        // Each end's farthest point from the wheel's centre is on the arc of its top corner.
        let ends = [(x: b.inset + b.first, up: top - b.first, r: b.first),
                    (x: W - b.inset - b.last, up: top - b.last, r: b.last)]
        func fits(_ radius: CGFloat) -> Bool {
            ends.allSatisfy { hypot($0.x - W / 2, radius - cap + $0.up) + $0.r + rim <= radius }
        }
        var lo = cap, hi: CGFloat = 5000
        for _ in 0..<40 {
            let mid = (lo + hi) / 2
            if fits(mid) { hi = mid } else { lo = mid }
        }
        let span = 2 * asin(Double((W / 2 - 12) / (hi + 14 * s))) * 180 / .pi
        return (hi, cap, span)
    }()

    /// The sunk wheel's previous, next and play keys, from the middle of the edge it sinks
    /// into: x along the edge, y up from it. Play at the top of the cap; the side keys 85
    /// points either side of it, in from the rim.
    static let sunkKeys: [CGPoint] = {
        let s = sunkDetail, r = sunk.radius
        let k = r - 20 * s
        let a = asin(85 / k)
        let below = r - sunk.cap                    // the wheel's centre, under the edge
        let side = CGPoint(x: k * sin(a), y: k * cos(a) - below)
        return [CGPoint(x: -side.x, y: side.y), side, CGPoint(x: 0, y: sunk.cap - 26 * s)]
    }()

    // MARK: Layout

    struct Layout {
        var card: CGRect
        var radii: RectangleCornerRadii
        /// The card's content: in far enough from each corner to stay concentric with it, and
        /// below whatever the system shows over the card's top.
        var content = EdgeInsets()
        /// Clear of what the system shows over the card's side: a list card's whole content, but
        /// only the Now Playing card's top line (its title is lower down).
        var aside = EdgeInsets()
        /// Which way the card is pulled to grow it; nil where it isn't.
        var pull: Axis?
        /// How far the card's free edge moves, pulled all the way.
        var travel: CGFloat = 0
        var wheel: Wheel
        var band: Band?
        var bar: Bar?
        /// The card spans the screen: cards slide off its edges (else they're clipped to it).
        var bleeds: Bool
    }

    struct Wheel {
        var centre: CGPoint
        var diameter: CGFloat
        var detail: CGFloat
        /// Degrees clockwise.
        var turn: Double = 0
        var span: Double = 100
        /// Previous, next and play, on the screen.
        var keys: [CGPoint]
        var labelsInward: Bool
        /// Its size at rest, which its lettering is set for.
        var rest: CGFloat = Duo.diameter
        var scale: CGFloat = 1
        var opacity: Double = 1
        var live = true
    }

    struct Band {
        var frame: CGRect
        var shape: ClickWheel.Band
        var opacity: Double
        var offset: CGFloat
        var live: Bool
    }

    struct Bar {
        var frame: CGRect
        var vertical: Bool
        var thickness: CGFloat
        var length: CGFloat
        /// The end radii: the left (or top) end's, and the right (or bottom) end's.
        var first: CGFloat
        var last: CGFloat
    }

    /// Everything's place for posture `p`, pulled `expansion` of the way (0 at rest, 1 pulled;
    /// a little past either end while held).
    static func layout(_ p: Posture, size: CGSize, corners c: DisplayCorners, expansion: CGFloat) -> Layout {
        let W = size.width, H = size.height
        let e = p.half ? 0 : expansion
        let s1 = sunkDetail
        // The resting wheel, as big as fits in the strip the card leaves, `width` × `height`:
        // 10 points clear of its sides, 6 over its arc and 10 under it.
        func strip(width: CGFloat, height: CGFloat) -> (d: CGFloat, s: CGFloat, lift: CGFloat) {
            let d = fitting(width: width - 20, height: height - 16)
            // `lift`: the circle, under the middle of its frame.
            return (d, d / 316, 11 * d / 316)
        }
        func mix(_ a: CGFloat, _ b: CGFloat) -> CGFloat { a + (b - a) * e }
        func mixPoints(_ a: [CGPoint], _ b: [CGPoint]) -> [CGPoint] {
            zip(a, b).map { CGPoint(x: mix($0.x, $1.x), y: mix($0.y, $1.y)) }
        }
        // The resting keys, out from the centre of a wheel `d` across.
        func restKeys(_ o: CGPoint, _ d: CGFloat) -> [CGPoint] {
            let k = d / 2 - 48 * d / 316
            return [CGPoint(x: o.x - k, y: o.y), CGPoint(x: o.x + k, y: o.y), CGPoint(x: o.x, y: o.y + k)]
        }
        let r = Z.cardRadius
        var out: Layout

        if p.half {
            // The wheel fills the other half: 10 points clear of the fold and the edges (6 over
            // its arc, as at rest).
            let fold = p.fold ?? middleFold(size)
            if p.landscape {
                let d = fitting(width: W - fold.maxX - 20, height: H - 16)
                let o = CGPoint(x: (fold.maxX + W) / 2, y: H / 2 + 11 * d / 316)
                out = Layout(card: CGRect(x: 0, y: 0, width: fold.minX, height: H),
                             radii: RectangleCornerRadii(topLeading: c.topLeft, bottomLeading: c.bottomLeft,
                                                         bottomTrailing: r, topTrailing: r),
                             wheel: Wheel(centre: o, diameter: d, detail: d / 316, keys: restKeys(o, d),
                                          labelsInward: false, rest: d),
                             bleeds: false)
            } else {
                let d = fitting(width: W - 20, height: H - fold.maxY - 16)
                let o = CGPoint(x: W / 2, y: (fold.maxY + 6 + H - 10) / 2 + 11 * d / 316)
                out = Layout(card: CGRect(x: 0, y: 0, width: W, height: fold.minY),
                             radii: RectangleCornerRadii(topLeading: c.topLeft, bottomLeading: r,
                                                         bottomTrailing: r, topTrailing: c.topRight),
                             wheel: Wheel(centre: o, diameter: d, detail: d / 316, keys: restKeys(o, d),
                                          labelsInward: false, rest: d),
                             bleeds: true)
            }
        } else if !p.landscape {
            // Portrait: the wheel under the card, in the middle of the strip it leaves. Pulled,
            // it sinks into the bottom edge.
            let rest = restCard(H)
            let (d0, s0, lift) = strip(width: W, height: H - rest)
            let pulled = H - sunk.cap - 22 * s1 - 6
            let o0 = CGPoint(x: W / 2, y: (rest + H) / 2 + lift)
            let o1 = CGPoint(x: W / 2, y: H - sunk.cap + sunk.radius)
            let keys = sunkKeys.map { CGPoint(x: W / 2 + $0.x, y: H - $0.y) }
            let b = bar(c.bottomLeft, c.bottomRight)
            // On the inner display, the front display's length, so it sits inside the same wheel.
            let longest = frontSize.width - 2 * bar(8, 59).inset
            let length = min(W - 2 * b.inset, longest)
            let capped = length < W - 2 * b.inset
            out = Layout(card: CGRect(x: 0, y: 0, width: W, height: mix(rest, pulled)),
                         radii: RectangleCornerRadii(topLeading: c.topLeft, bottomLeading: r,
                                                     bottomTrailing: r, topTrailing: c.topRight),
                         pull: .vertical, travel: pulled - rest,
                         wheel: Wheel(centre: CGPoint(x: o0.x, y: mix(o0.y, o1.y)),
                                      diameter: mix(d0, 2 * sunk.radius), detail: mix(s0, s1),
                                      span: 100 + (sunk.span - 100) * Double(e),
                                      keys: mixPoints(restKeys(o0, d0), keys), labelsInward: false, rest: d0),
                         bar: Bar(frame: CGRect(x: (W - length) / 2, y: H - b.inset - b.height,
                                                width: length, height: b.height),
                                  vertical: false, thickness: b.height, length: length,
                                  first: capped ? b.height / 2 : b.first, last: capped ? b.height / 2 : b.last),
                         bleeds: true)
        } else if p.screen == .front {
            // Front, landscape: the wheel beside the card, on the right. Pulled, it turns a
            // quarter and sinks into the right edge, the portrait wheel on its side.
            let rest = restCard(W)
            let (d0, s0, lift) = strip(width: W - rest, height: H)
            let pulled = W - sunk.cap - 22 * s1 - 6
            let o0 = CGPoint(x: (rest + W) / 2, y: H / 2 + lift)
            let o1 = CGPoint(x: W - sunk.cap + sunk.radius, y: H / 2)
            let keys = sunkKeys.map { CGPoint(x: W - $0.y, y: H / 2 - $0.x) }
            let b = bar(c.topRight, c.bottomRight)
            let top = b.inset
            // With the camera at the bottom right, the bar stops above it, round-ended.
            let camera = obstacles(p, size: size).first ?? .zero
            let bottom = p.cameraTopLeft ? H - b.inset : camera.minY - 6
            out = Layout(card: CGRect(x: 0, y: 0, width: mix(rest, pulled), height: H),
                         radii: RectangleCornerRadii(topLeading: c.topLeft, bottomLeading: c.bottomLeft,
                                                     bottomTrailing: r, topTrailing: r),
                         pull: .horizontal, travel: pulled - rest,
                         wheel: Wheel(centre: CGPoint(x: mix(o0.x, o1.x), y: mix(o0.y, o1.y)),
                                      diameter: mix(d0, 2 * sunk.radius), detail: mix(s0, s1),
                                      turn: -90 * Double(e), span: 100 + (sunk.span - 100) * Double(e),
                                      // Turning with the wheel on their way, so none cross.
                                      keys: mixPoints(restKeys(o0, d0).map { rotate($0, about: o0, by: -90 * Double(e)) }, keys),
                                      labelsInward: true, rest: d0),
                         bar: Bar(frame: CGRect(x: W - b.inset - b.height, y: top, width: b.height, height: bottom - top),
                                  vertical: true, thickness: b.height, length: bottom - top,
                                  first: b.first, last: p.cameraTopLeft ? b.last : b.height / 2),
                         bleeds: false)
        } else {
            // Inner, landscape: the wheel beside the card. Pulled, it flattens into a band down
            // the right edge: the arc a straight line beside it, the keys one above another
            // under the view bar.
            let body: CGFloat = 72
            let line = W - body - 14 * s1
            let rest = restCard(W)
            let (d0, s0, lift) = strip(width: W - rest, height: H)
            let pulled = line - 22 * s1 - 6
            let o0 = CGPoint(x: (rest + W) / 2, y: H / 2 + lift)
            // The round wheel turns a quarter, grows and moves off as the band comes in.
            let k = Double(min(1, max(0, e / 0.65)))
            let o = CGPoint(x: o0.x + 80 * k, y: o0.y)
            let keys = restKeys(o, d0).map { rotate($0, about: o, by: -90 * k) }
            let status = obstacles(p, size: size).first ?? .zero
            let barTop = status.maxY + 12
            let barLength: CGFloat = 4 * 46, barThickness: CGFloat = 52
            let play = (barTop + barLength + H - 55) / 2
            let width = body + 14 * s1 + 12 * s1 + 10
            let shape = ClickWheel.Band(size: CGSize(width: width, height: H), body: body,
                                        top: c.topRight, bottom: c.bottomRight,
                                        lineTop: 40, lineBottom: H - 40,
                                        next: play - 70, play: play, previous: play + 70)
            let t = Double(min(1, max(0, (e - 0.35) / 0.65)))
            let keyX = W - body + 6 * s1 + (body - 6 * s1) / 2
            out = Layout(card: CGRect(x: 0, y: 0, width: mix(rest, pulled), height: H),
                         radii: RectangleCornerRadii(topLeading: c.topLeft, bottomLeading: c.bottomLeft,
                                                     bottomTrailing: r, topTrailing: r),
                         pull: .horizontal, travel: pulled - rest,
                         wheel: Wheel(centre: o, diameter: d0, detail: s0, turn: -90 * k, keys: keys,
                                      labelsInward: true, rest: d0, scale: 1 + 0.35 * k, opacity: 1 - k, live: e < 0.5),
                         band: Band(frame: CGRect(x: W - width, y: 0, width: width, height: H), shape: shape,
                                    opacity: t, offset: (1 - t) * width, live: e >= 0.5),
                         bar: Bar(frame: CGRect(x: keyX - barThickness / 2, y: barTop,
                                                width: barThickness, height: barLength),
                                  vertical: true, thickness: barThickness, length: barLength,
                                  first: barThickness / 2, last: barThickness / 2),
                         bleeds: false)
        }

        let clear = insets(card: out.card, radii: out.radii, obstacles: obstacles(p, size: size))
        out.content = clear.content
        out.aside = clear.aside
        return out
    }

    /// How far in the card's content goes. From each corner, far enough that a row there is
    /// concentric with it (a row's ends are half its height round); then clear of anything the
    /// system shows over the card, by going below it or beside it, whichever costs less room.
    static func insets(card: CGRect, radii: RectangleCornerRadii, obstacles: [CGRect]) -> (content: EdgeInsets, aside: EdgeInsets) {
        func inset(_ corner: CGFloat) -> CGFloat { max(Z.cardInset, corner - Z.rowHeight / 2) }
        var content = EdgeInsets(top: max(inset(radii.topLeading), inset(radii.topTrailing)),
                                 leading: max(inset(radii.topLeading), inset(radii.bottomLeading)),
                                 bottom: max(inset(radii.bottomLeading), inset(radii.bottomTrailing)),
                                 trailing: max(inset(radii.topTrailing), inset(radii.bottomTrailing)))
        var aside = EdgeInsets()
        let margin: CGFloat = 4
        for o in obstacles {
            let local = o.offsetBy(dx: -card.minX, dy: -card.minY)
            guard local.intersects(CGRect(origin: .zero, size: card.size)) else { continue }
            let below = local.maxY + margin - content.top
            let right = local.midX > card.width / 2
            let beside = right ? card.width - local.minX + margin - content.trailing
                               : local.maxX + margin - content.leading
            if below <= beside {
                content.top = max(content.top, local.maxY + margin)
            } else if right {
                aside.trailing = max(aside.trailing, beside)
            } else {
                aside.leading = max(aside.leading, beside)
            }
        }
        return (content, aside)
    }

    private static func rotate(_ p: CGPoint, about o: CGPoint, by degrees: Double) -> CGPoint {
        let a = degrees * .pi / 180
        let x = Double(p.x - o.x), y = Double(p.y - o.y)
        return CGPoint(x: o.x + CGFloat(x * cos(a) - y * sin(a)), y: o.y + CGFloat(x * sin(a) + y * cos(a)))
    }
}

extension EdgeInsets {
    static func + (a: EdgeInsets, b: EdgeInsets) -> EdgeInsets {
        EdgeInsets(top: a.top + b.top, leading: a.leading + b.leading,
                   bottom: a.bottom + b.bottom, trailing: a.trailing + b.trailing)
    }
}

/// Lays its content out again every frame of an animation of `progress`: for layouts that
/// aren't straight lines between their ends, like a wheel that grows as it turns.
struct Morph<Content: View>: View, Animatable {
    var progress: CGFloat
    @ViewBuilder let content: (CGFloat) -> Content

    var animatableData: CGFloat {
        get { progress }
        set { progress = newValue }
    }

    var body: some View { content(progress) }
}

/// Reports whether the hinge is part open, at the start and whenever it moves: nil where
/// there's no hinge.
struct HingeReader: UIViewRepresentable {
    let onChange: (Bool?) -> Void

    func makeUIView(context: Context) -> UIView {
        let view = UIView()
        view.isUserInteractionEnabled = false
        let report = onChange
        view.addInteraction(UIHingeInteraction { _, update in
            report(update.hinge.map { $0.status == .partiallyOpen })
        })
        return view
    }

    func updateUIView(_ view: UIView, context: Context) {}
}

// MARK: Trying the layouts out

/// Stands in for a Duo on another iPhone's simulator, for screenshots: the root view laid
/// out at a Duo display's size, with its corners, camera, status capsule and fold drawn on,
/// scaled to fit (and turned, with -ZDuoRotate, to fit landscape bigger).
///   -ZDuo front|inner|half   -ZDuoLandscape YES   -ZDuoCamera tl|br   -ZDuoRotate YES
struct DuoEmulation {
    var posture: Duo.Posture
    var size: CGSize
    var corners: DisplayCorners

    static var launch: DuoEmulation? {
        guard let which = UserDefaults.standard.string(forKey: "ZDuo") else { return nil }
        let landscape = UserDefaults.standard.bool(forKey: "ZDuoLandscape")
        let screen: Duo.Screen = which == "front" ? .front : .inner
        let base = screen == .front ? Duo.frontSize : Duo.innerSize
        let size = landscape ? CGSize(width: base.height, height: base.width) : base
        var p = Duo.Posture(screen: screen, landscape: landscape)
        p.cameraTopLeft = UserDefaults.standard.string(forKey: "ZDuoCamera") != "br"
        if which == "half" {
            p.half = true
            p.fold = Duo.middleFold(size)
        }
        return DuoEmulation(posture: p, size: size, corners: Duo.corners(p, read: nil))
    }
}

struct DuoEmulator<Content: View>: View {
    let emulation: DuoEmulation
    @ViewBuilder let content: Content

    var body: some View {
        GeometryReader { geo in
            let size = emulation.size
            let turned = UserDefaults.standard.bool(forKey: "ZDuoRotate")
            let shown = turned ? CGSize(width: size.height, height: size.width) : size
            let fit = min(geo.size.width / shown.width, geo.size.height / shown.height)
            let c = emulation.corners
            let display = UnevenRoundedRectangle(topLeadingRadius: c.topLeft, bottomLeadingRadius: c.bottomLeft,
                                                 bottomTrailingRadius: c.bottomRight, topTrailingRadius: c.topRight)
            content
                .frame(width: size.width, height: size.height)
                .overlay { marks }
                .clipShape(display)
                .overlay { display.stroke(Color.gray, lineWidth: 1 / fit) }
                .rotationEffect(.degrees(turned ? 90 : 0))
                .scaleEffect(fit)
                .frame(width: geo.size.width, height: geo.size.height)
        }
        .ignoresSafeArea()
        .background(Color(white: 0.25).ignoresSafeArea())
        // The real display's status bar isn't the stand-in's: its capsule is outlined instead.
        .statusBarHidden(true)
    }

    /// The camera, the status capsule (outlined, to check nothing's under it) and the fold.
    private var marks: some View {
        let p = emulation.posture
        let obstacles = Duo.obstacles(p, size: emulation.size)
        return ZStack(alignment: .topLeading) {
            ForEach(obstacles.indices, id: \.self) { i in
                let o = obstacles[i]
                Capsule()
                    .stroke(Color.red, lineWidth: 1.5)
                    .frame(width: o.width, height: o.height)
                    .offset(x: o.minX, y: o.minY)
            }
            if p.screen == .front {
                let camera = p.landscape ? obstacles[0]
                    : CGRect(x: emulation.size.width - 64, y: 26, width: 42, height: 42)
                Circle()
                    .fill(Color.black)
                    .frame(width: camera.width, height: camera.height)
                    .offset(x: camera.minX, y: camera.minY)
            }
            if let fold = p.fold {
                Rectangle()
                    .fill(Color.red.opacity(0.18))
                    .frame(width: fold.width, height: fold.height)
                    .offset(x: fold.minX, y: fold.minY)
            }
        }
        .frame(width: emulation.size.width, height: emulation.size.height, alignment: .topLeading)
        .allowsHitTesting(false)
    }
}
