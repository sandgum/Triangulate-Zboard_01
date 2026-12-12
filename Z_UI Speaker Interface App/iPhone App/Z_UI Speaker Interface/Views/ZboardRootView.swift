//
//  ZboardRootView.swift
//  Z_UI Speaker Interface
//
//  The iPod-style layout: a glass display card over the glass click wheel, nothing else.
//  Swipe from the wheel's centre to change view. Turning the wheel and tapping its centre do
//  what the screen needs, one click per step:
//    Play   turn = volume, 5% a click                centre = play/pause
//    Input  turn = move cursor                       centre = switch to that input
//    EQ     turn = gain of the chosen band, 2 dB     centre = reset band (tap a band to choose)
//    Mode   turn = move cursor, or LED level 5%      centre = toggle / edit / open the board sheet
//  The Triangulate mark at the top of the wheel opens the board sheet.
//

import SwiftUI

struct ZboardRootView: View {
    @Environment(BoardStore.self) private var store
    @Environment(\.verticalSizeClass) private var verticalSize

    @State private var view: AppView
    @State private var inputCursor = 0
    @State private var eqBand = 1
    @State private var modeCursor = LaunchOptions.modeCursor ?? 0
    /// The wheel sets the slider under the Mode card's cursor (the LEDs, or a custom slider).
    @State private var editing = false
    /// A custom button just pressed, for its row's "Sent".
    @State private var pressedControl: String?
    @State private var pressedClear: Task<Void, Never>?
    /// On the Now Playing card, the wheel scrubs the track instead of setting the volume. The
    /// centre switches between them; play and pause have their own key.
    @State private var scrubbing = LaunchOptions.scrub
    @State private var showVolume = false
    @State private var volumeHide: Task<Void, Never>?
    @State private var trackForward = true
    @State private var showDevices = false
    @State private var showRoom = false
    @State private var appeared = false
    /// The phone is in light mode: the layout keeps clear of the screen's edges.
    @State private var systemLight = false
    @State private var styleKnown = false

    // The card strip: four cards side by side, moved by the finger or by the wheel's menu.
    @State private var pageDrag: CGFloat = 0       // the finger's sideways pull, 1:1
    @State private var paging = false
    @State private var bounceTick = 0              // each menu jump plays the same little bounce
    @State private var bounceFrom: CGFloat = 1     // the side the new card came from
    /// The wheel's part-turn toward its next click, for the cards' row cursors.
    @State private var motion = WheelMotion()

    // The expanded mode: pull the bar at the card's foot down and the card grows down over the
    // wheel, which sinks until three fifths of it is below the screen. `expansion` runs 0…1,
    // following the finger (a little past either end, held back, while pulled).
    @State private var expansion: CGFloat = LaunchOptions.pull ?? (LaunchOptions.expanded ? 1 : 0)
    @State private var expanded = LaunchOptions.expanded
    @State private var pullFrom: CGFloat?          // the expansion when this pull started
    @State private var cardTouched = false
    @State private var grabberShown = LaunchOptions.showGrabber
    @State private var grabberHide: Task<Void, Never>?
    /// A card's own control (an EQ column, the LED row) has the finger: the cards stay put.
    @State private var holding = false
    /// The finger along the view bar, for its pick.
    @State private var barTrack: SlideTrack?
    /// The display's corner radii, read from the system once the window is up.
    @State private var corners: DisplayCorners?
    /// A folding iPhone's hinge is part open.
    @State private var hingeHalf = false
    /// Stands in for an iPhone Duo's display, for screenshots on another simulator.
    private let emulation: DuoEmulation?
    private static let cardGap: CGFloat = 24
    /// The shortest a portrait card may be: the Input card's four rows and its title.
    private static let minCardHeight: CGFloat = 262

    /// Where the sensor cluster (Dynamic Island or notch) ends, from the safe-area inset on its
    /// side, plus a hairline. No API gives the cluster's size; these hold for current iPhones:
    /// the Island ends 11 pt inside the safe area, a notch about 14 pt. With no cluster, the
    /// safe-area edge itself.
    private static func clusterEdge(_ safeInset: CGFloat) -> CGFloat {
        let hairline: CGFloat = 3
        if safeInset >= 54 { return safeInset - 11 + hairline }
        if safeInset >= 44 { return safeInset - 14 + hairline }
        return safeInset
    }

    // Haptics that aren't the wheel's own
    @State private var hSuccess = 0
    @State private var hTap = 0
    @State private var hThunk = 0
    @State private var hBump = 0
    @State private var hWarn = 0
    @State private var hPull = 0
    @State private var hPick = 0
    @State private var hStep = 0

    init(startView: AppView = .play, emulation: DuoEmulation? = nil) {
        _view = State(initialValue: startView)
        self.emulation = emulation
    }

