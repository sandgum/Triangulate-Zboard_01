//
//  SetupGuide.swift
//  Z_UI Speaker Interface
//
//  The first thing Z_UI shows: which board it is, what it's for, and then where everything goes on
//  it, on the 3D model. What it says is in `Model/Setup.swift`.
//

import SwiftUI

struct SetupGuide: View {
    @Environment(BoardStore.self) private var store
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    let places: SetupPlaces
    /// It's over: gone through or skipped (true), or closed.
    let done: (Bool) -> Void

    @State private var tour = BoardTour()
    @State private var plan = SetupPlan()
    @State private var step = SetupStep.product
    @State private var forward = true
    @State private var panelHeight: CGFloat = 0

    init(places: SetupPlaces, done: @escaping (Bool) -> Void) {
        self.places = places
        self.done = done
        if let staged = LaunchOptions.setup {
            _step = State(initialValue: staged)
            _plan = State(initialValue: LaunchOptions.setupPlan)
        }
    }

    private var page: SetupPage? {
        plan.page(step, inTwoWay: store.status == .connected && store.state.channel == .twoWay)
    }
    private var shot: BoardShot { page?.shot ?? SetupPlan.whole }
    private var type: CGFloat { places.type }
    private var clear: CGRect { places.clear(panel: panelHeight, labels: page != nil) }

    var body: some View {
        let size = places.size
        ZStack(alignment: .topLeading) {
            Z.background
            BoardStage(tour: tour)
                .frame(width: size.width, height: size.height)
            if let page {
                BoardMarks(page: page, camera: BoardCamera(page.shot, view: size, clear: clear, type: type), view: size, type: type,
                           bounds: clear, obstacles: places.obstacles)
                    .opacity(tour.arrived ? 1 : 0)
                    // They come in once the board is still, and are gone before it moves.
                    .animation(tour.arrived ? .smooth(duration: 0.35) : nil, value: tour.arrived)
                    .allowsHitTesting(false)
                    .id(step)
                    .transition(.identity)
            }
            panel
        }
        .frame(width: size.width, height: size.height)
        .foregroundStyle(Z.ink)
        .accessibilityAddTraits(.isModal)
        .onChange(of: panelHeight) { aim() }
        .onChange(of: places) { aim() }
        .onChange(of: step, initial: true) { _, now in
            aim()
            if now == .switches {
                let left = plan.leversLeft
                tour.flick(power: left.power, output: left.output)
            }
        }
        .sensoryFeedback(.impact(flexibility: .rigid, intensity: 0.85), trigger: tour.flicks)
        .task {
            // Goes through it by itself, for checking how it moves.
            guard LaunchOptions.setupPlay else { return }
            while store.guiding, !Task.isCancelled {
                try? await Task.sleep(for: .seconds(4))
                tour.report(step.rawValue)
                go(1)
            }
        }
    }

    private func aim() {
        guard panelHeight > 0 else { return }
        tour.go(to: shot, view: places.size, clear: clear, type: type, still: reduceMotion)
    }

    // MARK: Going through it

    private func go(_ by: Int) {
        let steps = plan.steps
        guard let i = steps.firstIndex(of: step) else { return }
        guard steps.indices.contains(i + by) else {
            if by > 0 { finish() }
            return
        }
        forward = by > 0
        withAnimation(.smooth(duration: 0.4)) { step = steps[i + by] }
    }

    private func choose(_ use: SetupUse) {
        guard use != .custom else { return done(true) }
        plan.use = use
        if !use.isMono { plan.twoWay = false }
        go(1)
    }

    private func finish() {
        store.wantsTwoWay = plan.use.isMono && plan.twoWay
        done(true)
    }

    // MARK: The panel

