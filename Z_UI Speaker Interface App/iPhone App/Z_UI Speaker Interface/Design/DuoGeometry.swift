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
            // From the user's own Duo, where it's higher up than in the simulator.
            return [CGRect(x: W - 131, y: 20, width: 111, height: 56)]
        case (.inner, true):
            return [CGRect(x: W - 76, y: 22, width: 56, height: 78)]
        }
    }

    /// How far down the camera's middle is on the front, for a card's top line to be level with. On the
    /// inner display that's in the card's own corner instead, which is nil, unless the status capsule is
    /// there: then it's level with that.
    static func level(_ p: Posture, size: CGSize) -> CGFloat? {
        guard let o = obstacles(p, size: size).first, o.minY < size.height / 2 else { return nil }
        // Upright, the front's camera is in the capsule's upper end.
        return p.screen == .front ? o.minY + o.width / 2 : p.landscape ? nil : o.midY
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
        // Its ends 20 points in from the screen's sides, for the knob, and a finger on it.
        let span = 2 * asin(Double((W / 2 - 20) / (hi + 14 * s))) * 180 / .pi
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
        /// Clear of what the system shows over the card's side, by its top: only what's beside it.
        var aside = EdgeInsets()
        /// The card's top line of text: level with the camera and beside it.
        var head = EdgeInsets()
        /// Which way the card is pulled to grow it; nil where it isn't.
        var pull: Axis?
        /// How far the card's free edge moves, pulled all the way.
        var travel: CGFloat = 0
        var wheel: Wheel
        var bar: Bar?
        /// How far into the pull the view bar starts to show.
        var barFrom: CGFloat = 0.45
        /// The card spans the screen: cards slide off its edges (else they're clipped to it).
        var bleeds: Bool
    }

    /// The wheel, in the screen's points: a circle, or on its way to being a band.
    struct Wheel {
        /// The screen it's drawn on.
        var screen: CGSize
        var centre: CGPoint
        var diameter: CGFloat
        var detail: CGFloat
        /// Degrees clockwise. Only what's drawn on the wheel turns with it: glass in a turned
        /// view comes out too big.
        var turn: Double = 0
        var span: Double = 100
        /// Previous, next and play, on the screen.
        var keys: [CGPoint]
        /// How far the arc's labels have come in from beyond its ends to over them, 0…1.
        var inward: Double
        /// Its size at rest, which its lettering is set for.
        var rest: CGFloat = Duo.diameter
        /// The band it can flatten into, and how far it has, 0…1.
        var band: Band?
        var flat: CGFloat = 0

        /// Its edge: the circle, stretching as it flattens into the band.
        var outline: (rect: CGRect, radius: CGFloat) {
            let r = diameter / 2
            let circle = CGRect(x: centre.x - r, y: centre.y - r, width: diameter, height: diameter)
            guard let band, flat > 0 else { return (circle, r) }
            func m(_ a: CGFloat, _ b: CGFloat) -> CGFloat { a + (b - a) * flat }
            let past = Band.bleed
            let x = m(circle.minX, screen.width - band.width), y = m(circle.minY, -past)
            let rect = CGRect(x: x, y: y, width: m(circle.maxX, screen.width + past) - x,
                              height: m(circle.maxY, screen.height + past) - y)
            return (rect, max(1, min(rect.width / 2, rect.height / 2, m(r, past * 0.6))))
        }

        /// The volume line's outline, `gap` outside the wheel's edge, and where on it the line
        /// starts and ends (see `WheelTrack`): the arc over the top, sliding round the side to
        /// stand straight beside the band.
        func track(gap: CGFloat) -> WheelTrack {
            let (edge, r) = outline
            var line = WheelTrack(rect: edge.insetBy(dx: -gap, dy: -gap), radius: r + gap,
                                  from: (180 + turn - span / 2) / 360, to: (180 + turn + span / 2) / 360)
            guard let band, flat > 0 else { return line }
            var there = self
            there.flat = 1
            let (end, endRadius) = there.outline
            let straight = WheelTrack(rect: end.insetBy(dx: -gap, dy: -gap), radius: endRadius + gap, from: 0, to: 1)
            let t = Double(flat)
            line.from += (straight.fraction(leftSideAt: band.lineBottom) - line.from) * t
            line.to += (straight.fraction(leftSideAt: band.lineTop) - line.to) * t
            return line
        }
    }

    /// The wheel flattened: a band `width` wide down the screen's right edge. It runs on past the
    /// screen's edges, so the display's corners round it and its rim shows only on the side
    /// facing the card. The volume line stands beside it, from `lineBottom` up to `lineTop`.
    struct Band {
        var width: CGFloat
        var lineTop: CGFloat
        var lineBottom: CGFloat
        static let bleed: CGFloat = 60
    }

    struct Bar {
        var frame: CGRect
        /// Down the screen, the first view at the foot.
        var vertical: Bool
        var thickness: CGFloat
        var length: CGFloat
        /// The end radii: the left (or top) end's, and the right (or bottom) end's.
        var first: CGFloat
        var last: CGFloat
        /// On the band, the pick fills its part of the bar, but for a small gap.
        var fills = false
    }

    /// Everything's place for posture `p`, pulled `expansion` of the way (0 at rest, 1 pulled;
    /// a little past either end while held), and `folded` of the way from open to part folded.
    static func layout(_ p: Posture, size: CGSize, corners c: DisplayCorners, expansion: CGFloat,
                       folded: CGFloat = 0) -> Layout {
        if folded <= 0 { return open(p, size: size, corners: c, expansion: expansion) }
        var half = halfFolded(p, size: size, corners: c)
        let open = open(p, size: size, corners: c, expansion: expansion)
        half.wheel.band = open.wheel.band
        return folded >= 1 ? half : mix(open, half, folded)
    }

    /// Part folded: the card on one half, and the wheel filling the other, 10 points clear of the
    /// fold and the edges (6 over its arc, as at rest).
    private static func halfFolded(_ p: Posture, size: CGSize, corners c: DisplayCorners) -> Layout {
        let W = size.width, H = size.height, r = Z.cardRadius
        let fold = p.fold ?? middleFold(size)
        let card: CGRect, radii: RectangleCornerRadii, d: CGFloat, o: CGPoint
        if p.landscape {
            d = fitting(width: W - fold.maxX - 20, height: H - 16)
            o = CGPoint(x: (fold.maxX + W) / 2, y: H / 2 + 11 * d / 316)
            card = CGRect(x: 0, y: 0, width: fold.minX, height: H)
            radii = RectangleCornerRadii(topLeading: c.topLeft, bottomLeading: c.bottomLeft,
                                         bottomTrailing: r, topTrailing: r)
        } else {
            d = fitting(width: W - 20, height: H - fold.maxY - 16)
            o = CGPoint(x: W / 2, y: (fold.maxY + 6 + H - 10) / 2 + 11 * d / 316)
            card = CGRect(x: 0, y: 0, width: W, height: fold.minY)
            radii = RectangleCornerRadii(topLeading: c.topLeft, bottomLeading: r,
                                         bottomTrailing: r, topTrailing: c.topRight)
        }
        let clear = insets(card: card, radii: radii, obstacles: obstacles(p, size: size), level: level(p, size: size))
        return Layout(card: card, radii: radii, content: clear.content, aside: clear.aside, head: clear.head,
                      wheel: Wheel(screen: size, centre: o, diameter: d, detail: d / 316, keys: restKeys(o, d),
                                   inward: 0, rest: d),
                      bleeds: !p.landscape)
    }

    /// The resting keys, out from the centre of a wheel `d` across.
    private static func restKeys(_ o: CGPoint, _ d: CGFloat) -> [CGPoint] {
        let k = d / 2 - 48 * d / 316
        return [CGPoint(x: o.x - k, y: o.y), CGPoint(x: o.x + k, y: o.y), CGPoint(x: o.x, y: o.y + k)]
    }

    /// The front display, or the inner one opened flat.
    private static func open(_ p: Posture, size: CGSize, corners c: DisplayCorners, expansion e: CGFloat) -> Layout {
        let W = size.width, H = size.height
        let s1 = sunkDetail, r = Z.cardRadius
        // Pulled the wrong way at rest, or springing back past it, the wheel keeps its size and
        // moves with the card's edge. Its growth is so steep that carried on it would shrink the
        // wheel by a quarter.
        let w = max(0, e), back = min(0, e)
        // The resting wheel, as big as fits in the strip the card leaves, `width` × `height`:
        // 10 points clear of its sides, 6 over its arc and 10 under it.
        func strip(width: CGFloat, height: CGFloat) -> (d: CGFloat, s: CGFloat, lift: CGFloat) {
            let d = fitting(width: width - 20, height: height - 16)
            // `lift`: the circle, under the middle of its frame.
            return (d, d / 316, 11 * d / 316)
        }
        func mix(_ a: CGFloat, _ b: CGFloat) -> CGFloat { a + (b - a) * w }
        func mix(_ a: CGPoint, _ b: CGPoint) -> CGPoint { CGPoint(x: mix(a.x, b.x), y: mix(a.y, b.y)) }
        var out: Layout

        if !p.landscape {
            // Portrait: the wheel under the card, in the middle of the strip it leaves. Pulled,
            // it sinks into the bottom edge.
            let rest = restCard(H)
            let (d0, s0, lift) = strip(width: W, height: H - rest)
            let pulled = H - sunk.cap - 22 * s1 - 6
            let travel = pulled - rest
            let o0 = CGPoint(x: W / 2, y: (rest + H) / 2 + lift + back * travel)
            let o1 = CGPoint(x: W / 2, y: H - sunk.cap + sunk.radius)
            let keys = zip(restKeys(o0, d0), sunkKeys).map { mix($0, CGPoint(x: W / 2 + $1.x, y: H - $1.y)) }
            let b = bar(c.bottomLeft, c.bottomRight)
            // On the inner display, the front display's length, so it sits inside the same wheel.
            let longest = frontSize.width - 2 * bar(8, 59).inset
            let length = min(W - 2 * b.inset, longest)
            let capped = length < W - 2 * b.inset
            out = Layout(card: CGRect(x: 0, y: 0, width: W, height: rest + travel * e),
                         radii: RectangleCornerRadii(topLeading: c.topLeft, bottomLeading: r,
                                                     bottomTrailing: r, topTrailing: c.topRight),
                         pull: .vertical, travel: travel,
                         wheel: Wheel(screen: size, centre: mix(o0, o1), diameter: mix(d0, 2 * sunk.radius), detail: mix(s0, s1),
                                      span: 100 + (sunk.span - 100) * Double(w),
                                      keys: keys, inward: Double(min(1, w)), rest: d0),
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
            let travel = pulled - rest
            let o0 = CGPoint(x: (rest + W) / 2 + back * travel, y: H / 2 + lift)
            let o1 = CGPoint(x: W - sunk.cap + sunk.radius, y: H / 2)
            // Turning with the wheel on their way, so none cross.
            let keys = zip(restKeys(o0, d0), sunkKeys).map {
                mix(rotate($0, about: o0, by: -90 * Double(w)), CGPoint(x: W - $1.y, y: H / 2 - $1.x))
            }
            let b = bar(c.topRight, c.bottomRight)
            let top = b.inset
            // With the camera at the bottom right, the bar stops above it, round-ended.
            let camera = obstacles(p, size: size).first ?? .zero
            let bottom = p.cameraTopLeft ? H - b.inset : camera.minY - 6
            out = Layout(card: CGRect(x: 0, y: 0, width: rest + travel * e, height: H),
                         radii: RectangleCornerRadii(topLeading: c.topLeft, bottomLeading: c.bottomLeft,
                                                     bottomTrailing: r, topTrailing: r),
                         pull: .horizontal, travel: travel,
                         wheel: Wheel(screen: size, centre: mix(o0, o1), diameter: mix(d0, 2 * sunk.radius), detail: mix(s0, s1),
                                      turn: -90 * Double(w), span: 100 + (sunk.span - 100) * Double(w),
                                      keys: keys, inward: 1, rest: d0),
                         bar: Bar(frame: CGRect(x: W - b.inset - b.height, y: top, width: b.height, height: bottom - top),
                                  vertical: true, thickness: b.height, length: bottom - top,
                                  first: b.first, last: p.cameraTopLeft ? b.last : b.height / 2),
                         bleeds: false)
        } else {
            // Inner, landscape: the wheel beside the card. Pulled, the circle stretches into a
            // band down the right edge, its arc sliding round its side into a straight line, and
            // its keys one above another. The view bar is portrait's, stood on its end at the
            // band's foot, in reach of the thumb: as far in from the right as from the bottom, so
            // it's concentric with the display's corner. The band is as wide again on its left.
            let b = bar(c.topRight, c.bottomRight)
            let axis = W - b.inset - b.height / 2
            let width = 2 * (W - axis) + 6 * s1
            let rest = restCard(W)
            let (d0, s0, lift) = strip(width: W - rest, height: H)
            let pulled = W - width - 14 * s1 - 22 * s1 - 6
            let travel = pulled - rest
            let o0 = CGPoint(x: (rest + W) / 2 + back * travel, y: H / 2 + lift)
            let length: CGFloat = 4 * 52
            let foot = CGRect(x: axis - b.height / 2, y: H - b.inset - length, width: b.height, height: length)
            // The keys share the room between the status bar's capsule and the view bar.
            let play = ((obstacles(p, size: size).first?.maxY ?? 0) + foot.minY) / 2
            let ends = [CGPoint(x: axis, y: play + 80), CGPoint(x: axis, y: play - 80), CGPoint(x: axis, y: play)]
            let keys = zip(restKeys(o0, d0), ends).map { mix(rotate($0, about: o0, by: -90 * Double(min(1, w))), $1) }
            out = Layout(card: CGRect(x: 0, y: 0, width: rest + travel * e, height: H),
                         radii: RectangleCornerRadii(topLeading: c.topLeft, bottomLeading: c.bottomLeft,
                                                     bottomTrailing: r, topTrailing: r),
                         pull: .horizontal, travel: travel,
                         wheel: Wheel(screen: size, centre: o0, diameter: d0, detail: mix(s0, s1), keys: keys,
                                      inward: 1, rest: d0,
                                      band: Band(width: width, lineTop: 40, lineBottom: H - 40), flat: w),
                         bar: Bar(frame: foot, vertical: true, thickness: b.height, length: length,
                                  first: b.height / 2, last: b.first, fills: true),
                         barFrom: 0.6, bleeds: false)
        }

        let clear = insets(card: out.card, radii: out.radii, obstacles: obstacles(p, size: size), level: level(p, size: size))
        out.content = clear.content
        out.aside = clear.aside
        out.head = clear.head
        return out
    }

    /// `t` of the way from `a`, open, to `b`, part folded. There's no pulling the card meanwhile.
    private static func mix(_ a: Layout, _ b: Layout, _ t: CGFloat) -> Layout {
        func m(_ x: CGFloat, _ y: CGFloat) -> CGFloat { x + (y - x) * t }
        func m(_ x: CGPoint, _ y: CGPoint) -> CGPoint { CGPoint(x: m(x.x, y.x), y: m(x.y, y.y)) }
        func m(_ x: EdgeInsets, _ y: EdgeInsets) -> EdgeInsets {
            EdgeInsets(top: m(x.top, y.top), leading: m(x.leading, y.leading),
                       bottom: m(x.bottom, y.bottom), trailing: m(x.trailing, y.trailing))
        }
        var out = a
        out.card = CGRect(x: m(a.card.minX, b.card.minX), y: m(a.card.minY, b.card.minY),
                          width: m(a.card.width, b.card.width), height: m(a.card.height, b.card.height))
        out.radii = RectangleCornerRadii(topLeading: m(a.radii.topLeading, b.radii.topLeading),
                                         bottomLeading: m(a.radii.bottomLeading, b.radii.bottomLeading),
                                         bottomTrailing: m(a.radii.bottomTrailing, b.radii.bottomTrailing),
                                         topTrailing: m(a.radii.topTrailing, b.radii.topTrailing))
        out.content = m(a.content, b.content)
        out.aside = m(a.aside, b.aside)
        out.head = m(a.head, b.head)
        out.pull = nil
        out.travel = 0
        out.wheel.centre = m(a.wheel.centre, b.wheel.centre)
        out.wheel.diameter = m(a.wheel.diameter, b.wheel.diameter)
        out.wheel.detail = m(a.wheel.detail, b.wheel.detail)
        out.wheel.span = Double(m(CGFloat(a.wheel.span), CGFloat(b.wheel.span)))
        out.wheel.inward = Double(m(CGFloat(a.wheel.inward), CGFloat(b.wheel.inward)))
        // Coming back from a band, each key keeps its place across the wheel as it widens.
        let from = a.wheel.outline.rect, to = b.wheel.outline.rect, now = out.wheel.outline.rect
        out.wheel.keys = zip(a.wheel.keys, b.wheel.keys).map {
            var p = m($0, $1)
            if a.wheel.flat > 0 {
                p.x = now.minX + now.width * m(($0.x - from.minX) / from.width, ($1.x - to.minX) / to.width)
            }
            return p
        }
        return out
    }

    /// How far in the card's content goes. From each corner, far enough that a row there is
    /// concentric with it (a row's ends are half its height round); then clear of anything the
    /// system shows over the card, by going below it or beside it, whichever costs less room. The top
    /// line always goes beside it, at `level`, or else where a button at its end is concentric with the
    /// card's corner.
    static func insets(card: CGRect, radii: RectangleCornerRadii, obstacles: [CGRect], level: CGFloat?)
        -> (content: EdgeInsets, aside: EdgeInsets, head: EdgeInsets) {
        func inset(_ corner: CGFloat) -> CGFloat { max(Z.cardInset, corner - Z.rowHeight / 2) }
        var content = EdgeInsets(top: max(inset(radii.topLeading), inset(radii.topTrailing)),
                                 leading: max(inset(radii.topLeading), inset(radii.bottomLeading)),
                                 bottom: max(inset(radii.bottomLeading), inset(radii.bottomTrailing)),
                                 trailing: max(inset(radii.topTrailing), inset(radii.bottomTrailing)))
        var aside = EdgeInsets()
        let margin: CGFloat = 4
        var head = EdgeInsets()
        for o in obstacles {
            let local = o.offsetBy(dx: -card.minX, dy: -card.minY)
            guard local.intersects(CGRect(origin: .zero, size: card.size)) else { continue }
            let below = local.maxY + margin - content.top
            let right = local.midX > card.width / 2
            let beside = right ? card.width - local.minX + margin - content.trailing
                               : local.maxX + margin - content.leading
            if right { head.trailing = max(head.trailing, beside) } else { head.leading = max(head.leading, beside) }
            if below <= beside {
                content.top = max(content.top, local.maxY + margin)
            } else if right {
                aside.trailing = max(aside.trailing, beside)
            } else {
                aside.leading = max(aside.leading, beside)
            }
        }
        head.top = (level.map { $0 - card.minY - Z.rowHeight / 2 } ?? inset(radii.topTrailing)) - content.top
        return (content, aside, head)
    }

    private static func rotate(_ p: CGPoint, about o: CGPoint, by degrees: Double) -> CGPoint {
        let a = degrees * .pi / 180
        let x = Double(p.x - o.x), y = Double(p.y - o.y)
        return CGPoint(x: o.x + CGFloat(x * cos(a) - y * sin(a)), y: o.y + CGFloat(x * sin(a) + y * cos(a)))
    }
}

