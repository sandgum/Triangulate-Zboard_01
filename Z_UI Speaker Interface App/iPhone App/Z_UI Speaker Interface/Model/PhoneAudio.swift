//
//  PhoneAudio.swift
//  Z_UI Speaker Interface
//
//  Which speaker the phone plays through, for the board to work out whose music it has.
//

import AVFoundation

/// The board has two Bluetooth connections: Z_UI's, which controls it, and the one that brings the
/// music, which any phone or computer can hold. Neither says which device the other one is. But
/// the phone knows the address of the speaker it plays through, so Z_UI passes that on.
final class PhoneAudio {
    /// The phone plays through something else now.
    var onChange: (() -> Void)?
    private var observer: NSObjectProtocol?

    init() {
        observer = NotificationCenter.default.addObserver(forName: AVAudioSession.routeChangeNotification,
                                                          object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.onChange?() }
        }
    }

    /// The Bluetooth address of the speaker, as "ac:bf:71:00:11:22", or "" if it isn't one.
    var speaker: String {
        let port = AVAudioSession.sharedInstance().currentRoute.outputs.first { $0.portType == .bluetoothA2DP }
        // iOS gives "AC:BF:71:00:11:22-tacl".
        guard let id = port?.uid.prefix(17).lowercased(),
              id.replacing("-", with: ":").wholeMatch(of: /([0-9a-f]{2}:){5}[0-9a-f]{2}/) != nil else { return "" }
        return id.replacing("-", with: ":")
    }

    /// Eight hexadecimal digits that this copy of the app made up for itself. They say nothing about
    /// the phone or its user; the board only needs to know Z_UI again.
    static let id: String = {
        let key = "appID"
        if let kept = UserDefaults.standard.string(forKey: key) { return kept }
        let made = String(format: "%08x", UInt32.random(in: 1 ... .max))
        UserDefaults.standard.set(made, forKey: key)
        return made
    }()
}
