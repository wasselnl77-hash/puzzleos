#version 440
// PuzzleOS Facets, pass 1 (runs once per size, not per frame): for every pixel find the triangle of the
// jittered mesh (same construction as branding/facets.py) and write its id: R = row+16, G = col+16, B = triangle.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 res;
};

const float COLS = 9.7;
const float JIT = 0.25;
const float ROWK = (2160.0 / 7.1) / (3840.0 / 9.7);   // row height / cell width, as in facets.py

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

bool inTri(vec2 p, vec2 a, vec2 b, vec2 c) {
    float d1 = (p.x - b.x) * (a.y - b.y) - (a.x - b.x) * (p.y - b.y);
    float d2 = (p.x - c.x) * (b.y - c.y) - (b.x - c.x) * (p.y - c.y);
    float d3 = (p.x - a.x) * (c.y - a.y) - (c.x - a.x) * (p.y - a.y);
    bool neg = (d1 < 0.0) || (d2 < 0.0) || (d3 < 0.0);
    bool pos = (d1 > 0.0) || (d2 > 0.0) || (d3 > 0.0);
    return !(neg && pos);
}

void main() {
    float CS = res.x / COLS;
    float RS = CS * ROWK;
    vec2 p = qt_TexCoord0 * res;
    float rm = ceil(p.y / RS - 1.25);
    float cm = ceil(p.x / CS - 1.75);
    vec4 outc = vec4(0.0, 0.0, 0.0, 1.0);
    bool found = false;
    for (int i = 0; i < 2; i++) {
        float r = rm + float(i);
        for (int j = 0; j < 3; j++) {
            float c = cm + float(j);
            vec2 a = pt(r, c, CS, RS);
            vec2 b = pt(r, c + 1.0, CS, RS);
            vec2 d = pt(r + 1.0, c, CS, RS);
            vec2 e = pt(r + 1.0, c + 1.0, CS, RS);
            bool even = mod(r, 2.0) < 0.5;
            bool t0 = even ? inTri(p, a, b, e) : inTri(p, a, b, d);
            bool t1 = even ? inTri(p, a, e, d) : inTri(p, b, e, d);
            if (!found && t0) { found = true; outc = vec4((r + 16.0) / 255.0, (c + 16.0) / 255.0, 0.25, 1.0); }
            if (!found && t1) { found = true; outc = vec4((r + 16.0) / 255.0, (c + 16.0) / 255.0, 0.75, 1.0); }
        }
    }
    fragColor = outc * qt_Opacity;
}
