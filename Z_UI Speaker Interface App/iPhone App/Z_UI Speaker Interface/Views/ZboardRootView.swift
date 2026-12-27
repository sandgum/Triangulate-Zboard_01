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
//    Mode   turn = move cursor, or LED level 5%      centre = toggle / edit / open the board sheet or the setup guide
//  The Triangulate mark at the top of the wheel opens the board sheet.
//  Under a pulled card the wheel doesn't turn. The cards are touched directly there, and the
//  volume line is a slider.
//

import SwiftUI

struct ZboardRootView: View {
    @Environment(BoardStore.self) private var store
    @Environment(\.verticalSizeClass) private var verticalSize
    @Environment(\.scenePhase) private var scenePhase

    @State private var view: AppView
    @State private var inputCursor = 0
    @State private var eqBand = 1
    @State private var modeCursor = LaunchOptions.modeCursor ?? 0
    /// Leaving two-way, which asks first: a tweeter may still be on speaker B.
    @State private var askLeaveTwoWay = false
    /// The wheel sets the slider under the Mode card's cursor (the crossover, the LEDs, the chimes,
    /// or a custom slider).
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
    /// The update banner was put away, until there's something else to say.
    @State private var bannerAway = false
    @State private var bannerPull: CGFloat = 0
    @State private var appeared = false
    /// The phone is in light mode: the layout keeps clear of the screen's edges.
    @State private var systemLight = false
    @State private var styleKnown = false

    // The card strip: four cards side by side, moved by the finger or by the wheel's menu.
    @State private var paging = false
    @State private var bounceTick = 0              // each menu jump plays the same little bounce
    @State private var bounceFrom: CGFloat = 1     // the side the new card came from
    /// The wheel's part-turn toward its next click, for the cards' row cursors.
    @State private var motion = WheelMotion()

