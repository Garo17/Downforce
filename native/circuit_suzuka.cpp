#include "circuit_raster.hpp"

namespace df {
namespace {

// Distances from the 1989 timing line. The lateral distances are measured
// from the centreline, with a positive crossfall rising to the driver's right.
// These are reconstruction control points, not a modern resurfacing survey.
struct Section {
    double s, width, leftRail, rightRail, crossfall;
};
constexpr Section sections[]{
    {   0,13.5,12, 9, 0}, { 214,13.5,14, 9, 0}, { 239,13,15,8.7,0},
    { 310,13,17,15,-.004}, { 420,13,24,14,-.018}, { 540,12,32,12,-.035},
    { 680,12,33,13,-.031}, { 780,12,26,15,-.01}, { 865,12,16,18, .012},
    { 935,12,12,24, .028}, {1040,11.5,21,13,-.015}, {1130,11.5,17,15,.004},
    {1220,11.5,11,22,.023}, {1310,11.5,17,13,.014}, {1385,11.5,20,12,.012},
    {1470,11.5,14,16,.016}, {1610,12,13,26,.034}, {1810,12,15,24,.026},
    {1920,12,16,19,.006}, {2040,11.5,17,13,0}, {2125,11,28,12,-.023},
    {2200,11,22,13,-.01}, {2285,11,24,11,-.021}, {2330,11,13,10,0},
    {2369,11, 9, 9,0}, {2420,11,14,12,0}, {2510,11,15,12,-.004},
    {2600,11.5,20,11,-.022}, {2680,12,13,22,.006}, {2745,12,11,29,.03},
    {2810,12,12,21,.019}, {2930,11.5,16,15,-.013}, {3030,11.5,22,13,-.03},
    {3300,11.5,23,14,-.024}, {3490,11.5,16,16,0}, {3650,12,15,31,.025},
    {3740,12,14,27,.012}, {3825,12,13,33,.022}, {3930,12,14,26,.014},
    {4070,12,15,15,0}, {4400,12,14,13,0}, {4650,11.5,13,13,0},
    {4746,11, 6, 6,0}, {4800,11, 6, 6,0}, {4840,11.5,12,20,.012},
    {4910,12,15,28,.033}, {5020,12,15,23,.01}, {5170,12,16,17,0},
    {5250,12,24,11,-.016}, {5320,12,12,24,.018}, {5420,12,14,17,-.015},
    {5535,12,19,9,-.02}, {5660,13.5,17,9,0}, {5750,13.5,12,9,0},
    {5859,13.5,12,9,0}
};
Section section(int station)
{
    station=(station%5859+5859)%5859;
    const auto b=std::ranges::upper_bound(sections,double(station),{},&Section::s);
    const auto a=b-1;
    const auto t=(station-a->s)/(b->s-a->s);
    const auto blend=[&](double x,double y){return std::lerp(x,y,t*t*(3-2*t));};
    return {double(station),blend(a->width,b->width),blend(a->leftRail,b->leftRail),
            blend(a->rightRail,b->rightRail),blend(a->crossfall,b->crossfall)};
}

} // namespace

std::array<double,2> Circuit::suzukaWalls(int station)
{
    const auto s=section(station);
    return {s.leftRail,s.rightRail};
}

bool Circuit::suzuka() const
{
    return name=="Suzuka 1989" && base_.size()==5859 && decks.size()==1 && !pitSurface_.empty()
        && designHalfWidth==5.5 && layers.contains("height")
        && (base_[4773]-decks.front().center).length()<1 && (base_[2369]-decks.front().center).length()<1;
}

void Circuit::configureSuzuka()
{
    using circuit_detail::toPixel;
    constexpr auto road=static_cast<std::uint8_t>(DrivingSurface::road);
    constexpr auto wall=static_cast<std::uint8_t>(DrivingSurface::barrier);
    const auto n=int(base_.size());
    auto& z=layers.at("height");
    auto& grip=layers["surface"];
    auto& drainage=layers["drainage"];
    grip.assign(cells.size(),1);
    drainage.assign(cells.size(),.5f);
    apron.assign(cells.size(),0);
    timingWidths_.resize(n);
    std::vector<std::uint8_t> rails(cells.size());
    std::vector<CircuitPoint> normal(n);
    // Carry the asphalt one metre under each ramp. Rounding the raster
    // cut and testing the exact deck plane otherwise leave a fraction of
    // a cell of grass at the join, especially on the approach to 130R.
    const auto& deck=decks.front();
    for (const double end:{-deck.extent(),deck.extent()}) {
        const auto corner=[&](double s,int side) {return toPixel(deck.point(end+s,side*deck.halfWidth));};
        const std::array join{corner(-1,-1),corner(-1,1),corner(1,1),corner(1,-1)};
        circuit_detail::rasterPolygon(groundCells,columns,rows,join,road);
        circuit_detail::rasterPolygon(cells,columns,rows,join,road);
    }
    for (int i=0;i<n;++i) {
        const auto chord=base_[(i+1)%n]-base_[(i+n-1)%n];
        normal[i]=chord.right()*(1/chord.length());
    }

    // Widen the grid and braking areas, and keep the pit mask separate.
    // Apply camber once per contact cell, leaving both crossing levels flat.
    std::vector<std::uint8_t> treated(cells.size());
    for (int i=0;i<n;++i) {
        const int j=(i+1)%n;
        const auto a=section(i),b=section(j);
        const auto p=base_[i],q=base_[j];
        const auto edge=[&](int k,double r){return toPixel(base_[k]+normal[k]*r);};
        timingWidths_[i]={a.width*.5,a.width*.5};
        for (int side:{-1,1}) {
            const auto r=side<0?a.leftRail:a.rightRail;
            const auto next=side<0?b.leftRail:b.rightRail;
            // The pit wall ends at the fork. The crossover has its own
            // elevated Armco, independent of the lower road's barriers.
            if (!(side>0 && ((i>=233 && i<302) || (i>=5475 && i<5552))) &&
                std::abs(i-4773)>26)
                circuit_detail::rasterLine(rails,columns,rows,edge(i,side*r),edge(j,side*next),wall,3);
            if (std::min(r,next)>17 && side*a.crossfall<.01) {
                const std::array patch{edge(i,side*9),edge(j,side*9),edge(j,side*(next-1)),edge(i,side*(r-1))};
                circuit_detail::rasterPolygon(apron,columns,rows,patch,1);
            }
        }
        if (std::abs(i-4773)<31 || std::abs(i-2369)<16) continue;
        const auto origin=toPixel(p);
        const auto axis=q-p;
        const double step2=axis.dot(axis);
        const double crown=std::min(1.,(std::abs(i-4773)-30)/18.)*std::min(1.,(std::abs(i-2369)-15)/20.);
        const double grade=std::abs(baseElevations_[j]-baseElevations_[i]);
        for (int y=std::max(0,origin.y-21);y<=std::min(rows-1,origin.y+21);++y)
            for (int x=std::max(0,origin.x-21);x<=std::min(columns-1,origin.x+21);++x) {
                const auto k=std::size_t(y)*columns+x;
                if (treated[k]) continue;
                const auto delta=CircuitPoint{(x+.5)/cellsPerMetre,(y+.5)/cellsPerMetre}-p;
                const double t=axis.dot(delta)/step2;
                if (t<-.45 || t>1.45) continue;
                const auto across=axis.cross(delta)/std::sqrt(step2);
                const auto distance=std::abs(across);
                if (distance>9.5) continue;
                treated[k]=1;
                const double radius=.5*std::lerp(a.width,b.width,t);
                if (distance<=radius) {
                    cells[k]=groundCells[k]=road;
                    pitSurface_[k]=0;
                }
                if (pitSurface_[k]) continue;
                const auto bank=std::lerp(a.crossfall,b.crossfall,t);
                const auto fade=std::clamp((9.5-distance)/2.5,0.,1.);
                z[k]+=float(fade*(across*bank-.004*crown*across*across/radius));
                if (distance<=radius+.35) {
                    const auto rubber=std::exp(-.12*across*across);
                    grip[k]=float(.981+.023*rubber+.004*std::sin(i*.037));
                    drainage[k]=float(std::clamp(.36+grade*3+std::abs(bank)*5+.11*(1-rubber),.22,.84));
                }
            }
    }
    for (std::size_t k=0;k<cells.size();++k) {
        // A line of Armco continues under the bridge. Only the upper
        // asphalt covers it on the flattened map.
        if (rails[k] && groundCells[k]!=road) groundCells[k]=wall;
        if (cells[k]==road) {apron[k]=0; continue;}
        if (rails[k]) cells[k]=wall;
        else if (apron[k]) {grip[k]=.78f;drainage[k]=.92f;}
    }
}

} // namespace df
