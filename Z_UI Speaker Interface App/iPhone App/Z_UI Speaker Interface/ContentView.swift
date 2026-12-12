//
//  ContentView.swift
//  Z_UI Speaker Interface
//
//  Created by Sanyam Saharan on 7/12/2026.
//

import SwiftUI
import RealityKit

struct ContentView: View {
    @State private var scrollDist: CGFloat = 0
    @State private var screenSize: CGSize = .zero

    private let modelName = "Zboard_01"

    var body: some View {
            ScrollView {
                VStack {
                    ZStack {
                        RealityView { content in
                            if let model = try? await ModelEntity(named: modelName) {
                                model.name = modelName
                                model.scale = SIMD3<Float>(repeating: 20)
                                content.add(model)
                            }
                        } update: { content in
                            guard let model = content.entities.first(where: { $0.name == modelName }) else { return }
                            
                            // Degrees of rotation per point scrolled
                            let yawDegrees: Float = Float(scrollDist) * 0.3 + 10
                            let rollDegrees: Float = Float(scrollDist) * 0.1 + 90
                            
                            let yaw = simd_quatf(angle: yawDegrees * .pi / 180,   axis: [0, 1, 0])
                            let roll = simd_quatf(angle: rollDegrees * .pi / 180, axis: [0, 0, 1])
                            
                            model.orientation = yaw * roll
                        } placeholder: {
                            ProgressView()
                        }
                        .frame(height: 500)
                        ZStack {
                            Circle()
                                .fill(Gradient(stops: [
                                    Gradient.Stop(color: Color(white: 0, opacity: 0.3), location: 0),
                                    Gradient.Stop(color: Color(white: 0, opacity: 1), location: 1),
                                ]))
                                .offset(y: 300)
                            Circle()
                                .glassEffect(.clear)
                                .offset(y: 300)
                        }
                    }
                }
                .padding()
            }
            .scrollIndicators(.hidden)
            .onScrollGeometryChange(for: CGFloat.self) { geometry in
                geometry.contentOffset.y + geometry.contentInsets.top
            } action: { _, newValue in
                scrollDist = newValue
            }
            .onGeometryChange(for: CGSize.self) { proxy in
                proxy.size
            } action: { newSize in
                screenSize = newSize
            }
    }
}

#Preview {
    ContentView()
}
