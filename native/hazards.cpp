#include "hazards.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace df {
namespace {

using Vec=CircuitPoint;
constexpr double gravity=9.81;
double fall(double lift,double rise) { return (lift+std::sqrt(lift*lift+2*gravity*rise))/gravity; }
Vec axis(double a) { return {std::cos(a),std::sin(a)}; }
Vec centre(const Car& c) { return {c.x,c.y}; }
Vec velocity(const collision::Body& body) { return {body.vx,body.vy}; }
Vec capped(Vec v,double speed) { return v*std::min(1.,speed/std::max(1.,v.length())); }

double sweep(Vec p,Vec delta,double radius)
{
    const double offset=p.dot(p)-radius*radius;
    if (offset<=0) return 0;
    const double dot=p.dot(delta), discriminant=dot*dot-delta.dot(delta)*offset;
    if (dot>=0 || discriminant<0) return 2;
    return offset/(std::sqrt(discriminant)-dot);
}

} // namespace

std::optional<CarSweep> sweepCar(const Car& car,Vec previous,Vec from,Vec to,double radius)
{
    const Vec forward=axis(car.heading);
    const auto local=[&](Vec p){ return Vec{forward.dot(p)-.35,forward.cross(p)}; };
    const auto a=local(from-previous), b=local(to-centre(car));
    const Vec delta=b-a,half{2.05+radius,.88+radius};
    int index=-1,sign=0;
    double enter=0,leave=1;
    const auto slab=[&](double value,double change,double extent,int k) {
        if (std::abs(change)<1e-9) return std::abs(value)<=extent;
        const int s=change>0 ? -1 : 1;
        const auto nearTime=(s*extent-value)/change,farTime=(-s*extent-value)/change;
        if (nearTime>=enter) { enter=nearTime;index=k;sign=s; }
        leave=std::min(leave,farTime);
        return enter<=leave;
    };
    if (!slab(a.x,delta.x,half.x,0) || !slab(a.y,delta.y,half.y,1)) return {};
    if (index<0) {
        index=half.x-std::abs(a.x)<=half.y-std::abs(a.y) ? 0 : 1;
        sign=(index==0 ? a.x : a.y)>=0 ? 1 : -1;
    }
    Vec contact=a+delta*enter;
    if (!index) contact.x=sign*half.x;
    else contact.y=sign*half.y;
    contact.x+=.35;
    return CarSweep{enter,forward*contact.x+forward.right()*contact.y,
        (index==0 ? forward : forward.right())*sign,(contact.x>=0 ? 0 : 2)+(contact.y<0 ? 0 : 1)};
}

Strike Strike::measured(const Car& c)
{
    return {c.impact,c.scrape,c.impactAlong>.9 ? HitEnd::front : c.impactAlong<-.65 ? HitEnd::rear : HitEnd::side,
        std::abs(c.impactAcross)<.08 ? 0 : c.impactAcross<0 ? -1 : 1,c.impactAlong<0 ? 1 : 0,c.impactFromWall};
}

double Strike::severity() const
{
    return std::min(1.35,std::pow(std::max(0.,speed-1.5)/18,1.35));
}

double Flight::landing() const { return fall(lift,rise); }
double Flight::settles() const
{
    const double air=landing();
    return air+std::max(skid,.62*(air-lift/gravity));
}

Vec Flight::position(double age) const
{
    const double air=landing(),ground=std::clamp(age-air,0.,skid);
    return origin+velocity*std::min(travel,std::min(age,air)+ground*(1-.5*ground/skid));
}

double Flight::height(double age) const
{
    const double air=landing();
    if (age<air) return rise+age*(lift-.5*gravity*age);
    const double hop=age-air;
    return std::max(0.,hop*(.31*(gravity*air-lift)-.5*gravity*hop));
}

HazardPose Flight::pose(double age) const
{
    const double h=height(age);
    return {position(age),h,heading+spin*std::min(age,landing()+skid*.5),spin*age*std::min(1.,h/.18)};
}

HazardPose Hazard::pose(double now) const
{
    return flight ? flight->pose(std::max(0.,now-dropped)) : HazardPose{target};
}

double WheelLoss::landing() const { return fall(lift,rise); }
bool WheelLoss::active(double now) const
{
    return now>=elapsed && (collected<0 || now<collected) && (awaiting || age(now)<24);
}

bool WheelLoss::settled(double now) const
{
    return age(now)>=std::max(6.5,landing()+(velocity.length()>.25 ? 5 : 0));
}

Vec WheelLoss::position(double t) const
{
    const double air=std::min(t,landing());
    return origin+velocity*(air-std::expm1(-.85*std::min(5.,t-air))/.85);
}

double WheelLoss::height(double t) const
{
    double v=lift,h=rise;
    for (int bounce=0;bounce<3;++bounce) {
        const double flight=fall(v,h);
        if (t<flight) return h+t*(v-.5*gravity*t);
        t-=flight;
        v=.39*(gravity*flight-v);
        h=0;
    }
    return 0;
}

