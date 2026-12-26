//
//  BoardStage.swift
//  Z_UI Speaker Interface
//
//  The Zboard_01's 3D model: reading it, standing it up, finding things on it, and the camera
//  that flies from one to the next in the setup guide.
//

import SwiftUI
import RealityKit
import os

/// The board, and where things are on it. Places are in the circuit board file's millimetres.
enum BoardModel {
    /// Its longest side in millimetres, which the model is scaled to 1 by.
    static let side: Float = 65.4

    /// A place on the board, `up` from its component side, in the model's own space: standing up
    /// and facing you, the terminals along its top.
    static func place(_ x: Float, _ y: Float, up: Float = 0) -> SIMD3<Float> {
        [(x - 147.2) / side, (101.12 - y) / side, (up - 4.51) / side]
    }

    /// Read from its file once, and kept: that takes a moment, and everything after the first
    /// has it at once.
    private static var loading: Task<ModelEntity?, Never>?

    /// Reads it ahead of its first use.
    static func ready() {
        guard loading == nil else { return }
        loading = Task { try? await ModelEntity(named: "Zboard_01") }
    }

    /// A board of its own for each view, sharing the one's shapes and materials.
    static func stand() async -> BoardStand? {
        ready()
        guard let model = await loading?.value else {
            loading = nil
            return nil
        }
        return BoardStand(model.clone(recursive: true))
    }
}

/// The two slide switches: in both, the lever is to the right or the left.
enum BoardSwitch: Int, CaseIterable {
    /// SW1: a battery, or USB-C.
    case power
    /// SW5: mono, or stereo.
    case output

    /// How far down the board its lever is.
    var y: Float { self == .power ? 112.92 : 106.72 }
}

/// The board stood on its edge, turned half a turn about its normal so the green terminal blocks
/// are along the top, and scaled so its longest side is 1.
final class BoardStand {
    let pivot = Entity()
    /// The file's own levers were taken out of it, so that these can move.
    private var levers: [ModelEntity] = []
    /// A lever's middle when it's to the right, and how far it slides to the left: over twice the
    /// real one's 1.6 mm, so that there's no mistaking which side it's on.
    private static let right: Float = 141.12, travel: Float = 3.8

    init(_ model: ModelEntity) {
        let bounds = model.visualBounds(relativeTo: nil)
        let extent = max(bounds.extents.x, max(bounds.extents.y, bounds.extents.z))
        model.position = -bounds.center

        // The file is Z-up (KiCad's board normal) and RealityKit loads it Y-up, so here the
        // board's normal is Y.
        let flat = Entity()
        flat.addChild(model)
        flat.orientation = simd_quatf(angle: -.pi / 2, axis: [1, 0, 0]) * simd_quatf(angle: .pi, axis: [0, 1, 0])
        // Off-white, on the file's silver switches.
        var paint = PhysicallyBasedMaterial()
        paint.baseColor = .init(tint: UIColor(red: 0.95, green: 0.93, blue: 0.88, alpha: 1))
        paint.roughness = .init(floatLiteral: 0.5)
        paint.metallic = .init(floatLiteral: 0)
        for _ in BoardSwitch.allCases {
            let lever = ModelEntity(mesh: .generateBox(size: [0.00143, 0.00082, 0.002], cornerRadius: 0.0001), materials: [paint])
            levers.append(lever)
            flat.addChild(lever)
        }
        pivot.addChild(flat)
        pivot.scale = SIMD3(repeating: 1 / max(extent, 0.0001))
        for which in BoardSwitch.allCases { slide(which, left: 0) }
    }

    /// Slides a switch's lever: 0 to the right, 1 to the left.
    func slide(_ which: BoardSwitch, left: Float) {
        let p = BoardModel.place(Self.right - Self.travel * left, which.y, up: 0.757) * BoardModel.side / 1000
        levers[which.rawValue].position = [p.x, p.z, -p.y]
    }
}

/// The light round the board. A `RealityView` brings its own and the bare renderer has none, so this
/// is a studio much like it: a pale floor, dark walls, a soft ceiling with a long strip light in
/// front and another behind, and a big round lamp over the viewer's left shoulder. How bright each
/// is was fitted to a white ball in a `RealityView`, to within a few levels in 255.
enum BoardLight {
    private static let floor: Float = 0.47, walls: Float = 0.03, ceiling: Float = 0.24, strips: Float = 4.33, lamp: Float = 6.4
    private static var loading: Task<EnvironmentResource?, Never>?

