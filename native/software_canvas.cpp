#include "software_canvas.hpp"
#include <algorithm>
#include <array>
#include <cmath>

namespace df::ui {
namespace {
constexpr int width=Board::canvasWidth,height=Board::canvasHeight;
int edge(float d) {return int(std::ceil(d-.5f));}
// Operate on the red and blue lanes together. The products cannot carry
// across the spare byte between the two channels.
Colour over(Colour dst,Colour src,unsigned alpha) {
    if (alpha==255) return src;
    const unsigned inverse=256-alpha;
    const auto rb=((src&0xff00ff)*alpha+(dst&0xff00ff)*inverse)>>8;
    const auto g=((src&0x00ff00)*alpha+(dst&0x00ff00)*inverse)>>8;
    return (rb&0xff00ff)|(g&0x00ff00);
}
}
SoftwareCanvas::Bounds SoftwareCanvas::bounds(Box area) const {
    return {std::clamp(edge(area.x),clip_.x0,clip_.x1),std::clamp(edge(area.y),clip_.y0,clip_.y1),
        std::clamp(edge(area.right()),clip_.x0,clip_.x1),std::clamp(edge(area.bottom()),clip_.y0,clip_.y1)};
}
void SoftwareCanvas::clear(Colour colour) {std::ranges::fill(pixels_,colour);}
void SoftwareCanvas::unclip() {clip_={0,0,width,height};}
void SoftwareCanvas::clip(Box area) {
    unclip();
    const auto b=bounds(area);
    clip_={b.x0,b.y0,std::max(b.x0,b.x1),std::max(b.y0,b.y1)};
}
void SoftwareCanvas::rect(Box area,Colour colour,unsigned alpha) {
    const auto b=bounds(area);
    if (!alpha || b.x1<=b.x0) return;
    for (int y=b.y0;y<b.y1;++y) {
        auto row=pixels_.begin()+y*width+b.x0;
        if (alpha==255) std::fill_n(row,b.x1-b.x0,colour);
        else for (int x=b.x0;x<b.x1;++x,++row) *row=over(*row,colour,alpha);
    }
}
void SoftwareCanvas::triangle(Point a,Point b,Point c,Colour colour,unsigned alpha) {
    if (!alpha) return;
    const std::array points{a,b,c};
    const auto y0=std::max(clip_.y0,edge(std::min({a.y,b.y,c.y})));
    const auto y1=std::min(clip_.y1,edge(std::max({a.y,b.y,c.y})));
    for (int y=y0;y<y1;++y) {
        const float at=y+.5f;
        std::array<float,2> hits{};
        int n=0;
        for (int i=0;i<3;++i) {
            auto p=points[i],q=points[(i+1)%3];
            if (p.y>q.y) std::swap(p,q);
            if (at>=p.y && at<q.y && n<2) hits[n++]=p.x+(q.x-p.x)*(at-p.y)/(q.y-p.y);
        }
        if (n!=2) continue;
        const int left=std::max(clip_.x0,edge(std::min(hits[0],hits[1])));
        const int right=std::min(clip_.x1,edge(std::max(hits[0],hits[1])));
        if (right<=left) continue;
        auto row=pixels_.begin()+y*width+left;
        if (alpha==255) std::fill_n(row,right-left,colour);
        else for (int x=left;x<right;++x,++row) *row=over(*row,colour,alpha);
    }
}
void SoftwareCanvas::ellipse(Point centre,float rx,float ry,Colour colour,unsigned alpha) {
    if (!alpha || rx<=0 || ry<=0) return;
    const auto b=bounds({centre.x-rx,centre.y-ry,2*rx,2*ry});
    for (int y=b.y0;y<b.y1;++y) {
        const auto dy=(y+.5f-centre.y)/ry;
        const auto span=rx*std::sqrt(std::max(0.f,1-dy*dy));
        const int left=std::max(b.x0,edge(centre.x-span)),right=std::min(b.x1,edge(centre.x+span));
        if (right<=left) continue;
        auto row=pixels_.begin()+y*width+left;
        if (alpha==255) std::fill_n(row,right-left,colour);
        else for (int x=left;x<right;++x,++row) *row=over(*row,colour,alpha);
    }
}
void SoftwareCanvas::picture(Box area,int w,int h,std::span<const unsigned char> rgba) {
    const auto b=bounds(area);
    if (b.x1<=b.x0 || b.y1<=b.y0) return;
    const float sx=w/area.w,sy=h/area.h;
    std::vector<int> columns(b.x1-b.x0);
    for (int x=b.x0;x<b.x1;++x) columns[x-b.x0]=std::clamp(int((x+.5f-area.x)*sx),0,w-1);
    for (int y=b.y0;y<b.y1;++y) {
        auto out=pixels_.begin()+y*width+b.x0;
        const auto* row=rgba.data()+4*w*std::clamp(int((y+.5f-area.y)*sy),0,h-1);
        for (const int x:columns) {
            const auto* colour=row+4*x;
            if (colour[3]) *out=over(*out,Colour(colour[0])<<16|Colour(colour[1])<<8|colour[2],colour[3]);
            ++out;
        }
    }
}
void SoftwareCanvas::glyph(Box area,int w,int h,std::span<const unsigned char> coverage,Colour colour) {
    const auto b=bounds(area);
    const float sx=w/area.w,sy=h/area.h;
    for (int y=b.y0;y<b.y1;++y) {
        const auto* row=coverage.data()+w*std::clamp(int((y+.5f-area.y)*sy),0,h-1);
        auto out=pixels_.begin()+y*width+b.x0;
        for (int x=b.x0;x<b.x1;++x,++out) {
            const auto alpha=row[std::clamp(int((x+.5f-area.x)*sx),0,w-1)];
            if (alpha) *out=over(*out,colour,alpha);
        }
    }
}
}
