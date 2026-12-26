//
//  ClickWheel.swift
//  Z_UI Speaker Interface
//
//  The glass click wheel, with the volume arc around its top.
//    Turn it: every click is exactly one step of whatever the screen shows, and each screen
//    sets how far apart the clicks are and how hard they feel (WheelFeel). Where clicks are far
//    apart, light taps that grow stronger lead up to each one, and the card's row cursor slides
//    with the wheel (WheelMotion); there the wheel never coasts, and landing on the last
//    option plays the end stop as its click. On sliders, flick it and it coasts on, still
//    clicking and stepping, until it slows to a stop or hits an end stop. Touch it to catch it.
//    On the Play screen the volume arc turns exactly as far as the wheel.
//    Under the pulled card it has sunk out of reach and doesn't turn: the volume arc grows a
//    knob and is a slider.
//    Press its edges: it rocks toward your finger, volume arc and all. The left and right keys
//    skip tracks, or step sideways through a card's own choices where it has them (SideKeys).
//    The centre: tap it for the screen's own action (play/pause, select, reset…), named under
//    the little capsule of view icons on its face. Swipe from it and it opens into the full
//    glass menu capsule: each view's card shows the moment you reach it, and the capsule
//    closes when you let go.
//    The Triangulate mark at the top, with the link status under it, opens the board sheet,
//    but only from a deliberate tap: not at the end of a turn, nor just after one.
//  The lettering turns while music plays and coasts to a stop when it pauses.
//

import SwiftUI
import UIKit

/// What a click did. `movedToEnd`: it moved onto the last option, so the click is also the end
/// stop, and plays as one.
enum WheelResult {
    case moved, movedToEnd, blocked, ignored
    var moved: Bool { self == .moved || self == .movedToEnd }
}

/// What the wheel's left and right keys do on this card: skip tracks, or step sideways
/// through the card's own choices (EQ bands, say), labelled with what they step through.
enum SideKeys: Equatable {
    case tracks
    case arrows(String)
}

enum WheelKey: String { case center, previous, next, playPause, menu }

/// How the wheel feels for what it's changing: how far apart its clicks are, and how hard.
struct WheelFeel: Equatable {
    enum Strength { case hard, medium, soft }
    /// Clicks in a full turn.
    var clicks: Int
    var strength: Strength
    /// The card's row cursor follows the wheel between clicks (WheelMotion), for clicks far apart.
    var cursorFollows = false
    /// Clicks once the turn is past halfway to the next option, and the cursor snaps onto it.
    var snapsAtHalf = false
    /// A flick keeps the wheel turning after the finger lets go.
    var coasts = true

    /// A few options, like inputs or menu rows: firm. Each clicks once the turn is past halfway
    /// to the next, 11.25° on, and the cursor lands on it and goes on following the wheel from
    /// there, so turning on, there's an option every 11.25°. No coasting.
    static let options = WheelFeel(clicks: 16, strength: .hard, cursorFollows: true,
                                   snapsAtHalf: true, coasts: false)
    /// EQ gain: closer and softer.
    static let eq = WheelFeel(clicks: 24, strength: .medium)
    /// Volume and LED brightness: close together and soft. 5° a click, so a 5% volume step
    /// turns the 100° volume arc by exactly as much as the wheel.
    static let fine = WheelFeel(clicks: 72, strength: .soft)

    /// The turn between clicks, in radians.
    var detent: Double { 2 * .pi / Double(clicks) }
}

/// How far the wheel has turned toward its next click, -1…1, for cards that show it: their
/// row cursor slides along with the wheel. Only set where clicks are far apart.
@Observable
final class WheelMotion {
    var progress: Double = 0
}

struct ClickWheel: View {
    @Binding var view: AppView
    var diameter: CGFloat = 316
    /// The volume arc's two labels sit over the arc's ends, running inward, instead of beyond
    /// them: for a wheel as wide as the screen, where beyond the ends is off the screen. On any
    /// other they come in as the wheel sinks, when beyond the ends is under the view bar.
    var arcLabelsInward = false
    /// One word for what tapping the centre does on this screen: "PAUSE", "SELECT"…
    var centerAction: String
    var isPlaying: Bool
    var feel: WheelFeel = .fine
    var sideKeys: SideKeys = .tracks
    var volume: Int
    /// Turning the wheel changes the volume on this screen. When false the arc greys out.
    var volumeLive = true
    /// How much one click changes the volume, so the arc can follow the wheel between clicks.
    var volumePerClick = 5.0
    /// Brightens the volume arc while the volume is being changed.
    var volumeActive = false
    /// A real board is connected (the mark glows), or a connection is under way (it breathes).
    var linked = false
    var linking = false
    /// The short status under the mark: "CONNECTED", "DEMO"…
    var linkStatus = ""
    var linkLabel = ""
    var accessibilityValue: String
    var motion: WheelMotion? = nil
    var debugPress: WheelKey? = nil
    /// The expanded card mode, 0…1: the wheel has sunk so only its top shows. The centre, the
    /// mark and the lettering fade away, play moves up to where the mark was, and the side keys
    /// travel round the wheel toward the top, `keySpread` degrees either side of it.
    var expansion: CGFloat = 0
    /// The card is being pulled, or the Duo folded: the wheel is built again every frame.
    var moving = false
    var keySpread: Double = 30
    /// In the expanded mode, how far out sideways from the wheel's centre the arc's labels may
    /// reach (in the wheel's own points, before it grows) and still be on the screen.
    var arcLabelRoom: CGFloat = .infinity
    /// The iPhone Duo's wheel (see `Duo`), drawn in place on the whole screen, in its points. Nil
    /// on every other iPhone, where the wheel has a frame of its own.
    var stage: Duo.Wheel? = nil
    var onRotate: (Int) -> WheelResult
    /// The volume line, which is a slider once the wheel has sunk, has been moved to this.
    var onVolume: (Int) -> Void = { _ in }
    var onCenter: () -> Void
    var onPrevious: () -> Void
    var onNext: () -> Void
    var onPlayPause: () -> Void
    var onMenu: () -> Void = {}
    /// The wheel has come to rest with no finger on it: the finger lifted, and any coast is
    /// over. A screen that holds a change back while the wheel turns sends it now.
    var onRest: () -> Void = {}

    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    // Lettering spin, integrated from a speed that ramps between 0 and `spinSpeed`.
    @State private var spinAnchor = 0.0
    @State private var spinSince = Date.now
    @State private var spinFrom = 0.0
    @State private var spinTo = 0.0
    @State private var spinCoasting = false

    // Turning
    @State private var follow: Double = 0          // lettering, turned by the finger and the coast
    @State private var accum: Double = 0           // radians turned that haven't clicked yet
    @State private var drag: Drag?
    @State private var engine = WheelEngine()
    @State private var slide: Slide?

    @State private var shake: Double = 0           // nudge when you hit an end stop
    @State private var touch: UnitPoint?           // where the finger is, while turning
    @State private var lightPoint = UnitPoint(x: 0.3, y: 0.25)
    @State private var pressedKey: WheelKey?
    @State private var touchDown = false
    @State private var turnedThisTouch = false          // this touch turned the wheel: no key presses

    // Centre menu
    @State private var menuOpen = false
    @State private var menuTouch: MenuTouch?
    /// The finger along the open menu, for its pick.
    @State private var menuTrack: SlideTrack?
    @Namespace private var menuSpace

    // Haptic triggers for presses (clicks are played straight away by `engine`)
    @State private var bumpCount = 0
    @State private var pressCount = 0
    @State private var releaseCount = 0
    @State private var catchCount = 0
    @State private var caughtAt = Date.distantPast
    /// Something turned since the wheel last rested: it owes the screen an `onRest`.
    @State private var unrested = false

