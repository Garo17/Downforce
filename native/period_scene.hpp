#pragma once

#include "circuit_period.hpp"
#include "world_detail.hpp"

namespace df::graphics::grounds {

// The local frame is the original survey, including when a player changes
// the grid. Forward is the race direction. Positive offsets are on the right.
void paintPeriod(const Circuit& course,std::vector<std::uint8_t>& pixels);
double harbourEdge(double x);

struct PeriodScene {
    Park& g;
    const Circuit& c;
    std::span<const Pt> route;
    int n,round;
    Paint trim;
    PeriodScene(Park& park):g(park),c(g.c),route(c.baseRoute()),n(int(route.size())),
        round(c.period?c.period->round:15),trim(g.venue.colour) {}
    int wrap(int k) const {return (k%n+n)%n;}
    Pt heading(int k) const {return normalise(route[wrap(k+2)]-route[wrap(k-2)]);}
    Pt at(int k,double r=0) const {return route[wrap(k)]+heading(k).right()*r;}
    Site inward(int k,double r) const {return Site(g,at(k,r),heading(k).right()*(r>0?-1:1));}
    float rail(int k,int side) const {
        return float(c.period?c.period->road[wrap(k)].rail(side):Circuit::suzukaWalls(wrap(k))[side>0]);
    }
    float edge(int k) const {return float(c.period?c.period->road[wrap(k)].halfWidth:5.5);}
    bool clear(const Site& s,float w,float d,float margin=1.f) const;
    void reserve(Pt p,double r) {g.reserved.emplace_back(p,r);}
    void beam(Vec a,Vec b,float radius,Paint colour,int sides=5);
    void panel(Site& s,std::string_view text,Paint colour,float width,float height,float z,float y=0);
    void roadDetails();
    void official(Site s,float x,float y,float z,Paint jacket,bool helmet=true);
    void marshalling(int k,int side,bool camera=false);
    void startLights();
    void mast(Site s,float height,bool lamps=false);
    void shed(Site s,float width,float depth,float height,Paint paint,Paint trim);
    void piles(int station,int side,int count,Paint paint);
    void camp(int station,float offset,int count,Paint paint);
    void promenade(int first,int last,int side,Paint base);
    void pond(int first,int last,int side,float apron,float width,Paint water);
    void towerCrane(int k,float offset,float high,Paint paint);
    void pitBuildings();
    void crowd(Site& s,int rows,int seats,float rise,float pitch,bool roof,Paint colour);
    void tribune(int station,float offset,int blocks,int rows,bool roof=false,Paint paint=0);
    void bridge(int station,std::string_view label,Paint colour,float height=5.3f);
    void banners(int station,int side,int count,std::string_view label,Paint colour);
    void paddock(Site s,int bays);
    void van(Site s,Paint colour,bool bus=false);
    void tower(Site s,float w,float d,int floors,Paint paint,int style=0);
    void cottage(Site s,float w,float d,int floors,Paint paint,Paint roof);
    void towerBlock(int station,float offset,float width,float depth,int floors,Paint paint,int style=0);
    void trees(int start,int stop,int side,float from,float to,int step);
    void hillside(int station,float offset,float width,float depth,float height,Paint low,Paint high);
    void landscape();
    void locations();
    void brazil();
    void imola();
    void monaco();
    void mexico();
    void phoenix();
    void canada();
    void france();
    void silverstone();
    void hockenheim();
    void hungary();
    void spa();
    void monza();
    void estoril();
    void jerez();
    void japan();
};
} // namespace df::graphics::grounds
