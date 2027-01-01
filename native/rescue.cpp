#include "rescue.hpp"
#include "live.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <numbers>
#include <tuple>

namespace df::rescue {
namespace {
using Vec=CircuitPoint;
using Kind=LiveEvent::Kind;
constexpr double lag=.55,run=4.25,walk=2.45,crossing=1.65,ready=.8;
// Signed survey distances. Keep the crews outside the pit merge, the
// bridge spans and the narrow strip between the hairpin's two arms.
constexpr std::array japanFire{-72,-242,390,-528,695,-851,996,-1150,1290,-1440,1592,-1770,
    1935,-2074,2222,-2444,2570,-2706,2860,-3025,3180,-3364,3506,-3638,3776,-3936,
    4090,-4250,4418,-4569,4682,-4851,4996,-5154,5315,-5445,5480,-5685};
constexpr std::array japanMedical{-288,516,-1105,1529,-2052,2502,-2980,3466,-3961,4377,-4900,5286};
constexpr std::array<Crane,9> japanCranes{{
    {613,-1,13,-.61,7,12.5},{984,1,15,.67,8,13},{1698,1,14,.59,7,12},
    {2210,-1,13,-.74,7,13.5},{2820,1,12,.54,7,12.5},{3672,-1,14,-.66,8,13},
    {3853,1,12,.61,7,12},{4935,1,12,.58,7,13.5},{5230,-1,14,-.65,8,13}}};
constexpr Sites stationPlan(int count)
{
    return count==5859 ? Sites{japanFire,japanMedical,japanCranes} : Sites{firePosts,medicalPosts,cranes};
}
constexpr double infinity=std::numeric_limits<double>::infinity();
double ease(double t)
{
    t=std::clamp(t,0.,1.);
    if (t<.15) return t*t/.255;
    if (t>.85) return 1-(1-t)*(1-t)/.255;
    return (t-.075)/.85;
}
int wrap(int i,int n) { return (i%n+n)%n; }
double distance(Point a,Point b) { return std::hypot((a.xy-b.xy).length(),a.z-b.z); }
double pathDistance(std::span<const Point> path) {
    double result=0;
    for (std::size_t i=1;i<path.size();++i) result+=distance(path[i-1],path[i]);
    return result;
}
Pose pathPose(std::span<const Point> path,double remaining,double facing=0) {
    for (std::size_t i=1;i<path.size();++i) {
        const auto& a=path[i-1];const auto& b=path[i];
        const double length=distance(a,b);
        if (length>0 && remaining<=length) {
            const auto t=remaining/length;
            const auto delta=b.xy-a.xy;
            return {{a.xy+delta*t,a.z+(b.z-a.z)*t},std::atan2(delta.y,delta.x)};
        }
        remaining-=length;
    }
    return {path.back(),facing};
}
double smooth(double t) {
    t=std::clamp(t,0.,1.);
    return t*t*(3-2*t);
}
Vec centre(const Car& c){return {c.x,c.y};}
const Circuit& circuit(const Race& race){return *race.settings().track->circuit;}
bool cue(double target,unsigned tick){return unsigned(std::ceil(target*120))==tick;}
double heading(Vec v){return std::atan2(v.y,v.x);}
bool safe(const Race& race,Vec p,double withdraw=2.5)
{
    const double t=withdraw+.9;
    for (const auto& car:race.cars) if (!car.retired && !car.finished &&
            (centre(car)-p).length()<=16+t*car.speed+5*t*t) return false;
    return true;
}
Vec pivot(const Circuit& course,Crane crane)
{
    const auto n=normal(course,crane.station);
    return verge(course,crane.side,crane.station,crane.setback)+Vec{n.y,-n.x}*(crane.side*.62);
}

bool recoveryFire(const LiveEntry& entry,double now)
{
    return entry.reason=="Engine failure" || (entry.health[Work::oil]>.35 && now-entry.health.lastImpact<1);
}

bool rollable(const LiveEntry& entry)
{
    return !entry.health.lost && std::max(entry.health[Work::front],entry.health[Work::rear])<1;
}

bool marshalCandidate(const Race& race,const Live& live,std::size_t i)
{
    const auto& entry=live.entries[i];
    return race.cars[i].retired && !entry.recovered && !entry.crash && rollable(entry) &&
           !recoveryFire(entry,race.elapsed) && entry.reason!="Disqualified" && entry.reason!="Time limit" &&
           !race.waiting(i) && !race.visiting(i) && !live.inLane(race,i);
}
} // namespace

Sites sites(const Circuit& track)
{
    return track.hasResponders() ? stationPlan(int(track.baseRoute().size())) : Sites{};
}

int station(const Circuit& track,Vec point,std::optional<double> height)
{
    const auto route=track.baseRoute();
    const auto levels=track.surveyHeight();
    int result=0;
    double best=infinity;
    for (int i=0;i<int(route.size());++i) {
        const auto p=route[i]-point;
        const double dz=height && !track.decks.empty() && i<int(levels.size()) ? 4*(levels[i]-*height) : 0;
        const double d=p.dot(p)+dz*dz;
        if (d<best) {result=i;best=d;}
    }
    return result;
}

Vec normal(const Circuit& track,int i)
{
    const auto route=track.baseRoute();
    const int n=int(route.size());
    const auto d=(route[wrap(i+1,n)]-route[wrap(i-1,n)]).right();
    return d*(1/std::max(.001,d.length()));
}

Vec verge(const Circuit& track,int side,double along,double offset)
{
    const auto sample=[&](int k) {
        k=wrap(k,int(track.baseRoute().size()));
        const double width=track.adelaide ? Circuit::adelaideWalls()[k][side>0] :
            track.originalSuzuka() ? Circuit::suzukaWalls(k)[side>0] : 5.;
        return track.baseRoute()[k]+normal(track,k)*(side*(width+offset));
    };
    const int i=int(std::floor(along));
    const double part=along-i;
    return sample(i)*(1-part)+sample(i+1)*part;
}

double Call::route() const
{
    const double d=std::remainder(station-post,stations);
    return std::copysign(std::max(0.,std::abs(d)-3.65),d);
}
double Call::arrival() const {return started+ready+crossing+std::abs(route())/run;}
double Call::leave() const {return recall>=0 ? recall : !retired ? infinity : fire ? out()+3.4 : arrival()+5;}
std::array<double,2> Call::suppression(double now) const
{
    if (!fire || now<started) return {};
    const double t=now-nozzle(),remaining=std::clamp((out()-now)/3.36,0.,1.);
    return {std::min(1.,(now-started)*2.5)*std::pow(remaining,1.3),
            std::max(0.,std::min({1.,t/.17,(4.5-t)/.65}))};
}
double Call::travel(double now,bool backup) const
{
    const double delay=backup ? lag : 0.;
    const auto reached=std::min(arrival()-started-ready,std::max(0.,std::min(now,leave())-started-ready-delay));
    const double back=std::max(0.,now-leave()-(lag-delay));
    const double away=std::max(0.,reached-crossing);
    if (back<away*run/walk) return reached-back*walk/run;
    return std::max(0.,std::min(crossing,reached)-(back-away*run/walk));
}
bool Call::clear(double now) const
{
    return now>=std::max(leave(),started+2.5) && travel(now)==0 && travel(now,true)==0;
}
double Medical::arrival() const
{
    return std::max(call.leave()+6,started+6+std::abs(std::remainder(call.station-site,call.stations))/26);
}
Medical Medical::schedule(const Call& call,std::span<const Medical> jobs)
{
    std::optional<Medical> best;
    const auto key=[](const Medical& j) {
        return std::tuple(j.arrival(),j.started,std::abs(std::remainder(j.call.station-j.site,j.call.stations)));
    };
    for (int s:stationPlan(call.stations).medical) if (s*call.side>0) {
        Medical candidate{call,std::abs(s),call.started};
        for (const auto& j:jobs) if (j.site==candidate.site)
            candidate.started=std::max(candidate.started,j.end());
        if (!best || key(candidate)<key(*best)) best=candidate;
    }
    if (!best) throw std::logic_error("No medical post on this side.");
    return *best;
}
double Recovery::route() const
{
    if (direct) return 0;
    const int delta=crane-call.station;
    return call.side>0 ? double(delta) : std::remainder(delta,call.stations);
}
double Recovery::duration() const
{
    const double d=std::abs(route()),a=push ? .75 : 2.,v=push ? 1.65 : 10.;
    return d<=v*v/a ? 2*std::sqrt(d/a) : v/a+d/v;
}
double Recovery::along(double now) const
{
    const double d=duration(),t=std::clamp(now-depart,0.,d),a=push ? .75 : 2.;
    const double ramp=std::min((push ? 1.65 : 10.)/a,d/2);
    const double distance=t<ramp ? .5*a*t*t : t<d-ramp ? .5*a*ramp*(2*t-ramp)
            : std::abs(route())-.5*a*(d-t)*(d-t);
    return call.station+std::copysign(distance,route());
}
Recovery Recovery::schedule(const Circuit& track,const Call& call,double start,bool medical,bool rollable,
                            std::span<const Recovery> jobs)
{
    const auto route=[&](Crane c) {
        const auto d=c.station-call.station;
        return c.side!=call.side ? infinity : std::abs(c.side>0 ? double(d) : std::remainder(d,call.stations));
    };
    const auto mount=std::ranges::min(sites(track).lifts,{},route);
    Recovery j{call,mount.station,start,0,medical};
    double free=0;
    for (const auto& job:jobs) if (job.crane==j.crane) free=std::max(free,job.end());
    const auto length=std::abs(j.route());
    j.direct=length<=26 && (call.point-pivot(track,mount)).length()<=26;
    j.push=rollable && !j.direct && length>0 && length<=32;
    double wait=0;
    if (j.direct || call.route()*j.route()<0)
        wait=lag+crossing+std::min(std::abs(call.route()),12+(j.direct ? 0. : length))/walk;
    j.depart=std::max({start,call.leave()+wait,free})+5;
    return j;
}

Vec MarshalPush::point(const Circuit& track,double travel) const
{
    const auto edge=verge(track,sites(track).lifts[crane].side,along(travel));
    return edge+offset*(1-smooth(travel/std::min(14.,length())));
}

double Pickup::end() const
{
    const double d=recall<0 ? distance : distance*ease((recall-started)/(arrival()-started));
    return retreat()+std::max(.6,d/(recall<0 ? 2.5 : 3.45));
}
std::string Pickup::key(bool watcher) const
{
    char time[64];
    const auto stamp=std::to_chars(std::begin(time),std::end(time),started,std::chars_format::fixed,9);
    return "pickup/"+std::to_string(source)+"/"+std::string(time,stamp.ptr)+(watcher ? "/lookout" : "/picker");
}
Pose Pickup::lookout(const Circuit& track) const
{
    const auto& a=path.front();const auto& b=path.at(1);
    const auto h=heading(b.xy-a.xy)-std::numbers::pi/2;
    const auto p=a.xy+Vec{std::cos(h),std::sin(h)}*(track.adelaide ? 2.08 : .83);
    return {{p,track.drivingHeight(p.x,p.y,a.z)},heading(b.xy-p)};
}
Pose Pickup::pose(double now) const
{
    const double out=(std::min(now,retreat())-started)/(arrival()-started);
    const double back=(now-retreat())/(end()-retreat());
    const double reached=distance*ease(out),returned=reached*ease(back);
    double left=reached-returned;
    Pose pose;
    for (std::size_t i=1;i<path.size();++i) {
        auto p=path[i-1],q=path[i];
        const auto length=rescue::distance(p,q);
        if (length>0 && (left<=length || i+1==path.size())) {
            const double u=std::clamp(left/length,0.,1.);
            pose.point={p.xy+(q.xy-p.xy)*u,p.z+(q.z-p.z)*u};
            pose.heading=heading(q.xy-p.xy);
            break;
        }
        left-=length;
    }
    if (out>=1 && now<retreat()) pose.heading=heading(target.xy-pose.point.xy);
    if (now>=retreat()) pose.heading+=std::numbers::pi;
    else if (carrying(now)) pose.heading+=std::numbers::pi*ease((now-picked())/.65);
    pose.walking=(out>0 && out<1 && now<retreat()) || (back>0 && back<1);
    pose.distance=reached+returned;
    return pose;
}
Pose Clearance::pose(double now) const
{
    const auto sample=[&](double time) {
        auto p=staging.xy;
        double last=started,total=0;
        for (const auto& stop:stops) {
            const auto d=stop.point-p;
            if (time<=stop.picked) {
                const double u=ease((time-last)/std::max(.001,stop.arrival-last));
                return Pose{{p+d*u,staging.z},heading(d),total+d.length()*u,u>0 && u<1};
            }
            total+=d.length();p=stop.point;last=stop.picked;
        }
        return Pose{{p,staging.z},0,total,false};
    };
    const auto retreat=recall>=0 ? recall : finished();
    if (now<retreat) return sample(now);
    auto pose=sample(retreat);
    const auto delta=staging.xy-pose.point.xy;
    const double u=ease((now-retreat)/withdraw);
    pose.heading=heading(delta);
    pose.distance+=delta.length()*u;
    pose.point.xy=pose.point.xy+delta*u;
    pose.walking=now<end();
    return pose;
}
Pose Clearance::worker(const Circuit& track,double now,int helper) const
{
    auto result=pose(now);
    auto outward=staging.xy-stops.front().point;
    if (outward.length()<1e-9) outward={0,1};
    const auto along=outward.right()*((track.reverse ? 1. : -1.)/outward.length());
    result.point.xy=result.point.xy+along*(helper ? 1.1 : -1.);
    result.point.z=track.drivingHeight(result.point.xy.x,result.point.xy.y,staging.z);
    if (!result.walking) result.heading=heading(along*(helper ? -1 : 1));
    return result;
}
std::string Clearance::key(int helper) const
{
    if (!originalKey.empty()) return originalKey+":"+std::to_string(helper);
    return "clearance/"+std::to_string(stops.front().hazard)+"/"+std::to_string(helper);
}

void Casualty::measure()
{
    retreatDistance=pathDistance(path);
    if (!treatment) return;
    const auto& home=path.back();
    const Point target{path.front().xy+knock,path.front().z};
    aidPath={home};
    for (std::size_t i=path.size()-1;i>1;--i)
        if (distance(aidPath.back(),path[i-1])>.035) aidPath.push_back(path[i-1]);
    if (distance(aidPath.back(),target)>.035) aidPath.push_back(target);
    auto lead=std::ranges::find_if(aidPath,[&](const Point& p){return (p.xy-home.xy).length()>.15;});
    const auto delta=lead==aidPath.end() ? Vec{std::cos(heading),std::sin(heading)} : lead->xy-home.xy;
    aidPath.insert(aidPath.begin(),{home.xy-delta*(1.75/delta.length()),home.z});
    aidDistance=pathDistance(aidPath);
}

double Casualty::arrival() const {return started<0 ? infinity : started+std::max(.9,aidDistance/3.45);}
double Casualty::lift() const {return arrival()+2.15;}
double Casualty::withdraw() const {return recall<0 ? lift()+1.05 : recall;}
double Casualty::aidEnd() const
{
    if (started<0) return infinity;
    const double d=recall<0 ? aidDistance : aidDistance*ease((withdraw()-started)/(arrival()-started));
    return withdraw()+std::max(.65,d/(recall<0 ? 2.55 : 3.45));
}
double Casualty::end() const
{
    if (treatment) return recall<0 ? aidEnd() : infinity;
    return struck+std::max(2.6,1.55+retreatDistance/2.8);
}
AidPose Casualty::aid(double now) const
{
    if (started<0) return {pathPose(aidPath,0)};
    const double age=std::min(now,withdraw());
    const double approach=(age-started)/(arrival()-started);
    const double retreat=(now-withdraw())/(aidEnd()-withdraw());
    const double reached=aidDistance*ease(approach),returned=reached*ease(retreat),progress=reached-returned;
    const auto point=pathPose(aidPath,progress).point;
    const auto a=pathPose(aidPath,std::max(0.,progress-.5)).point;
    const auto b=pathPose(aidPath,std::min(aidDistance,progress+.5)).point;
    double assess=smooth((age-arrival())/.55)*(1-smooth((now-lift())/.8));
    if (recall>=0) assess*=1-smooth((now-withdraw())/.38);
    const bool walking=(approach>0 && approach<1 && now<withdraw()) || (retreat>0 && retreat<1);
    return {{point,rescue::heading(b.xy-a.xy),reached+returned,walking},assess,
            recall<0 ? smooth((now-lift())/1.05) : 0.,recall<0 && now>=lift() && now<aidEnd()};
}
CasualtyPose Casualty::patient(double now) const
{
    const double age=std::max(0.,now-struck);
    if (treatment) {
        if (started>=0 && recall<0 && now>=lift()) {
            auto moving=aid(now);
            return {{moving.point,moving.heading,moving.distance,false},1.};
        }
        auto point=path.front();
        point.xy=point.xy+knock*smooth(age/.44);
        return {{point,heading},smooth(age/.36)};
    }
    const double walked=std::min(retreatDistance,2.8*std::max(0.,age-1.55));
    auto pose=pathPose(path,walked,heading);
    if (walked==0) pose.heading=heading;
    pose.point.xy=pose.point.xy+knock*(smooth(age/.44)*(1-smooth((age-1.15)/.60)));
    pose.distance=walked;
    pose.walking=walked>0 && walked<retreatDistance;
    return {pose,smooth(age/.36)*(1-smooth((age-.8)/.67))};
}

Dispatch::Dispatch(){moved_.fill(-1);hit_.fill(-10);}
bool Dispatch::idle() const
{
    return pushes_.empty() && calls.empty() && medical.empty() && recoveries.empty() && clearances.empty() &&
           pickups.empty() && casualties.empty();
}

bool Dispatch::struck(std::string_view key,double now) const
{
    return std::ranges::any_of(casualties,[&](const Casualty& c){return c.key==key && c.struck<=now && now<c.end();});
}

std::optional<Call> Dispatch::send(const Race& race,std::size_t i,bool retired,bool fire,bool serious)
{
    const auto& track=circuit(race);
    const auto p=centre(race.cars[i]);
    const int lap=int(track.baseRoute().size());
    const int index=station(track,p,race.cars[i].z);
    int side=(p-track.baseRoute()[index]).dot(normal(track,index))>0 ? 1 : -1;
    const auto main=std::remainder(index,lap);
    if (track.adelaide ? main>-245 && main<125 : main>-380 && main<305) side=-1;
    int post=-1;
    double nearest=infinity,previous=-1;
    for (int site:sites(track).fire) {
        if (side*site<=0) continue;
        const int k=std::abs(site);
        if (auto it=calls.find(k);it!=calls.end()) {
            const auto& call=it->second;
            if (retired && !fire && call.driver==i && !call.retired && call.recall<0 && (call.point-p).length()<=1.5) {
                post=k;previous=call.started;break;
            }
            continue;
        }
        const auto gap=std::abs(std::remainder(k-index,lap));
        if (gap<nearest) {nearest=gap;post=k;}
    }
    if (post<0) return {};
    Call job{i,post,index,side,p,race.elapsed,retired,fire,lap};
    if (retired) {
        auto blocked=[&](int k) {
            const auto near=[&](double target,double radius) {return std::abs(std::remainder(k-target,lap))<radius;};
            const auto spacing=serious ? 14. : 7.;
            if (near(post,spacing)) return true;
            for (const auto& [_,call]:calls) if (call.retired && near(call.station,spacing)) return true;
            for (const auto& j:recoveries) if (race.elapsed<j.lift()+5 && near(j.along(race.elapsed),spacing)) return true;
            for (const auto& j:medical) if (near(j.call.station,serious ? 26. : 14.)) return true;
            return false;
        };
        for (int n=0;blocked(job.station);++n) {
            if (n>=lap/7) return {};
            job.station=wrap(job.station+(track.reverse ? -7 : 7),lap);
        }
        job.point=verge(track,side,job.station);
    }
    if (previous>=0) job.started-=std::min(race.elapsed-previous,job.arrival()-race.elapsed);
    calls.insert_or_assign(post,job);
    return job;
}

void Dispatch::recover(Race& race,Live& live,const Call& call,double released,bool doctor)
{
    auto job=Recovery::schedule(circuit(race),call,released,doctor,rollable(live.entries[call.driver]),recoveries);
    recoveries.push_back(job);
    live.event(race,call.driver,Kind::recovery,job.push ? "Marshals to push car to crane" :
               job.direct ? "Crane recovery crew dispatched" : doctor ? "Heavy recovery crew dispatched" :
               "Recovery crew dispatched");
}

void Dispatch::pushStoppedCars(Race& race,Live& live)
{
    const auto& track=circuit(race);
    const int lap=int(track.baseRoute().size());
    const auto plan=sites(track);
    const double now=race.elapsed;
    auto begin=[&](std::size_t driver,std::optional<std::size_t> crane={},std::optional<double> from={}) {
        const auto& car=race.cars[driver];
        const auto position=centre(car);
        const int at=station(track,position,car.z);
        const int side=(position-track.baseRoute()[at]).dot(normal(track,at))>0 ? 1 : -1;
        const auto gap=[&](int mark) {return std::abs(std::remainder(mark-at,lap));};
        if (!crane) {
            const auto nearest=std::ranges::min_element(plan.lifts,{},[&](Crane mount) {
                return gap(mount.station)+(mount.side==side ? 0. : 45.);
            });
            crane=std::size_t(nearest-plan.lifts.begin());
        }
        const auto mount=plan.lifts[*crane];
        const auto route=std::remainder(mount.station-at,lap);
        const int post=std::abs(std::ranges::min(plan.fire,{},[&](int site) {
            return site*mount.side>0 ? gap(std::abs(site)) : infinity;
        }));
        const double origin=at+std::remainder(from.value_or(post)-at,lap);
        return MarshalPush{driver,*crane,route<0 ? -1 : 1,double(at),std::abs(route),origin,now,
            now+std::abs(origin-at)/run+2.5,position-verge(track,mount.side,at),car.heading};
    };
    auto available=[&](std::size_t i) {
        return !dispatched_[i] && race.cars[i].speed<.7 && marshalCandidate(race,live,i);
    };
    if (pushes_.empty()) {
        std::optional<std::size_t> next;
        for (std::size_t i=0;i<race.cars.size();++i) if (available(i) &&
                (!next || live.entries[i].retiredAt<live.entries[*next].retiredAt)) next=i;
        if (!next) return;
        pushes_.push_back(begin(*next));
        live.event(race,*next,Kind::recovery,"Marshals to push stopped car to crane");
    }
    auto& job=pushes_.back();
    auto& car=race.cars[job.driver];
    job.moving=false;
    if (now<job.depart) return;

    // The crew needs a car length of room. A passing car makes them wait,
    // while a stopped car in their path needs to be recovered first.
    const auto position=centre(car);
    const auto path=job.point(track,std::min(job.length(),job.distance+5.5))-position;
    const auto length=path.length();
    const auto direction=path*(1/std::max(.001,length));
    std::optional<std::size_t> blocker;
    double nearest=infinity;
    for (std::size_t i=0;i<race.cars.size();++i) {
        const auto& other=race.cars[i];
        if (i==job.driver || live.entries[i].recovered || race.waiting(i) || std::abs(car.z-other.z)>1.8) continue;
        const auto relative=centre(other)-position;
        const double ahead=relative.dot(direction);
        if (ahead<=0 || ahead>=nearest || ahead>length+2.4 ||
            (relative-direction*std::min(ahead,length)).length()>2.35) continue;
        blocker=i;nearest=ahead;
    }
    if (blocker) {
        car.speed=0;
        if (available(*blocker) && std::ranges::find(pushes_,*blocker,&MarshalPush::driver)==pushes_.end()) {
            const auto driver=job.driver,crane=job.crane;
            const auto from=job.along(job.distance);
            pushes_.push_back(begin(*blocker,crane,from));
            live.event(race,*blocker,Kind::recovery,"Marshals clearing the blocking car first",0,int(driver));
        }
        return;
    }

    const double travel=std::min(job.length(),job.distance+1.65*tickSeconds);
    const auto point=job.point(track,travel);
    const auto axis=normal(track,wrap(int(std::lround(job.along(travel))),int(lap)));
    const auto yaw=heading(Vec{axis.y,-axis.x}*(track.reverse ? -1. : 1.));
    car.heading=job.heading+std::remainder(yaw-job.heading,2*std::numbers::pi)*smooth(travel/6.);
    car.x=point.x;car.y=point.y;car.z=track.drivingHeight(car.x,car.y,car.z);
    const double travelled=(point-position).length();
    car.speed=travelled/tickSeconds;
    const int sign=track.reverse ? -job.direction : job.direction;
    for (auto& angle:car.rotation) angle+=sign*travelled/.31;
    job.distance=travel;
    job.moving=true;
    if (travel<job.length()) return;

    const auto mount=plan.lifts[job.crane];
    const Call atCrane{job.driver,mount.station,mount.station,mount.side,point,now,true,false,lap};
    double depart=now;
    for (const auto& lift:recoveries) if (lift.crane==mount.station) depart=std::max(depart,lift.end()+1);
    recoveries.push_back({atCrane,mount.station,now,depart,false,true,false,true});
    dispatched_[job.driver]=true;
    car.speed=0;
    live.event(race,job.driver,Kind::recovery,"Car at crane for lift");
    pushes_.pop_back();
    if (!pushes_.empty()) {
        auto& waiting=pushes_.back();
        waiting=begin(waiting.driver,waiting.crane,mount.station);
    }
}

void Dispatch::advance(Race& race,Live& live,bool stopped)
{
    const auto& track=circuit(race);
    const double now=race.elapsed;
    const auto tick=race.ticks();
    if (track.hasResponders()) {
        for (std::size_t i=0;i<race.cars.size();++i) {
            const auto& c=race.cars[i];
            const auto& entry=live.entries[i];
            if (c.retired) {
                if (dispatched_[i] || entry.reason=="Disqualified" || entry.reason=="Time limit") continue;
                if (live.settings.marshalRecovery && marshalCandidate(race,live,i)) continue;
                const bool fire=recoveryFire(entry,now);
                const bool serious=fire || entry.crash || now-entry.health.lastImpact<1 && entry.crashes>0;
                auto call=send(race,i,true,fire,serious);
                if (!call) continue;
                dispatched_[i]=true;
                if (serious) medical.push_back(Medical::schedule(*call,medical));
                if (serious && std::ranges::none_of(live.hazards.objects,[&](const Hazard& h){return h.source==i && h.flight;}))
                    live.hazards.add({Part::rubber,centre(c),1.15,now+90,i,now});
                live.event(race,i,Kind::recovery,fire ? "Engine fire, rescue and medical dispatched" :
                    serious ? "Heavy impact, rescue and medical dispatched" : "Stopped on circuit, rescue dispatched");
                continue;
            }
            if (stopped || c.finished || live.inLane(race,i)) {moved_[i]=-1;continue;}
            auto assigned=[&] { return std::ranges::any_of(calls,[&](const auto& item){
                return item.second.driver==i && item.second.recall<0;
            }); };
            if (c.impact>=8) {
                if (now-hit_[i]>2 && !assigned()) (void)send(race,i,false,false,false);
                hit_[i]=now;
            }
            if (c.speed>1) {
                if (c.speed>5 || moved_[i]>=0) moved_[i]=now;
                continue;
            }
            if ((now-hit_[i]<5 || (moved_[i]>=0 && now-moved_[i]>=4)) && !assigned())
                (void)send(race,i,false,false,false);
        }
        for (auto& [_,call]:calls) {
            if (call.retired && now>=call.leave() && now-call.leave()<1./60 &&
                std::ranges::none_of(medical,[&](const auto& j){return j.call.driver==call.driver;}) &&
                std::ranges::none_of(recoveries,[&](const auto& j){return j.call.driver==call.driver;}))
                recover(race,live,call,call.leave(),false);
            if (call.fire && cue(call.out(),tick)) live.event(race,call.driver,Kind::recovery,"Fire extinguished");
            const auto& c=race.cars[call.driver];
            if (!call.retired && call.recall<0 && (c.retired || (centre(c)-call.point).length()>1.5))
                call.recall=now;
        }
        std::erase_if(calls,[&](const auto& pair){return pair.second.clear(now);});
        std::erase_if(medical,[&](const Medical& job) {
            if (now>=job.end()) {recover(race,live,job.call,job.end(),true);return true;}
            if (cue(job.assessment(),tick)) live.event(race,job.call.driver,Kind::recovery,"Doctor assessing driver");
            else if (cue(job.extract(),tick)) live.event(race,job.call.driver,Kind::recovery,"Extraction team at cockpit");
            else if (cue(job.depart(),tick)) live.event(race,job.call.driver,Kind::recovery,"Ambulance departing");
            return false;
        });
        std::erase_if(recoveries,[&](const Recovery& j) {
            if (now>=j.landed() && !live.entries.at(j.call.driver).recovered) {
                live.entries[j.call.driver].recovered=true;
                live.event(race,j.call.driver,Kind::recovery,"Car recovered behind barrier");
            }
            return now>=j.end();
        });
        if (live.settings.marshalRecovery) pushStoppedCars(race,live);
    }
    treat(race);
    wheels(race,live);
    if (tick%12==0 && (!clearances.empty() || !live.hazards.objects.empty())) clean(race,live);
}

void Dispatch::treat(Race& race)
{
    const double now=race.elapsed;
    std::erase_if(casualties,[&](const Casualty& patient){return now>=patient.end();});
    if (race.ticks()%12) return;
    for (auto& c:casualties) {
        if (!c.treatment) continue;
        if (c.recall>=0) {
            if (now<c.aidEnd()) continue;
            c.started=c.recall=-1;
        }
        const auto clear=[&] {
            if (!c.exposed) return true;
            const auto location=c.path.front().xy+c.knock;
            constexpr double window=2.5+.9;
            for (std::size_t i=0;i<race.cars.size();++i) {
                const auto& car=race.cars[i];
                if (car.retired || car.finished || race.waiting(i) || race.visiting(i)) continue;
                const auto delta=location-centre(car);
                const double gap=delta.length();
                const auto& d=race.drivers_[i];
                const Vec velocity{d.vx,d.vy};
                if ((gap<16 || delta.dot(velocity)>0) && gap<=16+window*velocity.length()+5*window*window) return false;
            }
            return true;
        };
        if (c.started<0 && now>=c.struck+1.15 && clear()) c.started=now;
        else if (c.started>=0 && now<c.lift() && (c.aid(now).point.xy-c.path.front().xy).length()<9 && !clear())
            c.recall=now;
    }
}

namespace {
Point node(const Circuit& track,Vec p,double z,double rise=0) {
    return {p,track.drivingHeight(p.x,p.y,z)+rise};
}

std::vector<Point> path(const Circuit& track,Point target)
{
    const Vec p=target.xy;
    const double z=target.z;
    const int k=station(track,p,z);
    const auto n=normal(track,k);
    std::vector<Point> result;
    if (track.hasResponders()) {
        const int lap=int(track.baseRoute().size());
        const auto straight=std::remainder(k,lap);
        const bool pits=track.adelaide ? straight>-252 && straight<148 : straight>-380 && straight<305;
        const auto site=std::ranges::min(sites(track).fire,{},[&](int s) {
            return (s>0 && pits) ? infinity : std::abs(std::remainder(std::abs(s)-k,lap));
        });
        const int post=std::abs(site),side=site<0 ? -1 : 1;
        auto add=[&](int j,double offset,double height=0) {
            result.push_back(node(track,verge(track,side,j,offset),z,height));
        };
        add(post,1.60,.24);add(post,.3,1.03);add(post,-.65);
        const int span=int(std::remainder(k-post,lap)),step=span>0 ? 5 : -5;
        for (int i=step;std::abs(i)<std::abs(span);i+=step) add(post+i,-.65);
        if (span) add(k,-.65);
        result.push_back(node(track,p+n*(.58*side),z));
        return result;
    }
    double best=infinity;
    for (auto direction:{n*(-1),n}) {
        double wall=-1,edge=-1;
        for (int j=2;j<=128;++j) {
            const double d=j*.25;
            const auto q=p+direction*d;
            if (q.x<0 || q.y<0 || q.x>=track.width || q.y>=track.height) break;
            const auto surface=track.surfaceAt(q.x,q.y,z);
            if (surface==DrivingSurface::barrier) { if (wall<0) wall=d;continue; }
            if (wall>=0) {
                if (surface!=DrivingSurface::road && d<best) {
                    result={node(track,q+direction*.65,z),node(track,p+direction*((wall+d)*.5),z,.98),
                            node(track,p+direction*.58,z)};
                    best=d;
                }
                break;
            }
            if (surface==DrivingSurface::road) {
                if (edge>=0 && d-edge>3) break;
                edge=-1;
            } else {
                if (edge<0) edge=d;
                if (d-edge>=3 && d+40<best) {
                    best=d+40;
                    result={node(track,q,z),node(track,p+direction*.58,z)};
                }
            }
        }
    }
    return result;
}

std::vector<Point> retreat(std::span<const Point> route,Point worker)
{
    double closest=infinity;
    std::size_t sector=0;
    for (std::size_t i=1;i<route.size();++i) {
        const auto& a=route[i-1];const auto& b=route[i];
        const auto delta=b.xy-a.xy,offset=worker.xy-a.xy;
        const double dz=b.z-a.z,l2=std::max(1e-8,delta.dot(delta)+dz*dz);
        const double u=std::clamp((delta.dot(offset)+dz*(worker.z-a.z))/l2,0.,1.);
        const double gap=distance({a.xy+delta*u,a.z+dz*u},worker);
        if (gap<closest) {closest=gap;sector=i-1;}
    }
    std::vector<Point> points{worker};
    for (std::size_t i=sector+1;i>0;--i) points.push_back(route[i-1]);
    return points;
}

Point interpolate(Point a,Point b,double u) {return {a.xy+(b.xy-a.xy)*u,std::lerp(a.z,b.z,u)};}
bool barrier(const Circuit& track,Vec start,Vec end,double height)
{
    const auto delta=end-start;
    const auto samples=std::max(1,int(delta.length()*5));
    for (int i=1;i<=samples;++i) {
        const auto p=start+delta*(double(i)/samples);
        if (track.surfaceAt(p.x,p.y,height)==DrivingSurface::barrier) return true;
    }
    return false;
}

constexpr double bodyRadius=.28;
struct Worker {
    std::string key;
    Pose pose;
    Point previous;
    int outfit;
    bool exposed;
    Pickup* pickup=nullptr;
    Clearance* clearance=nullptr;
};
struct WorkerHit {
    std::size_t worker,source;
    double fraction,speed;
    Vec normal;
    const MovingBody* car=nullptr;
    Vec rolling{};
    double rise=0;
};

std::optional<WorkerHit> carHit(const Circuit& track,const Worker& w,std::size_t i,const MovingBody& car)
{
    const auto& body=car.body;
    const auto end=centre(body.car),point=w.pose.point.xy;
    if (std::abs(point.x-end.x)>4 || std::abs(point.y-end.y)>4) return {};
    const auto result=sweepCar(body.car,car.previous,w.previous.xy,point,bodyRadius);
    if (!result) return {};
    const auto [u,arm,n,corner]=*result;
    const auto at=interpolate(w.previous,w.pose.point,u);
    const auto from=car.previous+(end-car.previous)*u;
    const auto height=track.drivingHeight(from.x,from.y,body.car.z);
    if (at.z<height-1.55 || at.z>height+.76 || barrier(track,from,at.xy,body.car.z)) return {};
    const auto projected=std::max(Vec{body.vx,body.vy}.dot(n),(end-car.previous).dot(n)/tickSeconds);
    const auto speed=projected-(w.pose.point.xy-w.previous.xy).dot(n)/tickSeconds;
    if (projected>=1.8 && speed>=1.3) return WorkerHit{i,car.driver,u,speed,n,&car};
    return {};
}

std::optional<std::pair<double,double>> circle(Vec a,Vec b,double r)
{
    const auto delta=b-a;
    const auto aa=delta.dot(delta),gap=a.dot(a)-r*r;
    if (aa<1e-12) return gap<=0 ? std::optional(std::pair{0.,1.}) : std::nullopt;
    const auto bb=a.dot(delta),disc=bb*bb-aa*gap;
    if (disc<0) return {};
    const auto root=std::sqrt(disc);
    const auto lo=std::max(0.,(-bb-root)/aa),hi=std::min(1.,(-bb+root)/aa);
    if (lo>hi) return {};
    return std::pair{lo,hi};
}

void wheelHits(const Circuit& track,const WheelLoss& w,std::size_t source,double now,
               std::span<const Worker> workers,std::vector<WorkerHit>& impacts)
{
    const auto age=w.age(now),before=std::max(0.,age-tickSeconds);
    if (age<=0) return;
    const auto a=w.position(before),b=w.position(age);
    const auto bottomA=track.drivingHeight(a.x,a.y,w.z)+w.height(before);
    const auto bottomB=track.drivingHeight(b.x,b.y,w.z)+w.height(age);
    const auto falling=std::abs(bottomB-bottomA)/tickSeconds;
    if ((b-a).length()<tickSeconds && falling<1.5) return;
    const auto radius=w.radius();
    for (std::size_t i=0;i<workers.size();++i) {
        const auto& worker=workers[i];
        const auto old=worker.previous.xy-a,p=worker.pose.point.xy-b;
        if (std::abs(p.x)>1.8 || std::abs(p.y)>1.8) continue;
        const auto interval=circle(old,p,bodyRadius+radius);
        if (!interval) continue;
        auto [lo,hi]=*interval;
        const double start=bottomA-worker.previous.z,end=bottomB-worker.pose.point.z,dz=end-start;
        const double low=.08-2*radius,high=1.72;
        if (std::abs(dz)>1e-8) {
            const auto u=(low-start)/dz,v=(high-start)/dz;
            lo=std::max(lo,std::min(u,v));hi=std::min(hi,std::max(u,v));
        } else if (start<low || start>high) continue;
        if (lo>hi) continue;
        const auto centre=a+(b-a)*lo;
        const auto at=interpolate(worker.previous,worker.pose.point,lo);
        const auto time=std::lerp(before,age,lo),rise=w.height(time);
        if ((!worker.exposed && rise<.65) ||
            (rise<1 && barrier(track,centre,at.xy,track.drivingHeight(centre.x,centre.y,w.z)))) continue;
        const auto after=std::max(0.,time-w.landing());
        const auto velocity=w.velocity*(after<5 ? std::exp(-.85*after) : 0.);
        auto delta=old+(p-old)*lo;
        if (delta.length()<1e-5) delta=velocity.length()>1e-5 ? velocity : Vec{std::cos(worker.pose.heading),std::sin(worker.pose.heading)};
        const auto normal=delta*(1/delta.length());
        const double speed=std::max((old-p).dot(normal)/tickSeconds,.75*falling);
        if (speed>=1.5) impacts.push_back({i,source,lo,speed,normal,nullptr,velocity,rise});
    }
}
} // namespace

void Dispatch::collisions(Race& race,Live& live,std::span<const MovingBody> cars)
{
    if (pickups.empty() && clearances.empty()) return;
    const auto& track=circuit(race);
    const auto now=race.elapsed;
    std::vector<Worker> workers;
    for (auto& job:pickups) if (job.started<=now && now<job.end()) {
        const auto picker=job.key();
        if (!struck(picker,now)) {
            const auto pose=job.pose(now);
            const auto point=pose.point;
            const bool exposed=distance(point,job.path[0])>.75*distance(job.path[0],job.path[1]) ||
                               track.racingSurfaceAt(point.xy.x,point.xy.y,point.z);
            workers.push_back({picker,pose,job.pose(std::max(job.started,now-tickSeconds)).point,0,exposed,&job});
        }
        const auto lookout=job.key(true);
        if (!struck(lookout,now)) {
            const auto pose=job.lookout(track);
            workers.push_back({lookout,pose,pose.point,1,false,&job});
        }
    }
    for (auto& job:clearances) if (job.started<=now && now<job.end())
        for (int helper=0;helper<2;++helper) {
            auto key=job.key(helper);
            if (!struck(key,now)) workers.push_back({std::move(key),job.worker(track,now,helper),
                job.worker(track,std::max(job.started,now-tickSeconds),helper).point,helper,true,nullptr,&job});
        }
    if (workers.empty()) return;
    std::vector<WorkerHit> impacts;
    for (const auto& moving:cars)
        for (std::size_t i=0;i<workers.size();++i)
            if (auto hit=carHit(track,workers[i],i,moving)) impacts.push_back(*hit);
    for (std::size_t i=0;i<live.entries.size();++i)
        if (const auto& w=live.entries[i].health.lost;w && w->active(now)) wheelHits(track,*w,i,now,workers,impacts);
    std::stable_sort(impacts.begin(),impacts.end(),[](const WorkerHit& a,const WorkerHit& b){return a.fraction<b.fraction;});
    std::bitset<26> usedWheels;
    for (const auto& hit:impacts) {
        const auto& worker=workers[hit.worker];
        if (struck(worker.key,now) || (!hit.car && usedWheels[hit.source])) continue;
        if (casualties.size()>=96) break;
        const auto at=interpolate(worker.previous,worker.pose.point,hit.fraction);
        const auto n=hit.normal;
        auto knock=n*std::min(hit.car ? .93 : .63,.05*hit.speed);
        if (barrier(track,at.xy,at.xy+knock,at.z)) knock={};
        if (hit.car) {
            const auto& body=hit.car->body;
            const auto impulse=std::min({1.6,.06*hit.speed,std::max(0.,Vec{body.vx,body.vy}.dot(n))});
            body.vx-=n.x*impulse;body.vy-=n.y*impulse;
            body.car.speed=std::hypot(body.vx,body.vy);
            body.car.touching=true;
        } else {
            usedWheels.set(hit.source);
            auto& w=*live.entries[hit.source].health.lost;
            const auto along=std::max(0.,n.dot(hit.rolling));
            w.origin=at.xy-n*(w.radius()+bodyRadius+.05);
            w.z=track.drivingHeight(w.origin.x,w.origin.y,w.z);
            w.velocity=hit.rolling*.66-n*(1.02*along+.5);
            w.redirected=now;w.rise=std::min(3.3,hit.rise);w.lift=std::min(2.,hit.speed*.085);
            w.awaiting=false;
        }
        Casualty c;
        c.key=worker.key;c.outfit=worker.outfit;c.wheel=!hit.car;c.exposed=worker.exposed;c.treatment=true;
        c.struck=now;c.heading=worker.pose.heading;c.knock=knock;c.path={at};
        if (auto* job=worker.pickup) {
            if (!worker.outfit) {
                const auto route=retreat(job->path,worker.pose.point);
                c.path.insert(c.path.end(),route.begin(),route.end());
                if (job->recall<0) {
                    auto& loss=live.entries[job->source].health.lost;
                    if (job->carrying(now) && loss && loss->collected>=0) {
                        loss->collected=-1;loss->redirected=now;loss->awaiting=false;
                        loss->origin=at.xy;
                        loss->z=track.drivingHeight(at.xy.x,at.xy.y,loss->z);
                        loss->velocity=knock*4;loss->lift=.6;loss->rise=std::min(2.4,.82+std::max(0.,at.z-loss->z));
                    }
                    job->recall=now;
                }
            }
        } else if (auto* cleanup=worker.clearance) {
            auto escape=path(track,at);
            if (!escape.empty()) {
                std::ranges::reverse(escape);
                c.path.insert(c.path.end(),escape.begin(),escape.end());
            } else c.path.push_back(cleanup->worker(track,cleanup->started,worker.outfit).point);
            if (cleanup->recall<0 && now<=cleanup->finished()) cleanup->recall=now;
        }
        c.measure();
        live.event(race,hit.source,Kind::warning,c.wheel ? "Marshal struck by a loose tyre. Medical crew called." :
                   "Marshal struck by a car. Medical crew called.",hit.speed);
        casualties.push_back(std::move(c));
    }
}

void Dispatch::wheels(Race& race,Live& live)
{
    const bool review=race.ticks()%12==0;
    const double now=race.elapsed;
    const auto& track=circuit(race);
    for (auto& j:pickups) if (j.recall<0) {
        auto& current=live.entries[j.source].health.lost;
        const bool same=current && current->elapsed==j.wheel.elapsed && current->redirected==j.wheel.redirected;
        const bool exposed=review && now<j.picked() && (j.pose(now).point.xy-j.target.xy).length()<8;
        if (!same || (exposed && !safe(race,j.target.xy))) j.recall=now;
        else if (now>=j.picked() && current->collected<0) {
            current->collected=j.picked();
            current->awaiting=false;
            live.event(race,j.source,Kind::recovery,"Wheel collected");
        }
    }
    std::erase_if(pickups,[&](const Pickup& j){return now>=j.end();});
    if (!review) return;
    for (std::size_t i=0;i<live.entries.size();++i) {
        auto& wheel=live.entries[i].health.lost;
        if (!wheel || !wheel->obstruction(track,now) || !wheel->settled(now)) continue;
        wheel->awaiting=true;
        const auto p=wheel->position(wheel->age(now));
        if (std::ranges::any_of(pickups,[&](const auto& j){return i==j.source || (p-j.target.xy).length()<10;})) continue;
        if (std::ranges::any_of(casualties,[&](const auto& c){return c.exposed && (p-c.path.front().xy).length()<10;})) continue;
        if (!safe(race,p)) continue;
        const auto target=node(track,p,wheel->z);
        auto route=path(track,target);
        if (route.size()<2) continue;
        double d=0;
        for (std::size_t k=1;k<route.size();++k) d+=distance(route[k-1],route[k]);
        pickups.push_back({i,race.cars[i].number,*wheel,target,std::move(route),now,d});
        live.event(race,i,Kind::recovery,"Marshal collecting loose wheel");
    }
}

void Dispatch::clean(Race& race,Live& live)
{
    const auto now=race.elapsed;
    const auto& track=circuit(race);
    auto& objects=live.hazards.objects;
    auto clear=[&](const Clearance& job) {
        for (const auto& stop:job.stops) {
            const auto p=stop.point;
            if (!safe(race,p,job.withdraw)) return false;
            for (const auto& [_,c]:calls) if (now<c.leave() && (c.point-p).length()<6) return false;
            for (const auto& j:medical) if ((j.call.point-p).length()<14) return false;
            for (const auto& j:pickups) if ((j.target.xy-p).length()<5) return false;
            for (const auto& c:casualties) if (c.exposed && (c.patient(now).point.xy-p).length()<8) return false;
            for (const auto& j:recoveries) if (now<j.lift()+5) {
                const bool moving=j.route()!=0 && now>j.depart-5 && now<j.ready();
                if ((verge(track,j.call.side,j.along(now))-p).length()<(moving ? (j.push ? 15 : 42) : 9)) return false;
            }
        }
        return true;
    };
    std::erase_if(clearances,[&](const auto& j){return now>=j.end();});
    for (auto& job:clearances) if (job.recall<0) {
        const bool allowed=clear(job);
        bool pending=false;
        for (const auto& stop:job.stops) {
            const auto it=std::ranges::find(objects,stop.hazard,&Hazard::id);
            if (it==objects.end() || it->expires<=now) continue;
            pending=true;
            if (allowed && now>=stop.picked) {
                live.event(race,it->source,Kind::recovery,"Track cleared of "+std::string(partNames[unsigned(it->part)]));
                objects.erase(it);
            }
        }
        if ((!allowed && pending) || (!pending && now<job.finished())) job.recall=std::min(now,job.finished());
    }
    const auto free=[&](Vec p) {
        for (const auto& job:clearances)
            for (const auto& stop:job.stops) if ((p-stop.point).length()<6) return false;
        return true;
    };
    const auto readyForRemoval=[&](const Hazard& h) {
        return now-h.dropped>=(h.flight ? h.flight->settles()+.6 : 10.);
    };
    const auto neighbour=[](const Hazard& a,const Hazard& b) {
        return a.flight && b.flight && a.source==b.source && a.dropped==b.dropped && (a.target-b.target).length()<=6;
    };
    std::vector<const Hazard*> readyItems;
    for (const auto& h:objects) if (readyForRemoval(h) && (!h.liquid() || track.hasResponders()) &&
        std::ranges::none_of(objects,[&](const Hazard& other){return neighbour(h,other) && !readyForRemoval(other);}))
        readyItems.push_back(&h);
    const auto priority=[&](const Hazard* h) {
        return std::pair(h->flight && track.surfaceAt(h->target.x,h->target.y,h->flight->z)==DrivingSurface::road,
                         h->flight ? h->radius : 0.);
    };
    std::stable_sort(readyItems.begin(),readyItems.end(),[&](auto a,auto b){return priority(a)>priority(b);});
    for (auto h:readyItems) {
        const Vec p=h->target;
        if (!free(p) || !safe(race,p)) continue;
        const double z=h->flight ? h->flight->z : track.heightAt(p.x,p.y);
        const auto k=station(track,p,z);
        const int side=(p-track.baseRoute()[k]).dot(normal(track,k))>0 ? 1 : -1;
        Point staging;
        if (track.adelaide) staging=node(track,verge(track,side,k,-.62),z);
        else {
            auto points=path(track,{p,z});
            if (points.empty()) continue;
            staging=points.front();
        }
        const double arrival=now+(track.adelaide ? 2.5 : std::max(2.5,(p-staging.xy).length()/3.25));
        Clearance job{h->source,now,{{h->id,p,arrival,arrival+(h->liquid() ? 4.5 : 3.)}},staging};
        if (job.finished()>=h->expires || !clear(job)) continue;
        const auto walkable=[&](Vec a,Vec b) {
            const int count=std::max(1,int(std::ceil((a-b).length()*4)));
            for (int j=1;j<=count;++j) {
                const auto pos=a+(b-a)*(double(j)/count);
                if (track.surfaceAt(pos.x,pos.y,z)==DrivingSurface::barrier) return false;
            }
            return true;
        };
        std::vector<const Hazard*> neighbours;
        for (auto a:readyItems) if (neighbour(*h,*a) && a->target!=p && free(a->target)) neighbours.push_back(a);
        for (int n=0;n<4 && !neighbours.empty();++n) {
            const auto last=job.stops.back().point;
            const auto it=std::ranges::min_element(neighbours,{},[&](const Hazard* a){return (last-a->target).length();});
            const auto target=*it;
            neighbours.erase(it);
            const auto q=target->target;
            if (!walkable(last,q) || !walkable(track.adelaide ? p : staging.xy,q)) continue;
            const double next=job.finished()+(q-last).length()/2.65;
            if (next+1.25>=target->expires) continue;
            auto test=job;
            test.stops.push_back({target->id,q,next,next+1.25});
            const double retreat=track.adelaide ? 2.5+(q-p).length()/3.25 : (q-staging.xy).length()/3.25;
            test.withdraw=std::max(test.withdraw,retreat);
            if (clear(test)) job=std::move(test);
        }
        clearances.push_back(std::move(job));
    }
}

std::vector<Caution> Dispatch::warnings(const Race& race,const Live& live) const
{
    const auto& track=circuit(race);
    const auto now=race.elapsed;
    std::vector<Caution> result;
    const double n=double(track.baseRoute().size());
    const auto warn=[&](Vec p,bool serious,std::optional<double> height={}) {
        const double d=station(track,p,height);
        result.push_back({track.reverse && d>0 ? n-d : d,serious});
    };
    for (const auto& [_,c]:calls) if (c.recall<0 && now<c.leave()) warn(c.point,false);
    for (const auto& j:medical) warn(j.call.point,true);
    for (const auto& j:recoveries) if (!j.marshalled && now<j.lift()+6)
        result.push_back({(track.reverse ? -1 : 1)*j.along(now),true});
    for (const auto& h:live.hazards.objects) warn(h.target,false);
    for (const auto& e:live.entries) if (auto& w=e.health.lost;w && w->obstruction(track,now))
        warn(w->position(w->age(now)),false);
    for (const auto& j:pickups) {warn(j.target.xy,true);warn(j.pose(now).point.xy,true);}
    for (const auto& j:clearances) warn(j.stops.front().point,true);
    for (const auto& c:casualties) if (c.exposed && c.struck<=now && now<c.end()) {
        const auto patient=c.patient(now).point;
        warn(patient.xy,true,patient.z);
        if (c.treatment && c.aidActive(now)) {
            const auto aid=c.aid(now).point;
            warn(aid.xy,true,aid.z);
        }
    }
    return result;
}
} // namespace df::rescue
