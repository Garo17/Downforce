#include "personnel_internal.hpp"

namespace df::personnel::detail {
namespace {

constexpr double crossing=1.65,run=4.25,lag=.55,ready=.8;
constexpr auto fireGrip=Vec{.164f,.543f,1.137f};

double alongHeading(const Scene& s,double along)
{
    const auto n=rescue::normal(s.track,int(std::floor(along)));
    return yaw({n.y,-n.x});
}

double profile(double t,std::span<const double> times,std::span<const double> values)
{
    auto j=std::ranges::upper_bound(times,t)-times.begin();
    if (j==0) return values.front();
    if (std::size_t(j)==times.size()) return values.back();
    return std::lerp(values[j-1],values[j],(t-times[j-1])/(times[j]-times[j-1]));
}

Matrix fireBay(const Scene& s,int station,int side)
{
    const auto p=rescue::verge(s.track,side,station,1.60),n=rescue::normal(s.track,station);
    auto base=at(s.ground(p,0),face(xyz(n*(-side))));
    double level=s.ground(p);
    for (double x:{-1.78,1.78}) for (double y:{-1.04,.64})
        level=std::max(level,s.ground(xy(point(base,xyz(x,y)))));
    base.move(xyz(p,level+.24));
    return base;
}

Vec fireTarget(const Scene& s,const rescue::Call& call)
{
    if (s.now<call.leave() && call.driver<s.race.cars.size()) {
        const auto& c=s.race.cars[call.driver];
        const auto heading=call.retired?alongHeading(s,call.station):c.heading;
        const auto offset=CircuitPoint{std::cos(heading),std::sin(heading)}*.85;
        const auto p=call.retired ? call.point-offset : CircuitPoint{c.x,c.y}-offset;
        return xyz(p,call.retired ? s.ground(p)+.74 : c.z+.74);
    }
    return s.ground(call.point,.74);
}

struct FirePose {Matrix base;double distance;bool moving,working;};
FirePose fireWalk(const Scene& s,const rescue::Call& call,const Matrix& bay,bool backup,Vec target)
{
    const auto feet=bay*at(xyz(backup ? .65 : -.65,0));
    const auto t=call.travel(s.now,backup),end=std::abs(call.route());
    const auto atIncident=call.arrival()+(backup ? lag : 0.);
    const bool working=s.now>=atIncident && s.now<call.leave();
    if (t==0 || end<3) return {feet,0,false,working};
    const int direction=call.route()>=0 ? 1 : -1;
    const bool back=s.now>=call.leave();
    double d=std::max(0.,run*(t-crossing));
    if (backup) d*=std::max(0.,end-1.35)/std::max(.01,end);
    const auto along=call.post+direction*d;
    auto pos=s.ground(rescue::verge(s.track,call.side,along,-.62),0);
    double angle=alongHeading(s,along)-(direction>0 ? pi/2 : -pi/2)+(back ? pi : 0);
    if (t<crossing) {
        const auto u=t/crossing;
        const auto from=origin(feet),edge=s.ground(rescue::verge(s.track,call.side,call.post,-.62),0);
        pos=blend(from,edge,profile(u,std::array{0.,.25,.47,.70,1.},std::array{0.,.24,.47,.69,1.}));
        const double top=edge.z+1.03;
        pos.z=float(profile(u,std::array{0.,.21,.42,.73,1.},std::array{double(from.z),from.z+.30,top,top,double(edge.z)}));
        const auto over=heading(bay)+(back ? pi : 0);
        angle=turn(over,angle,ease(u,.68,1));
        if (back) angle=turn(over-pi,angle,ease(u,0,.28));
    }
    const auto facing=face(target-pos);
    if (!back) angle=turn(angle,facing,ease(s.now,atIncident-.32,atIncident+.20));
    else if (call.leave()>=atIncident) angle=turn(facing,angle,ease(s.now,call.leave(),call.leave()+.42));
    return {at(pos,angle),(std::min(1.,t/crossing)*2.6+d)*(back ? -1 : 1),!working,working};
}

Vec firefighter(const Scene& s,int station,int side,unsigned roster,const Matrix& bay,const rescue::Call* call,
                bool backup,Vec target)
{
    constexpr double restLean=.126;
    auto movement=FirePose{bay*at(xyz(backup ? .65 : -.65,0)),0,false,false};
    if (call) movement=fireWalk(s,*call,bay,backup,target);
    const auto& base=movement.base;
    const auto local=inverse(base,target);
    const double scanning=s.now*1.61+station*.37+backup;
    const double active=call ? std::pow(fraction((s.now-call->started-(backup ? lag : 0))/ready),2) : 0;
    auto pose=walking(0,0);
    const auto phase=std::nearbyint(movement.distance*16/strideLength)/16;
    const auto bob=movement.moving ? .024*(1-std::cos(2*tau*phase)) : 0;
    pose.hip=xyz(0,0,.89+bob);
    pose.lean=restLean+.025*std::sin(.93*scanning)*(1-active);
    pose.twist=movement.moving ? .077*std::sin(tau*phase) : .022*std::sin(scanning)*(1-active);
    const double yawRest=.20*std::sin(scanning*.51)-side*(s.track.reverse ? -1 : 1)*.44;
    pose.yaw=std::lerp(yawRest,std::clamp(face(local),-1.17,1.17),active)*(movement.moving ? .35 : 1);
    pose.pitch=std::lerp(-.08+.035*std::sin(scanning),std::clamp(std::atan2(local.z-1.492,std::hypot(local.x,local.y)),-.42,.30),active);
    for (int i=0;i<2;++i) {
        const auto sign=2*i-1;
        const auto step=stride(phase+(i ? .5 : 0));
        const auto pitch=movement.moving ? step.pitch : 0;
        const auto p=movement.moving ? xyz(.113*sign,step.forward,step.rise+std::max(.212*std::sin(pitch),-.08*std::sin(pitch))) :
            xyz(i ? .187 : -.18,i ? .125 : -.132);
        pose.boots[i]=at(p,movement.moving ? -.054*sign : i ? -.19 : .26,0,-pitch);
    }
    pose.elbows[0]=xyz(-.335,.044,1.081+bob);
    pose.hands[0]=xyz(-.353,movement.working ? .261 : .167,(movement.working ? .939 : .865)+bob);
    pose.wrists[0]=at(pose.hands[0],0,backup ? 0 : pi/2);
    const auto right=movement.working ? xyz(.146,.315,1.454+bob) : xyz(.154,.389,1.116+bob);
    pose.hands[1]=backup ? right : fireGrip+xyz(0,0,bob);
    pose.elbows[1]=backup ? (movement.working ? xyz(.317,.261,1.177+bob) : xyz(.282,.096,1.073+bob)) :
        xyz(movement.working ? .308 : .252,.241,1.158+bob);
    double turn=0,tilt=-.55+.035*std::sin(scanning);
    if (!backup && call && movement.working && call->fire) {
        const auto aim=local-pose.hands[1];
        const double weight=ease(s.now,call->arrival(),call->nozzle());
        turn=std::lerp(0.,face(aim),weight);
        tilt=std::lerp(tilt,std::atan2(aim.z,std::hypot(aim.x,aim.y)),weight);
    }
    pose.wrists[1]=at(pose.hands[1],turn,0,tilt);
    actor(s,base,pose,Outfit::fire,(2*roster+unsigned(backup))%6,Role::fire,unsigned(station));
    s.push(backup ? Part::blanket : Part::extinguisher,0,base*at(pose.hands[0]),Role::fire,unsigned(station));
    if (backup) {
        s.push(Part::radio,0,base*at(right),Role::fire,unsigned(station));
        return {};
    }
    const auto nozzle=base*(*pose.wrists[1]);
    s.push(Part::nozzle,0,nozzle,Role::fire,unsigned(station));
    const auto left=pose.hands[0];
    const std::array hose{left+xyz(0,.038,-.047),left+xyz(.082,.098,-.046),xyz(-.198,.413,.784+bob),
        xyz(-.085,.449,.731+bob),xyz(.021,.489,.753+bob),xyz(.12,.511,.863+bob),xyz(.149,.525,1.003+bob),pose.hands[1]};
    for (std::size_t i=1;i<hose.size();++i) s.push(Part::cable,0,base*bone(hose[i-1],hose[i],1),Role::fire,unsigned(station));
    return point(nozzle,xyz(0,.255));
}

void pickup(const Scene& s,const rescue::Pickup& job)
{
    if (s.now<job.started || s.now>=job.end() || job.path.size()<2) return;
    const auto p=job.pose(s.now);
    const auto location=xyz(p.point.xy,p.point.z);
    const auto lookout=job.lookout(s.track);
    const auto lookoutBase=at(xyz(lookout.point.xy,lookout.point.z),lookout.heading-pi/2);
    if (!s.visible(location,8) && !s.visible(origin(lookoutBase),5)) return;
    const auto subject=unsigned(job.source);
    const double grip=ease(s.now,job.arrival(),job.picked())*(job.recall<0 ? 1 : 1-ease(s.now,job.recall,job.recall+.25));
    const double lift=job.carrying(s.now) ? ease(s.now,job.picked(),job.retreat()) : 0;
    const auto base=at(location,p.heading-pi/2);
    auto pose=walking(p.distance,p.walking ? 1. : 0.,grip*(1-lift));
    pose.lean+=.24*grip*(1-lift);
    const auto tread=job.wheel.radius();
    const bool present=!s.live.dispatch.struck(job.key(),s.now);
    if (grip>0 && present) {
        const auto local=inverse(base,xyz(job.target.xy,job.target.z+tread));
        const auto wheelPos=blend(local,xyz(0,.58,.96),lift);
        const bool carrying=job.carrying(s.now);
        const auto wheel=at(wheelPos,0,0,std::lerp(pi/2,.36,lift));
        for (int i=0;i<2;++i) {
            const int sign=2*i-1;
            const auto contact=point(wheel,xyz(sign*(tread+.026)*std::cos(.40),.07,-tread*std::sin(.40)));
            pose.hands[i]=blend(pose.hands[i],contact,grip);
        }
        if (carrying) s.push(Part::tyre,job.wheel.corner<2 ? 0u : 1u,base*wheel,Role::wheel,subject);
    }
    if (present) actor(s,base,pose,Outfit::wheel,0,Role::wheel,subject);
    if (s.live.dispatch.struck(job.key(true),s.now)) return;
    auto watcher=walking(0,0);
    watcher.yaw=1.03*std::sin(1.9*(s.now-job.started));
    const double radio=ease(s.now,job.started+.25,job.started+.67)*(1-ease(s.now,job.started+1.3,job.started+1.8));
    watcher.hands[1]=xyz(.25-.28*radio,.09+.12*radio,.83+.46*radio);
    actor(s,lookoutBase,watcher,Outfit::wheel,1,Role::wheel,subject);
    s.push(Part::radio,0,lookoutBase*at(watcher.hands[1]),Role::wheel,subject);
}

void clearance(const Scene& s,const rescue::Clearance& job)
{
    if (job.stops.empty() || s.now<job.started || s.now>=job.end()) return;
    double bend=0;
    if (job.recall<0 || s.now<job.recall) for (const auto& stop:job.stops)
        bend=std::max(bend,ease(s.now,stop.arrival,stop.arrival+.28)*(1-ease(s.now,stop.picked-.2,stop.picked)));
    for (int helper=0;helper<2;++helper) {
        if (s.live.dispatch.struck(job.key(helper),s.now)) continue;
        const auto motion=job.worker(s.track,s.now,helper);
        const auto base=at(xyz(motion.point.xy,motion.point.z),motion.heading-pi/2);
        if (!s.visible(origin(base),8)) continue;
        auto pose=walking(motion.distance,motion.walking ? 1. : 0.,bend);
        pose.hands[0]=xyz(-.26,.17,.75-.15*bend);
        pose.hands[1]=blend(pose.hands[1],xyz(.12,.49,.17),bend);
        actor(s,base,pose,Outfit::wheel,unsigned(helper),Role::debris,unsigned(job.source));
        s.push(Part::debrisBag,0,base*at(pose.hands[0]),Role::debris,unsigned(job.source));
    }
}

struct Mount {Vec pivot,rest,pickup,landing;double pickupYaw,landingYaw,height;Matrix carrier;};

Mount mount(const Scene& s,unsigned i,const rescue::Recovery* job)
{
    const auto crane=rescue::sites(s.track).lifts[i];
    const auto n=rescue::normal(s.track,crane.station),along=CircuitPoint{n.y,-n.x};
    const auto front=n*(-crane.side),right=along*(-crane.side);
    const auto carrier=rescue::verge(s.track,crane.side,crane.station,crane.setback);
    double ground=s.ground(carrier);
    for (double x:{-3.78,3.32}) for (double y:{-3.18,3.18}) for (double a:{-.42,.42}) for (double b:{-.42,.42})
        ground=std::max(ground,s.ground(carrier+right*(x+a)+front*(y+b)));
    const auto pivot=carrier-right*.62;
    const auto height=crane.height+ground;
    const auto rest=pivot+(front*std::cos(crane.slew)+right*std::sin(crane.slew))*(crane.reach+.29);
    const auto foot=rescue::verge(s.track,crane.side,crane.station,-1.50);
    // Leave room for the receiving marshal between the landing and jacks.
    const double setback=s.track.originalSuzuka()?5.25:9.;
    const auto landing=rescue::verge(s.track,crane.side,crane.station,setback)-along*3.8;
    return {xyz(pivot,ground),xyz(rest,height-4.8-1.31),s.ground(job && job->direct ? job->call.point : foot,0),
            s.ground(landing,0),job && job->direct ? alongHeading(s,job->call.station) : yaw(along),yaw(along),height,
            basis(xyz(right),xyz(front),xyz(0,0,1),xyz(carrier,ground))};
}

struct Lift {Vec car,hook;double yaw;};
Lift lift(const Scene& s,const Mount& m,const rescue::Recovery* j)
{
    if (!j) return {m.pickup,m.rest,m.pickupYaw};
    const auto raised=ease(s.now,j->lift(),j->lift()+4),carry=ease(s.now,j->lift()+4,j->landed()-4);
    const auto lower=ease(s.now,j->landed()-4,j->landed());
    auto car=blend(m.pickup,m.landing,carry);
    const auto clear=std::max(m.pickup.z,m.landing.z)+5.65;
    car.z=float(m.pickup.z+(clear-m.pickup.z)*raised-(clear-m.landing.z)*lower);
    const auto angle=turn(m.pickupYaw,m.landingYaw,carry)+.074*std::sin(pi*carry)*std::sin(tau*carry);
    auto hook=car+xyz(0,0,2.60);
    if (s.now<j->ready()+3 || s.now>j->landed()+2) {
        const auto out=ease(s.now,j->ready()-5,j->ready())-ease(s.now,j->landed()+4,j->end());
        const auto down=ease(s.now,j->ready(),j->ready()+3)-ease(s.now,j->landed()+2,j->landed()+4);
        const auto z=std::lerp(m.rest.z,hook.z,float(down));
        hook=blend(m.rest,hook,out);
        hook.z=z;
    }
    return {car,hook,angle};
}

void crane(const Scene& s,const Mount& mount,Vec hook,unsigned station)
{
    if (!s.visible(mount.pivot,36)) return;
    // Adelaide's carrier is baked into the circuit. On Suzuka's slopes
    // keep the chassis level and extend each jack to its own pad.
    if (s.track.originalSuzuka()) {
        s.push(Part::craneCarrier,0,mount.carrier,Role::recovery,station);
        for (double x:{-3.78,3.32}) for (double y:{-3.18,3.18}) {
            const auto top=point(mount.carrier,xyz(x,y,.86));
            const auto foot=s.ground(xy(top),.085);
            s.push(Part::outriggerPad,0,at(foot,heading(mount.carrier)),Role::recovery,station);
            s.push(Part::outriggerJack,0,bone(foot,top,1),Role::recovery,station);
        }
    }
    const auto toward=hook-mount.pivot;
    const auto reach=std::hypot(toward.x,toward.y)-.29;
    const auto base=at(mount.pivot,face(toward));
    s.push(Part::craneUpper,0,base,Role::recovery,station);
    const auto height=mount.height+2.5*ease(reach,10,19),rise=height-mount.pivot.z-2.98,horizontal=reach+.69;
    const auto boom=base*at(xyz(0,-.69,2.98),0,0,std::atan2(rise,horizontal));
    const auto length=std::hypot(rise,horizontal),extension=(length-8.3)/3;
    for (unsigned i=0;i<4;++i) s.push(Part::craneBoom,i,boom*at(xyz(0,8.3+extension*i)),Role::recovery,station);
    const auto pin=point(boom,xyz(0,5.5,-.44)),ram=point(base,xyz(0,1.52,2.30));
    const auto delta=pin-ram;
    s.push(Part::cylinder,0,bone(ram,ram+unit(delta),1,base.axis(0)),Role::recovery,station);
    s.push(Part::piston,0,bone(ram,pin,1,base.axis(0)),Role::recovery,station);
    const auto tip=base*at(xyz(0,reach,height-mount.pivot.z));
    s.push(Part::craneHead,0,tip,Role::recovery,station);
    s.push(Part::cable,0,bone(point(base,xyz(0,-1.76,3.45)),point(tip,xyz(0,-.18,.32)),1,base.axis(0)),Role::recovery,station);
    const auto block=at(hook,heading(base));
    for (int side:{-1,1}) {
        const auto a=point(block,xyz(side*.17,0,1.31));
        s.push(Part::cable,0,bone(a,xyz(a.x,a.y,height),1,base.axis(0)),Role::recovery,station);
    }
    s.push(Part::craneBlock,0,block,Role::recovery,station);
}

Actor rigging(double age,double handHeight,double reach,double signal,Vec target,double travel,double walk)
{
    const auto bend=reach*ease(handHeight,1.14,.65);
    auto pose=walking(travel,walk,bend);
    pose.lean+=.20*reach;
    pose.twist+=.043*std::sin(4*age)*reach;
    pose.yaw=std::clamp(face(target),-1.,1.)*(1-walk*.72)*(1-reach);
    pose.pitch=std::clamp(std::atan2(target.z-pose.hip.z-.6,std::hypot(target.x,target.y)),-.85,.58)*(1-reach)-.76*reach;
    for (int i=0;i<2;++i) {
        const auto s=2*i-1;
        pose.hands[i]=blend(pose.hands[i],xyz(.051*s,1.18-.736-.021,handHeight+.024*s),reach);
    }
    pose.hands[1]=blend(pose.hands[1],xyz(.32+.11*std::sin(6*age),.16+.10*std::cos(6*age),1.929),signal);
    return pose;
}

void tackle(const Scene& s,const rescue::Recovery& job,const Mount& m,const Lift& load)
{
    const auto t=s.now-job.ready(),down=s.now-job.landed();
    if (t< -3 || s.now>=job.end() || !s.visible(load.car,18)) return;
    const auto side=job.call.side;
    const auto subject=unsigned(job.call.driver);
    const auto fitted=ease(t,2.82,3.85)*(1-ease(down,.55,2));
    const auto tension=ease(t,5.12,6)*(1-ease(down,0,.5));
    const auto wrap=ease(t,2.35,3.71)*(1-ease(down,.56,1.62));
    const auto car=at(load.car,load.yaw);
    const auto top=inverse(car,load.hook)-xyz(0,0,.146);
    s.push(Part::masterLink,0,at(load.hook,load.yaw+pi/2),Role::recovery,subject);
    auto web=[&](Vec a,Vec b){s.push(Part::webbing,0,car*bone(a,b,1),Role::recovery,subject);};
    for (int end:{-1,1}) {
        const auto span=end*.54;
        for (int sign:{-1,1}) {
            const auto pin=xyz(span,sign*.736,.54);
            const auto stop=blend(top+xyz(span,sign*.736,-1.24),pin,fitted);
            const auto mid=blend(top,stop,.5)+xyz(end*.12,sign*.18,-.12)*float(1-tension);
            web(stop,mid);web(mid,top);
            s.push(Part::quickPin,0,car*at(stop,sign>0 ? 0 : pi),Role::recovery,subject);
            if (wrap>.01) {
                const auto ground=xyz(span,sign*.736,.054);
                web(ground,blend(ground,pin,wrap));
            }
        }
        if (wrap>.01) web(xyz(span,-.736,.054),xyz(span,.736,.054));
    }
    if (t<12) for (int i=0;i<2;++i) {
        const int end=1-2*i;
        const auto age=t-.11*i,incoming=ease(age,-3,-.10),back=ease(age,4.06,5.81),leave=ease(age,8.5,12);
        const auto dist=3.4*(1-incoming)+3.04*back+4.2*leave;
        const auto p=point(at(m.pickup,m.pickupYaw),xyz(end*(.54+dist),-side*1.18));
        const auto turn=1-ease(age,-.73,-.04)-ease(age,3.97,4.59)+1.69*(ease(age,5.36,6.04)-ease(age,8.34,8.91));
        const auto angle=m.pickupYaw+(side<0 ? pi : 0)+end*side*pi/2*turn;
        const auto base=at(s.ground(xy(p),0),angle);
        const auto walk=std::min(1.,2*(std::sin(pi*incoming)+std::sin(pi*back)+std::sin(pi*leave)));
        const auto travel=3.4*incoming+3.04*back+4.2*leave;
        const auto grip=ease(age,1.93,2.83)-ease(age,3.9,4.22);
        const auto signal=i==0 ? ease(t,5.52,6.02)-ease(t,7.32,7.86) : 0;
        const auto loose=std::min(1.34,double(load.hook.z-m.pickup.z)-.146-1.24);
        const auto hand=.54*fitted+loose*(1-fitted)+m.pickup.z-origin(base).z;
        actor(s,base,rigging(age,hand,grip,signal,inverse(base,load.hook),travel,walk),Outfit::recovery,unsigned(i),Role::recovery,subject);
    }
    const auto receiver=point(at(m.landing,m.landingYaw),xyz(0,2.8*side));
    const auto base=at(s.ground(xy(receiver),0),m.landingYaw+(side>0 ? pi : 0));
    const auto signal=ease(down,-5.3,-4.6)-ease(down,0,.5);
    actor(s,base,rigging(t,0,0,signal,inverse(base,load.hook),0,0),Outfit::recovery,2,Role::recovery,subject);
}

void pushCar(const Scene& s,std::size_t driver,Vec position,double heading,int sign,
             double before,double after,double travel,bool moving)
{
    if (!s.visible(position,12)) return;
    const double approach=ease(before,-2.5,-.40),withdraw=ease(after,.60,3);
    const double grip=ease(before,-.67,0)*(1-ease(after,0,.54));
    const auto walk=std::max({std::sin(pi*approach),std::sin(pi*withdraw),
        moving ? ease(before,0,.78)*(1-ease(after,-.80,0)) : 0.});
    const double distance=1.50*approach+travel+1.72*withdraw;
    const double setback=1.50*(1-approach)+1.72*withdraw;
    const auto car=at(position,heading);
    for (int i=0;i<2;++i) {
        const int side=2*i-1;
        const auto p=point(car,xyz(.13-sign*(.47+setback),side*.80));
        const auto a=point(car,xyz(.035,side*.265,.591)),b=point(car,xyz(.225,side*.265,.591));
        const auto facing=face(blend(a,b,.5)-p),direction=heading-sign*pi/2;
        const auto turnAngle=turn(direction,facing,ease(before,-1.3,-.32))+
            std::remainder(direction+pi-facing,tau)*ease(after,.24,.97);
        const auto base=at(s.ground(xy(p),0),turnAngle);
        auto pose=walking(distance+i*.36*.86*strideLength,walk,0);
        pose.hip.z=float(.86-.14*grip);
        pose.lean=.12+.72*grip;
        pose.pitch=-.18*grip;
        auto left=inverse(base,a),right=inverse(base,b);
        if (left.x>right.x) std::swap(left,right);
        pose.hands[0]=blend(pose.hands[0],left,grip);
        pose.hands[1]=blend(pose.hands[1],right,grip);
        actor(s,base,pose,Outfit::wheel,unsigned(i),Role::recovery,unsigned(driver));
    }
}

void marshalPush(const Scene& s,const rescue::MarshalPush& job)
{
    const auto& car=s.race.cars[job.driver];
    if (s.now>=job.depart-2.5) {
        pushCar(s,job.driver,s.ground({car.x,car.y},0),car.heading,s.track.reverse ? -job.direction : job.direction,
                s.now-job.depart,-4.,job.distance,job.moving);
        return;
    }
    const auto pace=ease(s.now,job.started,job.depart-2.5);
    const auto side=rescue::sites(s.track).lifts[job.crane].side;
    const int direction=job.station>=job.post ? 1 : -1;
    for (unsigned i=0;i<2;++i) {
        const auto along=std::lerp(job.post,job.station,pace)-direction*(1.8+i*1.15);
        const auto mark=s.ground(rescue::verge(s.track,side,along,-.65),0);
        if (!s.visible(mark,12)) continue;
        const auto angle=alongHeading(s,along)+(direction<0 ? pi : 0);
        actor(s,at(mark,angle),walking(std::abs(along-job.post),1,0),Outfit::wheel,i,Role::recovery,unsigned(job.driver));
    }
}

void truckCrew(const Scene& s,const Matrix& base,double t,int side,unsigned subject)
{
    Builder controls;
    const auto cab=at(xyz(1.491,.48*side,.83),-pi/2);
    const auto winch=at(xyz(-1.21,side*.584,.823),pi/2);
    const auto checking=ease(t,-4,-1.5)-ease(t,.5,2.5);
    auto worker=[&](bool rear) {
        auto p=walking(0,0);
        p.hip=xyz(0,0,.557);
        p.lean=.126+.035*std::sin(t*3);
        p.yaw=(rear?-.45*side:.65*side*checking)+.1*std::sin(2.72*t);
        p.pitch=-.071-(rear?.39:.08)*checking+.042*std::cos(2.87*t);
        for (int i=0;i<2;++i) p.boots[i]=at(xyz((2*i-1)*.179,.431,.014));
        return p;
    };
    auto driver=worker(false),operatorPose=worker(true);
    const auto helm=at(xyz(0,.429,.916),0,0,-.55)*at({},0,.21*std::sin(t*2.1));
    const auto rim=cab*helm;
    for (int i=0;i<24;++i) {
        auto edge=[&](int j){return point(rim,xyz(.19*std::cos(j*tau/24),0,.19*std::sin(j*tau/24)));};
        controls.rod(edge(i),edge(i+1),.017,ink,7);
    }
    controls.rod(point(rim,xyz(-.19,0)),point(rim,xyz(.19,0)),.02,ink);
    controls.rod(origin(rim),point(rim,xyz(0,.406)),.034,ink);
    controls.ball(origin(rim),xyz(.067,.062,.067),navy);
    controls.box(xyz(-1.21,.584*side,1.151),xyz(.38,.39,.33),ink);
    controls.box(xyz(-1.271,.584*side,1.28),xyz(.442,.474,.084),steel);
    controls.box(xyz(-1.022,.584*side,1.557),xyz(.077,.448,.532),ink);
    controls.box(xyz(-1.02,.584*side,1.887),xyz(.111,.263,.15),navy);
    controls.box(xyz(-1.927,.584*side,1.13),xyz(.102,.559,.69),navy);
    controls.box(xyz(-1.758,.584*side,1.485),xyz(.425,.583,.056),gold);
    for (int i=0;i<2;++i) {
        const int hand=i*2-1;
        driver.hands[i]=point(helm,xyz(hand*.19,0));
        const auto pull=ease(t,-2.81+.33*hand,-1.47+.31*hand)-ease(t,-.43+.12*hand,.28+.12*hand);
        auto pivot=at(xyz(hand*.179,.473,.684),0,0,.626*pull-.121+.072*std::sin(2.8*t+hand));
        operatorPose.hands[i]=point(pivot,xyz(0,0,.248));
        const auto tip=point(winch,operatorPose.hands[i]);
        controls.rod(point(winch,origin(pivot)),tip,.017,metal);
        controls.ball(tip,xyz(.039,.039,.047),red);
        controls.ball(xyz(1.281+.081*std::cos(14*t+hand*1.4),hand*.624+.081*std::sin(14*t+hand*1.4),2.665),
                      xyz(.052,.071,.061),0xffde58);
    }
    actor(s,base*cab,driver,Outfit::recovery,1,Role::recovery,subject);
    actor(s,base*winch,operatorPose,Outfit::recovery,2,Role::recovery,subject);
    s.frame.cloth.push_back({std::move(controls.data),base,-1});
}

void tow(const Scene& s,const rescue::Recovery& job,Vec position,double heading)
{
    if (job.push || !job.route() || s.now<job.depart-5 || s.now>=job.ready() || !s.visible(position,40)) return;
    const int sign=job.route()>0 ? 1 : -1;
    const auto before=std::max(0.,job.depart-s.now-1.5),after=std::max(0.,s.now-job.arrival()-.5);
    const auto offset=(job.medical ? 5.62 : 3.95)+before*before+1.7*after*after;
    auto along=job.along(s.now);
    double low=0,high=offset*2.5;
    for (int i=0;i<13;++i) {
        const double d=(low+high)/2;
        const auto p=rescue::verge(s.track,job.call.side,along+sign*d);
        if ((p-xy(position)).length()<offset) low=d; else high=d;
    }
    along+=sign*(low+high)*.5;
    const auto p=rescue::verge(s.track,job.call.side,along);
    const auto base=at(s.ground(p,0),alongHeading(s,along)+(sign<0 ? pi : 0));
    const auto subject=unsigned(job.call.driver);
    s.push(job.medical ? Part::heavyTruck : Part::tractor,0,base,Role::recovery,subject);
    const double radius=job.medical?.346:.306;
    const double spin=(std::abs(job.along(s.now)-job.call.station)+offset)/radius;
    auto axle=[&](double x) {
        for (int side:{-1,1}) {
            const auto wheel=base*at(xyz(x,side*(job.medical?.864:.53),radius),0,spin);
            s.push(Part::vehicleWheel,job.medical?1u:0u,wheel,Role::recovery,subject);
        }
    };
    if (job.medical) {
        for (double x:{-1.84,-1.02,1.65}) axle(x);
        truckCrew(s,base,s.now-job.depart,-job.call.side*sign,subject);
    } else {axle(-.77);axle(.78);}
    if (!before && !after) {
        const auto a=point(base,xyz(job.medical ? -2.69 : -1.23,0,.32));
        const auto b=point(at(position,heading),xyz(sign>0 ? 2.09 : -1.52,0,.31));
        s.push(Part::drawbar,0,bone(a,b,1),Role::recovery,subject);
    }
}

} // namespace

void responders(const Scene& s)
{
    const auto posts=rescue::sites(s.track).fire;
    for (unsigned i=0;i<posts.size();++i) {
        const int signedPost=posts[i],station=std::abs(signedPost),side=signedPost>0 ? 1 : -1;
        const auto it=s.live.dispatch.calls.find(station);
        const auto* call=it==s.live.dispatch.calls.end() || s.now<it->second.started || it->second.clear(s.now) ? nullptr : &it->second;
        if (!call && !s.view.standby) continue;
        const auto bay=fireBay(s,station,side);
        const ResponseScene response(s,call?call->station:station);
        const auto& scene=response.scene;
        const auto target=call ? fireTarget(scene,*call) : point(bay,xyz(0,4,1));
        if (!s.visible(origin(bay),8) && (!call || !s.visible(target,16+std::abs(call->route())))) continue;
        const auto muzzle=firefighter(scene,station,side,i,bay,call,false,target);
        firefighter(scene,station,side,i,bay,call,true,target);
        if (call && call->fire) {
            const auto [heat,spray]=call->suppression(s.now);
            if (heat || spray) s.frame.suppression.push_back({call->driver,target,muzzle,heat,spray,s.now-call->started});
        }
    }
    for (const auto& job:s.live.dispatch.pickups) pickup(s,job);
    for (const auto& job:s.live.dispatch.clearances) clearance(s,job);
}

void recoveries(const Scene& s)
{
    const auto lifts=rescue::sites(s.track).lifts;
    if (lifts.empty()) return;
    if (const auto* job=s.live.dispatch.pushing())
        marshalPush(ResponseScene(s,job->along(job->distance)).scene,*job);
    // Dispatch assigns a safe berth clear of other emergency vehicles.
    // Keep the retired chassis on the same datum as the rescue workers
    // until a tow or crane takes exclusive control of its transform.
    auto park=[&](const rescue::Call& call) {
        if (!call.retired || s.now<call.started ||
            std::ranges::find(s.frame.loads,call.driver,&Load::driver)!=s.frame.loads.end()) return;
        for (const auto& job:s.live.dispatch.recoveries)
            if (job.call.driver==call.driver && s.now>=job.started) return;
        const ResponseScene response(s,call.station);
        s.frame.loads.push_back({call.driver,response.scene.ground(call.point,0),alongHeading(s,call.station),false});
    };
    for (const auto& job:s.live.dispatch.medical) park(job.call);
    for (const auto& [post,call]:s.live.dispatch.calls) park(call);
    for (unsigned i=0;i<lifts.size();++i) {
        const auto station=lifts[i].station;
        const rescue::Recovery* active=nullptr;
        for (const auto& job:s.live.dispatch.recoveries)
            if (job.crane==station && s.now>=job.ready()-5 && s.now<job.end()) {active=&job;break;}
        if (!active && !s.view.standby) continue;
        const auto m=mount(s,i,active);
        crane(s,m,lift(s,m,active).hook,unsigned(station));
    }
    for (const auto& job:s.live.dispatch.recoveries) {
        if (s.now<job.started || s.now>=job.end()) continue;
        const auto it=std::ranges::find(lifts,job.crane,&rescue::Crane::station);
        if (it==lifts.end()) continue;
        const auto m=mount(s,unsigned(it-lifts.begin()),&job);
        const ResponseScene response(s,job.along(s.now));
        const auto& scene=response.scene;
        auto load=lift(s,m,&job);
        if (!job.direct && s.now<job.arrival()) {
            const auto along=job.along(s.now);
            load.car=scene.ground(rescue::verge(s.track,job.call.side,along),0);
            load.yaw=alongHeading(s,along);
        }
        s.frame.loads.push_back({job.call.driver,load.car,load.yaw,s.now>=job.lift() && s.now<job.landed()});
        if (job.marshalled && s.now>=job.lift()) s.frame.extracted.push_back(job.call.driver);
        tow(scene,job,load.car,load.yaw);
        if (job.marshalsAt(s.now))
            pushCar(scene,job.call.driver,load.car,load.yaw,job.route()>0 ? 1 : -1,s.now-job.depart,
                    s.now-job.arrival(),std::abs(job.along(s.now)-job.call.station),true);
        tackle(s,job,m,load);
    }
}

} // namespace df::personnel::detail
