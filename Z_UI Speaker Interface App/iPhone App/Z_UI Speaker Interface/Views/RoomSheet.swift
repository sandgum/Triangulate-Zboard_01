//
//  RoomSheet.swift
//  Z_UI Speaker Interface
//
//  Room correction, opened from the EQ card's Room key: measure the board in its room with the
//  phone's microphone, and keep a correction underneath the graphic EQ.
//

import SwiftUI

struct RoomSheet: View {
    @Environment(BoardStore.self) private var store
    @State private var session = RoomCalibration()
    @State private var confirmingRemove = false

    var body: some View {
        WholeSheet { size, inset in
            VStack(spacing: 18) {
                VStack(spacing: 6) {
                    Text("ROOM CORRECTION")
                        .font(ZFont.orbitron(16))
                        .tracking(2.4)
                        .foregroundStyle(Z.ink)
                    Text(subtitle)
                        .font(ZFont.small(11))
                        .foregroundStyle(Z.muted)
                        .multilineTextAlignment(.center)
                        .contentTransition(.interpolate)
                }
                .padding(.top, 8)
                .animation(.smooth, value: subtitle)

                // A short sheet (a phone on its side, a folded one) doesn't hold it all: it scrolls.
                ScrollView {
                    content
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .transition(.opacity.combined(with: .scale(scale: 0.97)))
                }
                .scrollIndicators(.hidden)
                .scrollBounceBehavior(.basedOnSize)

                // The buttons sit at the sheet's foot, as far in from its bottom as from its sides,
                // with corners concentric with the sheet's own.
                footer
            }
            .padding(SheetPlaces.margin)
            .padding(.top, inset.top)
            // On its side, clear of the camera at either end.
            .padding(.leading, size.width > size.height ? inset.leading : 0)
            .padding(.trailing, size.width > size.height ? inset.trailing : 0)
            .frame(width: size.width, height: size.height)
        }
        .foregroundStyle(Z.ink)
        .animation(.smooth(duration: 0.35), value: session.phase)
        .animation(.smooth(duration: 0.35), value: session.kept)
        .sensoryFeedback(.success, trigger: session.phase == .finished)
        .sensoryFeedback(.error, trigger: isFailed)
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
        .confirmationDialog("Remove the room correction?", isPresented: $confirmingRemove, titleVisibility: .visible) {
            Button("Remove", role: .destructive) { store.removeCalibration() }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("The board goes back to its uncorrected sound. Your EQ isn't affected.")
        }
        .onAppear {
            if LaunchOptions.roomAutoStart { session.start(with: store) }
        }
        .onDisappear {
            // Closing the sheet stops a run, and a result not kept is dropped from the board.
            if session.isRunning {
                session.cancel(with: store)
            } else if session.result != nil, !session.kept {
                session.discard(with: store)
            }
        }
    }

    private var isFailed: Bool {
        if case .failed = session.phase { return true }
        return false
    }

    private var subtitle: String {
        if store.isDemo { return "Demo board · a made-up room, no microphone" }
        if !store.state.canCalibrate { return "This board's firmware can't measure yet" }
        if !store.state.calStored { return "Not calibrated" }
        return store.state.calOn ? "In use · under your EQ" : "Bypassed"
    }

    // MARK: Content