bool WheelLoss::obstruction(const Circuit& course,double now) const
{
    if (!active(now) || (redirected<0 && age(now)<landing())) return false;
    const auto p=position(age(now));
    return course.racingSurfaceAt(p.x,p.y,z);
}

WheelLoss WheelLoss::release(collision::Body body,int corner,double now,bool wet,double impact)
{
    const auto& car=body.car;
    const auto dir=axis(car.heading);
    const auto p=centre(car)+dir*wheelLongitudinal.at(corner)+dir.right()*wheelLateral.at(corner);
    const double kick=(corner%2 ? 1 : -1)*(2.5+std::min(9.,.29*impact));
    const double forward=std::min(6.,.18*impact)*(corner<2 ? 1 : -1);
    Vec v=Vec{body.vx,body.vy}*.63+dir*forward+dir.right()*kick;
    return {corner,now,p,capped(v,29),car.z,2.2+std::min(3.7,.15*impact),car.heading,car.spin,wet};
}

std::optional<WheelLoss> WheelLoss::crash(collision::Body body,const Strike& hit,double now,bool wet)
{
    const double threshold=(hit.end==HitEnd::side ? 20. : 24.)+(hit.side ? 0 : 5.);
    if (hit.speed<threshold) return {};
    const bool right=hit.side ? hit.side==1 : body.car.impactAcross>=-1.e-8;
    return release(body,2*hit.axle+int(right),now,wet,hit.speed);
}

void Hazards::add(Hazard hazard)
{
    if (objects.size()>=32) objects.erase(objects.begin());
    hazard.id=++sequence;
    objects.push_back(hazard);
}

void Hazards::spill(std::size_t source,Vec p,double now,Part fluid)
{
    if (fluid!=Part::oil && fluid!=Part::coolant) throw std::invalid_argument("Unknown spilled liquid.");
    const bool coolant=fluid==Part::coolant;
    add({fluid,p,coolant ? 2.3 : 2.,now+(coolant ? 22 : 35),source,now});
}

double Hazards::grip(std::size_t index,const Car& car,double now) const
{
    double grip=1;
    for (const auto& h:objects) {
        if (!h.liquid() || now>=h.expires || (h.source==index && now-h.dropped<1)) continue;
        const auto d=centre(car)-h.target;
        if (d.dot(d)<=h.radius*h.radius) grip=std::min(grip,h.part==Part::oil ? .70 : .83);
    }
    return grip;
}

void Hazards::scatter(const Circuit& track,collision::Body body,std::size_t source,double now,
                      const Strike& hit,std::span<const Part> detached)
{
    if (hit.speed<8 && detached.empty()) return;
    const auto& car=body.car;
    const auto dir=axis(car.heading);
    constexpr std::array fan{0.,-1.,1.15,-.52,.66,-1.34,1.48};
    const int chips=hit.speed>=20 ? 4 : hit.speed>=15 ? 3 : 2;
    for (int i=0;i<int(detached.size())+chips;++i) {
        const Part piece=i<int(detached.size()) ? detached[i] : Part::shard;
        const bool small=piece==Part::shard,wing=piece==Part::frontWing || piece==Part::rearWing;
        const int sign=(small ? hit.end==HitEnd::rear : piece==Part::rear || piece==Part::rearWing) ? -1 : 1;
        const double along=hit.end==HitEnd::side && small ? (hit.axle ? -.64 : .64) : (wing ? 2.03 : 1.72)*sign;
        auto p=centre(car)+dir*along+dir.right()*(.64*hit.side);
        if (track.surfaceAt(p.x,p.y,car.z)==DrivingSurface::barrier) p=centre(car);
        const double forward=-sign*std::min(5.2,hit.speed*.19)+(i%3-1)*1.5;
        const double across=hit.side*std::min(6.6,1.+hit.speed*.12+hit.slide*.11)+fan.at(i)*(small ? 3.5 : 2.3);
        auto v=capped(velocity(body)*(small ? .31 : .42)+dir*forward+dir.right()*across,21);
        const double skid=track.surfaceAt(p.x,p.y,car.z)==DrivingSurface::road ? 1. : .55;
        Flight f{p,v,car.z,wing ? .52 : .28,.9+std::min(2.9,hit.speed*.083)+.33*(i%3),
                 car.heading,(i%2 ? -1 : 1)*(4.2+i*.71),skid};
        f.travel=f.landing()+skid*.5;
        const int steps=std::max(1,int(std::ceil(v.length()*f.travel/.2)));
        for (int step=1;step<=steps;++step) {
            const auto point=p+v*(f.travel*step/steps);
            if (track.surfaceAt(point.x,point.y,car.z)==DrivingSurface::barrier) {
                f.travel=f.travel*(step-1)/steps;
                break;
            }
        }
        add({piece,f.position(f.landing()+skid),small ? .18 : wing ? .66 : .47,now+(small ? 45 : 80),source,now,f});
    }
}