    private var panel: some View {
        let frame = places.panel(height: panelHeight)
        // It scrolls only if big type makes it taller than there's room for.
        return ScrollView { VStack(alignment: .leading, spacing: 14) {
            header
            Group {
                switch step {
                case .product:
                    option("Zboard_01", "Bluetooth, USB and line-in amplifier") { go(1) }
                case .use:
                    VStack(spacing: 6) {
                        ForEach(SetupUse.allCases) { use in
                            option(use.name, use.detail, type: places.type(rows: SetupUse.allCases.count)) { choose(use) }
                        }
                    }
                case .ways:
                    VStack(spacing: 6) {
                        option("1-way", "One full-range driver") { plan.twoWay = false; go(1) }
                        option("2-way", "A woofer and a tweeter") { plan.twoWay = true; go(1) }
                    }
                default:
                    if let page { explained(page) }
                }
            }
            .id(step)
            .transition(.asymmetric(insertion: .opacity.combined(with: .offset(x: forward ? 24 : -24)),
                                    removal: .opacity.animation(.easeOut(duration: 0.12))))
        }
        .padding(places.pad)
        .frame(width: frame.width)
        .onGeometryChange(for: CGFloat.self) { $0.size.height.rounded() } action: { panelHeight = min($0, places.tallest) }
        }
        .scrollIndicators(.hidden)
        .scrollBounceBehavior(.basedOnSize)
        .frame(width: frame.width, height: max(1, frame.height))
        .clipShape(UnevenRoundedRectangle(cornerRadii: places.radii))
        .glassEffect(.regular.tint(Z.shell.opacity(0.85)), in: UnevenRoundedRectangle(cornerRadii: places.radii))
        .offset(x: frame.minX, y: frame.minY)
        .opacity(panelHeight > 0 ? 1 : 0)
    }

    private var header: some View {
        let steps = plan.steps, i = steps.firstIndex(of: step) ?? 0
        return HStack(spacing: 10) {
            if i > 0 || store.guideCloses {
                Button { if i > 0 { go(-1) } else { done(false) } } label: {
                    Image(systemName: i > 0 ? "chevron.left" : "xmark")
                        .font(.system(size: 14, weight: .semibold))
                        .frame(width: 36, height: 36)
                        .background(Circle().fill(Z.ink.opacity(0.08)))
                        .contentShape(.circle.inset(by: -6))
                }
                .buttonStyle(PressScaleStyle())
                .accessibilityLabel(i > 0 ? "Back" : "Close")
            }
            Text(title)
                .font(ZFont.orbitron(21 * type))
                .lineLimit(1)
                .minimumScaleFactor(0.7)
                .contentTransition(.opacity)
                .accessibilityAddTraits(.isHeader)
            Spacer(minLength: 4)
            // How long it is depends on the answers, so it counts once they're in.
            if page != nil {
                Text("\(i + 1) of \(steps.count)")
                    .font(ZFont.plain(15 * type))
                    .foregroundStyle(Z.muted)
                    .contentTransition(.opacity)
            }
        }
        .padding(.leading, i > 0 || store.guideCloses ? 0 : 8)
        .padding(.trailing, 8)
        .frame(height: 36)
    }

    private var title: String {
        switch step {
        case .product: "Which board is it?"
        case .use: "What’s it for?"
        case .ways: "How many drivers?"
        default: page?.title ?? ""
        }
    }

