#version 440
// PuzzleOS Facets, pass 2 (every frame, cheap): read the triangle id, rebuild its three corners, take the
// centroid, and colour the triangle flat with facets.py's formula. The colour coordinate t is a wave that
// travels left to right, then top to bottom; everything is periodic in tau (0..1), so the loop has no jump.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 res;
    float tau;
};
layout(binding = 1) uniform sampler2D ids;

const float COLS = 9.7;
const float JIT = 0.25;
const float ROWK = (2160.0 / 7.1) / (3840.0 / 9.7);
const float TAU2PI = 6.28318530718;

vec2 hash22(vec2 p) {   // Hoskins hash without sin(): same result on every GPU
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

vec2 pt(float r, float c, float CS, float RS) {
    vec2 h = hash22(vec2(r, c));
    float hx = h.x;
    float hy = h.y;
    float sh = mod(r, 2.0) * 0.5 * CS;
    return vec2(c * CS + sh + (hx - 0.5) * 2.0 * JIT * CS,
                r * RS + (hy - 0.5) * 2.0 * JIT * RS);
}

vec3 hsl2rgb(float h, float s, float l) {   // h in degrees, s and l in 0..1
    float cc = (1.0 - abs(2.0 * l - 1.0)) * s;
    float hp = mod(h, 360.0) / 60.0;
    float x = cc * (1.0 - abs(mod(hp, 2.0) - 1.0));
    vec3 rgb = hp < 1.0 ? vec3(cc, x, 0.0) : hp < 2.0 ? vec3(x, cc, 0.0) : hp < 3.0 ? vec3(0.0, cc, x)
             : hp < 4.0 ? vec3(0.0, x, cc) : hp < 5.0 ? vec3(x, 0.0, cc) : vec3(cc, 0.0, x);
    return rgb + vec3(l - cc * 0.5);
}

void main() {
    vec4 id = texture(ids, qt_TexCoord0);
    if (id.b < 0.1) { fragColor = vec4(0.1647, 0.0784, 0.2588, 1.0) * qt_Opacity; return; }
    float r = floor(id.r * 255.0 + 0.5) - 16.0;
    float c = floor(id.g * 255.0 + 0.5) - 16.0;
    bool second = id.b > 0.5;
    float CS = res.x / COLS;
    float RS = CS * ROWK;
    vec2 a = pt(r, c, CS, RS);
    vec2 b = pt(r, c + 1.0, CS, RS);
    vec2 d = pt(r + 1.0, c, CS, RS);
    vec2 e = pt(r + 1.0, c + 1.0, CS, RS);
    bool even = mod(r, 2.0) < 0.5;
    vec2 cen = even ? (second ? (a + e + d) : (a + b + e)) : (second ? (b + e + d) : (a + b + d));
    cen /= 3.0;
    vec2 uv = cen / res;

    // direction: w = 0 horizontal sweep, w = 1 vertical sweep, smooth plateaus, periodic in tau
    float w = smoothstep(0.15, 0.85, 0.5 - 0.5 * cos(TAU2PI * tau));
    float q = mix(0.75 * uv.x + 0.25 * uv.y, 0.75 * uv.y + 0.25 * uv.x, w);
    // two wave cycles per loop = one cycle per sweep direction
    float t = clamp(0.5 - 0.5 * cos(3.14159265 * q - TAU2PI * 2.0 * tau), 0.0, 1.0);

    float band = exp(-pow((t - 0.58) / 0.16, 2.0));
    float noise = (hash22(vec2(r * 2.0 + (second ? 1.0 : 0.0) + 500.0, c + 500.0)).x - 0.5) * 3.2;
    float hue = 262.0 + 52.0 * t;
    float sat = 46.0 + 14.0 * t;
    float lig = 13.0 + 13.0 * t + 9.0 * band + noise;
    fragColor = vec4(hsl2rgb(hue, sat / 100.0, lig / 100.0), 1.0) * qt_Opacity;
}
