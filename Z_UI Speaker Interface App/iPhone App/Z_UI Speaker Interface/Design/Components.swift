//
//  Components.swift
//  Z_UI Speaker Interface
//
//  Small pieces shared by every screen, all taken from the design.
//

import SwiftUI

/// Uppercase monospace label above each screen ("NOW PLAYING").
struct Kicker: View {
    let text: String
    init(_ text: String) { self.text = text }

    var body: some View {
        Text(text.uppercased())
            .font(ZFont.mono(10))
            .tracking(0.8)
            .foregroundStyle(Z.muted)
    }
}

/// The glowing status dot. Filled = live; ring = idle; pulses while waiting.
struct StatusDot: View {
    var on: Bool
    var dark = false
    var pulsing = false

    var body: some View {
        let ink: Color = dark ? Z.page : Z.ink
        let dot = Circle()
            .fill(on ? ink : .clear)
            .overlay(Circle().strokeBorder(on ? .clear : (dark ? Z.page.opacity(0.5) : Z.dim), lineWidth: 1))
            .frame(width: 6, height: 6)
            .shadow(color: on && !dark ? Z.ink.opacity(0.8) : .clear, radius: 4)
            .scaleEffect(on ? 1 : 0.85)
        // The pulse is attached only while it pulses. A phase animator keeps cycling even
        // through a single phase, animating 1 to 1 forever and redrawing every frame.
        Group {
            if pulsing {
                dot.phaseAnimator([0.3, 1.0]) { dot, phase in
                    dot.opacity(phase)
                } animation: { _ in .easeInOut(duration: 0.7) }
            } else {
                dot
            }
        }
        .animation(.spring(response: 0.3, dampingFraction: 0.5), value: on)
    }
}

/// The design's row of thin ticks (45 by default) used for progress, volume and power.
struct TickRow: View {
    /// Ticks in a row: the Now Playing card's track, the Mode card's power.
    static let standard = 45
    var total = TickRow.standard
    var lit: Int
    /// Flip this to make the ticks ripple left to right instead of snapping.
    var cascade = false
    /// Off for a live reading that changes several times a second: its ticks change in place.
    /// Easing every change would keep the row animating, and the phone working, nonstop.
    var animated = true
    /// How much of a list's white cursor sits under the row, 0–1: the ticks darken to match its
    /// text, or the lit ones would vanish into it.
    var onCursor = 0.0
    /// One more tick that's lit by itself, past the others: a peak.
    var mark: Int? = nil

    var body: some View {
        let active = Z.tickActive.mix(with: Z.page, by: onCursor)
        let idle = Z.tickIdle.mix(with: Z.page.opacity(0.3), by: onCursor)
        HStack(spacing: 0) {
            ForEach(0..<total, id: \.self) { i in
                let on = i < lit || i == mark
                RoundedRectangle(cornerRadius: 1)
                    .fill(on ? active : idle)
                    .frame(width: 2, height: on ? 10 : 8)
                    .animation(.easeOut(duration: 0.25).delay(Double(i) * 0.005), value: cascade)
                    .animation(animated ? .easeOut(duration: 0.15) : nil, value: on)
                if i < total - 1 { Spacer(minLength: 0) }
            }
        }
        .frame(height: 12)
    }
}

/// An iPod-style menu row. The cursor is a white pill that slides between rows.
struct MenuRow<Trailing: View>: View {
    let title: String
    /// How much of the white cursor sits under this row, 0–1. Its text darkens to match.
    let lit: Double
    var enabled = true
    var dot: Bool? = nil
    @ViewBuilder let trailing: Trailing

    var body: some View {
        HStack(spacing: 10) {
            if let dot {
                StatusDot(on: dot, dark: lit > 0.5)
            }
            Text(title)
                .lineLimit(1)
                .font(ZFont.inter(15, .medium))
                .foregroundStyle((enabled ? Z.ink : Z.dim).mix(with: Z.page, by: lit))
            Spacer(minLength: 8)
            trailing
                .font(ZFont.small(11))
                .foregroundStyle(Z.muted.mix(with: Z.page.opacity(0.65), by: lit))
        }
        .padding(.horizontal, Z.rowTextInset)
        // A fixed height: the card's corner radius is worked out from it.
        .frame(height: Z.rowHeight)
        .contentShape(.capsule)
    }
}

/// A small on/off switch for a menu row's trailing side. Its knob sits inset evenly inside the
/// track, so the two are concentric. It inverts with the row's text under the white cursor.
struct MiniSwitch: View {
    let on: Bool
    /// How much of the white cursor sits under the row, 0–1.
    var lit: Double = 0