    private struct Drag {
        var angle: Double
        var time: Date
        var ignored: Bool
        var velocity = 0.0
        var pending = 0.0
        /// The finger is over the centre button, where the wheel holds still.
        var overHub = false
    }

    /// A finger on the volume line.
    private struct Slide {
        var start: CGPoint
        /// What's between the finger's place along the line and the volume, since it can take hold
        /// anywhere: the volume moves as far as the finger does, and never jumps to it.
        var offset: Double
        /// Where the knob is, between whole percents too.
        var level: Double
        /// The step it last clicked at. Until the first click it's where the finger took hold,
        /// so the next step either way clicks, and trembling about one doesn't click again.
        var step: Double
    }

    private struct MenuTouch {
        var start: Date
        var moved = false
    }

    static let ringText = "ZBOARD_01 · STEREO SPEAKER AMPLIFIER · BLUETOOTH & WI-FI"
    private static let spinSpeed = 6.0     // degrees a second: a turn a minute
    private static let spinRamp = 1.4      // seconds to come up to speed, or to coast to a stop
    // Coast: how hard a flick must be to coast, how quickly it slows, when it stops (radians/s).
    private static let flingMinimum = 4.0
    private static let flingMaximum = 20.0
    private static let friction = 4.0
    private static let coastStop = 1.0
    /// The cursor's landing on a new option: quick, with the slightest bounce. The view bar's
    /// pick lands the same way.
    static let landing = Animation.spring(response: 0.3, dampingFraction: 0.84)
    /// The cursor following the wheel (or a pick the finger): a short spring, so a landing still
    /// under way carries on into the next turn instead of being cut off.
    static let following = Animation.interactiveSpring(response: 0.16, dampingFraction: 0.9)
    /// The centre button's diameter.
    private static let hubSize: CGFloat = 134
    /// Inside this radius is the centre button: the wheel doesn't turn there.
    private static let hubRadius: CGFloat = hubSize / 2 + 2

    private static let space = "wheel"

    // MARK: Layout

    /// Room the volume arc needs above the wheel.
    static func topBand(for d: CGFloat) -> CGFloat { 22 * d / 316 }

    static func height(for d: CGFloat) -> CGFloat { d + topBand(for: d) }

    /// The wheel's centre, as a point in its frame (the frame includes the arc's band on top).
    static func centreAnchor(for d: CGFloat) -> UnitPoint {
        UnitPoint(x: 0.5, y: (topBand(for: d) + d / 2) / height(for: d))
    }

    /// The largest wheel whose arc fits in `h` points of height.
    static func diameter(fittingHeight h: CGFloat) -> CGFloat { h * 316 / (316 + 22) }

    /// The size of the keys, strokes and lettering, against a 316-point wheel's. The Duo's sunk
    /// wheel grows far more than its keys do, so there it isn't the wheel's own.
    private var s: CGFloat { stage?.detail ?? diameter / 316 }
    /// The size the centre, the mark and the lettering are set at: the resting wheel's. The Duo's
    /// grows under the pull, and setting type again at a new size every frame costs more than
    /// everything else on the screen, so there they're scaled (`grown`) instead.
    private var set: CGFloat { stage.map { $0.rest / 316 } ?? s }
    private var grown: CGFloat { s / set }
    /// The keys', at the largest they get, so they're only ever scaled down.
    private var keySet: CGFloat { stage.map { max($0.rest / 316, Duo.sunkDetail) } ?? s }
    private var R: CGFloat { diameter / 2 }
    private var arcRadius: CGFloat { R + 14 * s }
    /// The wheel's edge, in its view's points.
    private var edge: (rect: CGRect, radius: CGFloat) {
        stage?.outline ?? (CGRect(x: 0, y: 0, width: diameter, height: diameter), R)
    }
    private var centre: CGPoint { CGPoint(x: edge.rect.midX, y: edge.rect.midY) }
    /// The wheel's centre as a point in its view, which turns, tilts and scales about it.
    private var pivot: UnitPoint {
        guard let size = stage?.screen else { return .center }
        return UnitPoint(x: centre.x / size.width, y: centre.y / size.height)
    }
    /// How far the Duo's wheel has flattened into a band, 0…1.
    private var flat: Double { Double(min(1, max(0, stage?.flat ?? 0))) }
    /// Sunk, the wheel doesn't turn. Its volume line is a slider instead.
    private var isSunk: Bool { e >= 0.5 }
    /// Rocking and shaking, less on a wheel much bigger than its keys, where the same angle
    /// would swing its edge a long way, and none on a band.
    private var calm: Double { Double(min(1, s * 316 / diameter)) * (1 - flat) }
    /// The square the volume arc is drawn in, centred on the wheel.
    private var arcLayer: CGFloat { diameter + 64 * s }
    /// The open menu: a capsule whose round ends sit exactly over the skip buttons.
    private var menuWidth: CGFloat { (stage?.rest ?? diameter) - 44 * set }
    private var menuHeight: CGFloat { 78 * set }

    // Expanded mode: how much of the wheel goes below the screen, and where its keys sit then.
    static let hiddenFraction: CGFloat = 0.6
    /// The side keys sit this far in from the rim (in a 316-point wheel's points); play, a
    /// little further in, at the top.
    private static let sideKeyInset: CGFloat = 20
    private static let playKeyInset: CGFloat = 26

    /// How far round from the top the side keys go, so they sit clear above whatever covers the
    /// wheel below them: `clearance` is how far that cover's top edge is above the wheel's centre.
    static func keySpread(diameter d: CGFloat, clearance: CGFloat) -> Double {
        let s = d / 316
        let radius = d / 2 - sideKeyInset * s
        let above = clearance + 10 * s + 4      // the key's glyph, and a little air
        // At least 16° (clear of play), at most 32° (still toward the top).
        return min(32, max(16, acos(min(1, Double(above / radius))) * 180 / .pi))
    }

    var body: some View {
        shaped
            .sensoryFeedback(.impact(flexibility: .solid, intensity: 1.0), trigger: bumpCount)
            .sensoryFeedback(.impact(flexibility: .rigid, intensity: 0.85), trigger: pressCount)
            .sensoryFeedback(.impact(flexibility: .soft, intensity: 0.5), trigger: releaseCount)
            .sensoryFeedback(.impact(flexibility: .soft, intensity: 0.7), trigger: catchCount)
            .onChange(of: pressedKey) { old, new in
                if new != nil {
                    // A press that caught a coast has had its one haptic from the catch.
                    if Date.now.timeIntervalSince(caughtAt) > 0.15 { pressCount += 1 }
                    // A key going down starts a fresh touch, even if the wheel's own touch
                    // tracking missed it.
                    if old == nil, drag == nil { turnedThisTouch = false }
                } else if old != nil {
                    releaseCount += 1
                }
            }
            .onChange(of: isPlaying) { _, playing in setSpin(playing: playing) }
            // A turn belongs to the screen, and the feel, it started on.
            .onChange(of: view) { stopTurning() }
            .onChange(of: feel) { stopTurning() }
            .onChange(of: isSunk) { stopTurning() }
            .task(id: isPlaying) {
                // Keep the lettering's clock running while it coasts to a stop.
                guard !isPlaying else { spinCoasting = false; return }
                spinCoasting = true
                try? await Task.sleep(for: .seconds(Self.spinRamp + 0.1))
                if !Task.isCancelled { spinCoasting = false }
            }
            .onAppear {
                spinSince = .now
                spinFrom = 0
                spinTo = isPlaying && !reduceMotion ? Self.spinSpeed : 0
                if let debugPress {
                    if debugPress == .center { menuOpen = true } else { pressedKey = debugPress }
                }
                if let off = LaunchOptions.pickFinger {
                    var t = SlideTrack(at: Double(view.rawValue))
                    t.move(to: Double(view.rawValue) + off)
                    menuTrack = t
                }
            }
            .onDisappear { engine.clock.stop() }
    }