    /// Its corners are concentric with the panel's, a row's half height round.
    private func option(_ name: String, _ detail: String, type: CGFloat? = nil, action: @escaping () -> Void) -> some View {
        let type = type ?? self.type, shape = RoundedRectangle(cornerRadius: Z.rowHeight / 2)
        return Button(action: action) {
            HStack(spacing: 10) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(name)
                        .font(ZFont.inter(20 * type, .medium))
                        .lineLimit(1)
                        .minimumScaleFactor(0.75)
                    Text(detail)
                        .font(ZFont.plain(16 * type))
                        .foregroundStyle(Z.ink.opacity(0.75))
                        .lineLimit(2)
                        .multilineTextAlignment(.leading)
                        .fixedSize(horizontal: false, vertical: true)
                }
                Spacer(minLength: 4)
                Image(systemName: "chevron.right")
                    .font(.system(size: 14, weight: .semibold))
                    .foregroundStyle(Z.muted)
            }
            .padding(.horizontal, Z.rowTextInset)
            .padding(.vertical, 8)
            .frame(minHeight: 60)
            .background(shape.fill(Z.ink.opacity(0.07)))
            .overlay(shape.strokeBorder(Z.ink.opacity(0.12), lineWidth: 1))
            .contentShape(shape)
        }
        .buttonStyle(PressScaleStyle(scale: 0.97))
    }

    private func explained(_ page: SetupPage) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(page.text)
                .font(ZFont.plain(18.5 * type))
                .lineSpacing(4)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.horizontal, 8)
            if !page.specs.isEmpty {
                // Three across, or two rows of two.
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: page.specs.count == 3 ? 3 : 2), spacing: 12) {
                    ForEach(page.specs, id: \.self) { spec in
                        VStack(alignment: .leading, spacing: 4) {
                            Text(spec.name)
                                .font(ZFont.plain(15 * type))
                                .foregroundStyle(Z.ink.opacity(0.75))
                            Text(spec.value)
                                .font(ZFont.orbitron(22 * type))
                        }
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .accessibilityElement(children: .combine)
                    }
                }
                .padding(.horizontal, 8)
            }
            Button { go(1) } label: {
                Text(step == plan.steps.last ? "Done" : "Next")
                    .font(ZFont.inter(20 * type, .medium))
                    .foregroundStyle(Z.page)
                    .frame(maxWidth: .infinity, minHeight: Z.rowHeight)
                    .background(Capsule().fill(Z.ink))
                    .contentShape(.capsule)
            }
            .buttonStyle(PressScaleStyle(scale: 0.97))
        }
    }
}

// MARK: - Where it all goes

/// The panel goes under the board, or beside it on a screen that's wider than tall. Part folded, an
/// iPhone Duo has the board on one half and the panel on the other.
struct SetupPlaces: Equatable {
    let size: CGSize
    let inset: EdgeInsets
    let corners: DisplayCorners
    let duo: Duo.Posture?

    private var beside: Bool { size.width > size.height }
    /// The panel's distance from the screen's edges, and its corners, concentric with the display's.
    private var roundest: CGFloat {
        let r = max(corners.topLeft, corners.topRight, corners.bottomLeft, corners.bottomRight)
        return r == 0 ? 47 : r
    }
    private var margin: CGFloat { max(10, roundest - 45) }
    /// In from the panel's edges to its rows, whose corners are half a row round.
    var pad: CGFloat { min(20, max(12, roundest - margin - Z.rowHeight / 2)) }
    /// The camera in the bottom right corner of a front display on its side: the panel goes left.
    private var panelLeft: Bool { obstacles.contains { $0.minX > size.width / 2 && $0.minY > size.height / 2 } }

    var obstacles: [CGRect] { duo.map { Duo.obstacles($0, size: size) } ?? [] }

    var radii: RectangleCornerRadii {
        let r = roundest - margin
        guard !beside else { return RectangleCornerRadii(topLeading: r, bottomLeading: r, bottomTrailing: r, topTrailing: r) }
        func end(_ corner: CGFloat) -> CGFloat { corner == 0 && corners.isSquare ? r : max(12, corner - margin) }
        return RectangleCornerRadii(topLeading: r, bottomLeading: end(corners.bottomLeft),
                                    bottomTrailing: end(corners.bottomRight), topTrailing: r)
    }

    func panel(height: CGFloat) -> CGRect {
        let W = size.width, H = size.height
        guard beside else {
            return CGRect(x: margin, y: H - margin - height, width: W - 2 * margin, height: height)
        }
        // Clear of the sensors on a phone's side, which the safe area keeps clear of on both.
        let side = max(margin, inset.trailing, inset.leading)
        if let fold = duo?.fold, duo?.half == true {
            let width = min(420, W - fold.maxX - 2 * margin)
            return CGRect(x: fold.maxX + (W - fold.maxX - width) / 2, y: (H - height) / 2, width: width, height: height)
        }
        let width = min(440, W * 0.46)
        return CGRect(x: panelLeft ? side : W - side - width, y: max(margin, (H - height) / 2), width: width, height: height)
    }

