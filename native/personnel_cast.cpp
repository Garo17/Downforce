#include "personnel_internal.hpp"
#include "pit_crew_art.hpp"
#include "five_race.hpp"
#include "suzuka_pit.hpp"
#include "random_stream.hpp"
#include "strategy.hpp"

namespace df::personnel::detail {
namespace {

constexpr std::array postSides{-1,1,1,-1,1,-1,1,1,1,-1,1,1,1,-1,-1,1,1,-1,-1};
constexpr auto elbow=Vec{.266f,.222f,1.176f};
constexpr double reach=.346,poleY=.028;

struct Rhythm {double speed,offset,duration;};
Rhythm rhythm(const std::string& key)
{
    RandomStream rng(key);
    return {rng.uniform(.77,1.23),rng.uniform(0,90),rng.uniform(4.8,8.6)};
}

struct Idle {double yaw,pitch,lean,shift,strength;unsigned gesture;};
Idle idle(const std::string& key,double now)
{
    const auto p=rhythm(key);
    const double t=now*p.speed+p.offset, position=t/p.duration;
    const auto beat=static_cast<long long>(std::floor(position));
    RandomStream action(key+":"+std::to_string(beat));
    const auto length=action.uniform(.27,.78),start=action.uniform(0,1-length);
    const int sign=action.below(2) ? 1 : -1;
    const auto block=static_cast<long long>(std::floor(double(beat)/6)),slot=beat-block*6;
    RandomStream gestures(key+":gestures:"+std::to_string(block));
    std::array<unsigned,6> pool{0,1,2,3,4,5};
    unsigned gesture=0;
    for (unsigned i=0;i<=unsigned(slot);++i) {
        const auto pick=gestures.below(6-i);
        gesture=pool[pick];
        pool[pick]=pool[5-i];
    }
    const auto u=(position-double(beat)-start)/length;
    const auto ramp=std::max(0.,std::min({1.,u*4.5,(1-u)*3.3}));
    const auto strength=ramp*ramp*(3-2*ramp);
    return {.055*std::sin(.83*t)+sign*action.uniform(.19,.49)*strength,
            .032*std::sin(1.37*t)+action.uniform(-.31,.12)*strength,
            .013*std::sin(1.59*t)+action.uniform(-.055,.065)*strength,
            .011*std::sin(.59*t)+action.uniform(-.033,.033)*strength,strength,gesture};
}

double stroke(double phase) {return phase+.15*std::sin(phase)+.068*std::sin(2*phase);}

int tick(int station,double now,Flag flag,bool finish)
{
    const auto p=rhythm("flag/"+std::to_string(station));
    const auto beat=now*p.speed+p.offset;
    const double pace=finish ? 1.54 : flag==Flag::doubleYellow ? 1.14 : flag==Flag::safety ? .83 : flag==Flag::green ? .97 : 1.03;
    const double cycles=pace*beat+.065*std::sin(1.65*beat)+.023*std::sin(3.2*beat);
    const int period=finish ? 128 : 64;
    return int(std::fmod(std::fmod(std::nearbyint(cycles*64),period)+period,period));
}

void cloth(const Scene& s,Matrix model,int station,double phase,Flag flag,bool pair,bool finish,double sweep=0)
{
    Builder m;
    const auto lower=pair ? .62 : .14;
    std::array<Vec,7> edge;
    for (int j=0;j<7;++j) edge[j]=xyz(0,poleY,lower+(6-j)*.158);
    for (int i=0;i<16;++i) {
        const double u=(i+.5)/16;
        double lift=pair ? .20*std::cos(phase-.35-1.7*u)-.10 : .52*std::cos(phase-.05-1.10*u)-.035;
        const auto slack=(pair ? .08 : .45)*(.5-.5*std::cos(phase-1.6*u));
        double roll=0;
        if (finish) {
            const auto lag=sweep-.12-.91*u;
            roll=-1.36*std::cos(lag)-.48*std::sin(2*lag)*std::cos(lag);
            lift=.37+.29*std::cos(2*lag-.72);
        }
        std::array<Vec,7> strip;
        for (int j=0;j<7;++j) {
            const auto crease=8.8*u-2*phase+.23*j;
            const auto fold=roll+(.28+.46*u+slack)*std::sin(crease)-.06;
            const auto pitch=lift+.14*std::cos(crease),span=1.26/16;
            const auto along=span*std::cos(pitch);
            strip[j]=edge[j]+xyz(along*std::sin(fold),along*std::cos(fold),span*std::sin(pitch));
        }
        for (int j=0;j<6;++j) {
            const auto paint=finish ? ((i/2+j)%2 ? 0x141921u : 0xFFFDF1u) : 0xFFDA06u;
            m.face(paint,{edge[j],strip[j],strip[j+1],edge[j+1]},.04f);
        }
        edge=strip;
    }
    for (auto& v:m.data) {
        if (flag==Flag::red) v.colour={1.55f,.045f,.03f};
        else if (flag==Flag::green) v.colour={.025f,1.4f,.22f};
        else if (v.colour[0]>.98f) for (auto& c:v.colour) c*=finish ? 1.25f : 1.55f;
    }
    s.frame.cloth.push_back({std::move(m.data),model,station});
}

Actor marshalPose(unsigned index,int approach,const Idle& rest)
{
    Actor pose=walking(0,0);
    const double h=std::array{.930,.902,.946,.886,.918}[index%5];
    const double spread=std::array{.179,.148,.197}[index%3];
    pose.hip=xyz(0,0,h);
    pose.lean=(index%3==1 ? .146 : .063)+rest.lean;
    pose.breadth=std::array{1.05,.94,1.,1.08}[index%4];
    pose.yaw=-approach*(.58+.09*(index%4))+rest.yaw;
    pose.pitch=(index==0 ? -.12 : -.19)+rest.pitch;
    pose.boots={at(xyz(-spread,-.117),.31),at(xyz(spread,.074),-.205)};
    if (index==0) {
        pose.elbows[0]=xyz(-.345,.06,1.157);
        pose.hands[0]=xyz(-.34,.333,.997);
    } else if (index%3==1) {
        pose.elbows[0]=xyz(-.298,.219,1.163);
        pose.hands[0]=xyz(-.308,.506,.997);
    } else if (index%3==2) {
        pose.elbows[0]=xyz(-.404,-.125,h+.206);
        pose.hands[0]=xyz(-.22,.093,h+.042);
    }
    pose.elbows[1]=elbow;
    const auto restAngle=(index==0 ? 0 : .21)+std::array{.2,.98,.04,.5,.33,.09}[rest.gesture]*rest.strength;
    pose.wrists[1]=at(elbow+direction(at({},0,0,restAngle),xyz(0,reach)),0,0,restAngle);
    pose.hands[1]=origin(*pose.wrists[1]);
    return pose;
}

void wave(const Scene& s,const Matrix& base,Actor& pose,int station,Flag flag,int count,int approach)
{
    const bool pair=flag==Flag::doubleYellow;
    const auto t=tau*count/64,phase=stroke(t);
    const auto push=std::sin(phase+.48);
    pose.twist=(pair ? .043 : .105)*std::cos(phase);
    pose.lean+=(pair ? .045 : .064)*push;
    const int handCount=pair ? 2 : 1;
    for (int i=0;i<handCount;++i) {
        const bool high=i==0;
        const int sign=pair ? (high ? approach : -approach) : 1;
        const auto k=sign>0 ? 1u : 0u;
        auto e=elbow;
        const auto wavePhase=high ? phase : stroke(tau*((count+3)%64)/64);
        double angle, wrist, pan, bank;
        Matrix shoulderMotion;
        if (pair) {
            angle=(high ? 1.09 : .31)-(high ? .40 : .36)*std::sin(wavePhase+.12);
            wrist=high ? .15-.40*std::sin(wavePhase-.30) : -.72-.11*std::sin(wavePhase+.14);
            pan=(high ? -.35 : -.27)-(high ? .15 : .14)*std::cos(wavePhase);
            bank=.12+.075*std::cos(wavePhase);
        } else {
            angle=.35-.43*std::sin(phase+.10)-.115*std::cos(phase);
            pan=-.035-.255*std::cos(phase-.25);
            bank=.14+.33*std::cos(phase-.50);
            wrist=-.115-.35*std::sin(phase-.10)+.055*std::cos(2*phase);
            const auto drive=std::cos(phase+.26),lift=-std::sin(phase+.32);
            auto swing=.22+.15*lift+.09*drive;
            if (flag==Flag::safety) swing=.30+.075*lift+.052*drive;
            if (flag==Flag::green) swing=.15+.08*lift+.065*drive;
            const auto shoulder=point(at(pose.hip,pose.twist,0,-pose.lean),xyz(.206*pose.breadth,0,.493));
            shoulderMotion=pivot(shoulder,-.17*drive,-.09*drive,swing);
        }
        auto hand=at(e+direction(at({},pan,0,angle),xyz(0,reach)),pan,bank,wrist);
        Matrix pole=hand;
        if (sign<0) {
            const auto reflect=basis(xyz(-1,0),xyz(0,1),xyz(0,0,1),{});
            e=point(reflect,e);
            pole=reflect*hand;
            hand=pole*reflect;
        }
        pose.elbows[k]=point(shoulderMotion,e);
        pose.wrists[k]=shoulderMotion*hand;
        pose.hands[k]=origin(*pose.wrists[k]);
        pole=base*shoulderMotion*pole;
        s.push(Part::flagpole,pair ? 1u : 0u,pole,Role::marshal,unsigned(station));
        cloth(s,pole,station,wavePhase,flag,pair,false);
    }
}

void finishWave(const Scene& s,const Matrix& base,Actor& pose,int tick)
{
    auto phase=tau*tick/128;
    phase+=.075*std::sin(2*phase)+.044*std::sin(phase);
    const auto beat=2*phase;
    pose.twist=-.35*std::sin(phase+.30);
    pose.lean+=.29-.14*std::cos(beat+.52);
    const auto yaw=.10+.89*std::sin(phase), pitch=.085+.62*std::cos(beat-.46)+.055*std::sin(phase);
    const auto centre=xyz(.025+.128*std::sin(phase+.14),.535-.047*std::cos(beat+.25),
                          1.31+.185*std::cos(beat+.12)+.035*std::sin(phase));
    auto pole=at({},-yaw,0,pitch-pi/2);
    pole.move(centre-direction(pole,xyz(0,poleY,-.215/2)));
    for (int i=0;i<2;++i) {
        auto grip=at({},i==1 ? .92 : .92-pi);
        grip.move(xyz(0,poleY,i==1 ? 0 : -.215)-grip.axis(1)*float(poleY));
        pose.wrists[i]=pole*grip;
        pose.hands[i]=origin(*pose.wrists[i]);
        pose.elbows[i].reset();
    }
    s.push(Part::flagpole,2,base*pole,Role::marshal,0);
    cloth(s,base*pole,0,beat,Flag::racing,false,true,phase);
}

void post(const Scene& s,int station,int side,unsigned index,Flag flag,bool finish)
{
    const auto n=rescue::normal(s.track,station),front=n*(-side);
    auto pos=station==0 && s.track.adelaide ? s.track.baseRoute()[0]+n*7.65 : rescue::verge(s.track,side,station,1.61);
    if (!s.track.hasResponders()) {
        // Painted courses may have a much wider straight than their nominal
        // half-width. Place staff beyond the surveyed edge on the post side.
        const auto origin=s.track.baseRoute()[station];
        const auto shoulder=n*side;
        const auto height=s.track.heightAt(origin.x,origin.y);
        bool found=false;
        for (double distance=5.;distance<=40.;distance+=.5) {
            const auto edge=origin+shoulder*distance;
            if (s.track.racingSurfaceAt(edge.x,edge.y,height)) continue;
            const auto candidate=edge+shoulder*1.61;
            if (s.track.surfaceAt(candidate.x,candidate.y,height)!=DrivingSurface::runoff) continue;
            bool clear=true;
            for (const double dx:{-.55,.55}) for (const double dy:{-.55,.55}) {
                if (s.track.racingSurfaceAt(candidate.x+dx,candidate.y+dy,height)) clear=false;
            }
            if (clear) {pos=candidate;found=true;break;}
        }
        if (!found) return;
    }
    auto base=at(s.ground(pos,0),face(xyz(front)));
    if (!s.visible(origin(base),6)) return;
    if (!s.view.standby && !finish && flag==Flag::racing) return;
    double level=s.ground(pos);
    if (s.track.adelaide && station!=0) {
        for (double x:{-1.68,.63}) for (double y:{-.52,.52})
            for (double a:{-.0375,.0375}) for (double b:{-.0375,.0375})
                level=std::max(level,s.ground(xy(point(base,xyz(x+a,y+b)))));
    }
    base.move(xyz(pos,level+(s.track.adelaide ? station==0 ? 1.34 : 2.86 : 0.)));
    const int approach=side*(s.track.reverse ? -1 : 1);
    const auto rest=idle("marshal/"+std::to_string(index),s.now);
    auto pose=marshalPose(index,approach,rest);
    if (finish) finishWave(s,base,pose,tick(station,s.now,flag,true));
    else if (flag!=Flag::racing) wave(s,base,pose,station,flag,tick(station,s.now,flag,false),approach);
    actor(s,base,pose,Outfit::marshal,index%7,Role::marshal,unsigned(station));
    if (flag==Flag::safety) {
        const double x=approach*.63,y=station==0 ? .30 : 1.64;
        const auto hinge=at(xyz(x,y+.09,.71),approach*.17);
        s.push(Part::safetyBoard,0,base*hinge*at(xyz(0,.5)),Role::marshal,unsigned(station));
    }
    if (s.view.standby && s.track.adelaide && station!=0) {
        auto observer=marshalPose(index+3,approach,idle("observer/"+std::to_string(index),s.now));
        observer.hands[1]=xyz(.33,.20,.88);
        observer.elbows[1].reset();
        observer.wrists[1].reset();
        actor(s,base*at(xyz(-1.05,0)),observer,Outfit::marshal,(index+3)%7,Role::observer,unsigned(station));
    }
}

struct Apron {
    const Stage& s;
    unsigned driver;
    Matrix mark;
    const research::CrewCall* call=nullptr;
    double deployment=1;
    Matrix bay;
    double engage=1;
    std::array<Matrix,8>* artWheels=nullptr;
    bool returning() const {return call && call->driver<0;}
};

struct Worker {
    Matrix base;
    Actor pose;
    double equipped;
    bool atMark=false;
};

// adelaide_rest.Room in crewJobs order. Each half of the garage has
// its own centre aisle, ceiling-mounted set and four rows of viewers.
struct Place {
    double door,x,y,yaw;
    bool seated;
};

Place place(unsigned job,Doors doors)
{
    constexpr int rows[]{1,0,0,3,2,3,1,0,0,2,1,2,2,3,1};
    constexpr bool right[]{false,false,true,false,false,true,false,false,true,false,true,true,true,false,true};
    const double door=(job<6 || job==12 || job==14)?doors.front:doors.rear;
    const int i=rows[job];
    if (right[job]) return {door,door+1.47-.16*i,19.05+2.29+1.14*i,.60+.14*i,true};
    return {door,door-1.05+.06*i,19.05+1.06+1.32*i,-.46-.115*i,i==1 || i==2};
}

Matrix roomFrame(const Apron& a,double x,double y,double angle=0,double height=0)
{
    const auto pos=point(a.bay,xyz(x,y));
    return at(a.s.ground(xy(pos),.053+height),heading(a.bay)+angle);
}

Matrix television(const Apron& a,double door) {return roomFrame(a,door,19.05+6.72,0,2.08);}

Doors shutters(const Apron& apron)
{
    if (!apron.s.track.originalSuzuka()) return garageDoors[apron.driver/2];
    const auto centre=research::pitBox(int(apron.driver));
    return {centre+3.45,centre-3.45};
}

void garage(const Apron& a)
{
    const auto tick=unsigned(a.s.now*8)%64;
    const auto cel=tick<48?tick%24:tick-24;
    const auto doors=shutters(a);
    for (double door:{doors.rear,doors.front}) {
        const auto tv=television(a,door);
        a.s.push(Part::television,garageProps+1,tv,Role::pit,a.driver);
        a.s.push(Part::picture,garageProps+2+cel,tv,Role::pit,a.driver);
    }
    for (unsigned j=0;j<crewJobs.size();++j) {
        const auto p=place(j,doors);
        if (p.seated) a.s.push(Part::stool,garageProps,roomFrame(a,p.x,p.y,p.yaw),Role::pit,a.driver);
    }
}

Actor watching(const Apron& a,unsigned job,const Place& p,const Matrix& base,double ready)
{
    const bool gun=job<12 && job%3==0;
    const double rise=ease(ready,.29,.94),sit=p.seated?1-rise:0;
    const double forward=ease(ready,.07,.42)*ease(ready,.98,.63);
    const double resting=1-ease(ready,0,.25);
    const double t=a.s.now*(.87+.035*(job%7))+job*4.17+(a.driver/2)*7.2;
    const double breath=resting*std::sin(1.96*t);
    const double weight=resting*std::sin(.63*t+.45);
    const double glancePhase=cycle(t/(6.5+.31*(job%5)));
    const double glance=ease(glancePhase,.43,.55)*ease(glancePhase,.76,.63)*resting;
    const int neighbour=job%3==0?1:-1;
    Actor pose;
    pose.hip=xyz((p.seated?.009:.039)*weight,.16*forward*(p.seated?1:.36),
                 .902-.362*sit+.004*breath);
    pose.lean=.063+(gun?.25:.14)*sit+(p.seated?.37:.12)*forward+.014*breath;
    pose.twist=.032*weight+.11*neighbour*glance;
    for (int i=0;i<2;++i) {
        const int side=i*2-1;
        const bool first=i==int(job%2);
        const double tuck=ease(ready,first?.015:.15,first?.30:.42);
        // Draw one foot under the knee at a time, then stand on both feet.
        const auto upright=foot(side,0,0);
        const auto toes=p.seated?blend(xyz(side*.187,.34+.036*side),origin(upright),tuck):origin(upright);
        pose.boots[i]=at(toes+xyz(0,0,p.seated?.048*std::sin(pi*tuck):0.),
                         turn(-side*.095,heading(upright),p.seated?tuck:1.));
        const auto relaxed=xyz(side*.311,.13,.797);
        const auto knee=xyz(side*.172,.33-.12*tuck,.71+.044*side);
        if (!p.seated) {
            const auto idleHand=i && job==13?xyz(.22,.12,1.01):relaxed+xyz(0,.018*breath,.025*side*weight);
            pose.hands[i]=blend(relaxed,idleHand,resting);
        } else {
            const auto lap=gun || job==14?xyz(side*.089,.358,.716+.056*side):knee;
            const auto brace=blend(lap,knee,ease(ready,.04,.35));
            pose.hands[i]=blend(brace+xyz(.007*weight,.013*breath,.008*weight),relaxed,ease(ready,.53,.95));
        }
    }
    const auto neck=point(at(pose.hip,pose.twist,0,-pose.lean),xyz(0,.038,.612));
    const auto aim=inverse(base,origin(television(a,p.door)))-neck;
    const double watch=1-ease(ready,.025,.38);
    pose.yaw=(face(aim)+.035*std::sin(.79*t)+neighbour*.23*glance)*watch;
    pose.pitch=std::lerp(-.30*forward,std::atan2(aim.z,std::hypot(aim.x,aim.y))+.018*breath-.14*glance,watch);
    return pose;
}

Worker worker(const Apron& a,unsigned job,Vec station,double angle,double bend=0)
{
    const auto& s=a.s;
    auto target=point(a.mark,station);
    // Travel is measured in the apron plane. Terrain elevation is added
    // only after walking the path from the door to the service mark.
    target.z=0;
    auto facing=heading(a.mark)+angle;
    // Use one continuous deployment clock even if the second driver
    // calls the crew back mid-return. Each path has a clear window
    // through its door, with the same ordering in reverse on the way in.
    constexpr double leave[]{.10,.13,.17,.32,.32,.36,.10,.14,.14,.38,.38,.40,.24,.24,.36};
    constexpr double arrive[]{.78,.80,.78,.98,1.,.96,.78,.78,.86,1.,1.,1.,.88,.92,.98};
    const double span=arrive[job]-leave[job];
    const double u=fraction(.12+.86*(a.deployment-leave[job])/span);
    if (a.deployment>=arrive[job]) return {at(s.ground(xy(target),0),facing),walking(0,0,bend),1,true};

    const auto p=place(job,shutters(a));
    const auto home=point(a.bay,xyz(p.x,p.y));
    const auto look=heading(a.bay)+p.yaw;
    if (u<=.12) {
        const auto base=roomFrame(a,p.x,p.y,p.yaw);
        return {base,watching(a,job,p,base,fraction((a.deployment-leave[job])/std::min(.19,leave[job])+1)),0};
    }

    // Stand, turn into the aisle, then fan out at the apron. Carry tools
    // only after clearing the stools. Reverse the same route on the way in.
    // Short acceleration and braking ramps keep speed nearly constant
    // through the doorway, where a full smoothstep peaks too sharply.
    const double phase=fraction((u-.12)/.86);
    constexpr double ramp=.15;
    const auto start=[](double t){return t*t/(2*ramp*(1-ramp));};
    const double travel=phase<ramp?start(phase):phase>1-ramp?1-start(1-phase):(phase-ramp*.5)/(1-ramp);
    const double lane=p.door+(p.x>p.door?.46:-.31);
    const double sill=std::clamp((p.y-18.38)/(p.y-15.0),.30,.70);
    const double depth=(p.y-18.38)*fraction(travel/sill);
    const double spread=ease(depth,p.y-20.1,p.y-18.38);
    const double column=job<12?(job%3==1?.89:job%3==2?-.92:0.):job==14?1.78:job==12?1.09:-1.36;
    const auto door=point(a.bay,xyz(p.door+column,18.38));
    const auto aisle=point(a.bay,xyz(std::lerp(std::lerp(p.x,lane,ease(depth,0,1.1)),p.door+column,spread),p.y-depth));
    const auto across=fraction((travel-sill)/(1-sill));
    const auto pos=blend(aisle,target,across);
    const auto distance=norm(aisle-home)+norm(target-door)*across;
    const double motion=ease(u,.12,.29)*ease(u,.98,.78);
    const double outward=turn(heading(a.bay)+pi,face(target-door),ease(travel,sill-.10,sill+.10));
    const auto path=outward+(a.returning()?pi:0);
    facing=turn(turn(look,path,ease(u,.12,.27)),facing,ease(u,.79,.98));
    const auto base=at(s.ground(xy(pos),.053*ease(inverse(a.bay,pos).y,18.86,19.05)),facing);
    const double stepOffset=.17*(job%7);
    auto pose=walking((a.returning()?-distance:distance)+stepOffset,motion,bend*ease(u,.81,.98));
    const double turning=ease(u,.12,.28)*ease(u,.98,.75);
    pose.yaw=.35*std::remainder(path-facing,tau)*turning;
    if (u<.23) {
        const auto ready=watching(a,job,p,base,1.);
        const double t=ease(u,.12,.23);
        pose.hip=blend(ready.hip,pose.hip,t);
        pose.lean=std::lerp(ready.lean,pose.lean,t);
        pose.pitch=std::lerp(ready.pitch,pose.pitch,t);
        for (int i=0;i<2;++i) {
            pose.hands[i]=blend(ready.hands[i],pose.hands[i],t);
            pose.boots[i]=at(blend(origin(ready.boots[i]),origin(pose.boots[i]),t),
                             turn(heading(ready.boots[i]),heading(pose.boots[i]),t));
        }
    }
    return {base,pose,ease(travel,sill-.08,sill+.04)};
}

void serviceSteps(const Apron& a,Worker& w,const Matrix& from,const Matrix& to,double move,unsigned lead,int pairs=1)
{
    if (!w.atMark) return;
    for (unsigned i=0;i<2;++i) {
        double stride=0,lift=0;
        for (int pair=0;pair<pairs;++pair) {
            const double start=pair+(i==lead?.02:.43);
            const double swing=ease(move*pairs,start,start+.55);
            stride+=swing/pairs;
            lift+=.085*std::sin(pi*swing);
        }
        const auto foot=origin(w.pose.boots[i]);
        const auto place=point(a.mark,blend(point(from,foot),point(to,foot),stride));
        const auto planted=a.s.ground(xy(place),lift);
        const auto facing=turn(heading(from),heading(to),stride)+heading(a.mark)-heading(w.base);
        w.pose.boots[i]=at(inverse(w.base,planted),facing+heading(w.pose.boots[i]));
    }
}

void lookAt(Worker& w,Vec target,double weight)
{
    const auto neck=point(at(w.pose.hip,w.pose.twist,0,-w.pose.lean),xyz(0,.038,.612));
    const auto aim=inverse(w.base,target)-neck;
    const double pitch=std::atan2(aim.z,std::hypot(aim.x,aim.y));
    w.pose.yaw=turn(w.pose.yaw,std::clamp(face(aim),-1.19,1.19),weight);
    w.pose.pitch=std::lerp(w.pose.pitch,std::clamp(pitch,-.96,.34),weight);
}

void mechanic(const Apron& a,Worker w,unsigned job)
{
    // Shift weight before solving the limbs, as in pit_compact.compact_pose.
    // A fixed pelvis makes the forearms stretch through the tools.
    auto& pose=w.pose;
    const auto torso=at({},pose.twist,0,-pose.lean);
    for (int pass=0;pass<4;++pass) for (int i=0;i<2;++i) {
        const int side=2*i-1;
        auto constrain=[&](Vec anchor,double reach) {
            const auto delta=anchor-pose.hip;
            const double d=norm(delta);
            if (d>reach) pose.hip=pose.hip+delta*float(1-reach/d);
        };
        constrain(pose.hands[i]-direction(torso,xyz(side*.206,0,.493)),upperArm+forearm-.012);
        constrain(point(pose.boots[i],xyz(0,0,.086))-xyz(side*.1,0),thigh+shin-.01);
    }
    const bool summer=(a.call || a.artWheels) && (a.driver>=2 || a.s.view.pitStyle==0);
    actor(a.s,w.base,pose,Outfit::pit,job%figuresPerRole,Role::pit,a.driver,summer?int(job):-1);
}

void wheelChange(const Apron& a,int corner,double t,bool held,double lift,bool securing=false)
{
    // Match the live car renderer's wheel visibility cues.
    constexpr double removed=.235,fitted=.75;
    const auto& s=a.s;
    const int side=corner%2?1:-1;
    const bool front=corner<2;
    const unsigned job=3*corner;
    const double x=wheelLongitudinal[corner],y=wheelLateral[corner],r=front?.306:.344;
    const double gunAngle=side>0?pi:0;
    auto axle=point(a.mark,xyz(x,y));
    axle=s.ground(xy(axle),r+lift);
    // Leave the extraction path free between loosening and tightening.
    const double clear=ease(t,.194,.36)*ease(t,.79,.63);
    const double armed=securing?a.engage:a.engage*ease(t,0,.104)*ease(t,.955,.895)*(1-clear);
    const auto gunReady=xyz(x,side*(1.64+.48*(1-a.engage)));
    const auto gunClear=gunReady+xyz(0,side*.86);
    auto gun=worker(a,job,blend(gunReady,gunClear,clear),gunAngle,armed*1.23);
    if (clear>0) serviceSteps(a,gun,at(gunReady,gunAngle),at(gunClear,gunAngle),clear,corner%2,2);
    else serviceSteps(a,gun,at(xyz(x,side*2.12),gunAngle),at(xyz(x,side*1.64),gunAngle),a.engage,corner%2);
    if (gun.equipped>0) {
        const auto socket=axle+a.mark.axis(1)*float(side*(front?.15:.20));
        const double loosen=ease(t,.15,removed),tighten=ease(t,fitted,.855);
        const double power=ease(t,.147,.17)*ease(t,removed,.214)+ease(t,fitted,.773)*ease(t,.855,.832);
        const double vibration=std::sin(43*s.now+corner*1.8);
        const double kick=armed*((held?.030:.008)+.007*vibration)*(held?1:power);
        const auto carry=point(gun.base,xyz(.045,.49,.88)+(gun.pose.hip-xyz(0,0,.902))*.52f);
        const auto tip=blend(carry,socket,armed)-gun.base.axis(1)*float(kick);
        const auto wrench=at(tip,heading(gun.base),0,-.28*(1-armed));
        lookAt(gun,blend(axle,axle+a.mark.axis(0)*float(side*.35),clear),gun.equipped*(.50+.50*a.engage));
        gun.pose.lean+=armed*power*.014*vibration;
        for (int i=0;i<2;++i) {
            const auto grip=i?xyz(.033,-.174,0):xyz(0,-.285,-.068);
            gun.pose.hands[i]=blend(gun.pose.hands[i],inverse(gun.base,point(wrench,grip)),gun.equipped);
        }
        s.push(Part::wheelGun,0,wrench,Role::pit,a.driver);
        const double spin=tau*(5*loosen+7*tighten)+(held?.17*vibration:0.);
        s.push(Part::socket,0,wrench*at({},0,spin),Role::pit,a.driver);
        auto last=point(wrench,xyz(0,-.285,-.165));
        const auto end=point(gun.base,xyz(.4,-.62,.025));
        const auto start=last;
        for (int i=1;i<=8;++i) {
            const double u=i/8.;
            auto p=blend(start,end,u)+gun.base.axis(0)*float(.19*std::sin(tau*u)*(1-u));
            p.z=std::max(origin(gun.base).z+.017f,p.z-float(.37*std::sin(pi*u)));
            s.push(Part::airHose,0,bone(last,p,1),Role::pit,a.driver);
            last=p;
        }
    }
    mechanic(a,gun,job);
    if (securing) return;
    for (int fresh:{0,1}) {
        const int sign=fresh?-1:1;
        const bool carrying=fresh?t<fitted:t>=removed;
        const double away=fresh?ease(t,fitted,.49):ease(t,removed,.51);
        const double close=a.engage*(fresh?ease(t,.45,.72)*ease(t,.88,.758):ease(t,.115,.227)*ease(t,.54,.275));
        const double grip=fresh?ease(t,.84,fitted):ease(t,.156,removed);
        const auto ready=xyz(x+sign*.91,side*(1.81+.26*(1-a.engage)));
        const auto working=xyz(x+sign*.64,side*1.23);
        const auto readyAngle=face(xyz(-sign*.30,-side*.83));
        const auto workAngle=face(xyz(-sign*.54,-side*.46));
        auto w=worker(a,job+1+fresh,blend(ready,working,close),turn(readyAngle,workAngle,close),1.16*close);
        serviceSteps(a,w,at(ready,readyAngle),at(working,workAngle),close,unsigned((corner+fresh)%2));
        w.pose.twist+=side*sign*.12*close;
        w.pose.hip.x+=float(.032*close*sign);

        // Keep the tyre coaxial on the studs, then turn and lift it into the carry.
        // Both hands follow the visible wheel through the handover.
        const double slide=ease(away,0,.57),carry=ease(away,.32,1);
        const auto hub=axle+a.mark.axis(1)*float(side*.58*slide);
        const auto travel=point(w.base,xyz(.035*sign,.44,r+.24)+(w.pose.hip-xyz(0,0,.902))*.39f);
        const auto centre=blend(hub,travel,carry)+xyz(0,0,.056*std::sin(pi*carry));
        const auto tyre=carrying?at(centre,turn(heading(a.mark),heading(w.base)-sign*pi/2,carry),
                                   sign*.15*carry,-.19*carry):at(axle,heading(a.mark));
        lookAt(w,blend(origin(tyre),axle,close*.35),w.equipped*(.31+.69*close));
        const auto across=w.base.axis(0);
        for (int i=0;i<2;++i) {
            const int hand=2*i-1;
            const double rim=hand*.62*across.dot(tyre.axis(0));
            const double depth=side*.76*(1-carry)+hand*.87*across.dot(tyre.axis(1))*carry;
            const auto palm=point(tyre,xyz(rim*r,depth*(front?.135:.198),std::sqrt(.86-rim*rim)*r));
            w.pose.hands[i]=blend(w.pose.hands[i],inverse(w.base,palm),grip*w.equipped);
        }
        mechanic(a,w,job+1+fresh);
        if (a.artWheels) a.artWheels->at(2*corner+fresh)=tyre;
        else if (carrying && w.equipped>0) s.push(Part::tyre,front?0u:1u,tyre,Role::pit,a.driver);
    }
}

void pitStop(const Apron& a,double progress,bool tyres,const ServiceSchedule* work=nullptr,double elapsed=0.,
             int jam=-1,bool securing=false)
{
    const auto& s=a.s;
    const auto signal=work?work->chiefPhase(elapsed):progress;
    const auto release=ease(signal,tyres?.934:.84,1);
    const auto scan=ease(signal,tyres?.78:.65,tyres?.944:.89);
    const double chiefAngle=pi/2;
    const auto chiefReady=xyz(3.13,2.35),chiefWorking=xyz(3.13,1.57);
    const auto chiefMark=blend(chiefReady,chiefWorking,a.engage);
    auto chief=worker(a,14,chiefMark,chiefAngle);
    serviceSteps(a,chief,at(chiefReady,chiefAngle),at(chiefWorking,chiefAngle),a.engage,0,2);
    if (chief.equipped>0) {
        const auto check=point(a.mark,xyz(std::lerp(.45,6.1,scan),std::lerp(.03,-2.4,scan),.81));
        lookAt(chief,check,chief.equipped*.84);
        chief.pose.twist+=chief.equipped*(.23*scan-.09);
        chief.pose.hip.x+=float(.043*chief.equipped*scan);
        const auto hand=xyz(-.34-.16*release,.29+.12*release,1.19+.42*release);
        const auto paddle=chief.base*at(hand,0,.34*release,-.28*release)*at(xyz(0,0,-1.19));
        chief.pose.hands[0]=blend(chief.pose.hands[0],hand,chief.equipped);
        chief.pose.hands[1]=blend(chief.pose.hands[1],xyz(.27,.13+.25*release,.82+.46*release),chief.equipped);
        s.push(Part::lollipop,0,paddle,Role::pit,a.driver);
    }
    mechanic(a,chief,14);
    if (!tyres) return;
    for (int front:{0,1}) {
        const int sign=front?1:-1;
        const unsigned job=front?12:13;
        const double pump=securing?0:ease(progress,front?.009:.023,front?.097:.104)-ease(progress,.905,front?.941:.954);
        const double pull=ease(progress,.933,.993);
        const double handle=1.68;
        const double stand=(front?2.25:-1.87)+sign*handle;
        const auto wait=xyz(stand,1.42),workMark=xyz(stand,0);
        const auto angle=sign*pi/2;
        const double aligned=std::max(a.engage,ease(progress,.88,.901)*ease(progress,1,.938));
        const auto working=blend(wait,workMark,aligned);
        const auto clear=working+xyz(sign*.44,0);
        auto w=worker(a,job,blend(working,clear,pull),angle,.80*pump);
        if (pull>0) serviceSteps(a,w,at(working,angle),at(clear,angle),pull,unsigned(front));
        else serviceSteps(a,w,at(wait,angle),at(workMark,angle),aligned,unsigned(front),2);
        if (w.equipped>0) {
            const auto jack=w.base*at(xyz(0,handle));
            const auto latch=jack*at(xyz(0,-.51,.135),0,0,.45*pump);
            lookAt(w,point(jack,xyz(0,0,.23)),w.equipped*(.42+.58*pump));
            w.pose.hip.x+=float(sign*.029*pump);
            for (int i=0;i<2;++i) {
                const auto hand=point(latch,xyz((2*i-1)*.192,-.60,.725));
                w.pose.hands[i]=blend(w.pose.hands[i],inverse(w.base,hand),w.equipped);
            }
            s.push(Part::jack,0,jack,Role::pit,a.driver);
            s.push(Part::jackHandle,0,latch,Role::pit,a.driver);
        }
        mechanic(a,w,job);
    }
    const double lift=securing?0:.055*ServiceSchedule::liftFraction(progress);
    for (int corner=0;corner<4;++corner)
        wheelChange(a,corner,work?work->cornerPhase(corner,elapsed):progress,jam==corner,lift,securing);
}

void demoTeam(const Stage& s,const research::Exhibition& session,int team)
{
    const auto& stall=session.stall(team);
    const auto& call=stall.call;
    const auto& gate=s.track.gates.front();
    const double angle=yaw(gate.forward);
    auto origin=gate.center;
    if (s.track.originalSuzuka()) {
        const auto lateral=suzuka::pit::garage(research::pitBox(team*2));
        origin=origin+gate.forward.right()*(lateral-research::pitStall);
    }
    const auto line=at(xyz(origin,0),angle);
    const auto box=point(line,xyz(research::pitBox(team*2),research::pitStall));
    const auto start=s.ground(xy(box),0);
    const bool home=call.driver<0 && (call.changed==0 || s.now>=call.changed+stall.crew.returnTime);
    if (!s.visible(start,12) || (home && (!s.view.standby || (s.view.eye && norm(*s.view.eye-start)>85)))) return;
    const int driver=call.driver>=0?call.driver:team*2;
    const auto& pit=session.pit(driver);
    const bool service=call.driver>=0 && pit.phase==research::PitPhase::service;
    const auto& work=session.service(driver);
    const double progress=service?work.phase(pit.timer):call.completed?1.:0.;
    const double engage=ease(progress,0,.087)*ease(progress,1,.90);
    // Wait at the box, then step up to the stopped car. Following the
    // nose on approach pulls the whole crew backwards under braking.
    const double align=call.onMark?(service?ease(pit.timer,0,.52):1.):0.;
    const auto mark=at(blend(box,xyz(call.x,call.y),align),turn(angle,call.heading,align));
    // Pace both doors to the slowest worker with an uninterrupted run.
    // The two lead fitters and chief have no start delay or early hold.
    const double deployment=std::min({call.position(stall.crew,2,s.now),
        call.position(stall.crew,8,s.now),call.position(stall.crew,14,s.now)});
    const Apron apron{s,unsigned(driver),mark,&call,deployment,line,engage};
    garage(apron);
    pitStop(apron,progress,true,service?&work:nullptr,pit.timer);
}
} // namespace

void cast(const Scene& s)
{
    const auto& director=s.live.director;
    const bool finished=std::ranges::any_of(s.race.cars,[](const Car& c){return c.finished;});
    if (s.track.hasResponders()) post(s,0,s.track.adelaide?1:-1,0,director.stopped() ? Flag::red : director.escort() ? Flag::safety : Flag::racing,finished);
    for (std::size_t i=0;i<director.posts.size();++i) {
        const auto station=int(director.posts[i]);
        const auto side=s.track.adelaide && i<postSides.size() ? postSides[i] : -1;
        post(s,station,side,unsigned(i+1),director.signal(i,s.now),false);
    }
}

} // namespace df::personnel::detail