    static func studio() async -> EnvironmentResource? {
        let task = loading ?? Task {
            guard let picture = picture() else { return nil }
            return try? await EnvironmentResource(equirectangular: picture)
        }
        loading = task
        return await task.value
    }

    /// All the way round and from top to bottom, in linear light.
    private static func picture() -> CGImage? {
        let width = 256, height = 128
        func rise(_ a: Float, _ b: Float, _ x: Float) -> Float { simd_smoothstep(a, b, x) }
        func toward(_ round: Float, _ up: Float) -> SIMD3<Float> { [-cos(up) * sin(round), sin(up), cos(up) * cos(round)] }
        let bulb = toward(0.36, 0.62)
        var pixels: [Float] = []
        pixels.reserveCapacity(width * height * 4)
        for j in 0..<height {
            let up = .pi / 2 - (Float(j) + 0.5) / Float(height) * .pi
            let low = 1 - rise(-0.30, -0.22, up), high = rise(0.35, 0.75, up)
            for i in 0..<width {
                let round = (Float(i) + 0.5) / Float(width) * 2 * .pi
                var light = low * floor + high * ceiling + (1 - low) * (1 - high) * walls
                // Straight along the ceiling, so each strip sinks toward its ends.
                let along = abs(cos(round))
                light += strips * (1 - rise(0.05, 0.11, abs(up - atan(0.754 * along)))) * rise(0.15, 0.25, along)
                light += lamp * (1 - rise(0.33, 0.42, acos(max(-1, min(1, simd_dot(toward(round, up), bulb))))))
                pixels += [light, light, light, 1]
            }
        }
        let bytes = pixels.withUnsafeBytes { Data($0) }
        guard let provider = CGDataProvider(data: bytes as CFData), let space = CGColorSpace(name: CGColorSpace.extendedLinearSRGB) else { return nil }
        let info = CGImageAlphaInfo.noneSkipLast.rawValue | CGBitmapInfo.floatComponents.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
        return CGImage(width: width, height: height, bitsPerComponent: 32, bitsPerPixel: 128, bytesPerRow: width * 16, space: space,
                       bitmapInfo: CGBitmapInfo(rawValue: info), provider: provider, decode: nil, shouldInterpolate: true,
                       intent: .defaultIntent)
    }
}

// MARK: - The camera

/// Something on the board to look at.
struct BoardShot: Equatable {
    /// What's in the middle.
    var at: SIMD3<Float>
    /// What has to fit about it, in millimetres.
    var size: CGSize
    /// The board's turn, and how far the camera is above it (or below), in radians.
    var turn: Float = 0
    var rise: Float = 0
    /// Kept free about it for labels, in points.
    var room = EdgeInsets()
    /// On its turntable: it goes round, and a finger can spin it.
    var spins = false
}

/// Where the camera is for a shot, in a view with part of it covered.
struct BoardCamera: Equatable {
    /// A long lens: up close, the edge turning toward the camera would need room of its own.
    static let fov: Float = 20
    private static let slope = tan(fov / 2 * .pi / 180)

    /// Everything about it that moves: what it looks at, the board's turn, the camera's rise, its
    /// distance (its logarithm, so that it closes in evenly), and how far what it looks at is from
    /// the middle of the view, right and down, as a share of the view's height.
    var values: SIMD8<Float>

    init(values: SIMD8<Float>) { self.values = values }

    /// `clear`: the part of the view with nothing over it. `type`: how big its labels are.
    init(_ shot: BoardShot, view: CGSize, clear: CGRect, type: CGFloat = 1) {
        let H = Float(max(1, view.height)), room = shot.room
        let clear = CGRect(x: clear.minX + room.leading * type, y: clear.minY + room.top * type,
                           width: max(40, clear.width - (room.leading + room.trailing) * type),
                           height: max(40, clear.height - (room.top + room.bottom) * type))
        let tall = Float(shot.size.height) / BoardModel.side / Float(max(1, clear.height))
        let wide = Float(shot.size.width) / BoardModel.side / Float(max(1, clear.width))
        let distance = max(tall, wide) * H / (2 * Self.slope)
        values = [shot.at.x, shot.at.y, shot.at.z, shot.turn, shot.rise, log(distance),
                  Float(clear.midX - view.width / 2) / H, Float(clear.midY - view.height / 2) / H]
    }

