#include "grid_walk_internal.hpp"
#include "personnel_internal.hpp"

namespace df::adelaide::grid {
namespace {

using personnel::detail::ease;
using personnel::detail::foot;
using personnel::detail::pi;
using personnel::detail::tau;
using personnel::detail::xyz;
using graphics::unit;

constexpr double thigh=.435, shin=.425, arm=.32, forearm=.36, boardGrip=.497;
constexpr Vec socket{-1.488f,.102f,.275f};
constexpr int sides[]{-1,1};
using Pair = std::array<Matrix,2>;
using Palms = std::array<Vec,2>;

Vec toward(Vec a, Vec b, double t) { return a+(b-a)*float(t); }

Matrix shoe(double x,double y,double yaw,double heel=0,double rise=0)
{
    return place(xyz(x,y,rise+.212*std::sin(heel)),yaw,0,-heel);
}

Vec joint(Vec root, Vec target, double first, double second, Vec pole)
{
    const auto d=target-root;
    const double square=d.dot(d), reach=std::sqrt(square);
    if (reach>=first+second) return root+d*float(first/(first+second));
    if (reach<=std::abs(first-second)) {
        if (reach<1e-6) return root+unit(pole)*float(std::min(first,second));
        const double t=first>second?1+second/reach:-first/reach;
        return root+d*float(t);
    }
    const double t=(square+first*first-second*second)/(2*square);
    pole=pole-d*float(pole.dot(d)/square);
    if (pole.dot(pole)<1e-16f) pole={d.y,-d.x,0};
    return root+d*float(t)+unit(pole)*float(std::sqrt(std::max(0.,first*first-t*t*square)));
}

Matrix bone(Vec from, Vec to, double length, bool hanging=false)
{
    const auto d=to-from;
    const auto n=unit(d);
    const float p=n.x,q=hanging?-n.z:n.y,r=hanging?n.y:n.z;
    const float k=(p || r)?(1-q)/(p*p+r*r):0;
    const float u=1-p*p*k,v=-p*r*k,w=(p || r)?1-r*r*k:q;
    const auto longAxis=d*float(1/length);
    return Matrix{{{u,longAxis.x,v,from.x},{hanging?v:-p,longAxis.y,hanging?w:-r,from.y},
                   {hanging?p:v,longAxis.z,hanging?r:w,from.z},{0,0,0,1}}};
}

struct Pose {
    Role role;
    Vec hips;
    double lean,yaw,pitch;
    Pair feet;
    Palms palms;
    Pair wrists;
    double twist=0, pelvis=0, tuck=0, bank=0;
};

Skeleton solve(const Pose& pose)
{
    const auto& [role,hips,lean,yaw,pitch,feet,palms,wrists,twist,pelvis,tuck,bank]=pose;
    Skeleton parts;
    parts[torso]=place(hips,twist,bank,-lean);
    parts[head]=place(point(parts[torso],{0,.038f,.612f}),yaw,0,pitch);
    const double cx=.1*std::cos(pelvis),cy=.1*std::sin(pelvis);
    const double ct=std::cos(twist),st=std::sin(twist);
    const bool carrier=role==Role::carrier;
    const double outward=(carrier?1.:.58)*(1-.96*tuck),down=(carrier?.45:1.)+.31*tuck;
    for (int i=0;i<2;++i) {
        const int s=sides[i], j=leftShoe+i*6;
        const auto hip=hips+xyz(s*cx,s*cy);
        const auto ankle=point(feet[i],{0,0,.086f});
        const auto knee=joint(hip,ankle,thigh,shin,xyz(s*.28,1));
        const auto shoulder=point(parts[torso],xyz(.206*s,0,.493));
        const auto pole=xyz(s*outward*ct+.6*st,s*outward*st-.6*ct,-down);
        const auto elbow=joint(shoulder,palms[i],arm,forearm,pole);
        parts[j]=feet[i];
        parts[j+1]=bone(knee,ankle,shin,true);
        parts[j+2]=bone(hip,knee,thigh,true);
        parts[j+3]=bone(shoulder,elbow,arm,carrier);
        parts[j+4]=bone(elbow,palms[i],forearm);
        parts[j+5]=wrists[i];
        parts[j+5].move(palms[i]);
    }
    return parts;
}

struct Rest { double time,yaw,pitch,shift,strength; int gesture; };

std::uint32_t sample(std::uint32_t key)
{
    key^=key>>16; key*=0x7FEB352Du; key^=key>>15; key*=0x846CA68Bu;
    return key^(key>>16);
}

Rest idle(int number, int duty, double now)
{
    const auto seed=std::uint32_t(number*1024+duty*73);
    const auto u=[](std::uint32_t key){return (sample(key)>>8)/16777216.;};
    const double time=now*(.77+.46*u(seed))+90*u(seed+1);
    const double position=time/(4.8+3.8*u(seed+2)), beat=std::floor(position);
    const auto key=seed+std::uint32_t(int(beat))*1099u;
    const double length=.27+.51*u(key+3), start=(1-length)*u(key+4);
    const double phase=(position-beat-start)/length;
    const double z=std::clamp(std::min(phase*4.5,(1-phase)*3.3),0.,1.);
    const double strength=z*z*(3-2*z), sign=u(key+5)<.5?-1:1;
    return {time,.055*std::sin(.83*time)+sign*(.19+.30*u(key+6))*strength,
            .032*std::sin(1.37*time)+(-.31+.43*u(key+7))*strength,
            .011*std::sin(.59*time)+(-.033+.066*u(key+8))*strength,strength,int(sample(key+9)%6)};
}

struct Route {
    Matrix model;
    Pair feet;
    double swing=0,walk=0;
};

struct Mark { double x,y,yaw; };

Matrix step(Mark a,Mark b,double u)
{
    return place(xyz(std::lerp(a.x,b.x,u),std::lerp(a.y,b.y,u),.092*std::sin(pi*u)),std::lerp(a.yaw,b.yaw,u));
}

Route route(double t,bool chief,double limit)
{
    const bool arriving=t<0 && !chief;
    if (arriving) t=6-t;
    double angle, stop, speed, yaw;
    Pair feet;
    if (chief) {
        angle=-pi; stop=7.08; speed=1.56;
        const double a=ease(t,6.04,6.38),b=ease(t,6.38,6.73),c=ease(t,6.73,stop);
        yaw=angle*(a+b+c)/3;
        const Mark corner{0,-.298,-1.69};
        feet={step({-.181,.078,.18},{.181,.078,angle+.18},b),
              b==0?step({.181,-.078,-.18},corner,a):step(corner,{-.181,-.078,angle-.18},c)};
    } else {
        const int dir=arriving?-1:1;
        angle=dir*pi/2; stop=7.88; speed=arriving?1.342:1.76;
        const double a=ease(t,7.22,7.55),b=ease(t,7.55,stop);
        yaw=angle*(a+b)/2;
        feet={step({-.181,.078,.18},{.078*dir,-.181*dir,angle+.18},a),
              step({.181,-.078,-.18},{-.078*dir,.181*dir,angle-.18},b)};
    }
    if (t<=stop) {
        const auto inverse=place({},-yaw);
        return {place({},yaw),{inverse*feet[0],inverse*feet[1]}};
    }
    const double dt=t-stop;
    double distance=speed*(dt<.28?dt*dt/.56:dt-.14), walk=ease(dt,0,.28);
    const double u=std::clamp(distance-limit+.5,0.,1.);
    if (u && !arriving) {
        distance=limit-.5*(1-u)*(1-u);
        walk*=1-ease(u,0,1);
    }
    if (arriving) distance=-distance;
    const double gait=distance/(.84*1.52);
    return {place({},angle)*place(xyz(0,distance)),{foot(-1,gait,walk),foot(1,gait,walk)},
            walk*std::cos(tau*gait),walk};
}

struct CarrierPath { Pair feet; double x,y,heading,sway; };

CarrierPath carrierPath(double t,int turn)
{
    const double stride=std::max(0.,(t-5.68)/.375);
    const int step=int(stride);
    const double f=stride-step,swing=ease(f,0,1);
    const auto mark=[=](int i,int sign)->Mark {
        if (i<1) return {.182*sign,-.81+.03*sign,-sign*.12};
        if (i==1) return {-turn*.27,-1.116,turn*1.33};
        if (i==2) return {-turn*.57,-.813,turn*2.24};
        return {-turn*.454-sign*.138,-1.455-.49*(i-3),turn*pi-sign*.061};
    };
    Pair feet;
    for (int i=0;i<2;++i) {
        const int sign=sides[i];
        const bool moving=sign==(step%2?turn:-turn);
        auto [x,y,yaw]=mark(step-int(moving),sign);
        double heel=0,rise=0;
        if (moving) {
            const auto [dx,dy,aim]=mark(step+1,sign);
            const double lift=std::sin(pi*swing);
            x=std::lerp(x,dx,swing)+sign*.026*lift;
            y=std::lerp(y,dy,swing);
            yaw=std::lerp(yaw,aim,ease(f,0,.88));
            rise=.066*lift;
            heel=.24*std::sin(pi*ease(f,0,.72));
        }
        feet[i]=shoe(x,y,yaw,heel,rise);
    }
    const double sway=turn*std::sin(pi*stride),after=std::max(0.,stride-2);
    const double x=-turn*.454*ease(stride,0,2.54)-.032*ease(stride,1,3)*sway;
    const double y=-.81-.135*ease(stride,0,1.27)-(stride<3?.245*after*after:.245+.49*(stride-3));
    return {feet,x,y,pi*turn*ease(stride,0,3.06),sway};
}

} // namespace

void wait(Job& job,int number,int duty,double time,double weight)
{
    if (!weight) return;
    const auto glance=idle(number,duty,time);
    const double lift=glance.gesture%2?glance.strength:0;
    job.bones[head]=job.bones[head]*place({},weight*glance.yaw,0,weight*(.32*lift+.5*glance.pitch));
}

Job board(double t,bool stalled,int number)
{
    const double age=t-(stalled?6:9), stepTime=.36, speed=1.63, stride=stepTime*speed;
    const double moving=std::max(0.,age-.15), ramp=std::min(stepTime,moving);
    const double travel=(.5*ramp*ramp/stepTime+moving-ramp)*speed;
    const double turn=ease(age,0,.62), phase=std::max(0.,age)/stepTime;
    const auto root=place(xyz(4,travel),(1-turn)*pi/2);
    auto inverse=place({},(turn-1)*pi/2);
    inverse.move(graphics::transform(inverse,root.axis(3))*-1);
    const int step=int(phase);
    Pair feet;
    for (int i=0;i<2;++i) {
        const int s=sides[i];
        const bool swinging=s==(step%2?-1:1);
        const int land=step-int(!swinging);
        const double target=stride*(land+.60);
        const double f=swinging?ease(phase-step,0,1):double(land>=0);
        const double lift=std::sin(pi*f), ready=-s*.054;
        const double y=land<2?.17*s:target-2*stride;
        const double yaw=land<2?pi/2-.11*s:ready;
        feet[i]=inverse*shoe(4+.112*s,std::lerp(y,target,f),std::lerp(yaw,ready,f),.32*lift*(1-f),.097*lift);
    }
    const double flip=stalled?0:ease(t,4.08,4.92), reach=std::sin(pi*flip);
    const double sway=std::sin(phase*pi),bob=turn*(.054*sway*sway-.061);
    const auto rest=idle(number,0,t);
    const double breath=.012*std::sin(2.6*rest.time);
    const auto hips=xyz(rest.shift*(1-turn)-.024*sway,0,.913+bob);
    const auto plate=place(xyz(hips.x,.403+.119*reach-.087*turn,1.187+breath+bob*.65+.082*reach-.172*turn),
                           .049*sway,.021*std::sin(3.31*rest.time),.016*std::cos(rest.time)-.24*turn);
    const double glance=ease(age,-.36,.23)-turn;
    const double yaw=rest.yaw*(1-turn)-.86*glance, pitch=-.092+rest.pitch*(1-turn)-.23*reach;
    const Pose pose{Role::chief,hips,.048+.079*turn,yaw,pitch,feet,
                    {point(plate,xyz(-boardGrip,0)),point(plate,xyz(boardGrip,0))},
                    {plate*place({},.32),plate*place({},-.32)},.068*sway,-.109*sway};
    Job job{root,solve(pose)};
    job.tools={Tool{Gear::handles,0,plate},Tool{Gear::sign,int(stalled),plate*place({},0,0,pi*flip)}};
    job.toolCount=2;
    return job;
}

Job engineer(double t,double limit)
{
    t=std::max(0.,t);
    const auto [turn,feet,swing,walk]=route(t,true,limit);
    const double radio=ease(t,1.25,1.81)-ease(t,3.05,3.48);
    const double indicate=ease(t,.22,.82)-ease(t,.91,1.39)+ease(t,3.32,3.97)-ease(t,4.72,5.34);
    const double stand=ease(t,5.33,6.04);
    const double lean=(1-stand)*(1.056-.079*radio+.032*std::sin(4.06*t))+.064*stand+.094*walk;
    const auto hips=xyz(.020*swing,0,.857+.046*stand+.007*walk-.028*swing*swing);
    const double glance=ease(t,4.94,5.88)-ease(t,6.12,7.13);
    const double yaw=(.39-.46*indicate+.075*std::sin(t*3.75))*(1-stand)-.84*glance;
    const double nod=std::sin(11.4*t)*(ease(t,2.04,2.3)-ease(t,2.91,3.18));
    const double pitch=-.63+.17*radio+.094*nod+.52*stand+.045*std::cos(4*t);
    const double twist=.10*swing-.052*indicate;
    const auto neck=point(place(hips,twist,0,-lean),{0,.038f,.612f});
    const auto cup=point(place(neck,yaw,0,pitch),{.172f,-.004f,.112f});
    auto right=toward(xyz(.272,.57,1.012),xyz(.102,.835,.823+.024*std::cos(t*10)),indicate);
    right=toward(right,cup,radio)+xyz(.108*std::sin(pi*radio),0);
    Palms hands{xyz(-.214,.838,.626),right};
    for (int i=0;i<2;++i) {
        const int s=sides[i];
        const double release=ease(t,s<0?5.11:5.26,5.96);
        const auto rest=xyz(.30*s,.135+.223*s*swing,.82+.097*std::abs(swing));
        hands[i]=toward(hands[i],rest,release)+xyz(0,0,.126*std::sin(pi*release));
    }
    Pair wrists{place({},0,0,-1.31*stand-.24*(1-stand)),
                place({},0,1.27*radio,.18*radio-.48*indicate-1.31*stand)};
    return {place({.25f,-1.105f,0})*turn,solve({Role::chief,hips,lean,yaw,pitch,feet,hands,wrists,twist})};
}

Job starter(double t,double limit)
{
    const auto [turn,feet,swing,walk]=route(t,false,limit);
    const auto base=place(socket+Vec{-1.34f,0,-socket.z},-pi/2)*turn;
    const double crank=ease(t,5,5.12)-ease(t,6.26,6.4);
    const double work=t<0?6.43-t*(7.22-6.43)/1.22:t;
    const double pull=ease(work,6.43,6.88), lift=ease(work,6.68,7.22);
    const double look=ease(t,2.09,2.76)-ease(t,3.72,4.33);
    const double leave=ease(t,6.93,7.35)-ease(t,7.48,7.93)+ease(t,-2.27,-1.88)-ease(t,-1.80,-1.26);
    const auto hips=xyz(.02*swing,.158*(1-pull),.543+.349*lift-.024*swing*swing);
    const double breath=tau*t/4.64;
    const double lean=.926-.788*lift+.025*std::sin(4*breath)+.026*walk;
    const double yaw=-.32*look+.53*leave+.041*std::cos(2*breath);
    const double pitch=-.78+.74*look+.60*lift+.03*std::sin(3*breath);
    const double roll=crank*(.046*std::sin(tau*8.3*t)+.018*std::sin(tau*12.2*t));
    const auto tool=place(xyz(0,1.34-.284*pull,socket.z+.431*lift-.022*swing*swing),
                          .035*swing,roll,-.125*lift+.022*swing);
    const auto arms=Palms{point(tool,{-.174f,-.61f,.124f}),point(tool,{.174f,-.61f,.124f})};
    Job job{base,solve({Role::gun,hips,lean,yaw,pitch,feet,arms,{tool,tool},.072*swing})};
    job.tools[0]={Gear::starter,0,tool};
    job.toolCount=1;
    return job;
}

Job blanket(bool front,int side,double t)
{
    t=std::max(0.,t);
    const int turn=front?side:-side;
    const auto base=place(xyz(front?1.42:-1.03,side*.72),side<0?0:pi);
    const int phase=int(std::round(56*ease(t,3.05,4.82)));
    const double r=front?.306:.344, half=coachwork::tyreHalfWidth(front,true)+.012;
    const double arc=2.23-1.99*phase/56,coil=std::sqrt(.021*.021+.038*(2.23-arc)*r/pi);
    const double grip=ease(t,2.32,3.03),lift=ease(t,4.82,5.73);
    const auto [feet,x,y,heading,sway]=carrierPath(t,turn);
    const double breathe=std::sin(3.77*t+turn),dip=grip*(1-ease(t,3.15,4.43));
    const double lean=.79+.30*dip-.69*lift+.019*breathe;
    double height=.539-.153*dip+.355*lift+.007*breathe+.032*sway*sway;
    for (int i=0;i<2;++i) {
        const int s=sides[i];
        const auto ankle=point(feet[i],{0,0,.086f});
        const double dx=x+s*.1*std::cos(heading)-ankle.x,dy=y+s*.1*std::sin(heading)-ankle.y;
        height=std::min(height,ankle.z+std::sqrt(std::max(0.,.855*.855-dx*dx-dy*dy)));
    }
    const double twist=heading+.04*sway, yaw=pi*turn*ease(t,5.42,6.70)+.077*breathe;
    const double pitch=-.88-.19*dip+.78*lift-.051*std::sin(t*6.1);
    auto load=place({},twist,0,-.21*lift);
    const auto centre=graphics::transform(load,xyz(0,0,r+.022+coil));
    const auto travel=graphics::transform(place({},twist),{0,.43f,.205f});
    const auto rest=xyz(0,0,r);
    load.move(toward(rest,xyz(x,y,height)+travel-centre,lift)+xyz(0,0,.072*std::sin(pi*lift)));
    Palms hands;
    Pair wrists;
    for (int i=0;i<2;++i) {
        const int s=sides[i];
        const double a=std::lerp(.67+.34*std::sin(2.97*t+1.1*s)+.089*std::sin(5.13*t),arc,grip);
        const double reach=r+.071+grip*(coil-.012);
        const double across=std::lerp(-half+.022+.015*std::sin(3.15*t+s),-half-.046,grip);
        hands[i]=point(load,xyz(s*reach*std::sin(a),across,reach*std::cos(a)));
        wrists[i]=place({},twist,s*1.47*(1-grip),-.21*lift);
    }
    Job job{base,solve({Role::carrier,xyz(x,y,height),lean,yaw,pitch,feet,hands,wrists,
                             twist,heading,.42+.52*lift,-.038*sway})};
    job.tools[0]={front?Gear::blanketFront:Gear::blanketRear,phase,load};
    job.toolCount=1;
    return job;
}

} // namespace df::adelaide::grid
