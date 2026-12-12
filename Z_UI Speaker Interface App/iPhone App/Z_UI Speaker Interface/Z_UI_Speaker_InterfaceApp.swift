//
//  Z_UI_Speaker_InterfaceApp.swift
//  Z_UI Speaker Interface
//
//  Created by Sanyam Saharan on 7/12/2026.
//

import SwiftUI

@main
struct Z_UI_Speaker_InterfaceApp: App {
    @State private var store = BoardStore()

    init() {
        FontRegistry.ensure()
    }

    var body: some Scene {
        WindowGroup {
            if let emulation = DuoEmulation.launch {
                DuoEmulator(emulation: emulation) {
                    ZboardRootView(startView: LaunchOptions.startView, emulation: emulation)
                        .environment(store)
                }
            } else {
                ZboardRootView(startView: LaunchOptions.startView)
                    .environment(store)
            }
        }
    }
}