    /// The wheel with its arc's band on top, or on the Duo, in its place on the screen.
    @ViewBuilder private var shaped: some View {
        if stage != nil {
            wheel.overlay { volumeSlider }
        } else {
            wheel.overlay { volumeSlider }
                .padding(.top, 22 * s)
                .frame(width: diameter + 8 * s)
        }
    }

    // MARK: Volume arc

    /// What the volume line is drawn in: on the Duo, the screen; elsewhere, a square about the wheel.
    private var arcSize: CGSize { stage?.screen ?? CGSize(width: arcLayer, height: arcLayer) }
    private var arcCentre: CGPoint { stage == nil ? CGPoint(x: arcLayer / 2, y: arcLayer / 2) : centre }

    /// The volume line, all of it.
    private var volumeTrack: WheelTrack {
        if let stage { return stage.track(gap: 14 * s) }
        let c = arcCentre, r = arcRadius
        return WheelTrack(rect: CGRect(x: c.x - r, y: c.y - r, width: 2 * r, height: 2 * r), radius: r,
                          from: (180 - arcHalf) / 360, to: (180 + arcHalf) / 360)
    }

    /// Half the arc, in degrees. As the wheel grows and sinks its ends draw in, so that they stay
    /// on the screen and in reach, with the labels over them.
    private var arcHalf: Double {
        if let stage { return stage.span / 2 }
        guard arcLabelRoom.isFinite else { return 50 }
        let outer = arcRadius + 21 * s              // the labels' outer edge, over the arc
        let fits = asin(min(1, Double(arcLabelRoom / outer))) * 180 / .pi
        return 50 + (min(50, fits) - 50) * e
    }

    /// How far the volume line has become a slider, 0…1: over the last of the pull.
    private var sliding: Double { max(0, (e - 0.6) / 0.4) }

