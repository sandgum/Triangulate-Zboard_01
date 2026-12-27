//
//  DeviceSheet.swift
//  Z_UI Speaker Interface
//
//  Find and connect to a board, and keep its firmware up to date. The board's own 3D model has
//  most of the sheet.
//

import SwiftUI
import RealityKit
import UniformTypeIdentifiers

struct DeviceSheet: View {
    @Environment(BoardStore.self) private var store
    @Environment(\.dismiss) private var dismiss
    @State private var choosingFirmware = false
    /// The user asked for a check: its answer shows for a moment.
    @State private var asked = false
    @State private var controlsHeight = Z.rowHeight

    var body: some View {
        WholeSheet { size, inset in
            let place = SheetPlaces(size: size, inset: inset, controls: controlsHeight)
            ZStack(alignment: .topLeading) {
                BoardModelView()
                    .frame(width: place.model.width, height: place.model.height)
                    .offset(x: place.model.minX, y: place.model.minY)
                Group {
                    if place.beside { column } else { foot }
                }
                .frame(width: place.controls.width, height: place.beside ? place.controls.height : nil)
                .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { height in
                    if !place.beside { controlsHeight = height }
                }
                .offset(x: place.controls.minX, y: place.beside ? place.controls.minY : size.height - SheetPlaces.margin - controlsHeight)
            }
            .frame(width: size.width, height: size.height, alignment: .topLeading)
        }
        .foregroundStyle(Z.ink)
        .animation(.smooth(duration: 0.35), value: controlsHeight)
        .animation(.spring(response: 0.4, dampingFraction: 0.75), value: others)
        .sensoryFeedback(.success, trigger: store.status == .connected)
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
        .fileImporter(isPresented: $choosingFirmware, allowedContentTypes: [.data]) { result in
            if case .success(let url) = result { store.updates.install(file: url) }
        }
        .onDisappear { store.stopScan() }
    }

    // MARK: The controls

    /// Under the model: the board's name and its buttons in one row, with news above it.
    private var foot: some View {
        VStack(spacing: 12) {
            news
            boards
            HStack(spacing: 8) {
                title
                Spacer(minLength: 4)
                GlassEffectContainer(spacing: 8) {
                    HStack(spacing: 8) {
                        mainButton.fixedSize()
                        moreButton
                    }
                }
            }
        }
    }

    /// Beside the model: the name level with the board, and the buttons at the sheet's foot.
    private var column: some View {
        VStack(alignment: .leading, spacing: 14) {
            Spacer(minLength: 0)
            title
            news
            boards
            Spacer(minLength: 0)
            GlassEffectContainer(spacing: 8) {
                HStack(spacing: 8) {
                    mainButton
                    moreButton
                }
            }
        }
    }

