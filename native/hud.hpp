#pragma once
#include "scene.hpp"

namespace df {
struct Team {
    std::string name;
    unsigned base, trim;
};

class Hud {
    struct Font {
        unsigned height, widths[96];
    } fonts[3]{};
    struct Vertex { float x, y, u, v, r, g, b, a; };
    std::vector<Vertex> vertices;
    std::vector<std::array<float,2>> map;
    float minX=0, minY=0, scale=0;
    unsigned shader=0, atlas=0, vao=0, buffer=0;
    void rect(float x, float y, float w, float h, unsigned color, float opacity=1);
    void line(float x, float y, float x2, float y2, float width, unsigned color);
    void text(float x, float y, float size, std::string_view message, unsigned color,
              int face=0, float align=0);
    void circuit(float x, float y, Frame, const View&);
public:
    void load(Reader&, const std::vector<Node>&);
    void draw(Frame, const View&, const Team&, int w, int h);
};
} // namespace df
