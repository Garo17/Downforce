#pragma once
#include "world.hpp"
#include <array>
#include <random>
#include <string>
#include <string_view>

namespace df::graphics::grounds {
using Pt=CircuitPoint;
using Paint=unsigned;
constexpr Paint red=0xbc4129,ink=0x143f43,cream=0xf6f0d6,steel=0xb8c2ba,gold=0xf7bb56;
constexpr float tau=6.283185307f;
inline Pt normalise(Pt p) {return p*(1./std::max(p.length(),.000001));}
inline Vec v3(Pt p,float z=0) {return {float(p.x),float(p.y),z};}
inline coachwork::Point rgb(Paint c,float light=1) {
    return {((c>>16)&255)*light/255,((c>>8)&255)*light/255,(c&255)*light/255};
}
struct Venue {
    std::string banner="DOWNFORCE";
    Paint colour=red;
    float pines=.35f;
    bool town=false,palms=false,autumn=false;
};
struct Poster {
    std::string caption;
    Paint background;
    int ratio;
};
struct Bank {
    static constexpr int steps=38,rings=13;
    Pt centre,front;
    float width,depth;
    std::array<std::array<float,rings+1>,steps+1> heights;
    // Match the diagonal of the rendered quads. Trees on an embankment
    // root in its skin, including where two hills intersect.
    float seat(Pt p,float base) const {
        auto delta=p-centre;
        const auto u=(.5-delta.dot(front.right())/width)*steps;
        const auto v=(.5+delta.dot(front)/depth)*rings;
        if(u<0 || v<0 || u>=steps || v>=rings)return base;
        int i=int(u),j=int(v);
        const float x=float(u-i),y=float(v-j);
        auto& a=heights[i];auto& b=heights[i+1];
        float height=x>=y?(1-x)*a[j]+(x-y)*b[j]+y*b[j+1]
                           :(1-y)*a[j]+(y-x)*a[j+1]+x*b[j+1];
        return std::max(base,height);
    }
};
struct Park {
    const Circuit& c;
    const Terrain& t;
    Vertices mesh;
    std::mt19937 rng{1968};
    Venue venue;
    std::vector<std::pair<Pt,double>> reserved;
    int carCount=0;
    std::vector<Pt> planting;
    std::vector<Poster> posters;
    std::vector<Bank> bankside;
    std::vector<Pt> groves;
    int artwork(std::string_view caption,Paint colour,int ratio);
    void print(Picture& target) const;
    float rand(){return float(rng()>>8)/16777216.f;}
    float alt(Pt p) const {return t.sample(float(p.x),float(p.y));}
    Vec road(Pt p,float z=0) const {return v3(p,z+alt(p));}
    int cell(Pt p) const {
        int x=int(std::floor(p.x*2)),y=int(std::floor(p.y*2));
        return x<0 || y<0 || x>=c.columns || y>=c.rows ? -1:c.cells[y*c.columns+x];
    }
    void quad(Vec a,Vec b,Vec d,Vec e,Paint paint,float shine=0,float gain=1) {
        auto n=components(unit(cross(b-a,e-a)));
        auto col=rgb(paint,gain);
        for (auto p:{a,b,d,a,d,e}) mesh.push_back({components(p),n,col,shine});
    }
    void ground(Pt a,Pt b,Pt d,Pt e,Paint paint,float z=.013f) {
        if ((b-a).cross(e-a)<0) std::swap(b,e);
        quad(road(a,z),road(b,z),road(d,z),road(e,z),paint);
    }
    void grid(std::shared_ptr<const Circuit> course,int cars);
    void barriers();
    void decks();
    void banks();
    void landmarks();
    void suzuka();
    void periodScenery();
    void forest();
};
struct Site {
    Park& park;
    Pt at,face;
    float base;
    Site(Park& g,Pt p,Pt f):park(g),at(p),face(normalise(f)),base(g.alt(p)){}
    Pt xy(float x=0,float y=0) const {return at+face*y-face.right()*x;}
    Vec p(float x,float y,float z) const {return v3(xy(x,y),base+z);}
    void box(float x,float y,float z,float w,float d,float h,Paint colour,float shine=0) {
        float a=x-w*.5f,b=x+w*.5f,u=y-d*.5f,v=y+d*.5f;
        Vec t[]={p(a,u,z+h),p(b,u,z+h),p(b,v,z+h),p(a,v,z+h)};
        park.quad(t[0],t[1],t[2],t[3],colour,shine);
        Vec down{0,0,-h};
        for (int i=0;i<4;i++) {
            auto f=t[(i+3)%4],g=t[i];park.quad(f+down,g+down,g,f,colour,shine);
        }
        if (z>.1f) park.quad(t[3]+down,t[2]+down,t[1]+down,t[0]+down,colour,shine);
    }
    void letter(std::string_view title,float y,float z,float dx,float dy,float dz,Paint colour);
    void sign(std::string_view title,Paint paint,float w,float baseHeight,float panel=1.35f);
    void flag(float x,float y,float h,Paint colour);
    void stand(Paint colour);
    void press();
    bool place(float w,float d,float h);
};
} // namespace df::graphics::grounds