    private var title: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(store.state.name)
                .font(ZFont.orbitron(16))
                .tracking(2)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
            Text(subtitle)
                .font(ZFont.small(11))
                .foregroundStyle(Z.muted)
                .lineLimit(2)
                .minimumScaleFactor(0.85)
                .contentTransition(.interpolate)
        }
        .animation(.smooth, value: subtitle)
        .accessibilityElement(children: .combine)
    }

    /// The board's firmware: an update, or the answer to a check.
    @ViewBuilder private var news: some View {
        if store.updates.words != nil || store.musicMissing != nil && !asked {
            Group {
                if store.updates.words != nil { UpdateStrip(updates: store.updates) } else { MusicStrip() }
            }
                .padding(.horizontal, Z.rowTextInset)
                .padding(.vertical, 10)
                .background(RoundedRectangle(cornerRadius: Z.rowHeight / 2).fill(Z.ink.opacity(0.06)))
                .overlay(RoundedRectangle(cornerRadius: Z.rowHeight / 2).strokeBorder(Z.ink.opacity(0.12), lineWidth: 1))
                .transition(.opacity)
        } else if asked {
            Text(store.updates.checkNote)
                .font(ZFont.small(11))
                .foregroundStyle(Z.muted)
                .contentTransition(.interpolate)
                .animation(.smooth, value: store.updates.checkNote)
                .transition(.opacity)
        }
    }

    /// Boards nearby, other than the one that's connected.
    private var others: [DiscoveredBoard] {
        store.discovered.filter { store.status != .connected || $0.id != store.connectedID }
    }

    @ViewBuilder private var boards: some View {
        if !others.isEmpty {
            let row: CGFloat = 48, gap: CGFloat = 8
            ScrollView {
                VStack(spacing: gap) {
                    ForEach(others) { board in
                        Button { store.connect(board) } label: {
                            HStack(spacing: 10) {
                                StatusDot(on: false, pulsing: store.status == .connecting)
                                Text(board.name)
                                    .font(ZFont.inter(15, .medium))
                                    .lineLimit(1)
                                Spacer(minLength: 8)
                                Text("\(board.rssi) dBm")
                                    .font(ZFont.small(10))
                                    .foregroundStyle(Z.muted)
                            }
                            .padding(.horizontal, 18)
                            .frame(height: row)
                            .background(Capsule().fill(Z.ink.opacity(0.06)))
                            .overlay(Capsule().strokeBorder(Z.ink.opacity(0.12), lineWidth: 1))
                            .contentShape(.capsule)
                        }
                        .buttonStyle(PressScaleStyle(scale: 0.97))
                        .transition(.scale(scale: 0.9).combined(with: .opacity))
                    }
                }
            }
            .scrollIndicators(.hidden)
            .scrollBounceBehavior(.basedOnSize)
            // Two at a time; more scroll, the next one showing that there are.
            .frame(height: (row + gap) * min(2.5, CGFloat(others.count)) - gap)
            .disabled(store.updates.phase.isBusy)
        }
    }

    private var mainButton: some View {
        Button {
            if store.isScanning { store.stopScan() }
            else if store.status == .connected { store.disconnect() }
            else { store.scan() }
        } label: {
            Text(store.isScanning ? "Stop" : store.status == .connected ? "Disconnect" : "Find boards")
                .font(ZFont.inter(15, .medium))
                .lineLimit(1)
                .padding(.horizontal, 20)
                .frame(maxWidth: .infinity, minHeight: Z.rowHeight)
                .contentShape(Self.footShape)
        }
        .buttonStyle(PressScaleStyle(scale: 0.97))
        .glassEffect(.regular.interactive(), in: Self.footShape)
        .disabled(store.updates.phase.isBusy)
    }

    /// Everything that isn't needed often.
    private var moreButton: some View {
        Menu {
            if store.status == .connected {
                Button("Find other boards", systemImage: "antenna.radiowaves.left.and.right") { store.scan() }
            }
            if store.status != .demo && store.status != .connected {
                Button("Use the demo board", systemImage: "play.circle") { store.startDemo() }
            }
            Button("Setup guide", systemImage: "questionmark.circle") {
                dismiss()
                withAnimation(.smooth(duration: 0.5)) { store.openGuide() }
            }
            Section("Show the board") {
                if Self.hasIsland { Toggle("In the Dynamic Island", isOn: Bindable(store).onIsland) }
                Toggle("On the lock screen", isOn: Bindable(store).onLockScreen)
            }
            Section("Firmware") {
                Button("Check for updates", systemImage: "arrow.clockwise") { ask() }
                Toggle("Update automatically", isOn: Bindable(store.updates).automatic)
                if store.status == .connected {
                    Button("Choose a file…", systemImage: "folder") { choosingFirmware = true }
                }
            }
        } label: {
            Image(systemName: "ellipsis")
                .font(.system(size: 16, weight: .semibold))
                .frame(width: Z.rowHeight, height: Z.rowHeight)
                .contentShape(Self.footShape)
        }
        .tint(Z.ink)
        .glassEffect(.regular.interactive(), in: Self.footShape)
        .disabled(store.updates.phase.isBusy)
        .accessibilityLabel("More")
    }

    /// Told apart as in `ZboardRootView.displayRadius`: beside the Duo, iPhones whose safe area is in by
    /// 59 points or more.
    private static var hasIsland: Bool {
        let windows = UIApplication.shared.connectedScenes.compactMap { ($0 as? UIWindowScene)?.keyWindow }
        guard let window = windows.first, Duo.display(window.bounds.size) == nil else { return true }
        let inset = window.safeAreaInsets
        return max(inset.top, inset.left, inset.right) >= 59
    }

    private func ask() {
        asked = true
        store.updates.check()
        Task {
            try? await Task.sleep(for: .seconds(6))
            withAnimation(.smooth) { asked = false }
        }
    }

    /// The buttons sit at the sheet's foot, as far in from its bottom as from its sides, with
    /// corners concentric with the sheet's own, whatever its size and detent.
    private static let footShape = ConcentricRectangle(corners: .concentric(minimum: .fixed(16)), isUniform: true)

    private var subtitle: String {
        if store.isScanning { return "Looking for boards…" }
        if let note = store.bluetoothNote, store.status != .connected { return note + (store.status == .demo ? " · demo board" : "") }
        switch store.status {
        case .demo: return "Demo · no board connected"
        case .connecting: return "Connecting…"
        case .connected:
            // Two connections: the app's own, and the music's, which can be another device's.
            guard store.state.music != nil else { return "Connected · \(store.state.firmware)" }
            let music = !store.state.isOn ? "The board is off"
                : store.state.input == .bluetooth ? "Music: " + store.musicSource : "Playing: " + store.state.input.name
            return "Control: this iPhone · \(store.state.firmware)\n" + music
        case .offline: return "Offline · out of range"
        }
    }
}