    @ViewBuilder private var content: some View {
        switch session.phase {
        case .idle:
            VStack(alignment: .leading, spacing: 16) {
                if store.state.calStored { inUseRow }
                VStack(alignment: .leading, spacing: 12) {
                    step(1, "Set the volume where you usually listen.")
                    step(2, "Hold the phone where you sit, its bottom edge toward the board.")
                    step(3, "Stay quiet. The board plays three sweeps, about \(Int((3 * session.stepSeconds(store)).rounded())) seconds in all.")
                }
                .padding(.horizontal, Z.rowTextInset)
                note("Music pauses and your EQ is bypassed during the sweeps, so only the speaker and the room are measured. The correction then sits underneath the EQ: your bands and presets start from a flat response.")
            }

        case .sweeping(let n, let title):
            VStack(alignment: .leading, spacing: 14) {
                Text(title)
                    .font(ZFont.inter(17, .medium))
                    .contentTransition(.interpolate)
                TimelineView(.periodic(from: .now, by: 0.1)) { context in
                    TickRow(lit: Int((progress(step: n, at: context.date) * Double(TickRow.standard)).rounded()))
                }
                Text("Sweep \(n) of \(RoomCalibration.sweepCount). Keep the phone still and the room quiet.")
                    .font(ZFont.small(11))
                    .foregroundStyle(Z.muted)
            }
            .padding(.horizontal, Z.rowTextInset)

        case .failed(let message):
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Image(systemName: "exclamationmark.triangle.fill")
                    .font(.system(size: 13, weight: .semibold))
                Text(message)
                    .font(ZFont.plain(15))
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, Z.rowTextInset)

        case .finished:
            if let before = session.before, let result = session.result {
                VStack(alignment: .leading, spacing: 14) {
                    ResponseChart(before: before, after: session.after, band: result.band)
                    VStack(spacing: 0) {
                        stat("Before", session.flatnessBefore.map { String(format: "±%.1f dB", $0.rms) } ?? "–", lit: false)
                        stat("After, measured", session.flatnessAfter.map { String(format: "±%.1f dB", $0.rms) } ?? "–", lit: true)
                        stat("Level trim", String(format: "%+.1f dB", result.preampDB), lit: false)
                    }
                    note("Average unevenness from \(hz(result.band.lowerBound)) to \(hz(result.band.upperBound)), with \(result.filters.count) filter\(result.filters.count == 1 ? "" : "s"). \u{201C}After\u{201D} comes from a sweep played through the correction, not a prediction. Bass below 120 Hz is only ever cut, never boosted, and the trim keeps the board as loud as before.")
                    if session.kept {
                        Label("Kept on the board, under your EQ", systemImage: "checkmark.circle.fill")
                            .font(ZFont.plain(15))
                            .padding(.horizontal, Z.rowTextInset)
                            .transition(.opacity)
                    }
                }
            }
        }
    }

    /// The stored correction, switched on or off: a row like the cards' rows.
    private var inUseRow: some View {
        Button {
            store.setCalibration(on: !store.state.calOn)
        } label: {
            MenuRow(title: "Use room correction", lit: 0) {
                MiniSwitch(on: store.state.calOn)
            }
            .background(Capsule().fill(Z.ink.opacity(0.06)))
            .overlay(Capsule().strokeBorder(Z.ink.opacity(0.12), lineWidth: 1))
        }
        .buttonStyle(PressScaleStyle(scale: 0.98))
        .animation(.snappy(duration: 0.24), value: store.state.calOn)
        .accessibilityAddTraits(.isToggle)
        .accessibilityValue(store.state.calOn ? "On" : "Off")
    }

    private func progress(step: Int, at date: Date) -> Double {
        let length = session.stepSeconds(store)
        let into = session.sweepStarted.map { min(1, date.timeIntervalSince($0) / length) } ?? 0
        return (Double(step - 1) + into) / Double(RoomCalibration.sweepCount)
    }

    private func step(_ n: Int, _ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 12) {
            Text("\(n)")
                .font(ZFont.small(11, strong: true))
                .foregroundStyle(Z.page)
                .frame(width: 20, height: 20)
                .background(Circle().fill(Z.ink))
            Text(text)
                .font(ZFont.plain(15))
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private func note(_ text: String) -> some View {
        Text(text)
            .font(ZFont.small(10))
            .foregroundStyle(Z.dim)
            .lineSpacing(3)
            .fixedSize(horizontal: false, vertical: true)
            .padding(.horizontal, Z.rowTextInset)
    }

    private func stat(_ title: String, _ value: String, lit: Bool) -> some View {
        HStack(spacing: 10) {
            Capsule()
                .fill(lit ? Z.ink : Z.muted)
                .frame(width: 14, height: lit ? 3 : 2)
            Text(title)
                .font(ZFont.plain(15))
                .foregroundStyle(lit ? Z.ink : Z.muted)
            Spacer(minLength: 8)
            Text(value)
                .font(ZFont.small(12))
                .monospacedDigit()
        }
        .padding(.horizontal, Z.rowTextInset)
        .frame(height: 36)
    }

    private func hz(_ f: Double) -> String {
        f >= 1000 ? String(format: "%.1f kHz", f / 1000) : String(format: "%.0f Hz", f)
    }

    // MARK: Buttons

    @ViewBuilder private var footer: some View {
        GlassEffectContainer(spacing: 12) {
            HStack(spacing: 12) {
                switch session.phase {
                case .idle:
                    if store.state.calStored {
                        footButton("Remove") { confirmingRemove = true }
                    }
                    footButton(store.state.calStored ? "Measure again" : "Start measuring", primary: true) {
                        session.start(with: store)
                    }
                    .disabled(!store.isDemo && !store.state.canCalibrate)
                case .sweeping:
                    footButton("Cancel") { session.cancel(with: store) }
                case .failed:
                    footButton("Try again", primary: true) { session.start(with: store) }
                case .finished:
                    if session.kept {
                        footButton("Done", primary: true) { session.reset() }
                    } else {
                        footButton("Discard") { session.discard(with: store) }
                        footButton("Keep", primary: true) { session.keep(with: store) }
                    }
                }
            }
        }
    }

    private func footButton(_ title: String, primary: Bool = false, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(title)
                .font(ZFont.inter(15, .medium))
                .foregroundStyle(primary ? Z.page : Z.ink)
                .frame(maxWidth: .infinity, minHeight: 52)
                .background { if primary { Self.footShape.fill(Z.ink) } }
                .contentShape(Self.footShape)
        }
        .buttonStyle(PressScaleStyle(scale: 0.97))
        .glassEffect(.regular.interactive(), in: Self.footShape)
    }

    /// Concentric with the sheet's corners, whatever its size.
    private static let footShape = ConcentricRectangle(corners: .concentric(minimum: .fixed(16)), isUniform: true)
}