    var body: some View {
        let ink = Z.ink.mix(with: Z.page, by: lit)
        let page = Z.page.mix(with: Z.ink, by: lit)
        Capsule()
            .fill(ink.opacity(on ? 1 : 0.1))
            .overlay(Capsule().strokeBorder(ink.opacity(on ? 0 : 0.3), lineWidth: 1))
            .overlay(alignment: on ? .trailing : .leading) {
                Circle()
                    .fill(on ? page : ink.opacity(0.75))
                    .padding(Self.inset)
            }
            .frame(width: 32, height: Self.height)
            .accessibilityHidden(true)
    }

    private static let height: CGFloat = 18
    private static let inset: CGFloat = 2.5
}

/// A list's cursor: where it sits, in rows, and how far the wheel has pulled it off its row.
struct RowCursor {
    /// In rows: the chosen row plus the wheel's part-turn, held back past the first and last.
    let position: Double
    /// White on its row; turns to glass as the wheel pulls it toward the next one, fully a sixth
    /// of the way there.
    let glass: Double

    init(cursor: Int, progress: Double, rows: ClosedRange<Int>) {
        var p = Double(cursor) + Self.pull(progress)
        let lo = Double(rows.lowerBound), hi = Double(rows.upperBound)
        if p < lo { p = lo - (lo - p) * 0.2 }
        if p > hi { p = hi + (p - hi) * 0.2 }
        position = p
        // Only the wheel's pull turns it to glass, as soon as the wheel moves. A tap glides it
        // there white.
        let raw = Double(cursor) + progress
        let held = raw < lo ? lo - (lo - raw) * 0.2 : raw > hi ? hi + (raw - hi) * 0.2 : raw
        glass = min(1, 2 * sin(.pi * min(0.5, abs(held - Double(cursor)))))
    }

    /// How far the cursor has moved off its option for the wheel's part-turn `x` (in clicks):
    /// slowly at first, as if its option held on to it, then faster, to arrive halfway across
    /// just as the wheel clicks and it jumps the rest. Near its option it moves at about a third
    /// of the wheel's pace; at the jump, about one and a half times.
    static func pull(_ x: Double) -> Double {
        let u = abs(x) / 0.5                          // 1 at the jump
        let f = u <= 1 ? 0.35 * u + 0.65 * u * u : 1 + (u - 1) * 1.65
        return (x < 0 ? -0.5 : 0.5) * f
    }

    /// How much white sits under row `i`.
    func lit(_ i: Int) -> Double {
        (1 - glass) * max(0, 1 - abs(Double(i) - position))
    }

    private init(position: Double, glass: Double) {
        self.position = position
        self.glass = glass
    }

    /// The same cursor in a list with a row-tall gap after `row` (a separator): rows past it
    /// sit one further down. Between `row` and the next, the cursor crosses the gap too, so
    /// it goes twice as fast there and lands on the far side.
    func skippingGap(after row: Int) -> RowCursor {
        let r = Double(row)
        let p = position <= r ? position : position >= r + 1 ? position + 1 : r + 2 * (position - r)
        return RowCursor(position: p, glass: glass)
    }
}

/// The cursor behind a list's chosen row: a row-sized pill, white on its row. Between the
/// wheel's clicks it moves toward the next row with the wheel and turns into white-tinted
/// glass; when the wheel clicks it lands on the new row and turns white again. It never changes
/// size. The rows sit on top of it, their text drawn only once, and `CursorLens` bends that
/// text where the glass is.
struct CursorHighlight: View, Animatable {
    var position: Double
    var glass: Double
    let rows: Int
    var spacing: CGFloat = 2

    init(_ cursor: RowCursor, rows: Int) {
        position = cursor.position
        glass = cursor.glass
        self.rows = rows
    }

    var animatableData: AnimatablePair<Double, Double> {
        get { AnimatablePair(position, glass) }
        set {
            position = newValue.first
            glass = newValue.second
        }
    }

