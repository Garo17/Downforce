#include "collision.hpp"

#include <algorithm>
#include <numbers>

namespace df::collision {
namespace {
using Vec=CircuitPoint;
constexpr double length=2.05,width=.88,offset=.35;
struct Box {
    Vec axis,side,center;
    explicit Box(const Car& car) : axis{std::cos(car.heading),std::sin(car.heading)},
        side(axis.right()),center(Vec{car.x,car.y}+axis*offset) {}
    double radius(Vec n) const { return length*std::abs(axis.dot(n))+width*std::abs(side.dot(n)); }
};

void impact(Car& car,double closing,Vec arm,bool wall,double slide)
{
    if (closing<0) return;
    const Vec axis{std::cos(car.heading),std::sin(car.heading)};
    if (wall) car.wallImpact=std::max(car.wallImpact,closing);
    if (closing>car.impact) {
        car.impact=closing;
        car.impactAlong=arm.dot(axis);
        car.impactAcross=axis.cross(arm);
        car.impactFromWall=wall;
    }
    car.scrape=std::max(car.scrape,std::abs(slide));
}

double freeSpace(const Circuit* circuit,const Car& c,Vec direction,double distance)
{
    if (!circuit) return distance;
    const auto walls=circuit->wallsNear(c.x,c.y,2.6+distance,c.z);
    if (walls.empty()) return distance;
    auto blocked=[&](double d) {
        return overlap(c.x+d*direction.x,c.y+d*direction.y,c.heading,walls).has_value();
    };
    double safe=0;
    while (safe<distance) {
        double end=std::min(distance,safe+.2);
        if (blocked(end)) {
            for (int k=0;k<12;++k) {
                const double middle=(safe+end)*.5;
                if (blocked(middle)) end=middle; else safe=middle;
            }
            break;
        }
        safe=end;
    }
    return safe;
}

double impulse(Body a,Body b,Vec first,Vec second,Vec normal,std::optional<double> friction={})
{
    const auto leverA=first.cross(normal),leverB=second.cross(normal);
    const Vec relative{a.vx-b.vx,a.vy-b.vy};
    const double closing=relative.dot(normal)+a.yaw*leverA-b.yaw*leverB;
    const double inverse=1/a.mass+1/b.mass+leverA*leverA/a.inertia+leverB*leverB/b.inertia;
    double j=0;
    if (friction) j=std::clamp(closing/inverse,-*friction,*friction);
    else {
        const double slide=normal.cross(relative)+a.yaw*first.dot(normal)-b.yaw*second.dot(normal);
        impact(a.car,closing,first,false,slide);
        impact(b.car,closing,second,false,slide);
        j=std::max(0.,closing)*(closing>1 ? 1.12 : 1.)/inverse;
    }
    const auto apply=[&](Body body,double amount,double lever) {
        body.vx+=amount*normal.x/body.mass;
        body.vy+=amount*normal.y/body.mass;
        body.yaw=std::clamp(body.yaw+amount*lever/body.inertia,-3.,3.);
    };
    if (j) { apply(a,-j,leverA); apply(b,j,leverB); }
    return j;
}
} // namespace

std::optional<Hit> overlap(double x,double y,double heading,WallCells walls)
{
    const Vec axis{std::cos(heading),std::sin(heading)},side=axis.right();
    const auto center=Vec{x,y}+axis*offset;
    const double rx=.25+std::abs(axis.x)*length+std::abs(axis.y)*width;
    const double ry=.25+std::abs(axis.y)*length+std::abs(axis.x)*width;
    const double halfPixel=.25*(std::abs(axis.x)+std::abs(axis.y));
    constexpr double margin=.02;
    Hit best{};
    std::vector<Hit> candidates;
    for (auto cell:walls) {
        auto d=center-cell;
        if (std::abs(d.x)>=rx+margin || std::abs(d.y)>=ry+margin) continue;
        const auto u=axis.dot(d),v=side.dot(d);
        if (std::abs(u)>=length+halfPixel+margin || std::abs(v)>=width+halfPixel+margin) continue;
        Hit patch{rx-std::abs(d.x),{d.x<0 ? -1. : 1.,0},d};
        auto nearer=[&](double reach,Vec normal,double projection) {
            const double gap=reach-std::abs(projection);
            if (gap<patch.depth) patch={gap,projection<0 ? normal*(-1) : normal,d};
        };
        nearer(ry,{0,1},d.y);
        nearer(length+halfPixel,axis,u);
        nearer(width+halfPixel,side,v);
        if (patch.depth>best.depth) best=patch;
        candidates.push_back(patch);
    }
    if (best.depth<=0) return {};
    Vec sum{};
    int count=0;
    for (const auto& p:candidates) if (best.depth-p.depth<=margin && best.normal.dot(p.normal)>.99) {
        sum=sum-p.arm;
        ++count;
    }
    best.arm=axis*(offset+std::clamp(sum.dot(axis)/count,-length,length))
             +side*std::clamp(sum.dot(side)/count,-width,width);
    return best;
}

bool clear(const Circuit& circuit,const Car& car,double clearance)
{
    const auto walls=circuit.wallsNear(car.x,car.y,2.6+clearance,car.z);
    if (walls.empty()) return true;
    if (overlap(car.x,car.y,car.heading,walls)) return false;
    if (!clearance) return true;
    const Box box(car);
    const auto tooClose=[&](Vec distance,double x,double y) {
        const double a=std::max(0.,std::abs(distance.x)-x),b=std::max(0.,std::abs(distance.y)-y);
        return a*a+b*b<clearance*clearance-1e-12;
    };
    for (auto cell:walls) {
        const auto d=box.center-cell;
        for (double i:{-1.,1.}) for (double j:{-1.,1.}) {
            const auto corner=d+Vec{i*.25,j*.25};
            if (tooClose({corner.dot(box.axis),corner.dot(box.side)},length,width)
                || tooClose(d+box.axis*(i*length)+box.side*(j*width),.25,.25)) return false;
        }
    }
    return true;
}

void move(const Circuit& circuit,Body body,double dt)
{
    auto& car=body.car;
    const auto travel=dt*(std::hypot(body.vx,body.vy)+std::abs(body.yaw)*2.6);
    const auto walls=circuit.wallsNear(car.x,car.y,2.6+travel,car.z);
    const int steps=walls.empty() ? 1 : 1+int(travel/.22);
    const auto sub=dt/steps;
    for (int i=0;i<steps;++i) {
        const auto safe=std::array{car.x,car.y,car.heading};
        car.x+=body.vx*sub; car.y+=body.vy*sub; car.heading+=body.yaw*sub;
        if (walls.empty()) continue;
        bool solved=false;
        for (int j=0;j<4;++j) {
            auto hit=overlap(car.x,car.y,car.heading,walls);
            if (!hit) {solved=true;break;}
            car.wallContact=car.touching=true;
            const auto [depth,n,arm]=*hit;
            const Vec velocity{body.vx,body.vy};
            const auto closing=-(velocity.dot(n)+body.yaw*arm.cross(n));
            const auto slide=n.cross(velocity)+body.yaw*arm.dot(n);
            impact(car,closing,arm,true,slide);
            car.x+=n.x*(depth+.0001);
            car.y+=n.y*(depth+.0001);
            const double normal=std::min(0.,velocity.dot(n));
            const double retain=1+.12*normal/std::max(.1,velocity.length());
            body.vx=(body.vx-1.13*normal*n.x)*retain;
            body.vy=(body.vy-1.13*normal*n.y)*retain;
            const Vec axis{std::cos(car.heading),std::sin(car.heading)};
            const double twist=-normal*axis.cross(n)*std::clamp(-5*axis.dot(n),-1.,1.);
            body.yaw=.5*body.yaw+std::clamp(twist*.14,-.8,.8);
        }
        if (!solved) {
            car.x=safe[0]; car.y=safe[1]; car.heading=safe[2];
            body.vx=body.vy=body.yaw=0;
            break;
        }
    }
    car.heading=std::remainder(car.heading,2*std::numbers::pi);
}

bool resolve(const Circuit* circuit,Body a,Body b)
{
    const Vec ca{a.car.x,a.car.y},cb{b.car.x,b.car.y};
    const auto d=cb-ca;
    if (d.dot(d)>5.2*5.2 || std::abs(a.car.z-b.car.z)>1.2) return false;
    const Box first(a.car),second(b.car);
    const Vec delta=second.center-first.center;
    std::array<std::pair<double,Vec>,4> axes;
    unsigned k=0;
    for (const auto& axis:{first.axis,first.side,second.axis,second.side}) {
        const auto distance=delta.dot(axis),depth=first.radius(axis)+second.radius(axis)-std::abs(distance);
        if (depth<-1e-9) return false;
        auto j=k++;
        while (j && depth<axes[j-1].first) { axes[j]=axes[j-1]; --j; }
        axes[j]={depth,distance<0 ? axis*(-1) : axis};
    }
    Vec normal=axes.front().second;
    double gap=0,roomA=0,roomB=0;
    for (auto [depth,axis]:axes) {
        const auto room1=freeSpace(circuit,a.car,axis*(-1),depth+.0001);
        const auto room2=freeSpace(circuit,b.car,axis,depth+.0001);
        if (room1+room2>=depth+.0001) {
            gap=depth+.0001; roomA=room1; roomB=room2; normal=axis;
            break;
        }
    }
    const auto tangent=normal.right();
    const double nearFace=first.center.dot(normal)+first.radius(normal);
    const double farFace=second.center.dot(normal)-second.radius(normal);
    const double u=first.center.dot(tangent),v=second.center.dot(tangent);
    const double h=first.radius(tangent),w=second.radius(tangent);
    const auto patch=(normal*(nearFace+farFace)+tangent*(std::max(u-h,v-w)+std::min(u+h,v+w)))*.5;
    const double j=impulse(a,b,patch-ca,patch-cb,normal);
    impulse(a,b,patch-ca,patch-cb,tangent,.18*j);
    const double push=std::min(roomA,std::max(gap*.5,gap-roomB));
    a.car.x-=normal.x*push; a.car.y-=normal.y*push;
    b.car.x+=normal.x*(gap-push); b.car.y+=normal.y*(gap-push);
    a.car.touching=b.car.touching=true;
    return true;
}

} // namespace df::collision
