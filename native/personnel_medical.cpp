#include "personnel_internal.hpp"

namespace df::personnel::detail {
namespace {

constexpr double deck=.88,bedside=1.94,handle=1.017;
constexpr auto bedHip=Vec{-.018f,0,.203f};

Matrix vehicleAt(const Scene& s,CircuitPoint place,double angle)
{
    const auto forward=CircuitPoint{std::cos(angle),std::sin(angle)};
    const auto side=forward.right();
    const auto a=s.ground(place+forward*1.4),b=s.ground(place-forward*1.4);
    const auto left=s.ground(place-side*.78),right=s.ground(place+side*.78);
    return at(xyz(place,(a+b+left+right)/4),angle,std::atan2(b-a,2.8),std::atan2(right-left,1.56));
}

Matrix parked(const Scene& s,const rescue::Medical& j,bool van,double travel=0)
{
    const auto& call=j.call;
    const int sign=van ? 1 : -1;
    const auto distance=van ? 7.9 : 6.15;
    const auto inset=van ? 2.52 : 1.72+.57*ease(travel,0,3.4);
    const auto road=[&](double delta){return rescue::verge(s.track,call.side,call.station+delta,-inset);};
    double low=0,high=distance*2.5,step=0;
    for (int i=0;i<13;++i) {
        step=(low+high)/2;
        if ((road(sign*step)-call.point).length()<distance) low=step; else high=step;
    }
    const auto d=sign*(step+travel);
    return vehicleAt(s,road(d),yaw(road(d+2.4)-road(d-2.4)));
}

double doorAngle(const rescue::Medical& j,bool van,int side,double now)
{
    if (van) {
        const auto t=now-j.ambulance()-(side<0 ? .15 : .34),close=j.loaded()+(side>0 ? .10 : .29);
        return -side*4.2*(ease(t,0,1.43)-ease(now,close,close+1.47));
    }
    if (side==j.call.side) return 0;
    const auto a=now-j.assessment(),b=now-j.loaded();
    return -side*1.15*(ease(a,-.5,0)-ease(a,1.3,2.1)+ease(b,-.8,.55)-ease(b,1.6,2));
}

void seated(const Scene& s,const Matrix& base,bool van,int side,Outfit outfit,unsigned id)
{
    const double x=van ? 1.1 : 0,y=side*(van ? .427 : .40),floor=van ? .49 : .18;
    auto pose=walking(0,0);
    pose.hip=xyz(0,0,.55);
    pose.lean=.12;
    pose.boots={at(xyz(-.12,.45)),at(xyz(.12,.45))};
    pose.hands={xyz(-.15,.46,.82),xyz(.15,.46,.82)};
    actor(s,base*at(xyz(x,y,floor),-pi/2),pose,outfit,side==1 ? 1u : 2u,Role::medic,id);
}

void vehicles(const Scene& s,const Matrix& base,bool van,const rescue::Medical* job,double travel,unsigned id)
{
    if (!s.visible(origin(base),6)) return;
    s.push(van ? Part::ambulance : Part::responseCar,van && s.track.originalSuzuka(),base,Role::medic,id);
    const auto r=van ? .346 : .306,width=van ? .87 : .78;
    const auto axles=van ? std::array{-1.61,1.66} : std::array{-1.39,1.36};
    for (int i=0;i<2;++i) {
        const auto side=2*i-1;
        const auto door=base*at(xyz(van ? -2.59 : .73,side*(van ? .94 : .91)),job ? doorAngle(*job,van,side,s.now) : 0);
        s.push(van ? Part::ambulanceDoor : Part::responseDoor,unsigned(i),door,Role::medic,id);
        for (double x:axles) {
            auto wheel=base*at(xyz(x,side*width,r),0,(van ? travel : -travel)/r);
            auto p=origin(wheel);
            p.z=float(s.ground(xy(p))+r);
            wheel.move(p);
            s.push(Part::vehicleWheel,van ? 1u : 0u,wheel,Role::medic,id);
        }
    }
    if (job) {
        const auto phase=cycle((van ? 2.7 : 2.36)*s.now);
        s.push(Part::beacon,phase<.5 ? 0u : 1u,base*at(xyz(van ? 1.08 : .05,0,van ? 2.08 : 1.56)),Role::medic,id);
        seated(s,base,van,van ? 1 : job->call.side,Outfit::medic,id);
        if (!van && (s.now<job->assessment() || s.now>=job->loaded()+1.6))
            seated(s,base,false,-job->call.side,Outfit::doctor,id);
    }
}

struct Emergency {Matrix patient,response,van;int side;};

Matrix bedFrame(const Scene& s,const Emergency& e,double age)
{
    const auto& van=e.van;
    const auto dock=point(van,xyz(-3.71,0,deck));
    const auto patient=e.patient*at(xyz(0,-e.side*bedside,deck));
    const auto rail=1-ease(age,-7.92,-6.47)+ease(age,5.55,7);
    const auto out=ease(age,-6.47,-2.45)-ease(age,2.72,5.55);
    if (out<=0) return van*at(xyz(-3.71+2.45*rail,0,deck));
    const auto offset=point(van,xyz(-4.26,-e.side*2.37,deck));
    const auto aisle=point(e.patient,xyz(2.79,-e.side*2.18,deck));
    const auto u=1-out;
    auto p=dock*float(u*u*u)+offset*float(3*out*u*u)+aisle*float(3*out*out*u)+origin(patient)*float(out*out*out);
    const double k=ease(out,0,.35),z=s.ground(xy(p))+deck;
    p.z+=float(k*(z-p.z)+.017*std::pow(std::sin(8*pi*out),2));
    auto m=at(p,turn(heading(van),heading(patient),out));
    if (k<1) {
        const auto axis=unit(blend(van.axis(0),m.axis(0),k));
        const auto up=unit(cross(axis,blend(van.axis(1),m.axis(1),k)));
        m=basis(axis,cross(up,axis),up,p);
    }
    return m;
}

struct Patient {Matrix body,legs;};
Patient patientFrame(const Emergency& e,const Matrix& bed,double t)
{
    if (t>=2.64) {
        const auto hips=bed*at(bedHip);
        return {hips*at({},0,-pi/2),hips};
    }
    const auto free=ease(t,0,1.18),across=ease(t,.86,2.64);
    auto hip=blend(point(e.patient,xyz(.245-.26*free,0,.121+1.022*free)),point(bed,bedHip),across);
    hip.z+=float(.064*std::sin(pi*across));
    const auto base=at(hip,heading(e.patient));
    return {base*at({},0,-std::lerp(.326,pi/2,ease(t,.06,1.48))),base*at({},0,.14*std::sin(pi*free))};
}

void patient(const Scene& s,const Patient& p,unsigned driver)
{
    // The patient's pose is anchored at the waist. Legs face towards the nose.
    const auto armour=variant(Outfit::patient);
    auto part=[&](Part type,unsigned key,const Matrix& m){s.push(type,key,m,Role::patient,driver);};
    part(Part::torso,armour,p.body);
    part(Part::head,variant(Outfit::patient,driver%figuresPerRole),p.body*at(xyz(0,.038,.612),-pi/2));
    for (int i=0;i<2;++i) {
        const int side=2*i-1;
        const auto shoulder=xyz(side*.206,0,.493),elbow=xyz(side*.22,.11,.237),hand=xyz(side*.13,.112,.065);
        part(Part::upperArm,armour,p.body*bone(shoulder,elbow,upperArm));
        part(Part::forearm,armour,p.body*bone(elbow,hand,forearm));
        part(Part::glove,variant(Outfit::patient,unsigned(i)),p.body*at(hand,0,0,-pi/2));
        const auto h=xyz(0,side*.10),k=xyz(.41,side*.104,.025),a=xyz(.817,side*.111,-.016);
        part(Part::thigh,armour,p.legs*bone(k,h,thigh,xyz(0,1)));
        part(Part::shin,armour,p.legs*bone(a,k,shin,xyz(0,1)));
        part(Part::shoe,armour,p.legs*at(a,-pi/2,0,pi/2)*at(xyz(0,0,-.086)));
    }
}

void attendant(const Scene& s,const Matrix& base,Vec look,double distance,double walk,const std::array<Vec,2>& palms,
               double grip,double bend,double lean,double shift,double radio,unsigned index,unsigned id)
{
    auto pose=walking(distance,walk);
    pose.hip.z-=float(bend);
    pose.hip.y=float(shift);
    pose.lean=lean+.069*walk;
    pose.twist*=.83*(1-grip);
    const auto target=inverse(base,look);
    pose.yaw=std::clamp(face(target),-1.01,1.01);
    pose.pitch=std::clamp(std::atan2(target.z-pose.hip.z-.55,std::hypot(target.x,target.y)),-.98,.38);
    for (int i=0;i<2;++i) {
        if (index==1 && i==1) pose.hands[i]=blend(pose.hands[i],xyz(.148,.242,1.367),radio);
        pose.hands[i]=blend(pose.hands[i],inverse(base,palms[i]),grip);
        const auto shoulder=point(at(pose.hip,pose.twist,0,-pose.lean),xyz((2*i-1)*.206,0,.493));
        const auto delta=pose.hands[i]-shoulder;
        pose.hands[i]=shoulder+delta*float(std::min(1.,(upperArm+forearm)/std::max(1e-5,norm(delta))));
        auto planted=origin(pose.boots[i]);
        planted.z+=float(s.ground(xy(point(base,planted)))-origin(base).z);
        pose.boots[i].move(planted);
    }
    const auto outfit=index==0 ? Outfit::doctor : index>=4 ? Outfit::extraction : Outfit::medic;
    const auto role=index==0 ? Role::doctor : index>=4 ? Role::extraction : Role::medic;
    actor(s,base,pose,outfit,index>=4 ? index-4 : index,role,id);
    if (index==1) s.push(Part::radio,0,base*at(blend(xyz(.149,.143,.944),pose.hands[1],radio)),Role::medic,id);
}

void extraction(const Scene& s,const Emergency& e,const Patient& p,double t,unsigned index,unsigned id)
{
    const bool head=index==0;
    if (t<(head ? -8.7 : -9.4) || t>=(head ? 6.7 : 7.6)) return;
    const auto in=ease(t,head ? -8.7 : -9.4,head ? -4.4 : -5.2);
    const auto out=ease(t,head ? 2.3 : 3.1,head ? 6.7 : 7.6);
    const auto step=in-out, weight=ease(t,-.12,1.1),reach=ease(t,-4.2,-2.7)-ease(t,1.15,1.78);
    const auto home=head ? -3.62 : -2.78;
    const auto mark=head ? -.299-.183*weight : .584-.101*weight;
    const auto x=std::lerp(home,mark,step);
    const auto position=s.ground(xy(point(e.patient,xyz(x,e.side*(1.191-.236*step)))),0);
    const auto care=point(e.patient,xyz(head ? -.064 : .487,e.side*.20,head ? .722 : .622));
    const auto hold=head ? point(p.body,xyz(0,e.side*.155,.443)) : point(p.legs,xyz(.411,e.side*.112,.051));
    const auto look=blend(care,hold,ease(t,0,.83));
    const auto direction=e.patient.axis(0)*float(out ? -1 : 1);
    const auto base=at(position,turn(face(direction),face(look-position),ease(step,.69,1)));
    const std::array grips{look-base.axis(0)*.101f,look+base.axis(0)*.101f};
    const auto lean=.074+reach*(.952-.536*weight+.015*std::sin(4*t+index));
    const auto walk=std::min(1.,2.25*std::sin(pi*step));
    attendant(s,base,look,x-home,walk,grips,reach,reach*(.206-.197*weight),lean,.098*reach,0,index+4,id);
}

void assess(const Scene& s,const Emergency& e,const Patient& p,double t,unsigned index,unsigned id)
{
    const bool doctor=index==0;
    if (t<(doctor ? -13 : -9.5) || t>=8.6) return;
    const int side=e.side;
    const auto& vehicle=doctor ? e.response : e.van;
    const auto home=point(vehicle,xyz(doctor ? -.49 : -1.39,-side*(doctor ? 1.26 : 1.83)));
    const auto clear=point(vehicle,xyz(doctor ? .14 : -3.06,-side*(doctor ? 2.67 : 3.42)));
    const auto approach=doctor ? ease(t,-13,-8.77) : ease(t,-9.5,-5.97);
    const auto leave=ease(t,doctor ? 2.94 : 4.54,8.6), spread=ease(t,.01,1.56),weight=ease(t,-.18,1.26)-ease(t,2.57,3.24);
    const auto u=approach-leave;
    const auto mark=point(e.patient,xyz(doctor ? -.189-.918*spread : .557+.554*spread,-side*(1.092+.11*spread+.32*leave)));
    const auto p0=home*float((1-u)*(1-u))+clear*float(2*u*(1-u))+mark*float(u*u);
    const auto direction=(clear-home)*float(1-u)+(mark-clear)*float(u);
    const auto care=point(e.patient,doctor ? xyz(.036,-side*.09,.744) : xyz(.407,-side*.194,.614));
    const auto contact=doctor ? point(p.body,xyz(0,-side*.133,.443)) : point(p.legs,xyz(.411,-side*.084,.051));
    const auto aim=blend(care,contact,ease(t,0,.67));
    const auto angle=turn(face(aim-p0),face(direction*float(leave==0 ? 1 : -1)),1-ease(u,.78,1));
    const auto base=at(s.ground(xy(p0),0),angle);
    const std::array palms{aim-base.axis(0)*.094f,aim+base.axis(0)*.094f};
    const auto grip=(doctor ? ease(t,-8.85,-7.72) : ease(t,-4.29,-3.21))-ease(t,2.49,2.97);
    const auto walk=std::min(1.,2.4*std::sin(pi*u)+.67*std::sin(pi*spread));
    const auto distance=approach*norm(home-mark)+spread*.795+leave*5.65;
    const auto radio=doctor ? 0 : ease(t,-9.38,-8.91)-ease(t,-5.51,-4.57);
    const auto lean=.075+grip*(.894-.36*weight+.023*std::sin(3*t));
    attendant(s,base,aim,distance,walk,palms,grip,grip*(.152-.128*weight),lean,.116*grip,radio,index,id);
}

void bearer(const Scene& s,const Emergency& e,const Matrix& bed,double t,int end,unsigned id)
{
    const auto loading=1-ease(t,-7.92,-6.47)+ease(t,5.55,7);
    const auto near=1-ease(t,-5.61,-4.53)+ease(t,4.12,4.93);
    const auto aside=end>0 ? near : 0;
    auto p=point(bed,xyz(end*1.343-aside*(.783+2.45*loading)-(end<0 ? .318*loading : 0),-e.side*.726*aside));
    auto rail=point(bed,xyz(end*handle,0));
    auto a=point(bed,xyz(end*handle,-.204*end)),b=point(bed,xyz(end*handle,.204*end));
    if (aside) {
        const double x=.613-1.515*loading;
        rail=blend(rail,point(bed,xyz(x,-e.side*.26,.175)),aside);
        a=blend(a,point(bed,xyz(x-e.side*.183,-e.side*.26,.175)),aside);
        b=blend(b,point(bed,xyz(x+e.side*.183,-e.side*.26,.175)),aside);
    }
    const auto retreat=ease(t,6.96,7.94);
    p=blend(p,point(e.van,xyz(-4.11,(end>0 ? -e.side : e.side)*.68)),retreat);
    const auto base=at(s.ground(xy(p),0),turn(face(rail-p),face(e.van.axis(0)),retreat));
    const auto gap=(xy(origin(bed))-xy(origin(e.patient))).length();
    const auto travel=t<0 ? ease(t,-7.92,-2.45) : ease(t,2.72,7);
    const auto walk=std::min(1.,1.82*(std::sin(pi*travel)+std::sin(pi*retreat)));
    const auto grip=1-ease(t,6.93,7.22);
    const auto gaze=blend(point(bed,xyz(end*(.27+.16*std::sin(2*t)),0,.31+.11*std::cos(1.8*t))),rail,aside);
    attendant(s,base,gaze,-end*(gap-retreat),walk,{a,b},grip,.015,.188+.204*loading*grip,0,0,end<0 ? 2u : 3u,id);
}

void treatment(const Scene& s,const rescue::Medical& job)
{
    const auto n=rescue::normal(s.track,job.call.station);
    const auto id=unsigned(job.call.driver);
    const auto subject=s.ground(job.call.point,0);
    const auto t=s.now-job.lift();
    if (s.now>=job.lift()) s.frame.extracted.push_back(job.call.driver);
    if (!s.visible(subject,30) || s.now<job.assessment() || s.now>=job.depart()) return;
    const Emergency e{at(subject,yaw({n.y,-n.x})),parked(s,job,false),parked(s,job,true),job.call.side};
    const auto bed=bedFrame(s,e,t);
    const auto p=patientFrame(e,bed,t);
    assess(s,e,p,t,0,id);
    assess(s,e,p,t,1,id);
    extraction(s,e,p,t,0,id);
    extraction(s,e,p,t,1,id);
    if (t>=-7.92) {
        if (t<8.3) {
            bearer(s,e,bed,t,-1,id);
            bearer(s,e,bed,t,1,id);
        }
        s.push(Part::stretcher,0,bed,Role::medic,id);
    }
    if (t>=0) {
        patient(s,p,id);
        if (t>=2.64) s.push(Part::straps,0,bed,Role::patient,id);
    }
}

// Interpolate a rigid rotation even when the roll onto the bed is nearly 180
// degrees. Blending the three basis vectors separately can collapse a limb.
Matrix rollOnto(const Matrix& from,const Matrix& to,Vec centre,double t)
{
    const auto transpose=basis(xyz(from.m[0][0],from.m[0][1],from.m[0][2]),
                               xyz(from.m[1][0],from.m[1][1],from.m[1][2]),
                               xyz(from.m[2][0],from.m[2][1],from.m[2][2]),{});
    const auto difference=to*transpose;
    const auto& m=difference.m;
    const double angle=std::acos(std::clamp(.5*(m[0][0]+m[1][1]+m[2][2]-1.),-1.,1.));
    auto axis=xyz(m[2][1]-m[1][2],m[0][2]-m[2][0],m[1][0]-m[0][1]);
    if (angle>pi-.001) {
        const auto i=m[0][0]>m[1][1] ? (m[0][0]>m[2][2]?0:2) : (m[1][1]>m[2][2]?1:2);
        auto stable=difference.axis(i)+Matrix{}.axis(i);
        if (stable.dot(axis)<0) stable=stable*(-1.f);
        axis=stable;
    }
    axis=unit(axis);
    const float c=float(std::cos(angle*t)),s=float(std::sin(angle*t));
    const auto turnAxis=[&](Vec v){return v*c+cross(axis,v)*s+axis*(axis.dot(v)*(1-c));};
    const auto hip=blend(centre,origin(to),t)+xyz(0,0,.067*std::sin(pi*t));
    return basis(turnAxis({1,0,0}),turnAxis({0,1,0}),turnAxis({0,0,1}),hip-turnAxis(centre));
}

// The response team and the original picker share the same rescue paths. The
// two stages overlap only during the roll onto the stretcher.
void onFoot(const Scene& s,const rescue::Casualty& hit,unsigned id)
{
    if (s.now<hit.struck || s.now>=hit.end() || hit.path.empty()) return;
    const auto p=hit.patient(s.now);
    const auto here=xyz(p.point.xy,p.point.z);
    const auto active=hit.aidActive(s.now);
    const auto aid=active?hit.aid(s.now):rescue::AidPose{};
    if (!s.visible(here,5) && (!active || !s.visible(xyz(aid.point.xy,aid.point.z),6))) return;
    const double age=s.now-hit.struck,fall=p.fallen;
    const double shock=ease(age,0,.1)*(1-ease(age,.28,.59));
    const double brace=ease(age,.8,.92)*ease(fall,.06,.5)*(1-ease(fall,.72,.99));
    const double walk=p.walking?ease(std::min(p.distance,hit.retreatDistance-p.distance),0,.45):0;
    const auto direction=hit.knock.length()>1.e-5?yaw(hit.knock):hit.heading+pi;
    const auto spin=std::sin(direction-hit.heading);
    auto pose=walking(p.distance,walk);
    pose.hip.x+=float(.03*spin*shock);
    pose.hip.z-=float(.19*fall+.15*shock+.26*brace);
    pose.lean=.08+.13*fall+.24*brace;
    pose.pitch=-.23*shock-.34*fall;
    pose.twist-=.24*spin*shock;
    for (int i=0;i<2;++i) {
        const int side=2*i-1;
        pose.hands[i]=pose.hands[i]+xyz(side*(.19*shock+.17*fall)+.22*spin*brace,.25*fall,
            (.33-side*.13*spin)*shock+.18*fall-(.38-side*.1*spin)*brace);
    }
    // Match the torso to the floor tangent, then roll it toward the head pad.
    const auto faceAngle=p.heading-pi/2;
    const double fromGround=aid.carrying?ease(aid.lift,0,.62):0;
    const double assistance=aid.carrying?1.:aid.assess;
    const double low=ease(assistance,0,.66)*(1-ease(aid.lift,.52,1));
    const double care=ease(assistance,.37,1)*(1-ease(aid.lift,.13,.57));
    Matrix bed;
    double gait=0;
    bool reverse=false;
    if (active) {
        const bool leaving=s.now>=hit.withdraw();
        const auto start=leaving?hit.withdraw():hit.started;
        const auto end=leaving?hit.aidEnd():std::min(hit.arrival(),hit.withdraw());
        gait=aid.walking?ease(s.now,start,start+.32)*ease(end-s.now,0,.32):0;
        const auto course=hit.aidPath.back().xy-hit.aidPath.at(hit.aidPath.size()-2).xy;
        reverse=std::cos(direction-yaw(course))>0;
        const auto angle=aid.heading+(reverse?pi:0);
        const CircuitPoint along{std::cos(angle),std::sin(angle)};
        const auto across=along.right(),centre=aid.point.xy+across*(.78*low);
        const auto fore=s.ground(centre+along*1.37),aft=s.ground(centre-along*1.37);
        const auto rest=s.ground(centre)+.195;
        const auto carrying=std::max(rest,(fore+aft)*.5+deck);
        const auto step=std::sin(tau*aid.distance/(.84*strideLength));
        bed=at(xyz(centre,std::lerp(carrying,rest,low)+.019*step*step*gait),angle,
               std::atan2(aft-fore,2.74),std::atan2(s.ground(centre+across*.26)-s.ground(centre-across*.26),.52));
        s.push(Part::stretcher,0,bed,Role::medic,id);
    }
    if (fromGround) {
        pose.hip.z=float(std::lerp(double(pose.hip.z),.866,fromGround));
        for (int i=0;i<2;++i)
            pose.hands[i]=blend(pose.hands[i],pose.hip+xyz((2*i-1)*.162,.177,.089),fromGround);
        pose.lean*=1-fromGround;
        pose.pitch*=1-fromGround;
    }
    const auto normal=at(here,faceAngle)*pivot(pose.hip,0,0,-1.52*fall,direction-p.heading);
    const auto first=s.frame.instances.size();
    actor(s,normal,pose,Outfit::wheel,unsigned(hit.outfit),Role::patient,id);
    auto parts=std::span{s.frame.instances}.subspan(first);
    const auto sole=workerFloor(parts)-here.z;
    const auto drop=std::min(0.,sole)+std::max(0.,sole)*ease(fall,.08,.52);
    const auto up=xyz(0,0,.055*shock*std::sin(pi*fall)-drop);
    for (auto& part:parts) part.model.move(origin(part.model)+up);
    if (!active) return;
    if (fromGround>0) {
        // Roll the whole skeleton around its pelvis, keeping joint lengths
        // continuous while its weight moves from the road to the mattress.
        const auto lying=bed*at(bedHip,-pi/2,0,pi/2);
        const auto root=point(normal,pose.hip)+up;
        const auto roll=rollOnto(normal,lying,root,fromGround);
        for (auto& part:parts) part.model=roll*part.model;
    }
    const auto& body=s.frame.instances[first].model;
    const auto chest=point(body,xyz(0,0,.39));
    Vec shins{};
    for (const auto& part:parts)
        if (part.mesh.part==Part::shin) shins=shins+origin(part.model)*.5f;
    if (fromGround==1) s.push(Part::straps,0,bed,Role::patient,id);
    for (int i=0;i<2;++i) {
        const int end=2*i-1;
        const auto contact=(i?shins:chest)+xyz(0,0,.08);
        const auto rail=point(bed,xyz(end*handle,0)),home=point(bed,xyz(end*1.37,0));
        const auto sidePosition=contact-bed.axis(1)*.65f;
        const auto floor=s.ground(xy(blend(home,sidePosition,care)),0);
        const auto base=at(floor,turn(face(rail-home),face(contact-sidePosition),care));
        std::array<Vec,2> palms;
        for (int j=0;j<2;++j) {
            const int side=2*j-1;
            palms[j]=blend(point(bed,xyz(end*handle,.205*end*side)),contact+base.axis(0)*(.112f*side),care);
        }
        const double crouch=low*(.85+.15*care);
        const double step=((s.now>=hit.withdraw())==(bool(i)!=reverse)?1:-1)*aid.distance;
        attendant(s,base,blend(rail,contact,care),step+.82*care,std::max(gait,.42*std::sin(pi*care)),palms,
                  1,.42*crouch,.13+.88*crouch,-.082*crouch,0,unsigned(i),id);
    }
}

} // namespace

void medical(const Scene& s)
{
    unsigned subject=1000;
    for (const auto& hit:s.live.dispatch.casualties) onFoot(s,hit,subject++);
    for (int post:rescue::sites(s.track).medical) {
        const int station=std::abs(post),side=post>0 ? 1 : -1;
        const auto n=rescue::normal(s.track,station),along=CircuitPoint{n.y,-n.x};
        const auto depot=rescue::verge(s.track,side,station,4.9);
        const rescue::Medical* job=nullptr;
        for (const auto& item:s.live.dispatch.medical) if (item.site==station && s.now>=item.started && s.now<item.end()) {
            job=&item;
            break;
        }
        if (!job && !s.view.standby) continue;
        const ResponseScene response(s,job?job->call.station:station);
        const auto& scene=response.scene;
        for (bool van:{false,true}) {
            if (!job || s.now<job->started+(van ? 1.0 : .5)) {
                const auto base=vehicleAt(s,depot+along*(van ? -3.1 : 3.1),yaw(along));
                vehicles(s,base,van,nullptr,0,unsigned(station));
            } else {
                const double arrival=van ? job->ambulance() : job->arrival();
                if (s.now<arrival-5) continue;
                const auto lead=std::max(0.,arrival-s.now),out=std::max(0.,s.now-job->depart());
                const auto travel=(van ? 1.04 : 1.36)*lead*lead+1.32*out*out;
                vehicles(scene,parked(scene,*job,van,travel),van,job,travel,unsigned(job->call.driver));
            }
        }
        if (job) treatment(scene,*job);
        else if (s.visible(s.ground(depot,0),7)) {
            const auto p=depot-n*(side*1.53);
            auto pose=walking(0,0);
            pose.yaw=side*.43+.12*std::sin(s.now*.72+station);
            pose.hands[1]=xyz(.26,.02,.74);
            actor(s,at(s.ground(p,0),face(xyz(n*(-side)))),pose,Outfit::medic,1,Role::medic,unsigned(station));
        }
    }
    for (const auto& recovery:s.live.dispatch.recoveries)
        if (recovery.medical && s.now>=recovery.started) s.frame.extracted.push_back(recovery.call.driver);
}

} // namespace df::personnel::detail
