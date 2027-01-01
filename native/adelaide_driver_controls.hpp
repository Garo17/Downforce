#pragma once

#include "adelaide_driver_view.hpp"
#include "coachwork_internal.hpp"

namespace df::graphics::adelaide_driver {

inline Matrix leverTurn(const Matrix& rest,float gate)
{
    auto lever=Matrix::rotate(0,.125f*gate);
    lever.move(rest.axis(3)+(lever.axis(2)-Vec{0,0,1})*.113f);
    return lever;
}

// Solve the three projection equations for a point at view depth d. The
// thumb must meet the moving film at the same pixel on every aspect ratio.
inline Vec filmPoint(const Matrix& camera,float phase)
{
    const float pull=peeled(phase),u=.15f-.135f*pull,v=.24f+.03f*pull,d=.212f+.022f*pull;
    auto row=[&](int i){return Vec{camera.m[i][0],camera.m[i][1],camera.m[i][2]};};
    const Vec a=row(0),b=row(1),c=row(3);
    const float det=a.dot(cross(b,c));
    if (std::abs(det)<1.e-7f) return {.27f,-.13f,.75f};
    return (cross(b,c)*(d*(2*u-1)-camera.m[0][3])+cross(c,a)*(d*(2*v-1)-camera.m[1][3])
            +cross(a,b)*(d-camera.m[3][3]))*(1/det);
}
inline void liftFilm(Matrix& hand,const Matrix& camera,float phase,float roll,float rake)
{
    const float withdraw=adelaide::ease((std::min(phase,1-phase)-.05f)/.09f);
    const float lift=adelaide::ease((phase-.14f)/float(adelaide::Visor::pinch-.14))*
                     adelaide::ease((.86f-phase)/float(.86-adelaide::Visor::release));
    auto turn=Matrix::rotate(-.32f*lift,rake-1.16f*lift,std::lerp(roll,-.65f,lift));
    for (int r=0;r<3;++r) turn.m[r][1]*=-1;
    const Vec goal=filmPoint(camera,phase)-transform(turn,{.005f,-.019f,.021f});
    const Vec start=hand.axis(3)-hand.axis(0)*(.073f*withdraw);
    turn.move(start+(goal-start)*lift);
    hand=turn;
}

inline std::array<Matrix,2> cockpitArm(const Matrix& column,float angle,int side,bool paddles,
                                       float reach,float gate,const Matrix& lever,Gesture action,
                                       const Matrix& camera={})
{
    const float roll=side*(paddles ? 13.f:14.f)*std::numbers::pi_v<float>/180-angle;
    auto hand=column*Matrix::rotate(0,0,roll);
    hand.move(hand.axis(3)+hand.axis(1)*(.125f*side));
    for (int row=0;row<3;++row) hand.m[row][1]*=side;
    if (side>0 && reach>0) {
        const float withdraw=adelaide::ease((reach-.12f)/.22f);
        const float approach=adelaide::ease((reach-.34f)/.40f);
        const float lower=adelaide::ease((reach-.64f)/.36f);
        const Vec pulled=hand.axis(3)+(hand.axis(0)*-.074f+hand.axis(1)*.022f)*withdraw;
        const Vec above=lever.axis(3)+Vec{-.066f,.032f,.072f}*(1-lower);
        const float rake=std::atan2(column.m[0][2],column.m[2][2]);
        hand=Matrix::rotate(0,.125f*gate*approach)*Matrix::rotate(.48f*approach,rake*(1-approach),
                                                                 std::lerp(roll,.67f,approach));
        hand.move(pulled+(above-pulled)*approach);
    }
    constexpr Vec cuff{-.065f,.018f,-.022f};
    Vec shoulder{.044f,.125f*side,.584f};
    if (side<0 && action.kind==Gesture::peel)
        liftFilm(hand,camera,action.age,roll,std::atan2(column.m[0][2],column.m[2][2]));
    else if (side<0 && action.weight>0) hand=raisedHand(hand,cuff,action,shoulder,.39f,true);
    const Vec wrist=transform(hand,cuff)+hand.axis(3);
    shoulder.x+=.032f*adelaide::ease(-side*wrist.y/.125f);
    const Vec elbow=elbowFor(shoulder,wrist,.19f,.20f,{0,.10f*side,-1});
    const Vec forward=unit(wrist-elbow),out=unit({-forward.y,forward.x,0}),up=cross(forward,out);
    const Matrix sleeve={{{forward.x,side*out.x,up.x,wrist.x},{forward.y,side*out.y,up.y,wrist.y},
                           {forward.z,side*out.z,up.z,wrist.z},{0,0,0,1}}};
    return {hand,sleeve};
}

namespace paddles {
using coachwork::detail::Builder;
using coachwork::detail::Colour;
using coachwork::detail::pi;
using coachwork::Part;

constexpr float hingeX=.032f,hingeY=.031f;
// First the two upper finger meshes, each with 21 hoops, 16 quads per
// hoop, and 14 triangles on each cap. Both native packers retain this order.
constexpr unsigned upperFingerVertices=2*(21*16*6+2*14*3);

inline Matrix bladePose(const Matrix& wheel,int side,float pull)
{
    auto blade=Matrix::rotate(.05f*std::numbers::pi_v<float>*pull,0);
    blade.move({hingeX,hingeY,0});
    for (float& component:blade.m[1]) component*=side;
    return wheel*blade;
}

inline std::vector<Vertex> mount()
{
    Builder mesh(Part::steering);
    mesh.rod({.005,0,0},{.047,0,0},.013,0x0c0f14,20,.65,true);
    mesh.box({hingeX,0,-.013},{.017,2*hingeY,.017},0x282d35);
    constexpr struct {double bottom,top,radius; Colour finish;} rings[]={
        {-.025,-.016,.008,0x282d35},{-.007,.001,.008,0x282d35},{-.026,.003,.003,0x929aa3},
    };
    for (const double side:{-1.,1.}) for (const auto [bottom,top,radius,finish]:rings)
        mesh.rod({hingeX,side*hingeY,bottom},{hingeX,side*hingeY,top},radius,finish,16,.65,true);
    return mesh.finish().vertices;
}

inline std::vector<Vertex> blade(int side)
{
    using Point=coachwork::detail::Vec;
    Builder mesh(Part::steering);
    mesh.rod({0,0,-.016},{0,0,-.007},.006,0xaf8c59,16,.65,true);
    mesh.box({0,.033,-.0115},{.005,.066,.008},0x282d35);
    mesh.box({0,.065,.003},{.003,.011,.037},0x282d35);
    constexpr std::array<double,3> rows[]={
        {1,93,102},{3,89,106},{9,87,109},{24,87,110},{39,86,107},{55,83,103},{67,81,98},{72,81,95},{75,83,91},
    };
    std::array<Point,8> last{},ring{};
    for (const auto [z,inner,outer]:rows) {
        const auto at=[&](double x,double y) {return Point{x*.001,y*.001-hingeY,z*.001};};
        ring={at(2,inner),at(2,outer),at(-1,outer),at(-2,outer-1),at(-2,outer-2.5),
              at(-2,inner+2.5),at(-2,inner+1),at(-1,inner)};
        if (z==1) mesh.face(0x929aa3,{ring[7],ring[6],ring[3],ring[2],ring[1],ring[0]});
        else {
            const Colour colours[]={0x666f77,0x929aa3,0x737c85,0xe7e9e9,0x929aa3,
                                    z==72 ? 0xffc125u:0x3a414bu,0x929aa3,0xe7e9e9};
            for (std::size_t i=0;i<ring.size();++i) {
                const auto j=(i+ring.size()-1)%ring.size();
                mesh.face(colours[i],{last[j],last[i],ring[i],ring[j]},.46);
            }
        }
        last=ring;
    }
    mesh.face(0x929aa3,{ring[0],ring[1],ring[2],ring[3],ring[6],ring[7]});
    const double y=.094-hingeY;
    mesh.box({-.0023,y,.047},{.0005,.011,.0022},0xfffae1);
    if (side>0) mesh.box({-.0024,y,.047},{.0005,.0022,.011},0xfffae1);
    return mesh.finish().vertices;
}

struct FingerPose {
    static constexpr std::size_t steps=22,sides=16;
    using Point=coachwork::detail::Vec;
    using Row=std::array<Point,sides>;
    std::array<Row,steps> rings;
    std::array<Point,steps> centre{};
    std::array<double,steps> distance{},wrapped{};
    std::array<double,steps-1> length{},direction{};

