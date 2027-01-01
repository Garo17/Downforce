#pragma once
#include "board.hpp"

namespace df::ui {
// Opaque, top-down 0x00RRGGBB pixels in the Board's logical coordinates.
class SoftwareCanvas {
    std::vector<Colour> pixels_=std::vector<Colour>(Board::canvasWidth*Board::canvasHeight);
    struct Bounds {int x0,y0,x1,y1;};
    Bounds clip_{0,0,Board::canvasWidth,Board::canvasHeight};
    Bounds bounds(Box area) const;
public:
    void clear(Colour colour);
    void clip(Box area);
    void unclip();
    void rect(Box area,Colour colour,unsigned alpha);
    void triangle(Point a,Point b,Point c,Colour colour,unsigned alpha);
    void ellipse(Point centre,float rx,float ry,Colour colour,unsigned alpha);
    void picture(Box area,int width,int height,std::span<const unsigned char> rgba);
    void glyph(Box area,int width,int height,std::span<const unsigned char> coverage,Colour colour);
    std::span<const Colour> pixels() const {return pixels_;}
};
}