    var turn: Float {
        get { values[3] }
        set { values[3] = newValue }
    }

    private var back: SIMD3<Float> { [0, sin(values[4]), cos(values[4])] }
    private var up: SIMD3<Float> { [0, cos(values[4]), -sin(values[4])] }

    /// Its place, and a point straight ahead of it.
    var pose: (from: SIMD3<Float>, at: SIMD3<Float>) {
        let d = exp(values[5]), across = 2 * d * Self.slope
        let target = turned([values[0], values[1], values[2]])
        let from = target + back * d - SIMD3(1, 0, 0) * values[6] * across + up * values[7] * across
        return (from, from - back)
    }

    private func turned(_ p: SIMD3<Float>) -> SIMD3<Float> {
        [cos(turn) * p.x + sin(turn) * p.z, p.y, cos(turn) * p.z - sin(turn) * p.x]
    }

    /// Where a place on the board is in the view.
    func point(_ p: SIMD3<Float>, in view: CGSize) -> CGPoint {
        let away = turned(p) - pose.from
        let depth = max(0.001, -simd_dot(away, back)) * Self.slope
        let half = view.height / 2
        return CGPoint(x: view.width / 2 + CGFloat(away.x / depth) * half,
                       y: half - CGFloat(simd_dot(away, up) / depth) * half)
    }
}

/// Moves the camera from shot to shot, and the levers, a frame at a time.
@Observable
final class BoardTour {
    /// It's where it was sent, and the labels over it are in the right places.
    private(set) var arrived = false
    /// The board has been drawn.
    private(set) var drawn = false
    /// Counts the levers' slides, for their haptic.
    private(set) var flicks = 0
    /// The camera, the board or a lever is on its way somewhere.
    @ObservationIgnored private(set) var moving = true

    /// A value on its way to another: critically damped, so it never goes past.
    private struct Chase {
        var at = SIMD8<Float>(), speed = SIMD8<Float>()

        mutating func step(to aim: SIMD8<Float>, response: Float, _ dt: Float) {
            let w = 2 * Float.pi / response, fall = exp(-w * dt), off = at - aim, push = speed + w * off
            at = aim + (off + push * dt) * fall
            speed = (speed - w * push * dt) * fall
        }
    }

    @ObservationIgnored private var aim: BoardCamera?
    @ObservationIgnored private var spins = false
    /// One chases the other, so it eases away as well as in.
    @ObservationIgnored private var lead = Chase()
    @ObservationIgnored private var now = Chase()
    @ObservationIgnored private var levers = Chase()
    /// Where each lever goes, 0 right and 1 left, and how long until it does.
    @ObservationIgnored private var leverAim: SIMD8<Float>?
    @ObservationIgnored private var wait: Float = 0

    @ObservationIgnored private var stand: BoardStand?
    @ObservationIgnored private var camera: Entity?
    @ObservationIgnored private var frames = 0

    // The turntable: its pace, and a finger on it.
    private static let cruise: Float = 0.35
    @ObservationIgnored private var pace = cruise
    @ObservationIgnored private var dragFrom: Float?
    @ObservationIgnored private var dragTo: Float = 0

    /// Off to a shot. `still`: straight there.
    func go(to shot: BoardShot, view: CGSize, clear: CGRect, type: CGFloat = 1, still: Bool = false) {
        var next = BoardCamera(shot, view: view, clear: clear, type: type)
        if shot.spins {
            next.turn = now.at[3]
        } else {
            // The short way round.
            next.turn += 2 * .pi * ((now.at[3] - next.turn) / (2 * .pi)).rounded()
            if spins { now.speed[3] = pace; lead.speed[3] = pace }
        }
        if shot.spins, !spins { pace = 0 }
        let first = aim == nil
        spins = shot.spins
        aim = next
        if first || still {
            lead = Chase(at: next.values)
            now = Chase(at: next.values)
        }
        if arrived { arrived = false }
    }

