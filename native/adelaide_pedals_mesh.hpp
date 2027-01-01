#pragma once

#include "coachwork_internal.hpp"

namespace df::adelaide::pedal_mesh {
using coachwork::detail::Builder;
using coachwork::detail::circle;
using coachwork::detail::Colour;
using coachwork::detail::pi;
using coachwork::detail::Vec;
using coachwork::Part;
using coachwork::Vertex;

constexpr std::array<float,3> manual{-.105f,-.005f,.099f},paddles{0,-.076f,.076f};
constexpr float thighLength=.419f,shinLength=.423f;
constexpr Colour ink=0x111620,alloy=0xb8c0c6,steel=0x505966,gold=0xba8f54;
constexpr float carbon=-1,cloth=-10,piping=-11,knit=-13;
constexpr Colour ivory=0xf8efd9,leather=0x252838,pad=0x3c4054,seam=0x141622;

inline std::vector<Vertex> pushrod()
{
    Builder mesh(Part::driver);
    mesh.rod({0,0,0},{1,0,0},.006,alloy,12,.8);
    return mesh.finish().vertices;
}

inline std::vector<Vertex> pedal(unsigned index,bool wide=false)
{
    Builder mesh(Part::driver);
    const double half=index==0 ? .036:index==2 ? .033:wide ? .048:.039;
    const double bottom=index==2 ? .065:.121,top=.257;
    constexpr Colour stripe[]={0xf5bd45,0xe65038,0x48c6af};
    mesh.rod({.015,-.025,0},{.015,.025,0},.011,steel,6,.65,true);
    mesh.box({.014,0,.097},{.018,.022,.194},steel);
    mesh.box({.016,0,.166},{.020,.035,.067},ink);
    mesh.rod({.021,-.021,.153},{.021,.021,.153},.008,gold,6,.65,true);
    std::array<Vec,16> last{},ring{};
    constexpr struct {double x,cut; Colour colour;} cuts[]={
        {.012,.002,steel},{.004,0,steel},{.001,.002,0xe0e5e9},
    };
    for (const auto [x,cut,colour]:cuts) {
        constexpr double bevel=.009;
        std::size_t n=0;
        for (const auto corner:{std::array{1.,top-cut},std::array{-1.,top-cut},
                                std::array{-1.,bottom+cut},std::array{1.,bottom+cut}}) {
            const auto [side,z]=corner;
            const double direction=n<8 ? 1.:-1.;
            for (int i=0;i<4;++i) {
                const double a=(side==direction ? i:3-i)*pi/6;
                ring[n++]={x,side*(half-cut-bevel+bevel*std::cos(a)),z+direction*bevel*(std::sin(a)-1)};
            }
        }
        if (x==.012) mesh.face(colour,ring);
        else for (std::size_t i=0;i<ring.size();++i) {
            const auto j=(i+ring.size()-1)%ring.size();
            mesh.face(colour,{last[j],last[i],ring[i],ring[j]},.52);
        }
        last=ring;
    }
    std::ranges::reverse(ring);
    mesh.face(alloy,ring,.39);
    mesh.box({.0005,0,top-.012},{.001,2*half-.015,.007},stripe[index]);
    for (int row=0;row<(index==2 ? 7:5);++row) for (const double y:{-half+.012,0.,half-.012}) {
        const double z=top-.029-row*.020;
        mesh.rod({.002,y,z},{.0006,y,z},.0062,steel,10,.65,true);
        mesh.rod({.002,y,z},{.0002,y,z},.0045,ink,10,.65,true);
    }
    return mesh.finish().vertices;
}

inline std::vector<Vertex> tub(bool paddleShift)
{
    Builder mesh(Part::driver);
    for (double side:{-1.,1.}) {
        std::array<Vec,6> last{};
        constexpr std::array<double,2> sections[]={{.15,.242},{.68,.224},{1.04,.199},{1.19,.188}};
        for (const auto [x,width]:sections) {
            const std::array<Vec,6> section{{
                {x,0,.078},{x,side*(width-.04),.078},{x,side*(width-.003),.115},
                {x,side*width,.380},{x,side*(width-.025),.433},{x,side*(width-.025),.73},
            }};
            if (x>.15) for (std::size_t i=1;i<section.size();++i)
                mesh.face(0x323b48,{last[i-1],section[i-1],section[i],last[i]},carbon);
            last=section;
        }
        constexpr struct { double z,radius; Colour colour; } pipes[]={{.290,.007,ink},{.266,.004,alloy}};
        for (const auto [z,r,colour]:pipes) {
            const auto at=[&](double x) {return Vec{x,(.238-.055*x)*side,z};};
            mesh.rod(at(.50),at(1.17),r,colour,10,.65,true);
            mesh.rod(at(1.112),at(1.145),.011,gold,10,.65,true);
        }
        for (const double x:{.73,.88,1.046})
            mesh.box({x,(.238-.055*x)*side,.278},{.017,.023,.046},steel);
        mesh.rod({.51,.214*side,.365},{1.18,.182*side,.365},.006,0xc0c7cd);
    }
    mesh.box({1.197,0,.402},{.020,.418,.665},0x202630,carbon);
    mesh.box({1.17,0,.294},{.026,.338,.260},0x39414c);
    mesh.box({1.155,0,.285},{.012,.310,.215},0x242c37);
    for (const double z:{.330,.357}) mesh.box({1.145,0,z},{.008,.303,.007},steel);
    for (const double z:{.181,.405}) for (const double y:{-.156,-.055,.055,.156}) {
        mesh.rod({1.158,y,z},{1.156,y,z},.0039,0x0c1016,12,.65,true);
        mesh.rod({1.158,y,z},{1.155,y,z},.0032,0xa6afb6,12,.65,true);
        mesh.rod({1.158,y,z},{1.1547,y,z},.0017,0x303643,6,.65,true);
    }
    mesh.box({.885,0,.086},{.503,.318,.013},0x606975,.48);
    mesh.box({.880,0,.096},{.203,.306,.017},0x343b44);
    for (int i=-8;i<=8;++i) mesh.box({.88,i*.0178,.105},{.201,.007,.002},0x151a21);
    for (unsigned i=paddleShift ? 1:0;i<3;++i) {
        const double y=(paddleShift ? paddles:manual)[i];
        constexpr struct {double radius,x; Colour colour;} cylinders[]={
            {.042,1.144,steel},{.035,1.124,ink},{.019,1.115,gold},
        };
        for (const auto [radius,x,colour]:cylinders)
            mesh.rod({1.152,y,.251},{x,y,.251},radius,colour,16,.65,true);
        for (const double side:{-1.,1.})
            mesh.box({1.016,y+side*.030,.102},{.046,.010,.025},alloy);
        mesh.rod({1.016,y-.038,.101},{1.016,y+.038,.101},.006,gold,6,.65,true);
    }
    return mesh.finish().vertices;
}

struct Fabric {
    Colour colour;
    float finish=.095f;
};
constexpr Fabric suit{0xffffff,cloth},trim{0xffffff,piping},cuff{0xffffff,knit},stitch{seam};

template<std::size_t N>
struct Sewing {
    using Ring=std::array<Vec,N>;
    using Strip=std::array<Fabric,N>;
    std::vector<Ring> rings;
    std::vector<Strip> strips;
    std::vector<std::array<double,2>> section=circle(int(N));

