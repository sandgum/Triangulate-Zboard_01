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
    /// How far in the words sit from the card's edges.
    var insets = Self.cardInsets
    /// Further in, for the top line alone: clear of what the system shows over the card's side
    /// (the iPhone Duo's camera and status bar).
    var headerInsets = EdgeInsets()
    /// In the expanded mode, a tap on the art plays or pauses.
    var onTap: (() -> Void)? = nil

    static let cardInsets = EdgeInsets(top: Z.cardInset, leading: Z.cardInset,
                                       bottom: Z.cardInset, trailing: Z.cardInset)

    var body: some View {
        // The art fills the whole card. Everything else sits on it, over shaded edges.
        ZStack {
            AlbumArt(id: np.title + "\u{1F}" + np.album, image: artwork, playing: np.isPlaying, forward: trackForward)

            VStack(spacing: 0) {
                LinearGradient(colors: [Z.background.opacity(0.55), Z.background.opacity(0)],
                               startPoint: .top, endPoint: .bottom)
                    .frame(height: insets.top + 80)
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
                        .font(ZFont.mono(10))
                        .tracking(0.8)
                        .foregroundStyle(Z.ink.opacity(0.75))
                        .lineLimit(1)
                        .contentTransition(.interpolate)
                        .animation(.smooth(duration: 0.3), value: status)
                }
                .asRow()
                .padding(headerInsets)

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
                            .font(ZFont.inter(15))
                            .foregroundStyle(Z.ink.opacity(0.8))
                            .lineLimit(1)
                            .id("artist-\(np.title.isEmpty ? hint : np.artist)")
                            .transition(.blurReplace)
                    }
                    ZStack(alignment: .leading) {
                        Text(np.album.isEmpty ? " " : np.album)
                            .font(ZFont.inter(13))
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
                .font(ZFont.mono(11))
                .foregroundStyle(Z.ink.opacity(0.7))
                .contentTransition(.numericText())
                .asRow()
            }
            .shadow(color: Z.background.opacity(0.35), radius: 8)
            .padding(insets)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .contentShape(.rect)
        .onTapGesture { onTap?() }
        .animation(.easeOut(duration: 0.3), value: np.title)
        .animation(.smooth(duration: 0.3), value: Int(np.position))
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
    let cursor: Int
    /// The wheel's part-turn, while this card is showing.
    var motion: WheelMotion? = nil
    /// How far the card is pulled down, 0…1: the rows go from its top to its bottom, nearer
    /// the thumb, as the finger pulls.
    var lift: CGFloat = 0
    let onTap: (Int) -> Void

    var body: some View {
        let count = InputSource.allCases.count
        let c = RowCursor(cursor: cursor, progress: motion?.progress ?? 0, rows: 0...(count - 1))
        // The rows sit as far from the card's top as from its sides, so the cursor's ends are
        // concentric with the card's corners, and the title goes underneath. Pulled down, they
        // sit as far from its bottom instead, and the title goes on top.
        PullStack(lift: lift) {
            rows(lit: c.lit)
                .modifier(CursorLens(c, rows: count))
                .background { CursorHighlight(c, rows: count) }
                .pulled(.rows, lift: lift)
            Kicker(AppView.input.kicker)
                .asRow()
                .pulled(.foot, lift: lift)
            Kicker(AppView.input.kicker)
                .asRow()
                .pulled(.head, lift: lift)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private func rows(lit: @escaping (Int) -> Double) -> some View {
        VStack(spacing: 2) {
            ForEach(Array(InputSource.allCases.enumerated()), id: \.element) { index, source in
                let ok = available.contains(source)
                MenuRow(title: source.name, lit: lit(index), enabled: ok, dot: source == active) {
                    Text(ok ? source.detail : "Not connected")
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
                    .font(ZFont.mono(10))
                    .tracking(0.8)
                    .foregroundStyle(Z.muted)
                    .contentTransition(.numericText())
            }
            .asRow()

            HStack(spacing: 0) {
                ForEach(0..<5, id: \.self) { b in
                    EQBand(index: b, gain: gains[b], selected: b == band,
                           onSelect: { onBand(b) }, onGain: { onGain(b, $0) }, onHold: onHold)
                }
            }
            .frame(maxHeight: .infinity)
            .rowInset()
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
            EQColumn(gain: gain, selected: selected)
                .onGeometryChange(for: CGRect.self) { $0.frame(in: .named(Self.space)) } action: { column = $0 }
            VStack(spacing: 2) {
                Text(EQBands.labels[index])
                    .font(ZFont.mono(10))
                Text(gain > 0 ? "+\(gain)" : "\(gain)")
                    .font(ZFont.mono(11, selected ? .medium : .regular))
                    .contentTransition(.numericText(value: Double(gain)))
            }
            .foregroundStyle(selected ? Z.ink : Z.dim)
        }
        .scaleEffect(selected ? 1.04 : 1)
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
            case .increment: onGain(min(EQBands.range.upperBound, gain + 2))
            case .decrement: onGain(max(EQBands.range.lowerBound, gain - 2))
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
                let row = min(12, max(0, ((g.location.y - column.minY) / column.height * 12).rounded()))
                onGain((6 - Int(row)) * 2)
            }
            .onEnded { _ in
                if claimed == true { onHold(false) }
                claimed = nil
            }
    }
}

/// Thirteen ticks: 0 dB in the middle, 2 dB per tick up and down. Stretches to fit.
struct EQColumn: View {
    let gain: Int
    let selected: Bool

    var body: some View {
        let level = Int((Double(gain) / 2).rounded())
        VStack(spacing: 0) {
            ForEach(0..<13, id: \.self) { row in
                let r = 6 - row
                let on = r == 0 || (level > 0 && r > 0 && r <= level) || (level < 0 && r < 0 && r >= level)
                Capsule()
                    .fill(on ? (selected ? Z.tickActive : Z.muted) : Z.tickIdle.opacity(0.28))
                    .frame(width: on ? 22 : 18, height: 2)
                    .animation(.easeOut(duration: 0.16).delay(Double(abs(r)) * 0.01), value: level)
                if row < 12 { Spacer(minLength: 4) }
            }
        }
        .frame(maxHeight: 170)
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
                    .font(ZFont.mono(11, on ? .medium : .regular))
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
                        .font(ZFont.mono(11, on ? .medium : .regular))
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
    /// The row the cursor is on: the four of the app's own, then the board's custom controls.
    let cursor: Int
    /// The wheel is setting the slider under the cursor (the LEDs, or a custom slider).
    let editing: Bool
    /// The wheel's part-turn, while this card is showing.
    var motion: WheelMotion? = nil
    /// The expanded mode: sliders are set by dragging along their row.
    var direct = false
    /// How far the card is pulled down, 0…1: the rows go from its top to its bottom, nearer
    /// the thumb, as the finger pulls.
    var lift: CGFloat = 0
    /// A custom button just pressed, by `id`: its row says so for a moment.
    var pressed: String? = nil
    /// The cards are being swiped or pulled, or a slider dragged: the list holds still.
    var scrollLocked = false
    let onTap: (Int) -> Void
    /// A slider dragged to a level: its row, and the level.
    var onLevel: (Int, Int) -> Void = { _, _ in }
    var onHold: (Bool) -> Void = { _ in }

    /// The first custom control's row. Rows before it are the app's own.
    static let firstCustom = 4

    @State private var dragFrom: Int?
    @State private var dragClaimed: Bool?
    /// Whether the list has rows out of sight above and below, for the fades at its edges.
    @State private var edges = ScrollEdges()

    private struct ScrollEdges: Equatable {
        var above = false
        var below = false
    }

    var body: some View {
        // Output, Karaoke, LEDs and Board take the cursor, then any custom controls, under a
        // separator a row tall. The rows sit as far from the card's top as from its sides, so
        // the cursor is concentric with the card's corners. Pulled down, they sit as far from
        // its bottom instead, and the meter goes on top. The meter's title is set like a row,
        // so it keeps the rows' rhythm with no gap at all: where the card is short, that's what
        // lets everything fit inside it. Rows that don't fit scroll, and follow the cursor.
        let custom = state.custom
        let last = Self.firstCustom - 1 + custom.count
        let wheel = RowCursor(cursor: cursor, progress: motion?.progress ?? 0, rows: 0...last)
        let c = custom.isEmpty ? wheel : wheel.skippingGap(after: Self.firstCustom - 1)
        let slots = custom.isEmpty ? Self.firstCustom : Self.firstCustom + 1 + custom.count
        PullStack(lift: lift) {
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
                .onAppear { list.scrollTo(Self.slot(min(last, cursor + 1)), anchor: nil) }
                .onChange(of: cursor) { old, new in
                    // Keep the cursor's row in view, and the next one the way it's going.
                    let ahead = min(last, max(0, new + (new > old ? 1 : -1)))
                    withAnimation(.easeOut(duration: 0.22)) { list.scrollTo(Self.slot(ahead), anchor: nil) }
                }
                .onChange(of: lift == 0) {
                    // The list gets shorter or taller with the pull: once it settles, the cursor's
                    // row is in view.
                    withAnimation(.easeOut(duration: 0.22)) { list.scrollTo(Self.slot(cursor), anchor: nil) }
                }
            }
            .pulled(.rows, lift: lift)
            meter
                .pulled(.foot, lift: lift)
            meter
                .pulled(.head, lift: lift)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .animation(.easeOut(duration: 0.22), value: editing)
        .animation(.easeOut(duration: 0.22), value: direct)
        .animation(.easeOut(duration: 0.22), value: state.channel)
        .animation(.snappy(duration: 0.24), value: state.karaoke)
        .animation(.easeOut(duration: 0.2), value: pressed)
    }

    /// Where row `row` sits in the list: the custom rows come after the separator.
    private static func slot(_ row: Int) -> Int { row < firstCustom ? row : row + 1 }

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

            PowerReadout(source: state.power, live: live)
                .accessibilityElement(children: .combine)
                .accessibilityHint("The source is set by the Battery/USB switch on the board")
        }
    }

    /// Sideways along a slider's row: 5% for every 10 points, from where it was.
    private func levelDrag(row: Int, level: Int) -> some Gesture {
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
                onLevel(row, min(100, max(0, (from / 5 + steps) * 5)))
            }
            .onEnded { _ in
                if dragClaimed == true { onHold(false) }
                dragClaimed = nil
                dragFrom = nil
            }
    }

    private func rows(lit: @escaping (Int) -> Double) -> some View {
        VStack(spacing: 2) {
            MenuRow(title: "Output", lit: lit(0)) {
                HStack(spacing: 8) {
                    Text(state.channel.detail)
                    Text(state.channel.name)
                        .id(state.channel)
                        .transition(.push(from: .bottom))
                }
                .clipped()
            }
            .onTapGesture { onTap(0) }
            .id(Self.slot(0))

            MenuRow(title: "Karaoke", lit: lit(1)) {
                HStack(spacing: 8) {
                    Text(state.karaoke ? "On" : "Off")
                        .contentTransition(.interpolate)
                    MiniSwitch(on: state.karaoke, lit: lit(1))
                }
            }
            .onTapGesture { onTap(1) }
            .accessibilityAddTraits(.isToggle)
            .id(Self.slot(1))

            MenuRow(title: "LEDs", lit: lit(2)) {
                sliderValue(state.led, open: (editing && cursor == 2) || direct, lit: lit(2))
            }
            .onTapGesture { onTap(2) }
            .simultaneousGesture(levelDrag(row: 2, level: state.led), including: direct ? .all : .subviews)
            .id(Self.slot(2))

            MenuRow(title: "Board", lit: lit(3)) {
                HStack(spacing: 6) {
                    Text(link)
                        .contentTransition(.interpolate)
                    Image(systemName: "chevron.right")
                        .font(.system(size: 10, weight: .semibold))
                }
                .animation(.smooth(duration: 0.3), value: link)
            }
            .onTapGesture { onTap(3) }
            .id(Self.slot(3))

            if !state.custom.isEmpty {
                separator
                    .id(Self.firstCustom)
                ForEach(Array(state.custom.enumerated()), id: \.element.id) { k, control in
                    let row = Self.firstCustom + k
                    customRow(control, row: row, lit: lit(Self.slot(row)))
                        .id(Self.slot(row))
                }
            }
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
    private func sliderValue(_ level: Int, open: Bool, lit: Double) -> some View {
        HStack(spacing: 8) {
            if open {
                TickRow(total: 20, lit: Int((Double(level) / 5).rounded()), cascade: open, onCursor: lit)
                    .frame(width: 84)
                    .transition(.scale(scale: 0.6, anchor: .trailing).combined(with: .opacity))
            }
            Text("\(level)%")
                .contentTransition(.numericText(value: Double(level)))
        }
    }
}

/// The Mode card's power meter: ticks for the watts, then the source and the figures. Its own
/// view, reading the live figures itself, so a new reading redraws only this.
private struct PowerReadout: View {
    let source: PowerSource
    let live: LiveReading

    var body: some View {
        VStack(spacing: 0) {
            TickRow(lit: Int((min(1, live.watts / 100) * 45).rounded()), animated: false)
                .rowInset()
            HStack {
                Text(source.name + String(format: " · %.2f V · %.2f A", live.volts, live.amps))
                Spacer(minLength: 8)
                Text(String(format: "%.1f W", live.watts))
            }
            .lineLimit(1)
            .font(ZFont.mono(11))
            .foregroundStyle(Z.dim)
            // A live reading, a few times a second: the figures change in place. Rolling
            // them would keep the card animating, and the phone working, the whole time.
            .transaction { $0.animation = nil }
            .asRow()
        }
    }
}
