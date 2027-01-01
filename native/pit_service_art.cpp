#include "pit_service_art.hpp"
#include "personnel_internal.hpp"
#include "strategy.hpp"

#include <limits>

namespace df::personnel {
namespace {
using namespace detail;

double pulse(double t,double a,double b,double c,double d)
{
    return ease(t,a,b)*(1-ease(t,c,d));
}

void fuel(const Stage& s,std::size_t i,const Matrix& body,const Matrix& bay,coachwork::Skirt skirt,double clock)
{
    const auto [mouth,inwards]=coachwork::fuelFitting(skirt);
    const auto lip=point(body,xyz(mouth[0],mouth[1],mouth[2]));
    const auto axis=direction(body,unit(xyz(inwards[0],inwards[1],inwards[2])));
    const auto carry=pulse(clock,0,.107,.849,.953);
    const auto walk=pulse(clock,.03,.29,.78,.98);
    const auto lean=pulse(clock,.16,.36,.731,.885);
    const auto lock=pulse(clock,.274,.383,.721,.797);
    const auto grip=pulse(clock,0,.09,.94,1);
    const auto home=point(bay,xyz(-.35,-1.92,.77));
    const auto stand=point(bay,xyz(-1.15,-2.88));
    const auto forward=bay.axis(1);
    const auto toe=point(bay,xyz(-.39,-2.48+1.25*walk));
    const auto hand=toe+forward*.56f+xyz(0,0,.91+.07*walk-.14*lean);
    const auto end=blend(blend(home,hand,carry),lip-axis*float(.14*(1-lock)),lock);
    const auto nozzle=bone(end-unit(blend(forward,axis,lock))*.32f,end,.32);
    const auto port=bone(lip,lip+axis,1);
    s.push(Part::fuelRig,0,at(stand,heading(bay)),Role::pit,unsigned(i));
    s.push(Part::fuelPort,0,port,Role::pit,unsigned(i));
    s.push(Part::fuelNozzle,0,nozzle,Role::pit,unsigned(i));
    const auto tail=point(nozzle,xyz(0,-.04));
    const Vec hose[]{
        point(bay,xyz(-1.13,-2.84,.89)),point(bay,xyz(-.87,-2.65,.32)),
        point(bay,xyz(-.50,-2.53+.10*walk,.09)),point(bay,xyz(-.09,-2.39+.22*walk,.16)),
        tail+forward*(-.22f)-xyz(0,0,(tail.z-origin(bay).z)*.43),tail
    };
    for (std::size_t j=1;j<std::size(hose);++j)
        s.push(Part::fuelHose,0,bone(hose[j-1],hose[j],1),Role::pit,unsigned(i));

    const auto base=at(s.ground(xy(toe),0),heading(bay));
    const auto stride=ease(walk,0,.15)*ease(1-walk,0,.15);
    auto attendant=walking(1.25*walk,stride,lean);
    attendant.lean=.12+.235*walk+.39*lean;
    attendant.pitch=-.20-.39*grip;
    attendant.hip.z-=float(.17*lean);
    attendant.twist=.16*walk;
    for (int j=0;j<2;++j) {
        const auto handle=point(nozzle,j==0?xyz(-.073,.055,.071):xyz(.033,.20,.043));
        attendant.hands[j]=blend(attendant.hands[j],inverse(base,handle),grip);
    }
    actor(s,base,attendant,Outfit::pit,unsigned(i+1)%figuresPerRole,Role::pit,unsigned(i));
}

Matrix assembly(const Matrix& body,const Matrix& bay,Vec centre,int sign,int side,
                const WingBounds& bounds,double slide,double lift,double place)
{
    const auto mounted=point(body,centre);
    const auto out=point(bay,xyz(centre.x+sign*.91,side*2.1,.72+bounds.halfHeight));
    const auto raised=mounted+bay.axis(0)*float(sign*.48*slide)+xyz(0,0,.34*lift);
    auto model=body*at({},0,0,side*.13*pulse(place,0,.28,.67,1));
    model.move(blend(raised,out,place)-direction(model,centre));
    return model;
}

void carriers(const Stage& s,std::size_t i,const Matrix& bay,const Matrix& old,const Matrix& fresh,
              const WingBounds& bounds,bool front,bool missing,double t)
{
    const int sign=front?1:-1;
    const auto crossPit=ease(t,.42,.59);
    const bool removing=t<.5;
    const double take=removing?(missing?0.:pulse(t,.035,.13,.405,.46)):pulse(t,.57,.61,.94,.99);
    const auto endMove=ease(t,.92,1);
    const auto offset=bay.axis(0)*float(sign*(.48+.18*(1-take)));
    for (int j=0;j<2;++j) {
        const auto grasp=[&](const Matrix& model,const std::array<Vec,4>& holds) {
            return point(model,(holds[2*j]+holds[2*j+1])*.5f);
        };
        const auto start=point(bay,xyz(bounds.centre.x+sign*1.5,2.35+(2*j-1)*.44));
        const auto ready=blend(start,grasp(old,bounds.worn)+offset,ease(t,0,.14));
        const auto kit=grasp(fresh,bounds.fresh)+offset;
        const auto feet=blend(blend(ready,kit,crossPit),
            point(bay,xyz(bounds.centre.x+sign*1.5,-2.35+(2*j-1)*.44)),endMove);
        const auto base=at(s.ground(xy(feet),0),heading(bay)+sign*pi/2);
        const auto stride=std::max({pulse(t,0,.065,.09,.15),pulse(t,.23,.32,.57,.67),pulse(t,.92,.95,.97,1)});
        auto body=walking(norm(feet-start),stride,.64*take);
        body.pitch=-.54*take;
        for (int k=0;k<2;++k) {
            const int handIndex=2*j+(front?k:1-k);
            const auto hand=removing?point(old,bounds.worn[handIndex]):point(fresh,bounds.fresh[handIndex]);
            body.hands[k]=blend(body.hands[k],inverse(base,hand),take);
        }
        actor(s,base,body,Outfit::pit,unsigned(i+j+4)%figuresPerRole,Role::pit,unsigned(i));
    }
}

WingService wing(const Stage& s,std::size_t i,const Matrix& body,const Matrix& bay,
                 const WingBounds& bounds,bool front,bool missing,double t,bool cast)
{
    const int sign=front?1:-1;
    const auto old=assembly(body,bay,bounds.centre,sign,1,bounds,
        ease(t,.12,.26),ease(t,.16,.29),ease(t,.24,.43));
    const auto fresh=assembly(body,bay,bounds.centre,sign,-1,bounds,
        1-ease(t,.76,.96),1-ease(t,.69,.90),1-ease(t,.59,.77));
    if (cast) {
        for (int side:{-1,1}) {
            const auto stand=point(bay,xyz(bounds.centre.x+sign*.91,side*2.1,0));
            s.push(Part::wingStand,0,at(stand,heading(bay)),Role::pit,unsigned(i));
        }
        if (t<1) carriers(s,i,bay,old,fresh,bounds,front,missing,t);
    }
    return {true,old,fresh};
}
}

WingBounds wingBounds(std::span<const coachwork::Vertex> fresh,std::span<const coachwork::Vertex> worn,bool front)
{
    WingBounds result{};
    if (fresh.empty()) return result;
    auto lo=fresh.front().position,hi=lo;
    for (const auto& v:fresh) for (int axis=0;axis<3;++axis) {
        lo[axis]=std::min(lo[axis],v.position[axis]);
        hi[axis]=std::max(hi[axis],v.position[axis]);
    }
    result.centre=xyz((lo[0]+hi[0])*.5,(lo[1]+hi[1])*.5,(lo[2]+hi[2])*.5);
    result.halfWidth=(hi[1]-lo[1])*.5f;
    result.halfHeight=(hi[2]-lo[2])*.5f;
    const auto grips=[&](std::span<const coachwork::Vertex> vertices) {
        const auto score=[&](Vec p){return front?p.x:-p.x+.35f*p.z;};
        std::array<Vec,4> hits;
        for (int hand=0;hand<4;++hand) {
            const auto edge=hand<2?lo[1]:hi[1];
            const auto y=std::lerp(result.centre.y,edge,hand%2?.82f:.47f);
            auto hit=xyz(front?hi[0]:lo[0],y,hi[2]);
            float best=-std::numeric_limits<float>::infinity();
            for (std::size_t i=0;i<vertices.size();++i) {
                const auto& a=vertices[i].position;
                const auto& b=vertices[i-i%3+(i+1)%3].position;
                if ((a[1]<y)==(b[1]<y)) continue;
                const auto t=(y-a[1])/(b[1]-a[1]);
                const auto p=xyz(std::lerp(a[0],b[0],t),y,std::lerp(a[2],b[2],t));
                if (score(p)>best) {best=score(p);hit=p;}
            }
            hits[hand]=hit;
        }
        return hits;
    };
    result.fresh=grips(fresh);
    result.worn=worn.empty()?result.fresh:grips(worn);
    return result;
}

std::array<WingService,2> samplePitService(const Race& race,const PitLane& pits,std::size_t i,
    double time,const Matrix& body,const coachwork::Spec& spec,std::span<const WingBounds,2> wings,
    Frame& frame,const Floor& floor,const View& view)
{
    std::array<WingService,2> result{};
    const auto& visit=pits.visits.at(i);
    if (!visit || visit->phase!=PitVisit::Phase::service || !race.settings().track ||
        !race.settings().track->circuit || !race.live()) return result;
    const auto& v=*visit;
    const auto& circuit=*race.settings().track->circuit;
    const Stage s{race,circuit,time,frame,floor,view};
    const auto centre=origin(body);
    const auto bay=at(s.ground(xy(centre),0),heading(body));
    const bool cast=s.visible(centre,8);
    const bool hasFuel=v.added>0 && race.vehicle(i).engine.spec.rules.refuelling;
    const bool tyres=bool(v.stop.compound);
    const double nominal=v.repairs+serviceTime(tyres,v.added);
    const double clock=v.progress*nominal;
    if (cast && hasFuel) {
        const auto begin=v.repairs+wheelTime(tyres,true);
        fuel(s,i,body,bay,spec.skirt,std::clamp((clock-begin)/std::max(.20,nominal-begin),0.,1.));
    }
    double begin=0;
    for (unsigned repair=0;repair<workTime.size();++repair) {
        if (!v.stop.repairs[repair]) continue;
        const double end=begin+workTime[repair];
        if (repair==unsigned(Work::frontWing) || repair==unsigned(Work::rearWing)) {
            const bool front=repair==unsigned(Work::frontWing);
            const unsigned index=front?0:1;
            if (wings[index].halfWidth>0 && clock>begin) {
                // Generate the poses even off camera. Drawing culls the
                // attached parts and actors separately from the chassis.
                result[index]=wing(s,i,body,bay,wings[index],front,
                    race.live()->entries[i].health[static_cast<Work>(repair)]>=1,
                    std::min(1.,(clock-begin)/(end-begin)),cast);
            }
        }
        begin=end;
    }
    return result;
}
} // namespace df::personnel
