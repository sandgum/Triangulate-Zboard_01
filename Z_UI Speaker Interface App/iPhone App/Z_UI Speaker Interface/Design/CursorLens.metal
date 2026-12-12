//
//  CursorLens.metal
//  Z_UI Speaker Interface
//
//  The row cursor's glass bending the text under it (CursorLens in Components.swift).
//

#include <metal_stdlib>
#include <SwiftUI/SwiftUI_Metal.h>
using namespace metal;

/// Bends what's under a glass pill the way its rounded rim, a bevel, would. In from the rim,
/// each point shows what lies a little further in: the text squeezes toward the edge, then
/// swells just inside, and the middle is left as it is. The text meets the rim without a
/// break, and nothing is hidden or shown twice.
///
/// `pill` is the pill's rectangle (x, y, width, height) in the layer's points: a capsule lying
/// down (a row's cursor) or standing up (a narrow pick); `strength` runs 0…1, from plain to
/// fully glass.
[[ stitchable ]] half4 cursorLens(float2 position, SwiftUI::Layer layer, float4 pill, float strength) {
    float2 halfSize = pill.zw * 0.5;
    float2 centre = pill.xy + halfSize;
    float radius = min(halfSize.x, halfSize.y);
    float2 straight = max(halfSize - radius, 0.0);

    // Distance in from the rim, and the rim's outward direction.
    float2 p = position - centre;
    float2 q = max(abs(p) - straight, 0.0);
    float reach = length(q);
    float depth = radius - reach;
    float bevel = radius * 0.8;
    if (strength <= 0.0 || depth <= 0.0 || depth >= bevel || reach <= 0.0) {
        return layer.sample(position);
    }
    float2 outward = (q / reach) * float2(p.x < 0.0 ? -1.0 : 1.0, p.y < 0.0 ? -1.0 : 1.0);

    // x(1-x)²: nothing at the rim, most a third of the way across the bevel (5 points), and
    // easing to nothing where the bevel meets the flat middle. Gentle enough that the bend
    // never folds over itself.
    float x = depth / bevel;
    float shift = 5.0 * strength * (27.0 / 4.0) * x * (1.0 - x) * (1.0 - x);
    return layer.sample(position - outward * shift);
}
