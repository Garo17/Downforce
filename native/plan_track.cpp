#include "plan.hpp"
#include <algorithm>

namespace df::ui {
Outline::Outline(const Circuit& course,Box box) {
    if (course.route.empty()) return;
    auto lo=course.route.front(),hi=lo;
    for (auto q:course.route) {
        lo.x=std::min(lo.x,q.x);lo.y=std::min(lo.y,q.y);
        hi.x=std::max(hi.x,q.x);hi.y=std::max(hi.y,q.y);
    }
    scale=std::min(box.w/std::max(.1f,float(hi.x-lo.x)),box.h/std::max(.1f,float(hi.y-lo.y)));
    origin={box.cx()-float(lo.x+hi.x)*scale*.5f,box.cy()-float(lo.y+hi.y)*scale*.5f};
}
Point Outline::point(CircuitPoint q) const {return origin+Point{float(q.x),float(q.y)}*scale;}
CircuitPoint Outline::world(Point p) const {return {(p.x-origin.x)/scale,(p.y-origin.y)/scale};}
void Outline::draw(Board& b,const Circuit& c,float thick,Colour track,Colour gates,bool arrows) const {
    if (c.route.empty()) return;
    Point last=point(c.route.back());
    for (auto v:c.route) {
        auto q=point(v);
        if (std::hypot(q.x-last.x,q.y-last.y)<thick*.23f) continue;
        b.rule(last,q,track,thick);
        b.ellipse(last,thick*.5f,thick*.5f,track,1,12);
        last=q;
    }
    b.rule(last,point(c.route.back()),track,thick);
    for (auto& g:c.gates) b.ellipse(point(g.center),thick*.19f,thick*.19f,gates,1,8);
    if (!c.gates.empty()) {
        if (arrows) for (auto i:{c.gates.size()/4,3*c.gates.size()/4}) {
            auto& g=c.gates[i];
            auto q=point(g.center);
            Point v{float(g.forward.x)*thick,float(g.forward.y)*thick},u{-v.y,v.x};
            for (float s:{-.82f,.82f}) b.triangle(q+v*1.3f,q-v*.46f+u*s,q-v*.18f,red);
        }
        auto a=point(c.gates.front().center);
        b.ellipse(a,thick,thick,gates); b.ellipse(a,.75f*thick,.75f*thick,red);
    }
}
void trackPlan(Board& b,const Circuit& c,Box box,bool profile) {
    const auto& v=c.routeElevations;
    auto [low,high]=std::minmax_element(v.begin(),v.end());
    bool elevation=profile && v.size()>1 && *high-*low>.01;
    auto track=elevation ? box.column(0,2,12):box;
    Outline(c,track.inset(18)).draw(b,c,8);
    if (elevation) {
        auto r=box.column(1,2,12).inset(12);
        b.label(r.x,r.y+4,"ELEVATION RANGE",10,dim,Face::mono,r.w,Align::left,1);
        b.label(r.x,r.y+27,fixed(*high-*low)+" m",16,teal);
        auto project=[&](int i) {
            auto idx=(v.size()-1)*i/150;
            return Point{r.x+r.w*i/150,r.bottom()-5-float((v[idx]-*low)/std::max(1.,*high-*low))*(r.h-64)};
        };
        Point last=project(0);
        for (int i=1;i<=150;++i) {
            auto q=project(i);
            b.polygon({last,q,{q.x,r.bottom()},{last.x,r.bottom()}},0xcbdbc4);
            b.rule(last,q,teal,1.6f);
            last=q;
        }
        b.ellipse(project(0),4,4,red);
    }
    for (float x:{box.x+5,box.right()-5}) for (float y:{box.y+5,box.bottom()-5}) b.cross({x,y},9);
}
} // namespace df::ui