extension EdgeInsets {
    /// These insets for a card's rows, which leave the card's top as it's pulled (`PullStack`).
    func lifted(_ lift: CGFloat) -> EdgeInsets {
        let t = 1 - min(1, max(0, lift))
        return EdgeInsets(top: top * t, leading: leading * t, bottom: bottom * t, trailing: trailing * t)
    }

    static func + (a: EdgeInsets, b: EdgeInsets) -> EdgeInsets {
        EdgeInsets(top: a.top + b.top, leading: a.leading + b.leading,
                   bottom: a.bottom + b.bottom, trailing: a.trailing + b.trailing)
    }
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

/// The volume line along the wheel's edge, or part of it: a rounded rectangle's outline (a
/// circle, where its corners meet), measured clockwise from the middle of its bottom, 0…1.
nonisolated struct WheelTrack: Shape {
    var rect: CGRect
    var radius: CGFloat
    var from: Double
    var to: Double

    var animatableData: AnimatablePair<Double, Double> {
        get { AnimatablePair(from, to) }
        set { from = newValue.first; to = newValue.second }
    }

    private enum Piece {
        case line(CGPoint, CGPoint)
        case turn(CGPoint, Double)          // a quarter circle about a point, from an angle
    }

    private var pieces: [(piece: Piece, length: CGFloat)] {
        let r = radius, x0 = rect.minX, x1 = rect.maxX, y0 = rect.minY, y1 = rect.maxY, x = rect.midX
        func line(_ ax: CGFloat, _ ay: CGFloat, _ bx: CGFloat, _ by: CGFloat) -> (Piece, CGFloat) {
            (.line(CGPoint(x: ax, y: ay), CGPoint(x: bx, y: by)), hypot(bx - ax, by - ay))
        }
        func turn(_ cx: CGFloat, _ cy: CGFloat, _ a: Double) -> (Piece, CGFloat) {
            (.turn(CGPoint(x: cx, y: cy), a), .pi / 2 * r)
        }
        return [line(x, y1, x0 + r, y1), turn(x0 + r, y1 - r, 90), line(x0, y1 - r, x0, y0 + r),
                turn(x0 + r, y0 + r, 180), line(x0 + r, y0, x1 - r, y0), turn(x1 - r, y0 + r, 270),
                line(x1, y0 + r, x1, y1 - r), turn(x1 - r, y1 - r, 360), line(x1 - r, y1, x, y1)]
    }

    private var length: CGFloat { 2 * (rect.width + rect.height) - (8 - 2 * .pi) * radius }

    /// How far round the left side is at height `y`.
    func fraction(leftSideAt y: CGFloat) -> Double {
        let up = rect.width / 2 - radius + .pi / 2 * radius + (rect.maxY - radius - y)
        return Double(up / length)
    }

    /// How far round a finger at `p` is, wherever it is across the line: by its height beside a
    /// band's straight one, and by its direction from the middle of a round one.
    func fraction(beside p: CGPoint) -> Double {
        if rect.height - 2 * radius > 1 { return fraction(leftSideAt: p.y) }
        let a = atan2(Double(p.y - rect.midY), Double(p.x - rect.midX)) * 180 / .pi
        return ((a < 90 ? a + 360 : a) - 90) / 360
    }

    /// The point `f` of the way round.
    func point(_ f: Double) -> CGPoint {
        var left = CGFloat(min(1, max(0, f))) * length
        for (piece, long) in pieces where long > 0.001 {
            if left <= long + 0.001 {
                switch piece {
                case let .line(a, b):
                    let t = left / long
                    return CGPoint(x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t)
                case let .turn(c, a):
                    let at = a * .pi / 180 + Double(left / radius)
                    return CGPoint(x: c.x + radius * CGFloat(cos(at)), y: c.y + radius * CGFloat(sin(at)))
                }
            }
            left -= long
        }
        return CGPoint(x: rect.midX, y: rect.maxY)
    }

    /// The direction of the point `f` of the way round, from the middle: in degrees clockwise
    /// from the right, 90 at the start and rising to 450.
    func angle(_ f: Double) -> Double {
        let p = point(f)
        let a = atan2(Double(p.y - rect.midY), Double(p.x - rect.midX)) * 180 / .pi
        return a < 90 - 1e-6 ? a + 360 : a
    }

    nonisolated func path(in _: CGRect) -> Path {
        let a = CGFloat(min(from, to)) * length, b = CGFloat(max(from, to)) * length
        var p = Path(), at: CGFloat = 0
        for (piece, long) in pieces where long > 0.001 {
            let lo = max(0, a - at), hi = min(long, b - at)
            at += long
            guard hi > lo || (hi == lo && p.isEmpty) else { continue }
            switch piece {
            case let .line(s, e):
                func on(_ l: CGFloat) -> CGPoint {
                    CGPoint(x: s.x + (e.x - s.x) * l / long, y: s.y + (e.y - s.y) * l / long)
                }
                if p.isEmpty { p.move(to: on(lo)) }
                p.addLine(to: on(hi))
            case let .turn(c, start):
                p.addArc(center: c, radius: radius, startAngle: .degrees(start) + .radians(Double(lo / radius)),
                         endAngle: .degrees(start) + .radians(Double(hi / radius)), clockwise: false)
            }
        }
        return p
    }
}

/// A shape given outright, wherever its view is: the wheel's edge, for touches.
nonisolated struct WheelEdge: Shape {
    var rect: CGRect
    var radius: CGFloat

    nonisolated func path(in _: CGRect) -> Path {
        Path(roundedRect: rect, cornerRadius: radius, style: .circular)
    }
}

/// Where a finger takes hold of the volume line: `reach` either side of it, but not on a key.
nonisolated struct SliderReach: Shape {
    var track: WheelTrack
    var reach: CGFloat
    var keys: [CGRect]

    nonisolated func path(in rect: CGRect) -> Path {
        let line = track.path(in: rect).strokedPath(StrokeStyle(lineWidth: 2 * reach, lineCap: .round))
        return keys.reduce(line) { $0.subtracting(Path(ellipseIn: $1)) }
    }
}

// MARK: Trying the layouts out

/// Stands in for a Duo on another iPhone's simulator, for screenshots: the root view laid
/// out at a Duo display's size, with its corners, camera, status capsule and fold drawn on,
/// scaled to fit (and turned, with -ZDuoRotate, to fit landscape bigger).
///   -ZDuo front|inner|half   -ZDuoLandscape YES   -ZDuoCamera tl|br   -ZDuoRotate YES
struct DuoEmulation {
    /// Nil for an iPhone that doesn't fold (`-ZDuo iphone`, an iPhone 12).
    var posture: Duo.Posture?
    var size: CGSize
    var corners: DisplayCorners
    /// The safe area. A Duo's layouts don't use it.
    var inset = EdgeInsets()