/// Where the board sheet puts its model and its controls. The model gets everything the controls
/// don't need, out to the sheet's edges; they go beside it where that leaves it clearly bigger.
struct SheetPlaces {
    var beside: Bool
    var model: CGRect
    var controls: CGRect

    /// The controls' distance from the sheet's edges.
    static let margin: CGFloat = 24
    /// Clear of the grabber.
    private static let top: CGFloat = 10
    private static let gap: CGFloat = 8

    /// `controls`: how tall they are under the model.
    init(size: CGSize, inset: EdgeInsets, controls height: CGFloat) {
        let W = size.width, H = size.height
        let under = CGSize(width: W, height: max(80, H - Self.top - Self.gap - height - Self.margin))
        let column = min(300, max(236, W * 0.36))
        // The controls go on the side with nothing in its way: the front camera is on the other.
        let right = inset.leading >= inset.trailing
        let taken = column + Self.margin + max(0, right ? inset.trailing : inset.leading)
        let side = CGSize(width: max(80, W - taken), height: H - 2 * Self.top)
        // Judged with nothing extra showing, so an update coming in doesn't move everything.
        let usual = CGSize(width: W, height: H - Self.top - Self.gap - Z.rowHeight - Self.margin)
        beside = Turntable.boardWidth(in: side) > 1.1 * Turntable.boardWidth(in: usual)
        if beside {
            model = CGRect(x: right ? 0 : taken, y: Self.top, width: side.width, height: side.height)
            controls = CGRect(x: right ? W - taken : taken - column, y: Self.margin, width: column, height: H - 2 * Self.margin)
        } else {
            model = CGRect(x: 0, y: Self.top, width: under.width, height: under.height)
            controls = CGRect(x: Self.margin, y: H - Self.margin - height, width: W - 2 * Self.margin, height: height)
        }
    }
}

/// A sheet's content over the whole sheet, told its size and what the system keeps clear of. On
/// the iPhone Duo's front display that's a strip all the way down one side, for a status bar
/// that's only at its top.
struct WholeSheet<Content: View>: View {
    @ViewBuilder let content: (CGSize, EdgeInsets) -> Content

    var body: some View {
        GeometryReader { geo in
            let inset = geo.safeAreaInsets
            content(CGSize(width: geo.size.width + inset.leading + inset.trailing,
                           height: geo.size.height + inset.top + inset.bottom), inset)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .ignoresSafeArea()
        }
    }
}

/// How the board's firmware update is going: in the banner over the card, and in the board sheet.
struct UpdateStrip: View {
    let updates: FirmwareUpdates

