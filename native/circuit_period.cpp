#include "circuit_period.hpp"
#include "circuit_raster.hpp"

#include <algorithm>
#include <cmath>

namespace df {
namespace {
using Pt=CircuitPoint;
Pt unit(Pt p) {return p*(1/std::max(1.e-8,p.length()));}
Pt laneAt(const PeriodCourse& c,double s) {
    const double k=std::clamp(s/c.length,0.,1.)*(c.lane.size()-1);
    const auto j=std::min(std::size_t(k),c.lane.size()-2);
    return c.lane[j]+(c.lane[j+1]-c.lane[j])*(k-j);
}

// Period reconstructions. Each control is a station, paved width, left
// and right setbacks to the rails, then signed crossfall in percent.
// Positive rises to the right. The last control interpolates to the grid.
struct Section {int metre; double width,left,right,fall;};
struct Profile {
    double crown;
    std::vector<Section> controls;
    std::vector<int> braking;
};
const Profile& profile(int round) {
    static const Profile courses[]={
        // Jacarepaguá. The two long straights frame the infield. The apron
        // opens up after Norte and at the end of the run to Sul.
        {.006,{{0,14,15,9,0},{235,14,24,10,0},{370,13,31,13,-2},{520,12.5,29,14,-3},
          {700,12,14,16,0},{880,13,12,30,2.4},{1050,13,12,26,2.8},{1240,12,14,17,0},
          {1400,12,15,21,1.5},{1530,12,20,17,0},{1700,12,24,12,-2.7},
          {1810,12,14,20,.4},{1905,12,12,30,3},{2040,12,17,19,0},
          {2680,12,15,19,0},{2920,13,13,30,1.2},{3060,13,13,32,3.1},
          {3240,12,14,25,2.1},{3450,12,24,13,-1.8},{3595,12,14,23,2},
          {3825,12.5,13,30,2.4},{3920,13,13,30,3},{4150,12,15,18,0},
          {4290,12,13,24,2.5},{4460,12,17,15,0},{4630,12.5,25,12,-2},
          {4750,13,24,10,-2.2},{4850,14,16,9,0}}, {338,842,1360,1638,1814,2908,3405,3798,4257,4602}},
        // Imola before the two high speed corners were replaced.
        {.005,{{0,13,12,8.8,0},{220,13,13,9,.5},{380,12,13,13,1},
          {660,11.8,11,14,2.6},{825,11.5,11,15,2.4},{1110,11.5,13,14,0},
          {1400,12,16,12,-1.8},{1560,12,14,22,0},{1670,13,11,30,3.4},
          {1775,12,12,21,2},{2050,11.5,14,10,-1.3},{2250,12,11,24,1.7},
          {2330,12,11,28,3.6},{2520,11.5,12,17,1.6},{2690,12,23,13,0},
          {2760,12,26,18,-1.4},{2820,11.8,22,13,-1},{2900,12,23,11,-3},
          {3140,11.5,13,17,1},{3380,12.5,23,12,-1.4},{3440,12,16,22,1.7},
          {3555,11.5,11,16,1},{3750,11.5,13,15,1},{4030,12,17,11,-1.2},
          {4190,12,10,25,2.6},{4315,11.8,10,24,2.3},{4510,11.5,14,12,0},
          {4660,11.5,18,12,-1},{4760,12,20,13,-1},{4840,12,15,13,.7},
          {4920,12,12,15,1.3},{4970,13,15,9,-1.1}}, {1635,2279,2734,3392,4168,4734,4910}},
        // Monte Carlo. Tight street walls, wider Casino approach, crown
        // reduced in the tunnel. Only a small margin at the Loews hairpin.
        {.011,{{0,11.5,6.9,6.9,.4},{195,11.5,7.1,7,-.4},{293,11,7.9,6.6,-1.2},
          {360,10,6.4,6.3,.5},{580,10,6,6.3,.9},{690,10.5,6.6,6.2,-1.2},
          {802,11.2,6.7,7.1,1.8},{917,11.5,7.2,7.4,.5},{977,11,7.4,6.6,-2},
          {1120,10,6.3,6.3,.6},{1200,10.5,6.8,6.1,-1.2},{1330,10,6.05,6.9,1.5},
          {1420,10,6.4,6,-1.2},{1500,10,6.7,6.1,-1.8},{1630,11,6.9,6.8,-1.4},
          {1810,11.5,7,7,-1.7},{2010,11.5,7.1,6.9,-.5},{2140,11.5,7.3,8.1,0},
          {2200,10,6.4,6.5,0},{2320,10,6.3,6.2,0},{2460,10.5,6.4,6.7,1.1},
          {2630,10,6.1,6.6,.1},{2760,10,6.6,6.2,-.2},{2890,10.5,6.5,6.3,.4},
          {3010,10,7.2,6,-1},{3100,10,6.3,6,-.7},{3200,11,7,6.5,-.4}},
          {281,736,944,1170,1302,1484,2154,2427,2605,2740,2984,3087}},
        // Mexico. Long high-speed Peraltada, sweeping across the oval.
        {.006,{{0,15,16,9.8,0},{400,14,17,13,0},{850,13,20,15,0},{1055,14,31,13,-2.6},
          {1180,13,13,24,2},{1275,13.5,28,13,-2.2},{1500,13,16,15,0},{1840,13,14,27,.9},
          {1910,13,14,28,2.7},{1980,13,25,12,-2.4},{2085,13,19,13,-1},
          {2180,13,24,12,-1.8},{2330,13,13,24,1.6},{2435,13,23,12,-2.4},
          {2600,13,13,23,2.2},{2680,13,13,19,1.6},{2750,13,23,12,-2.6},
          {2880,13,12,24,2.5},{3070,13,25,12,-2.8},{3260,13,14,23,2.4},
          // FASTmag, October 2017, p.52 gives 9 degrees after the 1986
          // rebuild. The profile expects percent, hence 100*tan(9 deg).
          {3450,13,14,17,0},{3620,13,18,14,0},{3790,14,21,13,-5.3},{3930,14,21,13,-15.84},
          {4120,14,19,13,-15.84},{4220,14,17,12,-6},{4350,15,15,9.8,0}}, {1024,1830,1947,2158,2400,3020,3780}},
        // Phoenix. Narrow concrete canyons open onto former intersections.
        {.014,{{0,13,7.8,8,0},{410,13,8,8,.6},{575,12,8.8,7,-1.2},{697,11,6.8,8,.9},
          {812,11.5,7,8.4,.7},{885,11,8.3,6.8,-1.3},{1030,12,7.3,7.6,1.1},
          {1220,11,6.6,8.4,.6},{1390,12,7.5,7.6,.2},{1650,12,7,8.4,.4},
          {1877,11.5,7,8.6,.9},{2105,11,8.3,6.8,-.7},{2250,13,8.1,8,.4},
          {2700,13,8,8,.6},{2820,12,8.7,7.1,-1},{2933,11,6.8,8.3,.8},
          {3157,11.5,6.9,8.2,.8},{3275,11,8,6.8,-1.2},{3410,11,6.6,8.5,1.1},
          {3540,12,7.2,8.4,1.2},{3630,13,7.7,8,.3}}, {565,684,805,1207,1638,1862,2087,2807,2919,3141,3258,3384}},
        // Montreal, with the pit wall on the left and the Casino bends.
        {.007,{{0,13,8,10,0},{145,12,9,10,-1},{275,12,9,17,2.5},{370,11.8,16,9,-2.6},
          {530,11.5,12,9,-1.3},{745,12,16,9,-1.5},{830,12,9,15,1.9},{1000,11.5,9,10,.5},
          {1090,11.5,11,9,-1.8},{1280,12,9,14,2},{1380,12,14,9,-2.5},{1540,11.5,11,9,-.9},
          {1800,11.5,10,9,-.4},{2035,12,16,9,-1.4},{2110,12,10,15,2},
          {2300,11.5,9,10,0},{2570,11.5,10,12,1},{2740,13,21,9,-2.8},{2840,12,12,9,-1.3},
          {3010,11.5,9,10,.4},{3290,11.5,11,9,-1},{3460,11.5,9,12,1.5},{3560,11.5,11,9,-1.3},
          {3780,12,9,9,0},{3960,12,16,10,-1},{4015,12,9,14,1},{4140,13,8,10,0}},
          {257,742,1252,2019,2707,3430,3940}},
        // Le Castellet. The short link and the long approach to Signes.
        {.004,{{0,14,14,9,0},{210,13.5,16,12,0},{470,13,28,15,0},{520,13,32,14,-1.5},
          {580,12.5,15,24,1.4},{653,12.5,26,12,-2},{750,13,25,14,-.8},{1120,13,20,17,0},
          {1680,13,24,15,0},{1890,13.5,31,14,-2.5},{2030,13,32,15,-1.7},
          {2240,13,29,13,-2},{2370,13,30,14,-3.4},{2490,13,30,12,-3},
          {2640,12.5,22,13,-.7},{2730,12.5,14,25,1.6},{2860,12.5,14,27,2.5},
          {3060,13,25,12,-2.2},{3200,13,23,13,-1.7},{3360,13,14,27,2.4},
          {3510,13.5,28,13,-2.2},{3640,14,18,9,0}}, {499,642,1786,2198,2664,3010,3489}},
        // Silverstone before the 1991 alterations. Open airfield grass.
        {.004,{{0,15,17,9.5,.2},{312,14,24,12,0},{445,14.5,32,13,-2},{650,13.5,27,15,-.5},
          {965,14,17,31,1.6},{1200,13.5,20,17,0},{1350,14,32,14,-2.6},{1500,14,26,18,-.5},
          {1650,14,14,29,1.6},{1990,13.5,17,20,0},{2390,14,25,15,0},{2530,14.5,32,14,-2.5},
          {2670,14,30,17,-1},{2910,13.5,17,18,0},{3170,14,31,14,-2.3},{3320,14,29,16,-1},
          {3675,14,15,30,1.8},{3940,13.5,17,19,0},{4230,14,16,31,1.4},{4310,14,28,15,-1.8},
          {4430,14,22,13,-.5},{4600,14.5,26,10,-1.5},{4690,15,20,9.5,-.7}},
          {359,1260,2423,3068,3618,4218}},
        // Hockenheim. Enclosed forest straights, gravel at three
        // interruptions and the wider stadium with a banked Sachs curve.
        {.005,{{0,14,14,9,0},{220,13,22,14,0},{305,13,30,13,-3},{515,12,18,14,0},
          {880,12,13,12,0},{1520,12,12,13,-.5},{1830,12,17,12,0},{1925,13,28,14,-2},
          {1985,13,14,26,1.7},{2085,12,18,12,-1.4},{2350,12,13,12,-.5},{3000,12,14,12,0},
          {3140,12,21,14,-1.1},{3205,13,15,23,1.3},{3240,13,25,13,-1.6},
          {3420,12.5,27,13,-2.8},{3660,12,14,12,0},{4380,12,12,14,0},{4540,13,13,27,1.8},
          {4610,13,26,13,-1.8},{4692,12,13,22,1},{4950,12,13,12,0},{5420,12,14,13,0},
          {5640,13,30,14,-2.7},{5850,12,16,20,0},{5990,13,13,25,5.5},{6090,12,12,22,2},
          {6220,12,20,14,-1.5},{6345,12,23,12,-2.6},{6500,13,26,12,-3.3},
          {6680,14,16,9,0}}, {263,1909,3191,4504,5589,5933,6311,6440}},
        // The shortened 1989 Hungaroring with the direct climb from T3.
        {.006,{{0,13,15,8.5,0},{320,12.5,20,10,0},{458,13,28,12,-2.7},{553,12.5,29,14,-3.6},
          {703,11,15,17,0},{845,12,12,27,3.1},{1010,11,21,11,-2.3},{1190,11,15,12,0},
          {1390,11,16,12,-.6},{1495,11.5,11,24,1.4},{1760,11.5,26,11,-2.6},
          {1920,11,18,14,0},{2070,12,23,12,-1.3},{2120,12,12,21,1.3},{2290,11.5,11,21,2.1},
          {2425,11.5,23,12,-2.7},{2620,11,12,23,2.3},{2800,11.5,23,11,-2.6},
          {3065,12,25,13,-1.9},{3160,11,15,15,.3},{3370,12,12,24,3.6},{3440,12,11,24,3},
          {3650,12.5,28,11,-3.1},{3740,13,25,11,-2.4},{3890,13,16,8.5,0}},
          {398,764,1469,1671,2055,2252,2751,3043,3338,3581}},
        // Spa. Separate F1 pit straight and the old downhill start area.
        {.007,{{0,14,14,9,0},{178,13,19,11,0},{265,13.5,27,12,-2.8},{359,13,19,12,-1},
          {552,12,13,11,-.6},{829,12,12,12,.5},{918,12,11,15,2.1},{988,12,15,11,-3.2},
          {1055,12,17,11,-3.4},{1135,12,11,17,1.8},{1400,12,14,12,-1},{1800,12,14,14,0},
          {2140,12,19,13,0},{2280,13,29,13,-2},{2370,13,14,26,2},{2525,12,23,13,-2},
          {2760,12,17,13,0},{2930,13,30,13,-3.4},{3180,12,13,25,1.8},{3420,12,16,13,0},
          {3710,13,13,29,3.4},{3910,13,13,30,2.5},{4140,12,14,17,0},{4390,12.5,26,12,-2.6},
          {4550,12.5,12,25,2.1},{4825,12,24,11,-2.6},{5030,12,23,12,-2.1},
          {5220,12,17,11,-1.2},{5570,12,12,14,0},{5800,12,11,18,1.3},{6050,12,11,23,2.4},
          {6310,12,15,13,-.7},{6510,12,13,21,.6},{6570,12,20,12,-.5},{6673,12,19,12,-1.3},
          {6755,12,12,16,1},{6850,14,13,9,.3}}, {244,869,2246,2844,3139,3650,4332,4780,5999,6519}},
        // Monza. The four changes of direction before Curva Grande.
        {.004,{{0,14.5,14,9,0},{260,13,16,13,0},{480,13,17,16,-.3},{618,13,14,27,1.4},
          {660,13,27,14,-1.2},{740,13,15,26,1.4},{780,13,23,14,-1.2},{890,12.5,16,13,0},
          {1200,12.5,18,12,-2.8},{1460,12.5,16,12,-1.5},{1710,12.5,13,14,0},
          {1880,13.5,14,31,1.4},{1928,13.5,28,13,-1.5},{2070,12.5,16,13,0},
          {2270,12.5,20,11,-3},{2440,12.5,17,12,0},{2570,12.5,22,11,-2.8},
          {2770,12.5,14,12,0},{2990,12.5,11,13,1.4},{3270,12.5,12,12,0},{3610,13,14,26,0},
          {3660,13,13,31,1.7},{3760,13,25,14,-2.1},{3855,13,14,29,1.8},{4110,12.5,13,14,0},
          {4630,12.5,16,13,0},{4885,13,31,12,-2.6},{5030,13,32,13,-3.2},{5170,13,27,13,-2.1},
          {5420,14.5,16,9,0}}, {597,1858,2185,2507,3636,4804}},
        // Estoril. Tighter infield, fast Tanque and the long pit return.
        {.006,{{0,14,15,8.4,0},{260,13,20,13,0},{410,13,28,13,-3.2},{680,12,24,12,-2.2},
          {845,12,18,14,0},{985,13,29,13,-3},{1060,13,29,13,-2.7},{1230,12,12,27,2.3},
          {1300,12,12,25,2.7},{1570,12,16,12,-1},{1900,12,14,16,0},{2090,13,13,30,2.8},
          {2190,12,12,23,2.4},{2450,12,16,13,0},{2600,12,28,13,-3.2},{2750,12,17,12,0},
          {2910,12,22,12,-1.8},{3105,12,23,12,-2.2},{3225,12,12,22,2.4},
          {3375,13,27,12,-2.2},{3510,13,29,13,-3.7},{3640,13,30,13,-3.2},{3810,14,19,12,0},
          {4010,14,15,8.4,0}}, {335,929,1198,2035,2537,2862,3185,3312}},
        // El Pais, 6 May 1990, gives 11 to 12 m before the rebuild.
        // Keep the wider approaches and the narrower flowing sections.
        {.005,{{0,12,9,15,0},{230,12,13,17,0},{350,12,29,13,-3},{596,11,25,12,-2.6},
          {720,11,13,25,1.8},{954,11,12,24,2.2},{1150,11,23,12,-2.2},{1328,11,24,12,-2.7},
          {1490,11.5,12,23,1.6},{1610,11.5,24,12,-2.1},{1770,11.5,16,13,0},
          {1955,12,31,12,-3.3},{2085,11.5,20,14,0},{2240,11,12,26,2.4},{2520,11,12,25,2.3},
          {2620,11,12,26,2.3},{2885,11.75,25,12,-2.8},{3030,11.5,24,12,-2.2},
          {3335,11.5,23,12,-2.6},{3540,11.5,24,12,-1.9},{3680,11.5,14,14,0},{3900,12,12,31,3.2},
          {4000,12,11,21,1},{4090,12,9,15,0}}, {317,12,1129,1290,1507,1914,2177,2842,3282,3853}}
    };
    return courses[round-1];
}
} // namespace

CircuitPoint PeriodCourse::axis(double s) const {
    return unit(laneAt(*this,s+.75)-laneAt(*this,s-.75));
}
CircuitPoint PeriodCourse::point(double s,double across) const {
    return laneAt(*this,s)+axis(s).right()*across;
}
CircuitPoint PeriodCourse::nearest(CircuitPoint p) const {
    double closest=1.e20,u=0;
    for (std::size_t j=0;j+1<lane.size();j+=6) {
        auto delta=lane[j]-p;
        const auto d=delta.dot(delta);
        if (d<closest) {closest=d;u=double(j);}
    }
    const int k=int(u);
    closest=1.e20;
    for (int j=std::max(0,k-7);j<std::min(int(lane.size())-1,k+8);++j) {
        const auto v=lane[j+1]-lane[j],d=p-lane[j];
        const auto t=std::clamp(d.dot(v)/v.dot(v),0.,1.);
        const auto gap=d-v*t;
        if (gap.dot(gap)<closest) {closest=gap.dot(gap);u=j+t;}
    }
    u*=length/(lane.size()-1);
    return {u,axis(u).cross(p-laneAt(*this,u))};
}
double PeriodCourse::station(double u) const {
    return u<=line ? entry*(1-u/line):exit*(u-line)/(length-line);
}
double PeriodCourse::laneDistance(double s) const {
    return s<=0 ? line*(1-s/entry):line+(length-line)*s/exit;
}

void PeriodCourse::prepare(const Circuit& c) {
    const auto path=c.baseRoute();
    const int n=int(path.size());
    const auto straight=unit(path[1]-path.back());
    // The timing loop follows the transverse projection of the main stripe.
    line=length*(-entry)/(exit-entry);
    for (std::size_t k=1;k<lane.size();++k) {
        const auto a=(lane[k-1]-path[0]).dot(straight), b=(lane[k]-path[0]).dot(straight);
        if (a<0 && b>=0 && k>10 && k+10<lane.size()) line=length*(k-1-a/(b-a))/(lane.size()-1);
    }
    const auto& [crown,controls,braking]=profile(round);
    turnIn=braking;
    bends.resize(n);
    road.reserve(n);
    auto heading=[&](int k) {return unit(path[(k+n+5)%n]-path[(k+n-5)%n]);};
    for (int i=0;i<n;++i) {
        const auto b=std::ranges::upper_bound(controls,i,{},&Section::metre);
        const auto& l=*std::prev(b);
        const auto& r=b==controls.end()?controls.front():*b;
        const double u=double(i-l.metre)/((b==controls.end()?n:r.metre)-l.metre);
        const auto mix=[&](double a,double b){return std::lerp(a,b,u*u*(3-2*u));};
        // At a fork, blend the compound camber of the bend back to the
        // pit datum. Otherwise the cut through the Peraltada in particular
        // creates a step where the two wheel paths separate.
        const double transition=std::clamp(std::min(std::abs(i-entry-n),std::abs(i-exit))/45.,0.,1.);
        const double bank=.01*mix(l.fall,r.fall)*transition*transition*(3-2*transition);
        const double half=.5*mix(l.width,r.width);
        double contour=crown;
        if (round==3 && i>=1530 && i<=2000) contour=.004;
        if (round==5 || round==3) for (int s:braking)
            contour=std::min(contour,crown*std::clamp(std::abs(i-s-16)/32.,.23,1.));
        road.push_back({half,mix(l.left,r.left),mix(l.right,r.right),bank,contour*transition});
        bends[i]=heading(i-11).cross(heading(i+11));
    }
}

void Circuit::configurePeriod(std::shared_ptr<PeriodCourse> v) {
    using namespace circuit_detail;
    v->prepare(*this);
    const int n=int(base_.size());
    const auto count=cells.size();
    auto& z=layers["height"];
    if (z.empty()) z.resize(count);
    auto& grip=layers["surface"];
    auto& drainage=layers["drainage"];
    grip.assign(count,1);
    drainage.assign(count,.5f);
    apron.assign(count,0);
    timingWidths_.resize(n);
    const auto asphalt=static_cast<std::uint8_t>(DrivingSurface::road);
    const auto wall=static_cast<std::uint8_t>(DrivingSurface::barrier);
    // Replace only the stock fixed-width street wall. Do not grow a barrier
    // through a fork, the adjacent lane of a hairpin or an escape road.
    if (wallGap) std::ranges::replace(cells,wall,std::uint8_t(0));
    std::vector<Pt> normal(n);
    std::vector<std::uint8_t> rails(count),touched(count),fork(count,255);
    // Where the two pavements meet, flatten the pit side of the section
    // progressively across the shared strip. Do not flatten the racing line
    // all the way through long, shallow merges.
    for (const auto p:v->lane) {
        const auto origin=toPixel(p);
        for (int y=std::max(0,origin.y-13);y<=std::min(rows-1,origin.y+13);++y)
            for (int x=std::max(0,origin.x-13);x<=std::min(columns-1,origin.x+13);++x) {
                const auto k=std::size_t(y)*columns+x;
                const double distance=(Pt{.5*x+.25,.5*y+.25}-p).length();
                const auto f=std::clamp((distance-1.6)/4.4,0.,1.);
                fork[k]=std::min(fork[k],std::uint8_t(255*f*f*(3-2*f)));
            }
    }
    for (int i=0;i<n;++i) normal[i]=unit(base_[(i+1)%n]-base_[(i+n-1)%n]).right();
    for (int i=0;i<n;++i) {
        const int j=(i+1)%n;
        const auto& a=v->road[i];
        const auto& b=v->road[j];
        timingWidths_[i]={a.halfWidth,a.halfWidth};
        auto edge=[&](int k,double across){return toPixel(base_[k]+normal[k]*across);};
        const auto p=base_[i],d=base_[j]-p;
        const auto step=d.dot(d);
        const double grade=std::abs(baseElevations_[j]-baseElevations_[i]);
        for (int side:{-1,1}) {
            double radius=a.rail(side),next=b.rail(side);
            const auto r=edge(i,side*radius),s=edge(j,side*next);
            rasterLine(rails,columns,rows,r,s,wall,2);
            if (!wallGap && radius>17 && side*v->bends[i]<.04) {
                const double shoulder=a.halfWidth+std::min(6.,.24*(radius-a.halfWidth));
                const std::array band{edge(i,side*shoulder),edge(j,side*shoulder),
                                      edge(j,side*(next-1.1)),edge(i,side*(radius-1.1))};
                rasterPolygon(apron,columns,rows,band,1);
            }
        }
        const auto origin=toPixel(p);
        for (int y=std::max(0,origin.y-23);y<=std::min(rows-1,origin.y+23);++y)
            for (int x=std::max(0,origin.x-23);x<=std::min(columns-1,origin.x+23);++x) {
                const auto k=std::size_t(y)*columns+x;
                if (touched[k]) continue;
                const auto diff=Pt{.5*x+.25,.5*y+.25}-p;
                const double t=diff.dot(d)/step;
                if (t<-.07 || t>1.07) continue;
                const double across=d.cross(diff)/std::sqrt(step),r=std::abs(across);
                const double half=std::lerp(a.halfWidth,b.halfWidth,t);
                if (r>half+3.5) continue;
                touched[k]=1;
                if (r<=half) {cells[k]=asphalt;pitSurface_[k]=0;}
                if (pitSurface_[k]) continue;
                const double slope=std::lerp(a.bank,b.bank,t);
                const double crown=std::lerp(a.crown,b.crown,t);
                const double fade=std::clamp((half+3.5-r)/3.,0.,1.);
                const double differential=across*slope-crown*across*across/half;
                z[k]+=float(fade*differential*fork[k]/255.);
                if (r>half+.34) continue;
                // Leave the low side of a bank wetter. The camber changes
                // tyre contact through height as well as drainage in rain.
                const auto racingLine=half*.59*std::clamp(v->bends[i]*3.5,-1.,1.);
                const double distance=across-racingLine;
                const double line=std::exp(-distance*distance*.24);
                drainage[k]=float(std::clamp(.38+grade*3+3*std::abs(slope)+crown*4+
                    .11*(1-line)+.62*differential,.23,.86));
                grip[k]=float(.986+.019*line+.004*std::sin(i*.034));
            }
    }
    // The divider follows the branch through bends as well as the straight.
    // Keep an opening at both ends. A thin working apron behind the pit
    // road accommodates jacks, tyres and the garage entrances.
    for (int j=1;j<int(v->length);++j) {
        const auto x=v->width*.5;
        const auto edge=[&](int k,double a){return toPixel(v->point(k,a*v->side));};
        if (j>23 && j<v->length-24) {
            const auto a=v->point(j,0);
            const int k=int(std::round(v->station(j))+n)%n;
            const auto offset=(a-base_[k]).dot(normal[k])*v->side;
            if (offset>v->road[k].halfWidth+x+2.6 && offset< v->road[k].rail(v->side)+x+1.5)
                rasterLine(rails,columns,rows,edge(j-1,-x-1.1),edge(j,-x-1.1),wall,2);
        }
    }
    for (int y=1;y<rows-1;++y) for (int x=1;x<columns-1;++x) {
        const auto k=std::size_t(y)*columns+x;
        if (cells[k]==asphalt) {apron[k]=0;continue;}
        if (rails[k]) {
            // One-cell clearance from the road protects parallel branches
            // at joins, even at subpixel approach angles.
            if (cells[k-1]!=asphalt && cells[k+1]!=asphalt &&
                cells[k-columns]!=asphalt && cells[k+columns]!=asphalt) cells[k]=wall;
            apron[k]=0;
        } else if (apron[k]) {grip[k]=.76f;drainage[k]=.91f;}
    }
    groundCells=cells;
    period=std::move(v);
}
} // namespace df