    explicit FingerPose(unsigned finger)
    {
        const double level=finger ? 9.:28.,width=finger ? 10.3:10.1,curl=finger ? 4.65:4.34;
        constexpr double section[]={0,24,48,55,72,90,116,144,180,216,244,270,288,305,312,336};
        constexpr struct { double fraction,span,depth,lift; } phalanges[]={
            {.10,.78,.76,0},{.16,1.,.98,0},{.30,.98,.96,-.2},{.325,.95,.92,-.4},
            {.36,.90,.87,-.5},{.40,.89,.86,0},{.45,.93,.90,.8},{.48,.94,.91,1.},
            {.51,.91,.87,.8},{.52,.89,.85,.6},{.58,.82,.80,-.5},{.64,.78,.76,-.8},
            {.69,.79,.79,-.1},{.73,.82,.82,.4},{.76,.80,.77,.1},{.77,.78,.74,-.2},
            {.83,.74,.70,-.8},{.88,.71,.67,-1.1},{.92,.67,.61,-1.3},{.96,.56,.49,-1.5},
            {.985,.37,.31,-1.7},{1.,.16,.14,-2.},
        };
        for (std::size_t i=0;i<steps;++i) {
            const auto [fraction,span,depth,lift]=phalanges[i];
            const double gather=.20*std::max(0.,(fraction-.34)/.66),root=36*std::max(0.,.36-fraction);
            for (std::size_t j=0;j<sides;++j) {
                const double t=section[j]*pi/180,cosine=std::cos(t),sine=std::sin(t);
                const double c=cosine*(1+.23*sine*sine),s=sine*(1+.20*cosine*cosine);
                const double radius=11+.91*width+lift+c*width*depth;
                const double z=level*(1-gather)+width*span*s,arc=z/125;
                const double sweep=fraction*curl+(.05-.004*level)*s*span*fraction;
                const double y=radius*std::sin(sweep)+root*(.65+.35*c);
                rings[i][j]={-radius*std::cos(sweep)-(i==0 ? 8.:0.),
                             (125+y)*std::cos(arc)-125,(125+.50*y)*std::sin(arc)};
                centre[i]=centre[i]+rings[i][j]/double(sides);
            }
            const Point across=rings[i][0]-rings[i][8];
            const double angle=std::atan2(-across.x,across.y);
            wrapped[i]=i ? wrapped[i-1]+std::remainder(angle-wrapped[i-1],2*pi):angle;
            if (i) {
                const Point link=centre[i]-centre[i-1];
                length[i-1]=std::hypot(link.x,link.y);
                distance[i]=distance[i-1]+length[i-1];
                const auto bearing=std::atan2(link.y,link.x);
                direction[i-1]=i>1 ? direction[i-2]+std::remainder(bearing-direction[i-2],2*pi):bearing;
            }
        }
    }

