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
    /// them: for a wheel as wide as the screen, where beyond the ends is off the screen.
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
    var keySpread: Double = 30
    /// In the expanded mode, how far out sideways from the wheel's centre the arc's labels may
    /// reach (in the wheel's own points, before it grows) and still be on the screen.
    var arcLabelRoom: CGFloat = .infinity
    // The Duo's wheels (see `Duo`):
    /// The size of the keys, strokes and lettering against a 316-point wheel's, where it isn't
    /// the wheel's own: a sunk wheel grows far more than its keys do.
    var detail: CGFloat? = nil
    /// How far round the volume arc goes, in degrees, centred on the top.
    var arcSpan: Double = 100
    /// How many times the finger's turn the wheel counts: on a big wheel with a shorter arc, so
    /// the arc's lit end still keeps up with the finger.
    var turnGain: Double = 1
    /// The keys' glyphs are turned by this many degrees: upright on a wheel that's turned.
    var glyphTurn: Double = 0
    /// The lettering is set for a wheel this size and scaled, so it isn't set again every frame
    /// while the wheel grows.
    var restDiameter: CGFloat? = nil
    /// The keys' places, in the wheel's own points, in place of their usual ones.
    var keySpots: KeySpots? = nil
    /// The wheel flattened into a band down the screen's side.
    var band: Band? = nil
    var onRotate: (Int) -> WheelResult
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

    private struct MenuTouch {
        var start: Date
        var moved = false
    }

    struct KeySpots {
        var previous: CGPoint
        var next: CGPoint
        var play: CGPoint
    }

    /// The band: `body` wide at the right of a view `size` big, its right corners `top` and
    /// `bottom` round (the display's). The volume line runs from `lineBottom` up to `lineTop`
    /// beside it; the keys sit at the heights given.
    struct Band {
        var size: CGSize
        var body: CGFloat
        var top: CGFloat
        var bottom: CGFloat
        var lineTop: CGFloat
        var lineBottom: CGFloat
        var next: CGFloat
        var play: CGFloat
        var previous: CGFloat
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

    // Volume arc, across the top: 100° for 0–100%.
    private static let volumeStart = -140.0
    private static let volumeEnd = -40.0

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

    private var s: CGFloat { detail ?? diameter / 316 }
    private var R: CGFloat { diameter / 2 }
    private var arcRadius: CGFloat { R + 14 * s }
    /// Rocking and shaking, less on a wheel much bigger than its keys, where the same angle
    /// would swing its edge a long way.
    private var calm: Double { Double(min(1, s * 316 / diameter)) }
    /// The square the volume arc is drawn in, centred on the wheel.
    private var arcLayer: CGFloat { diameter + 64 * s }
    /// The open menu: a capsule whose round ends sit exactly over the skip buttons.
    private var menuWidth: CGFloat { diameter - 44 * s }
    private var menuHeight: CGFloat { 78 * s }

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

    /// The round wheel with its arc's band on top, or the flat band.
    @ViewBuilder private var shaped: some View {
        if let band {
            bandWheel(band)
        } else {
            wheel
                .frame(width: diameter, height: diameter)
                .padding(.top, 22 * s)
                .frame(width: diameter + 8 * s)
        }
    }

    // MARK: Volume arc

    private var volumeArc: some View {
        let a0 = -90 - arcSpan / 2
        let a1 = -90 + arcSpan / 2
        // Between clicks the arc follows the wheel, so its end turns exactly as far as the wheel.
        let between = volumeLive ? accum / feel.detent * volumePerClick : 0
        let shown = min(100, max(0, Double(volume) + between))
        let lit = a0 + (a1 - a0) * shown / 100
        let digits = String(volume)
        let readout = "VOL " + String(repeating: " ", count: max(0, 3 - digits.count)) + digits + "%"
        let labelRadius = arcLabelsInward ? arcRadius + 12 * s : arcRadius
        return ZStack {
            ArcShape(radius: arcRadius, start: a0, end: a1)
                .stroke(Z.ink.opacity(0.09), style: StrokeStyle(lineWidth: 3 * s, lineCap: .round))

            // The lit strokes never animate a volume change: they sit where the wheel puts them.
            Group {
                // Glow under the lit part, stronger while the volume moves. Gone when greyed out.
                ArcShape(radius: arcRadius, start: a0, end: lit)
                    .stroke(Z.ink.opacity(volumeActive ? 0.8 : 0.42),
                            style: StrokeStyle(lineWidth: (volumeActive ? 8 : 5) * s, lineCap: .round))
                    .blur(radius: (volumeActive ? 8 : 5) * s)
                    .opacity(volumeLive ? 1 : 0)

                ArcShape(radius: arcRadius, start: a0, end: lit)
                    .stroke(AngularGradient(colors: [Z.ink.opacity(0.4), Z.ink], center: .center,
                                            startAngle: .degrees(a0), endAngle: .degrees(max(lit, a0 + 1))),
                            style: StrokeStyle(lineWidth: 3 * s, lineCap: .round))
                    .opacity(volumeLive ? 1 : 0)
                ArcShape(radius: arcRadius, start: a0, end: lit)
                    .stroke(Z.dim.opacity(0.45), style: StrokeStyle(lineWidth: 3 * s, lineCap: .round))
                    .opacity(volumeLive ? 0 : 1)
            }
            .animation(nil, value: volume)

            // Expanded, the grown wheel would carry the labels off the screen's sides: they slide
            // up along the arc, toward the top, until they're back on.
            let lift = labelLift(radius: labelRadius) * e
            ArcLabel(text: readout, radius: labelRadius,
                     angle: arcLabelsInward ? a0 + 1 : a0 - 3, anchor: arcLabelsInward ? .start : .end, side: .top,
                     color: volumeLive && volumeActive ? Z.ink : Z.dim)
                .opacity(volumeLive ? 1 : 0.55)
                .rotationEffect(.degrees(lift))
            ArcLabel(text: "TAS5825M", radius: labelRadius,
                     angle: arcLabelsInward ? a1 - 1 : a1 + 3, anchor: arcLabelsInward ? .end : .start, side: .top,
                     color: Z.dim)
                .opacity(volumeLive ? 1 : 0.55)
                .rotationEffect(.degrees(-lift))
        }
        .animation(.easeOut(duration: 0.25), value: volumeActive)
        .animation(.easeOut(duration: 0.25), value: volumeLive)
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    /// How many degrees the arc's labels move up toward the top so their outer ends, which start
    /// a degree in from the arc's ends, stay within `arcLabelRoom` of the centre sideways.
    private func labelLift(radius: CGFloat) -> Double {
        guard arcLabelRoom.isFinite else { return 0 }
        let outer = radius + 6 * s                       // the letters' outer edge
        let fromTop = arcSpan / 2 - 1                    // where the labels start: 49° from the top
        let allowed = asin(min(1, Double(arcLabelRoom / outer))) * 180 / .pi
        return max(0, fromTop - allowed)
    }

    // MARK: Wheel

    private var wheel: some View {
        ZStack {
            dial
            visual
        }
        .frame(width: diameter, height: diameter)
        .contentShape(Circle())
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
        ZStack {
            // Body: the design's dark radial gradient with its inner highlight and shade.
            Circle()
                .fill(baseGradient
                    .shadow(.inner(color: .white.opacity(0.22), radius: 6 * s, y: 2 * s))
                    .shadow(.inner(color: Z.shade(0.65, light: 0.14), radius: 10 * s, y: -8 * s)))
                .shadow(color: Z.shade(0.75, light: 0.16), radius: 25 * s, y: 24 * s)

            touchLight

            // The glass face, inside the bezel. Interactive: it flexes and glows under touch.
            Color.clear
                .glassEffect(.clear.interactive(), in: .circle)
                .padding(6 * s)

            Circle()
                .strokeBorder(Z.rim.opacity(0.85), lineWidth: 6 * s)

            lettering

            logoKey
                .position(x: diameter / 2, y: 55 * s)
                .opacity(1 - e)
                .allowsHitTesting(e < 0.5)
            if let spots = keySpots {
                key(.previous, glyph: sideKeys == .tracks ? .back : .left, label: sideLabel(previous: true))
                    .opacity(menuOpen && e < 0.5 ? 0 : 1)
                    .position(spots.previous)
                key(.next, glyph: sideKeys == .tracks ? .forward : .right, label: sideLabel(previous: false))
                    .opacity(menuOpen && e < 0.5 ? 0 : 1)
                    .position(spots.next)
                playKey
                    .position(spots.play)
            } else {
                // The side keys travel round the wheel; play rises straight up through the
                // centre as the centre fades, to where the mark was.
                let centre = CGPoint(x: R, y: R)
                let side = R - Self.sideKeyInset * s
                key(.previous, glyph: sideKeys == .tracks ? .back : .left, label: sideLabel(previous: true))
                    .opacity(menuOpen && e < 0.5 ? 0 : 1)
                    .modifier(KeySpot(progress: e, centre: centre,
                                      from: .polar(180, R - 48 * s), to: .polar(270 - keySpread, side)))
                key(.next, glyph: sideKeys == .tracks ? .forward : .right, label: sideLabel(previous: false))
                    .opacity(menuOpen && e < 0.5 ? 0 : 1)
                    .modifier(KeySpot(progress: e, centre: centre,
                                      from: .polar(0, R - 48 * s), to: .polar(-90 + keySpread, side)))
                playKey
                    .modifier(KeySpot(progress: e, centre: centre,
                                      from: .point(diameter / 2, diameter - 48 * s),
                                      to: .point(diameter / 2, Self.playKeyInset * s)))
            }

            centerMenu
                .opacity(1 - e)
                .scaleEffect(1 - 0.25 * e)
                .allowsHitTesting(e < 0.5)
        }
        .frame(width: diameter, height: diameter)
        // The arc is part of the wheel: it rocks, tilts and shakes with it.
        .background { volumeArc.frame(width: arcLayer, height: arcLayer) }
        .rotationEffect(.degrees(shake * calm))
        .scaleEffect(pressedKey == .center ? 0.985 : 1)
        .rotation3DEffect(tilt.angle, axis: tilt.axis, perspective: 0.6)
    }

    /// The lettering round the face, turning while music plays. Set for `restDiameter` if
    /// there is one, and scaled to the wheel.
    private var lettering: some View {
        let base = restDiameter ?? diameter
        let bs = restDiameter.map { $0 / 316 } ?? s
        let scale = (base - 20 * bs) / 300
        return TimelineView(.animation(paused: reduceMotion || !(isPlaying || spinCoasting))) { ctx in
            RingText(text: Self.ringText,
                     font: ZFont.orbitron(8.5 * scale),
                     color: Z.ring,
                     tracking: 2 * scale,
                     radius: 134 * scale)
                .equatable()
                .padding(10 * bs)
                .rotationEffect(.degrees(spinAngle(at: ctx.date)))
        }
        .frame(width: base, height: base)
        .scaleEffect(diameter / base)
        .rotationEffect(.degrees(follow))
        // A wheel that grows far past its size (the Duo's) loses it sooner, before it's huge.
        .opacity(restDiameter == nil ? 1 - e : max(0, 1 - 2.5 * e))
        .allowsHitTesting(false)
    }

    private var baseGradient: RadialGradient {
        RadialGradient(stops: [
            .init(color: Color(dark: 0xFFFFFF, 0.14, light: 0xFFFFFF, 1), location: 0),
            .init(color: Color(dark: 0x131113, 0.92, light: 0xEEECEE, 0.96), location: 0.58),
            .init(color: Color(dark: 0x0A090A, 0.98, light: 0xDCDADC, 0.98), location: 1),
        ], center: UnitPoint(x: 0.3, y: 0.25), startRadius: 0, endRadius: 1.026 * diameter)
    }

    /// A soft light that follows your finger around the glass.
    private var touchLight: some View {
        Circle()
            .fill(RadialGradient(colors: [Color(dark: 0xFFFFFF, 0.14, light: 0x000000, 0.07), .clear],
                                 center: .center, startRadius: 0, endRadius: diameter * 0.36))
            .frame(width: diameter * 0.72, height: diameter * 0.72)
            .position(x: lightPoint.x * diameter, y: lightPoint.y * diameter)
            .opacity(touch == nil ? 0 : 1)
            .frame(width: diameter, height: diameter)
            .clipShape(Circle())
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
            VStack(spacing: 13 * s) {
                miniMenu
                Text(centerAction)
                    .font(ZFont.orbitron(13 * s))
                    .tracking(1.8 * s)
                    .foregroundStyle(Z.ink)
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
                    .contentTransition(.numericText())
            }
            .padding(.top, 2.4 * s)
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
                        .font(ZFont.mono(12 * s, v == view ? .medium : .regular))
                        .foregroundStyle(Z.ink.mix(with: Z.page, by: pick.lit(v.rawValue)))
                        .frame(width: menuWidth / 4, height: menuHeight)
                }
            }
            .modifier(SlotLens(pick, count: AppView.allCases.count, inset: 6 * s))
            .background { SlotHighlight(pick, count: AppView.allCases.count, inset: 6 * s) }
            .frame(width: menuWidth, height: menuHeight)
            .animation(Self.landing, value: view)
            .opacity(menuOpen ? 1 : 0)
            .scaleEffect(menuOpen ? 1 : 0.5)
        }
        .frame(width: menuOpen ? menuWidth : Self.hubSize * s, height: menuOpen ? menuHeight : Self.hubSize * s)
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
                    .font(.system(size: 10 * s, weight: .semibold))
                    .foregroundStyle(on ? Z.page : Z.muted)
                    .frame(width: 23 * s, height: 20.4 * s)
                    .background {
                        if on {
                            Capsule()
                                .fill(Z.ink)
                                .padding(2.4 * s)
                                .matchedGeometryEffect(id: "mini", in: menuSpace)
                        }
                    }
            }
        }
        .padding(2.4 * s)
        .animation(.snappy(duration: 0.26), value: view)
        .background(Capsule().fill(Z.ink.opacity(0.08)))
        .overlay(Capsule().strokeBorder(Z.ink.opacity(0.14), lineWidth: 0.9 * s))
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
                let f = Double((g.location.x - (R - menuWidth / 2)) / (menuWidth / 4)) - 0.5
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
        let slot = Int(((x - (R - menuWidth / 2)) / (menuWidth / 4)).rounded(.down))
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
            let mark = VStack(spacing: 5 * s) {
                TriangulateLogo()
                    .fill(Z.ink, style: FillStyle(eoFill: true))
                    .frame(width: 21 * s, height: 21 * s / TriangulateLogo.aspect)
                Text(linkStatus)
                    .font(ZFont.mono(7 * s, .medium))
                    .tracking(1.4 * s)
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
                            .shadow(color: Z.ink.opacity(0.6 * glow), radius: 6 * s)
                    } animation: { _ in .easeInOut(duration: 1.1) }
                } else {
                    mark
                        .opacity(linked ? 1 : 0.5)
                        .shadow(color: Z.ink.opacity(linked ? 0.6 : 0), radius: 6 * s)
                }
            }
            .animation(.easeOut(duration: 0.4), value: linkStatus)
            .frame(width: 66 * s, height: 46 * s)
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
                    .stroke(Z.ink, style: glyphStroke(20 * s))
                    .frame(width: 20 * s, height: 20 * s)
                    .id(glyph)
                    .transition(.blurReplace)
            }
            .animation(.easeOut(duration: 0.2), value: glyph)
            .rotationEffect(.degrees(glyphTurn))
            .frame(width: 44 * s, height: 44 * s)
            .contentShape(Circle())
        }
        .buttonStyle(WheelKeyStyle(key: key, pressed: $pressedKey))
        .accessibilityLabel(label)
    }

    private var playKey: some View {
        Button { fire(.playPause) } label: {
            ZStack {
                GlyphShape(glyph: .pause)
                    .stroke(Z.ink, style: glyphStroke(22 * s))
                    .opacity(isPlaying ? 1 : 0)
                    .scaleEffect(isPlaying ? 1 : 0.4)
                    .rotationEffect(.degrees(isPlaying ? 0 : -90))
                GlyphShape(glyph: .play)
                    .stroke(Z.ink, style: glyphStroke(22 * s))
                    .opacity(isPlaying ? 0 : 1)
                    .scaleEffect(isPlaying ? 0.4 : 1)
                    .rotationEffect(.degrees(isPlaying ? 90 : 0))
            }
            .frame(width: 22 * s, height: 22 * s)
            .rotationEffect(.degrees(glyphTurn))
            .frame(width: 44 * s, height: 44 * s)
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

    // MARK: Band

    /// The wheel flattened into a band down the screen's right edge: its rim and glass face
    /// run straight down, its right corners the display's, and the volume arc is a line beside
    /// it that fills upward. Next, play and previous sit one above another. Slide a finger up
    /// the band to turn it clockwise.
    private func bandWheel(_ b: Band) -> some View {
        let x0 = b.size.width - b.body
        let shape = UnevenRoundedRectangle(topLeadingRadius: 0, bottomLeadingRadius: 0,
                                           bottomTrailingRadius: b.bottom, topTrailingRadius: b.top)
        let face = UnevenRoundedRectangle(topLeadingRadius: 0, bottomLeadingRadius: 0,
                                          bottomTrailingRadius: max(0, b.bottom - 6 * s),
                                          topTrailingRadius: max(0, b.top - 6 * s))
        let keyX = x0 + 6 * s + (b.body - 6 * s) / 2
        return ZStack(alignment: .topLeading) {
            dial
            ZStack {
                shape
                    .fill(LinearGradient(stops: [
                        .init(color: Color(dark: 0x0A090A, 0.98, light: 0xDCDADC, 0.98), location: 0),
                        .init(color: Color(dark: 0x131113, 0.92, light: 0xEEECEE, 0.96), location: 0.45),
                        .init(color: Color(dark: 0xFFFFFF, 0.1, light: 0xFFFFFF, 1), location: 1),
                    ], startPoint: .leading, endPoint: .trailing)
                    .shadow(.inner(color: .white.opacity(0.22), radius: 6 * s, x: 2 * s))
                    .shadow(.inner(color: Z.shade(0.65, light: 0.14), radius: 10 * s, x: -8 * s)))
                    .shadow(color: Z.shade(0.75, light: 0.16), radius: 25 * s, x: -12 * s)
                Color.clear
                    .glassEffect(.clear.interactive(), in: face)
                    .padding(6 * s)
                shape
                    .strokeBorder(Z.rim.opacity(0.85), lineWidth: 6 * s)
            }
            .frame(width: b.body, height: b.size.height)
            .offset(x: x0)

            bandLine(b)

            key(.next, glyph: sideKeys == .tracks ? .forward : .right, label: sideLabel(previous: false))
                .position(x: keyX, y: b.next)
            playKey
                .position(x: keyX, y: b.play)
            key(.previous, glyph: sideKeys == .tracks ? .back : .left, label: sideLabel(previous: true))
                .position(x: keyX, y: b.previous)
        }
        .frame(width: b.size.width, height: b.size.height)
        .offset(y: shake * 1.5)
        .contentShape(Rectangle())
        .coordinateSpace(.named(Self.space))
        .simultaneousGesture(rotation)
        .simultaneousGesture(catchGesture)
    }

    /// The volume arc, straightened: a line beside the band, lit from the bottom. Its labels
    /// sit beside its ends, reading up, as the arc's do over its ends.
    private func bandLine(_ b: Band) -> some View {
        let x = b.size.width - b.body - 14 * s
        let height = b.size.height
        let between = volumeLive ? accum / feel.detent * volumePerClick : 0
        let shown = min(100, max(0, Double(volume) + between))
        let lit = b.lineBottom - (b.lineBottom - b.lineTop) * CGFloat(shown / 100)
        let digits = String(volume)
        let readout = "VOL " + String(repeating: " ", count: max(0, 3 - digits.count)) + digits + "%"
        let letter = ArcLabel.advance(size: 10, weight: .regular) + 1
        let labelX = x - 12 * s
        func line(to end: CGFloat) -> Path {
            Path { p in
                p.move(to: CGPoint(x: x, y: b.lineBottom))
                p.addLine(to: CGPoint(x: x, y: end))
            }
        }
        func label(_ text: String) -> some View {
            Text(text)
                .font(ZFont.mono(10))
                .tracking(1)
                .lineLimit(1)
                .fixedSize()
                .contentTransition(.numericText())
                .rotationEffect(.degrees(-90))
        }
        return ZStack(alignment: .topLeading) {
            line(to: b.lineTop)
                .stroke(Z.ink.opacity(0.09), style: StrokeStyle(lineWidth: 3 * s, lineCap: .round))
            Group {
                line(to: lit)
                    .stroke(Z.ink.opacity(volumeActive ? 0.8 : 0.42),
                            style: StrokeStyle(lineWidth: (volumeActive ? 8 : 5) * s, lineCap: .round))
                    .blur(radius: (volumeActive ? 8 : 5) * s)
                    .opacity(volumeLive ? 1 : 0)
                line(to: lit)
                    .stroke(LinearGradient(colors: [Z.ink.opacity(0.4), Z.ink],
                                           startPoint: UnitPoint(x: 0.5, y: b.lineBottom / height),
                                           endPoint: UnitPoint(x: 0.5, y: min(lit, b.lineBottom - 1) / height)),
                            style: StrokeStyle(lineWidth: 3 * s, lineCap: .round))
                    .opacity(volumeLive ? 1 : 0)
                line(to: lit)
                    .stroke(Z.dim.opacity(0.45), style: StrokeStyle(lineWidth: 3 * s, lineCap: .round))
                    .opacity(volumeLive ? 0 : 1)
            }
            .animation(nil, value: volume)

            label(readout)
                .foregroundStyle(volumeLive && volumeActive ? Z.ink : Z.dim)
                .position(x: labelX, y: b.lineBottom - 2 - letter * CGFloat(readout.count) / 2)
            label("TAS5825M")
                .foregroundStyle(Z.dim)
                .position(x: labelX, y: b.lineTop + 2 + letter * 8 / 2)
        }
        .opacity(volumeLive ? 1 : 0.55)
        .frame(width: b.size.width, height: height)
        .animation(.easeOut(duration: 0.25), value: volumeActive)
        .animation(.easeOut(duration: 0.25), value: volumeLive)
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    // MARK: Turning

    /// The band's whole line is the arc's 100°.
    private static let bandTurn = (volumeEnd - volumeStart) * .pi / 180

    /// How far round the finger is, in radians clockwise from the right, about the wheel's
    /// centre; on the band, how far up it is, the line's length being the arc's angle.
    private func fingerAngle(_ p: CGPoint) -> Double {
        if let band {
            return -Double(p.y) * Self.bandTurn / Double(max(1, band.lineBottom - band.lineTop))
        }
        return atan2(p.y - R, p.x - R)
    }

    private var rotation: some Gesture {
        DragGesture(minimumDistance: 6, coordinateSpace: .local)
            .onChanged { g in
                let c = CGPoint(x: R, y: R)
                if drag == nil {
                    let r = hypot(g.startLocation.x - c.x, g.startLocation.y - c.y)
                    let onRing = band != nil || (r > Self.hubRadius * s && r < R + 12)
                    drag = Drag(angle: fingerAngle(g.startLocation),
                                time: g.time, ignored: !onRing)
                    if onRing {
                        turnedThisTouch = true
                        engine.haptics.prepare()
                        runClock()
                    }
                }
                guard var t = drag, !t.ignored else { return }

                let a = fingerAngle(g.location)
                if band == nil, hypot(g.location.x - c.x, g.location.y - c.y) < Self.hubRadius * s {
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
                d *= turnGain
                t.pending += d
                let dt = g.time.timeIntervalSince(t.time)
                if dt > 0.004 {
                    t.velocity = t.velocity * 0.5 + (t.pending / dt) * 0.5
                    t.pending = 0
                    t.time = g.time
                }
                drag = t

                if band == nil {
                    let u = UnitPoint(x: g.location.x / diameter, y: g.location.y / diameter)
                    withAnimation(.interactiveSpring(response: 0.22, dampingFraction: 0.8)) {
                        touch = u
                        lightPoint = u
                    }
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
                let c = CGPoint(x: R, y: R)
                let onHub = band == nil && hypot(g.startLocation.x - c.x, g.startLocation.y - c.y) < Self.hubRadius * s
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