    var body: some View {
        if let words = updates.words {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 12) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(words.title)
                            .font(ZFont.inter(15, .medium))
                            .foregroundStyle(Z.ink)
                            .lineLimit(1)
                            .minimumScaleFactor(0.8)
                        Text(words.detail)
                            .font(ZFont.small(11))
                            .foregroundStyle(Z.muted)
                            .lineLimit(2)
                            .fixedSize(horizontal: false, vertical: true)
                            .monospacedDigit()
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    if let action = words.action {
                        Button { updates.install() } label: {
                            Text(action)
                                .font(ZFont.inter(14, .medium))
                                .foregroundStyle(Z.page)
                                .padding(.horizontal, 14)
                                .frame(height: 32)
                                .background(Capsule().fill(Z.ink))
                                .contentShape(.capsule)
                        }
                        .buttonStyle(PressScaleStyle(scale: 0.94))
                    }
                }
                if case .installing(let share) = updates.phase {
                    TickRow(lit: Int((share * Double(TickRow.standard)).rounded()), animated: false)
                }
            }
            .accessibilityElement(children: .combine)
        }
    }
}

/// Z_UI controls the board, but the music that the board plays isn't this phone's: whose it is, and
/// what to do about it.
struct MusicStrip: View {
    @Environment(BoardStore.self) private var store

    var body: some View {
        let who = store.musicSource
        let words: (title: String, detail: String) = switch store.musicMissing {
        case .other: ("The music is from \(who)", "This iPhone only controls the board. Disconnect \(who == "Another device" ? "the other device" : who) to play from here.")
        case .pair: ("Music isn’t connected yet", "Choose \(store.state.name) in this iPhone’s Settings, under Bluetooth. After that it connects by itself.")
        case .joining: ("Connecting this iPhone’s music", "Z_UI already controls the board.")
        case .off, .this, nil: ("Music isn’t connected", "This iPhone controls the board, but its music plays somewhere else.")
        }
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 4) {
                Text(words.title)
                    .font(ZFont.inter(15, .medium))
                    .foregroundStyle(Z.ink)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                Text(words.detail)
                    .font(ZFont.plain(13))
                    .foregroundStyle(Z.ink.opacity(0.75))
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            if store.musicMissing == .off {
                Button { store.linkMusic() } label: {
                    Text("Connect")
                        .font(ZFont.inter(14, .medium))
                        .foregroundStyle(Z.page)
                        .padding(.horizontal, 14)
                        .frame(height: 32)
                        .background(Capsule().fill(Z.ink))
                        .contentShape(.capsule)
                }
                .buttonStyle(PressScaleStyle(scale: 0.94))
            }
        }
        .accessibilityElement(children: .combine)
    }
}

/// The music went over the board's current limit, and the board lowered the speakers' levels for it.
struct ClampStrip: View {
    let note: ClampNotes.Note
    let state: BoardState

    private var title: String {
        switch note {
        case .clamped: "Driver levels automatically clamped"
        case .further: "Further volume increase will continue to clamp the levels"
        }
    }

    private var detail: String {
        let playing = state.playing, levels = playing.map { state.level(of: $0) }
        let now = playing.count == 1 ? "\(playing[0].name) now plays at \(DriverLevel.text(levels[0]))."
            : levels[0] == levels[1] ? "Both speakers now play at \(DriverLevel.text(levels[0]))."
            : "Speaker A now plays at \(DriverLevel.text(levels[0])) and Speaker B at \(DriverLevel.text(levels[1]))."
        return note == .clamped ? "Your music went over the board’s current limit. " + now : now
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title)
                .font(ZFont.inter(15, .medium))
                .foregroundStyle(Z.ink)
                .fixedSize(horizontal: false, vertical: true)
            Text(detail)
                .font(ZFont.plain(13))
                .foregroundStyle(Z.ink.opacity(0.75))
                .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
        .onChange(of: note, initial: true) { AccessibilityNotification.Announcement("\(title). \(detail)").post() }
    }
}