/// The response before and after, each drawn about its own average level in the corrected range:
/// the shape is what matters, not the loudness. The corrected range is shaded.
struct ResponseChart: View {
    let before: ResponseCurve
    let after: ResponseCurve?
    let band: ClosedRange<Double>

    private let fMin = 40.0, fMax = 18_000.0, span = 15.0
    private let grid: [(Double, String)] = [(100, "100"), (1_000, "1k"), (10_000, "10k")]

    private func x(_ f: Double, _ w: CGFloat) -> CGFloat {
        CGFloat((log10(min(max(f, fMin), fMax)) - log10(fMin)) / (log10(fMax) - log10(fMin))) * w
    }

    private func y(_ db: Double, _ h: CGFloat) -> CGFloat {
        CGFloat((span - min(max(db, -span), span)) / (2 * span)) * h
    }

    private func path(_ c: ResponseCurve, _ size: CGSize) -> Path {
        let idx = c.freqs.indices.filter { band.contains(c.freqs[$0]) }
        let mean = idx.isEmpty ? 0 : idx.map { c.db[$0] }.reduce(0, +) / Double(idx.count)
        var p = Path()
        for i in c.freqs.indices {
            let pt = CGPoint(x: x(c.freqs[i], size.width), y: y(c.db[i] - mean, size.height))
            if i == 0 { p.move(to: pt) } else { p.addLine(to: pt) }
        }
        return p
    }

    var body: some View {
        Canvas { ctx, size in
            // The range that was corrected.
            let lo = x(band.lowerBound, size.width), hi = x(band.upperBound, size.width)
            ctx.fill(Path(CGRect(x: lo, y: 0, width: hi - lo, height: size.height)),
                     with: .color(Z.ink.opacity(0.05)))

            for db in [-10.0, -5, 0, 5, 10] {
                var line = Path()
                line.move(to: .init(x: 0, y: y(db, size.height)))
                line.addLine(to: .init(x: size.width, y: y(db, size.height)))
                ctx.stroke(line, with: .color(Z.ink.opacity(db == 0 ? 0.3 : 0.1)), lineWidth: db == 0 ? 1 : 0.5)
                if db != 0 {
                    ctx.draw(Text("\(Int(db))").font(ZFont.small(8)).foregroundStyle(Z.dim),
                             at: .init(x: 10, y: y(db, size.height) - 6))
                }
            }
            for (f, label) in grid {
                var line = Path()
                line.move(to: .init(x: x(f, size.width), y: 0))
                line.addLine(to: .init(x: x(f, size.width), y: size.height))
                ctx.stroke(line, with: .color(Z.ink.opacity(0.1)), lineWidth: 0.5)
                ctx.draw(Text(label).font(ZFont.small(8)).foregroundStyle(Z.dim),
                         at: .init(x: x(f, size.width) + 10, y: size.height - 7))
            }

            ctx.stroke(path(before, size), with: .color(Z.muted), lineWidth: 1.5)
            if let after {
                ctx.stroke(path(after, size), with: .color(Z.ink), lineWidth: 2.5)
            }
        }
        .frame(height: 190)
        .padding(.horizontal, 4)
        .accessibilityLabel("Frequency response before and after room correction")
    }
}
