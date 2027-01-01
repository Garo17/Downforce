#include "adelaide_photo_internal.hpp"
#include "personnel_internal.hpp"
#include "save_files.hpp"

#include <limits>
#include <numbers>
#include <tuple>

namespace df::adelaide {
namespace {
using namespace photo_detail;
using personnel::detail::at;
using personnel::detail::xyz;
using personnel::detail::point;
using personnel::detail::ease;
constexpr double tau=2*std::numbers::pi;
constexpr double never=std::numeric_limits<double>::infinity();
constexpr std::array<float,4> height{1.f,.94f,.97f,1.04f};

double variation(std::size_t i,unsigned stream)
{
    auto x=std::uint32_t(i+1)*0x9e3779b9u+stream*0x85ebca6bu;
    x^=x>>16;x*=0x7feb352du;x^=x>>15;
    return double(x&0xffffu)/65535.;
}

Vec node(const Node& n) {return {n.x,n.y,n.z};}

std::size_t wrap(int index,std::size_t length)
{
    int result=index%int(length);
    return std::size_t(result<0?result+int(length):result);
}

double station(Vec p,std::span<const Node> route)
{
    // Search in survey order because reverse starts and moved timing lines
    // change race progress without moving a photographer or their deck.
    std::size_t best=0;
    float distance=std::numeric_limits<float>::infinity();
    const auto sample=[&](std::size_t i) {
        Vec delta=node(route[i])-p;
        const float weight=delta.x*delta.x+delta.y*delta.y+delta.z*delta.z;
        if (weight<distance) {best=i;distance=weight;}
    };
    for (std::size_t i=0;i<route.size();i+=8) sample(i);
    const auto coarse=int(best);
    for (int i=coarse-8;i<=coarse+8;++i) sample(wrap(i,route.size()));
    const auto tangent=graphics::unit(node(route[wrap(int(best)+1,route.size())])-
                                      node(route[wrap(int(best)-1,route.size())]));
    return double(best)+std::clamp((p-node(route[best])).dot(tangent),-.5f,.5f);
}

Vec eye(const Photographer& person,std::size_t index)
{
    return person.base.axis(3)+xyz(0,0,eyeHeight*height[index%height.size()]);
}

Angle angles(Vec p,Vec target,std::size_t index)
{
    const auto delta=target-p;
    return {std::atan2(-delta.x,delta.y),std::atan2(delta.z,std::hypot(delta.x,delta.y)-reach*height[index%height.size()])};
}

double angular(Angle from,Angle to)
{
    return std::hypot(std::remainder(from.yaw-to.yaw,tau),from.pitch-to.pitch);
}

Angle turn(Angle from,Angle to,double t)
{
    return {from.yaw+std::remainder(to.yaw-from.yaw,tau)*t,std::lerp(from.pitch,to.pitch,t)};
}

Pan sweep(Angle from,Angle to,double now,double rate,double hold)
{
    return {from,to,now,hold,std::max(hold>0?.6:.18,1.5*angular(from,to)/rate)};
}

bool pan(Photographer& person,double now)
{
    if (!person.pan) return false;
    const auto& move=*person.pan;
    const auto t=(now-move.began-move.hold)/move.length;
    person.aim=turn(move.start,move.end,ease(t,0,1));
    if (t>=1) person.pan.reset();
    return bool(person.pan);
}

void slew(Photographer& person,Angle destination,double dt,double pickup,double tracking)
{
    if (dt==0) {person.aim=destination;person.locked=true;return;}
    const auto travel=angular(person.aim,destination);
    const auto step=(person.locked?tracking:pickup)*dt;
    if (travel<=step+.02) person.locked=true;
    person.aim=turn(person.aim,destination,travel>step?step/travel:1.);
}

void reset(Photographer& person)
{
    const auto base=person.base;
    const auto standby=person.standby;
    const auto front=person.front;
    person={};person.base=base;person.front=front;person.aim=person.standby=standby;
}

void install(std::array<Photographer,people>& photographers,const Terrain& ground,
             std::span<const Node> route,bool reverse,bool japan)
{
    const auto& walls=Circuit::adelaideWalls();
    for (std::size_t post=0;post<photoPosts.size();++post) {
        const auto [id,side]=(japan?japanPosts:photoPosts)[post];
        const auto along=graphics::unit(node(route[id+1])-node(route[id-1]));
        const auto front=xyz(along.y*side,-along.x*side);
        const auto centre=node(route[id])-front*(japan?japanPostsOffset[post]:float(walls[id][side>0]+1.6));
        const auto base=at(centre,std::atan2(-front.x,front.y));
        float foundation=ground.sample(centre.x,centre.y);
        for (double x:{-1.16,1.16}) for (double y:{-.39,.39}) {
            const auto p=point(base,xyz(x,y));
            foundation=std::max(foundation,ground.sample(p.x,p.y));
        }
        const int direction=reverse?-1:1;
        for (std::size_t lens=0;lens<2;++lens) {
            const std::size_t index=post*2+lens;
            auto& person=photographers[index];
            person={};
            auto feet=point(base,xyz((lens==0?-.82:.82)*side*direction,0));
            feet.z=foundation+deckHeight;
            person.base=at(feet,std::atan2(-front.x,front.y)-side*.27*direction);
            person.front=front;
            const auto lead=lens==0?24:18;
            const auto standby=node(route[wrap(id-direction*lead,route.size())])+xyz(0,0,aimHeight);
            person.aim=person.standby=angles(eye(person,index),standby,index);
        }
    }
}

Matrix scaled(Matrix m,float scale)
{
    for (int i=0;i<3;++i) for (int j=0;j<3;++j) m.m[i][j]*=scale;
    return m;
}

PhotographerPose pose(const Photographer& person,std::size_t index,double now,bool idle)
{
    PhotographerPose result;
    const auto scale=height[index%height.size()];
    const auto origin=person.base.axis(3);
    const auto localEye=xyz(0,reach,eyeHeight);
    auto torso=scaled(at(origin,person.aim.yaw),scale);
    const double tilt=person.aim.pitch-person.standby.pitch;
    const double rhythm=now*(.67+.23*variation(index,2))+index*1.618;
    const auto dip=std::clamp(.38*tilt,-.055,.04);
    const auto bank=.028*std::sin(person.aim.yaw-person.standby.yaw);
    if (idle) {
        const auto blink=std::pow(std::max(0.,std::sin(rhythm*.77)),4);
        torso=torso*graphics::about(at({},.084*std::sin(rhythm*.7),.034*std::sin(rhythm),-.11*blink),xyz(0,0,.905));
        result.head=torso*graphics::about(at({},.28*std::sin(rhythm*.84),.041*std::sin(rhythm),.24*blink),neck);
        result.lens=torso*at(localEye,0,0,person.aim.pitch-.14*blink);
    } else {
        result.head=torso*graphics::about(at({},0,bank,tilt*.72),localEye);
        result.lens=torso*at(localEye,0,0,person.aim.pitch);
        torso=torso*graphics::about(at({},0,bank,dip),localEye);
    }
    result.legs=scaled(person.base,scale);
    result.torso=torso;
    for (std::size_t i=0;i<2;++i) {
        const auto end=point(result.lens,grips[i]);
        result.forearms[i]=personnel::detail::bone(point(torso,elbows[i]),end,.30,torso.axis(0));
    }
    result.number=person.number;
    result.flash=now>=person.lastShot && now-person.lastShot<photoFlashTime;
    return result;
}

Camera lensCamera(const Matrix& lens,Vec target,bool telephoto,double span)
{
    Camera camera;
    camera.eye=lens.axis(3);
    camera.forward=graphics::unit(lens.axis(1));
    const auto depth=camera.distance(target);
    const auto focal=std::clamp(depth*36/span,telephoto?75.:28.,telephoto?210.:105.);
    camera.project(graphics::unit(lens.axis(0))*-1,graphics::unit(lens.axis(2)),float(focal/18),
                   float(photoWidth)/photoHeight,0,telephoto?.60f:.38f);
    return camera;
}

bool linedUp(const Camera& camera,Vec target)
{
    const auto delta=target-camera.eye;
    return camera.distance(target)>=.9998*std::sqrt(delta.dot(delta));
}

struct SubjectCar {
    Vec centre;
    double station;
    bool eligible;
};

struct Contest {
    std::size_t first,second;
    Vec centre;
    double strength,passed;
};

struct Incident {
    PhotoSubject type;
    int id;
    std::size_t focus;
    Vec point;
    double started,severity;
};

double battle(const Car& a,const Car& b)
{
    const auto dx=b.x-a.x,dy=b.y-a.y;
    if (std::abs(dx)>20 || std::abs(dy)>20 || std::min(a.speed,b.speed)<7) return 0;
    const auto directional=[&](const Car& c) {
        const auto s=std::sin(c.heading),f=std::cos(c.heading);
        return ease(std::abs(dx*f+dy*s),18,5)*ease(std::abs(dy*f-dx*s),7,3.8);
    };
    return std::min(directional(a),directional(b))*ease(std::cos(a.heading-b.heading),.66,.95)*
           ease(std::abs(a.z-b.z),3.5,1)*ease(std::min(a.speed,b.speed),7,16);
}

std::array<std::optional<Contest>,26> contests(Frame frame,std::span<const SubjectCar> positions)
{
    std::array<std::optional<Contest>,26> result{};
    if (frame.cars.size()<2) return result;
    std::array<std::array<double,26>,26> passes{};
    const auto* live=frame.simulation?frame.simulation->live():nullptr;
    if (live) for (auto report=live->events.rbegin();report!=live->events.rend();++report) {
        const double age=(double(frame.simulation->ticks())-report->tick)*tickSeconds;
        if (age>=.95) break;
        if (age<0 || report->kind!=LiveEvent::Kind::pass || report->driver>=frame.cars.size() ||
            report->other<0 || std::size_t(report->other)>=frame.cars.size()) continue;
        if (std::abs(frame.simulation->progress(report->driver)-report->value)>48) continue;
        const auto i=std::min(report->driver,std::size_t(report->other));
        const auto j=std::max(report->driver,std::size_t(report->other));
        passes[i][j]=std::max(passes[i][j],frame.elapsed-age);
    }
    for (std::size_t i=0;i<frame.cars.size();++i) if (positions[i].eligible)
        for (std::size_t j=i+1;j<frame.cars.size();++j) if (positions[j].eligible) {
            const auto score=battle(frame.cars[i],frame.cars[j]);
            const auto passed=passes[i][j];
            if (score<.04 || (passed<=0 && score<.53)) continue;
            Contest entry{i,j,(positions[i].centre+positions[j].centre)*.5f,score,passed};
            for (auto seat:{i,j}) {
                const auto& old=result[seat];
                if (!old || std::tie(passed,score)>std::tie(old->passed,old->strength)) result[seat]=entry;
            }
        }
    return result;
}

std::vector<Incident> incidents(Frame frame,const Terrain& ground,std::vector<CrashPosition>& crashPositions)
{
    std::vector<Incident> result;
    const auto* live=frame.simulation?frame.simulation->live():nullptr;
    if (!live) return result;
    const auto now=frame.elapsed;
    std::erase_if(crashPositions,[now](const auto& report) {return now-report.started>4.7;});
    for (auto hit=live->majorImpacts.rbegin();hit!=live->majorImpacts.rend();++hit) {
        if (now-hit->elapsed>4.7) break;
        if (hit->driver>=frame.cars.size() || now<hit->elapsed) continue;
        const auto existing=std::ranges::find_if(crashPositions,[&](const auto& report) {
            return report.driver==hit->driver && report.started==hit->elapsed;
        });
        const auto& car=frame.cars[hit->driver];
        const auto p=existing==crashPositions.end()?
            crashPositions.emplace_back(CrashPosition{hit->driver,hit->elapsed,xyz(car.x,car.y,car.z+aimHeight)}).point:
            existing->point;
        result.push_back({PhotoSubject::crash,int(hit->driver),hit->driver,p,
                          hit->elapsed,std::clamp(hit->hit.speed/29.,.52,1.)});
    }
    for (const auto& [id,call]:live->dispatch.calls) {
        const auto start=call.fire?call.started:call.arrival();
        if (call.driver>=frame.cars.size() || now<start || now-start>4.7) continue;
        result.push_back({call.fire?PhotoSubject::fire:PhotoSubject::rescue,id,call.driver,
                          xyz(call.point,ground.sample(float(call.point.x),float(call.point.y))+aimHeight),
                          start,call.fire?.94:.75});
    }
    for (const auto& hazard:live->hazards.objects) {
        if (hazard.source>=frame.cars.size() || now-hazard.dropped>4.5 || now>=hazard.expires) continue;
        if (hazard.flight && now-hazard.dropped<hazard.flight->settles()) continue;
        const auto p=hazard.pose(now).point;
        result.push_back({hazard.liquid()?PhotoSubject::oil:PhotoSubject::debris,int(hazard.id),hazard.source,
                          xyz(p,ground.sample(float(p.x),float(p.y))+.12f),hazard.dropped,hazard.liquid()?.57:.46});
    }
    return result;
}

const Incident* alert(std::span<const Incident> incidents,const Photographer& person,std::size_t index,double now)
{
    const Incident* best=nullptr;
    double strongest=-1;
    const auto radius=48+22*variation(index,3);
    for (const auto& incident:incidents) {
        const auto from=incident.point-person.base.axis(3);
        const auto distance=std::hypot(from.x,from.y);
        if (distance<2 || distance>radius || from.dot(person.front)<-.12*distance) continue;
        const auto response=variation(index,unsigned(incident.id)+unsigned(incident.type)*37+6);
        const auto lag=.1+.58*response+.0025*distance;
        const auto duration=1+incident.severity*(1.2+1.7*variation(index,19));
        const auto age=now-incident.started;
        if (response>incident.severity+.22-.32*distance/radius || age<lag || age>lag+duration) continue;
        const auto same=person.assignmentType==incident.type && person.assignment==incident.id &&
                        person.assigned==incident.started;
        const auto score=incident.severity-distance/500+same*.04;
        if (score>strongest) {best=&incident;strongest=score;}
    }
    return best;
}

std::optional<double> contestSpan(const Contest& duel,Frame frame,const Camera& camera,double zoom,double margin)
{
    const auto distance=camera.distance(duel.centre);
    if (distance<4 || !linedUp(camera,duel.centre)) return {};
    const auto right=xyz(camera.matrix.m[0][0],camera.matrix.m[0][1],camera.matrix.m[0][2]);
    const auto horiz=graphics::unit(right),vert=graphics::cross(camera.forward,horiz);
    std::array<float,2> centres{};
    double slope=0;
    std::size_t index=0;
    for (auto i:{duel.first,duel.second}) {
        const auto& car=frame.cars[i];
        const auto centre=xyz(car.x,car.y,car.z);
        const auto depth=camera.distance(centre);
        if (depth<1) return {};
        centres[index++]=(centre-camera.eye).dot(horiz)/depth;
        const auto body=at(centre,car.heading);
        for (double x:{-2.3,2.6}) for (double y:{-1.05,1.05}) for (double z:{0.,1.22}) {
            const auto corner=point(body,xyz(x,y,z))-camera.eye;
            const auto w=corner.dot(camera.forward);
            if (w<1) return {};
            slope=std::max(slope,std::max(double(std::abs(corner.dot(horiz))),1.5*std::abs(corner.dot(vert)))/w);
        }
    }
    if (std::abs(centres[1]-centres[0])*distance<1.65 || 2*slope*zoom>35) return {};
    return std::max(8.5,2*slope*distance*margin);
}

struct ShotLog {
    std::array<double,people>& time;
    std::array<std::pair<int,int>,people>& pair;
    bool after(std::size_t index,double now,std::pair<int,int> subject,double spacing) const
    {
        for (std::size_t i=0;i<people;++i)
            if (now-time[i]<spacing && (pair[i]==subject || i/2==index/2)) return false;
        return true;
    }
    void mark(std::size_t index,double now,std::pair<int,int> subject)
    {
        time[index]=now;pair[index]=subject;
    }
};

std::optional<Exposure> aimAt(Photographer& person,std::size_t index,Frame frame,double dt,
                              std::span<const SubjectCar> positions,std::span<const double> offsets,
                              const std::array<std::optional<Contest>,26>& duels,
                              std::span<const Incident> reports,ShotLog log)
{
    const bool longLens=index%2==0;
    const auto post=(frame.simulation && frame.simulation->settings().track &&
        frame.simulation->settings().track->circuit && frame.simulation->settings().track->circuit->originalSuzuka()
        ?japanPosts:photoPosts)[index/2].station;
    const auto now=frame.elapsed;
    const double selection=variation(index,1),tracking=8*(1+.16*variation(index,5));
    const double pickup=1.65+variation(index,7),reaction=3.1+2.2*variation(index,11);
    const double low=(longLens?-68:-45)*(.81+.27*variation(index,4));
    const double high=(longLens?9:20)+std::floor(8*variation(index,9));
    const auto window=[&](std::size_t i) {return positions[i].eligible && offsets[i]>=low && offsets[i]<=high;};
    const auto targetEye=eye(person,index);
    if (const auto* incident=alert(reports,person,index,now)) {
        const auto aim=angles(targetEye,incident->point,index);
        person.number=0;
        const auto same=person.assignmentType==incident->type && person.assignment==incident->id &&
                        person.assigned==incident->started;
        if (!same) {
            person.assignment=incident->id;person.assigned=incident->started;person.assignmentType=incident->type;
            person.assignmentFired=false;
            person.release=dt>0?now+.06+.52*variation(index,unsigned(incident->id)+57):never;
            person.pan=sweep(person.aim,aim,now,reaction,0);
        }
        if (dt==0) {person.aim=aim;person.pan.reset();person.release=never;return {};}
        if (pan(person,now) || person.assignmentFired || now<person.release || now-person.lastShot<.55) return {};
        const auto small=incident->type==PhotoSubject::oil || incident->type==PhotoSubject::debris;
        const double span=small?(longLens?4.5:6.5):(longLens?8.5:12.5);
        const auto cam=lensCamera(pose(person,index,now,false).lens,incident->point,longLens,span);
        const auto delta=incident->point-cam.eye;
        if (cam.distance(incident->point)<3 || delta.dot(person.front)<1.5) return {};
        const auto key=std::pair{-1-incident->id,int(incident->type)};
        if (!log.after(index,now,key,.12+.16*selection)) return {};
        if ((incident->type==PhotoSubject::crash || incident->type==PhotoSubject::rescue) &&
            !cam.sphere(positions[incident->focus].centre,.6f)) return {};
        log.mark(index,now,key);
        person.assignmentFired=true;person.lastShot=now;
        return Exposure{{post,0,0,now,longLens,incident->type},cam,incident->focus};
    }

    const bool leavingIncident=person.assignmentType>=PhotoSubject::crash;
    std::optional<std::size_t> pick;
    for (std::size_t i=0;i<frame.cars.size();++i)
        if (window(i) && frame.cars[i].number==person.number) {pick=i;break;}
    if (!pick && (person.number || leavingIncident)) {
        person.number=0;person.fired=false;person.assignmentType=PhotoSubject::car;
        person.pan=sweep(person.aim,person.standby,now,1.45+variation(index,8),.16+.39*variation(index,13));
    }
    if (pan(person,now)) return {};
    if (pick && std::abs(frame.cars[*pick].speed)<=.5) pick.reset();
    if (!pick) {
        std::tuple<bool,double,int> best{true,never,0};
        for (std::size_t i=0;i<frame.cars.size();++i) if (window(i)) {
            const auto& car=frame.cars[i];
            const auto speed=std::abs(car.speed),lead=longLens?24.:18.;
            if (speed<.5) continue;
            auto margin=-offsets[i];
            if (dt>0) {
                if (margin<lead && margin<.7*speed) continue;
                const auto swing=std::remainder(angles(targetEye,positions[i].centre,index).yaw-person.aim.yaw,tau);
                margin-=speed*(std::abs(swing)/pickup+.2);
                if (margin<0) continue;
            }
            const auto rank=std::tuple{offsets[i]>0,std::abs(margin)+9*std::fmod(selection*car.number,1.),car.number};
            if (rank<best) {best=rank;pick=i;}
        }
    }
    if (!pick) return {};
    const auto i=*pick;
    const auto& car=frame.cars[i];
    if (car.number!=person.number) {
        person.number=car.number;person.fired=false;person.locked=false;person.assignmentType=PhotoSubject::car;
    }
    const auto& duel=duels[i];
    const auto centre=duel?duel->centre:positions[i].centre;
    slew(person,angles(targetEye,centre,index),dt,pickup,tracking);
    if (dt==0 || std::abs(car.speed)<2) return {};

    const auto lens=pose(person,index,now,false).lens;
    auto camera=lensCamera(lens,centre,longLens,longLens?7.4:8.7);
    if (duel) {
        const auto j=i==duel->first?duel->second:duel->first;
        const auto rival=frame.cars[j].number;
        const bool passed=duel->passed>0;
        const auto type=passed?PhotoSubject::overtake:PhotoSubject::battle;
        const auto key=std::pair{std::min(car.number,rival),std::max(car.number,rival)};
        if (person.assignmentType!=type || person.rival!=rival || (passed && person.assigned!=duel->passed)) {
            person.assignmentType=type;person.rival=rival;person.assigned=passed?duel->passed:now;
            person.release=person.assigned+(passed?.045+.185*selection:.08+.19*selection);
            person.assignmentFired=false;
        }
        const auto trigger=passed?(longLens?-46+14*selection:-29+15*selection):
                                  (longLens?-35+12*selection:-10+11*selection);
        if (!person.assignmentFired && (!person.fired || passed) && now>=person.release &&
            now-person.lastShot>=(passed?.18+.11*selection:.31+.17*selection) &&
            (offsets[i]+offsets[j])*.5>=trigger && log.after(index,now,key,.11+.10*selection)) {
            if (auto span=contestSpan(*duel,frame,camera,longLens?75:28,1.08+.15*selection)) {
                camera=lensCamera(lens,centre,longLens,*span);
                person.fired=true;person.assignmentFired=true;person.lastShot=now;
                log.mark(index,now,key);
                return Exposure{{post,car.number,rival,now,longLens,type},camera,i};
            }
        }
        return {};
    }
    const bool bend=post==1214 || post==1778 || post==1854 || post==3130 || post==3758;
    const double trigger=longLens?(bend?-13:-22):2;
    if (person.fired || now-person.lastShot<.55 || offsets[i]<trigger || offsets[i]>trigger+13 ||
        camera.distance(centre)*36<6*(longLens?75:28) || !linedUp(camera,centre)) return {};
    person.fired=true;person.lastShot=now;
    return Exposure{{post,car.number,0,now,longLens,PhotoSubject::car},camera,i};
}

} // namespace

Press::Press():data(std::make_unique<Data>()) {data->contestShots.fill(-never);}
Press::~Press()=default;

void Press::clear()
{
    data->film.clear();data->elapsed=-1;data->idleTime=-1;data->active=false;
    data->exposures.clear();data->contestShots.fill(-never);
    data->crashPositions.clear();
    for (auto& person:data->photographers) reset(person);
}

std::span<const Exposure> Press::advance(Frame frame,const View& view,const Terrain& ground,
                                         std::span<const Node> route)
{
    data->exposures.clear();
    const auto* race=frame.simulation;
    const auto course=race && race->settings().track?race->settings().track->circuit.get():nullptr;
    const bool japan=course && course->originalSuzuka();
    if (route.size()!=(japan?5859:3780) || frame.cars.empty() || frame.cars.size()>26) return {};
    const auto& posts=japan?japanPosts:photoPosts;
    const bool reverse=course && course->reverse;
    if (race!=data->race || course!=data->course || frame.elapsed<data->elapsed) clear();
    data->race=race;data->course=course;
    if (!data->installed || data->survey!=route.data() || reverse!=data->reverse) {
        data->installed=true;data->survey=route.data();data->reverse=reverse;
        install(data->photographers,ground,route,reverse,japan);
    }
    const bool active=view.phase==Phase::running || view.phase==Phase::flag;
    const bool scanning=active || view.phase==Phase::paused;
    const auto now=view.gridTime>=0?view.gridTime:frame.elapsed;
    if (active==data->active && frame.elapsed==data->elapsed && now==data->idleTime) return {};
    const auto gap=frame.elapsed-data->elapsed;
    const auto dt=active && data->active && gap>0 && gap<=2?gap:0;
    if (gap>2) {
        for (auto& person:data->photographers) reset(person);
        data->contestShots.fill(-never);
    }
    data->elapsed=frame.elapsed;data->idleTime=now;data->active=active;

    std::array<SubjectCar,26> field{};
    for (std::size_t i=0;i<frame.cars.size();++i) {
        const auto& car=frame.cars[i];
        const auto centre=xyz(car.x,car.y,car.z);
        const auto valid=scanning && !car.retired && (!race || (!race->waiting(i) && !race->visiting(i)));
        field[i]={centre+xyz(0,0,aimHeight),valid?station(centre,route):0,valid};
    }
    const auto positions=std::span(field).first(frame.cars.size());
    const auto duels=scanning?contests(frame,positions):std::array<std::optional<Contest>,26>{};
    const auto reports=scanning?incidents(frame,ground,data->crashPositions):std::vector<Incident>{};
    const ShotLog log{data->contestShots,data->contestPairs};
    for (std::size_t post=0;post<photoPosts.size();++post) {
        std::array<double,26> offset{};
        for (std::size_t i=0;i<positions.size();++i)
            offset[i]=std::remainder((positions[i].station-posts[post].station)*(reverse?-1:1),double(route.size()));
        for (std::size_t lens=0;lens<2;++lens) {
            const auto index=post*2+lens;
            auto& person=data->photographers[index];
            if (!scanning && person.number) reset(person);
            if (scanning) {
                if (auto exposure=aimAt(person,index,frame,dt,positions,std::span(offset).first(positions.size()),
                                        duels,reports,log)) {
                    exposure->caption.japan=japan;
                    data->exposures.push_back(*exposure);
                }
            }
            const bool idle=!person.number && !person.pan && person.assignmentType<PhotoSubject::crash;
            data->poses[index]=pose(person,index,now,idle);
        }
    }
    return data->exposures;
}

std::span<const PhotographerPose> Press::poses() const
{
    return data->installed?std::span<const PhotographerPose>(data->poses):std::span<const PhotographerPose>{};
}

void Press::develop(const Exposure& exposure,const std::function<void(const Camera&,std::size_t,unsigned)>& render)
{
    data->film.expose(exposure,render);
}

std::size_t Press::size() const {return data->film.size();}
const Photograph& Press::photo(std::size_t index) const {return data->film.photo(index);}

std::filesystem::path Press::save(std::size_t index) const
{
    return data->film.save(photo(index),storage::homeDirectory()/"Photos");
}

} // namespace df::adelaide