    private var volumeArc: some View {
        let size = arcSize, c = arcCentre, track = volumeTrack
        // Between clicks the arc follows the wheel, so its end turns exactly as far as the wheel.
        let between = volumeLive ? accum / feel.detent * volumePerClick : 0
        let shown = slide?.level ?? min(100, max(0, Double(volume) + between))
        // Greyed while the wheel turns something else. Sunk, it's always the volume's own.
        let live = volumeLive ? 1 : sliding, active = volumeActive || slide != nil
        var lit = track
        lit.to = track.from + (track.to - track.from) * shown / 100
        let digits = String(volume)
        let readout = "VOL " + String(repeating: " ", count: max(0, 3 - digits.count)) + digits + "%"
        return ZStack {
            ZStack {
                track.stroke(Z.ink.opacity(0.09), style: StrokeStyle(lineWidth: 3 * s, lineCap: .round))

                // The lit strokes never animate a volume change: they sit where the wheel puts them.
                // Glow under the lit part, stronger while the volume moves. Gone when greyed out.
                lit.stroke(Z.ink.opacity(active ? 0.8 : 0.42),
                           style: StrokeStyle(lineWidth: (active ? 8 : 5) * s, lineCap: .round))
                    .blur(radius: (active ? 8 : 5) * s)
                    .opacity(live)

                let a0 = track.angle(track.from)
                lit.stroke(AngularGradient(colors: [Z.ink.opacity(0.4), Z.ink],
                                           center: UnitPoint(x: c.x / size.width, y: c.y / size.height),
                                           startAngle: .degrees(a0), endAngle: .degrees(max(track.angle(lit.to), a0 + 1))),
                           style: StrokeStyle(lineWidth: 3 * s, lineCap: .round))
                    .opacity(live)
                lit.stroke(Z.dim.opacity(0.45), style: StrokeStyle(lineWidth: 3 * s, lineCap: .round))
                    .opacity(1 - live)

                // The knob, once the wheel has sunk: take hold of it, or of the line anywhere.
                Circle()
                    .fill(Z.ink)
                    .frame(width: 14 * s, height: 14 * s)
                    .scaleEffect((slide == nil ? 1 : 1.2) * (0.4 + 0.6 * sliding))
                    .opacity(sliding)
                    .animation(.spring(response: 0.3, dampingFraction: 0.6), value: slide == nil)
                    .geometryGroup()
                    .position(track.point(lit.to))
            }
            .animation(nil, value: volume)
            // One picture, drawn by the GPU: on its own the lit stroke's gradient is painted by the CPU.
            .drawingGroup()

            arcLabels(readout, about: c, lit: live == 1 && active)
                .opacity((0.55 + 0.45 * live) * max(0, 1 - 4 * flat))
            // There from the start, unseen: made as the pull begins, they'd hold up its first frame.
            if stage?.band != nil {
                lineLabels(readout, beside: track, lit: live == 1 && active)
                    .opacity((0.55 + 0.45 * live) * max(0, (flat - 0.75) / 0.25))
            }
        }
        .frame(width: size.width, height: size.height)
        .animation(.easeOut(duration: 0.25), value: active)
        .animation(.easeOut(duration: 0.25), value: volumeLive)
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    /// The arc's labels, set along it: beyond its ends, or over them, running inward.
    private func arcLabels(_ readout: String, about c: CGPoint, lit: Bool) -> some View {
        let name = "TAS5825M"
        let half = arcHalf, top = -90 + (stage?.turn ?? 0)
        let inward = stage?.inward ?? (arcLabelsInward ? 1 : e)
        // On the way from beyond the ends to over them they rise clear of the arc first.
        let over = min(1, 2 * inward), along = max(0, 2 * inward - 1)
        // Over a slider they stand off further, clear of its knob.
        let radius = arcRadius + (12 * CGFloat(over) + 3 * CGFloat(sliding)) * s
        func span(_ text: String) -> Double { ArcLabel.span(count: text.count, size: 10, radius: radius) }
        func place(_ beyond: Double, _ inside: Double) -> Double { beyond + (inside - beyond) * along }
        return ZStack {
            ArcLabel(text: readout, radius: radius,
                     angle: place(top - half - 3 - span(readout), top - half + 1), anchor: .start, side: .top,
                     color: lit ? Z.ink : Z.dim)
            ArcLabel(text: name, radius: radius,
                     angle: place(top + half + 3, top + half - 1 - span(name)), anchor: .start, side: .top,
                     color: Z.dim)
        }
        .frame(width: arcLayer, height: arcLayer)
        .position(c)
    }

    /// The labels beside the band's straight line, by its ends, reading up.
    private func lineLabels(_ readout: String, beside track: WheelTrack, lit: Bool) -> some View {
        let x = track.rect.minX - (12 + 3 * CGFloat(sliding)) * s
        let letter = ArcLabel.advance(size: 10, weight: .regular) + 1
        let band = stage?.band
        func label(_ text: String, _ color: Color) -> some View {
            Text(text)
                .font(ZFont.mono(10))
                .tracking(1)
                .foregroundStyle(color)
                .lineLimit(1)
                .fixedSize()
                .contentTransition(.numericText())
                .rotationEffect(.degrees(-90))
        }
        return ZStack {
            label(readout, lit ? Z.ink : Z.dim)
                .position(x: x, y: (band?.lineBottom ?? 0) - 2 - letter * CGFloat(readout.count) / 2)
            label("TAS5825M", Z.dim)
                .position(x: x, y: (band?.lineTop ?? 0) + 2 + letter * 4)
        }
    }

    // MARK: Volume slider

    /// The volume line as a slider, once the wheel has sunk. It's only made once everything is
    /// still: where it can be held is worked out from the line and the keys.
    @ViewBuilder private var volumeSlider: some View {
        if isSunk, !moving {
            let track = volumeTrack, r = 22 * s
            Color.clear
                .contentShape(SliderReach(track: track, reach: 20 * s, keys: sunkKeys.map {
                    CGRect(x: $0.x - r, y: $0.y - r, width: 2 * r, height: 2 * r)
                }))
                .gesture(slideGesture(along: track))
                .accessibilityElement()
                .accessibilityLabel("Volume")
                .accessibilityValue("\(volume) percent")
                .accessibilityAdjustableAction { direction in
                    switch direction {
                    case .increment: onVolume(min(100, volume + Int(volumePerClick)))
                    case .decrement: onVolume(max(0, volume - Int(volumePerClick)))
                    @unknown default: break
                    }
                }
                .frame(width: arcSize.width, height: arcSize.height)
        }
    }

    /// Where the keys are once the wheel has sunk, as the volume line is drawn.
    private var sunkKeys: [CGPoint] {
        if let stage { return stage.keys }
        let c = arcCentre, side = R - Self.sideKeyInset * s, a = keySpread * .pi / 180
        return [CGPoint(x: c.x - side * sin(a), y: c.y - side * cos(a)),
                CGPoint(x: c.x + side * sin(a), y: c.y - side * cos(a)),
                CGPoint(x: c.x, y: c.y - R + Self.playKeyInset * s)]
    }

    /// The volume goes as far along its line as the finger does, from wherever it took hold, with
    /// the wheel's soft click every step and its thud at either end.
    private func slideGesture(along track: WheelTrack) -> some Gesture {
        DragGesture(minimumDistance: 0)
            .onChanged { g in
                let finger = (track.fraction(beside: g.location) - track.from) / (track.to - track.from) * 100
                guard let was = slide, was.start == g.startLocation else {
                    engine.haptics.prepare()
                    engine.blockedDirection = 0
                    slide = Slide(start: g.startLocation, offset: Double(volume) - finger, level: Double(volume),
                                  step: Double(volume) / volumePerClick)
                    return
                }
                let to = finger + was.offset, level = min(100, max(0, to))
                guard level != was.level || to != level else { return }
                slide?.level = level
                if Int(level.rounded()) != volume { onVolume(Int(level.rounded())) }
                if to >= 100 || to <= 0 {
                    slide?.step = level / volumePerClick
                    hitEnd(to >= 100 ? 1 : -1)
                } else {
                    engine.blockedDirection = 0
                    let up = (level / volumePerClick).rounded(.down), down = (level / volumePerClick).rounded(.up)
                    if up > was.step || down < was.step {
                        slide?.step = up > was.step ? up : down
                        engine.haptics.click(.soft)
                    }
                }
            }
            .onEnded { _ in
                withAnimation(.easeOut(duration: 0.15)) { slide = nil }
            }
    }

    // MARK: Wheel

    private var wheel: some View {
        ZStack {
            dial
                .accessibilityHidden(isSunk)        // it doesn't turn: the volume slider has its place
                .frame(width: edge.rect.width, height: edge.rect.height)
                .position(centre)
            visual
        }
        .frame(width: stage?.screen.width ?? diameter, height: stage?.screen.height ?? diameter)
        .contentShape(WheelEdge(rect: edge.rect, radius: edge.radius))
        .coordinateSpace(.named(Self.space))
        .simultaneousGesture(rotation)
        .simultaneousGesture(catchGesture)
    }

    /// The wheel for VoiceOver: turned a click at a time.
    private var dial: some View {
        Color.clear
            .accessibilityElement()
            .accessibilityLabel("Click wheel")
            .accessibilityValue(accessibilityValue)
            .accessibilityAdjustableAction { direction in
                switch direction {
                case .increment: _ = onRotate(1)
                case .decrement: _ = onRotate(-1)
                @unknown default: break
                }
                onRest()        // each VoiceOver step is a whole turn
            }
    }

    /// The expanded mode's progress, held to 0…1.
    private var e: Double { Double(min(1, max(0, expansion))) }

    private var visual: some View {
        // The end stop's shake turns everything but the glass: glass in a turned view is drawn
        // too big. A band has nowhere to turn, so it slides.
        let swing = Angle.degrees(shake * calm)
        // The Duo's keys cross the middle on their way, so what's there goes sooner.
        let gone = stage == nil ? 1 - e : max(0, 1 - 4 * e)
        return ZStack {
            shell
            ZStack {
                lettering
                    .position(centre)
                logoKey
                    .scaleEffect(grown)
                    .position(logoPlace)
                    .opacity(gone)
                    .allowsHitTesting(e < 0.5)
                sideAndPlayKeys
            }
            .rotationEffect(swing, anchor: pivot)

            centerMenu
                .opacity(gone)
                .scaleEffect(grown * (1 - 0.25 * e))
                .allowsHitTesting(e < 0.5)
                .position(centre)
        }
        .frame(width: stage?.screen.width ?? diameter, height: stage?.screen.height ?? diameter)
        // The arc is part of the wheel: it rocks, tilts and shakes with it.
        // Over the wheel, though beside it: under, the wheel's shadow would dull it.
        .overlay { volumeArc.rotationEffect(swing, anchor: pivot) }
        .offset(y: shake * 1.5 * flat)
        .scaleEffect(pressedKey == .center ? 0.985 : 1, anchor: pivot)
        .rotation3DEffect(tilt.angle, axis: tilt.axis, anchor: pivot, perspective: 0.6)
    }

    /// The wheel itself: its body, the light under the finger, its face of glass, and its rim.
    private var shell: some View {
        let edge = edge
        let shape = RoundedRectangle(cornerRadius: edge.radius, style: .circular)
        return ZStack {
            // The design's dark radial gradient with its inner highlight and shade. A band's runs
            // straight across it.
            ZStack {
                shape
                    .fill(baseGradient
                        .shadow(.inner(color: .white.opacity(0.22), radius: 6 * s, y: 2 * s))
                        .shadow(.inner(color: Z.shade(0.65, light: 0.14), radius: 10 * s, y: -8 * s)))
                    .opacity(1 - flat)
                if stage?.band != nil {
                    shape
                        .fill(bandGradient
                            .shadow(.inner(color: .white.opacity(0.22), radius: 6 * s, x: 2 * s))
                            .shadow(.inner(color: Z.shade(0.65, light: 0.14), radius: 10 * s, x: -8 * s)))
                        .opacity(flat)
                }
            }
            .shadow(color: Z.shade(0.75, light: 0.16), radius: 25 * s, x: -12 * s * flat, y: 24 * s * (1 - flat))

            touchLight

            // The glass face, inside the bezel. Interactive: it flexes and glows under touch.
            Color.clear
                .glassEffect(.clear.interactive(),
                             in: RoundedRectangle(cornerRadius: max(0, edge.radius - 6 * s), style: .circular))
                .padding(6 * s)

            shape
                .strokeBorder(Z.rim.opacity(0.85), lineWidth: 6 * s)
        }
        .frame(width: edge.rect.width, height: edge.rect.height)
        .position(centre)
    }

    /// The mark's place, at the wheel's top. On the Duo it goes round with the wheel as it fades.
    private var logoPlace: CGPoint {
        // Inside the lettering, which stays a circle while the wheel stretches.
        let up = min(edge.rect.width, edge.rect.height) / 2 - 55 * s
        let a = (stage?.turn ?? 0) * .pi / 180
        return CGPoint(x: centre.x + up * CGFloat(sin(a)), y: centre.y - up * CGFloat(cos(a)))
    }

    @ViewBuilder private var sideAndPlayKeys: some View {
        let previous = key(.previous, glyph: sideKeys == .tracks ? .back : .left, label: sideLabel(previous: true))
            .opacity(menuOpen && e < 0.5 ? 0 : 1)
        let next = key(.next, glyph: sideKeys == .tracks ? .forward : .right, label: sideLabel(previous: false))
            .opacity(menuOpen && e < 0.5 ? 0 : 1)
        if let spots = stage?.keys {
            let small = s / keySet
            previous.scaleEffect(small).position(spots[0])
            next.scaleEffect(small).position(spots[1])
            playKey.scaleEffect(small).position(spots[2])
        } else {
            // The side keys travel round the wheel; play rises straight up through the
            // centre as the centre fades, to where the mark was.
            let side = R - Self.sideKeyInset * s
            previous.modifier(KeySpot(progress: e, centre: centre,
                                      from: .polar(180, R - 48 * s), to: .polar(270 - keySpread, side)))
            next.modifier(KeySpot(progress: e, centre: centre,
                                  from: .polar(0, R - 48 * s), to: .polar(-90 + keySpread, side)))
            playKey.modifier(KeySpot(progress: e, centre: centre,
                                     from: .point(diameter / 2, diameter - 48 * s),
                                     to: .point(diameter / 2, Self.playKeyInset * s)))
        }
    }

    /// The lettering round the face, turning while music plays. On the Duo it's set for the
    /// resting wheel and scaled, so it isn't set again every frame while the wheel grows.
    private var lettering: some View {
        let base = stage?.rest ?? diameter
        let scale = (base - 20 * set) / 300
        // A wheel that grows far past its size (the Duo's) loses it sooner, before it's huge.
        let shown = stage == nil ? 1 - e : max(0, 1 - 2.5 * e), gone = shown == 0
        // While the card moves the letters turn with its frames. Two clocks would have the screen
        // worked out twice for every frame shown.
        return TimelineView(.animation(paused: reduceMotion || gone || moving || !(isPlaying || spinCoasting))) { ctx in
            RingText(text: Self.ringText,
                     font: ZFont.orbitron(8.5 * scale),
                     color: Z.ring,
                     tracking: 2 * scale,
                     radius: 134 * scale)
                .equatable()
                .padding(10 * set)
                .rotationEffect(.degrees(spinAngle(at: moving ? .now : ctx.date)))
        }
        .frame(width: base, height: base)
        .scaleEffect(min(edge.rect.width, edge.rect.height) / base)
        .rotationEffect(.degrees(follow + (stage?.turn ?? 0)))
        .opacity(shown)
        .allowsHitTesting(false)
    }

    private var baseGradient: RadialGradient {
        RadialGradient(stops: [
            .init(color: Color(dark: 0xFFFFFF, 0.14, light: 0xFFFFFF, 1), location: 0),
            .init(color: Color(dark: 0x131113, 0.92, light: 0xEEECEE, 0.96), location: 0.58),
            .init(color: Color(dark: 0x0A090A, 0.98, light: 0xDCDADC, 0.98), location: 1),
        ], center: UnitPoint(x: 0.3, y: 0.25), startRadius: 0, endRadius: 1.026 * diameter)
    }

    /// The band's: the same colours, straight across.
    private var bandGradient: LinearGradient {
        LinearGradient(stops: [
            .init(color: Color(dark: 0x0A090A, 0.98, light: 0xDCDADC, 0.98), location: 0),
            .init(color: Color(dark: 0x131113, 0.92, light: 0xEEECEE, 0.96), location: 0.45),
            .init(color: Color(dark: 0xFFFFFF, 0.1, light: 0xFFFFFF, 1), location: 1),
        ], startPoint: .leading, endPoint: .trailing)
    }

    /// A soft light that follows your finger around the glass.
    private var touchLight: some View {
        Circle()
            .fill(RadialGradient(colors: [Color(dark: 0xFFFFFF, 0.14, light: 0x000000, 0.07), .clear],
                                 center: .center, startRadius: 0, endRadius: diameter * 0.36))
            .frame(width: diameter * 0.72, height: diameter * 0.72)
            .position(x: lightPoint.x * edge.rect.width, y: lightPoint.y * edge.rect.height)
            .opacity(touch == nil ? 0 : 1)
            .frame(width: edge.rect.width, height: edge.rect.height)
            .clipShape(RoundedRectangle(cornerRadius: edge.radius, style: .circular))
            .blendMode(.plusLighter)
            .allowsHitTesting(false)
    }

    /// Pressing an edge rocks the wheel toward it; turning tilts it a little toward the finger.
    private var tilt: (angle: Angle, axis: (x: CGFloat, y: CGFloat, z: CGFloat)) {
        let point: UnitPoint?
        let strength: Double
        switch pressedKey {
        case .menu: point = UnitPoint(x: 0.5, y: 0.12); strength = 7
        case .previous: point = UnitPoint(x: 0.12, y: 0.5); strength = 7
        case .next: point = UnitPoint(x: 0.88, y: 0.5); strength = 7
        case .playPause: point = UnitPoint(x: 0.5, y: 0.88); strength = 7
        default: point = touch; strength = 3.5
        }
        guard let point else { return (.zero, (0, 1, 0)) }
        let nx = (point.x - 0.5) * 2
        let ny = (point.y - 0.5) * 2
        let m = min(1, hypot(nx, ny))
        guard m > 0.02 else { return (.zero, (0, 1, 0)) }
        return (.degrees(strength * m * calm), (x: ny / m, y: -nx / m, z: 0))
    }

    // MARK: Lettering spin

    private func spinSpeed(at t: Date) -> Double {
        let tau = max(0, t.timeIntervalSince(spinSince))
        return spinFrom + (spinTo - spinFrom) * min(1, tau / Self.spinRamp)
    }

    private func spinAngle(at t: Date) -> Double {
        let ramp = Self.spinRamp
        let tau = max(0, t.timeIntervalSince(spinSince))
        if tau < ramp {
            return spinAnchor + spinFrom * tau + (spinTo - spinFrom) * tau * tau / (2 * ramp)
        }
        return spinAnchor + (spinFrom + spinTo) * ramp / 2 + spinTo * (tau - ramp)
    }

    private func setSpin(playing: Bool) {
        let now = Date.now
        spinAnchor = spinAngle(at: now).truncatingRemainder(dividingBy: 360)
        spinFrom = spinSpeed(at: now)
        spinTo = playing && !reduceMotion ? Self.spinSpeed : 0
        spinSince = now
    }

    // MARK: Centre menu

    /// The centre button, the menu. It opens into a capsule of the four views.
    private var centerMenu: some View {
        ZStack {
            VStack(spacing: 13 * set) {
                miniMenu
                Text(centerAction)
                    .font(ZFont.orbitron(13 * set))
                    .tracking(1.8 * set)
                    .foregroundStyle(Z.ink)
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
                    .contentTransition(.numericText())
            }
            .padding(.top, 2.4 * set)
            .animation(.easeOut(duration: 0.2), value: centerAction)
            .opacity(menuOpen ? 0 : 1)
            .scaleEffect(menuOpen ? 0.8 : 1)

            // The pick is the cards' row cursor laid on its side: it waits on its view as the
            // finger moves off, follows slowly, then faster, turning to glass that bends the
            // labels under it; halfway to the next view that view shows, and the pick lands on it
            // white. Inset the same on every side, so it stays concentric with the menu.
            let pick = RowCursor(cursor: view.rawValue, progress: menuTrack?.pull(from: view.rawValue) ?? 0,
                                 rows: 0...(AppView.allCases.count - 1))
            HStack(spacing: 0) {
                ForEach(AppView.allCases) { v in
                    Text(v.label)
                        .font(ZFont.mono(12 * set, v == view ? .medium : .regular))
                        .foregroundStyle(Z.ink.mix(with: Z.page, by: pick.lit(v.rawValue)))
                        .frame(width: menuWidth / 4, height: menuHeight)
                }
            }
            .modifier(SlotLens(pick, count: AppView.allCases.count, inset: 6 * set))
            .background { SlotHighlight(pick, count: AppView.allCases.count, inset: 6 * set) }
            .frame(width: menuWidth, height: menuHeight)
            .animation(Self.landing, value: view)
            .opacity(menuOpen ? 1 : 0)
            .scaleEffect(menuOpen ? 1 : 0.5)
        }
        .frame(width: menuOpen ? menuWidth : Self.hubSize * set, height: menuOpen ? menuHeight : Self.hubSize * set)
        .clipShape(.capsule)
        .contentShape(.capsule)
        // Not interactive glass: that swells under the finger, and the white pick would no
        // longer sit concentric inside. The whole wheel dips on press instead.
        .glassEffect(.regular, in: .capsule)
        .gesture(menuGesture)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(centerAction.capitalized)
        .accessibilityValue(view.kicker)
        .accessibilityHint("Swipe from the centre to change screen")
        .accessibilityAddTraits(.isButton)
        .accessibilityAction { fire(.center) }
        .accessibilityActions {
            ForEach(AppView.allCases) { v in
                Button("Show \(v.kicker)") { view = v }
            }
        }
    }

    /// The small capsule on the centre's face: the four views as icons, this one lit.
    private var miniMenu: some View {
        HStack(spacing: 0) {
            ForEach(AppView.allCases) { v in
                let on = v == view
                Image(systemName: v.symbol)
                    .font(.system(size: 10 * set, weight: .semibold))
                    .foregroundStyle(on ? Z.page : Z.muted)
                    .frame(width: 23 * set, height: 20.4 * set)
                    .background {
                        if on {
                            Capsule()
                                .fill(Z.ink)
                                .padding(2.4 * set)
                                .matchedGeometryEffect(id: "mini", in: menuSpace)
                        }
                    }
            }
        }
        .padding(2.4 * set)
        .animation(.snappy(duration: 0.26), value: view)
        .background(Capsule().fill(Z.ink.opacity(0.08)))
        .overlay(Capsule().strokeBorder(Z.ink.opacity(0.14), lineWidth: 0.9 * set))
        .accessibilityHidden(true)
    }

    /// Tap: the screen's own centre action. Swipe: the menu opens and the card changes as the
    /// finger reaches each view; letting go closes it.
    private var menuGesture: some Gesture {
        DragGesture(minimumDistance: 0, coordinateSpace: .named(Self.space))
            .onChanged { g in
                if menuTouch == nil {
                    // Every touch on the centre is a fresh one: it never turned the wheel.
                    menuTouch = MenuTouch(start: g.time)
                    turnedThisTouch = false
                    if engine.isCoasting { catchCoast(felt: false) }   // the press's haptic is enough
                    engine.haptics.prepare()
                    pressedKey = .center
                }
                guard var t = menuTouch else { return }
                if !t.moved, hypot(g.translation.width, g.translation.height) > 10 {
                    t.moved = true
                    menuTouch = t
                    withAnimation(.snappy(duration: 0.24, extraBounce: 0.06)) { menuOpen = true }
                }
                guard t.moved else { return }
                let f = Double((g.location.x - (centre.x - menuWidth / 2)) / (menuWidth / 4)) - 0.5
                if menuTrack == nil {
                    menuTrack = SlideTrack(at: f)
                } else {
                    withAnimation(Self.following) { menuTrack?.move(to: f) }
                }
                pick(at: g.location.x)
            }
            .onEnded { g in
                pressedKey = nil
                guard let t = menuTouch else { return }
                menuTouch = nil
                if t.moved {
                    closeMenu()
                } else {
                    fire(.center)
                }
            }
    }

    /// Shows the view under `x`, with one firm click, if it isn't already showing.
    private func pick(at x: CGFloat) {
        let slot = Int(((x - (centre.x - menuWidth / 2)) / (menuWidth / 4)).rounded(.down))
        guard let v = AppView(rawValue: min(AppView.allCases.count - 1, max(0, slot))), v != view else { return }
        engine.haptics.click(.hard)
        view = v
    }

    private func closeMenu() {
        withAnimation(.snappy(duration: 0.22)) {
            menuOpen = false
            menuTrack = nil
        }
    }

    // MARK: Keys

    /// The Triangulate mark, set into the glass where an iPod has MENU, with the board link
    /// under it. It glows when a board is connected and breathes while one connects.
    /// Opens the board sheet.
    private var logoKey: some View {
        Button { fire(.menu) } label: {
            let mark = VStack(spacing: 5 * set) {
                TriangulateLogo()
                    .fill(Z.ink, style: FillStyle(eoFill: true))
                    .frame(width: 21 * set, height: 21 * set / TriangulateLogo.aspect)
                Text(linkStatus)
                    .font(ZFont.mono(7 * set, .medium))
                    .tracking(1.4 * set)
                    .foregroundStyle(Z.ink)
                    .lineLimit(1)
                    .fixedSize()
                    .contentTransition(.interpolate)
            }
            // The breathing is attached only while a board connects. A phase animator keeps
            // cycling even through a single phase, animating to the same glow forever and
            // redrawing every frame.
            Group {
                if linking {
                    mark.phaseAnimator([0.0, 1.0]) { mark, glow in
                        mark
                            .opacity(0.5 + 0.5 * glow)
                            .shadow(color: Z.ink.opacity(0.6 * glow), radius: 6 * set)
                    } animation: { _ in .easeInOut(duration: 1.1) }
                } else {
                    mark
                        .opacity(linked ? 1 : 0.5)
                        .shadow(color: Z.ink.opacity(linked ? 0.6 : 0), radius: 6 * set)
                }
            }
            .animation(.easeOut(duration: 0.4), value: linkStatus)
            .frame(width: 66 * set, height: 46 * set)
            .contentShape(Rectangle())
        }
        .buttonStyle(WheelKeyStyle(key: .menu, pressed: $pressedKey, highlight: false))
        .accessibilityLabel("Board")
        .accessibilityValue(linkLabel)
        .accessibilityHint("Shows boards nearby")
    }

    private func sideLabel(previous: Bool) -> String {
        switch sideKeys {
        case .tracks: previous ? "Previous track" : "Next track"
        case .arrows(let what): previous ? "Previous \(what)" : "Next \(what)"
        }
    }

    private func key(_ key: WheelKey, glyph: Glyph, label: String) -> some View {
        Button { fire(key) } label: {
            ZStack {
                GlyphShape(glyph: glyph)
                    .stroke(Z.ink, style: glyphStroke(20 * keySet))
                    .frame(width: 20 * keySet, height: 20 * keySet)
                    .id(glyph)
                    .transition(.blurReplace)
            }
            .animation(.easeOut(duration: 0.2), value: glyph)
            .frame(width: 44 * keySet, height: 44 * keySet)
            .contentShape(Circle())
        }
        .buttonStyle(WheelKeyStyle(key: key, pressed: $pressedKey))
        .accessibilityLabel(label)
    }

    private var playKey: some View {
        Button { fire(.playPause) } label: {
            ZStack {
                GlyphShape(glyph: .pause)
                    .stroke(Z.ink, style: glyphStroke(22 * keySet))
                    .opacity(isPlaying ? 1 : 0)
                    .scaleEffect(isPlaying ? 1 : 0.4)
                    .rotationEffect(.degrees(isPlaying ? 0 : -90))
                GlyphShape(glyph: .play)
                    .stroke(Z.ink, style: glyphStroke(22 * keySet))
                    .opacity(isPlaying ? 0 : 1)
                    .scaleEffect(isPlaying ? 0.4 : 1)
                    .rotationEffect(.degrees(isPlaying ? 90 : 0))
            }
            .frame(width: 22 * keySet, height: 22 * keySet)
            .frame(width: 44 * keySet, height: 44 * keySet)
            .contentShape(Circle())
            .animation(.spring(response: 0.35, dampingFraction: 0.6), value: isPlaying)
        }
        .buttonStyle(WheelKeyStyle(key: .playPause, pressed: $pressedKey))
        .accessibilityLabel(isPlaying ? "Pause" : "Play")
    }

    private func fire(_ key: WheelKey) {
        // A press always acts, however soon after a turn or during a coast, unless it was
        // really the end of a turn: the same touch turned the wheel and let go over a key.
        guard !turnedThisTouch else { return }
        switch key {
        case .center: onCenter()
        case .previous: onPrevious()
        case .next: onNext()
        case .playPause: onPlayPause()
        case .menu: onMenu()
        }
    }

    // MARK: Turning

    /// How far round the finger is, in radians clockwise from the right, about the wheel's centre.
    private func fingerAngle(_ p: CGPoint) -> Double {
        atan2(Double(p.y - centre.y), Double(p.x - centre.x))
    }

    private var rotation: some Gesture {
        DragGesture(minimumDistance: 6, coordinateSpace: .local)
            .onChanged { g in
                let c = centre
                if drag == nil {
                    let r = hypot(g.startLocation.x - c.x, g.startLocation.y - c.y)
                    let onRing = !isSunk && r > Self.hubRadius * s && r < R + 12
                    drag = Drag(angle: fingerAngle(g.startLocation),
                                time: g.time, ignored: !onRing)
                    if onRing {
                        turnedThisTouch = true
                        engine.haptics.prepare()
                        runClock()
                    }
                }
                guard var t = drag, !t.ignored, !isSunk else { return }

                let a = fingerAngle(g.location)
                if hypot(g.location.x - c.x, g.location.y - c.y) < Self.hubRadius * s {
                    // Over the centre button the wheel holds still (near the middle a small
                    // slide is a big angle). It picks up again from where the finger comes out.
                    // Coming onto it, a part-turned click springs back, so the cursor settles on
                    // its option instead of hanging between two.
                    if !t.overHub { settle() }
                    t.overHub = true
                    t.angle = a
                    t.velocity = 0
                    t.pending = 0
                    t.time = g.time
                    drag = t
                    return
                }
                t.overHub = false
                var d = a - t.angle
                if d > .pi { d -= 2 * .pi } else if d < -.pi { d += 2 * .pi }
                t.angle = a
                t.pending += d
                let dt = g.time.timeIntervalSince(t.time)
                if dt > 0.004 {
                    t.velocity = t.velocity * 0.5 + (t.pending / dt) * 0.5
                    t.pending = 0
                    t.time = g.time
                }
                drag = t

                let u = UnitPoint(x: (g.location.x - edge.rect.minX) / edge.rect.width,
                                  y: (g.location.y - edge.rect.minY) / edge.rect.height)
                withAnimation(.interactiveSpring(response: 0.22, dampingFraction: 0.8)) {
                    touch = u
                    lightPoint = u
                }
                turn(by: d)
                clickOnce()
            }
            .onEnded { g in
                if let t = drag, !t.ignored {
                    let fresh = g.time.timeIntervalSince(t.time) < 0.08
                    let v = fresh ? t.velocity : 0
                    if feel.coasts, abs(v) > Self.flingMinimum, engine.blockedDirection != (v > 0 ? 1 : -1) {
                        engine.coastVelocity = max(-Self.flingMaximum, min(Self.flingMaximum, v))
                        engine.isCoasting = true
                    }
                }
                withAnimation(.spring(response: 0.45, dampingFraction: 0.7)) { touch = nil }
                drag = nil
                touchDown = false       // the finger that turned it has lifted
                runClock()
            }
    }

    /// Every touch on the wheel starts here: it catches a coast, and starts a fresh touch that
    /// hasn't turned anything yet.
    private var catchGesture: some Gesture {
        DragGesture(minimumDistance: 0)
            .onChanged { g in
                if !touchDown {
                    touchDown = true
                    turnedThisTouch = false
                }
                let c = centre
                let onHub = hypot(g.startLocation.x - c.x, g.startLocation.y - c.y) < Self.hubRadius * s
                if engine.isCoasting, !onHub { catchCoast() }
            }
            .onEnded { _ in
                touchDown = false
                restIfStill()
            }
    }

    /// Turns the lettering, and the part-click the arc shows, by `d` radians. Clicks come after.
    private func turn(by d: Double) {
        var still = Transaction()
        still.disablesAnimations = true
        withTransaction(still) {
            follow += d * 180 / .pi
            accum += d
        }
        if feel.cursorFollows {
            withAnimation(Self.following) { publish() }
        } else {
            withTransaction(still) { publish() }
        }
    }

    /// The part-turn the card's cursor shows, -1…1 of a click.
    private func shownTurn() -> Double {
        max(-1, min(1, accum / feel.detent))
    }

    /// Shares the part-turn with the card, where clicks are far apart.
    private func publish() {
        motion?.progress = feel.cursorFollows ? shownTurn() : 0
    }

    /// How far along the turn has to get to click: halfway for options, a full click otherwise.
    private func clickDue() -> Int {
        let x = accum / feel.detent
        if feel.snapsAtHalf { return x > 0.5 ? 1 : x < -0.5 ? -1 : 0 }
        return x >= 1 ? 1 : x <= -1 ? -1 : 0
    }

    /// Plays at most one click a frame from what's been turned: one click, one step, one haptic.
    /// A fast spin banks the rest, and the following frames pay it out.
    private func clickOnce() {
        let detent = feel.detent
        let direction = clickDue()
        guard direction != 0, engine.lastClickFrame != engine.frame else { return }
        engine.lastClickFrame = engine.frame
        var still = Transaction()
        still.disablesAnimations = true

        let result: WheelResult
        if feel.snapsAtHalf {
            // The option changes and the cursor lands on it, turning white on the way. The wheel
            // starts afresh from the new option at once.
            var r = WheelResult.ignored
            withAnimation(Self.landing) {
                r = onRotate(direction)
                if r.moved {
                    accum = 0
                    publish()
                }
            }
            result = r
        } else {
            result = onRotate(direction)
            if result.moved {
                withTransaction(still) {
                    accum -= Double(direction) * detent
                    publish()
                }
            }
        }

        if result.moved { unrested = true }
        switch result {
        case .moved:
            engine.haptics.click(feel.strength)
            engine.blockedDirection = 0
        case .movedToEnd:
            // The last option: its click is the end stop too, so one thud plays, and turning on
            // against the stop adds nothing more.
            engine.isCoasting = false
            hitEnd(direction)
        case .blocked:
            // An end stop: one thud, the coast ends, and the turn past the stop is dropped.
            engine.isCoasting = false
            hitEnd(direction)
            withAnimation(.easeOut(duration: 0.2)) {
                if feel.snapsAtHalf {
                    accum = Double(direction) * min(abs(accum), 0.5 * detent)
                } else {
                    accum = accum.truncatingRemainder(dividingBy: detent)
                }
                publish()
            }
        case .ignored:
            engine.isCoasting = false
            withTransaction(still) {
                if feel.snapsAtHalf {
                    accum = Double(direction) * min(abs(accum), 0.5 * detent)
                } else {
                    accum = accum.truncatingRemainder(dividingBy: detent)
                }
                publish()
            }
        }
    }

    /// The end stop: a thud and a little shake, once per push against it.
    private func hitEnd(_ direction: Int) {
        guard engine.blockedDirection != direction else { return }
        engine.blockedDirection = direction
        bumpCount += 1
        withAnimation(.spring(response: 0.12, dampingFraction: 0.4)) { shake = -Double(direction) * 2.5 }
        withAnimation(.spring(response: 0.45, dampingFraction: 0.35).delay(0.1)) { shake = 0 }
    }

    /// Runs the wheel frame by frame while a finger is on it, it coasts, or clicks are banked.
    private func runClock() {
        guard !engine.clock.isRunning else { return }
        engine.clock.start { dt in
            engine.frame &+= 1
            if engine.isCoasting {
                engine.coastVelocity *= exp(-Self.friction * dt)
                turn(by: engine.coastVelocity * dt)
                if abs(engine.coastVelocity) < Self.coastStop { engine.isCoasting = false }
            }
            clickOnce()
            let banked = clickDue() != 0
            guard drag != nil || engine.isCoasting || banked else {
                settle()
                restIfStill()
                return false
            }
            return true
        }
    }

    /// A finger stops a coasting wheel: one soft haptic, unless a key press plays its own.
    private func catchCoast(felt: Bool = true) {
        engine.isCoasting = false
        if felt {
            caughtAt = .now
            catchCount += 1
        }
        dropBanked()
    }

    /// Tells the screen the wheel is at rest, once per turn: no finger on it, no coast, nothing
    /// banked. A coast caught by a finger rests when that finger lifts.
    private func restIfStill() {
        guard unrested, drag == nil, !touchDown, !engine.isCoasting else { return }
        unrested = false
        onRest()
    }

    /// Ends any coast and forgets clicks not yet played, for a new screen or a new feel.
    private func stopTurning() {
        engine.isCoasting = false
        engine.blockedDirection = 0
        var still = Transaction()
        still.disablesAnimations = true
        withTransaction(still) {
            accum = 0
            motion?.progress = 0
        }
        // The frame loop holds the old screen's feel: start a fresh one if a finger is still on.
        engine.clock.stop()
        if drag != nil { runClock() }
        // Whatever the old screen held back goes now.
        if unrested {
            unrested = false
            onRest()
        }
    }

    private func dropBanked() {
        var still = Transaction()
        still.disablesAnimations = true
        withTransaction(still) {
            accum = accum.truncatingRemainder(dividingBy: feel.detent)
            publish()
        }
    }

    /// Lets a part-turned click spring back, so the volume arc rests on the real value and the
    /// cursor on its option.
    private func settle() {
        engine.blockedDirection = 0
        withAnimation(.easeOut(duration: 0.2)) {
            accum = 0
            publish()
        }
    }
}

/// The wheel's frame-by-frame state, kept out of SwiftUI so it can change every frame.
@MainActor
final class WheelEngine {
    let clock = FrameClock()
    let haptics = WheelHaptics()
    var frame = 0
    var lastClickFrame = -1
    var coastVelocity = 0.0         // radians a second
    var isCoasting = false
    var blockedDirection = 0
}

/// The wheel's clicks, played the moment each step happens, so none are merged.
@MainActor
final class WheelHaptics {
    private let rigid = UIImpactFeedbackGenerator(style: .rigid)
    private let soft = UIImpactFeedbackGenerator(style: .soft)

