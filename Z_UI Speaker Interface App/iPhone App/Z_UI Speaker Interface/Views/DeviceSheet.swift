//
//  DeviceSheet.swift
//  Z_UI Speaker Interface
//
//  Find and connect to a board. Shows the board's own 3D model.
//

import SwiftUI
import RealityKit
import UniformTypeIdentifiers

struct DeviceSheet: View {
    @Environment(BoardStore.self) private var store
    @State private var choosingFirmware = false

    var body: some View {
        VStack(spacing: 18) {
            BoardModelView()
                .frame(height: 210)

            VStack(spacing: 6) {
                Text(store.state.name)
                    .font(ZFont.orbitron(16))
                    .tracking(2.4)
                    .foregroundStyle(Z.ink)
                Text(subtitle)
                    .font(ZFont.mono(11))
                    .foregroundStyle(Z.muted)
                    .multilineTextAlignment(.center)
                    .contentTransition(.interpolate)
            }
            .animation(.smooth, value: subtitle)

            if !store.updateNote.isEmpty {
                Text(store.updateNote)
                    .font(ZFont.mono(11))
                    .foregroundStyle(Z.ink)
                    .multilineTextAlignment(.center)
            }
            if store.status == .connected && !store.updating {
                VStack(spacing: 6) {
                    Button("Update firmware") { choosingFirmware = true }
                        .font(ZFont.inter(15, .medium))
                        .buttonStyle(.glass)
                    Text("Hold both buttons for 3 seconds, then choose a trusted zboard_01.bin. Keep the app open.")
                        .font(ZFont.mono(11))
                        .foregroundStyle(Z.muted)
                        .multilineTextAlignment(.center)
                }
            }

            VStack(spacing: 8) {
                ForEach(store.discovered) { board in
                    Button { store.connect(board) } label: {
                        HStack(spacing: 10) {
                            StatusDot(on: store.connectedID == board.id,
                                      pulsing: store.status == .connecting)
                            Text(board.name)
                                .font(ZFont.inter(15, .medium))
                                .foregroundStyle(Z.ink)
                            Spacer()
                            Text("\(board.rssi) dBm")
                                .font(ZFont.mono(10))
                                .foregroundStyle(Z.muted)
                        }
                        .padding(.horizontal, 18)
                        .frame(height: 48)
                        .glassEffect(.regular.interactive(), in: .capsule)
                    }
                    .buttonStyle(PressScaleStyle(scale: 0.97))
                    .transition(.scale(scale: 0.9).combined(with: .opacity))
                }
                if store.discovered.isEmpty {
                    Text(store.isScanning ? "Looking for boards…" : "Tap Find boards to search nearby")
                        .font(ZFont.mono(11))
                        .foregroundStyle(Z.dim)
                        .frame(height: 44)
                }
            }
            .animation(.spring(response: 0.4, dampingFraction: 0.75), value: store.discovered)
            .disabled(store.updating)

            // The buttons sit at the sheet's foot, as far in from its bottom as from its sides,
            // with corners concentric with the sheet's own.
            Spacer(minLength: 0)

            GlassEffectContainer(spacing: 12) {
                HStack(spacing: 12) {
                    Button {
                        store.isScanning ? store.stopScan() : store.scan()
                    } label: {
                        Text(store.isScanning ? "Stop" : "Find boards")
                            .font(ZFont.inter(15, .medium))
                            .frame(maxWidth: .infinity, minHeight: 52)
                            .contentShape(Self.footShape)
                    }
                    .buttonStyle(PressScaleStyle(scale: 0.97))
                    .glassEffect(.regular.interactive(), in: Self.footShape)

                    Button {
                        store.status == .connected ? store.disconnect() : store.startDemo()
                    } label: {
                        Text(store.status == .connected ? "Disconnect" : "Demo board")
                            .font(ZFont.inter(15, .medium))
                            .frame(maxWidth: .infinity, minHeight: 52)
                            .contentShape(Self.footShape)
                    }
                    .buttonStyle(PressScaleStyle(scale: 0.97))
                    .glassEffect(.regular.interactive(), in: Self.footShape)
                }
            }
            .foregroundStyle(Z.ink)
            .sensoryFeedback(.success, trigger: store.status == .connected)
        }
        .padding(24)
        .presentationDetents([.medium, .large])
        .fileImporter(isPresented: $choosingFirmware, allowedContentTypes: [.data]) { result in
            if case .success(let url) = result { store.installFirmware(url) }
        }
        .presentationDragIndicator(.visible)
    }

