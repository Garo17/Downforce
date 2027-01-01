#include "personnel_internal.hpp"
#include "random_stream.hpp"
#include "suzuka_pit.hpp"
#include "circuit_period.hpp"

namespace df::personnel::detail {
namespace {
constexpr Role role=Role::garage;
constexpr double loadY=1.119,stackY=2.56,barY=.40,barZ=.96,wheelRadius=.092;
const Vec dock=xyz(.20,.425,.768);
constexpr std::array bedHeight{.751,.418},stackHeight{.135,.468};
constexpr std::array axles{.738,1.396};
constexpr std::array trolleyColours{0xbe392c,0x3b6d8a,0x42755e};

struct Space {
    const Stage& stage;
    CircuitPoint mark,forward;
    int side;
    unsigned subject;
    CircuitPoint world(double x,double y) const {return mark+forward*y-forward.right()*x;}
    Matrix floor(double x,double y,double turn=0) const {
        return at(stage.ground(world(x,y),0),yaw(forward)-pi/2+turn);
    }
    Matrix trolley(double y) const {
        const auto p=world(0,y);
        const auto z=stage.ground(p);
        const auto pitch=std::atan2(z-stage.ground(world(1,y)),1.);
        const auto bank=std::atan2(stage.ground(world(0,y+1))-z,1.);
        return at(xyz(p,z),yaw(forward)-pi/2,pitch,bank);
    }
    void prop(Part part,const Matrix& pose,unsigned variant=0) const {stage.push(part,variant,pose,role,subject);}
    void person(const Matrix& base,const Actor& pose,unsigned face) const {
        actor(stage,base,pose,Outfit::pit,face,role,subject);
    }
};

struct Visit {
    double start,park,work,done,home;
    bool collecting;
};
struct Round {
    Visit delivery,collection;
    double check,checked,end;
};
struct Schedule {
    std::array<Round,3> rounds;
    double offset;
};

Visit trip(RandomStream& rng,double start,double reach,bool collecting) {
    const auto park=start+reach/rng.uniform(.79,1.09);
    const auto work=park+rng.uniform(.5,1.65);
    const auto done=work+rng.uniform(10.6,13.9);
    return {start,park,work,done,done+reach/rng.uniform(.67,.88),collecting};
}

Schedule schedule(unsigned index,double reach) {
    RandomStream rng("garage rounds/"+std::to_string(index));
    Schedule out{};
    double start=0;
    for (auto& round:out.rounds) {
        round.delivery=trip(rng,start,reach,false);
        round.check=round.delivery.home+rng.uniform(1.15,4.9);
        round.checked=round.check+rng.uniform(13.6,18.8);
        round.collection=trip(rng,round.checked+rng.uniform(4.6,14.8),reach,true);
        round.end=round.collection.home+rng.uniform(6.9,16.2);
        start=round.end+rng.uniform(.6,2.6);
    }
    out.offset=rng.uniform(0,out.rounds.back().end);
    return out;
}

double walkWeight(double p) {return ease(p,0,.16)*ease(p,1,.84);}

void engineer(const Space& space,unsigned face,double position,double distance,double walk,double turn,double checking) {
    const auto base=space.floor(0,position,turn);
    auto pose=walking(distance,walk);
    pose.pitch=-.08-.49*checking;
    pose.yaw=.18*std::sin(space.stage.now*1.14+face)*(1-checking);
    pose.lean+=.09*checking;
    const auto board=at(blend(xyz(-.275,.13,.78),xyz(-.04,.38,1.17),checking),-.19,0,.16+.38*checking);
    pose.hands[0]=point(board,xyz(-.127,-.035,-.02));
    pose.hands[1]=blend(pose.hands[1],
        point(board,xyz(.06*std::sin(space.stage.now*7),.04,.035)),checking);
    space.prop(Part::clipboard,base*board);
    space.person(base,pose,face);
}

void engineerVisit(const Space& space,const Visit& visit,double time,unsigned face) {
    // The engineer comes from beyond the stack and leaves before
    // the mechanic pulls the trolley away.
    const double approach=visit.park+.5,departure=visit.done-3.3;
    const auto out=ease(time,visit.start+.55,approach),back=ease(time,departure,visit.done-.3);
    const auto travel=out-back;
    const auto checking=ease(time,approach+.35,approach+1.12)*ease(time,departure,departure-.8);
    const auto turn=pi*(1-ease(back,0,.18)*ease(time,visit.home,visit.done-.3));
    engineer(space,face,5.5-1.94*travel,1.94*(out+back),
        std::max(walkWeight(out),walkWeight(back)),turn,checking);
}

void walkingRound(const Space& space,double reach,unsigned face) {
    const double speed=1.20+.055*(space.subject%5),travel=reach/speed;
    const double time=std::fmod(space.stage.now+space.subject*9.7,2*travel+16.5+space.subject%3);
    const auto out=ease(time,2,2+travel),back=ease(time,10+travel,10+2*travel);
    const double reading=ease(time,2.6+travel,3.4+travel)*ease(time,8.5+travel,7.9+travel);
    const auto turn=pi*ease(time,9.1+travel,10+travel)*ease(time,12+2*travel,10.9+2*travel);
    engineer(space,face,reach*(out-back)-reach*.5,reach*(out+back),
        std::max(walkWeight(out),walkWeight(back)),turn,reading);
}

Matrix onBed(const Matrix& trolley,int tyre) {return trolley*at(xyz(0,loadY,bedHeight[tyre]),0,0,pi/2);}
Matrix onApron(const Space& space,int tyre) {return space.floor(0,stackY)*at(xyz(0,0,stackHeight[tyre]),0,0,pi/2);}

void workTyres(const Space& space,const Visit& visit,double time,const Matrix& trolley,unsigned face) {
    const auto progress=std::min(1.999999,2*fraction((time-visit.work)/(visit.done-visit.work)));
    const int step=int(progress),tyre=visit.collecting?1-step:step,other=1-tyre;
    const double p=progress-step;
    const auto lift=ease(p,.23,.39),carry=ease(p,.39,.65),lower=ease(p,.65,.81);
    const auto grip=ease(p,.16,.23)*ease(p,.88,.81);
    const double startY=visit.collecting?stackY:loadY,finishY=visit.collecting?loadY:stackY;
    const double side=space.side;
    const auto approach=ease(p,0,.23),retreat=ease(p,.81,1);
    const auto standing=ease(p,0,.20)*ease(p,1,.84);
    const double x=side*.76*standing;
    const double y=(1-retreat)*std::lerp(startY*approach,finishY,carry);
    const auto faceTyre=side*pi/2;
    const auto heading=faceTyre*ease(p,.08,.23)*ease(p,1,.87);
    const auto body=space.floor(x,y,heading);
    const auto from=visit.collecting?onApron(space,tyre):onBed(trolley,tyre);
    const auto to=visit.collecting?onBed(trolley,tyre):onApron(space,tyre);
    const auto raised=point(body,xyz(0,.37,.90));
    const auto position=blend(blend(origin(from),raised,lift),origin(to),lower);
    const auto load=ease(p,.24,.39)*ease(p,.81,.65);
    const auto rotation=turn(0,heading,load);
    const auto wheel=at(position,yaw(space.forward)-pi/2+rotation,0,(1-load)*pi/2);
    auto pose=walking(approach*startY+carry*std::abs(finishY-startY)+retreat*finishY,
        std::max({walkWeight(approach),walkWeight(carry),walkWeight(retreat)}),
        .88*grip*(1-load));
    pose.pitch=-.18-.43*grip;
    for (int i=0;i<2;++i) {
        const int hand=side<0?1-i:i;
        const double across=(2*hand-1)*(tyre?.29:.25);
        const auto rim=point(wheel,blend(xyz(.10*side,0,across),xyz(across,0,0),load));
        pose.hands[i]=blend(pose.hands[i],inverse(body,rim),grip);
    }
    const bool otherOnBed=visit.collecting?step==1:step==0;
    space.prop(Part::tyre,wheel,unsigned(tyre));
    space.prop(Part::tyre,otherOnBed?onBed(trolley,other):onApron(space,other),unsigned(other));
    space.person(body,pose,face);
}

void checkPressure(const Space& space,double progress,double reach,const Matrix& trolley,unsigned face) {
    const auto out=ease(progress,.07,.36),back=ease(progress,.64,.93);
    const auto walkingToStack=out-back;
    const double near=space.side*.69;
    const auto body=space.floor(near*ease(progress,.025,.12)*ease(progress,.975,.89),
        std::lerp(-reach,stackY,walkingToStack),
        space.side*pi/2*ease(progress,.29,.38)*ease(progress,.72,.62)+pi*ease(back,0,.13)*ease(back,1,.87));
    const auto touch=ease(progress,.39,.48)*ease(progress,.64,.57);
    const auto hand=ease(progress,0,.085)*ease(progress,1,.92);
    auto pose=walking((reach+stackY)*(out+back),std::max(walkWeight(out),walkWeight(back)),.95*touch);
    pose.pitch=-.19-.60*touch;
    const auto socket=point(trolley,dock);
    const auto carry=point(body,xyz(.23,.19,.84));
    const auto valve=point(onApron(space,1),xyz(.153*space.side,.198,-.065));
    const auto gauge=at(blend(blend(socket,carry,hand),valve,touch),heading(body),0,.30*touch);
    pose.hands[1]=blend(pose.hands[1],inverse(body,point(gauge,xyz(0,0,.09))),hand);
    space.prop(Part::pressureGauge,gauge);
    space.person(body,pose,face);
}

void pairedRound(const Space& space,const Schedule& schedule,double reach,unsigned face,unsigned partner) {
    const auto time=std::fmod(space.stage.now+schedule.offset,schedule.rounds.back().end);
    const auto round=std::ranges::find_if(schedule.rounds,[time](const Round& r){return time<r.end;});
    const auto& visit=time<round->collection.start?round->delivery:round->collection;
    const auto out=ease(time,visit.start,visit.park),back=ease(time,visit.done,visit.home);
    const auto travel=out-back,along=reach*(travel-1);
    const auto trolley=space.trolley(along);
    space.prop(Part::tyreTrolley,trolley,space.subject%trolleyColours.size());
    for (double y:axles) for (int side:{-1,1})
        space.prop(Part::trolleyWheel,trolley*at(xyz(side*.39,y,wheelRadius),0,0,-reach*travel/wheelRadius));
    if (travel>0) engineerVisit(space,visit,time,partner);
    else engineer(space,partner,5.5,0,0,pi,0);
    if (time>=round->check && time<round->checked) {
        for (int i=0;i<2;++i) space.prop(Part::tyre,onApron(space,i),unsigned(i));
        checkPressure(space,(time-round->check)/(round->checked-round->check),reach,trolley,face);
        return;
    }
    space.prop(Part::pressureGauge,trolley*at(dock));
    if (time>=visit.work && time<visit.done) {
        workTyres(space,visit,time,trolley,face);
        return;
    }
    const bool loaded=visit.collecting?time>=visit.done:time<visit.work;
    for (int i=0;i<2;++i) space.prop(Part::tyre,loaded?onBed(trolley,i):onApron(space,i),unsigned(i));
    const auto move=std::max(walkWeight(out),walkWeight(back));
    auto pose=walking(reach*travel,move);
    pose.lean+=.08*move;
    for (int i=0;i<2;++i) pose.hands[i]=xyz((2*i-1)*.224,barY,barZ);
    space.person(space.floor(0,along),pose,face);
}
} // namespace

void garageActivity(const Stage& stage) {
    if (!stage.view.standby) return;
    const auto route=stage.track.baseRoute();
    const auto tangent=route[1]-route.back();
    const auto axis=tangent*(1/std::max(.001,tangent.length()));
    struct Site {double along,across,reach;unsigned face;int mechanic,direction;};
    static constexpr Site sites[]{
        {-179.5,18.39,3.15,0, 2, 1},{-151.5,18.39,3.15,1,-1,-1},{-137.5,18.39,3.15,6,-1, 1},
        {-123.5,18.39,3.15,7, 4,-1},{ -95.5,18.39,3.15,5,-1, 1},{ -81.5,18.39,3.15,2, 3, 1},
        { -53.5,18.39,3.15,3,-1,-1},{ -39.5,18.39,3.15,4, 6,-1},{ -11.5,18.39,3.15,7,-1, 1},
        {-168.0,32.25,11.0,6,-1, 1},{-104.0,32.25,11.0,5,-1,-1},{ -40.0,32.25,11.0,7,-1, 1}
    };
    static const auto schedules=[] {
        std::array<Schedule,std::size(sites)> planned{};
        for (unsigned i=0;i<std::size(sites);++i)
            if (sites[i].mechanic>=0) planned[i]=schedule(i,sites[i].reach);
        return planned;
    }();
    for (unsigned i=0;i<std::size(sites);++i) {
        const auto& site=sites[i];
        if (const auto& pit=stage.track.period) {
            if (i>=9) continue;
            const double u=pit->box(i/3)+12.*(int(i%3)-1);
            const auto mark=pit->point(u,pit->side*(pit->width*.5+2.64));
            if (!stage.visible(stage.ground(mark,1),site.reach+6)) continue;
            // Keep the service box open for the wheel crews on race day.
            if (i%3==1 && stage.race.cars.size()>1) continue;
            const Space space{stage,mark,pit->axis(u)*site.direction,site.direction*pit->side,i};
            if (site.mechanic>=0) pairedRound(space,schedules[i],site.reach,unsigned(site.mechanic),site.face);
            else walkingRound(space,site.reach,site.face);
            continue;
        }
        const bool japan=stage.track.originalSuzuka();
        const bool forecourt=site.across<25;
        // The demo already sends a full crew through the front shutters.
        // Keep the tyre rounds in the paddock while those stalls are live.
        if (japan && forecourt && stage.race.cars.size()==26 && stage.race.lapCount()==5) continue;
        const auto across=japan?(forecourt?suzuka::pit::garage(site.along)+3.38:46.5):site.across;
        const auto mark=route.front()+axis*site.along+axis.right()*across;
        if (!stage.visible(stage.ground(mark,1),site.reach+6)) continue;
        const Space space{stage,mark,axis*site.direction,site.direction,i};
        if (site.mechanic>=0) pairedRound(space,schedules[i],site.reach,unsigned(site.mechanic),site.face);
        else walkingRound(space,site.reach,site.face);
    }
}

void garageEquipment(std::map<Model,std::vector<Vertex>>& meshes) {
    for (unsigned i=0;i<trolleyColours.size();++i) {
        Builder trolley;
        const auto paint=trolleyColours[i];
        trolley.box(xyz(0,1.075,.18),xyz(.698,.90,.044),steel);
        for (int side:{-1,1}) {
            const auto x=side*.348;
            trolley.box(xyz(x,1.075,.196),xyz(.037,.90,.081),paint);
            trolley.rod(xyz(x,.699,.209),xyz(x,.542,.971),.025,paint);
            trolley.rod(xyz(x,.542,.971),xyz(x,barY,barZ),.025,paint);
            trolley.rod(xyz(x,.562,.837),xyz(x,.840,.237),.014,paint);
            trolley.rod(xyz(side*.145,barY,barZ),xyz(side*.284,barY,barZ),.025,rubber);
        }
        trolley.rod(xyz(-.348,barY,barZ),xyz(.348,barY,barZ),.019,metal);
        trolley.rod(xyz(.348,.582,.798),dock,.011,steel);
        trolley.rod(dock,dock+xyz(0,0,.046),.024,rubber);
        for (auto y:axles) trolley.rod(xyz(-.39,y,wheelRadius),xyz(.39,y,wheelRadius),.017,steel);
        for (double y:{.642,1.50})
            trolley.box(xyz(0,y,.196),xyz(.719,.044,.072),paint);
        meshes.emplace(Model{Part::tyreTrolley,i},std::move(trolley.data));
    }
    Builder wheel;
    wheel.rod(xyz(-.024,0),xyz(.024,0),wheelRadius,rubber,16);
    wheel.rod(xyz(-.029,0),xyz(.029,0),.055,metal,14);
    wheel.rod(xyz(-.03,.025,.021),xyz(.03,.025,.021),.008,steel);
    meshes.emplace(Model{Part::trolleyWheel},std::move(wheel.data));

    Builder gauge;
    gauge.rod(xyz(0,0,0),xyz(0,0,.124),.016,metal,10);
    gauge.rod(xyz(0,-.028,.139),xyz(0,.028,.139),.048,rubber,18);
    gauge.rod(xyz(0,.029,.139),xyz(0,.031,.139),.037,white,18);
    gauge.rod(xyz(0,.033,.139),xyz(.022,.033,.159),.002,red,6);
    meshes.emplace(Model{Part::pressureGauge},std::move(gauge.data));

    Builder board;
    board.box({},xyz(.263,.355,.015),0x8f5834);
    board.box(xyz(0,0,.010),xyz(.228,.318,.005),white);
    board.box(xyz(0,.136,.018),xyz(.122,.035,.014),metal);
    for (double line:{-.075,-.031,.022,.063}) board.box(xyz(-.021,line,.014),xyz(.137,.005,.002),ink);
    meshes.emplace(Model{Part::clipboard},std::move(board.data));
}
} // namespace df::personnel::detail