    /// How much bigger the type is than a phone's, where there's room.
    var type: CGFloat { min(size.width, size.height) < 600 ? 1 : beside ? 1.18 : 1.3 }

    /// The most the panel may take.
    var tallest: CGFloat {
        if beside { return size.height - 2 * margin }
        if duo?.half == true, let fold = duo?.fold { return size.height - fold.maxY - 2 * margin }
        return size.height * 0.62
    }

    /// The type for a list of so many options: smaller than `type` if it would have to scroll, but
    /// never than a phone's.
    func type(rows: Int) -> CGFloat {
        let n = CGFloat(rows), room = tallest - 2 * pad - 50 - 6 * (n - 1)
        return min(type, max(1, (room / n - 16) / 50))
    }

    /// The part of the screen the board has to itself.
    /// `labels`: with something to read on it, out from beside the front display's status capsule.
    func clear(panel height: CGFloat, labels: Bool) -> CGRect {
        let W = size.width, H = size.height, p = panel(height: height), gap: CGFloat = 12
        guard beside else {
            let top = max(20, inset.top)
            let end = duo?.half == true ? min(p.minY, duo?.fold?.minY ?? H) : p.minY
            let taken = labels ? obstacles.filter { $0.height > 100 }.map { W - $0.minX }.max() ?? 0 : 0
            return CGRect(x: 12, y: top, width: W - 24 - taken, height: max(80, end - gap - top))
        }
        let side = max(16, inset.leading)
        if panelLeft { return CGRect(x: p.maxX + gap, y: 16, width: W - side - p.maxX - gap, height: H - 32) }
        let end = duo?.half == true ? min(p.minX, duo?.fold?.minX ?? W) : p.minX
        return CGRect(x: side, y: 16, width: max(80, end - gap - side), height: H - 32)
    }
}

// MARK: - On the board

/// The outlines and labels over the board, placed where the camera sees their parts.
struct BoardMarks: View {
    let page: SetupPage
    let camera: BoardCamera
    let view: CGSize
    let type: CGFloat
    let bounds: CGRect
    let obstacles: [CGRect]

    var body: some View {
        ZStack(alignment: .topLeading) {
            Canvas { context, _ in
                for box in page.boxes {
                    let path = outline(box)
                    context.stroke(path, with: .color(Z.background.opacity(0.55)), lineWidth: 5)
                    context.stroke(path, with: .color(Z.ink), lineWidth: 2)
                }
                for label in page.labels where label.line {
                    let p = camera.point(label.at, in: view), e = end(label)
                    var path = Path()
                    path.move(to: p)
                    path.addLine(to: e)
                    context.stroke(path, with: .color(Z.background.opacity(0.55)), lineWidth: 4)
                    context.stroke(path, with: .color(Z.ink), lineWidth: 1.5)
                    context.fill(Path(ellipseIn: CGRect(x: p.x - 3.5, y: p.y - 3.5, width: 7, height: 7)), with: .color(Z.ink))
                }
            }
            .accessibilityHidden(true)
            LabelLayout(bounds: bounds, obstacles: obstacles) {
                ForEach(page.labels, id: \.self) { label in
                    tag(label)
                        .layoutValue(key: LabelSpot.self, value: LabelSpot.Spot(at: end(label), side: label.side))
                }
            }
        }
        .frame(width: view.width, height: view.height, alignment: .topLeading)
    }

    /// Round a part as the camera sees it, a little off it.
    private func outline(_ box: BoardBox) -> Path {
        let points = box.corners.map { camera.point($0, in: view) }.sorted { ($0.x, $0.y) < ($1.x, $1.y) }
        // One side of what holds them all, and then the other (Andrew's monotone chain).
        func side(_ points: [CGPoint]) -> [CGPoint] {
            var hull: [CGPoint] = []
            for p in points {
                while hull.count > 1 {
                    let a = hull[hull.count - 2], b = hull[hull.count - 1]
                    guard (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x) <= 0 else { break }
                    hull.removeLast()
                }
                hull.append(p)
            }
            return hull.dropLast()
        }
        var path = Path()
        path.addLines(side(points) + side(points.reversed()))
        path.closeSubpath()
        return path.union(path.strokedPath(StrokeStyle(lineWidth: 14, lineJoin: .round)))
    }