    /// Concentric with the sheet's corners, whatever its size and detent.
    private static let footShape = ConcentricRectangle(corners: .concentric(minimum: .fixed(16)), isUniform: true)

    private var subtitle: String {
        if let note = store.bluetoothNote, store.status != .connected { return note + " · using the demo board" }
        switch store.status {
        case .demo: return "Demo board · no hardware connected"
        case .connecting: return "Connecting…"
        case .connected: return "Connected · firmware \(store.state.firmware)"
        case .offline: return "Offline · the board went out of range"
        }
    }
}

/// The board's 3D model on a slow turntable. Drag sideways to spin it: it coasts, then eases
/// back to the turntable's pace. RealityKit turns it every frame it draws (60 Hz, 120 Hz on
/// ProMotion), and the camera stands back far enough that no corner ever leaves the frame.
/// A drag that's more down than sideways is left to the sheet, so it can be swiped away here too.
struct BoardModelView: View {
    @State private var turntable = Turntable()

    var body: some View {
        GeometryReader { geo in
            let aspect = Float(max(geo.size.width, 1) / max(geo.size.height, 1))
            RealityView { content in
                guard let model = try? await ModelEntity(named: "Zboard_01") else { return }
                let bounds = model.visualBounds(relativeTo: nil)
                let extent = max(bounds.extents.x, max(bounds.extents.y, bounds.extents.z))
                model.position = -bounds.center

                // The file is Z-up (KiCad's board normal) and RealityKit loads it Y-up, so here
                // the board's normal is Y. Stand the board up on its edge, turned half a turn
                // about its normal so the green terminal blocks are along the top.
                let flat = Entity()
                flat.addChild(model)
                flat.orientation = simd_quatf(angle: -.pi / 2, axis: [1, 0, 0])
                    * simd_quatf(angle: Turntable.boardTurn, axis: [0, 1, 0])

                let pivot = Entity()
                pivot.addChild(flat)
                pivot.scale = SIMD3(repeating: 1 / max(extent, 0.0001))
                content.add(pivot)

                let camera = PerspectiveCamera()
                camera.camera.fieldOfViewInDegrees = Turntable.fov
                content.add(camera)

                turntable.attach(pivot: pivot, camera: camera, aspect: aspect)
                turntable.subscription = content.subscribe(to: SceneEvents.Update.self) { event in
                    turntable.tick(Float(event.deltaTime))
                }
            } update: { _ in
                turntable.frame(aspect: aspect)
            } placeholder: {
                ProgressView().tint(Z.muted)
            }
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
    static let fov: Float = 34
    /// The board's turn about its own normal (KiCad's Z), putting the terminal blocks on top.
    static let boardTurn: Float = .pi
    /// Turntable pace, radians a second.
    private static let cruise: Float = 0.35
    /// Camera height over the board, as a slope: about 27° down onto it.
    private static let elevation: Float = atan2(0.75, 1.45)

    var subscription: Any?
    private weak var pivot: Entity?
    private weak var camera: Entity?
    private var radius: Float = 0.71
    private var low: Float = -0.1
    private var high: Float = 0.1
    private var aspect: Float = 1.6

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
        let margin: Float = 1.08
        let tanV = tan(Self.fov / 2 * .pi / 180) / margin
        let tanH = tanV * aspect
        let mid = (low + high) / 2
        let back = SIMD3<Float>(0, sin(Self.elevation), cos(Self.elevation))
        let up = SIMD3<Float>(0, cos(Self.elevation), -sin(Self.elevation))
        var distance: Float = 0
        for h in [low - mid, high - mid] {
            for step in 0..<72 {
                let a = Float(step) / 72 * 2 * .pi
                let p = SIMD3<Float>(radius * cos(a), h, radius * sin(a))
                let need = simd_dot(p, back) + max(abs(p.x) / tanH, abs(simd_dot(p, up)) / tanV)
                distance = max(distance, need)
            }
        }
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
