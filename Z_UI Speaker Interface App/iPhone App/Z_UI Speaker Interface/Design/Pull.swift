//
//  Pull.swift
//  Z_UI Speaker Interface
//
//  Pulling the card bigger. A pull moves nearly everything on the screen, so what it touches
//  each frame is kept small: its position lives outside the views (`Pull`), only the views that
//  place things by it are built again (`Pulled`), a card reads what changes inside it from the
//  environment (`CardPose`), and the cards out of sight keep still (`CardStrip`).
//

import SwiftUI

/// The card under a finger. How far it's pulled: 0 at rest, 1 pulled, and a little past either
/// end. It has weight: a finger, or letting go, only says where it should be, and a spring takes
/// it there, keeping its speed from one to the other.
///
/// Everything a pull changes is kept here, and read only where it's used, so that a pull never
/// has the whole screen built again. An iPhone Duo's fold is here too: it moves the same things,
/// and can be under way with a pull.
@Observable
final class Pull {
    /// Where it is now.
    private(set) var at: CGFloat
    /// The mode it's in, or since the finger let go, on its way to.
    private(set) var expanded: Bool
    /// The mode it last came to rest in. What can't be seen while the card moves is laid out for
    /// this one, so that work waits until everything is still.
    private(set) var rested: Bool
    /// A finger has it.
    private(set) var held = false
    /// It, or the fold, is on its way somewhere.
    private(set) var moving = false
    /// How far the Duo's layout has gone from open to part folded, 0…1.
    private(set) var folded: CGFloat = 0
    /// The pull bar shows: while the card is touched, and for a moment after.
    private(set) var barShown = LaunchOptions.showGrabber
    /// Counts the changes of mode, for their haptic.
    private(set) var flips = 0
    /// How far a finger has moved the cards sideways, from one to the next.
    var page: CGFloat = 0

    /// The card's size, for telling where on it a touch is.
    @ObservationIgnored var card = CGSize.zero
    /// Between one card and the next, and from one to the next.
    static let gap: CGFloat = 24
    var stride: CGFloat { card.width + Self.gap }
    /// Where it was when the finger took it.
    @ObservationIgnored private(set) var from: CGFloat = 0

    @ObservationIgnored private var touched = false
    @ObservationIgnored private var barHides: Task<Void, Never>?
    @ObservationIgnored private var cardWay: Sprung
    @ObservationIgnored private var foldWay = Sprung(at: 0, spring: fold)
    @ObservationIgnored private let clock = FrameClock()

    /// Behind a finger: about a tenth of a second late at a steady pull, and never past it.
    private static let weight = Spring(response: 0.34, dampingRatio: 1)
    /// Let go: on to one end, with the slightest bounce.
    private static let landing = Spring(response: 0.46, dampingRatio: 0.84)
    private static let fold = Spring(response: 0.5, dampingRatio: 0.86)

    init(at: CGFloat, expanded: Bool) {
        self.at = at
        self.expanded = expanded
        rested = expanded
        cardWay = Sprung(at: at, spring: Self.landing)
    }

    // MARK: The finger

    /// A finger is on the card.
    func touch() {
        guard !touched else { return }
        touched = true
        barHides?.cancel()
        barShown = true
    }

    /// The pull bar stays up while there's something said about it.
    var pointedAt = false {
        didSet { if pointedAt { barHides?.cancel(); barShown = true } else if oldValue, !touched { untouch() } }
    }

    /// It's off again.
    func untouch() {
        touched = false
        barHides?.cancel()
        guard !LaunchOptions.showGrabber, !pointedAt else { return }
        barHides = Task { [weak self] in
            try? await Task.sleep(for: .seconds(1.5))
            guard !Task.isCancelled else { return }
            self?.barShown = false
        }
    }

    /// The finger takes the card, wherever it is.
    func take() {
        from = at
        held = true
    }

    /// The finger has gone `p` from where it took the card, 1 being the whole way.
    func follow(_ p: CGFloat) {
        cardWay.go(to: Self.heldBack(from + p), by: Self.weight)
        run()
    }

    /// Let go, or sent, to one mode or the other. Says whether that's a change.
    @discardableResult func settle(expanded on: Bool, felt: Bool = true, animated: Bool = true) -> Bool {
        let changed = on != expanded
        held = false
        if changed { expanded = on }
        if changed, felt { flips += 1 }
        if animated {
            cardWay.go(to: on ? 1 : 0, by: Self.landing)
        } else {
            cardWay = Sprung(at: on ? 1 : 0, spring: Self.landing)
            at = cardWay.at
        }
        run()
        return changed
    }

