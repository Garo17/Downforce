#include "adelaide_response.hpp"
#include "suzuka_pit.hpp"
#include <algorithm>
#include <format>

namespace df::adelaide {
namespace {
using namespace personnel::detail;
using personnel::detail::ease;
using personnel::Part;
using personnel::Role;

struct Survey {
    const Scene& scene;
    std::pair<CircuitPoint,CircuitPoint> sample(double station) const {
        const auto& road=scene.track.route;
        int n=int(road.size()),i=int(std::floor(station));
        auto at=[&](int k){return road[(k%n+n)%n];};
        auto norm=[&](int k){auto d=(at(k+1)-at(k-1)).right();return d*(1/std::max(.001,d.length()));};
        double f=station-i;
        return {at(i)*(1-f)+at(i+1)*f,norm(i)*(1-f)+norm(i+1)*f};
    }
    Matrix platform(int station,double height,bool control=false) const {
        auto [p,n]=sample(station);
        auto forward=n*-1,side=forward.right()*-1;
        if (scene.track.originalSuzuka()) {
            const auto& line=scene.track.gates.front();
            // Place the control booth against the Japanese tower and
            // the dispatch crew on the roofs of the service buildings.
            p=line.center+line.forward*(control?10.:double(station))+line.forward.right()*(control?27.4:36.);
            return basis(xyz(side),xyz(forward),xyz(0,0,1),xyz(p,scene.ground(p)+height));
        }
        p=p+n*(control?24.25:27.);
        double z=scene.ground(p);
        if (control) {
            for (double u:{-15.,15.}) for (double v:{-5.5,5.22})
                z=std::max(z,scene.ground(p+side*u+forward*v));
            p=p+side*7.72+forward*4.15;
        }
        return basis(xyz(side),xyz(forward),xyz(0,0,1),xyz(p,z+height));
    }
};

void detailMesh(const Scene& s,const Matrix& base,Builder b)
{
    s.frame.cloth.push_back({std::move(b.data),base,-1});
}

Actor seated(double z) {
    auto p=walking(0,0);
    p.hip=xyz(0,0,z);
    for (int k=0;k<2;++k) {
        const int side=k?1:-1;
        p.boots[k]=at(xyz(.15*side,.491,z-.449));
        p.hands[k]=xyz(.22*side,.396,z+.331);
    }
    return p;
}

Matrix safety(const Survey& survey)
{
    const auto& s=survey.scene;
    const auto& d=s.live.director;
    const bool japan=s.track.originalSuzuka();
    const auto bay=japan?suzuka::pit::safetyBay:40.;
    const auto station=d.car.value_or(bay);
    const bool returning=d.car && (d.phase==Flag::in || d.returning);
    auto centre=[&](double at) {
        auto [p,n]=survey.sample(at);
        if (japan) {
            const auto& line=s.track.gates.front();
            const double u=returning?at-d.returnAt:at;
            const double lane=returning?ease(u,-363,-325):1.-ease(u,259,306);
            const auto pit=line.center+line.forward*u+line.forward.right()*suzuka::pit::centre(u);
            return p+(pit-p)*lane;
        }
        double lane=returning?ease(std::remainder(at,double(s.track.route.size())),-294,-222):
                              1-ease(at,56,142);
        return p+n*(11*lane);
    };
    auto a=centre(station-2),p=centre(station),z=centre(station+2);
    auto f=z-a,h=f.right()*(.78/std::max(.001,f.length()));
    auto floor=[&](CircuitPoint q) {
        if (!japan) return s.ground(q);
        auto levels=s.track.surveyHeight();
        const int i=int(std::round(station))%int(levels.size());
        return s.track.drivingHeight(q.x,q.y,levels[i]);
    };
    auto base=at(xyz(p,floor(p)),yaw(f),-std::atan2(floor(z)-floor(a),4.),
                 std::atan2(floor(p+h)-floor(p-h),1.56));
    if (!s.visible(origin(base),8)) return base;
    s.push(Part::safetyCar,0,base,Role::observer,0);
    auto k=2*(p-a).cross(z-p)/std::max(.001,(p-a).length()*(z-p).length()*f.length());
    for (int axle:{-1,1}) for (int side:{-1,1}) {
        const double steer=axle>0?std::atan2(2*1.315*k,1-.78*side*k):0;
        auto wheel=base*at(xyz(axle*1.315,side*.78,.309),steer,(station-bay)/.309);
        s.push(Part::safetyTyre,0,wheel,Role::observer,0);
    }
    if (d.car) {
        Builder lights;
        for (int i=0;i<4;++i) {
            double y=(i%2?1.:-1.)*(i<2?.525:.262);
            bool flash=(int(s.now*7.5)+i)%2==0;
            auto colour=flash?(d.phase==Flag::in?0x63ed79:0xffc00f):0xb04912;
            lights.box(xyz(-.175,y,1.614),xyz(.225,.26,.131),colour,.72f);
            if (flash) lights.box(xyz(-.175,y,1.682),xyz(.208,.23,.018),0xffec8d);
        }
        for (int side:{-1,1}) lights.box(xyz(-2.304,side*.516,.63),xyz(.028,.379,.159),
                                           d.brakeAt>=0 && s.now-d.brakeAt<2?0xfe1408:0xb2281a);
        detailMesh(s,base,std::move(lights));
    }
    return base;
}

Matrix control(const Survey& survey)
{
    const auto& s=survey.scene;
    const auto& d=s.live.director;
    auto base=survey.platform(8,7.95,true);
    if (!s.visible(origin(base),9)) return base;
    s.push(Part::controlTower,s.track.originalSuzuka(),base,Role::observer,0);
    bool redFlag=d.phase==Flag::red || d.phase==Flag::restart;
    auto paint=redFlag?red:d.phase==Flag::racing || d.phase==Flag::green?0x50edaa:gold;
    const char* state=redFlag?"RED FLAG":d.escort()?"SAFETY CAR":d.phase==Flag::racing || d.phase==Flag::green?"RACING":"CAUTION";
    Builder board;
    board.box(xyz(0,-1.51,1.932),xyz(5.996,.317,.768),ink);
    responseType(board,state,xyz(-1.314,-1.34,1.932),xyz(2.747,0),xyz(0,0,.389),paint);
    int now=int(s.now);
    responseType(board,std::format("{:02}:{:02}",now/60,now%60),xyz(1.837,-1.34,1.932),xyz(1.684,0),xyz(0,0,.391),white);
    for (int i=0;i<3;++i) {
        board.ball(xyz(.286+i*.201,-1.311,1.919),xyz(.075,.075,.075),i==(redFlag?0:d.escort()?1:2)?paint:steel);
        double time=s.now+i*1.741;
        auto pose=walking(0,0,.081-.047*std::sin(time*1.51));
        double response=std::max(0.,1-std::abs(s.now-d.since-1.1)*.612);
        pose.yaw=.54*std::sin(time*.616)+response*(1-i)*.36;
        pose.pitch=-.104+.082*std::cos(time);
        pose.hands[0]=xyz(-.24,.442,1.13);
        pose.hands[1]=xyz(.317,.422,1.106);
        if (i==1) pose.hands[1]=xyz(.27,.484,1.14+.31*response);
        else if (i==0) {
            pose.lean=.24;pose.pitch=-.29;pose.hands[1]=xyz(.318+.082*std::sin(time*7),.48,1.086);
        } else {
            double lift=ease(std::sin(time*.91)+response,-.54,.33);
            pose.hands[1]=blend(pose.hands[1],xyz(.162,.096,1.515),lift);
        }
        auto where=base*at(xyz((i-1)*1.78,.284));
        actor(s,where,pose,Outfit::pit,2+i,Role::observer,0);
        if (i==2) s.push(Part::radio,0,where*at(pose.hands[1]),Role::observer,0);
    }
    detailMesh(s,base,std::move(board));
    return base;
}

Response fire(const Survey& survey,double age,int id)
{
    auto base=survey.platform(-182,9);
    const auto& s=survey.scene;
    s.push(Part::fireAppliance,s.track.originalSuzuka(),base,Role::fire,id);
    auto operatorRig=seated(.47);
    operatorRig.yaw=.47*std::sin(age);
    actor(s,base*at(xyz(2.45,.69,1.02),-pi/2),operatorRig,Outfit::fire,1,Role::fire,id);
    const auto station=base*at(xyz(-1.065,1.858),pi+.55);
    auto valve=walking(0,0,.19+.22*ease(age,.3,2.4));
    valve.pitch=-.32;valve.twist=.115*std::sin(age*3);
    valve.hands[0]=inverse(station,point(base,xyz(-1.426,1.565,1.385)));
    valve.hands[1]=inverse(station,point(base,xyz(-1.116+.077*std::sin(9*age),1.542,1.505+.056*std::cos(9*age))));
    actor(s,station,valve,Outfit::fire,3,Role::fire,id);
    auto hose=walking(0,0,.274+.056*std::cos(2*age));
    hose.hands[0]=xyz(-.103,.46,1.149);hose.hands[1]=xyz(.122,.299,1.162);
    hose.yaw=.208*std::sin(1.3*age);
    auto nozzle=base*at(xyz(-2.99,2.16),.54);
    actor(s,nozzle,hose,Outfit::fire,5,Role::fire,id);
    s.push(Part::nozzle,0,nozzle*at(hose.hands[0]),Role::fire,id);
    auto chief=walking(0,0);
    auto up=ease(age,2.71,3.92);
    chief.hands[1]=blend(chief.hands[1],xyz(.11,.22,1.476),up);
    chief.hands[0]=xyz(-.38,.34,1.049+.28*std::sin(age*3.6));
    chief.yaw=.416*std::sin(age*1.183);
    chief.pitch=-.124*up;
    auto command=base*at(xyz(1.74,2.04),.1);
    actor(s,command,chief,Outfit::fire,7,Role::fire,id);
    s.push(Part::radio,0,command*at(chief.hands[1]),Role::fire,id);
    Builder flash;
    for (int sign:{-1,1}) flash.ball(xyz(3.1,sign*.67,3.211),xyz(.137,.137,.098),
        std::sin(age*19)*sign>0?0x78ddff:0x135591);
    detailMesh(s,base,std::move(flash));
    if (age<2) return {"FIRE ENGINE",base,xyz(.27,.48,1.94),xyz(6.1,12.9,1.54),10.5f};
    if (age<4) return {"PUMP CREW",base,xyz(-1.72,1.48,1.30),xyz(1.90,5.1,.83),4.73f};
    return {"INCIDENT COMMAND",base,xyz(1.86,2.13,1.33),xyz(.54,3.05,.34),2.1f};
}

Response flight(const Survey& survey,double t,int id)
{
    const auto& s=survey.scene;
    const auto base=survey.platform(-120,26);
    double age=std::max(0.,t-4.15),forward=std::max(0.,age-1.49),bank=ease(forward,0,2.39);
    auto move=xyz(.148*forward*forward,.88*forward*forward,1.495+.298*age*age);
    const auto air=base*at(move,-.26*bank,.122*bank,-.116*bank);
    s.push(Part::flightPad,0,base,Role::medic,id);
    s.push(Part::rescueCabin,0,air,Role::medic,id);
    s.push(Part::airBlade,0,air*at(xyz(0,-1.44,2.234),tau*6.87*t),Role::medic,id);
    s.push(Part::tailRotor,0,air*at(xyz(-.274,-8.937,1.7),0,0,tau*31.5*t),Role::medic,id);
    for (int i=0;i<2;++i) {
        auto p=seated(.285);
        for (int foot=0;foot<2;++foot) p.boots[foot]=at(xyz((2*foot-1)*.148,.526,-.064));
        p.yaw=i?.38*std::sin(1.48*t):-.214+.349*std::sin(.764*t);
        p.pitch=-.142+.151*std::cos(t+i);
        p.hands[0]=xyz(-.23,.413,.504+.028*bank);
        p.hands[1]=xyz(.144,.351,.588);
        if (i) p.hands[1]=blend(p.hands[1],xyz(.15,.059,.895),ease(t,1.,2.5)-ease(t,3.5,4.15));
        actor(s,air*at(xyz((2*i-1)*.463,.89)),p,i?Outfit::medic:Outfit::fire,4+i,Role::medic,id);
    }
    if (t<2.25) return {"AIR RESCUE",base,xyz(0,1.22,2.22),xyz(.144,3.89,.065),2.76f};
    if (t<3.85) return {"FLIGHT MEDIC",base,xyz(.463,1.02,2.345),xyz(.104,2.47,.036),1.333f};
    return {"AIR RESCUE",base,move+xyz(0,-1.66,.289),xyz(16.8,10.3,12.3),15.8f};
}

Response handover(const Survey& survey,double t,int id)
{
    const auto& s=survey.scene;
    auto base=survey.platform(-70,9);
    s.push(Part::hospital,s.track.originalSuzuka(),base,Role::medic,id);
    for (int i=0;i<3;++i) {
        auto p=walking(0,0,.18+.21*std::sin(.7*t+i)*std::sin(.7*t+i));
        p.yaw=.174*std::cos(1.76*t+i);p.pitch=-.24;
        p.hands[0]=xyz(-.214,.433,1.115);
        p.hands[1]=xyz(.265,.512,1.118+.062*std::sin(t*2+i));
        if (!i) {
            p.hands[0]=xyz(-.343,.208,1.412);
            p.yaw=.31*std::sin(.74*t)-.28;
        } else if (i==2) {
            p.hands[0]=xyz(-.107,.34,1.274);p.hands[1]=xyz(.084+.068*std::sin(t*9),.352,1.317);
        }
        const auto position=base*at(xyz((i-1)*.84,-.649),.19*(i-1));
        actor(s,position,p,i==1?Outfit::doctor:Outfit::medic,3+i,Role::medic,id);
    }
    Builder kit;
    kit.box(xyz(.866,-.217,1.296),xyz(.273,.029,.296),0xe6d0ab);
    for (int i=0;i<5;++i)kit.box(xyz(.856,-.201,1.242+.023*i),xyz(.191,.003,.007),ink);
    auto pulse=[&](double u) {
        double offset=cycle(1.14*t-1.61*u);
        double value=.011*std::sin(39*offset)+.154*std::exp(-1450*(offset-.49)*(offset-.49))
                  -.071*std::exp(-1290*(offset-.53)*(offset-.53));
        return xyz(-1.727+.575*u,-.434,1.482+value);
    };
    for (int i=0;i<72;++i)kit.rod(pulse(i/72.),pulse((i+1)/72.),.005,0x56ee89,4);
    responseType(kit,std::format("{:02}",id+7),xyz(-1.685,-.432,1.641),xyz(.081,0),xyz(0,0,.039),gold);
    detailMesh(s,base,std::move(kit));
    if (t<2.5) return {"MEDICAL CENTRE",base,xyz(-.15,-.14,1.14),xyz(.32,5.7,1.34),4.98f};
    if (t<5.45) return {"MEDICAL CENTRE",base,xyz(-1.07,-.14,1.335),xyz(1.09,2.91,.46),2.24f};
    return {"MEDICAL CENTRE",base,xyz(.25,-.19,1.325),xyz(-.85,3.15,.59),2.34f};
}

Response incident(const Survey& survey,int id)
{
    const auto& s=survey.scene;
    const auto& d=s.live.dispatch;
    const double now=s.now;
    const auto index=std::size_t(id);
    const auto& c=s.race.cars.at(id);
    auto base=at(xyz(c.x,c.y,c.z),c.heading);
    for (const auto& load:s.frame.loads)
        if (load.driver==index) base=at(load.origin,load.heading);
    auto vehicle=[&](Part part) {
        for (const auto& instance:s.frame.instances)
            if (instance.mesh.part==part && instance.subject==index) return instance.model;
        return base;
    };
    for (const auto& [post,call]:d.calls) if (call.driver==index && call.fire && call.retired) {
        double age=now-call.started-1;
        if (age>=0 && age<6 && now<call.arrival()) return fire(survey,age,id);
    }
    for (const auto& j:d.medical) if (j.call.driver==index && now<j.end()) {
        double start=j.call.started+(j.call.fire?7:1);
        if (start+8<=j.call.arrival() && now>=start && now<start+8)
            return flight(survey,now-start,id);
        if (now<j.arrival()-5) continue;
        int side=-j.call.side;
        if (now<j.arrival()+.4)
            return {"MEDICAL CAR",vehicle(Part::responseCar),xyz(0,0,1),xyz(5,8*side,1.15),8.6f};
        if (now<j.ambulance()+1)
            return {"MEDICAL RESPONSE",base,xyz(0,side,1.1),xyz(-4,16*side,4),24};
        if (now<j.extract())
            return {"ASSESSMENT",base,xyz(0,.63*side,.95),xyz(-3.9,4.2*side,4.4),4.4f};
        if (now<j.lift()-.6)
            return {"EXTRACTION TEAM",base,xyz(0,-.29*side,1.08),xyz(-.98,3.32*side,3.28),3.38f};
        if (now<j.lift()+1.55)
            return {"EXTRICATION",base,xyz(0,.27*side,1),xyz(.7,5.43*side,3.68),4.26f};
        if (now<j.lift()+3.1)
            return {"EXTRICATION",base,xyz(0,1.3*side,1),xyz(-2.9,6.8*side,2.5),5.95f};
        if (now<j.loaded()+.4)
            return {"TRANSFER",base,xyz(3.6,side,1),xyz(-4.6,7.2*side,2.1),9};
        double sweep=ease(now,j.depart(),j.depart()+3);
        return {"DEPARTURE",vehicle(Part::ambulance),xyz(.45,0,1.2),xyz(10,(9.3*sweep-1.8)*side,1.55),7.5f};
    }
    for (const auto& [post,call]:d.calls) if (call.driver==index && call.retired && now<call.leave()) {
        const auto stage=call.fire && now<call.out()?"FIRE RESPONSE":"RESCUE";
        return {stage,base,xyz(-.75,0,.95),xyz(-4,-8*call.side,1.9),9.6f};
    }
    for (const auto& job:d.recoveries) if (job.call.driver==index && now<job.end()) {
        int side=-job.call.side,sign=job.route()>0?1:-1;
        if (job.medical && !job.push && now<job.lift()) {
            double t=now-job.started-6.75;
            if (t>=0 && t<8) return handover(survey,t,id);
        }
        if (now>=job.lift() && now<job.landed())
            return {"CRANE LIFT",base,xyz(0,0,.8),xyz(11,15*side,5),19};
        if (job.marshalsAt(now))
            return {"MARSHALS PUSHING",base,xyz(0,0,.8),xyz(-5*sign,8*side,2.6),10};
        if (job.medical && !job.push && job.route()!=0 && now>=job.depart-5 && now<job.ready()-3.5) {
            auto truck=vehicle(Part::heavyTruck);
            side*=sign;
            double t=now-job.depart;
            if (t>=-3.65 && t<-1.68)
                return {"WINCH OPERATOR",truck,xyz(-1.29,.43*side,1.58),xyz(-2.3,3.9*side,.94),2.77f};
            if (t>=-1.68 && t<.18)
                return {"RECOVERY DRIVER",truck,xyz(1.58,.44*side,1.85),xyz(.95,3.92*side,.19),2.24f};
            if (t>=.18)
                return {"HEAVY RECOVERY",truck,xyz(-2.26,0,1.16),xyz(4.9,12.24*side,3.68),12.65f};
            return {"RECOVERY",truck,xyz(-3,0,1.13),xyz(5.5,14.34*side,3.69),15.8f};
        }
        return {job.direct?"CRANE RECOVERY":"RECOVERY",base,xyz(1.1,0,1),xyz(4.5,9*side,2.3),11};
    }
    return {"AWAITING MEDICAL",base,xyz(0,0,.9),xyz(-5,-9,2.3),13};
}
} // namespace

Response direction(const personnel::detail::Scene& world,const df::View& view)
{
    const Survey road{world};
    auto box=control(road);
    auto car=safety(road);
    if (view.lens==Lens::incident) return incident(road,view.focus);
    if (view.lens==Lens::control) {
        if (world.live.director.car) return {"SAFETY CAR",car,xyz(0,0,1),xyz(7.4,-5.2,1.5),8.4f};
        return {"RACE CONTROL",box,xyz(0,0,1.44),xyz(.42,9.1,.74),7.69f};
    }
    return {};
}

Camera Response::camera(float aspect,Vec& origin) const
{
    using namespace personnel::detail;
    origin=point(base,aim);
    const auto delta=personnel::detail::direction(base,offset);
    const auto distance=norm(delta);
    Camera cam{};
    cam.eye=origin+delta;
    cam.forward=unit(origin-cam.eye);
    const auto right=unit(cross(xyz(0,0,1),cam.forward));
    const auto up=unit(cross(cam.forward,right));
    cam.project(right,up,float(2*distance/span),aspect,0,.07f);
    return cam;
}
} // namespace df::adelaide
