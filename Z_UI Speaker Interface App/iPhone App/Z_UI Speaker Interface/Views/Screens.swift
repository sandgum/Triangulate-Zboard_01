//
//  Screens.swift
//  Z_UI Speaker Interface
//
//  What the glass display card shows for each view.
//

import SwiftUI

// MARK: - Play

struct NowPlayingScreen: View {
    let np: NowPlaying
    var artwork: UIImage? = nil
    /// Under "Nothing playing": what to do about it.
    var hint = ""
    /// Karaoke mode is on: the header says so in place of "Now Playing".
    var karaoke = false
    /// Source and link, shown top right: "Demo · BT · Stereo".
    let status: String
    let trackForward: Bool
    /// Whether the board is on, for its power button at the end of the header. Nil leaves that out.
    var power: Bool? = nil
    var onPower: () -> Void = {}
    /// Whether the card is being pulled just now. Asked as the clock ticks over.
    var isMoving: () -> Bool = { false }
    /// In the expanded mode, a tap on the art plays or pauses.
    var onTap: (() -> Void)? = nil

    var body: some View {
        // The art fills the whole card. Everything else sits on it, over shaded edges.
        ZStack {
            AlbumArt(id: np.title + "\u{1F}" + np.album, image: artwork, playing: np.isPlaying, forward: trackForward)

            VStack(spacing: 0) {
                TopShade()
                Spacer(minLength: 0)
                LinearGradient(stops: [
                    .init(color: Z.background.opacity(0), location: 0),
                    .init(color: Z.background.opacity(0.5), location: 0.45),
                    .init(color: Z.background.opacity(0.82), location: 1),
                ], startPoint: .top, endPoint: .bottom)
                    .frame(height: 210)
            }
            .allowsHitTesting(false)

            VStack(alignment: .leading, spacing: 0) {
                HStack(spacing: 8) {
                    Text(karaoke ? "KARAOKE MODE" : AppView.play.kicker.uppercased())
                        .font(ZFont.mono(10))
                        .tracking(0.8)
                        .foregroundStyle(Z.ink.opacity(karaoke ? 1 : 0.85))
                        .contentTransition(.interpolate)
                        .animation(.smooth(duration: 0.3), value: karaoke)
                    Spacer(minLength: 8)
                    Text(status.uppercased())
                        .font(ZFont.small(10))
                        .tracking(0.8)
                        .foregroundStyle(Z.ink.opacity(0.75))
                        .lineLimit(1)
                        .contentTransition(.interpolate)
                        .animation(.smooth(duration: 0.3), value: status)
                    if let power {
                        PowerButton(on: power, action: onPower)
                            .padding(.leading, 4)
                            .transition(.scale(scale: 0.6).combined(with: .opacity))
                    }
                }
                .padding(.leading, Z.rowTextInset)
                // In the middle of the row's round end, which is concentric with the card's corner.
                .padding(.trailing, power == nil ? Z.rowTextInset : (Z.rowHeight - PowerButton.size) / 2)
                .frame(maxWidth: .infinity, minHeight: Z.rowHeight, maxHeight: Z.rowHeight)
                .modifier(PosePadding(part: power == nil ? \.head : \.headButton))
                .animation(.smooth(duration: 0.3), value: power == nil)

                Spacer(minLength: 12)

                VStack(alignment: .leading, spacing: 4) {
                    ZStack(alignment: .leading) {
                        Text(np.title.isEmpty ? "Nothing playing" : np.title)
                            .font(ZFont.inter(24, .semibold))
                            .tracking(-0.4)
                            .foregroundStyle(Z.ink)
                            .lineLimit(2)
                            .minimumScaleFactor(0.8)
                            .id("title-\(np.title)")
                            .transition(.blurReplace)
                    }
                    ZStack(alignment: .leading) {
                        Text(np.title.isEmpty ? (hint.isEmpty ? " " : hint) : (np.artist.isEmpty ? " " : np.artist))
                            .font(ZFont.plain(15))
                            .foregroundStyle(Z.ink.opacity(0.8))
                            .lineLimit(1)
                            .id("artist-\(np.title.isEmpty ? hint : np.artist)")
                            .transition(.blurReplace)
                    }
                    ZStack(alignment: .leading) {
                        Text(np.album.isEmpty ? " " : np.album)
                            .font(ZFont.plain(13))
                            .foregroundStyle(Z.ink.opacity(0.6))
                            .lineLimit(1)
                            .id("album-\(np.album)")
                            .transition(.blurReplace)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .rowInset()
                .padding(.bottom, 10)

                TickRow(lit: lit)
                    .rowInset()
                HStack {
                    Text(clock(np.position))
                    Spacer()
                    Text(clock(np.duration))
                }
                .font(ZFont.small(11))
                .foregroundStyle(Z.ink.opacity(0.7))
                .contentTransition(.numericText())
                // Only the digits roll over: grouped, their places aren't part of the animation,
                // or the clock would trail behind the card once a second as it's pulled.
                .animation(.smooth(duration: 0.3), value: Int(np.position))
                .geometryGroup()
                // Nor do they roll while it's pulled: SwiftUI runs so slight an animation at 80
                // frames a second, and the whole screen slows down to that with it.
                .transaction(value: Int(np.position)) { if isMoving() { $0.disablesAnimations = true } }
                .asRow()
            }
            // One shadow for all of it: without the group every word and tick casts its own, and
            // the phone draws half as much again each frame.
            .compositingGroup()
            .shadow(color: Z.background.opacity(0.35), radius: 8)
            .modifier(PosePadding(part: \.content))
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .contentShape(.rect)
        .onTapGesture { onTap?() }
        .animation(.easeOut(duration: 0.3), value: np.title)
    }

    private var lit: Int {
        guard np.duration > 0 else { return 0 }
        return Int((np.position / np.duration * Double(TickRow.standard)).rounded())
    }

    private func clock(_ t: Double) -> String {
        let s = max(0, Int(t))
        return "\(s / 60):" + String(format: "%02d", s % 60)
    }
}

/// The shade over the art's top, behind the header.
private struct TopShade: View {
    @Environment(\.cardPose) private var poses

    var body: some View {
        LinearGradient(colors: [Z.background.opacity(0.55), Z.background.opacity(0)],
                       startPoint: .top, endPoint: .bottom)
            .frame(height: poses.now.content.top + 80)
    }
}

/// The album art, filling whatever it's given. Dims a little while paused. With no cover, a
/// plain field with the Triangulate mark, faint.
struct AlbumArt: View {
    let id: String
    var image: UIImage? = nil
    let playing: Bool
    let forward: Bool

    var body: some View {
        Color.clear
            .overlay {
                ZStack {
                    Group {
                        if let image {
                            Image(uiImage: image)
                                .resizable()
                                .scaledToFill()
                        } else {
                            ZStack {
                                Z.shell
                                TriangulateLogo()
                                    .fill(Z.ink.opacity(0.07), style: FillStyle(eoFill: true))
                                    .frame(width: 120, height: 120 / TriangulateLogo.aspect)
                            }
                        }
                    }
                        .id(id + (image == nil ? "-blank" : ""))
                        .transition(.asymmetric(insertion: .move(edge: forward ? .trailing : .leading),
                                                removal: .opacity))
                }
            }
            .clipped()
            .brightness(playing ? 0 : -0.12)
            .animation(.easeOut(duration: 0.3), value: playing)
            .accessibilityHidden(true)
    }
}

// MARK: - Input

struct InputScreen: View {
    let active: InputSource
    let available: Set<InputSource>
    /// Whose music Bluetooth brings, if the board says.
    var music: String? = nil
    let cursor: Int
    /// The wheel's part-turn, while this card is showing.
    var motion: WheelMotion? = nil
    let onTap: (Int) -> Void

    var body: some View {
        let count = InputSource.allCases.count
        let c = RowCursor(cursor: cursor, progress: motion?.progress ?? 0, rows: 0...(count - 1))
        // The rows sit as far from the card's top as from its sides, so the cursor's ends are
        // concentric with the card's corners, and the title goes underneath. Pulled down, they
        // sit as far from its bottom instead, and the title goes on top.
        PullStack {
            rows(lit: c.lit)
                .modifier(CursorLens(c, rows: count))
                .background { CursorHighlight(c, rows: count) }
                .pulled(.rows)
            Kicker(AppView.input.kicker)
                .asRow()
                .pulled(.foot)
            Kicker(AppView.input.kicker)
                .asRow()
                .pulled(.head)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private func rows(lit: @escaping (Int) -> Double) -> some View {
        VStack(spacing: 2) {
            ForEach(Array(InputSource.allCases.enumerated()), id: \.element) { index, source in
                let ok = available.contains(source)
                MenuRow(title: source.name, lit: lit(index), enabled: ok, dot: source == active) {
                    Text(!ok ? "Not connected" : source == .bluetooth ? music ?? source.detail : source.detail)
                        .contentTransition(.interpolate)
                }
                .onTapGesture { onTap(index) }
                .accessibilityElement(children: .combine)
                .accessibilityAddTraits(source == active ? [.isButton, .isSelected] : .isButton)
            }
        }
    }
}

// MARK: - EQ

struct EQScreen: View {
    let gains: [Int]
    /// The most a band goes up or down, in dB.
    let most: Int
    let band: Int
    let onBand: (Int) -> Void
    let onPreset: (EQPreset) -> Void
    var onGain: (Int, Int) -> Void = { _, _ in }
    /// Room correction: stored on the board and in use, and opening its sheet.
    var roomOn = false
    var onRoom: () -> Void = {}
    /// A control here has the finger: the cards mustn't page under it.
    var onHold: (Bool) -> Void = { _ in }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Kicker(AppView.eq.kicker)
                Spacer()
                Text(EQPreset.matching(gains)?.name.uppercased() ?? "CUSTOM")
                    .font(ZFont.small(10))
                    .tracking(0.8)
                    .foregroundStyle(Z.muted)
                    .contentTransition(.numericText())
            }
            .asRow()
            .modifier(PosePadding(part: \.head))

            HStack(spacing: 0) {
                ForEach(0..<5, id: \.self) { b in
                    EQBand(index: b, gain: gains[b], most: most, selected: b == band,
                           onSelect: { onBand(b) }, onGain: { onGain(b, $0) }, onHold: onHold)
                }
            }
            .frame(maxHeight: .infinity)
            .rowInset()
            .modifier(PosePadding(part: \.aside))
            .animation(.easeOut(duration: 0.2), value: band)

            HStack(spacing: 8) {
                PresetBar(active: EQPreset.matching(gains), onPick: onPreset)
                RoomKey(on: roomOn, action: onRoom)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }
}

/// One EQ band: its column of ticks, with its frequency and gain under it. The whole band,
/// from the card's title down to the presets and a fifth of the card wide, takes the finger:
/// tap it to choose the band, or drag up and down anywhere on it and the gain follows the
/// finger's height against the column, tick by tick.
struct EQBand: View {
    let index: Int
    let gain: Int
    let most: Int
    let selected: Bool
    let onSelect: () -> Void
    let onGain: (Int) -> Void
    /// A drag here has the finger: the cards mustn't page under it.
    let onHold: (Bool) -> Void

    @State private var column: CGRect = .zero
    /// This touch: undecided, setting the gain, or a swipe that isn't ours.
    @State private var claimed: Bool?

    private static let space = "eqBand"

    var body: some View {
        VStack(spacing: 8) {
            EQColumn(gain: gain, most: most, selected: selected)
                .onGeometryChange(for: CGRect.self) { $0.frame(in: .named(Self.space)) } action: { column = $0 }
            VStack(spacing: 2) {
                Text(EQBands.labels[index])
                    .font(ZFont.small(10))
                Text(gain > 0 ? "+\(gain)" : "\(gain)")
                    .font(ZFont.small(11, strong: selected))
                    .contentTransition(.numericText(value: Double(gain)))
            }
            .foregroundStyle(selected ? Z.ink : Z.dim)
            .scaleEffect(selected ? 1.06 : 1)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .contentShape(.rect)
        .coordinateSpace(.named(Self.space))
        .onTapGesture { onSelect() }
        .simultaneousGesture(drag)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(EQBands.labels[index]) hertz")
        .accessibilityValue("\(gain) decibels")
        .accessibilityAddTraits(selected ? [.isButton, .isSelected] : .isButton)
        .accessibilityAdjustableAction { direction in
            switch direction {
            case .increment: onGain(min(most, gain + EQBands.step))
            case .decrement: onGain(max(-most, gain - EQBands.step))
            @unknown default: break
            }
        }
    }

    private var drag: some Gesture {
        DragGesture(minimumDistance: 0, coordinateSpace: .named(Self.space))
            .onChanged { g in
                if claimed == nil {
                    let dx = g.translation.width, dy = g.translation.height
                    guard hypot(dx, dy) > 6 else { return }
                    let vertical = abs(dy) > abs(dx)
                    claimed = vertical
                    if vertical { onHold(true) }
                }
                guard claimed == true, column.height > 0 else { return }
                // Above or below the column holds at its top or bottom tick.
                let half = most / EQBands.step, rows = CGFloat(2 * half)
                let row = min(rows, max(0, ((g.location.y - column.minY) / column.height * rows).rounded()))
                onGain((half - Int(row)) * EQBands.step)
            }
            .onEnded { _ in
                if claimed == true { onHold(false) }
                claimed = nil
            }
    }
}

/// A tick for every 2 dB up and down, with 0 dB in the middle. Stretches with the card, so a
/// tall one (pulled down, or the iPhone Duo's) isn't left empty.
struct EQColumn: View {
    let gain: Int
    let most: Int
    let selected: Bool

    var body: some View {
        let half = most / EQBands.step
        let level = Int((Double(gain) / Double(EQBands.step)).rounded())
        VStack(spacing: 0) {
            ForEach(0...2 * half, id: \.self) { row in
                let r = half - row
                let on = r == 0 || (level > 0 && r > 0 && r <= level) || (level < 0 && r < 0 && r >= level)
                Capsule()
                    .fill(on ? (selected ? Z.tickActive : Z.muted) : Z.tickIdle.opacity(0.28))
                    // Wider, not taller, when it's chosen: its ticks stay level with the others.
                    .frame(width: (on ? 22 : 18) + (selected ? 3 : 0), height: 2)
                    .animation(.easeOut(duration: 0.16).delay(Double(abs(r)) * 0.06 / Double(half)), value: level)
                if row < 2 * half { Spacer(minLength: 2) }
            }
        }
        .frame(maxHeight: 340)
        .animation(.easeOut(duration: 0.2), value: selected)
    }
}

/// The presets, across the card's foot. A row tall, so its ends are concentric with the card's
/// bottom corners; the white pick is inset the same on every side, so it's concentric too.
/// Beside the presets: room correction, which sits underneath them. Its dot is lit while a
/// correction is in use. A row tall at the card's foot, so it's concentric with the corner.
struct RoomKey: View {
    let on: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 8) {
                StatusDot(on: on)
                Text("Room")
                    .font(ZFont.small(11, strong: on))
                    .foregroundStyle(on ? Z.ink : Z.secondary)
            }
            .padding(.horizontal, Z.rowTextInset)
            .frame(maxHeight: .infinity)
            .contentShape(.capsule)
        }
        .buttonStyle(PressScaleStyle(scale: 0.94))
        .frame(height: Z.rowHeight)
        .background(Capsule().fill(Z.ink.opacity(0.06)))
        .overlay(Capsule().strokeBorder(Z.ink.opacity(0.12), lineWidth: 1))
        .accessibilityLabel("Room correction")
        .accessibilityValue(on ? "On" : "Off")
    }
}

struct PresetBar: View {
    let active: EQPreset?
    let onPick: (EQPreset) -> Void

    @Namespace private var ns

    var body: some View {
        HStack(spacing: 0) {
            ForEach(EQPreset.allCases) { preset in
                let on = preset == active
                Button { onPick(preset) } label: {
                    Text(preset.name)
                        .font(ZFont.small(11, strong: on))
                        .foregroundStyle(on ? Z.page : Z.secondary)
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                        .background {
                            if on {
                                Capsule().fill(Z.ink).matchedGeometryEffect(id: "preset", in: ns)
                            }
                        }
                        .contentShape(.capsule)
                }
                .buttonStyle(PressScaleStyle(scale: 0.94))
                .accessibilityAddTraits(on ? .isSelected : [])
            }
        }
        .padding(Self.inset)
        .frame(height: Z.rowHeight)
        .background(Capsule().fill(Z.ink.opacity(0.06)))
        .overlay(Capsule().strokeBorder(Z.ink.opacity(0.12), lineWidth: 1))
        .animation(.easeOut(duration: 0.22), value: active)
    }

    private static let inset: CGFloat = 4
}

// MARK: - Mode

struct ModeScreen: View {
    let state: BoardState
    /// The power draw, as it streams in. Only the meter's own readout reads it.
    let live: LiveReading
    /// The board link: "Demo board", "Connecting…", or the board's name.
    let link: String
    /// The row the cursor is on: the app's own (`modeRows`), then the board's custom controls.
    let cursor: Int
    /// The wheel is setting the slider under the cursor (the crossover, the bass, the LEDs, the chimes, or a
    /// custom slider).
    let editing: Bool
    /// The wheel's part-turn, while this card is showing.
    var motion: WheelMotion? = nil
    /// The expanded mode: sliders are set by dragging along their row.
    var direct = false
    /// A custom button just pressed, by `id`: its row says so for a moment.
    var pressed: String? = nil
    /// The cards are being swiped or pulled, or a slider dragged: the list holds still.
    var scrollLocked = false
    let onTap: (Int) -> Void
    /// A slider dragged to a level: its row, and the level.
    var onLevel: (Int, Int) -> Void = { _, _ in }
    var onHold: (Bool) -> Void = { _ in }

    /// The first custom control's row. Rows before it are the app's own.
    private var firstCustom: Int { state.modeRows.count }

    @State private var dragFrom: Int?
    @State private var dragClaimed: Bool?
    /// Whether the list has rows out of sight above and below, for the fades at its edges.
    @State private var edges = ScrollEdges()

    private struct ScrollEdges: Equatable {
        var above = false
        var below = false
    }

    var body: some View {
        // The app's own rows (`modeRows`) take the cursor, then any custom controls, under a
        // separator a row tall. The rows sit as far from the card's top as from its sides, so
        // the cursor is concentric with the card's corners. Pulled down, they sit as far from
        // its bottom instead, and the meter goes on top. The meter's title is set like a row,
        // so it keeps the rows' rhythm with no gap at all: where the card is short, that's what
        // lets everything fit inside it. Rows that don't fit scroll, and follow the cursor.
        let custom = state.custom
        let last = firstCustom - 1 + custom.count
        let wheel = RowCursor(cursor: cursor, progress: motion?.progress ?? 0, rows: 0...last)
        let c = custom.isEmpty ? wheel : wheel.skippingGap(after: firstCustom - 1)
        let slots = custom.isEmpty ? firstCustom : firstCustom + 1 + custom.count
        PullStack {
            ScrollViewReader { list in
                ScrollView(.vertical) {
                    rows(lit: c.lit)
                        .modifier(CursorLens(c, rows: slots))
                        .background { CursorHighlight(c, rows: slots) }
                        .padding(.top, Self.slackTop)
                        .padding(.bottom, Self.slackBottom)
                }
                .scrollIndicators(.hidden)
                .scrollBounceBehavior(.basedOnSize)
                .scrollDisabled(scrollLocked)
                .onScrollGeometryChange(for: ScrollEdges.self) { g in
                    let top = g.contentOffset.y + g.contentInsets.top
                    return ScrollEdges(above: top > 1,
                                       below: top + g.containerSize.height < g.contentSize.height - 1)
                } action: { _, now in
                    edges = now
                }
                // More rows than fit: the list fades out at the edge they're past.
                .mask {
                    VStack(spacing: 0) {
                        LinearGradient(colors: [.black.opacity(edges.above ? 0 : 1), .black],
                                       startPoint: .top, endPoint: .bottom)
                            .frame(height: Self.slackTop * 2)
                        Rectangle()
                        LinearGradient(colors: [.black, .black.opacity(edges.below ? 0 : 1)],
                                       startPoint: .top, endPoint: .bottom)
                            .frame(height: Self.slackBottom)
                    }
                    .animation(.easeOut(duration: 0.2), value: edges)
                }
                // A little room past the first and last rows, inside the scroll's clip, for the
                // cursor's give at either end and for the fades. The rows themselves stay where
                // they were. Below, it reaches into the empty top of the meter's title row.
                .padding(.top, -Self.slackTop)
                .padding(.bottom, -Self.slackBottom)
                .frame(maxHeight: Self.height(slots: slots))
                .onAppear { list.scrollTo(slot(min(last, cursor + 1)), anchor: nil) }
                .onChange(of: cursor) { old, new in
                    // Keep the cursor's row in view, and the next one the way it's going.
                    let ahead = min(last, max(0, new + (new > old ? 1 : -1)))
                    withAnimation(.easeOut(duration: 0.22)) { list.scrollTo(slot(ahead), anchor: nil) }
                }
                .modifier(OnLeavingRest {
                    // The list gets shorter or taller with the pull: once it settles, the cursor's
                    // row is in view.
                    withAnimation(.easeOut(duration: 0.22)) { list.scrollTo(slot(cursor), anchor: nil) }
                })
            }
            .pulled(.rows)
            meter
                .pulled(.foot)
            meter
                .pulled(.head)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .animation(.easeOut(duration: 0.22), value: editing)
        .animation(.easeOut(duration: 0.22), value: direct)
        .animation(.easeOut(duration: 0.22), value: state.channel)
        .animation(.easeOut(duration: 0.22), value: state.speaker)
        .animation(.easeOut(duration: 0.22), value: state.levelsClamped)
        .animation(.snappy(duration: 0.24), value: state.karaoke)
        .animation(.snappy(duration: 0.24), value: state.isOn)
        .animation(.easeOut(duration: 0.2), value: pressed)
    }

    /// Where row `row` sits in the list: the custom rows come after the separator.
    private func slot(_ row: Int) -> Int { row < firstCustom ? row : row + 1 }

    /// The list's height for `slots` rows, the separator counted as one.
    private static func height(slots: Int) -> CGFloat {
        CGFloat(slots) * Z.rowHeight + CGFloat(max(0, slots - 1)) * 2
    }

    private static let slackTop: CGFloat = 6
    private static let slackBottom: CGFloat = 14

    /// The title, then the power meter: where the power comes from, and how much is drawn.
    private var meter: some View {
        VStack(alignment: .leading, spacing: 10) {
            Kicker(AppView.mode.kicker)
                .asRow()

            PowerReadout(source: state.power, most: state.mostAmps, live: live)
                .accessibilityElement(children: .combine)
                .accessibilityHint("The source is set by the Battery/USB switch on the board")
        }
    }

    /// Sideways along a slider's row: one `step` for every 10 points, from where it was.
    private func levelDrag(row: Int, level: Int, step: Int = 5, in range: ClosedRange<Int> = 0...100) -> some Gesture {
        DragGesture(minimumDistance: 0)
            .onChanged { g in
                if dragClaimed == nil {
                    let dx = g.translation.width, dy = g.translation.height
                    guard hypot(dx, dy) > 4 else { return }
                    let sideways = abs(dx) > abs(dy)
                    dragClaimed = sideways
                    if sideways {
                        dragFrom = level
                        onHold(true)
                    }
                }
                guard dragClaimed == true, let from = dragFrom else { return }
                let steps = Int((g.translation.width / 10).rounded())
                onLevel(row, min(range.upperBound, max(range.lowerBound, (from / step + steps) * step)))
            }
            .onEnded { _ in
                if dragClaimed == true { onHold(false) }
                dragClaimed = nil
                dragFrom = nil
            }
    }

    private func rows(lit: @escaping (Int) -> Double) -> some View {
        VStack(spacing: 2) {
            ForEach(Array(state.modeRows.enumerated()), id: \.element) { row, kind in
                own(kind, row: row, lit: lit(row))
                    .id(slot(row))
            }

            if !state.custom.isEmpty {
                separator
                    .id(firstCustom)
                ForEach(Array(state.custom.enumerated()), id: \.element.id) { k, control in
                    let row = firstCustom + k
                    customRow(control, row: row, lit: lit(slot(row)))
                        .id(slot(row))
                }
            }
        }
    }

    /// One of the app's own rows.
    @ViewBuilder
    private func own(_ kind: ModeRow, row: Int, lit: Double) -> some View {
        switch kind {
        case .output:
            MenuRow(title: "Output", lit: lit) {
                HStack(spacing: 8) {
                    Text(state.channel.detail)
                    Text(state.channel.name)
                        .id(state.channel)
                        .transition(.push(from: .bottom))
                }
                .clipped()
            }
            .onTapGesture { onTap(row) }

        case .speaker:
            let speaker = state.speaker ?? .a
            MenuRow(title: "Plays on", lit: lit) {
                HStack(spacing: 8) {
                    Text("\(speaker.other.name) off")
                    Text(speaker.name)
                        .id(speaker)
                        .transition(.push(from: .bottom))
                }
                .clipped()
            }
            .onTapGesture { onTap(row) }

        case .crossover:
            let hz = state.crossover ?? Crossover.range.lowerBound
            let span = Double(Crossover.range.upperBound - Crossover.range.lowerBound)
            MenuRow(title: "Crossover", lit: lit) {
                sliderValue(Int((Double(hz - Crossover.range.lowerBound) / span * 100).rounded()),
                            text: Crossover.text(hz), open: (editing && cursor == row) || direct, lit: lit)
            }
            .onTapGesture { onTap(row) }
            .simultaneousGesture(levelDrag(row: row, level: hz, step: 200, in: Crossover.range),
                                 including: direct ? .all : .subviews)

        case .level(let speaker):
            let db = state.level(of: speaker)
            MenuRow(title: "\(speaker.name) level", lit: lit) {
                HStack(spacing: 8) {
                    if state.levelsClamped, db < 0 { Text("Clamped") }
                    sliderValue(DriverLevel.percent(db), text: DriverLevel.text(db),
                                open: (editing && cursor == row) || direct, lit: lit)
                }
            }
            .onTapGesture { onTap(row) }
            .simultaneousGesture(levelDrag(row: row, level: db, step: 1, in: DriverLevel.range),
                                 including: direct ? .all : .subviews)

        case .karaoke:
            MenuRow(title: "Karaoke", lit: lit) {
                HStack(spacing: 8) {
                    Text(state.karaoke ? "On" : "Off")
                        .contentTransition(.interpolate)
                    MiniSwitch(on: state.karaoke, lit: lit)
                }
            }
            .onTapGesture { onTap(row) }
            .accessibilityAddTraits(.isToggle)

        case .lowBass:
            let level = state.lowBass ?? 0
            MenuRow(title: "Low-volume bass", lit: lit) {
                sliderValue(level, text: level == 0 ? "Off" : nil, open: (editing && cursor == row) || direct, lit: lit)
            }
            .onTapGesture { onTap(row) }
            .simultaneousGesture(levelDrag(row: row, level: level), including: direct ? .all : .subviews)

        case .leds:
            MenuRow(title: "LEDs", lit: lit) {
                sliderValue(state.led, open: (editing && cursor == row) || direct, lit: lit)
            }
            .onTapGesture { onTap(row) }
            .simultaneousGesture(levelDrag(row: row, level: state.led), including: direct ? .all : .subviews)

        case .chimes:
            let level = state.chime ?? 0
            MenuRow(title: "Chimes", lit: lit) {
                sliderValue(level, text: level == 0 ? "Off" : nil, open: (editing && cursor == row) || direct, lit: lit)
            }
            .onTapGesture { onTap(row) }
            .simultaneousGesture(levelDrag(row: row, level: level), including: direct ? .all : .subviews)

        case .power:
            MenuRow(title: "Power", lit: lit) {
                HStack(spacing: 8) {
                    Text(state.isOn ? "On" : "Off")
                        .contentTransition(.interpolate)
                    MiniSwitch(on: state.isOn, lit: lit)
                }
            }
            .onTapGesture { onTap(row) }
            .accessibilityAddTraits(.isToggle)

        case .board:
            MenuRow(title: "Board", lit: lit) {
                HStack(spacing: 6) {
                    Text(link)
                        .contentTransition(.interpolate)
                    Image(systemName: "chevron.right")
                        .font(.system(size: 10, weight: .semibold))
                }
                .animation(.smooth(duration: 0.3), value: link)
            }
            .onTapGesture { onTap(row) }

        case .guide:
            MenuRow(title: "Setup guide", lit: lit) {
                Image(systemName: "chevron.right")
                    .font(.system(size: 10, weight: .semibold))
            }
            .onTapGesture { onTap(row) }
        }
    }

    /// Between the app's own rows and the board's: a row tall, so the rows keep their rhythm.
    private var separator: some View {
        HStack(spacing: 10) {
            Kicker("Custom elements")
            Rectangle()
                .fill(Z.ink.opacity(0.12))
                .frame(height: 1)
        }
        .padding(.horizontal, Z.rowTextInset)
        .frame(height: Z.rowHeight)
        .accessibilityAddTraits(.isHeader)
    }

    /// A control the board's firmware asked for, set like the app's own rows: a button reads
    /// "Press" (and "Sent" once pressed), a toggle like Karaoke, a slider like the LEDs.
    @ViewBuilder
    private func customRow(_ control: CustomControl, row: Int, lit: Double) -> some View {
        switch control.kind {
        case .button:
            MenuRow(title: control.name, lit: lit) {
                Text(pressed == control.id ? "Sent" : "Press")
                    .contentTransition(.interpolate)
            }
            .onTapGesture { onTap(row) }
            .accessibilityAddTraits(.isButton)
        case .toggle:
            MenuRow(title: control.name, lit: lit) {
                HStack(spacing: 8) {
                    Text(control.isOn ? "On" : "Off")
                        .contentTransition(.interpolate)
                    MiniSwitch(on: control.isOn, lit: lit)
                }
            }
            .onTapGesture { onTap(row) }
            .accessibilityAddTraits(.isToggle)
        case .slider:
            MenuRow(title: control.name, lit: lit) {
                sliderValue(control.level, open: (editing && cursor == row) || direct, lit: lit)
            }
            .onTapGesture { onTap(row) }
            .simultaneousGesture(levelDrag(row: row, level: control.level), including: direct ? .all : .subviews)
        }
    }

    /// A slider's trailing side: its level, with its scale beside it while it's being set.
    private func sliderValue(_ level: Int, text: String? = nil, open: Bool, lit: Double) -> some View {
        HStack(spacing: 8) {
            if open {
                TickRow(total: 20, lit: Int((Double(level) / 5).rounded()), cascade: open, onCursor: lit)
                    .frame(width: 84)
                    .transition(.scale(scale: 0.6, anchor: .trailing).combined(with: .opacity))
            }
            Text(text ?? "\(level)%")
                .contentTransition(.numericText(value: Double(level)))
        }
    }
}

/// The Mode card's power meter: ticks for the current, with one held at its peak, then the figures.
/// Its own view, reading the live figures itself, so a new reading redraws only this.
private struct PowerReadout: View {
    let source: PowerSource
    /// The most the board may draw, where the ticks end. Nil from firmware that doesn't say.
    let most: Double?
    let live: LiveReading

    var body: some View {
        let full = most ?? 5
        VStack(spacing: 0) {
            TickRow(lit: tick(live.amps / full), animated: false, mark: live.peak.map { max(1, tick($0 / full)) - 1 })
                .rowInset()
            VStack(spacing: 5) {
                HStack {
                    Text(String(format: "%.2f A", live.amps) + (live.peak == nil ? "" : " average"))
                    Spacer(minLength: 8)
                    if let peak = live.peak { Text(String(format: "%.2f A peak in 10 s", peak)) }
                }
                .foregroundStyle(Z.ink)
                HStack {
                    Text(source.name + String(format: " · %.1f V", live.volts))
                    Spacer(minLength: 8)
                    Text(String(format: "%.1f W", live.watts) + (most.map { String(format: " · limit %.1f A", $0) } ?? ""))
                }
                .foregroundStyle(Z.muted)
            }
            .lineLimit(1)
            .minimumScaleFactor(0.8)
            .font(ZFont.small(11))
            .monospacedDigit()
            // A live reading, a few times a second: the figures change in place. Rolling
            // them would keep the card animating, and the phone working, the whole time.
            .transaction { $0.animation = nil }
            .asRow()
        }
    }

    private func tick(_ share: Double) -> Int { Int((min(1, max(0, share)) * Double(TickRow.standard)).rounded()) }
}