    /// The cards out of sight are about to be seen: they're laid out as they'll be.
    func readyAway() {
        if rested != expanded { rested = expanded }
    }

    /// The hinge moved: to 1, part folded, or 0, open.
    func fold(to f: CGFloat, animated: Bool) {
        if animated {
            foldWay.go(to: f, by: Self.fold)
        } else {
            foldWay = Sprung(at: f, spring: Self.fold)
            if folded != f { folded = f }
        }
        run()
    }

    // MARK: Every frame

    private func run() {
        guard !clock.isRunning else { return }
        guard cardWay.moving || foldWay.moving else { return rest() }
        moving = true
        clock.start { [weak self] dt in self?.step(dt) ?? false }
    }

    private func step(_ dt: Double) -> Bool {
        if cardWay.moving { cardWay.step(dt); at = cardWay.at }
        if foldWay.moving { foldWay.step(dt); folded = foldWay.at }
        if cardWay.moving || foldWay.moving { return true }
        rest()
        return false
    }

    private func rest() {
        if moving { moving = false }
        if !held { readyAway() }
    }

    /// Past either end the pull gives less and less.
    private static func heldBack(_ p: CGFloat) -> CGFloat {
        let give: CGFloat = 0.1
        if p > 1 { let over = p - 1; return 1 + give * over / (over + give) }
        if p < 0 { let over = -p; return -give * over / (over + give) }
        return p
    }
}

/// A value on its way to another by a spring, keeping its speed when it's sent elsewhere.
private struct Sprung {
    private(set) var at: CGFloat
    private var aim: CGFloat
    private var speed: CGFloat = 0
    private var spring: Spring

    init(at: CGFloat, spring: Spring) {
        self.at = at
        aim = at
        self.spring = spring
    }

    var moving: Bool { at != aim || speed != 0 }

    mutating func go(to p: CGFloat, by spring: Spring) {
        aim = p
        self.spring = spring
    }

    mutating func step(_ dt: Double) {
        spring.update(value: &at, velocity: &speed, target: aim, deltaTime: dt)
        // Close enough that no edge is a tenth of a pixel off.
        if abs(at - aim) < 0.0001, abs(speed) < 0.002 {
            at = aim
            speed = 0
        }
    }
}

/// What a pull moves. Of the whole screen, only this is built again each frame.
struct Pulled<Content: View>: View {
    let pull: Pull
    /// Given how far the card is pulled, and how far the Duo has folded.
    @ViewBuilder let content: (CGFloat, CGFloat) -> Content

    var body: some View { content(pull.at, pull.folded) }
}

/// A part of the screen with a body of its own: a change in what it reads builds it again and
/// nothing else. The track's position changes four times a second, in the middle of a pull too.
struct Apart<Content: View>: View {
    @ViewBuilder let content: () -> Content

    var body: some View { content() }
}

// MARK: - Inside a card

/// What changes inside a card as it's pulled.
struct CardPose: Equatable {
    /// How far it's pulled, 0…1.
    var lift: CGFloat = 0
    var radii = RectangleCornerRadii(topLeading: Z.cardRadius, bottomLeading: Z.cardRadius,
                                     bottomTrailing: Z.cardRadius, topTrailing: Z.cardRadius)
    /// The room its content keeps from its edges.
    var content = EdgeInsets(top: Z.cardInset, leading: Z.cardInset, bottom: Z.cardInset, trailing: Z.cardInset)
    /// Further in, level with what the system shows over the card's side (the iPhone Duo's
    /// camera and status bar).
    var aside = EdgeInsets()
    /// The top line's: beside the camera, and level with it.
    var head = EdgeInsets()
    /// The same with a button at its end, which needs more room than text does beside the status bar.
    var headButton: EdgeInsets { head + EdgeInsets(top: 0, leading: 0, bottom: 0, trailing: min(8, head.trailing)) }
}

/// Where a card's pose comes from. The environment holds this, which stays the same through a
/// pull, and not the pose: a value there that changes has every view under it check itself again.
struct CardPoses {
    var still = CardPose()
    /// The card in view's, from the pull.
    var moving: (() -> CardPose)?

    /// Its pose now. What reads it in its `body` is built again as it changes, and nothing else is.
    var now: CardPose { moving?() ?? still }
}