    /// Shows which way the levers go: from the other side, once the camera is there.
    func flick(power left: Bool, output outLeft: Bool) {
        var to = SIMD8<Float>()
        to[0] = left ? 1 : 0
        to[1] = outLeft ? 1 : 0
        levers = Chase(at: [1 - to[0], 1 - to[1], 0, 0, 0, 0, 0, 0])
        leverAim = to
        wait = 0.55
    }

    func attach(_ stand: BoardStand, camera: Entity) {
        self.stand = stand
        self.camera = camera
        frames = 0
        tick(0)
    }

    /// Its first frames take longest: it stays out of sight for those.
    func frameDrawn() {
        frames += 1
        if frames == 4 { drawn = true }
        if LaunchOptions.setupPlay {
            let now = CACurrentMediaTime()
            if last > 0 { gaps.append(Float(now - last) * 1000) }
            last = now
        }
    }

    /// Nothing moved, so there's no gap to measure.
    func frameLeftOut() { last = 0 }

    func tick(_ dt: Float) {
        guard aim != nil, let stand, let camera else { return }
        let dt = min(dt, 1 / 20)
        if spins {
            if let dragFrom {
                let next = dragFrom + dragTo
                if dt > 0 { pace = pace * 0.6 + (next - now.at[3]) / dt * 0.4 }
                now.at[3] = next
            } else {
                pace += (Self.cruise - pace) * (1 - exp(-1.4 * dt))
                now.at[3] += pace * dt
            }
            lead.at[3] = now.at[3]
            aim?.turn = now.at[3]
        }
        if let aim {
            lead.step(to: aim.values, response: 0.55, dt)
            now.step(to: lead.at, response: 0.55, dt)
            let off = now.at - aim.values
            if !arrived, off.max() < 0.004, off.min() > -0.004 { arrived = true }
            if !spins, off.max() < 0.0002, off.min() > -0.0002 {
                lead = Chase(at: aim.values)
                now = lead
            }
            moving = spins || now.at != aim.values || leverAim != nil
        }
        let seen = BoardCamera(values: now.at)
        stand.pivot.orientation = simd_quatf(angle: .pi + seen.turn, axis: [0, 1, 0])
        let pose = seen.pose
        camera.look(at: pose.at, from: pose.from, relativeTo: nil)

        if let to = leverAim {
            if arrived { wait -= dt }
            if wait <= 0 {
                if levers.speed == SIMD8(), levers.at != to { flicks += 1 }
                levers.step(to: to, response: 0.42, dt)
                if (levers.at - to).max() < 0.002, (to - levers.at).max() < 0.002 {
                    levers = Chase(at: to)
                    leverAim = nil
                }
            }
            for which in BoardSwitch.allCases { stand.slide(which, left: levers.at[which.rawValue]) }
        }
    }

    /// The milliseconds between frames since the last time, for `-ZSetupPlay`.
    @ObservationIgnored private var gaps: [Float] = []
    @ObservationIgnored private var last: CFTimeInterval = 0

    func report(_ name: String) {
        let sorted = gaps.sorted(), n = max(1, gaps.count)
        // How many frames took one tick of a 120 Hz display, two, three, or more.
        let ticks = Dictionary(grouping: gaps) { min(4, Int(($0 / 8.33).rounded())) }.mapValues(\.count)
        print("ZSETUP \(name): \(gaps.count) frames, average \(gaps.reduce(0, +) / Float(n)) ms, middle \(sorted.isEmpty ? 0 : sorted[n / 2]), worst \(sorted.last ?? 0); ticks \(ticks.sorted { $0.key < $1.key }.map { "\($0.key):\($0.value)" }.joined(separator: " "))")
        gaps = []
    }

    func drag(by radians: Float) {
        guard spins else { return }
        if dragFrom == nil { dragFrom = now.at[3] }
        dragTo = radians
    }

    func release(pace v: Float) {
        dragFrom = nil
        dragTo = 0
        pace = max(-12, min(12, v))
    }
}

/// The board as a tour shows it, filling the view.
struct BoardStage: View {
    let tour: BoardTour

    var body: some View {
        BoardCanvas(tour: tour)
            .opacity(tour.drawn ? 1 : 0)
            .scaleEffect(tour.drawn ? 1 : 0.94)
            .animation(.smooth(duration: 0.7), value: tour.drawn)
            .gesture(SidewaysPan(onChange: { dx in tour.drag(by: Float(dx) * 0.012) },
                                 onEnd: { vx in tour.release(pace: Float(vx) * 0.012) }))
            .accessibilityLabel("3D model of the Zboard_01")
    }
}