    func prepare() {
        rigid.prepare()
        soft.prepare()
    }

    func click(_ strength: WheelFeel.Strength) {
        switch strength {
        case .hard: rigid.impactOccurred(intensity: 1.0)
        case .medium: soft.impactOccurred(intensity: 0.75)
        case .soft: soft.impactOccurred(intensity: 0.5)
        }
        prepare()
    }
}

/// Press feedback for the wheel's keys. Reports which key is down so the wheel can rock.
struct WheelKeyStyle: ButtonStyle {
    let key: WheelKey
    @Binding var pressed: WheelKey?
    var scale: CGFloat = 0.92
    var highlight = true

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .background {
                if highlight {
                    Circle().fill(Z.ink.opacity(configuration.isPressed ? 0.08 : 0))
                }
            }
            .scaleEffect(configuration.isPressed ? scale : 1)
            .animation(.spring(response: 0.22, dampingFraction: 0.55), value: configuration.isPressed)
            .onChange(of: configuration.isPressed) { _, down in
                withAnimation(.spring(response: 0.3, dampingFraction: 0.5)) {
                    if down {
                        pressed = key
                    } else if pressed == key {
                        pressed = nil
                    }
                }
            }
    }
}

/// Lettering set once around part of a circle, starting at twelve o'clock and running clockwise.
/// Equatable, so the spinning clock above it doesn't redraw the letters every frame.
struct RingText: View, Equatable {
    let text: String
    let font: Font
    let color: Color
    let tracking: CGFloat
    let radius: CGFloat