    var body: some View {
        GeometryReader { geo in
            let rowHeight = (geo.size.height - spacing * CGFloat(rows - 1)) / CGFloat(rows)
            // A landing's bounce carries it a little past white: held at white.
            let g = min(1, max(0, glass))
            ZStack {
                Capsule()
                    .fill(Z.ink)
                    .opacity(1 - g)
                Color.clear
                    .glassEffect(.clear.tint(Z.ink.opacity(0.18)), in: .capsule)
                    .opacity(g)
            }
            .frame(width: geo.size.width, height: rowHeight)
            .position(x: geo.size.width / 2,
                      y: rowHeight / 2 + CGFloat(position) * (rowHeight + spacing))
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// The cursor's glass bending the rows' text under it, the way its rounded rim would
/// (CursorLens.metal): one copy of the text, bent in place. Not at all while the cursor is
/// white, fully once it's glass. Goes on the rows themselves.
struct CursorLens: ViewModifier, Animatable {
    var position: Double
    var glass: Double
    let rows: Int
    var spacing: CGFloat = 2

    init(_ cursor: RowCursor, rows: Int) {
        position = cursor.position
        glass = cursor.glass
        self.rows = rows
    }

    var animatableData: AnimatablePair<Double, Double> {
        get { AnimatablePair(position, glass) }
        set {
            position = newValue.first
            glass = newValue.second
        }
    }

    func body(content: Content) -> some View {
        let strength = Float(min(1, max(0, glass)))
        let at = CGFloat(position), count = CGFloat(rows), gap = spacing
        return content.visualEffect { effect, proxy in
            // The pill: the same place CursorHighlight puts it.
            let rowHeight = (proxy.size.height - gap * (count - 1)) / count
            let top = at * (rowHeight + gap)
            return effect.layerEffect(
                ShaderLibrary.cursorLens(.float4(0, Float(top), Float(proxy.size.width), Float(rowHeight)),
                                         .float(strength)),
                maxSampleOffset: CGSize(width: 6, height: 6),
                isEnabled: strength > 0.001)
        }
    }
}

// MARK: - Pulled-down cards

/// A part of a card that moves as the card is pulled down (`PullStack`).
enum PullRole {
    /// The rows: from the card's top to its bottom.
    case rows
    /// The title at the top, shown once the card is pulled down.
    case head
    /// The title at the bottom, shown until the card is pulled.
    case foot
}

private struct PullRoleKey: LayoutValueKey {
    static let defaultValue = PullRole.rows
}

extension View {
    /// Places this view as one part of a card being pulled down (`PullStack`). The titles fade
    /// with the pull: the foot is gone a fifth of the way down, and the head comes in over the
    /// last fifth, so neither is there as the rows pass.
    func pulled(_ role: PullRole) -> some View {
        modifier(PullPart(role: role))
            .layoutValue(key: PullRoleKey.self, value: role)
    }
}

/// A card's rows and its title, as the card is pulled down. Not pulled (0), the rows sit at
/// the card's top and the title at its foot; pulled down (1), the rows sit at its bottom,
/// nearer the thumb, and the title on top. In between, the rows are exactly as far down as
/// the pull: they move with the finger, and with the card's spring when it lets go.
struct PullStack<Content: View>: View {
    @ViewBuilder let content: Content
    @Environment(\.cardPose) private var poses

    var body: some View { PullLayout(lift: poses.now.lift) { content } }
}

private struct PullLayout: Layout {
    var lift: CGFloat

    var animatableData: CGFloat {
        get { lift }
        set { lift = newValue }
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let free = ProposedViewSize(width: proposal.width, height: nil)
        var width: CGFloat = 0, rows: CGFloat = 0, title: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(free)
            width = max(width, size.width)
            if view[PullRoleKey.self] == .rows { rows += size.height } else { title = max(title, size.height) }
        }
        return CGSize(width: proposal.width ?? width, height: proposal.height ?? rows + title)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let t = min(1, max(0, lift))
        // The rows get the room the title leaves: a list taller than that scrolls inside it.
        let title = subviews.filter { $0[PullRoleKey.self] != .rows }
            .map { $0.sizeThatFits(ProposedViewSize(width: bounds.width, height: nil)).height }
            .max() ?? 0
        let room = max(0, bounds.height - title)
        for view in subviews {
            let rows = view[PullRoleKey.self] == .rows
            let size = view.sizeThatFits(ProposedViewSize(width: bounds.width, height: rows ? room : nil))
            let y: CGFloat
            switch view[PullRoleKey.self] {
            case .rows: y = bounds.minY + t * max(0, bounds.height - size.height)
            case .head: y = bounds.minY
            case .foot: y = bounds.maxY - size.height
            }
            view.place(at: CGPoint(x: bounds.minX, y: y), anchor: .topLeading,
                       proposal: ProposedViewSize(width: bounds.width, height: size.height))
        }
    }
}

/// A pulled card's title fading out of one end, or into the other (`pulled`).
private struct PullPart: ViewModifier {
    let role: PullRole
    @Environment(\.cardPose) private var poses

    func body(content: Content) -> some View {
        let pose = poses.now, t = pose.lift
        let shown: CGFloat = switch role {
        case .rows: 1
        case .foot: max(0, 1 - t / 0.2)
        case .head: max(0, (t - 0.8) / 0.2)
        }
        // What the system shows over the card's side is by its top: the title there keeps clear of
        // it, and the rows do until they leave.
        let aside: EdgeInsets = switch role {
        case .rows: pose.aside.lifted(t)
        case .foot: EdgeInsets()
        case .head: pose.head
        }
        content
            .padding(aside)
            .opacity(shown)
            .accessibilityHidden(shown < 0.5)
    }
}

// MARK: - View switchers

/// A finger sliding along a row of options (the view switchers): where it is, in options (0 is
/// the middle of the first), and which way it's going. A small slack keeps a trembling finger
/// from flipping the direction.
struct SlideTrack: Equatable {
    private(set) var finger: Double
    private(set) var direction = 0
    /// The farthest the finger has gone the way it's going.
    private var turn: Double

    init(at f: Double) {
        finger = f
        turn = f
    }

    mutating func move(to f: Double) {
        finger = f
        switch direction {
        case 1:
            if f > turn { turn = f } else if turn - f > Self.slack { direction = -1; turn = f }
        case -1:
            if f < turn { turn = f } else if f - turn > Self.slack { direction = 1; turn = f }
        default:
            if abs(f - turn) > Self.slack { direction = f > turn ? 1 : -1; turn = f }
        }
    }

    /// How far past `option`'s middle the finger has gone, the way it's moving: the cursor's pull
    /// toward the next option, as the wheel's turn is for a list. Coming into an option there's
    /// none, so the cursor waits on it after landing, as it does after a click of the wheel.
    func pull(from option: Int) -> Double {
        let off = finger - Double(option)
        return direction > 0 ? max(0, off) : direction < 0 ? min(0, off) : 0
    }

    private static let slack = 0.04
}

/// A view switcher's pick: the list cursor laid on its side, inset evenly in its slot. White on
/// its option; white-tinted glass as the finger pulls it toward the next, until it lands there.
struct SlotHighlight: View, Animatable {
    var position: Double
    var glass: Double
    let count: Int
    let inset: CGFloat
    /// The pick's corner radius on the first and last options, where it follows a tighter end of
    /// its bar; nil for a capsule's.
    var firstEnd: CGFloat?
    var lastEnd: CGFloat?
    /// The pick fills its part of the bar, `inset` in from it all round: a rounded rectangle, its
    /// ends concentric with the bar's.
    var fills: Bool

    init(_ cursor: RowCursor, count: Int, inset: CGFloat, firstEnd: CGFloat? = nil, lastEnd: CGFloat? = nil, fills: Bool = false) {
        position = cursor.position
        glass = cursor.glass
        self.count = count
        self.inset = inset
        self.firstEnd = firstEnd
        self.lastEnd = lastEnd
        self.fills = fills
    }

    var animatableData: AnimatablePair<Double, Double> {
        get { AnimatablePair(position, glass) }
        set {
            position = newValue.first
            glass = newValue.second
        }
    }

    var body: some View {
        GeometryReader { geo in
            let slot = geo.size.width / CGFloat(count)
            let p = CGFloat(position)
            // Pulled past an end, one that fills its part is held inside the bar.
            let from = max(slot * p, fills ? 0 : -.infinity) + inset
            let to = min(slot * (p + 1), fills ? geo.size.width : .infinity) - inset
            let size = CGSize(width: max(0, to - from), height: geo.size.height - 2 * inset)
            let pill = min(fills ? 18 : .infinity, size.width / 2, size.height / 2)
            // Between the end options and their neighbours the corners turn from one to the other.
            let left = firstEnd.map { pill + ($0 - pill) * min(1, max(0, 1 - p)) } ?? pill
            let right = lastEnd.map { pill + ($0 - pill) * min(1, max(0, p - CGFloat(count - 2))) } ?? pill
            let shape = UnevenRoundedRectangle(topLeadingRadius: left, bottomLeadingRadius: left,
                                               bottomTrailingRadius: right, topTrailingRadius: right)
            // A landing's bounce carries it a little past white: held at white.
            let g = min(1, max(0, glass))
            ZStack {
                shape.fill(Z.ink).opacity(1 - g)
                Color.clear
                    .glassEffect(.clear.tint(Z.ink.opacity(0.18)), in: shape)
                    .opacity(g)
            }
            .frame(width: size.width, height: size.height)
            .position(x: (from + to) / 2, y: geo.size.height / 2)
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// The pick's glass bending the switcher's labels under it (CursorLens.metal), as `CursorLens`
/// does a list's rows. Goes on the labels themselves.
struct SlotLens: ViewModifier, Animatable {
    var position: Double
    var glass: Double
    let count: Int
    let inset: CGFloat

    init(_ cursor: RowCursor, count: Int, inset: CGFloat) {
        position = cursor.position
        glass = cursor.glass
        self.count = count
        self.inset = inset
    }

    var animatableData: AnimatablePair<Double, Double> {
        get { AnimatablePair(position, glass) }
        set {
            position = newValue.first
            glass = newValue.second
        }
    }

    func body(content: Content) -> some View {
        let strength = Float(min(1, max(0, glass)))
        let at = CGFloat(position), n = CGFloat(count), pad = inset
        return content.visualEffect { effect, proxy in
            // The pick: the same place SlotHighlight puts it.
            let slot = proxy.size.width / n
            let pick = CGRect(x: at * slot + pad, y: pad, width: slot - 2 * pad, height: proxy.size.height - 2 * pad)
            return effect.layerEffect(
                ShaderLibrary.cursorLens(.float4(Float(pick.minX), Float(pick.minY), Float(pick.width), Float(pick.height)),
                                         .float(strength)),
                maxSampleOffset: CGSize(width: 6, height: 6),
                isEnabled: strength > 0.001)
        }
    }
}

/// A button that squishes and ticks under the finger.
struct PressScaleStyle: ButtonStyle {
    var scale: CGFloat = 0.94

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? scale : 1)
            .animation(.spring(response: 0.25, dampingFraction: 0.55), value: configuration.isPressed)
            .sensoryFeedback(trigger: configuration.isPressed) { _, down in
                down ? .impact(weight: .light, intensity: 0.7) : nil
            }
    }
}

/// The board's power, on the Now Playing card: solid while it's on, and a ring while it's off. Without
/// glass, which would have to be drawn again on every frame of a pull.
struct PowerButton: View {
    static let size: CGFloat = 44
    let on: Bool
    let action: () -> Void
    @GestureState private var pressed = false

    var body: some View {
        Image(systemName: "power")
            .font(.system(size: 18, weight: .semibold))
            .foregroundStyle(on ? Z.page : Z.ink)
            .frame(width: Self.size, height: Self.size)
            .background(Circle().fill(on ? Z.ink : Z.page.opacity(0.45)))
            .overlay(Circle().strokeBorder(Z.ink.opacity(on ? 0 : 0.7), lineWidth: 1.5))
            .scaleEffect(pressed ? 0.9 : 1)
            .animation(.spring(response: 0.25, dampingFraction: 0.6), value: pressed)
            .animation(.easeOut(duration: 0.2), value: on)
            .contentShape(.circle.inset(by: (Self.size - Z.rowHeight) / 2))
            // The tap decides, as on the rows, so a swipe that starts here doesn't switch the board.
            .onTapGesture(perform: action)
            .simultaneousGesture(DragGesture(minimumDistance: 0, coordinateSpace: .global)
                .updating($pressed) { g, pressed, _ in
                    pressed = hypot(g.translation.width, g.translation.height) < 10
                })
            .accessibilityElement()
            .accessibilityLabel("Board power")
            .accessibilityValue(on ? "On" : "Off")
            .accessibilityAddTraits(.isToggle)
            .accessibilityAction(.default, action)
    }
}

/// The app's background: plain black, or plain white in light mode.
struct AmbientBackground: View {
    var body: some View {
        Z.background.ignoresSafeArea()
    }
}

extension View {
    /// Loose text, a readout or a visualiser in a card: in from the sides as far as a row's
    /// own text, so it clears the card's corners the same way.
    func rowInset() -> some View { padding(.horizontal, Z.rowTextInset) }

    /// A loose line of text set like an invisible row: a row tall, with a row's side padding.
    func asRow(_ alignment: Alignment = .leading) -> some View {
        padding(.horizontal, Z.rowTextInset)
            .frame(maxWidth: .infinity, minHeight: Z.rowHeight, maxHeight: Z.rowHeight, alignment: alignment)
    }
}
