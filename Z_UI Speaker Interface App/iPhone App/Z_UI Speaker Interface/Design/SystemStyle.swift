//
//  SystemStyle.swift
//  Z_UI Speaker Interface
//
//  Whether the phone itself is set to light or dark. The app always draws dark
//  (preferredColorScheme(.dark)), so SwiftUI's colorScheme can't tell; the screen still can.
//

import SwiftUI
import UIKit

/// Calls `onChange(true)` when the phone is in light mode, `false` in dark, once at the start
/// and again whenever it changes.
struct SystemStyleReader: UIViewRepresentable {
    let onChange: (Bool) -> Void

    func makeUIView(context: Context) -> Probe { Probe() }

    func updateUIView(_ probe: Probe, context: Context) {
        probe.onChange = onChange
        probe.report()
    }

    final class Probe: UIView {
        var onChange: ((Bool) -> Void)?
        private var last: Bool?
        private var registration: (any UITraitChangeRegistration)?

        override init(frame: CGRect) {
            super.init(frame: frame)
            isUserInteractionEnabled = false
            // Switching appearance from Control Center or Settings takes the app out of the
            // foreground and back, so look again then too.
            NotificationCenter.default.addObserver(self, selector: #selector(becameActive),
                                                   name: UIApplication.didBecomeActiveNotification, object: nil)
        }

        required init?(coder: NSCoder) { fatalError("init(coder:) is not used") }

        override func didMoveToWindow() {
            super.didMoveToWindow()
            registration = window?.windowScene?.registerForTraitChanges([UITraitUserInterfaceStyle.self]) {
                [weak self] (_: UIWindowScene, _: UITraitCollection) in
                self?.report()
            }
            report()
        }

        @objc private func becameActive() { report() }

        func report() {
            // The screen's traits are the phone's own, untouched by the app's dark override.
            guard let screen = window?.windowScene?.screen else { return }
            let light = screen.traitCollection.userInterfaceStyle == .light
            guard light != last else { return }
            last = light
            DispatchQueue.main.async { [weak self] in self?.onChange?(light) }
        }
    }
}