/// Says that there's a click wheel behind the card, and where to push the card back from for it.
struct WheelHint: View {
    let push: Axis

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: push == .vertical ? "arrow.up" : "arrow.left")
                .font(.system(size: 14, weight: .bold))
                .foregroundStyle(Z.page)
                .frame(width: 32, height: 32)
                .background(Circle().fill(Z.ink))
            VStack(alignment: .leading, spacing: 4) {
                Text("Click wheel navigation")
                    .font(ZFont.inter(15, .medium))
                    .foregroundStyle(Z.ink)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                Text(push == .vertical ? "Drag this card’s bottom bar up." : "Drag this card’s right-hand bar left.")
                    .font(ZFont.plain(15))
                    .foregroundStyle(Z.ink.opacity(0.75))
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .accessibilityElement(children: .combine)
        .onAppear { AccessibilityNotification.Announcement("There’s a click wheel too. Shrink the card to bring it out.").post() }
    }
}

/// The board's 3D model on a slow turntable. Drag sideways to spin it: it coasts, then eases
/// back to the turntable's pace. RealityKit turns it every frame it draws (60 Hz, 120 Hz on
/// ProMotion), and the camera stands back far enough that no corner ever leaves the frame.
/// A drag that's more down than sideways is left to the sheet, so it can be swiped away here too.
struct BoardModelView: View {
    @State private var turntable = Turntable()
    /// The board has been drawn, and comes into view.
    @State private var shown = false
    /// It's taking a while: say so.
    @State private var slow = false

    var body: some View {
        GeometryReader { geo in
            let aspect = Float(max(geo.size.width, 1) / max(geo.size.height, 1))
            RealityView { content in
                guard let stand = await BoardModel.stand() else { return }
                let pivot = stand.pivot
                content.add(pivot)

                let camera = PerspectiveCamera()
                camera.camera.fieldOfViewInDegrees = Turntable.fov
                content.add(camera)

                turntable.attach(pivot: pivot, camera: camera, aspect: aspect)
                // Its first frames take longest, with everything still to be readied for drawing:
                // it stays out of sight for those, and so never jumps in part way.
                var frames = 0
                turntable.subscription = content.subscribe(to: SceneEvents.Update.self) { event in
                    turntable.tick(Float(event.deltaTime))
                    frames += 1
                    if frames == 4 { withAnimation(.smooth(duration: 0.6)) { shown = true } }
                }
            } update: { _ in
                turntable.frame(aspect: aspect)
            }
            .scaleEffect(shown ? 1 : 0.92)
            .opacity(shown ? 1 : 0)
            .overlay {
                ProgressView().tint(Z.muted)
                    .opacity(slow && !shown ? 1 : 0)
                    .animation(.easeInOut(duration: 0.3), value: slow)
            }
        }
        .task {
            try? await Task.sleep(for: .seconds(1))
            slow = true
        }
        .gesture(SidewaysPan(
            onChange: { dx in turntable.drag(by: Float(dx) * 0.012) },
            onEnd: { vx in turntable.release(velocity: Float(vx) * 0.012) }))
        .accessibilityLabel("3D model of the Zboard_01")
    }
}

/// Spins the board model. Shared by the gesture and RealityKit's frame updates.
@MainActor
final class Turntable {
    /// A long lens: up close, the edge turning toward the camera would need room of its own, and
    /// the board would come out smaller.
    static let fov = BoardCamera.fov
    /// Turntable pace, radians a second.
    private static let cruise: Float = 0.35
    /// The camera looks 14° down onto the board: enough to see its depth, and little enough that
    /// it stays big.
    private static let elevation: Float = 14 * .pi / 180
    private static let margin: Float = 1.06

    var subscription: Any?
    private weak var pivot: Entity?
    private weak var camera: Entity?
    private var radius: Float = 0.71
    private var low: Float = -0.1
    private var high: Float = 0.1
    private var aspect: Float = 1.6

    /// How wide the board comes out in a view of `size`, in points, for choosing a layout: its
    /// longest side is 1, it stands 0.974 tall, and turning it sweeps a radius of 0.545.
    static func boardWidth(in size: CGSize) -> CGFloat {
        guard size.width > 0, size.height > 0 else { return 0 }
        let away = distance(aspect: Float(size.width / size.height), radius: 0.545, half: 0.487)
        return size.height / 2 / CGFloat(tan(fov / 2 * .pi / 180) * away)
    }