    /// Where a label's line ends, and it begins.
    private func end(_ label: BoardLabel) -> CGPoint {
        let p = camera.point(label.past ?? label.at, in: view), gap = label.gap * type
        return switch label.side {
        case .above: CGPoint(x: p.x, y: p.y - gap)
        case .below: CGPoint(x: p.x, y: p.y + gap)
        case .left: CGPoint(x: p.x - gap, y: p.y)
        case .right: CGPoint(x: p.x + gap, y: p.y)
        }
    }

    private func tag(_ label: BoardLabel) -> some View {
        let ink = label.strong ? Z.page : Z.ink
        let shape = RoundedRectangle(cornerRadius: 16)
        return VStack(alignment: label.side == .left ? .trailing : label.side == .right ? .leading : .center, spacing: 3) {
            HStack(spacing: 5) {
                if label.arrow == .left { Image(systemName: "arrow.left").font(.system(size: 14 * type, weight: .bold)) }
                Text(label.text).font(ZFont.plain(18 * type, strong: true))
                if label.arrow == .right { Image(systemName: "arrow.right").font(.system(size: 14 * type, weight: .bold)) }
            }
            if let detail = label.detail {
                Text(detail)
                    .font(ZFont.plain(15.5 * type))
                    .multilineTextAlignment(.center)
            }
        }
        .foregroundStyle(ink)
        .padding(.horizontal, 10)
        .padding(.vertical, label.detail == nil ? 5 : 7)
        .frame(minWidth: 32 * type, minHeight: 32 * type)
        .background(shape.fill(label.strong ? Z.ink : Z.shell))
        .overlay(shape.strokeBorder(Z.ink.opacity(label.strong ? 0 : 0.35), lineWidth: 1))
        .compositingGroup()
        .shadow(color: .black.opacity(0.3), radius: 5, y: 2)
        .fixedSize()
        .accessibilityElement(children: .combine)
    }
}

/// Where a label touches its line, and which side of the part it's on.
private struct LabelSpot: LayoutValueKey {
    struct Spot { var at = CGPoint.zero; var side = BoardLabel.Side.above }
    static let defaultValue = Spot()
}

/// Puts each label at the end of its line, kept on the screen and out from under what the system
/// shows over it.
private struct LabelLayout: Layout {
    let bounds: CGRect
    let obstacles: [CGRect]

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        proposal.replacingUnspecifiedDimensions()
    }

    func placeSubviews(in frame: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for view in subviews {
            let size = view.sizeThatFits(.unspecified), spot = view[LabelSpot.self]
            var r = CGRect(origin: .zero, size: size)
            switch spot.side {
            case .above: r.origin = CGPoint(x: spot.at.x - size.width / 2, y: spot.at.y - size.height)
            case .below: r.origin = CGPoint(x: spot.at.x - size.width / 2, y: spot.at.y)
            case .left: r.origin = CGPoint(x: spot.at.x - size.width, y: spot.at.y - size.height / 2)
            case .right: r.origin = CGPoint(x: spot.at.x, y: spot.at.y - size.height / 2)
            }
            r.origin.x = min(max(r.minX, bounds.minX), bounds.maxX - size.width)
            r.origin.y = min(max(r.minY, bounds.minY), bounds.maxY - size.height)
            for o in obstacles where o.insetBy(dx: -6, dy: -6).intersects(r) {
                r.origin.x = o.midX > bounds.midX ? o.minX - 6 - size.width : o.maxX + 6
            }
            view.place(at: CGPoint(x: frame.minX + r.minX, y: frame.minY + r.minY), proposal: .unspecified)
        }
    }
}