    var body: some View {
        Canvas { ctx, size in
            let c = CGPoint(x: size.width / 2, y: size.height / 2)
            let r = Double(radius)
            var theta = -Double.pi / 2
            let limit = theta + 2 * .pi - 0.04
            for ch in text {
                let glyph = ctx.resolve(Text(String(ch)).font(font).foregroundStyle(color))
                let w = Double(glyph.measure(in: CGSize(width: 200, height: 200)).width)
                let advance = (w + Double(tracking)) / r
                if theta + advance > limit { break }
                var layer = ctx
                layer.translateBy(x: c.x, y: c.y)
                layer.rotate(by: .radians(theta + w / 2 / r))
                layer.draw(glyph, at: CGPoint(x: 0, y: -radius), anchor: .bottom)
                theta += advance
            }
        }
    }
}

#Preview {
    @Previewable @State var view: AppView = .play
    @Previewable @State var playing = true
    @Previewable @State var volume = 65
    ZStack {
        AmbientBackground()
        ClickWheel(view: $view, diameter: 340, centerAction: playing ? "PAUSE" : "PLAY",
                   isPlaying: playing, volume: volume, linkStatus: "DEMO", accessibilityValue: "",
                   onRotate: { step in
                       let next = volume + step * 5
                       guard (0...100).contains(next) else { return .blocked }
                       volume = next
                       return .moved
                   },
                   onCenter: { playing.toggle() },
                   onPrevious: {}, onNext: {}, onPlayPause: { playing.toggle() })
    }
    .preferredColorScheme(.dark)
}