    /// How far back the camera must stand to keep all the board sweeps in view.
    private static func distance(aspect: Float, radius: Float, half: Float) -> Float {
        let tanV = tan(fov / 2 * .pi / 180) / margin
        let tanH = tanV * aspect
        let back = SIMD3<Float>(0, sin(elevation), cos(elevation))
        let up = SIMD3<Float>(0, cos(elevation), -sin(elevation))
        var distance: Float = 0
        for h in [-half, half] {
            for step in 0..<72 {
                let a = Float(step) / 72 * 2 * .pi
                let p = SIMD3<Float>(radius * cos(a), h, radius * sin(a))
                distance = max(distance, simd_dot(p, back) + max(abs(p.x) / tanH, abs(simd_dot(p, up)) / tanV))
            }
        }
        return distance
    }

    /// Starts with the component side facing the camera.
    private var angle: Float = .pi
    private var velocity: Float = cruise
    private var dragFrom: Float?
    private var dragTo: Float = 0

    func attach(pivot: Entity, camera: Entity, aspect: Float) {
        self.pivot = pivot
        self.camera = camera
        // What the board sweeps as it turns: a cylinder round the turntable's axis.
        let b = pivot.visualBounds(relativeTo: nil)
        let corners: [SIMD2<Float>] = [[b.min.x, b.min.z], [b.min.x, b.max.z], [b.max.x, b.min.z], [b.max.x, b.max.z]]
        radius = corners.map { simd_length($0) }.max() ?? radius
        low = b.min.y
        high = b.max.y
        self.aspect = 0
        frame(aspect: aspect)
        tick(0)
    }

    /// Stands the camera back just far enough that the whole swept disc stays in view.
    func frame(aspect: Float) {
        guard let camera, abs(aspect - self.aspect) > 0.001 else { return }
        self.aspect = aspect
        let mid = (low + high) / 2
        let back = SIMD3<Float>(0, sin(Self.elevation), cos(Self.elevation))
        let distance = Self.distance(aspect: aspect, radius: radius, half: (high - low) / 2)
        let target = SIMD3<Float>(0, mid, 0)
        camera.look(at: target, from: target + back * distance, relativeTo: nil)
    }

    func tick(_ dt: Float) {
        if let dragFrom {
            let next = dragFrom + dragTo
            if dt > 0 { velocity = velocity * 0.6 + (next - angle) / dt * 0.4 }
            angle = next
        } else {
            velocity += (Self.cruise - velocity) * (1 - exp(-1.4 * dt))
            angle += velocity * dt
        }
        pivot?.orientation = simd_quatf(angle: angle, axis: [0, 1, 0])
    }

    func drag(by radians: Float) {
        if dragFrom == nil { dragFrom = angle }
        dragTo = radians
    }

    func release(velocity v: Float) {
        dragFrom = nil
        dragTo = 0
        velocity = max(-12, min(12, v))
    }
}

/// A pan that only starts when the finger moves more sideways than up or down, so vertical
/// swipes pass through to the sheet. Reports the sideways translation and, at the end, speed.
struct SidewaysPan: UIGestureRecognizerRepresentable {
    var onChange: (CGFloat) -> Void
    var onEnd: (CGFloat) -> Void

    func makeUIGestureRecognizer(context: Context) -> UIPanGestureRecognizer {
        let pan = UIPanGestureRecognizer()
        pan.delegate = context.coordinator
        return pan
    }

    func handleUIGestureRecognizerAction(_ pan: UIPanGestureRecognizer, context: Context) {
        switch pan.state {
        case .began, .changed: onChange(pan.translation(in: pan.view).x)
        case .ended, .cancelled, .failed: onEnd(pan.state == .ended ? pan.velocity(in: pan.view).x : 0)
        default: break
        }
    }

    func makeCoordinator(converter: CoordinateSpaceConverter) -> Coordinator { Coordinator() }

    final class Coordinator: NSObject, UIGestureRecognizerDelegate {
        func gestureRecognizerShouldBegin(_ recognizer: UIGestureRecognizer) -> Bool {
            guard let pan = recognizer as? UIPanGestureRecognizer else { return true }
            let v = pan.velocity(in: pan.view)
            return abs(v.x) > abs(v.y) * 1.2
        }
    }
}