namespace df::personnel {

void samplePit(const Race& race,const PitLane& pits,double at,Frame& frame,const Floor& floor,const View& view)
{
    if (!std::isfinite(at) || !race.settings().track || !race.settings().track->circuit || !race.live()) return;
    const detail::Scene scene{race,*race.live(),*race.settings().track->circuit,at,frame,floor,view};
    using namespace detail;
    for (std::size_t i=0;i<pits.staging.size();++i) {
        const auto& staging=pits.staging[i];
        const auto bay=pits.boxPosition(i);
        if (!staging || !bay) continue;
        const auto* move=staging->current(at);
        if (!move) continue;
        const auto direction=pits.boxDirection(i);
        const auto lateral=direction.right()*pits.pitSide();
        const double fraction=move->progress(at);
        const double travel=move->returning?1-fraction:fraction;
        const auto feet=scene.ground(*bay+lateral*(5.2-3.2*travel)+direction*(i%2?1.4:-1.4),0);
        if (!scene.visible(feet,3)) continue;
        const auto base=detail::at(feet,yaw(move->returning?lateral:lateral*(-1)));
        const double walk=ease(fraction,0,.14)*ease(fraction,1,.83);
        auto figure=walking(fraction*3.2,walk);
        figure.lean+=.06*walk;
        const auto tyre=detail::at(xyz(0,.48,.87)+(figure.hip-xyz(0,0,.902))*.57f,0,.14,.10*figure.twist);
        figure.hands={point(tyre,xyz(-.225,.14,0)),point(tyre,xyz(.225,-.14,.033))};
        actor(scene,base,figure,Outfit::pit,unsigned(i),Role::pit,unsigned(i));
        scene.push(Part::tyre,1,base*tyre,Role::pit,unsigned(i));
    }
    for (std::size_t driver=0;driver<std::min(pits.visits.size(),race.cars.size());++driver)
        if (const auto& visit=pits.visits[driver];visit && visit->phase==PitVisit::Phase::service && at>=visit->arrived) {
            const auto& c=race.cars[driver];
            const auto car=detail::at(detail::xyz(c.x,c.y,c.z),c.heading);
            if (scene.visible(detail::origin(car),10))
                detail::pitStop({scene,unsigned(driver),car,nullptr,1,{}},detail::fraction(visit->progress),
                    bool(visit->stop.compound) && (!visit->tyreWait || visit->progress>0),nullptr,0,
                    visit->jam.pending?visit->jam.corner:-1,visit->jam.decision==Jam::Decision::release);
        }
}

void samplePit(const research::Exhibition& session,Frame& frame,const Floor& floor,const View& view)
{
    const auto& race=session.race();
    const detail::Stage stage{race,*race.settings().track->circuit,race.elapsed,frame,floor,view};
    for (int team=0;team<research::driversCount/2;++team) detail::demoTeam(stage,session,team);
}

void samplePitArtwork(const Race& race,const Circuit& circuit,double time,int outfit,PitArtwork& art)
{
    using namespace detail;
    constexpr double service=7.0,entry=4.0,exit=4.0;
    const View preview{std::nullopt,220,true,outfit};
    const Floor floor=[](double,double){return 0.;};
    art.crew.clear();
    const Stage stage{race,circuit,time,art.crew,floor,preview};
    const auto progress=fraction(time/service);
    const double engage=ease(time,-1.65,0)*ease(time,service+1.25,service);
    pitStop({stage,0,Matrix{},nullptr,1,{},engage,&art.wheels},progress,true);
    const auto approach=std::clamp(-time,0.,entry),departure=std::clamp(time-service,0.,exit);
    const auto motion=-1.45*approach*approach+1.36*departure*departure;
    art.body=at(xyz(motion,0,.055*ServiceSchedule::liftFraction(progress)));
    if (approach || departure) {
        const int fitted=departure>0?1:0;
        for (int corner=0;corner<4;++corner)
            art.wheels[2*corner+fitted]=at(xyz(wheelLongitudinal[corner]+motion,wheelLateral[corner],
                corner<2?.306:.344),0,motion/(corner<2?.306:.344));
    }
    dressPit(art.crew,outfit);
}

void dressPit(Frame& frame,int choice) {
    using detail::Outfit;
    if (choice<=0 || choice>3) return;
    const auto suit=std::array{Outfit::catCrew,Outfit::schoolCrew,Outfit::maidCrew}.at(choice-1);
    const auto base=detail::variant(Outfit::pit);
    for (auto& part:frame.instances) {
        if (part.role!=Role::pit || part.subject>=2) continue;
        if (part.mesh.variant>=base && part.mesh.variant<base+detail::figuresPerRole)
            part.mesh.variant=detail::variant(suit,part.mesh.variant-base);
    }
}

} // namespace df::personnel