/// RealityKit's renderer, run by the display. A `RealityView` draws 60 frames a second at most, and
/// this as many as the display shows.
private struct BoardCanvas: UIViewRepresentable {
    let tour: BoardTour

    func makeUIView(context: Context) -> Canvas { Canvas(tour: tour) }
    func updateUIView(_ canvas: Canvas, context: Context) {}
    static func dismantleUIView(_ canvas: Canvas, coordinator: ()) { canvas.stop() }

    final class Canvas: UIView {
        override class var layerClass: AnyClass { CAMetalLayer.self }
        private var metal: CAMetalLayer { layer as! CAMetalLayer }
        private let tour: BoardTour
        private let clock = FrameClock()
        private var renderer: RealityRenderer?
        /// Frames asked for and not drawn yet.
        private let waiting = OSAllocatedUnfairLock(initialState: 0)
        /// Frames still to draw though nothing moves.
        private var due = 4

        init(tour: BoardTour) {
            self.tour = tour
            super.init(frame: .zero)
            metal.device = MTLCreateSystemDefaultDevice()
            metal.pixelFormat = .bgra8Unorm_srgb
            // The renderer's own colours. Left out, they show as sRGB, washed out.
            metal.colorspace = CGColorSpace(name: CGColorSpace.displayP3)
            metal.maximumDrawableCount = 3
            Task { [weak self] in
                guard let stand = await BoardModel.stand(), let self else { return }
                let camera = PerspectiveCamera()
                camera.camera.fieldOfViewInDegrees = BoardCamera.fov
                guard let renderer = try? RealityRenderer() else { return }
                renderer.entities.append(contentsOf: [stand.pivot, camera])
                renderer.activeCamera = camera
                renderer.cameraSettings.antialiasing = .multisample4X
                renderer.lighting.resource = await BoardLight.studio()
                self.renderer = renderer
                paint()
                tour.attach(stand, camera: camera)
                clock.start { [weak self] dt in self?.draw(dt) ?? false }
            }
            registerForTraitChanges([UITraitUserInterfaceStyle.self]) { (canvas: Canvas, _) in canvas.paint() }
        }

        required init?(coder: NSCoder) { fatalError("init(coder:) is not used") }

        func stop() { clock.stop() }

        /// The page behind the board.
        private func paint() {
            due = max(due, 2)
            renderer?.cameraSettings.colorBackground = .color(UIColor(Z.background).resolvedColor(with: traitCollection).cgColor)
        }

        override func layoutSubviews() {
            super.layoutSubviews()
            metal.contentsScale = window?.screen.scale ?? traitCollection.displayScale
            due = max(due, 2)
        }

        /// Fewer pixels while it moves, which keeps up with a 120 Hz display. Still, it's drawn as
        /// sharp as the display goes, and then not again until something moves.
        private func fit() {
            let scale = min(metal.contentsScale, tour.moving ? 2 : 3)
            let size = CGSize(width: max(1, (bounds.width * scale).rounded()), height: max(1, (bounds.height * scale).rounded()))
            if metal.drawableSize != size { metal.drawableSize = size }
        }

        private func draw(_ dt: Double) -> Bool {
            tour.tick(Float(dt))
            if tour.moving { due = 2 }
            guard due > 0 else { tour.frameLeftOut(); return true }
            fit()
            // Never waits for one: a frame that can't be drawn yet is left out.
            guard let renderer, window != nil, waiting.withLock({ $0 }) < 2, let drawable = metal.nextDrawable(),
                  let output = try? RealityRenderer.CameraOutput(.singleProjection(colorTexture: drawable.texture)) else { return true }
            waiting.withLock { $0 += 1 }
            due -= 1
            tour.frameDrawn()
            let shown = Shown(drawable: drawable)
            try? renderer.updateAndRender(deltaTime: dt, cameraOutput: output, onComplete: { [waiting] _ in
                shown.drawable.present()
                waiting.withLock { $0 -= 1 }
            })
            return true
        }

        private struct Shown: @unchecked Sendable { let drawable: any CAMetalDrawable }
    }
}