extension EnvironmentValues {
    @Entry var cardPose = CardPoses()
}

/// A card: glass in its shape, its content in from its edges. `bare`: the content runs to them.
struct CardFace: ViewModifier {
    var bare = false
    @Environment(\.cardPose) private var poses

    func body(content: Content) -> some View {
        let pose = poses.now
        let shape = UnevenRoundedRectangle(cornerRadii: pose.radii)
        content
            .padding(bare ? EdgeInsets() : pose.content)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .clipShape(shape)
            .glassEffect(.regular, in: shape)
    }
}

/// In from the card's edges, by a part of its pose.
struct PosePadding: ViewModifier {
    let part: KeyPath<CardPose, EdgeInsets>
    @Environment(\.cardPose) private var poses

    func body(content: Content) -> some View { content.padding(poses.now[keyPath: part]) }
}

/// Runs `action` as the card leaves its resting place, and as it's back there.
struct OnLeavingRest: ViewModifier {
    let action: () -> Void
    @Environment(\.cardPose) private var poses

    func body(content: Content) -> some View {
        content.onChange(of: poses.now.lift == 0) { action() }
    }
}

// MARK: - The strip of cards

/// The strip, moved sideways by a finger.
struct CardStrip<Cards: View>: View {
    let pull: Pull
    let showing: AppView
    /// The card's size once the pull has settled.
    let settled: CGSize?
    @ViewBuilder let cards: Cards

    var body: some View {
        StripLayout(page: CGFloat(showing.rawValue), drag: pull.page, showing: showing.rawValue, settled: settled) { cards }
    }
}

/// The cards side by side, the one at `page` in view. That one is as big as the strip. The others
/// can't be seen while it's pulled, so they stay the size they'll have once it has settled.
private struct StripLayout: Layout {
    var page: CGFloat
    /// How far a finger has moved the strip.
    var drag: CGFloat
    var showing: Int
    var settled: CGSize?

    var animatableData: AnimatablePair<CGFloat, CGFloat> {
        get { AnimatablePair(page, drag) }
        set { page = newValue.first; drag = newValue.second }
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        proposal.replacingUnspecifiedDimensions()
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (i, card) in subviews.enumerated() {
            let size = i == showing ? bounds.size : settled ?? bounds.size
            card.place(at: CGPoint(x: bounds.minX + (CGFloat(i) - page) * (bounds.width + Pull.gap) + drag, y: bounds.minY),
                       anchor: .topLeading, proposal: ProposedViewSize(size))
        }
    }
}

/// One card of the strip. `away`, it takes the settled pose instead of the pull's.
struct StripCard: ViewModifier {
    let away: Bool
    let settled: CardPose
    @Environment(\.cardPose) private var poses

    func body(content: Content) -> some View {
        content
            .environment(\.cardPose, away ? CardPoses(still: settled) : poses)
            .transaction(value: settled) { if away { $0.animation = nil } }
            .allowsHitTesting(!away)
            .accessibilityHidden(away)
    }
}

/// What the strip does with a pull besides being pulled: its haptic, and VoiceOver's way to do it.
struct PullActions: ViewModifier {
    let pull: Pull
    let set: (Bool) -> Void

    func body(content: Content) -> some View {
        content
            .sensoryFeedback(.impact(flexibility: .soft, intensity: 0.9), trigger: pull.flips)
            .accessibilityAction(named: pull.expanded ? "Shrink card" : "Expand card") { set(!pull.expanded) }
    }
}

/// The pull bar: like a sheet's grabber, at the card's foot, or at the trailing edge of a card
/// pulled sideways (the Duo in landscape). It shows while the card is touched, and for a moment
/// after.
struct PullBar: View {
    let pull: Pull
    let axis: Axis

    var body: some View {
        Capsule()
            .fill(Z.ink.opacity(pull.pointedAt ? 1 : pull.held ? 0.7 : 0.4))
            .frame(width: axis == .vertical ? 36 : 5, height: axis == .vertical ? 5 : 36)
            .padding(axis == .vertical ? .bottom : .trailing, 6)
            .opacity(pull.barShown || pull.held ? 1 : 0)
            .animation(.easeOut(duration: 0.25), value: pull.barShown)
            .animation(.easeOut(duration: 0.15), value: pull.held)
            .geometryGroup()        // it fades: its place is the card's, with no animation of its own
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }
}
