#include "director.hpp"
#include "gp_driver.hpp"
#include "live.hpp"
#include "suzuka_pit.hpp"
#include "research.hpp"
#include <algorithm>
#include <cmath>
#include <numeric>

namespace df {
namespace {
using Vec=CircuitPoint;
using Kind=LiveEvent::Kind;
constexpr double infinity=std::numeric_limits<double>::infinity();
constexpr double decision=-294.;
double pos(double distance,double length)
{
    const double d=std::fmod(distance,length);
    return d<0 ? d+length : d;
}
double blend(double t)
{
    const double x=std::clamp(t,0.,1.);
    return x*x*(3-2*x);
}
double follow(double gap,double speed,double distance)
{
    return std::max(0.,speed+(gap-distance-speed*.22)*.86);
}
bool active(const Race& race,std::size_t i) {return !race.cars[i].finished && !race.cars[i].retired && !race.waiting(i) && !race.visiting(i);}
} // namespace

std::optional<Offence> Steward::review(double reverse,bool forward,bool missed)
{
    if (blackFlag) return {};
    const auto strike=[&](std::string reason) {
        strikes=std::min(3,strikes+1);
        return Offence{std::move(reason),strikes,strikes==3};
    };
    if (forward) {wrongWay=0;reported=false;}
    else if (reverse>0) {
        const auto old=wrongWay;
        wrongWay=std::min(45.,old+reverse);
        if (old<45 && wrongWay>=45) {
            if (!reported) (void)strike("Wrong-way driving");
            reported=true;
            return Offence{"Sustained wrong-way driving",strikes,true};
        }
        if (wrongWay>=15 && !reported) {
            reported=true;
            return strike("Wrong-way driving");
        }
    }
    if (missed) return strike("Missed checkpoint");
    return {};
}
std::optional<Offence> Steward::motion(Vec from,Vec to,Vec tangent,bool contact,bool missed)
{
    const double along=contact ? 0 : (to-from).dot(tangent);
    return review(along<=-8*tickSeconds ? -along : 0,along>=8*tickSeconds,missed);
}

Director::Director(const Race& race)
{
    const auto& track=*race.settings_.track->circuit;
    if (track.adelaide) {
        posts={133,313,566,758,916,1103,1301,1492,1712,1906,2164,2391,2613,2831,3029,3221,3393,3565,3742};
    } else if (track.originalSuzuka()) {
        posts={168,339,485,680,822,925,1110,1300,1472,1650,1860,2030,2150,2260,2450,2630,
               2782,2964,3160,3390,3565,3722,3885,4112,4367,4622,4832,5010,5190,5387,5594,5780};
    } else {
        const int count=std::clamp(int(std::round(race.length()/190)),6,48);
        for (int k=0;k<count;++k) posts.push_back(k*double(track.baseRoute().size())/count);
    }
    warnings.assign(posts.size(),Flag::racing);
    cleared.assign(posts.size(),-1.);
    if (race.pack_) limits_=race.pack_->plan().limits;
    else if (race.gridDrivers_) {
        const auto& road=race.gridDrivers_->road();
        const int n=int(road.points.size());
        std::vector<double> gradients(n);
        limits_.resize(n);
        for (int i=0;i<n;++i) {
            const auto& a=road.points[i];
            const auto& b=road.points[road.wrap(i+1)];
            const auto& previous=road.points[road.wrap(i-7)];
            const auto& next=road.points[road.wrap(i+7)];
            const double turn=std::atan2(next.dy,next.dx)-std::atan2(previous.dy,previous.dx);
            const auto curvature=std::abs(std::atan2(std::sin(turn),std::cos(turn)))/14;
            const double grip=std::min(1.,track.gripAt(a.x,a.y));
            limits_[i]=8.6*grip/std::max(curvature,8.6/(48*48));
            gradients[i]=11*std::hypot(a.x-b.x,a.y-b.y)*grip;
        }
        for (int pass=0;pass<2;++pass) for (int i=n-1;i>=0;--i)
            limits_[i]=std::min(limits_[i],limits_[road.wrap(i+1)]+gradients[i]);
        for (auto& v:limits_) v=std::sqrt(v);
    }
}

double Director::roadLimit(const Race& race,double position) const
{
    if (limits_.empty()) return 48;
    const auto n=limits_.size();
    const auto index=std::size_t(std::nearbyint(pos(position,race.length())/race.length()*n))%n;
    return limits_[index];
}

bool Director::blackFlag(Race& race,Live& live,std::size_t i)
{
    if (i>=race.cars.size() || !race.ticks() || !active(race,i) || stewards[i].blackFlag) return false;
    stewards[i].blackFlag=3;
    live.event(race,i,Kind::penalty,"Black flag, report to the pits within three laps");
    return true;
}

void Director::review(Race& race,Live& live,std::size_t i)
{
    auto& c=race.cars[i];
    auto& d=race.drivers_[i];
    auto& officer=stewards[i];
    if (c.retired || officer.returning || d.inLane || race.timers_.empty()) return;
    const auto& track=*race.settings_.track->circuit;
    const auto& seg=race.segments_[d.segment];
    const Vec p{d.oldX,d.oldY},q{c.x,c.y};
    auto& timer=race.timers_[i];
    const bool wasFlagged=officer.blackFlag!=0;
    if (!c.finished && !wasFlagged) {
        auto offence=officer.motion(p,q,{seg.dx,seg.dy},c.touching || c.wallContact,timer.missedCheckpoint);
        if (offence) {
            live.event(race,i,Kind::penalty,offence->reason,offence->strikes);
            if (offence->black) blackFlag(race,live,i);
        }
    }
    if (!officer.blackFlag) return;
    const auto& gate=track.gates.front();
    if (wasFlagged && !stopped() && timer.laps>0) {
        if (auto crossing=gate.crossing(p,q);crossing && crossing->forward) --officer.blackFlag;
    }
    if (c.finished || !officer.blackFlag) {
        c.finished=false;
        live.retire(race,i,"Disqualified");
        return;
    }
    const double threshold=track.originalSuzuka()?suzuka::pit::entry:decision;
    const bool atEntry=track.hasResponders() && c.trackDistance>race.length()+threshold-10 &&
        (p-gate.center).dot(gate.forward)<threshold && (q-gate.center).dot(gate.forward)>=threshold;
    // A six-car meeting owns its guided pit lane and human acknowledgement.
    if ((!race.pack_ || race.cars.size()==26) && !stopped() && atEntry) {
        officer.returning=true;
        if (race.gridDrivers_) race.gridDrivers_->release(i);
    }
}

bool Director::guide(Race& race,Live& live,std::size_t i)
{
    if (!stewards[i].returning) return false;
    const auto& gate=race.settings_.track->circuit->gates.front();
    auto& c=race.cars[i];
    auto& d=race.drivers_[i];
    const auto p=Vec{c.x,c.y}-gate.center;
    const bool japan=race.settings_.track->circuit->originalSuzuka();
    const double along=p.dot(gate.forward),lateral=gate.forward.cross(p);
    const double box=japan ? research::pitBox(int(i)) : -172+6.*i;
    const auto forward=std::max(0.,gate.forward.dot({d.vx,d.vy}));
    double goal=stopped() ? 0. : std::min(20.,std::sqrt(16*std::max(0.,box-along)));
    for (std::size_t j=0;j<race.cars.size();++j) if (j!=i && stewards[j].returning && !race.cars[j].retired) {
        const auto& other=race.cars[j];
        const double gap=gate.forward.dot(Vec{other.x-c.x,other.y-c.y});
        if (gap>0 && gap<35) goal=std::min(goal,std::sqrt(16*std::max(0.,gap-6)));
    }
    const double station=std::min(box,along+std::clamp(goal,forward-8*tickSeconds,forward+8*tickSeconds)*tickSeconds);
    const auto offset=japan ? suzuka::pit::approach(station,box,along,lateral) :
        station<-220 ? 11+(lateral-11)*(1-blend((station-decision)/74))/std::max(1e-8,1-blend((along-decision)/74)) :
        11+4.5*blend((station-box+47)/36);
    const auto target=gate.center+gate.forward*station+gate.forward.right()*offset;
    d.vx=(target.x-c.x)/tickSeconds;d.vy=(target.y-c.y)/tickSeconds;
    c.x=target.x;c.y=target.y;
    const auto v=std::hypot(d.vx,d.vy);
    if (v>.01) c.heading=std::atan2(d.vy,d.vx);
    d.inLane=true;
    d.yaw=c.steer=c.slip=0;
    c.pitch*=.96;c.roll*=.96;c.gear=1;
    c.rpm=std::max(1800.,c.redline*v/race.vehicles_[i].engine.gearSpeed(1));
    for (auto& angle:c.rotation) angle+=v*tickSeconds/.33;
    if (station>=box) live.retire(race,i,"Disqualified");
    return true;
}

void Director::sectors(std::span<const rescue::Caution> sites,double now,double length)
{
    const auto before=warnings;
    std::ranges::fill(warnings,Flag::racing);
    const auto n=posts.size();
    for (const auto& [station,serious]:sites) {
        const auto right=std::upper_bound(posts.begin(),posts.end(),pos(station,length))-posts.begin();
        const auto k=(std::size_t(right)+n-1)%n;
        if (serious) warnings[k]=warnings[(k+n-1)%n]=Flag::doubleYellow;
        else if (warnings[k]!=Flag::doubleYellow) warnings[k]=Flag::yellow;
    }
    for (std::size_t k=0;k<n;++k) {
        if (warnings[k]!=Flag::racing) cleared[k]=-1;
        else if (before[k]!=Flag::racing) cleared[k]=now+4;
    }
}

Flag Director::signal(std::size_t i,double now) const
{
    if (stopped()) return Flag::red;
    if (escort()) return Flag::safety;
    if (warnings.at(i)!=Flag::racing) return warnings[i];
    if (now<cleared[i] || phase==Flag::green || warnings[(i+posts.size()-1)%posts.size()]!=Flag::racing)
        return Flag::green;
    return Flag::racing;
}

void Director::change(Race& race,Live& live,Flag next)
{
    if (phase==next) return;
    const bool held=stopped();
    phase=next;
    since=race.elapsed;
    if (held && !stopped()) {
        for (std::size_t i=0;i<live.entries.size();++i) {
            live.entries[i].moved=race.ticks();
            live.entries[i].progressMark=race.progress(i);
        }
        if (phase==Flag::green) launch=since;
    }
    if (phase==Flag::in) returning=true;
    if (stopped() || escort()) {
        if (queue.empty()) for (auto i:race.order_) if (active(race,i)) queue.push_back(i);
    } else queue.clear();
    live.event(race,0,Kind::flag,std::string(flagNames[int(next)]));
}

std::optional<std::size_t> Director::leader(const Race& race) const
{
    for (auto i:queue) if (active(race,i)) return i;
    return {};
}

void Director::report(Race& race,Live& live)
{
    const auto tick=race.ticks();
    const double now=race.elapsed;
    std::bitset<26> out;
    for (std::size_t i=0;i<race.cars.size();++i) out[i]=race.cars[i].retired;
    if (tick<nextReport && out==incidents) return;
    nextReport=tick+12;
    incidents=out;
    const auto& dispatch=live.dispatch;
    const auto cautions=dispatch.warnings(race,live);
    const auto& track=*race.settings_.track->circuit;
    sectors(cautions,now,double(track.baseRoute().size()));
    const bool warning=!cautions.empty();
    double high=0;
    for (const auto& c:race.cars) if (!c.retired && !c.finished) high=std::max(high,c.speed);
    if (warning && brakeAt<0) {brakeAt=now;brakeSpeed=high;}
    else if (!warning && queue.empty()) brakeAt=-1;
    std::bitset<26> atSite;
    for (const auto& a:dispatch.medical) {
        const auto i=a.call.driver;
        atSite.set(i);
        for (const auto& b:dispatch.medical) if (i!=b.call.driver) {
            const auto& u=race.cars[i];
            const auto& v=race.cars[b.call.driver];
            if (std::abs(u.z-v.z)<3 && std::hypot(u.x-v.x,u.y-v.y)<16) {
                blocked[i]=true;
                blocked[b.call.driver]=true;
            }
        }
    }
    for (const auto& job:dispatch.recoveries) if (now<job.lift()+6) atSite.set(job.call.driver);
    blocked&=atSite;
    if (blocked.any() && !stopped()) change(race,live,Flag::red);
    if (stopped()) {
        if (blocked.any() || high>.25) change(race,live,Flag::red);
        else if (phase==Flag::red && now-since>=6) change(race,live,Flag::restart);
        else if (phase==Flag::restart && now-since>=4) {
            change(race,live,returning ? Flag::in : car ? Flag::safety : Flag::green);
            resolved|=incidents;
        }
        return;
    }
    if (escort() || (phase==Flag::green && !warning && now-since<5)) return;
    if (live.settings.safetyCar && track.hasResponders() &&
        std::ranges::none_of(race.cars,[](const Car& c){return c.finished;}) &&
        std::ranges::any_of(dispatch.medical,[&](const auto& job){
            return !resolved[job.call.driver] && now-job.call.started>=3;
        })) change(race,live,Flag::safety);
    else if (warning) change(race,live,std::ranges::find(warnings,Flag::doubleYellow)!=warnings.end() ?
                        Flag::doubleYellow : Flag::yellow);
    else if (phase==Flag::yellow || phase==Flag::doubleYellow) change(race,live,Flag::green);
    else change(race,live,Flag::racing);
}

void Director::advance(Race& race,Live& live)
{
    if (!stopped() && (escort() || returning)) {
        const double length=double(race.settings_.track->circuit->baseRoute().size());
        const double bay=race.settings_.track->circuit->originalSuzuka()?suzuka::pit::safetyBay:40.;
        const auto first=leader(race).value_or(race.order_.front());
        const auto lead=race.progress(first);
        if (!car) {
            const double gap=pos(bay-lead,length);
            if (gap>=120 && gap<=310) {
                car=bay;release=lead+gap;speed=0;returnAt=length;
            }
        }
        if (car) {
            if (phase==Flag::safety && *car>=returnAt-620) {
                if (std::ranges::find(warnings,Flag::doubleYellow)!=warnings.end()) returnAt+=length;
                else change(race,live,Flag::in);
            }
            auto v=std::min(22.,roadLimit(race,*car+6));
            if (returning && *car>returnAt-210) v=std::min(22.,std::sqrt(8*std::max(0.,returnAt+bay-*car)));
            speed+=std::clamp(v-speed,-6*tickSeconds,4*tickSeconds);
            *car+=speed*tickSeconds;
            if (phase==Flag::in && lead>=release-bay+returnAt) {
                resolved|=incidents;
                change(race,live,Flag::green);
            }
            if (returning && *car>=returnAt+bay) {
                speed=0;
                if (phase==Flag::in) *car=returnAt+bay;
                else {car.reset();release=0;returning=false;}
            }
        }
    }
    if (race.ticks()%4==0) plan(race);
}

void Director::plan(Race& race)
{
    if (queue.empty() && !restricted.any() && launch<0 && race.elapsed>=federationYellowUntil &&
        std::ranges::all_of(warnings,[](auto flag){return flag==Flag::racing;})) return;
    restricted.reset();
    const double now=race.elapsed,length=race.length();
    const double scale=length/double(race.settings_.track->circuit->baseRoute().size());
    const double ramp=brakeAt<0 ? 0 : std::max(0.,brakeSpeed-6*(now-brakeAt));
    if (launch>=0 && now-launch>7) launch=-1;
    std::array<double,26> limits{};
    limits.fill(infinity);
    std::array<std::size_t,26> indices{};
    std::size_t n=0;
    for (std::size_t i=0;i<race.cars.size();++i) {
        if (!active(race,i)) continue;
        indices[n++]=i;
        auto& limit=limits[i];
        const auto p=pos(race.progress(i),length);
        if (stopped()) limit=0;
        else if (escort()) limit=std::min(30.,roadLimit(race,p+3));
        else if (launch>=0) limit=std::min(8+6*(now-launch),roadLimit(race,p+3));
        if (now<federationYellowUntil) limit=std::min(limit,roadLimit(race,p+3)*.64);
        for (std::size_t k=0;k<posts.size();++k) if (warnings[k]!=Flag::racing) {
            const auto v=warnings[k]==Flag::doubleYellow ? 16. : 26.;
            const double start=posts[k]*scale,end=posts[(k+1)%posts.size()]*scale;
            const auto distance=pos(p-start,length)<pos(end-start,length) ? 0. : pos(start-p,length);
            if (distance<230) limit=std::min(limit,std::sqrt(v*v+16*distance));
        }
    }
    std::sort(indices.begin(),indices.begin()+n,[&](auto a,auto b){
        return pos(race.progress(a),length)>pos(race.progress(b),length);
    });
    const auto first=leader(race);
    for (std::size_t k=0;k<n;++k) {
        const auto i=indices[k],j=indices[(k+n-1)%n];
        auto target=limits[i];
        if (std::isfinite(target)) {
            restricted.set(i);
            const double p=race.progress(i),gap=pos(race.progress(j)-p,length),front=race.cars[j].speed;
            if (i!=first) {
                if (n>1 && front<34) target=std::min(target,follow(gap,front,6.25));
            } else if (car) {
                const double bay=race.settings_.track->circuit->originalSuzuka()?suzuka::pit::safetyBay:40.;
                const double behind=release+*car-bay-p;
                target=std::min(target,returning && *car>=returnAt-220 ? 22. : follow(behind,speed,17.));
            }
            target=std::max(ramp,target);
            if (race.gridDrivers_ && race.gridDrivers_->pilot(i).lane && gap<10)
                target=std::min(target,std::max(7.,front+.9*(gap-10)));
        }
        if (race.gridDrivers_) race.gridDrivers_->restrictSpeed(i,target);
        if (race.pack_) race.pack_->driver(i).limit=target;
    }
}

void Director::hold(std::span<std::size_t> sorted,std::span<const std::size_t> old,const Race& race) const
{
    if (queue.empty() && restricted.none()) return;
    const auto waiting=[&](std::size_t i){return active(race,i) && (!queue.empty() || restricted[i]);};
    auto j=old.begin();
    for (auto& i:sorted) if (waiting(i)) {
        j=std::find_if(j,old.end(),waiting);
        if (j==old.end()) throw std::logic_error("Lost a held car from live timing.");
        i=*j++;
    }
}
} // namespace df
