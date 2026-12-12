//
//  DisplayCorners.swift
//  Z_UI Speaker Interface
//
//  The display's own corner radii, so shapes at the screen's edge can sit concentric with it.
//

import SwiftUI
import UIKit

/// The display's four corner radii, as the screen is turned now (left and right are the
/// screen's, not reading direction's). Zero for square corners.
struct DisplayCorners: Equatable {
    var topLeft: CGFloat = 0
    var topRight: CGFloat = 0
    var bottomLeft: CGFloat = 0
    var bottomRight: CGFloat = 0

    var isSquare: Bool { max(topLeft, topRight, bottomLeft, bottomRight) == 0 }
}

/// Reads the display's corner radii from UIKit and calls `onChange` with them, at the start and
/// whenever they change (turning the phone, or unfolding one).
///
/// No API names the display's radius, but UIKit will round a view's corners concentric with
/// its container's. A view filling the window is in from the display's edges by nothing, so
/// its concentric corners are exactly the display's: that view is placed in the window, out of
/// sight, and its corners are read back.
struct DisplayCornerReader: UIViewRepresentable {
    let onChange: (DisplayCorners) -> Void

    func makeUIView(context: Context) -> Anchor { Anchor() }

    func updateUIView(_ anchor: Anchor, context: Context) {
        anchor.onChange = onChange
    }

    final class Anchor: UIView {
        var onChange: ((DisplayCorners) -> Void)?
        private var probe: Probe?

        override init(frame: CGRect) {
            super.init(frame: frame)
            isUserInteractionEnabled = false
        }

        required init?(coder: NSCoder) { fatalError("init(coder:) is not used") }

        override func didMoveToWindow() {
            super.didMoveToWindow()
            probe?.removeFromSuperview()
            probe = nil
            guard let window else { return }
            let p = Probe(frame: window.bounds)
            p.autoresizingMask = [.flexibleWidth, .flexibleHeight]
            p.isUserInteractionEnabled = false
            p.backgroundColor = .clear
            p.cornerConfiguration = .corners(radius: .containerConcentric())
            p.onChange = { [weak self] corners in self?.onChange?(corners) }
            window.insertSubview(p, at: 0)
            probe = p
        }
    }

    /// Reads its corners on every layout: UIKit lays it out again if they change.
    final class Probe: UIView {
        var onChange: ((DisplayCorners) -> Void)?
        private var last: DisplayCorners?

        override func layoutSubviews() {
            super.layoutSubviews()
            let corners = DisplayCorners(topLeft: effectiveRadius(corner: .topLeft),
                                         topRight: effectiveRadius(corner: .topRight),
                                         bottomLeft: effectiveRadius(corner: .bottomLeft),
                                         bottomRight: effectiveRadius(corner: .bottomRight))
            guard corners != last else { return }
            last = corners
            DispatchQueue.main.async { [weak self] in self?.onChange?(corners) }
        }
    }
}