    void sew(Builder& mesh) const
    {
        std::vector<Ring> normals(rings.size());
        for (std::size_t i=0;i<rings.size();++i) for (std::size_t j=0;j<N;++j) {
            const Vec across=rings[i][(j+1)%N]-rings[i][(j+N-1)%N];
            const Vec ahead=rings[std::min(i+1,rings.size()-1)][j]-rings[i ? i-1:0][j];
            normals[i][j]=across.cross(ahead).unit();
        }
        for (std::size_t i=1;i<rings.size();++i) for (std::size_t j=0;j<N;++j) {
            const auto k=(j+N-1)%N;
            const auto [colour,finish]=strips[i][j];
            mesh.face(colour,{rings[i-1][k]*.001,rings[i-1][j]*.001,rings[i][j]*.001,rings[i][k]*.001},
                      finish,{normals[i-1][k],normals[i-1][j],normals[i][j],normals[i][k]});
        }
        auto a=rings.front(),b=rings.back();
        for (auto& p:a) p=p*.001;
        for (auto& p:b) p=p*.001;
        std::ranges::reverse(a);
        mesh.face(leather,a,.09);
        mesh.face(leather,b,.09);
    }
};

inline std::vector<Vertex> leg(bool upper)
{
    struct Fold {double x,width,height; Fabric material;};
    constexpr Fold knee[]={
        {-35,70,63,suit},{50,75,70,suit},{173,71,69,suit},{275,67,66,suit},{305,69,67,suit},
        {319,63,62,suit},{335,65,65,suit},{351,60,62,suit},{357,59,61,stitch},{362,59,61,{ivory}},
        {385,61,62,{leather}},{410,60,62,{pad}},{440,57,58,{pad}},{461,44,43,{leather}},
        {474,24,24,{leather}},{478,8,8,{leather}},
    };
    constexpr Fold shin[]={
        {-23,48,48,{leather}},{22,57,58,{leather}},{49,55,57,{leather}},{52,54,56,{ivory}},
        {57,54,56,stitch},{72,59,59,suit},{83,55,56,suit},{102,59,60,suit},{144,60,61,suit},
        {207,53,54,suit},{251,48,50,suit},{275,50,52,suit},{288,46,48,suit},{308,48,47,suit},
        {322,43,45,suit},{332,45,46,suit},{340,41,42,suit},{345,41,42,stitch},{351,40,41,{ivory}},
        {362,39,39,trim},{365,37,37,stitch},{423,31,32,cuff},
    };
    Sewing<40> pattern;
    const std::span<const Fold> folds=upper ? std::span<const Fold>(knee):std::span<const Fold>(shin);
    for (const auto [x,width,height,material]:folds) {
        auto& ring=pattern.rings.emplace_back();
        auto& strip=pattern.strips.emplace_back();
        for (std::size_t j=0;j<ring.size();++j) {
            const auto [c,s]=pattern.section[j];
            const bool fabric=material.finish==cloth;
            const double fold=fabric ? 1.7*std::sin(.067*x+j*.94):0;
            ring[j]={x+1.5*fold,(width+fold)*c,(height+fold)*s};
            const bool stripe=fabric && ((j>=5 && j<=7) || (j>=14 && j<=16));
            strip[j]=!stripe ? material:(j==6 || j==15) ? trim:Fabric{ivory};
        }
    }
    Builder mesh(Part::driver);
    pattern.sew(mesh);
    return mesh.finish().vertices;
}

inline std::vector<Vertex> boot()
{
    Builder mesh(Part::driver);
    Sewing<32> pattern;
    constexpr struct {double z,width,depth,rocker; Fabric material;} shoe[]={
        {0,16,61,17,stitch},{4,27,84,7,stitch},{13,34,108,2,{leather}},{32,38,121,0,{leather}},
        {59,39,122,0,suit},{82,40,117,2,suit},{97,39,107,4,trim},{104,39,103,4,{ivory}},
        {110,39,100,4,stitch},{121,40,94,3,suit},{155,45,77,0,suit},{179,46,66,0,suit},
        {188,46,62,0,{ivory}},{193,46,61,0,trim},{209,45,58,0,{leather}},{222,41,55,3,{leather}},
        {224,40,54,4,stitch},{234,34,51,7,{pad}},{243,22,45,13,{pad}},{247,8,37,22,{pad}},
    };
    for (const auto [z,width,depth,rocker,material]:shoe) {
        auto& ring=pattern.rings.emplace_back();
        auto& strip=pattern.strips.emplace_back();
        for (std::size_t j=0;j<ring.size();++j) {
            const auto [c,s]=pattern.section[j];
            const double tread=z==0 || z==247 ? 1.:.84;
            const double x=-rocker-(depth-rocker)*std::max(0.,(tread-c)/(1+tread));
            ring[j]={x,width*s,z};
            const auto edge=std::min(j,33-j);
            if (z>110 && z<=188 && edge>=7 && edge<=14)
                strip[j]=edge==13 ? stitch:Fabric{leather};
            else strip[j]=edge<=5 ? stitch:edge==6 ? Fabric{ivory}:material;
        }
    }
    pattern.sew(mesh);
    pattern.rings.clear(); pattern.strips.clear();
    constexpr struct {double x,r; Fabric material;} collar[]={
        {-150,36,stitch},{-146,40,{leather}},{-142,42,{ivory}},{-138,43,stitch},
        {-115,44,{leather}},{-112,44,trim},{-107,43,{ivory}},{-91,41,{leather}},{-70,37,suit},
    };
    for (const auto [x,r,material]:collar) {
        auto& ring=pattern.rings.emplace_back();
        for (std::size_t j=0;j<ring.size();++j)
            ring[j]={x,r*pattern.section[j][0],63+r*pattern.section[j][1]};
        pattern.strips.emplace_back().fill(material);
    }
    pattern.sew(mesh);
    // Raised DF stencil on the ankle collar.
    constexpr std::array<double,4> label[]={
        {0,0,1.4,6},{1.4,0,4.3,1.3},{1.4,4.7,4.3,6},{3.6,1.3,5,4.7},
        {6,0,7.4,6},{7.4,2.4,10.4,3.6},{7.4,4.7,11,6},
    };
    const auto mark=[](double x,double y) {
        const double u=(x+.12*(y-3))/11-.5,v=y/6-.5;
        return Vec{-.126+v*.014,u*.028,.108};
    };
    for (const auto [x0,y0,x1,y1]:label)
        mesh.face(ivory,{mark(x0,y0),mark(x1,y0),mark(x1,y1),mark(x0,y1)},.37,
                  {{0,0,1},{0,0,1},{0,0,1},{0,0,1}});
    const auto lace=[](double y,double z) {return Vec{-.156+.5*z+14*y*y,y,z};};
    for (int i=0;i<6;++i) for (const double side:{-1.,1.}) {
        const double z=.112+i*.012;
        const Vec eye=lace(side*.019,z);
        mesh.ball(eye,{.0025,.004,.004},seam,.45,8,4);
        mesh.ball({eye.x-.001,eye.y,z},{.0018,.003,.003},0xaeb2b9,.45,8,4);
        if (i<5) {
            const Vec cross=lace(0,z+.006);
            mesh.rod(eye,cross,.0016,ivory,6,.1);
            mesh.rod(cross,lace(-side*.019,z+.012),.0016,ivory,6,.1);
        }
    }
    return mesh.finish().vertices;
}

} // namespace df::adelaide::pedal_mesh