/// Places a wheel key between its spot on the wheel and its spot in the expanded mode. A key
/// given in polar terms (degrees clockwise from the right, and a radius) travels round the
/// wheel's centre; one given as points travels straight.
private struct KeySpot: ViewModifier, Animatable {
    enum Spot {
        case polar(Double, CGFloat)
        case point(CGFloat, CGFloat)
    }

    var progress: Double
    let centre: CGPoint
    let from: Spot
    let to: Spot

    var animatableData: Double {
        get { progress }
        set { progress = newValue }
    }

    func body(content: Content) -> some View {
        content.position(place(min(1, max(0, progress))))
    }

    private func place(_ t: Double) -> CGPoint {
        switch (from, to) {
        case let (.polar(a0, r0), .polar(a1, r1)):
            let a = (a0 + (a1 - a0) * t) * .pi / 180
            let r = r0 + (r1 - r0) * t
            return CGPoint(x: centre.x + r * cos(a), y: centre.y + r * sin(a))
        default:
            let p0 = point(from), p1 = point(to)
            return CGPoint(x: p0.x + (p1.x - p0.x) * t, y: p0.y + (p1.y - p0.y) * t)
        }
    }

    private func point(_ spot: Spot) -> CGPoint {
        switch spot {
        case let .point(x, y): CGPoint(x: x, y: y)
        case let .polar(a, r): CGPoint(x: centre.x + r * cos(a * .pi / 180), y: centre.y + r * sin(a * .pi / 180))
        }
    }
}