    var body: some View {
        GeometryReader { geo in
            // The safe area's insets, read here where they still count; the layouts below
            // work in whole-screen points and place everything themselves.
            let inset = emulation == nil ? geo.safeAreaInsets : EdgeInsets()
            let screen = emulation?.size ?? CGSize(width: geo.size.width + inset.leading + inset.trailing,
                                                   height: geo.size.height + inset.top + inset.bottom)
            let duo = emulation?.posture ?? duoPosture(geo, screen: screen, inset: inset)
            Group {
                if let duo {
                    duoLayout(duo, screen: screen, corners: emulation?.corners ?? Duo.corners(duo, read: corners))
                } else {
                    let bar = Self.barShape(corners: corners, screen: screen, inset: inset)
                    Group {
                        if systemLight {
                            insetLayout(screen: screen, inset: inset, bar: bar)
                        } else {
                            edgeLayout(screen: screen, inset: inset, bar: bar)
                        }
                    }
                    .frame(width: screen.width, height: screen.height)
                    .overlay(alignment: .bottom) {
                        if verticalSize != .compact {
                            viewBar(bar, width: screen.width - 2 * bar.inset)
                                .padding(.bottom, bar.inset)
                                .id(systemLight)        // new type face, so built again
                        }
                    }
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .ignoresSafeArea()
            .onChange(of: duo?.half ?? false, initial: true) { _, half in if half { foldFlat() } }
        }
        .background { SystemStyleReader { light in setSystemLight(light) } }
        .background {
            DisplayCornerReader { read in
                corners = read
                if LaunchOptions.logCorners { print("ZCORNERS", read) }
            }
        }
        .background { HingeReader { half in hingeHalf = half ?? false } }
        .persistentSystemOverlays(systemLight ? .automatic : .hidden)
        .background(AmbientBackground())
        .dynamicTypeSize(...DynamicTypeSize.xLarge)
        .sheet(isPresented: $showDevices) {
            DeviceSheet()
                .environment(store)
        }
        .sheet(isPresented: $showRoom) {
            RoomSheet()
                .environment(store)
        }
        .onChange(of: view) { _, now in if now != .play { scrubbing = false } }
        .onChange(of: expanded) { _, now in if now { scrubbing = false } }   // the centre's gone
        .onChange(of: scrubbing) { store.commitScrub() }
        .onChange(of: store.state.custom) { keepModeCursor() }
        .sensoryFeedback(.success, trigger: hSuccess)
        .sensoryFeedback(.selection, trigger: hTap)
        .sensoryFeedback(.impact(weight: .medium), trigger: hThunk)
        .sensoryFeedback(.impact(flexibility: .solid, intensity: 1), trigger: hBump)
        .sensoryFeedback(.warning, trigger: hWarn)
        .sensoryFeedback(.impact(flexibility: .soft, intensity: 0.9), trigger: hPull)
        .sensoryFeedback(.impact(flexibility: .rigid, intensity: 0.85), trigger: hPick)
        .sensoryFeedback(.impact(flexibility: .solid, intensity: 0.55), trigger: hStep)
        .onAppear {
            withAnimation(.spring(response: 0.8, dampingFraction: 0.72).delay(0.05)) { appeared = true }
            if !LaunchOptions.demoTrack { store.phone.start() }
            if let staged = LaunchOptions.cursorProgress { motion.progress = staged }
            if let staged = LaunchOptions.pageDrag { pageDrag = staged }
            if let off = LaunchOptions.pickFinger {
                var t = SlideTrack(at: Double(view.rawValue))
                t.move(to: Double(view.rawValue) + off)
                barTrack = t
            }
            if LaunchOptions.showDevices {
                Task {
                    try? await Task.sleep(for: .milliseconds(600))
                    showDevices = true
                }
            }
            if LaunchOptions.karaoke { store.state.karaoke = true }
            if LaunchOptions.showRoom {
                Task {
                    try? await Task.sleep(for: .milliseconds(600))
                    showRoom = true
                }
            }
        }
    }

    // MARK: Layouts

    /// Dark mode: on a black screen the display's edges can't be seen, so everything runs to
    /// them. In portrait the card starts right under the sensor cluster and spans the screen;
    /// the wheel spans the screen's width on its bottom edge; the card takes the height between.
    /// In landscape both run top to bottom, each stopping at the sensor cluster's side.
    @ViewBuilder
    private func edgeLayout(screen: CGSize, inset: EdgeInsets, bar: BarShape) -> some View {
        if verticalSize == .compact {
            HStack(spacing: 10) {
                cards(margin: nil, travel: 0)
                wheel(ClickWheel.diameter(fittingHeight: screen.height), edgeToEdge: true, spread: 30)
            }
            .padding(.leading, Self.clusterEdge(inset.leading))
            .padding(.trailing, Self.clusterEdge(inset.trailing))
        } else {
            let top = Self.clusterEdge(inset.top)
            let gap: CGFloat = 6
            let column = min(screen.width, 440)
            let d = min(column, ClickWheel.diameter(fittingHeight: screen.height - top - gap - Self.minCardHeight))
            let card = screen.height - top - gap - ClickWheel.height(for: d)
            let x = Self.sunk(d, below: 0, screen: screen, bar: bar)
            ZStack(alignment: .top) {
                wheel(d, edgeToEdge: true, spread: x.spread, labelRoom: (screen.width / 2 - 10) / x.scale)
                    .scaleEffect(1 + (x.scale - 1) * expansion, anchor: ClickWheel.centreAnchor(for: d))
                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
                    .offset(y: x.drop * expansion)
                cards(margin: (screen.width - column) / 2, travel: x.growth)
                    .frame(width: column, height: max(120, card + x.growth * expansion))
                    .padding(.top, top)
            }
        }
    }

    /// Light mode: the earlier layout, clear of the screen's edges. In portrait the wheel sits
    /// as far from the bottom of the screen as from its sides, and the card takes the height
    /// that's left below the status bar; in landscape both sit inside the safe area.
    @ViewBuilder
    private func insetLayout(screen: CGSize, inset: EdgeInsets, bar: BarShape) -> some View {
        if verticalSize == .compact {
            let height = screen.height - inset.top - inset.bottom
            HStack(spacing: 28) {
                cards(margin: nil, travel: 0).frame(maxWidth: 420)
                wheel(min(340, ClickWheel.diameter(fittingHeight: height - 12)), edgeToEdge: false, spread: 30)
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 6)
            .padding(inset)
        } else {
            let top: CGFloat = 8, gap: CGFloat = 18
            let height = screen.height - inset.top
            let column = min(screen.width, 440)
            let d = min(360, column - 40, ClickWheel.diameter(fittingHeight: height - top - gap - 20 - 230))
            let bottom = (column - d) / 2
            let card = max(200, height - top - gap - bottom - ClickWheel.height(for: d))
            let x = Self.sunk(d, below: bottom, screen: screen, bar: bar)
            ZStack(alignment: .top) {
                wheel(d, edgeToEdge: false, spread: x.spread, labelRoom: (screen.width / 2 - 10) / x.scale)
                    .scaleEffect(1 + (x.scale - 1) * expansion, anchor: ClickWheel.centreAnchor(for: d))
                    .padding(.bottom, bottom)
                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
                    .offset(y: x.drop * expansion)
                cards(margin: (screen.width - column) / 2 + 20, travel: x.growth)
                    .frame(height: max(120, card + x.growth * expansion))
                    .padding(.top, inset.top + top)
            }
            .padding(.horizontal, 20)
            .frame(maxWidth: 440)
        }
    }

    // MARK: iPhone Duo

    /// The Duo's posture, on a Duo; nil on any other iPhone.
    private func duoPosture(_ geo: GeometryProxy, screen: CGSize, inset: EdgeInsets) -> Duo.Posture? {
        guard Duo.display(screen) != nil else { return nil }
        // The system's own fold, in the safe area's points.
        let fold = geo.reservedRegions(kind: .division).first(where: \.isActive)
            .map { $0.frame.offsetBy(dx: inset.leading, dy: inset.top) }
        return Duo.posture(size: screen, partlyOpen: hingeHalf, fold: fold, corners: corners)
    }

    /// The iPhone Duo's layouts (see `Duo`). The card runs to the screen's edges in light mode
    /// as in dark, the wheel is the same size on both displays, and pulled, the wheel sinks
    /// much further than an iPhone's, or flattens into a band. Laid out afresh every frame of
    /// a pull, since the wheel grows, turns and moves at once.
    private func duoLayout(_ p: Duo.Posture, screen: CGSize, corners c: DisplayCorners) -> some View {
        Morph(progress: expansion) { e in
            let l = Duo.layout(p, size: screen, corners: c, expansion: e)
            ZStack(alignment: .topLeading) {
                duoWheel(l.wheel, e: e)
                if let band = l.band { duoBand(band) }
                cards(margin: l.bleeds ? 0 : nil, travel: l.travel,
                      style: CardStyle(radii: l.radii, content: l.content, aside: l.aside),
                      axis: l.pull ?? .vertical)
                    .frame(width: l.card.width, height: l.card.height)
                    .position(x: l.card.midX, y: l.card.midY)
                if let bar = l.bar { duoBar(bar, e: e, band: l.band) }
            }
            .frame(width: screen.width, height: screen.height, alignment: .topLeading)
        }
    }

    /// The round wheel, at rest or on its way to sinking: placed by its circle's centre, its
    /// keys where the layout puts them on the screen.
    private func duoWheel(_ w: Duo.Wheel, e: CGFloat) -> some View {
        let s = w.detail, d = w.diameter
        // The view turns its points by `turn`; the keys are given on the screen.
        let a = -w.turn * .pi / 180
        func local(_ p: CGPoint) -> CGPoint {
            let x = Double(p.x - w.centre.x), y = Double(p.y - w.centre.y)
            return CGPoint(x: d / 2 + CGFloat(x * cos(a) - y * sin(a)), y: d / 2 + CGFloat(x * sin(a) + y * cos(a)))
        }
        let spots = ClickWheel.KeySpots(previous: local(w.keys[0]), next: local(w.keys[1]), play: local(w.keys[2]))
        let centre = UnitPoint(x: 0.5, y: (22 * s + d / 2) / (d + 22 * s))
        return wheel(d, edgeToEdge: true, spread: 30,
                     tune: WheelTune(expansion: e, detail: s, arcSpan: w.span, glyphTurn: -w.turn,
                                     labelsInward: w.labelsInward || e >= 0.5, keySpots: spots,
                                     restDiameter: w.rest))
            .rotationEffect(.degrees(w.turn), anchor: centre)
            .scaleEffect(w.scale, anchor: centre)
            .opacity(w.opacity)
            .allowsHitTesting(w.live)
            .accessibilityHidden(!w.live)
            .position(x: w.centre.x, y: w.centre.y - 11 * s)
    }

    /// The wheel flattened into a band down the right edge (the inner display in landscape,
    /// pulled).
    private func duoBand(_ b: Duo.Band) -> some View {
        wheel(Duo.diameter, edgeToEdge: true, spread: 30,
              tune: WheelTune(expansion: 1, detail: Duo.sunkDetail, labelsInward: true, band: b.shape))
            .opacity(b.opacity)
            .offset(x: b.offset)
            .allowsHitTesting(b.live)
            .accessibilityHidden(!b.live)
            .position(x: b.frame.midX, y: b.frame.midY)
    }

    /// The view bar, along the bottom or down the right edge. On the band it comes in with it.
    private func duoBar(_ b: Duo.Bar, e: CGFloat, band: Duo.Band?) -> some View {
        let shown = band?.opacity ?? Double(min(1, max(0, (e - 0.3) / 0.7)))
        let grow = band == nil ? 0.92 + 0.08 * shown : 1
        let slide = band?.offset ?? CGFloat(1 - shown) * 24
        return viewBarBody(BarShape(inset: 0, height: b.thickness, left: b.first, right: b.last),
                           width: b.length, vertical: b.vertical)
            .id(systemLight)            // new type face, so built again
            .opacity(shown)
            .scaleEffect(grow, anchor: b.vertical ? .trailing : .bottom)
            .offset(x: b.vertical ? slide : 0, y: b.vertical ? 0 : slide)
            .allowsHitTesting(expanded)
            .accessibilityHidden(!expanded)
            .position(x: b.frame.midX, y: b.frame.midY)
    }

    /// Part folded there's no pulling the card bigger: back to the wheel.
    private func foldFlat() {
        guard expanded || expansion != 0 else { return }
        withAnimation(.spring(response: 0.46, dampingFraction: 0.84)) {
            expansion = 0
            expanded = false
            editing = false
        }
    }

    /// A Duo card's shape, and the room its content keeps (see `Duo.Layout`).
    private struct CardStyle {
        var radii: RectangleCornerRadii
        var content: EdgeInsets
        var aside: EdgeInsets
    }

    /// The Duo's wheels: what they set that an iPhone's take from their size.
    private struct WheelTune {
        var expansion: CGFloat
        var detail: CGFloat
        var arcSpan: Double = 100
        var glyphTurn: Double = 0
        var labelsInward: Bool
        var keySpots: ClickWheel.KeySpots? = nil
        var band: ClickWheel.Band? = nil
        var restDiameter = Duo.diameter
    }

    // MARK: Expanded mode

    /// The view bar, across the foot of the screen: each end is concentric with the display's
    /// corner beside it, and the pick inside is concentric with the bar.
    struct BarShape {
        var inset: CGFloat
        var height: CGFloat
        /// The radii of its left and right ends: half its height, unless that corner of the
        /// display is tighter.
        var left: CGFloat
        var right: CGFloat
        var top: CGFloat { inset + height }
    }

    private static func barShape(corners: DisplayCorners?, screen: CGSize, inset: EdgeInsets) -> BarShape {
        // The system's own radii; until they're known (or if they ever read as square on a
        // phone with round corners), the radius for this size of iPhone.
        var left = corners?.bottomLeft ?? 0
        var right = corners?.bottomRight ?? 0
        if max(left, right) == 0 {
            left = displayRadius(safeTop: inset.top, width: screen.width)
            right = left
        }
        let r = max(left, right)
        guard r > 0 else { return BarShape(inset: 8, height: 64, left: 32, right: 32) }
        // As tall as it can be while staying at least 8 points in from the screen's edge.
        let barInset = max(8, r - 34)
        let height = 2 * (r - barInset)
        func end(_ corner: CGFloat) -> CGFloat { min(height / 2, max(12, corner - barInset)) }
        return BarShape(inset: barInset, height: height, left: end(left), right: end(right))
    }

    /// The display's corner radius for each size of iPhone that runs iOS 27, told apart by the
    /// safe area's top inset in portrait and the width. Only a fallback: the radius is read
    /// from the system (`DisplayCornerReader`).
    private static func displayRadius(safeTop: CGFloat, width: CGFloat) -> CGFloat {
        switch safeTop.rounded() {
        case ..<21: return 0                                  // SE (2nd and 3rd generation)
        case 44: return 39                                    // 11 Pro, 11 Pro Max
        case 48: return 41.5                                  // 11
        case 50: return 44                                    // 12 mini, 13 mini
        case 47: return width > 400 ? 53.33 : 47.33           // 12, 13, 14, 16e, 17e; Pro Max and Plus
        case 59: return 55                                    // 14 Pro to 16 Plus
        case 62, 68: return 62                                // 16 Pro to 18 Pro Max, Air
        case 82: return 55                                    // Duo, unfolded
        default: return safeTop >= 54 ? 55 : 44
        }
    }

    /// The wheel in the expanded mode: grown just enough that the view bar fits inside it, and
    /// sunk until three fifths of it is below the screen.
    private struct Sunk {
        var scale: CGFloat      // the grown wheel's size, against its usual size
        var drop: CGFloat       // how far its centre moves down
        var growth: CGFloat     // how far the card's foot moves down
        var spread: Double      // how far round the side keys go
    }

    /// `below`: the wheel's usual gap to the bottom of the screen.
    private static func sunk(_ d: CGFloat, below: CGFloat, screen: CGSize, bar: BarShape) -> Sunk {
        let hidden = ClickWheel.hiddenFraction
        let big = max(d, wheelHolding(bar, screen: screen))
        let k = big / d
        let band = ClickWheel.topBand(for: d)
        // Its centre ends up `(hidden - 1/2)` of it below the screen.
        let drop = below + d / 2 + (hidden - 0.5) * big
        let growth = below + d + band - (1 - hidden) * big - k * band
        // The keys are placed on the wheel at its usual size and grow with it.
        let spread = ClickWheel.keySpread(diameter: d, clearance: (bar.top + (hidden - 0.5) * big) / k)
        return Sunk(scale: k, drop: drop, growth: growth, spread: spread)
    }

    /// The smallest sunk wheel with the whole view bar inside its rim, with a little room.
    private static func wheelHolding(_ bar: BarShape, screen: CGSize) -> CGFloat {
        let hidden = ClickWheel.hiddenFraction
        let barTop = screen.height - bar.top
        // Each end's farthest point from the wheel's centre is on the arc of its top corner.
        let ends = [(x: bar.inset + bar.left, y: barTop + bar.left, r: bar.left),
                    (x: screen.width - bar.inset - bar.right, y: barTop + bar.right, r: bar.right)]
        func fits(_ radius: CGFloat) -> Bool {
            let centre = CGPoint(x: screen.width / 2, y: screen.height + (2 * hidden - 1) * radius)
            let rim = 6 * radius / 158 + 6
            return ends.allSatisfy { hypot($0.x - centre.x, $0.y - centre.y) + $0.r + rim <= radius }
        }
        var lo: CGFloat = 10, hi: CGFloat = 5000
        for _ in 0..<40 {
            let mid = (lo + hi) / 2
            if fits(mid) { hi = mid } else { lo = mid }
        }
        return 2 * hi
    }

    /// The four views. Touch one, or slide along, and it shows, with one firm click.
    private func viewBar(_ bar: BarShape, width: CGFloat) -> some View {
        let shown = min(1, max(0, (expansion - 0.3) / 0.7))
        return viewBarBody(bar, width: width)
            .opacity(shown)
            .scaleEffect(0.92 + 0.08 * shown, anchor: .bottom)
            .offset(y: (1 - shown) * 24)
            .allowsHitTesting(expanded)
            .accessibilityHidden(!expanded)
    }

    /// The view bar itself, `width` long. `vertical`: turned to run down the screen, the first
    /// view at the top, its labels upright.
    @ViewBuilder
    private func viewBarBody(_ bar: BarShape, width: CGFloat, vertical: Bool = false) -> some View {
        let height = bar.height
        let shape = UnevenRoundedRectangle(topLeadingRadius: bar.left, bottomLeadingRadius: bar.left,
                                           bottomTrailingRadius: bar.right, topTrailingRadius: bar.right)
        let count = AppView.allCases.count
        // The pick is the cards' row cursor laid on its side, as on the wheel's menu: it waits
        // on its view as the finger slides off, follows slowly, then faster, turning to glass
        // that bends the labels under it, and lands white on the next view halfway there. A
        // capsule, except at a tighter end, where it follows that end.
        let pick = RowCursor(cursor: view.rawValue, progress: barTrack?.pull(from: view.rawValue) ?? 0,
                             rows: 0...(count - 1))
        let strip = HStack(spacing: 0) {
            ForEach(AppView.allCases) { v in
                let on = v == view
                Text(v.label.uppercased())
                    .font(ZFont.mono(12))
                    .tracking(1)
                    // Turned, the bar's labels are drawn upright over it instead.
                    .foregroundStyle(vertical ? Color.clear : Z.ink.mix(with: Z.page, by: pick.lit(v.rawValue)))
                    .lineLimit(1)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel(v.kicker)
                    .accessibilityAddTraits(on ? [.isButton, .isSelected] : .isButton)
                    .accessibilityAction { pickBar(v) }
            }
        }
        .modifier(SlotLens(pick, count: count, inset: Self.barPickInset))
        .background {
            SlotHighlight(pick, count: count, inset: Self.barPickInset,
                          firstEnd: max(4, bar.left - Self.barPickInset),
                          lastEnd: max(4, bar.right - Self.barPickInset))
        }
        .frame(width: width, height: height)
        .animation(ClickWheel.landing, value: view)
        .contentShape(shape)
        .glassEffect(.regular, in: shape)
        .gesture(DragGesture(minimumDistance: 0)
            .onChanged { g in
                let f = Double(g.location.x / (width / CGFloat(count))) - 0.5
                if barTrack == nil {
                    barTrack = SlideTrack(at: f)
                } else {
                    withAnimation(ClickWheel.following) { barTrack?.move(to: f) }
                }
                let slot = Int((g.location.x / (width / CGFloat(count))).rounded(.down))
                pickBar(AppView(rawValue: min(count - 1, max(0, slot))) ?? view)
            }
            .onEnded { _ in
                withAnimation(ClickWheel.landing) { barTrack = nil }
            })
        if vertical {
            strip
                .rotationEffect(.degrees(90))
                .frame(width: height, height: width)
                .overlay {
                    VStack(spacing: 0) {
                        ForEach(AppView.allCases) { v in
                            Text(v.label.uppercased())
                                .font(ZFont.mono(12))
                                .tracking(1)
                                .foregroundStyle(Z.ink.mix(with: Z.page, by: pick.lit(v.rawValue)))
                                .lineLimit(1)
                                .frame(maxWidth: .infinity, maxHeight: .infinity)
                        }
                    }
                    .animation(ClickWheel.landing, value: view)
                    .allowsHitTesting(false)
                    .accessibilityHidden(true)
                }
        } else {
            strip
        }
    }

    private static let barPickInset: CGFloat = 6

    private func pickBar(_ v: AppView) {
        guard v != view else { return }
        hPick += 1
        jump(to: v)
    }

    /// The pull bar: like a sheet's grabber, at the card's foot. It shows while the card is
    /// touched, and for a moment after.
    private var grabber: some View {
        Capsule()
            .fill(Z.ink.opacity(pullFrom == nil ? 0.4 : 0.7))
            .frame(width: 36, height: 5)
            .padding(.bottom, 6)
            .opacity(grabberShown || pullFrom != nil ? 1 : 0)
            .animation(.easeOut(duration: 0.25), value: grabberShown)
            .animation(.easeOut(duration: 0.15), value: pullFrom == nil)
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }

    /// The pull bar on a card pulled sideways (the Duo in landscape): at its trailing edge.
    private var sideGrabber: some View {
        Capsule()
            .fill(Z.ink.opacity(pullFrom == nil ? 0.4 : 0.7))
            .frame(width: 5, height: 36)
            .padding(.trailing, 6)
            .opacity(grabberShown || pullFrom != nil ? 1 : 0)
            .animation(.easeOut(duration: 0.25), value: grabberShown)
            .animation(.easeOut(duration: 0.15), value: pullFrom == nil)
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }

    /// Every touch on the card shows the pull bar. One that starts on the bar and goes along
    /// `axis` (down, or on the Duo in landscape, right) pulls the card: it follows the finger,
    /// held back past either end, and on letting go springs to whichever mode the finger was
    /// heading for.
    private func cardTouch(size: CGSize, travel: CGFloat, axis: Axis = .vertical) -> some Gesture {
        DragGesture(minimumDistance: 0)
            .onChanged { g in
                if !cardTouched {
                    cardTouched = true
                    grabberHide?.cancel()
                    grabberShown = true
                }
                let along = axis == .vertical ? g.translation.height : g.translation.width
                if pullFrom == nil {
                    let start = g.startLocation
                    let onBar = axis == .vertical
                        ? abs(start.x - size.width / 2) < 90 && start.y > size.height - 44
                        : abs(start.y - size.height / 2) < 90 && start.x > size.width - 44
                    let across = axis == .vertical ? g.translation.width : g.translation.height
                    guard onBar, !paging, !holding, abs(along) > 6, abs(along) > abs(across) else { return }
                    pullFrom = expansion
                }
                guard let from = pullFrom, travel > 0 else { return }
                var still = Transaction()
                still.disablesAnimations = true
                withTransaction(still) {
                    expansion = Self.heldBack(from + along / travel)
                }
            }
            .onEnded { g in
                cardTouched = false
                hideGrabber()
                guard let from = pullFrom else { return }
                pullFrom = nil
                let along = axis == .vertical ? g.translation.height + g.velocity.height * 0.2
                                              : g.translation.width + g.velocity.width * 0.2
                let projected = from + along / max(1, travel)
                setExpanded(projected > 0.5)
            }
    }

    /// Past either end the pull gives less and less.
    private static func heldBack(_ p: CGFloat) -> CGFloat {
        let give: CGFloat = 0.1
        if p > 1 { let over = p - 1; return 1 + give * over / (over + give) }
        if p < 0 { let over = -p; return -give * over / (over + give) }
        return p
    }

    private func setExpanded(_ on: Bool) {
        let changed = on != expanded
        withAnimation(.spring(response: 0.46, dampingFraction: 0.84)) {
            expansion = on ? 1 : 0
            expanded = on
            if changed { editing = false }
        }
        if changed { hPull += 1 }
    }

    private func hideGrabber() {
        grabberHide?.cancel()
        guard !LaunchOptions.showGrabber else { return }
        grabberHide = Task {
            try? await Task.sleep(for: .seconds(1.5))
            guard !Task.isCancelled else { return }
            grabberShown = false
        }
    }

    /// The phone's light or dark setting moved: change layout, smoothly once the app is up.
    /// The type goes a step heavier on white, where thin strokes look thinner; the new layout
    /// is built with it.
    private func setSystemLight(_ light: Bool) {
        ZFont.face = ZFont.face(light: light && !LaunchOptions.plainLight)
        guard styleKnown else {
            systemLight = light
            styleKnown = true
            return
        }
        withAnimation(.smooth(duration: 0.45)) { systemLight = light }
    }

    // MARK: Pieces

    /// The four cards, each its own glass card, side by side. Drag sideways and the strip
    /// follows the finger exactly; let go and it springs on to the next card with the finger's
    /// speed, or back. In portrait the cards run to the screen's edges (on a screen wider than
    /// the column they fade to black over the `margin` beside it); in landscape (no margin) the
    /// strip is clipped to the card so cards don't slide over the wheel.
    private func cards(margin: CGFloat?, travel: CGFloat, style: CardStyle? = nil, axis: Axis = .vertical) -> some View {
        GeometryReader { geo in
            let w = geo.size.width
            let stride = w + Self.cardGap
            HStack(spacing: Self.cardGap) {
                ForEach(AppView.allCases) { v in
                    card(v, style: style)
                        .frame(width: w, height: geo.size.height)
                }
            }
            .offset(x: -CGFloat(view.rawValue) * stride + pageDrag)
            .keyframeAnimator(initialValue: CGFloat(0), trigger: bounceTick) { strip, x in
                strip.offset(x: x)
            } keyframes: { _ in
                // Starts afresh every jump, so a fast run through the menu bounces each card
                // exactly like a single jump.
                KeyframeTrack {
                    MoveKeyframe(bounceFrom * 22)
                    SpringKeyframe(0, spring: Spring(response: 0.34, dampingRatio: 0.52))
                }
            }
            .frame(width: w, height: geo.size.height, alignment: .leading)
            .contentShape(.rect)
            .simultaneousGesture(pageSwipe(stride: stride))
            .overlay(alignment: axis == .vertical ? .bottom : .trailing) {
                if axis == .vertical { grabber } else { sideGrabber }
            }
            .simultaneousGesture(cardTouch(size: geo.size, travel: travel, axis: axis),
                                 including: travel > 0 ? .all : .subviews)
            .accessibilityAction(named: expanded ? "Shrink card" : "Expand card") { setExpanded(!expanded) }
        }
        .modifier(StripEdges(margin: margin, shape: style.map { UnevenRoundedRectangle(cornerRadii: $0.radii) }))
        .opacity(appeared ? 1 : 0)
        .offset(y: appeared ? 0 : 18)
    }

    @ViewBuilder
    private func card(_ v: AppView, style: CardStyle? = nil) -> some View {
        if let style {
            // The Duo's: its corners follow the display's where it meets them.
            let shape = UnevenRoundedRectangle(cornerRadii: style.radii)
            screen(v, style: style)
                .padding(v == .play ? EdgeInsets() : style.content + style.aside)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                .clipShape(shape)
                .glassEffect(.regular, in: shape)
                .allowsHitTesting(v == view)
                .accessibilityHidden(v != view)
        } else {
            screen(v)
                .padding(v == .play ? 0 : Z.cardInset)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                .clipShape(.rect(cornerRadius: Z.cardRadius))
                .glassEffect(.regular, in: .rect(cornerRadius: Z.cardRadius))
                .allowsHitTesting(v == view)
                .accessibilityHidden(v != view)
        }
    }

    @ViewBuilder private func screen(_ v: AppView, style: CardStyle? = nil) -> some View {
        switch v {
        case .play:
            NowPlayingScreen(np: store.nowPlaying, artwork: store.artwork, hint: store.nothingPlayingHint,
                             karaoke: store.state.karaoke, status: statusText, trackForward: trackForward,
                             insets: style?.content ?? NowPlayingScreen.cardInsets,
                             headerInsets: style?.aside ?? EdgeInsets(),
                             onTap: expanded ? {
                                 hTap += 1
                                 withAnimation(Self.wheelEase) { store.togglePlay() }
                             } : nil)
        case .input:
            InputScreen(active: store.state.input, available: store.state.available,
                        cursor: inputCursor, motion: view == .input ? motion : nil,
                        lift: min(1, max(0, expansion))) { index in tapInput(index) }
        case .eq:
            EQScreen(gains: store.state.eq, band: eqBand,
                     onBand: { band in
                         guard band != eqBand else { return }
                         hTap += 1
                         withAnimation(.spring(response: 0.3, dampingFraction: 0.7)) { eqBand = band }
                     },
                     onPreset: { preset in
                         // The preset's button plays the one haptic, as it goes down.
                         withAnimation(.spring(response: 0.4, dampingFraction: 0.6)) { store.apply(preset) }
                     },
                     onGain: { band, gain in
                         if band != eqBand {
                             withAnimation(.spring(response: 0.3, dampingFraction: 0.7)) { eqBand = band }
                         }
                         let g = store.state.eq[band]
                         guard gain != g else { return }
                         withAnimation(Self.turnEase) { _ = store.nudgeEQ(band: band, by: gain - g) }
                         hStep += 1
                     },
                     roomOn: store.state.calStored && store.state.calOn,
                     onRoom: { showRoom = true },
                     onHold: { holding = $0 })
        case .mode:
            ModeScreen(state: store.state, live: store.live, link: linkText, cursor: modeCursor, editing: editing,
                       motion: view == .mode ? motion : nil, direct: expanded,
                       lift: min(1, max(0, expansion)),
                       pressed: pressedControl,
                       scrollLocked: paging || pullFrom != nil || holding,
                       onTap: { row in tapMode(row) },
                       onLevel: { row, level in dragLevel(row: row, to: level) },
                       onHold: { holding = $0 })
        }
    }

    private func wheel(_ d: CGFloat, edgeToEdge: Bool, spread: Double, labelRoom: CGFloat = .infinity,
                       tune: WheelTune? = nil) -> some View {
        ClickWheel(view: Binding(get: { view }, set: { jump(to: $0) }),
                   diameter: d,
                   // Expanded, beyond the arc's ends is under the view bar.
                   arcLabelsInward: tune?.labelsInward ?? (edgeToEdge || expanded),
                   centerAction: centerAction,
                   isPlaying: store.nowPlaying.isPlaying,
                   feel: wheelFeel,
                   // Expanded, the EQ's bands are touched directly: the side keys stay skips.
                   sideKeys: view == .eq && !expanded ? .arrows("band") : .tracks,
                   volume: store.state.volume,
                   // Greyed while the wheel scrubs, as on the other cards.
                   volumeLive: view == .play && !scrubbing,
                   volumePerClick: Double(Self.volumeStep),
                   volumeActive: showVolume,
                   linked: shownLink == .connected,
                   linking: shownLink == .connecting,
                   linkStatus: linkStatus,
                   linkLabel: linkText,
                   accessibilityValue: wheelValue,
                   motion: motion,
                   debugPress: LaunchOptions.debugPress,
                   expansion: tune?.expansion ?? (verticalSize == .compact ? 0 : expansion),
                   keySpread: spread,
                   arcLabelRoom: labelRoom,
                   detail: tune?.detail,
                   arcSpan: tune?.arcSpan ?? 100,
                   turnGain: 100 / (tune?.arcSpan ?? 100),
                   glyphTurn: tune?.glyphTurn ?? 0,
                   restDiameter: tune?.restDiameter,
                   keySpots: tune?.keySpots,
                   band: tune?.band,
                   onRotate: rotate,
                   onCenter: center,
                   onPrevious: { side(-1) },
                   onNext: { side(1) },
                   onPlayPause: {
                       withAnimation(Self.wheelEase) { store.togglePlay() }
                   },
                   onMenu: { showDevices = true },
                   // A scrub is sent as one seek, once the finger is off and the wheel still.
                   onRest: { store.commitScrub() })
            .scaleEffect(appeared ? 1 : 0.86)
            .opacity(appeared ? 1 : 0)
    }

    // MARK: Labels

    /// Where the sound comes from, for the Now Playing card: "Demo · BT · Stereo".
    private var statusText: String {
        let base = "\(store.state.input.short) · \(store.state.channel.name)"
        switch store.status {
        case .demo: return "Demo · " + base
        case .connecting: return "Connecting…"
        case .connected: return base
        case .offline: return "Offline"
        }
    }

    /// The board link as the wheel shows it. A launch option can stage it, for screenshots.
    private var shownLink: LinkStatus { LaunchOptions.linkPreview ?? store.status }

    /// The little status under the wheel's mark.
    private var linkStatus: String {
        switch shownLink {
        case .demo: "DEMO"
        case .connecting: "CONNECTING"
        case .connected: "CONNECTED"
        case .offline: "OFFLINE"
        }
    }

    /// The board link, for the Mode screen's Board row and the wheel's mark.
    private var linkText: String {
        switch store.status {
        case .demo: "Demo board"
        case .connecting: "Connecting…"
        case .connected: store.state.name
        case .offline: "Not connected"
        }
    }

    /// One word under the centre's icons: what tapping it does here.
    private var centerAction: String {
        switch view {
        case .play:
            return scrubbing ? "VOLUME" : "SCRUB"
        case .input:
            let source = InputSource.allCases[inputCursor]
            if source == store.state.input { return "ACTIVE" }
            return store.state.available.contains(source) ? "SELECT" : "UNAVAILABLE"
        case .eq:
            return "RESET"
        case .mode:
            if let c = cursorControl {
                switch c.kind {
                case .button: return "PRESS"
                case .toggle: return c.isOn ? "TURN OFF" : "TURN ON"
                case .slider: return editing ? "DONE" : "EDIT"
                }
            }
            switch modeCursor {
            case 0: return "SWAP"
            case 1: return store.state.karaoke ? "TURN OFF" : "TURN ON"
            case 2: return editing ? "DONE" : "EDIT"
            default: return "BOARDS"
            }
        }
    }

    /// The Mode card's last row: Board, or the last custom control.
    private var modeLastRow: Int { ModeScreen.firstCustom - 1 + store.state.custom.count }

    /// The custom control in Mode row `row`, if it's one.
    private func control(at row: Int) -> CustomControl? {
        let k = row - ModeScreen.firstCustom
        return store.state.custom.indices.contains(k) ? store.state.custom[k] : nil
    }

    /// The custom control under the Mode card's cursor, if it's on one.
    private var cursorControl: CustomControl? { control(at: modeCursor) }

    /// How far apart the wheel's clicks are, and how hard, for what it's changing.
    private var wheelFeel: WheelFeel {
        switch view {
        case .play: .fine
        case .input: .options
        case .eq: .eq
        case .mode: editing ? .fine : .options
        }
    }

    private var wheelValue: String {
        switch view {
        case .play where scrubbing:
            "\(Self.spoken(store.nowPlaying.position)) of \(Self.spoken(store.nowPlaying.duration))"
        case .play: "Volume \(store.state.volume) percent"
        case .input: InputSource.allCases[inputCursor].name
        case .eq: "\(EQBands.labels[eqBand]) hertz, \(store.state.eq[eqBand]) decibels"
        case .mode:
            if let c = cursorControl {
                switch c.kind {
                case .button: c.name
                case .toggle: "\(c.name) \(c.isOn ? "on" : "off")"
                case .slider: "\(c.name) \(c.level) percent"
                }
            } else {
                switch modeCursor {
                case 0: "Output \(store.state.channel.name)"
                case 1: "Karaoke \(store.state.karaoke ? "on" : "off")"
                case 2: "LEDs \(store.state.led) percent"
                default: "Board, \(linkText)"
                }
            }
        }
    }

    // MARK: Wheel behaviour

    /// How the card answers the wheel: ease-out only, so it moves the moment you do and settles.
    private static let wheelEase = Animation.easeOut(duration: 0.22)
    /// For a turn, shorter still: a coasting wheel can step every few frames.
    private static let turnEase = Animation.easeOut(duration: 0.14)

    /// One click's step on each slider: one tick of its scale.
    static let volumeStep = 5
    private static let eqStep = 2
    private static let ledStep = 5

    /// "2 minutes 41 seconds", for VoiceOver.
    private static func spoken(_ t: Double) -> String {
        let s = max(0, Int(t))
        return "\(s / 60) minutes \(s % 60) seconds"
    }

    /// One click of the wheel: exactly one step of what the screen shows.
    private func rotate(_ step: Int) -> WheelResult {
        switch view {
        case .play where scrubbing:
            // One tick of the card's track row.
            return store.scrub(step, ticks: TickRow.standard)
        case .play:
            // No animation: the volume arc follows the wheel itself.
            let v = store.state.volume
            let result = store.nudgeVolume(Self.gridStep(v, Self.volumeStep, step) - v)
            flashVolume()
            return result
        case .input:
            let next = inputCursor + step
            let rows = InputSource.allCases.indices
            guard rows.contains(next) else { return .blocked }
            inputCursor = next      // the wheel's landing animation moves the cursor
            return next == rows.first || next == rows.last ? .movedToEnd : .moved
        case .eq:
            let g = store.state.eq[eqBand]
            var result = WheelResult.ignored
            withAnimation(Self.turnEase) {
                result = store.nudgeEQ(band: eqBand, by: Self.gridStep(g, Self.eqStep, step) - g)
            }
            return result
        case .mode:
            if editing {
                var result = WheelResult.ignored
                if let c = cursorControl {
                    guard c.kind == .slider else { return .ignored }
                    let l = c.level
                    withAnimation(Self.turnEase) {
                        result = store.nudgeControl(c.id, by: Self.gridStep(l, Self.ledStep, step) - l)
                    }
                } else {
                    let l = store.state.led
                    withAnimation(Self.turnEase) { result = store.nudgeLED(Self.gridStep(l, Self.ledStep, step) - l) }
                }
                return result
            }
            let next = modeCursor + step
            guard (0...modeLastRow).contains(next) else { return .blocked }
            modeCursor = next       // the wheel's landing animation moves the cursor
            return next == 0 || next == modeLastRow ? .movedToEnd : .moved
        }
    }

    /// The wheel's left and right keys: on the EQ card they step through the bands (a thud at
    /// either end); everywhere else they skip tracks.
    private func side(_ step: Int) {
        switch view {
        case .eq where !expanded:
            let next = eqBand + step
            guard EQBands.labels.indices.contains(next) else { hBump += 1; return }
            withAnimation(.spring(response: 0.3, dampingFraction: 0.7)) { eqBand = next }
        default:
            trackForward = step > 0
            withAnimation(Self.wheelEase) { step > 0 ? store.next() : store.previous() }
        }
    }

    /// The next mark on a scale of `size` from `value`, `step` marks along. A value between
    /// marks first lands on the nearest mark in the direction of the turn.
    private static func gridStep(_ value: Int, _ size: Int, _ step: Int) -> Int {
        let marks = Double(value) / Double(size)
        let base = Int(step > 0 ? marks.rounded(.down) : marks.rounded(.up))
        return (base + step) * size
    }

    /// The centre's tap, for this screen. Also a tap on the chosen Mode row.
    private func center() {
        switch view {
        case .play:
            withAnimation(Self.wheelEase) { scrubbing.toggle() }
        case .input:
            chooseInput(at: inputCursor)
        case .eq:
            guard store.state.eq[eqBand] != 0 else { hBump += 1; return }
            withAnimation(Self.wheelEase) { store.resetEQ(band: eqBand) }
        case .mode:
            if let c = cursorControl {
                if c.kind == .slider {
                    withAnimation(Self.wheelEase) { editing.toggle() }
                } else {
                    act(on: c)
                }
                return
            }
            switch modeCursor {
            case 0:
                hThunk += 1
                withAnimation(Self.wheelEase) { store.toggleChannel() }
            case 1:
                hThunk += 1
                withAnimation(Self.wheelEase) { store.toggleKaraoke() }
            case 2:
                withAnimation(Self.wheelEase) { editing.toggle() }
            default:
                showDevices = true
            }
        }
    }

    private func tapInput(_ index: Int) {
        if index != inputCursor {
            withAnimation(Self.wheelEase) { inputCursor = index }
        }
        chooseInput(at: index)
    }

    private func chooseInput(at index: Int) {
        let source = InputSource.allCases[index]
        guard store.state.available.contains(source) else { hWarn += 1; return }
        guard source != store.state.input else { hTap += 1; return }
        hSuccess += 1
        withAnimation(Self.wheelEase) { store.select(source) }
    }

    private func tapMode(_ row: Int) {
        if expanded {
            // Touched directly, a row acts at once. The LED row's brightness is dragged.
            if row != modeCursor {
                withAnimation(Self.wheelEase) { modeCursor = row }
            }
            if let c = control(at: row) {
                // A slider is dragged, like the LEDs.
                if c.kind == .slider { hTap += 1 } else { act(on: c) }
                return
            }
            switch row {
            case 0:
                hThunk += 1
                withAnimation(Self.wheelEase) { store.toggleChannel() }
            case 1:
                hThunk += 1
                withAnimation(Self.wheelEase) { store.toggleKaraoke() }
            case 2:
                hTap += 1
            default:
                showDevices = true
            }
            return
        }
        if row != modeCursor {
            hTap += 1
            withAnimation(Self.wheelEase) {
                modeCursor = row
                editing = false
            }
            return
        }
        center()
    }

    /// Presses a custom button, or switches a custom toggle: one firm haptic, as the app's own
    /// rows give.
    private func act(on c: CustomControl) {
        hThunk += 1
        switch c.kind {
        case .button:
            store.pressControl(c.id)
            pressedControl = c.id
            pressedClear?.cancel()
            pressedClear = Task {
                try? await Task.sleep(for: .seconds(1.2))
                guard !Task.isCancelled else { return }
                pressedControl = nil
            }
        case .toggle:
            withAnimation(Self.wheelEase) { store.toggleControl(c.id) }
        case .slider:
            break
        }
    }

    /// A Mode slider dragged along its row (the expanded mode).
    private func dragLevel(row: Int, to level: Int) {
        if modeCursor != row { withAnimation(Self.wheelEase) { modeCursor = row } }
        if let c = control(at: row) {
            guard c.kind == .slider, level != c.level else { return }
            withAnimation(Self.turnEase) { _ = store.nudgeControl(c.id, by: level - c.level) }
        } else {
            let l = store.state.led
            guard level != l else { return }
            withAnimation(Self.turnEase) { _ = store.nudgeLED(level - l) }
        }
        hStep += 1
    }

    /// The board can add and take away custom controls at any time: keeps the Mode cursor on a
    /// row that's there, and stops setting a slider that's gone.
    private func keepModeCursor() {
        if modeCursor > modeLastRow {
            modeCursor = modeLastRow
            editing = false
        }
        if editing, modeCursor >= ModeScreen.firstCustom, cursorControl?.kind != .slider {
            editing = false
        }
    }

    private func flashVolume() {
        if !showVolume { showVolume = true }
        volumeHide?.cancel()
        volumeHide = Task {
            try? await Task.sleep(for: .seconds(1.4))
            guard !Task.isCancelled else { return }
            showVolume = false
        }
    }

    /// Makes `next` the current view. The caller decides how the cards move.
    private func setView(_ next: AppView) {
        if next == .input {
            inputCursor = InputSource.allCases.firstIndex(of: store.state.input) ?? 0
        }
        editing = false
        view = next
    }

    /// From the wheel's menu: the card is there at once, a little in from the side it came
    /// from, and bounces into place.
    private func jump(to next: AppView) {
        guard next != view else { return }
        bounceFrom = next.rawValue > view.rawValue ? 1 : -1
        withTransaction(Transaction()) {
            setView(next)
            pageDrag = 0
        }
        bounceTick += 1
    }

    /// Drag the cards sideways. They follow the finger exactly, and resist past the first and
    /// last card. Let go and they carry the finger's speed on to the next card, or back.
    private func pageSwipe(stride: CGFloat) -> some Gesture {
        DragGesture(minimumDistance: 12)
            .onChanged { g in
                if pullFrom != nil || holding {
                    if paging {
                        paging = false
                        withAnimation(.spring(response: 0.36, dampingFraction: 0.8)) { pageDrag = 0 }
                    }
                    return
                }
                if !paging {
                    guard abs(g.translation.width) > abs(g.translation.height) else { return }
                    paging = true
                }
                let x = g.translation.width
                let pastEnd = (x > 0 && view == AppView.allCases.first) || (x < 0 && view == AppView.allCases.last)
                var still = Transaction()
                still.disablesAnimations = true
                withTransaction(still) {
                    pageDrag = pastEnd ? x / (1 + abs(x) / stride) * 0.55 : x
                }
            }
            .onEnded { g in
                guard paging else { return }
                paging = false
                let x = g.translation.width
                let v = g.velocity.width
                let projected = x + v * 0.18
                var target = view.rawValue
                if projected < -stride * 0.4 { target += 1 } else if projected > stride * 0.4 { target -= 1 }
                let next = AppView(rawValue: target) ?? view
                // The same settle every time, however fast the flick.
                let changed = next != view
                withAnimation(.spring(response: 0.36, dampingFraction: 0.8)) {
                    if changed { setView(next) }
                    pageDrag = 0
                }
                if changed { hTap += 1 }
            }
    }
}

#Preview("Play") {
    ZboardRootView(startView: .play).environment(BoardStore()).preferredColorScheme(.dark)
}

#Preview("Input") {
    ZboardRootView(startView: .input).environment(BoardStore()).preferredColorScheme(.dark)
}