void Hazards::collect(const Circuit& track,double now,std::span<const MovingBody> cars,
                      std::vector<DebrisContact>& hits)
{
    std::erase_if(objects,[&](const Hazard& hazard) {
        if (now>=hazard.expires) return true;
        const double age=now-hazard.dropped;
        if (age<=0 || hazard.liquid()) return false;
        const double previousAge=std::max(0.,age-tickSeconds);
        const auto p=hazard.pose(now-tickSeconds).point,q=hazard.pose(now).point,d=q-p;
        const auto v=d*(1/(age-previousAge));
        std::optional<DebrisContact> hit;
        double best=2;
        for (const auto& moving:cars) {
            if (moving.driver==hazard.source && age<1) continue;
            const auto& car=moving.body.car;
            const auto pos=centre(car),shift=pos-moving.previous;
            const auto reach=2.5+d.length()+shift.length();
            if (std::abs(q.x-car.x)>reach || std::abs(q.y-car.y)>reach) continue;
            const auto speed=(velocity(moving.body)-v).length();
            if (speed<=4) continue;
            const auto dir=axis(car.heading);
            for (int corner=0;corner<4;++corner) {
                const auto tyre=moving.previous+dir*wheelLongitudinal[corner]+dir.right()*wheelLateral[corner];
                const double t=sweep(p-tyre,d-shift,hazard.radius+.16);
                if (t>1 || t>=best) continue;
                if (hazard.flight) {
                    double z=hazard.flight->height(previousAge+t*(age-previousAge));
                    if (!track.decks.empty()) {
                        const auto point=p+d*t;
                        z+=track.drivingHeight(point.x,point.y,hazard.flight->z)-track.drivingHeight(point.x,point.y,car.z);
                    }
                    if (z<-.12 || z>.49) continue;
                }
                best=t;
                hit=DebrisContact{moving.driver,corner,speed,hazard.part};
            }
        }
        if (hit) hits.push_back(*hit);
        return hit.has_value();
    });
}

std::optional<DebrisContact> Hazards::collide(const Circuit& track,double now,std::span<const MovingBody> cars,
                                            std::size_t owner,WheelLoss& wheel)
{
    if (!wheel.active(now)) return {};
    const double age=wheel.age(now),previousAge=std::max(0.,age-tickSeconds);
    const auto start=wheel.position(previousAge),end=wheel.position(age);
    const auto radius=wheel.radius();
    struct Hit { const MovingBody* moving;CarSweep impact;double lever,closing,z,h;Vec v; };
    std::optional<Hit> best;
    for (const auto& moving:cars) {
        if (moving.driver==owner) continue;
        const auto& car=moving.body.car;
        if (std::abs(end.x-car.x)>4 || std::abs(end.y-car.y)>4) continue;
        const auto impact=sweepCar(car,moving.previous,start,end,radius);
        if (!impact || (best && impact->fraction>=best->impact.fraction)) continue;
        const double time=previousAge+impact->fraction*(age-previousAge);
        const auto p=wheel.position(time);
        const double z=track.drivingHeight(p.x,p.y,wheel.z),h=wheel.height(time);
        if (z+h>car.z+.90 || z+h+2*radius<car.z) continue;
        const double rolling=std::max(0.,time-wheel.landing());
        const auto v=wheel.velocity*(rolling<5 ? std::exp(-.85*rolling) : 0.);
        const auto lever=impact->arm.cross(impact->normal);
        const auto closing=(velocity(moving.body)-v).dot(impact->normal)+moving.body.yaw*lever;
        if (closing>=1) best=Hit{&moving,*impact,lever,closing,z,h,v};
    }
    if (!best) return {};
    const auto& [target,impact,lever,closing,z,h,v]=*best;
    auto& body=target->body;
    const double m=wheel.corner<2 ? 19. : 23.;
    const double impulse=1.22*closing/(1/m+1/body.mass+lever*lever/body.inertia);
    body.vx-=impact.normal.x*impulse/body.mass;
    body.vy-=impact.normal.y*impulse/body.mass;
    body.yaw=std::clamp(body.yaw-lever*impulse/body.inertia,-3.,3.);
    wheel.redirected=now;
    wheel.rise=std::clamp(h,0.,.9);
    wheel.spin+=(end-wheel.origin).length()/radius;
    wheel.origin=centre(body.car)+impact.arm+impact.normal*.04;
    wheel.z=z;
    wheel.velocity=capped(v+impact.normal*(impulse/m),29);
    wheel.lift=std::min(2.4,closing*.09);
    wheel.heading=std::atan2(wheel.velocity.y,wheel.velocity.x);
    wheel.awaiting=false;
    return DebrisContact{target->driver,impact.corner,closing,{}};
}

} // namespace df
