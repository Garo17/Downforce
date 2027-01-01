#include "coachwork_internal.hpp"

#include <stdexcept>

namespace df::coachwork {
using namespace detail;

namespace {

struct Rim { int spokes; Colour face, lip, nut; };
constexpr Colour alloy = 0xd4cfc5, cast = 0x24272c;

Rim rimFor(int number)
{
    if (number < 7 || number > 32) throw std::invalid_argument("Unknown DF-89 wheel casting.");
    constexpr Rim five{5,cast,cast,alloy}, six{6,cast,cast,0xbe9051},
        smoke{5,0x3b3f44,0x3b3f44,0xbe9051}, turned{5,cast,alloy,alloy}, yellow{6,cast,0xffcf18,alloy};
    constexpr std::array rims{smoke,five,five,yellow,turned,six,five,six,six,six,five,yellow,six};
    return rims[(number-7)/2];
}

struct Band { double width, radius; Colour colour; double shine; };
using WheelSurface = std::function<Vec(double,double,double)>;

std::vector<Band> profile(double r, bool wet, bool hot, const std::optional<Rim>& rim, bool service)
{
    std::vector<Band> bands;
    if (rim) {
        if (service) bands = {{0,.022/r,cast,.18},{.73,.022/r,0x474a4d,.42}};
        bands.insert(bands.end(),{{.76,.024/r,0x191c20,.25},{.76,.043/r,rim->face,.57},
            {.70,.050/r,0x474a4d,.64},{.40,.054/r,rim->face,.35},
            {.40,.129/r,hot?0xff5912u:0x292a2du,.15},{.50,.139/r,0x0e1116,.23},
            {.82,.150/r,rim->face,.48},{.91,.156/r,rim->lip,.70},{.91,.165/r,rim->lip,.85},
            {.84,.171/r,rim->face,.55},{.89,.60,0x121416,.07},{.978,.71,0x1a1d21,.12},
            {.978,.79,0x222428,.10},{.978,.87,0x222428,.10},{.95,.94,0x1d2023,.10}});
    } else {
        bands = {{.94,.09,black,.1},{.98,.13,brass,.8},{.91,.17,chrome,.95},{.68,.19,gunmetal,.45},
            {.68,.43,hot?0xff5912u:0x242622u,.15},{.86,.49,brass,.75},{.93,.50,0x594325,.45},
            {.96,.54,chrome,.95},{.88,.56,0x746247,.5},{.91,.62,black,.08},{.999,.78,0x222528,.15},
            {.999,.86,wet?0x6dccf6u:0x292d2fu,.12},{.95,.94,0x242729,.09}};
    }
    if (wet) bands.insert(bands.end(),{{.81,.99,0x303a3f,.22},{.65,1,0x374046,.31},
        {.59,.97,black,.05},{.45,.97,black,.05},{.40,1,0x17242b,.09},{.08,1,0x344049,.26},{0,.965,black,.02}});
    else if (rim) bands.insert(bands.end(),{{.895,.973,0x23262a,.11},{.81,.99,0x292b2f,.12},
        {.64,1,0x343639,.13},{0,1,0x303235,.10}});
    else bands.insert(bands.end(),{{.81,.99,0x313436,.09},{.64,1,0x393c3e,.10},
        {.57,.988,0x101618,.02},{.50,.998,0x101618,.02},{.045,.998,0x36393b,.10},{0,.986,0x151a1a,.02}});
    return bands;
}

void df01Details(Builder& mesh, const WheelSurface& point, int side)
{
    const Vec normal{0,double(side),0};
    for (int i = 0; i < 5; ++i) {
        const double a = i*tau/5;
        for (double t : {.24,.076}) {
            const double y = t < .1 ? .004 : 0;
            mesh.face(t < .1 ? 0xf5ce87 : brass,
                      {point((.89+y)*side,.15,a-t),point((.89+y)*side,.15,a+t),
                       point((.87+y)*side,.47,a+.58*t),point((.87+y)*side,.47,a-.58*t)},
                      .6,{normal,normal,normal,normal});
        }
    }
    for (double a : {0.,.12}) {
        mesh.face(0xeec567,{point(side,.782,a),point(side,.782,a+.075),
                           point(side,.85,a+.075),point(side,.85,a)},.2,{normal,normal,normal,normal});
    }
}

struct Stroke { double x0,y0,x1,y1,lean = 0; };

std::span<const Stroke> letters(char c)
{
    static constexpr Stroke s[] = {{0,0,5,1.3},{3.6,1.3,5,2.4},{0,2.4,5,3.6},{0,3.6,1.4,4.7},{0,4.7,5,6}};
    static constexpr Stroke l[] = {{0,0,5,1.3},{0,1.3,1.5,6}};
    static constexpr Stroke i[] = {{1.55,0,3.45,6}};
    static constexpr Stroke letterC[] = {{0,0,5,1.3},{0,1.3,1.4,4.7},{0,4.7,5,6}};
    static constexpr Stroke k[] = {{0,0,1.4,6},{3.5,0,5.2,3,-2.3},{1.2,3,2.9,6,2.3}};
    static constexpr Stroke r[] = {{0,0,1.4,6},{1.4,4.7,5,6},{3.6,3.5,5,4.7},{1.4,2.2,5,3.5},{3.6,0,5.1,2.2,-1.7}};
    static constexpr Stroke a[] = {{0,0,1.4,6,.8},{3.6,0,5,6,-.8},{1.5,4.7,3.5,6},{1.5,1.9,3.5,3.2}};
    static constexpr Stroke n[] = {{0,0,1.4,6},{3.6,0,5,6},{3.6,0,4.8,6,-3.4}};
    switch (c) {
    case 'S': return s;
    case 'L': return l;
    case 'I': return i;
    case 'C': return letterC;
    case 'K': return k;
    case 'R': return r;
    case 'A': return a;
    case 'N': return n;
    default: return {};
    }
}

void sidewall(Builder& mesh, const WheelSurface& point, int side, bool wet)
{
    const Colour paint = wet ? 0x92d7f7 : 0xf2e7ba;
    const std::string_view word = wet ? "RAIN" : "SLICK";
    const double width = 6.1*double(word.size()-1)+3.3;
    const Vec normal{0,double(side),0};
    for (double angle : {0.,pi}) {
        auto draw = [&](double offset, Stroke stroke) {
            auto at = [&](double x,double y) {
                return point(side,.713+.025*y,angle+side*.034*(offset+x+.13*y));
            };
            auto quad = [&](double x0,double y0,double x1,double y1,double lean) {
                mesh.face(paint,{at(x0,y0),at(x1,y0),at(x1+lean,y1),at(x0+lean,y1)},.08,
                          {normal,normal,normal,normal});
            };
            const auto [x0,y0,x1,y1,lean] = stroke;
            if (y1-y0 > 3) {
                const double mid = (y0+y1)/2;
                quad(x0,y0,x1,mid,lean/2);
                quad(x0+lean/2,mid,x1+lean/2,y1,lean/2);
            } else quad(x0,y0,x1,y1,lean);
        };
        double offset = -width/2;
        for (char c : word) {
            const double step = c == 'I' ? 3.3 : 6.1;
            offset -= (6.1-step)/2;
            for (const auto stroke : letters(c)) draw(offset,stroke);
            offset += (6.1+step)/2;
        }
        const double start = -width/2-8;
        for (double x : {start,start+3}) {
            draw(x,{0,0,1.75,3,1.8});
            draw(x,{1.8,3,3.55,6,-1.8});
        }
    }
    mesh.face(0xf2c129,{point(side,.76,1.5),point(side,.76,1.58),
                       point(side,.82,1.58),point(side,.82,1.5)},.1,{normal,normal,normal,normal});
}

void df89Details(Builder& mesh, const WheelSurface& point, int side, double r, bool wet,
                 const Rim& rim, bool servicing)
{
    constexpr std::array<Vec,4> stations{{{.045,.724,.49},{.072,.657,.23},{.119,.617,.123},{.149,.651,.168}}};
    constexpr std::array<std::array<double,2>,6> section{{{-1,.14},{-1,.026},{-.8,0},{.8,0},{1,.026},{1,.14}}};
    const std::array<Colour,5> shades{0x171b20,0x53575c,rim.face,0x53575c,0x171b20};
    auto oriented = [&](Colour colour, auto p, double shine) {
        if (side < 0) std::reverse(p.begin(),p.end());
        mesh.face(colour,p,shine);
    };
    for (int i = 0; i < rim.spokes; ++i) {
        std::array<Vec,6> previous{};
        const double angle = i*tau/rim.spokes;
        for (std::size_t j = 0; j < stations.size(); ++j) {
            const auto [radius,depth,half] = stations[j];
            const double width = half*6/rim.spokes;
            std::array<Vec,6> row{};
            for (std::size_t k = 0; k < section.size(); ++k) {
                const auto [offset,recess] = section[k];
                row[k] = point(side*(depth-recess),radius/r,angle+width*offset);
            }
            if (j) for (std::size_t k = 0; k < shades.size(); ++k)
                oriented(shades[k],std::array{previous[k],row[k],row[k+1],previous[k+1]},.62);
            previous = row;
        }
    }
    const double angle = pi/rim.spokes;
    auto valve = [&](double radius,double depth) { return point(side*depth,radius/r,angle); };
    const auto stem = valve(.148,.646), shoulder = valve(.139,.717), tip = valve(.127,.808);
    mesh.rod(stem,shoulder,.008,0x888684,6,.65,true);
    mesh.rod(shoulder,tip,.005,alloy,6,.65,true);
    if (!servicing) {
        mesh.rod(point(side*.70,0,0),point(side*.868,0,0),.034,rim.nut,6,.65,true);
        mesh.rod(point(side*.868,0,0),point(side*.936,0,0),.021,0x87735c,10,.65,true);
        std::array<Vec,10> disc{};
        for (int i = 0; i < 10; ++i) disc[i] = point(side*.94,.016/r,i*tau/10);
        oriented(0x090a0d,disc,.08);
    }
    sidewall(mesh,point,side,wet);
}

} // namespace

float tyreHalfWidth(bool front, bool df89)
{
    return df89 ? (front ? .15f : .20f) : (front ? .112f : .16f);
}

std::array<Axle,4> restAxles()
{
    std::array<Axle,4> result;
    for (std::size_t i = 0; i < result.size(); ++i)
        result[i].translation = {i < 2 ? 1.42f : -1.03f,i%2 ? .72f : -.72f,i < 2 ? .306f : .344f};
    return result;
}

Mesh wheel(const Spec& spec, int corner, bool wet, bool punctured, bool hot, bool servicing)
{
    if (corner < 0 || corner > 3) throw std::invalid_argument("Unknown wheel corner.");
    const bool front = corner < 2;
    const auto part = static_cast<Part>(static_cast<int>(Part::wheelFL)+corner);
    Builder mesh(part,vec(restAxles()[corner].translation));
    const double r = front ? .306 : .344;
    const double w = spec.df89 ? (front ? .150 : .200) : (front ? .112 : .160);
    const auto rim = spec.df89 ? std::optional<Rim>(rimFor(spec.number)) : std::nullopt;
    const auto bands = profile(r,wet,hot,rim,servicing);
    auto point = [&](double y,double radius,double angle) {
        if (punctured && radius > .56) {
            const double flare = spec.df89 ? .28 : .33;
            y *= 1+flare*std::sin(pi*(radius-.56)/.50)*(1+.24*std::cos(9*angle));
            radius = .56+.25*(radius-.56);
        }
        return Vec{std::sin(angle)*r*radius,w*y,std::cos(angle)*r*radius};
    };
    const int sectors = spec.df89 ? 64 : 32;
    for (const int side : {-1,1}) {
        for (std::size_t j = 1; j < bands.size(); ++j) {
            const auto a = bands[j-1], b = bands[j];
            const auto [nr,ny,zero] = Vec{(a.width-b.width)*w,side*(b.radius-a.radius)*r,0}.unit();
            auto normal = [=](double angle) { return Vec{nr*std::sin(angle),ny,nr*std::cos(angle)}; };
            for (int i = 0; i < sectors; ++i) {
                const double t = i*tau/sectors, u = (i+1)*tau/sectors;
                mesh.face(b.colour,{point(a.width*side,a.radius,t),point(b.width*side,b.radius,t),
                                   point(b.width*side,b.radius,u),point(a.width*side,a.radius,u)},
                          b.shine,{normal(t),normal(t),normal(u),normal(u)});
            }
        }
        if (rim) {
            df89Details(mesh,point,side,r,wet,*rim,servicing);
            if (!wet) continue;
        } else df01Details(mesh,point,side);
        const int cuts = wet ? 24 : 18;
        for (int i = 0; i < cuts; ++i) {
            const double a = i*tau/cuts;
            const Vec n{std::sin(a),0,std::cos(a)};
            if (wet) {
                for (const auto [y0,y1,shift] : {Vec{.08,.40,0},Vec{.65,.81,.11}}) {
                    auto at = [&](double y,double t) { return point(side*y,y < .81 ? 1.001 : .991,a+shift+t); };
                    mesh.face(0x060e11,{at(y0,0),at(y1,.084),at(y1,.177),at(y0,.093)},.01,{n,n,n,n});
                }
            } else mesh.face(0x151919,{point(side*.088,1,a),point(side*.48,1,a+.06),
                                     point(side*.48,1,a+.11),point(side*.088,1,a+.05)},.04,{n,n,n,n});
        }
    }
    if (!rim) mesh.rod({0,-.96*w,0},{0,.96*w,0},.098*r,steel,6,.65,true);
    auto result = mesh.finish();
    result.axis = {0,1,0};
    return result;
}

} // namespace df::coachwork