    // The expanded mode, which the app first opens in, and after that in whichever was last used
    // (`pulledDownKey`): pull the bar at the card's foot down and the card
    // grows down over the wheel, which sinks until three fifths of it is below the screen. `pull`
    // says how far, 0…1, following the finger with some weight (a little past either end, held
    // back, while pulled).
    @State private var pull: Pull = {
        let on = LaunchOptions.expanded ?? UserDefaults.standard.object(forKey: ZboardRootView.pulledDownKey).map { _ in
            UserDefaults.standard.bool(forKey: ZboardRootView.pulledDownKey)
        } ?? true
        return Pull(at: LaunchOptions.pull ?? (on ? 1 : 0), expanded: on)
    }()
    private static let pulledDownKey = "pulledDown"
    /// While the layout has no expanded mode: whether the card was in it.
    @State private var wasPulled: Bool?
    /// The setup guide is over everything.
    @State private var covered = false
    /// The words about the click wheel are up. They come once, after the setup guide.
    @State private var hinting = false
    @State private var wheelHinted = LaunchOptions.wheelHint ? false
        : LaunchOptions.demoTrack || UserDefaults.standard.bool(forKey: ZboardRootView.wheelHintedKey)
    private static let wheelHintedKey = "wheelHinted"
    /// A card's own control (an EQ column, the LED row) has the finger: the cards stay put.
    @State private var holding = false
    /// The finger along the view bar, for its pick.
    @State private var barTrack: SlideTrack?
    /// The display's corner radii, read from the system once the window is up.
    @State private var corners: DisplayCorners?
    /// A folding iPhone's hinge is part open.
    @State private var hingeHalf = false
    /// The layout the hinge asks for: 1 part folded, 0 open. `pull` has how far it's got.
    @State private var folded: CGFloat = 0
    /// Where the fold last was. The system stops saying once it's open, while the layout is still
    /// on its way there.
    @State private var lastFold: CGRect?
    /// Stands in for an iPhone Duo's display, for screenshots on another simulator.
    private let emulation: DuoEmulation?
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
            let inset = emulation?.inset ?? geo.safeAreaInsets
            let screen = emulation?.size ?? CGSize(width: geo.size.width + inset.leading + inset.trailing,
                                                   height: geo.size.height + inset.top + inset.bottom)
            let duo = emulation == nil ? duoPosture(geo, screen: screen, inset: inset) : emulation?.posture
            Group {
                if let duo {
                    duoLayout(duo, screen: screen, corners: emulation?.corners ?? Duo.corners(duo, read: corners))
                } else {
                    let bar = Self.barShape(corners: emulation?.corners ?? corners, screen: screen, inset: inset)
                    Group {
                        if systemLight {
                            insetLayout(screen: screen, inset: inset, bar: bar)
                        } else {
                            edgeLayout(screen: screen, inset: inset, bar: bar)
                        }
                    }
                    .frame(width: screen.width, height: screen.height)
                    .overlay(alignment: .top) {
                        // On its side, the card has it (`cardBanner`).
                        if verticalSize != .compact {
                            banner(width: min(screen.width, 440) - 2 * Z.cardInset, push: .vertical)
                                .padding(.top, inset.top + 12)
                        }
                    }
                    .overlay(alignment: .bottom) {
                        if verticalSize != .compact {
                            viewBar(bar, width: screen.width - 2 * bar.inset)
                                .padding(.bottom, bar.inset)
                                .id(systemLight)        // new type face, so built again
                        }
                    }
                }
            }
            // Not drawn while the guide covers it, which leaves the display more time for the guide.
            .opacity(covered ? 0 : 1)
            .overlay {
                if store.guiding {
                    let round = duo.map { Duo.corners($0, read: corners) } ?? corners ?? DisplayCorners()
                    SetupGuide(places: SetupPlaces(size: screen, inset: inset, corners: emulation?.corners ?? round, duo: duo)) { finished in
                        covered = false
                        withAnimation(.smooth(duration: 0.5)) { store.closeGuide() }
                        if finished { findBoard() }
                    }
                    .transition(.opacity)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .ignoresSafeArea()
            .onChange(of: duo?.half ?? false, initial: true) { was, half in setFolded(half, animated: was != half) }
            .onChange(of: duo.map { !$0.half } ?? (verticalSize != .compact), initial: true) { was, can in
                setPulls(can, animated: was != can && duo != nil)
            }
            .onChange(of: duo?.fold) { _, fold in if let fold { lastFold = fold } }
        }
        .background { SystemStyleReader { light in setSystemLight(light || LaunchOptions.light) } }
        .preferredColorScheme(LaunchOptions.light ? .light : nil)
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
        // Each time the app opens it looks for newer firmware for the board.
        .onChange(of: scenePhase, initial: true) { _, now in if now == .active { store.updates.appOpened() } }
        .onChange(of: musicNote) { if updateTitle == nil { bannerAway = false } }
        .onChange(of: updateTitle) { _, title in
            bannerAway = false
            if title == nil { return }
            if store.updates.phase == .installed { hSuccess += 1 }
            if case .failed = store.updates.phase { hWarn += 1 }
        }
        .task(id: store.updates.phase == .installed) {
            // The good news puts itself away.
            guard store.updates.phase == .installed, LaunchOptions.update == nil else { return }
            try? await Task.sleep(for: .seconds(8))
            if !Task.isCancelled { withAnimation(.smooth(duration: 0.35)) { store.updates.dismiss() } }
        }
        .task(id: store.guiding) {
            guard store.guiding else { return }
            try? await Task.sleep(for: .seconds(0.7))
            if store.guiding { covered = true }
        }
        .task(id: wheelHintDue) {
            guard wheelHintDue else { return showWheelHint(false) }
            try? await Task.sleep(for: .seconds(1))
            if Task.isCancelled { return }
            showWheelHint(true)
            // Long enough to read twice, and to try.
            try? await Task.sleep(for: .seconds(12))
            if !Task.isCancelled { wheelHintSeen() }
        }
        .onChange(of: view) { _, now in if now != .play { scrubbing = false } }
        .onChange(of: scrubbing) { store.commitScrub() }
        .onChange(of: store.state.custom) { keepModeCursor() }
        .onChange(of: store.state.modeRows) { old, new in modeRowsChanged(from: old, to: new) }
        .alert("Is a tweeter on Speaker B?", isPresented: $askLeaveTwoWay) {
            Button("Stay in 2-way", role: .cancel) {}
            Button("Switch to Stereo", role: .destructive) {
                withAnimation(Self.wheelEase) { store.select(.stereo) }
            }
        } message: {
            Text("The other modes send it bass, which can burn it out. Disconnect the tweeter first.")
        }
        .sensoryFeedback(.success, trigger: hSuccess)
        .sensoryFeedback(.selection, trigger: hTap)
        .sensoryFeedback(.impact(weight: .medium), trigger: hThunk)
        .sensoryFeedback(.impact(flexibility: .solid, intensity: 1), trigger: hBump)
        .sensoryFeedback(.warning, trigger: hWarn)
        .sensoryFeedback(.impact(flexibility: .rigid, intensity: 0.85), trigger: hPick)
        .sensoryFeedback(.impact(flexibility: .solid, intensity: 0.55), trigger: hStep)
        .task {
            // The board sheet's 3D model, once the screen has settled: it's there when asked for.
            try? await Task.sleep(for: .seconds(1.5))
            BoardModel.ready()
        }
        .onAppear {
            withAnimation(.spring(response: 0.8, dampingFraction: 0.72).delay(0.05)) { appeared = true }
            if !LaunchOptions.demoTrack { store.phone.start() }
            if let staged = LaunchOptions.cursorProgress { motion.progress = staged }
            if let staged = LaunchOptions.pageDrag { pull.page = staged }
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
            if let music = LaunchOptions.music {
                store.state.music = music
                store.state.musicFrom = music == .other ? "Pixel 10 Pro" : ""
            }
            if let output = LaunchOptions.output { store.state.channel = output }
            if LaunchOptions.pullTest {
                Task {
                    try? await Task.sleep(for: .seconds(2))
                    PullTest.run(pull) { setExpanded($0) }
                }
            }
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
                    .overlay { cardBanner }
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
            let strip = cards(margin: (screen.width - column) / 2, travel: x.growth,
                              settled: CGSize(width: column, height: card + (pull.rested ? x.growth : 0)))
            Pulled(pull: pull) { e, _ in
                ZStack(alignment: .top) {
                    wheel(d, edgeToEdge: true, spread: x.spread, labelRoom: (screen.width / 2 - 10) / x.scale, pulled: e)
                        .scaleEffect(1 + (x.scale - 1) * e, anchor: ClickWheel.centreAnchor(for: d))
                        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
                        .offset(y: x.drop * e)
                    strip
                        .environment(\.cardPose, CardPoses(moving: { [pull] in Self.pose(lift: pull.at) }))
                        .frame(width: column, height: max(120, card + x.growth * e))
                        .padding(.top, top)
                }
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
                    .overlay { cardBanner }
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
            let strip = cards(margin: (screen.width - column) / 2 + 20, travel: x.growth,
                              settled: CGSize(width: column - 40, height: card + (pull.rested ? x.growth : 0)))
            Pulled(pull: pull) { e, _ in
                ZStack(alignment: .top) {
                    wheel(d, edgeToEdge: false, spread: x.spread, labelRoom: (screen.width / 2 - 10) / x.scale, pulled: e)
                        .scaleEffect(1 + (x.scale - 1) * e, anchor: ClickWheel.centreAnchor(for: d))
                        .padding(.bottom, bottom)
                        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
                        .offset(y: x.drop * e)
                    strip
                        .environment(\.cardPose, CardPoses(moving: { [pull] in Self.pose(lift: pull.at) }))
                        .frame(height: max(120, card + x.growth * e))
                        .padding(.top, inset.top + top)
                }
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
        var p = Duo.posture(size: screen, partlyOpen: hingeHalf, fold: fold, corners: corners)
        if p?.fold == nil, let last = lastFold, (last.height > last.width) == (screen.width > screen.height) {
            p?.fold = last
        }
        return p
    }

    /// The iPhone Duo's layouts (see `Duo`). The card runs to the screen's edges in light mode
    /// as in dark, the wheel is the same size on both displays, and pulled, the wheel sinks
    /// much further than an iPhone's, or flattens into a band. Laid out afresh every frame of
    /// a pull, since the wheel grows, turns and moves at once.
    private func duoLayout(_ p: Duo.Posture, screen: CGSize, corners c: DisplayCorners) -> some View {
        // Where it will be once it has settled. Built here, not every frame.
        let end = Duo.layout(p, size: screen, corners: c, expansion: pull.rested ? 1 : 0, folded: folded)
        let strip = cards(margin: end.bleeds ? 0 : nil, travel: end.travel, settled: end.card.size,
                          pose: Self.pose(lift: pull.rested ? 1 : 0, end),
                          axis: end.pull ?? (p.landscape ? .horizontal : .vertical))
        let bar = Duo.layout(p, size: screen, corners: c, expansion: 1).bar.map { b in
            viewBarBody(BarShape(inset: 0, height: b.thickness, left: b.first, right: b.last),
                        width: b.length, vertical: b.vertical, fills: b.fills)
                .id(systemLight)            // new type face, so built again
        }
        let poses = CardPoses(moving: { [pull] in
            Self.pose(lift: pull.at, Duo.layout(p, size: screen, corners: c, expansion: pull.at, folded: pull.folded))
        })
        return Pulled(pull: pull) { e, f in
            let l = Duo.layout(p, size: screen, corners: c, expansion: e, folded: f)
            ZStack(alignment: .topLeading) {
                wheel(l.wheel.diameter, edgeToEdge: true, spread: 30, stage: l.wheel, pulled: e)
                strip
                    .environment(\.cardPose, poses)
                    .frame(width: l.card.width, height: l.card.height)
                    .position(x: l.card.midX, y: l.card.midY)
                // As wide as the card's own text, so none of it shows beside the banner, and a little
                // further from the status bar than that has to be.
                let clear = l.content + l.head + EdgeInsets(top: 0, leading: 0, bottom: 0, trailing: l.head.trailing > 0 ? 8 : 0)
                banner(width: l.card.width - clear.leading - clear.trailing, push: end.pull)
                    .padding(.top, clear.top)
                    .frame(width: l.card.width - clear.leading - clear.trailing)
                    .offset(x: clear.leading)
                if let b = l.bar, let bar { place(bar, as: b, shown: Double(min(1, max(0, (e - l.barFrom) / (1 - l.barFrom))))) }
            }
            .frame(width: screen.width, height: screen.height, alignment: .topLeading)
        }
    }

    /// The view bar, along the bottom or down the right edge, coming in over the last of the pull.
    private func place(_ bar: some View, as b: Duo.Bar, shown: Double) -> some View {
        let grow = 0.92 + 0.08 * shown
        let slide = CGFloat(1 - shown) * 24
        return bar
            .opacity(shown)
            .scaleEffect(grow, anchor: b.vertical ? .trailing : .bottom)
            .offset(x: b.vertical ? slide : 0, y: b.vertical ? 0 : slide)
            .allowsHitTesting(pull.expanded)
            .accessibilityHidden(!pull.expanded)
            .position(x: b.frame.midX, y: b.frame.midY)
    }

    /// The hinge moved between open and part open: the layout goes from one to the other. The
    /// system changes it at once, without an animation of its own.
    private func setFolded(_ half: Bool, animated: Bool) {
        folded = LaunchOptions.folded ?? (half ? 1 : 0)
        pull.fold(to: folded, animated: animated)
    }

    /// On a part folded Duo, and on an iPhone on its side, there's no pulling the card bigger: it's
    /// back to the wheel for as long as that lasts, and then to how the card was.
    private func setPulls(_ can: Bool, animated: Bool) {
        if !can, wasPulled == nil {
            wasPulled = pull.expanded
            if pull.settle(expanded: false, felt: false, animated: animated) { editing = false }
        } else if can, let was = wasPulled {
            wasPulled = nil
            guard was, pull.settle(expanded: true, felt: false, animated: animated) else { return }
            editing = false
            scrubbing = false
        }
    }

    /// What the card shown is like, pulled `e` of the way. The Duo's also has a shape, and room
    /// its content keeps, from its layout.
    private static func pose(lift e: CGFloat, _ l: Duo.Layout? = nil) -> CardPose {
        var pose = CardPose(lift: min(1, max(0, e)))
        if let l {
            pose.radii = l.radii
            pose.content = l.content
            pose.aside = l.aside
            pose.head = l.head
        }
        return pose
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
        let whole = viewBarBody(bar, width: width)
        return Pulled(pull: pull) { e, _ in
            let shown = min(1, max(0, (e - 0.3) / 0.7))
            whole
                .opacity(shown)
                .scaleEffect(0.92 + 0.08 * shown, anchor: .bottom)
                .offset(y: (1 - shown) * 24)
                .allowsHitTesting(pull.expanded)
                .accessibilityHidden(!pull.expanded)
        }
    }

    /// The view bar itself, `width` long. `vertical`: turned to run up the screen, the first
    /// view at the foot, its labels upright. `fills`: the pick fills its part of the bar, but for a
    /// small gap all round. Both are the user's (2026-12-25).
    @ViewBuilder
    private func viewBarBody(_ bar: BarShape, width: CGFloat, vertical: Bool = false, fills: Bool = false) -> some View {
        let height = bar.height
        // The ends beside the first view and the last.
        let first = vertical ? bar.right : bar.left, last = vertical ? bar.left : bar.right
        let pickInset = fills ? 4 : Self.barPickInset
        let shape = UnevenRoundedRectangle(topLeadingRadius: first, bottomLeadingRadius: first,
                                           bottomTrailingRadius: last, topTrailingRadius: last)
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
        .modifier(SlotLens(pick, count: count, inset: pickInset))
        .background {
            SlotHighlight(pick, count: count, inset: pickInset, firstEnd: max(4, first - pickInset),
                          lastEnd: max(4, last - pickInset), fills: fills)
        }
        .frame(width: width, height: height)
        .animation(ClickWheel.landing, value: view)
        .contentShape(shape)
        .modifier(BarGlass(shape: vertical ? nil : shape))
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
            // Only what's on the glass turns. The glass itself stands upright: turned, it's drawn
            // as big as a square on the bar's length, and takes the phone twice as long to draw.
            strip
                .rotationEffect(.degrees(-90))
                .frame(width: height, height: width)
                .modifier(BarGlass(shape: UnevenRoundedRectangle(topLeadingRadius: bar.left, bottomLeadingRadius: bar.right,
                                                                 bottomTrailingRadius: bar.right, topTrailingRadius: bar.left)))
                .overlay {
                    VStack(spacing: 0) {
                        ForEach(AppView.allCases.reversed()) { v in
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

    /// Every touch on the card shows the pull bar. One that starts on the bar and goes along
    /// `axis` (down, or on the Duo in landscape, right) pulls the card: it follows the finger with
    /// some weight (`Pull`), held back past either end, and on letting go springs to whichever
    /// mode the finger was heading for.
    private func cardTouch(travel: CGFloat, axis: Axis = .vertical) -> some Gesture {
        DragGesture(minimumDistance: 0)
            .onChanged { g in
                pull.touch()
                let along = axis == .vertical ? g.translation.height : g.translation.width
                if !pull.held {
                    let start = g.startLocation, size = pull.card
                    let onBar = axis == .vertical
                        ? abs(start.x - size.width / 2) < 90 && start.y > size.height - 44
                        : abs(start.y - size.height / 2) < 90 && start.x > size.width - 44
                    let across = axis == .vertical ? g.translation.width : g.translation.height
                    guard onBar, !paging, !holding, abs(along) > 6, abs(along) > abs(across) else { return }
                    pull.take()
                }
                guard travel > 0 else { return }
                pull.follow(along / travel)
            }
            .onEnded { g in
                pull.untouch()
                guard pull.held else { return }
                let along = axis == .vertical ? g.translation.height + g.velocity.height * 0.2
                                              : g.translation.width + g.velocity.width * 0.2
                let projected = pull.from + along / max(1, travel)
                setExpanded(projected > 0.5)
            }
    }

    private func setExpanded(_ on: Bool) {
        // Not where there's no such mode, which VoiceOver could still ask for.
        guard wasPulled == nil, pull.settle(expanded: on) else { return }
        if LaunchOptions.expanded == nil { UserDefaults.standard.set(on, forKey: Self.pulledDownKey) }
        if !on { wheelHintSeen() }
        if editing { editing = false }
        if on, scrubbing { scrubbing = false }      // the centre's gone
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

    private var updateTitle: String? { store.updates.words?.title }

    /// Z_UI is connected and this phone's music isn't: worth saying, unless it's on its way.
    private var musicNote: MusicLink? { store.musicMissing.flatMap { $0 == .joining ? nil : $0 } }

    /// The board lowered the speakers' levels, and that hasn't been put away.
    private var clampNote: ClampNotes.Note? { store.clampNotes.note }

    /// What's happening with the board's firmware, over the top of the Now Playing card: on the
    /// others it would hide rows in use, and the Mode card's Board row says it. Tap it for the
    /// board sheet, or flick it up to put it away.
    /// Speakers whose levels the board has lowered come here too, and whose music the board has if it isn't this
    /// phone's, and the words about the click wheel, on a card that's pulled along `push`.
    @ViewBuilder private func banner(width: CGFloat, push: Axis? = nil) -> some View {
        let open = !showDevices && view == .play
        let update = updateTitle != nil && !bannerAway && open
        let clamp = !update && open ? clampNote : nil
        let music = musicNote != nil && !bannerAway && open
        let shown = update || clamp != nil || music
        ZStack {
            if shown {
                Group {
                    if update { UpdateStrip(updates: store.updates) } else if let clamp { ClampStrip(note: clamp, state: store.state) } else { MusicStrip() }
                }
                    .padding(.horizontal, Z.rowTextInset)
                    .padding(.vertical, 12)
                    .frame(width: width)
                    .contentShape(.rect(cornerRadius: Z.rowHeight / 2))
                    // Tinted, so the artwork and the card's own words don't show through its text.
                    .glassEffect(.regular.tint(Z.page.opacity(0.75)), in: .rect(cornerRadius: Z.rowHeight / 2))
                    .offset(y: min(0, bannerPull))
                    .onTapGesture {
                        // The board sheet has nothing to add about the levels.
                        if clamp != nil { putBannerAway(clamp: true) } else { showDevices = true }
                    }
                    .gesture(DragGesture(minimumDistance: 8)
                        .onChanged { bannerPull = $0.translation.height }
                        .onEnded { g in
                            withAnimation(.spring(response: 0.36, dampingFraction: 0.8)) {
                                if g.predictedEndTranslation.height < -40 { putBannerAway(clamp: clamp != nil) }
                                bannerPull = 0
                            }
                        })
                    .accessibilityAction(named: "Dismiss") { putBannerAway(clamp: clamp != nil) }
                    // It has said what it had to. The Mode card keeps showing the levels.
                    .task(id: clamp) {
                        guard clamp != nil, LaunchOptions.clamp == nil else { return }
                        try? await Task.sleep(for: .seconds(20))
                        if !Task.isCancelled { putBannerAway(clamp: true) }
                    }
                    .transition(.move(edge: .top).combined(with: .opacity))
            } else if hinting, let push {
                WheelHint(push: push)
                    .padding(.horizontal, Z.rowTextInset)
                    .padding(.vertical, 12)
                    .frame(width: width)
                    .glassEffect(.regular.tint(Z.page.opacity(0.75)), in: .rect(cornerRadius: Z.rowHeight / 2))
                    // It has nothing to touch: what's under it does.
                    .allowsHitTesting(false)
                    .transition(.move(edge: .top).combined(with: .opacity))
            }
        }
        .animation(.spring(response: 0.46, dampingFraction: 0.84), value: shown)
        .animation(.spring(response: 0.46, dampingFraction: 0.84), value: clamp)
        .animation(.spring(response: 0.46, dampingFraction: 0.84), value: hinting)
    }

    /// The app first opens with the wheel out of the way. Once the setup guide is done, and the board
    /// sheet it leads to is put away, a few words say that it's there, and how to bring it out.
    private var wheelHintDue: Bool {
        !wheelHinted && !store.guiding && pull.expanded && view == .play && !showDevices && !showRoom && updateTitle == nil && musicNote == nil && clampNote == nil
    }

    /// The setup guide is done: on to finding its board, unless one is connected already. The words
    /// about the wheel come once that's put away.
    private func findBoard() {
        guard store.status != .connected else { return }
        Task {
            // The guide has mostly faded, and the words haven't come yet.
            try? await Task.sleep(for: .seconds(0.45))
            showDevices = true
            store.scan()
        }
    }

    private func showWheelHint(_ on: Bool) {
        guard hinting != on else { return }
        hinting = on
        pull.pointedAt = on
    }

    private func wheelHintSeen() {
        showWheelHint(false)
        guard !wheelHinted else { return }
        wheelHinted = true
        if !LaunchOptions.wheelHint { UserDefaults.standard.set(true, forKey: Self.wheelHintedKey) }
    }

    /// The banner across the top of the card it's laid over.
    private var cardBanner: some View {
        GeometryReader { card in
            banner(width: card.size.width - 2 * Z.cardInset)
                .padding(.top, Z.cardInset)
                .frame(maxWidth: .infinity)
        }
    }

    private func putBannerAway(clamp: Bool) {
        if clamp {
            store.putClampNoteAway()
            return
        }
        bannerAway = true
        if updateTitle != nil { store.updates.dismiss() }
    }

    /// The four cards, each its own glass card, side by side. Drag sideways and the strip
    /// follows the finger exactly; let go and it springs on to the next card with the finger's
    /// speed, or back. In portrait the cards run to the screen's edges (on a screen wider than
    /// the column they fade to black over the `margin` beside it); in landscape (no margin) the
    /// strip is clipped to the card so cards don't slide over the wheel.
    /// `settled` and `pose`: the card's size and pose once the pull has settled, which the cards
    /// out of sight keep to.
    private func cards(margin: CGFloat?, travel: CGFloat, settled: CGSize? = nil, pose: CardPose? = nil,
                       axis: Axis = .vertical) -> some View {
        let pose = pose ?? Self.pose(lift: pull.rested ? 1 : 0)
        return CardStrip(pull: pull, showing: view, settled: settled) {
            ForEach(AppView.allCases) { v in
                Apart { screen(v) }
                    .modifier(CardFace(bare: v == .play))
                    .modifier(StripCard(away: v != view, settled: pose))
            }
        }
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
            .contentShape(.rect)
            .onGeometryChange(for: CGSize.self) { $0.size } action: { pull.card = $0 }
            .simultaneousGesture(pageSwipe)
            .overlay(alignment: axis == .vertical ? .bottom : .trailing) {
                PullBar(pull: pull, axis: axis)
            }
            .simultaneousGesture(cardTouch(travel: travel, axis: axis),
                                 including: travel > 0 ? .all : .subviews)
            .modifier(PullActions(pull: pull, set: setExpanded))
            .modifier(StripEdges(margin: margin))
        .opacity(appeared ? 1 : 0)
        .offset(y: appeared ? 0 : 18)
    }

    /// Whether card `v` is pulled. One out of sight hears of it once the pull has settled.
    private func isExpanded(_ v: AppView) -> Bool { v == view ? pull.expanded : pull.rested }

    @ViewBuilder private func screen(_ v: AppView) -> some View {
        switch v {
        case .play:
            NowPlayingScreen(np: store.nowPlaying, artwork: store.artwork, hint: store.nothingPlayingHint,
                             karaoke: store.state.karaoke, status: statusText, trackForward: trackForward,
                             power: store.hasSwitch ? store.state.isOn : nil,
                             onPower: {
                                 hThunk += 1
                                 withAnimation(Self.wheelEase) { store.setPower(!store.state.isOn) }
                             },
                             isMoving: { pull.moving },
                             onTap: isExpanded(.play) ? {
                                 hTap += 1
                                 withAnimation(Self.wheelEase) { store.togglePlay() }
                             } : nil)
        case .input:
            InputScreen(active: store.state.input, available: store.state.available,
                        music: store.state.music == nil ? nil : store.musicSource,
                        cursor: inputCursor, motion: view == .input ? motion : nil) { index in tapInput(index) }
        case .eq:
            EQScreen(gains: store.state.eq, most: store.state.eqMost, band: eqBand,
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
            ModeScreen(state: store.state, live: store.live, link: updateTitle ?? linkText, cursor: modeCursor, editing: editing,
                       motion: view == .mode ? motion : nil, direct: isExpanded(.mode),
                       pressed: pressedControl,
                       scrollLocked: view == .mode && (paging || pull.held || holding),
                       onTap: { row in tapMode(row) },
                       onLevel: { row, level in dragLevel(row: row, to: level) },
                       onHold: { holding = $0 })
        }
    }

    private func wheel(_ d: CGFloat, edgeToEdge: Bool, spread: Double, labelRoom: CGFloat = .infinity,
                       stage: Duo.Wheel? = nil, pulled: CGFloat = 0) -> some View {
        ClickWheel(view: Binding(get: { view }, set: { jump(to: $0) }),
                   diameter: d,
                   arcLabelsInward: edgeToEdge,
                   centerAction: centerAction,
                   isPlaying: store.nowPlaying.isPlaying,
                   feel: wheelFeel,
                   // Expanded, the EQ's bands are touched directly: the side keys stay skips.
                   sideKeys: view == .eq && !pull.expanded ? .arrows("band") : .tracks,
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
                   expansion: pulled,
                   moving: pull.moving,
                   keySpread: spread,
                   arcLabelRoom: labelRoom,
                   stage: stage,
                   onRotate: rotate,
                   onVolume: { v in
                       _ = store.nudgeVolume(v - store.state.volume)
                       flashVolume()
                   },
                   onCenter: center,
                   onPrevious: { side(-1) },
                   onNext: { side(1) },
                   onPlayPause: {
                       withAnimation(Self.wheelEase) { store.togglePlay() }
                   },
                   onMenu: { showDevices = true },
                   // A scrub is sent as one seek, once the finger is off and the wheel still.
                   onRest: { store.commitScrub() })
            .scaleEffect(appeared ? 1 : 0.86, anchor: stage.map {
                UnitPoint(x: $0.centre.x / $0.screen.width, y: $0.centre.y / $0.screen.height)
            } ?? .center)
            .opacity(appeared ? 1 : 0)
    }

    // MARK: Labels

    /// Where the sound comes from, for the Now Playing card: "Demo · BT · Stereo".
    private var statusText: String {
        let base = "\(store.state.input.short) · \(store.state.channel.short)"
        if !store.state.isOn, store.status != .offline { return "Board off" }
        switch store.musicMissing {
        case .other: return "From " + store.musicSource
        case .joining: return "Connecting music…"
        case .off, .pair: return "Music not connected"
        case .this, nil: break
        }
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
        case .connected: !store.state.isOn ? "OFF" : store.musicMissing == nil ? "CONNECTED" : "CONTROL ONLY"
        case .offline: "OFFLINE"
        }
    }

    /// The board link, for the Mode screen's Board row and the wheel's mark.
    private var linkText: String {
        switch store.status {
        case .demo: "Demo board"
        case .connecting: "Connecting…"
        case .connected:
            switch store.musicMissing {
            case .other: "Music from " + store.musicSource
            case .joining: "Connecting music…"
            case .off, .pair: "Control only"
            case .this, nil: store.state.name
            }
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
            switch modeRow(modeCursor) {
            case .output, .speaker: return "SWAP"
            case .power: return store.state.isOn ? "TURN OFF" : "TURN ON"
            case .karaoke: return store.state.karaoke ? "TURN OFF" : "TURN ON"
            case .crossover, .level, .lowBass, .leds, .chimes: return editing ? "DONE" : "EDIT"
            case .guide: return "REPLAY"
            case .board, nil: return "BOARDS"
            }
        }
    }

    /// The Mode card's last row: the setup guide, or the last custom control.
    private var modeLastRow: Int { store.state.modeRows.count - 1 + store.state.custom.count }

    /// The app's own row at `row`, or nil for a custom control's.
    private func modeRow(_ row: Int) -> ModeRow? {
        store.state.modeRows.indices.contains(row) ? store.state.modeRows[row] : nil
    }

    /// The custom control in Mode row `row`, if it's one.
    private func control(at row: Int) -> CustomControl? {
        let k = row - store.state.modeRows.count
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
                switch modeRow(modeCursor) {
                case .output: "Output \(store.state.channel.name)"
                case .speaker: "Playing on \((store.state.speaker ?? .a).name)"
                case .power: "Power \(store.state.isOn ? "on" : "off")"
                case .crossover: "Crossover \(store.state.crossover ?? 0) hertz"
                case .level(let speaker): "\(speaker.name) level \(store.state.level(of: speaker)) decibels\(store.state.levelsClamped ? ", clamped" : "")"
                case .karaoke: "Karaoke \(store.state.karaoke ? "on" : "off")"
                case .lowBass: "Low-volume bass \(store.state.lowBass ?? 0) percent"
                case .leds: "LEDs \(store.state.led) percent"
                case .chimes: "Chimes \(store.state.chime ?? 0) percent"
                case .guide: "Setup guide"
                case .board, nil: "Board, \(updateTitle ?? linkText)"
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
                result = store.nudgeEQ(band: eqBand, by: Self.gridStep(g, EQBands.step, step) - g)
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
                } else if modeRow(modeCursor) == .crossover {
                    let hz = store.state.crossover ?? 0
                    withAnimation(Self.turnEase) {
                        result = store.nudgeCrossover(Self.gridStep(hz, Crossover.step, step) - hz)
                    }
                } else if case .level(let speaker) = modeRow(modeCursor) {
                    withAnimation(Self.turnEase) { result = store.nudgeLevel(of: speaker, by: step) }
                } else if modeRow(modeCursor) == .lowBass {
                    let l = store.state.lowBass ?? 0
                    withAnimation(Self.turnEase) { result = store.nudgeLowBass(Self.gridStep(l, Self.ledStep, step) - l) }
                } else if modeRow(modeCursor) == .chimes {
                    let l = store.state.chime ?? 0
                    withAnimation(Self.turnEase) { result = store.nudgeChime(Self.gridStep(l, Self.ledStep, step) - l) }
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
        case .eq where !pull.expanded:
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
            switch modeRow(modeCursor) {
            case .output:
                nextOutput()
            case .speaker:
                hThunk += 1
                withAnimation(Self.wheelEase) { store.swapSpeaker() }
            case .power:
                hThunk += 1
                withAnimation(Self.wheelEase) { store.setPower(!store.state.isOn) }
            case .karaoke:
                hThunk += 1
                withAnimation(Self.wheelEase) { store.toggleKaraoke() }
            case .crossover, .level, .lowBass, .leds, .chimes:
                withAnimation(Self.wheelEase) { editing.toggle() }
            case .guide:
                withAnimation(.smooth(duration: 0.5)) { store.openGuide() }
            case .board, nil:
                showDevices = true
            }
        }
    }

    /// The next output mode. Stereo and plain mono play bass on speaker B, which can burn out a
    /// tweeter, so two-way is only left after asking.
    private func nextOutput() {
        if store.state.channel == .twoWay {
            hTap += 1
            askLeaveTwoWay = true
        } else {
            hThunk += 1
            withAnimation(Self.wheelEase) { store.select(store.nextChannel) }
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
        if pull.expanded {
            // Touched directly, a row acts at once. The crossover and the LEDs are dragged.
            if row != modeCursor {
                withAnimation(Self.wheelEase) { modeCursor = row }
            }
            if let c = control(at: row) {
                // A slider is dragged, like the LEDs.
                if c.kind == .slider { hTap += 1 } else { act(on: c) }
                return
            }
            switch modeRow(row) {
            case .output:
                nextOutput()
            case .speaker:
                hThunk += 1
                withAnimation(Self.wheelEase) { store.swapSpeaker() }
            case .power:
                hThunk += 1
                withAnimation(Self.wheelEase) { store.setPower(!store.state.isOn) }
            case .karaoke:
                hThunk += 1
                withAnimation(Self.wheelEase) { store.toggleKaraoke() }
            case .crossover, .level, .lowBass, .leds, .chimes:
                hTap += 1
            case .guide:
                withAnimation(.smooth(duration: 0.5)) { store.openGuide() }
            case .board, nil:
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
        } else if modeRow(row) == .crossover {
            let hz = store.state.crossover ?? 0
            guard level != hz else { return }
            withAnimation(Self.turnEase) { _ = store.nudgeCrossover(level - hz) }
        } else if case .level(let speaker) = modeRow(row) {
            let db = store.state.level(of: speaker)
            guard level != db else { return }
            withAnimation(Self.turnEase) { _ = store.nudgeLevel(of: speaker, by: level - db) }
        } else if modeRow(row) == .lowBass {
            let l = store.state.lowBass ?? 0
            guard level != l else { return }
            withAnimation(Self.turnEase) { _ = store.nudgeLowBass(level - l) }
        } else if modeRow(row) == .chimes {
            let l = store.state.chime ?? 0
            guard level != l else { return }
            withAnimation(Self.turnEase) { _ = store.nudgeChime(level - l) }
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
        if editing, modeRow(modeCursor) == nil, cursorControl?.kind != .slider {
            editing = false
        }
    }

    /// The app's own rows changed (the speaker's, the crossover's or the power came or went): the cursor stays
    /// on its own row, or goes to the one above if that's gone.
    private func modeRowsChanged(from old: [ModeRow], to new: [ModeRow]) {
        if old.indices.contains(modeCursor) {
            if let row = new.firstIndex(of: old[modeCursor]) {
                modeCursor = row
            } else {
                modeCursor = max(0, modeCursor - 1)
                editing = false
            }
        } else {
            modeCursor += new.count - old.count
        }
        keepModeCursor()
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
        pull.readyAway()
        withTransaction(Transaction()) {
            setView(next)
            pull.page = 0
        }
        bounceTick += 1
    }

    /// Drag the cards sideways. They follow the finger exactly, and resist past the first and
    /// last card. Let go and they carry the finger's speed on to the next card, or back.
    private var pageSwipe: some Gesture {
        DragGesture(minimumDistance: 12)
            .onChanged { g in
                if pull.held || holding {
                    if paging {
                        paging = false
                        withAnimation(.spring(response: 0.36, dampingFraction: 0.8)) { pull.page = 0 }
                    }
                    return
                }
                if !paging {
                    guard abs(g.translation.width) > abs(g.translation.height) else { return }
                    paging = true
                    pull.readyAway()
                }
                let x = g.translation.width
                let pastEnd = (x > 0 && view == AppView.allCases.first) || (x < 0 && view == AppView.allCases.last)
                var still = Transaction()
                still.disablesAnimations = true
                withTransaction(still) {
                    pull.page = pastEnd ? x / (1 + abs(x) / pull.stride) * 0.55 : x
                }
            }
            .onEnded { g in
                guard paging else { return }
                paging = false
                let x = g.translation.width
                let v = g.velocity.width
                let projected = x + v * 0.18, stride = pull.stride
                var target = view.rawValue
                if projected < -stride * 0.4 { target += 1 } else if projected > stride * 0.4 { target -= 1 }
                let next = AppView(rawValue: target) ?? view
                // The same settle every time, however fast the flick.
                let changed = next != view
                withAnimation(.spring(response: 0.36, dampingFraction: 0.8)) {
                    if changed { setView(next) }
                    pull.page = 0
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

/// The view bar's glass, in `shape`, or none.
private struct BarGlass: ViewModifier {
    let shape: UnevenRoundedRectangle?

    func body(content: Content) -> some View {
        if let shape { content.glassEffect(.regular, in: shape) } else { content }
    }
}

/// The card strip's outer edges. In portrait the cards run out to the screen's edges and fade
/// to black across the margin there; in landscape they're clipped to the card's own frame.
private struct StripEdges: ViewModifier {
    let margin: CGFloat?
    @Environment(\.cardPose) private var poses

    func body(content: Content) -> some View {
        if margin == 0 {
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
            content.clipShape(UnevenRoundedRectangle(cornerRadii: poses.now.radii))
        }
    }
}