    static var launch: DuoEmulation? {
        guard let which = UserDefaults.standard.string(forKey: "ZDuo") else { return nil }
        let landscape = UserDefaults.standard.bool(forKey: "ZDuoLandscape")
        if which == "iphone" {
            return DuoEmulation(posture: nil, size: landscape ? CGSize(width: 844, height: 390) : CGSize(width: 390, height: 844),
                                corners: DisplayCorners(topLeft: 47.33, topRight: 47.33, bottomLeft: 47.33, bottomRight: 47.33),
                                inset: landscape ? EdgeInsets(top: 0, leading: 47, bottom: 21, trailing: 47)
                                                 : EdgeInsets(top: 47, leading: 0, bottom: 34, trailing: 0))
        }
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
            // Timed (`PullTest`), it's no bigger than the real screen, with as many pixels to draw,
            // and against the display's edge, so what's past the edge isn't drawn here either.
            let timed = LaunchOptions.pullTest
            let fit = min(timed ? 1 : .infinity, geo.size.width / shown.width, geo.size.height / shown.height)
            let c = emulation.corners
            let display = UnevenRoundedRectangle(topLeadingRadius: c.topLeft, bottomLeadingRadius: c.bottomLeft,
                                                 bottomTrailingRadius: c.bottomRight, topTrailingRadius: c.topRight)
            content
                .environment(\.verticalSizeClass, emulation.posture == nil && size.width > size.height ? .compact : .regular)
                .frame(width: size.width, height: size.height)
                .overlay { if let p = emulation.posture { marks(p) } }
                .clipShape(display)
                .overlay { display.stroke(Color.gray, lineWidth: 1 / fit) }
                .rotationEffect(.degrees(turned ? 90 : 0))
                .scaleEffect(fit)
                .frame(width: geo.size.width, height: geo.size.height, alignment: timed ? .bottomTrailing : .center)
        }
        .ignoresSafeArea()
        .background(Color(white: 0.25).ignoresSafeArea())
        // The real display's status bar isn't the stand-in's: its capsule is outlined instead.
        .statusBarHidden(true)
    }

    /// The camera, the status capsule (outlined, to check nothing's under it) and the fold.
    private func marks(_ p: Duo.Posture) -> some View {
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