#Preview("EQ") {
    ZboardRootView(startView: .eq).environment(BoardStore()).preferredColorScheme(.dark)
}

#Preview("Mode") {
    ZboardRootView(startView: .mode).environment(BoardStore()).preferredColorScheme(.dark)
}

/// The card strip's outer edges. In portrait the cards run out to the screen's edges and fade
/// to black across the margin there; in landscape they're clipped to the card's own frame.
private struct StripEdges: ViewModifier {
    let margin: CGFloat?
    /// The card's own shape, to clip to where it isn't the usual round rectangle (the Duo's).
    var shape: UnevenRoundedRectangle? = nil

    func body(content: Content) -> some View {
        if margin == nil, let shape {
            content.clipShape(shape)
        } else if margin == 0 {
            content
        } else if let margin {
            content.mask {
                HStack(spacing: 0) {
                    LinearGradient(colors: [.clear, .black], startPoint: .leading, endPoint: .trailing)
                        .frame(width: margin)
                    Color.black
                    LinearGradient(colors: [.black, .clear], startPoint: .leading, endPoint: .trailing)
                        .frame(width: margin)
                }
                .padding(.horizontal, -margin)
                .padding(.vertical, -80)
            }
        } else {
            content.clipShape(.rect(cornerRadius: Z.cardRadius))
        }
    }
}