    std::array<Row,steps> bend(unsigned finger,double reach,double pull) const
    {
        if (reach<=0) return rings;
        constexpr std::size_t stations[]={0,2,4,7,9,11,13,15,17,18,21};
        constexpr double clear[]={20,13,6,0,-9,-19,-35,-53,-77,-88,-109};
        constexpr double touch[]={8,-7,-18,-33,-45,-55,-77,-96,-104,-106,-115};
        constexpr double squeeze[]={18,2,-10,-34,-54,-74,-89,-98,-104,-106,-115};
        const auto angles=[&](const auto& degrees) {
            std::array<double,steps> headings{};
            std::size_t j=1;
            for (std::size_t i=0;i<steps;++i) {
                if (i>stations[j]) ++j;
                const double a=distance[stations[j-1]],b=distance[stations[j]];
                headings[i]=std::lerp(degrees[j-1],degrees[j],(distance[i]-a)/(b-a))*pi/180;
            }
            return headings;
        };
        const auto raised=angles(clear),ready=angles(touch),full=angles(squeeze);
        const auto chain=[&](const auto& headings) {
            std::array<Point,steps> path{};
            for (std::size_t i=1;i<steps;++i) {
                const double a=headings[i-1];
                path[i]=path[i-1]+Point{std::cos(a),std::sin(a),0}*length[i-1];
            }
            return path;
        };
        std::array<double,steps> turn{};
        std::array<double,steps-1> bearing{};
        Point root{-26.-3*finger,19.+3.5*finger,0};
        if (reach<.5) {
            const double t=2*reach,rise=4*t*(1-t),lift=14*pi/180*rise;
            for (std::size_t i=0;i<steps;++i) turn[i]=std::lerp(wrapped[i],raised[i],t)+lift;
            for (std::size_t i=0;i+1<steps;++i)
                bearing[i]=std::lerp(direction[i],(raised[i]+raised[i+1])*.5,t)+lift;
            root=centre.front()+(root-centre.front())*t+Point{0,7*(1-t)*rise,0};
        } else {
            const double t=2*reach-1;
            auto bent=ready;
            for (std::size_t i=0;i<steps;++i) {
                bent[i]=std::lerp(ready[i],full[i],pull);
                turn[i]=std::lerp(raised[i],bent[i],t);
            }
            std::array<double,steps-1> contact;
            for (std::size_t i=0;i+1<steps;++i) {
                contact[i]=(bent[i]+bent[i+1])*.5;
                bearing[i]=(turn[i]+turn[i+1])*.5;
            }
            const Point pad{34-15*pull+5.82-.35*pull,finger ? -23.5:-22.8-.7*pull,0};
            root=root+(pad-chain(contact)[19]-root)*t;
        }
        const auto centres=chain(bearing);
        auto result=rings;
        for (std::size_t i=0;i<steps;++i) {
            const double angle=turn[i]-wrapped[i],c=std::cos(angle),s=std::sin(angle);
            for (auto& point:result[i]) {
                const auto p=point-centre[i];
                point.x=root.x+centres[i].x+c*p.x-s*p.y;
                point.y=root.y+centres[i].y+s*p.x+c*p.y;
            }
        }
        return result;
    }
};

inline std::vector<Vertex> fingers(double reach,double pull)
{
    using Point=coachwork::detail::Vec;
    Builder mesh(Part::armRight);
    static const std::array profiles{FingerPose(0),FingerPose(1)};
    constexpr std::size_t rows=FingerPose::steps,sides=FingerPose::sides;
    for (unsigned finger=0;finger<2;++finger) {
        const auto rings=profiles[finger].bend(finger,reach,pull);
        std::array<std::array<Point,sides>,rows> normals;
        for (std::size_t i=0;i<rows;++i) for (std::size_t j=0;j<sides;++j) {
            const auto across=rings[i][(j+1)%sides]-rings[i][(j+sides-1)%sides];
            const auto along=rings[std::min(i+1,rows-1)][j]-rings[i ? i-1:0][j];
            normals[i][j]=across.cross(along).unit();
        }
        constexpr Colour leather=0x252838,side=0x202231,grip=0x2d303b,edge=0x42465b,crease=0x1c1e2b;
        for (std::size_t i=1;i<rows;++i) for (std::size_t j=0;j<sides;++j) {
            const std::size_t k=(j+sides-1)%sides;
            const float fabric=i==1 ? -12.f:i==2 ? -10.f:i==3 ? -11.f:0.f;
            const Colour panel=i==9 || i==15 ? crease:leather;
            const Colour seam=panel==crease ? side:edge;
            const Colour material[]={panel,panel,panel,seam,side,side,grip,grip,grip,grip,grip,grip,side,side,seam,panel};
            const bool embroidered=fabric!=0 && (j<3 || j==15 || (j<5 && i!=1));
            mesh.face(embroidered ? 0xffffff:material[j],
                      {rings[i-1][k]*.001,rings[i-1][j]*.001,rings[i][j]*.001,rings[i][k]*.001},
                      embroidered ? fabric:.095f,{normals[i-1][k],normals[i-1][j],normals[i][j],normals[i][k]});
        }
        auto root=rings.front(),tip=rings.back();
        for (auto& p:root) p=p*.001;
        for (auto& p:tip) p=p*.001;
        std::ranges::reverse(root);
        mesh.face(leather,root,.09);
        mesh.face(leather,tip,.09);
    }
    return mesh.finish().vertices;
}

} // namespace paddles
} // namespace df::graphics::adelaide_driver
