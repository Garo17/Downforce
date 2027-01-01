#include "mechanics.hpp"
#include "random_stream.hpp"
#include <algorithm>
#include <cmath>
#include <numeric>
#include <set>

namespace df {
namespace {
constexpr std::array<std::string_view,24> names{
    "Don Marsh","Pip Cooper","Enzo Serra","Trevor Neal","Nico Rosa","Alain Picot",
    "June Ellis","Marco Lent","Matteo Sala","Colin Wren","Gary Hunt","Kurt Hahn",
    "Ivo Roth","Rudy Pitt","Ivan Duval","David Craig","Ernie Ross","Tom Wilkes",
    "Henry Moore","Milo Evans","Roy Lambert","Hugo Bell","Ian Scott","Ben Martin"
};
int bound(int i) {return std::clamp(i,0,100);}
int nearest(double x) {return int(std::nearbyint(x));}
double precise(double x,double scale=1000) {return std::nearbyint(x*scale)/scale;}
void check(bool valid) {if (!valid) throw std::invalid_argument("Invalid pit crew record.");}
int indexOf(const auto& list,std::string_view name) {
    auto it=std::ranges::find(list,name);
    check(it!=list.end());return int(it-list.begin());
}
std::vector<int> tasks(bool tyres,bool added,bool repairs) {
    std::vector<int> r;
    if (repairs) r.push_back(0);
    if (tyres) r.insert(r.end(),{1,2,3});
    if (added) r.push_back(4);
    r.push_back(5);
    return r;
}
}
double serviceTime(bool tyres,double added) {return 1.5+5.5*tyres+.19*std::max(0.,added);}
double wheelTime(bool tyres,bool refuelling) {return tyres ? 7-.75*refuelling : 0;}
int Mechanic::ability(int role) const {
    return bound(nearest(.3*speed+.25*precision+.16*composure+.12*experience+.09*morale+.08*fitness
                         -.34*fatigue+(specialty==role ? 6 : -9)));
}
Json Mechanic::save() const {
    return Json::object({{"name",name},{"specialty",specialty},{"speed",speed},{"precision",precision},
        {"composure",composure},{"fitness",fitness},{"fatigue",fatigue},{"experience",experience},
        {"morale",morale},{"stops",stops},{"errors",errors}});
}
Mechanic Mechanic::load(const Json& v) {
    check(v.size()==11);
    auto n=[&](std::string_view key,int hi=100) {int x=v[key].get<int>();check(x>=0 && x<=hi);return x;};
    const auto name=v["name"].as_string();
    indexOf(names,name);
    const auto count=n("stops",100000);
    return {name,n("specialty",5),n("speed"),n("precision"),n("composure"),n("fitness"),n("fatigue"),
            n("experience"),n("morale"),count,n("errors",count)};
}
double StopReport::progress(double age) const {
    return std::clamp((age-std::clamp(age-trigger,0.,delay))/(service-delay),0.,1.);
}
Json StopReport::save() const {
    Json jobs=Json::array();
    for (auto role:roles) jobs.push_back(role);
    return Json::object({{"car",car},{"lap",lap},{"mode",serviceModes.at(mode)},{"start",start},{"wait",wait},
        {"base",base},{"service",service},{"risk",risk},{"roles",jobs},{"delay",delay},
        {"error",error<0 ? "" : serviceErrors.at(error)},{"mechanic",mechanic},{"trigger",trigger},
        {"revealed",revealed},{"done",done},{"skipped",skipped}});
}
StopReport StopReport::load(const Json& v,int team) {
    check(v.size()==(v.contains("skipped") ? 16 : 15));
    StopReport q;
    q.car=v["car"].get<int>();q.lap=v["lap"].get<int>();q.mode=indexOf(serviceModes,v["mode"].as_string());
    check(q.car>=0 && q.car<6 && q.car/2==team && q.lap>=0 && q.lap<=50);
    auto num=[&](std::string_view k){auto x=v[k].as_number();check(x>=0 && x<1e6);return x;};
    q.start=num("start");q.wait=num("wait");q.base=num("base");q.service=num("service");q.risk=num("risk");
    q.delay=num("delay");q.trigger=num("trigger");q.skipped=v.contains("skipped") ? num("skipped") : 0;
    check(q.risk>0 && q.risk<=.85 && q.base>=1.5 && q.service>q.delay && q.service-q.delay<q.base*2);
    q.revealed=v["revealed"].as_bool();q.done=v["done"].as_bool();
    for (auto& r:v["roles"].as_array()) q.roles.push_back(r.get<int>());
    auto has=[&](int role){return std::ranges::find(q.roles,role)!=q.roles.end();};
    check(q.roles==tasks(has(1),has(4),has(0)));
    if (!v["error"].as_string().empty()) q.error=indexOf(serviceErrors,v["error"].as_string());
    q.mechanic=v["mechanic"].as_string();
    if (q.error>=0) check(has(q.error) && indexOf(names,q.mechanic)/8==team && q.delay>0 && q.trigger<q.service-q.delay);
    else check(q.mechanic.empty() && !q.delay && !q.trigger && !q.revealed);
    if (q.skipped) check(q.skipped<q.service && q.revealed && (q.error==1 || q.error==2));
    return q;
}
Mechanics Mechanics::build(unsigned seed,int team) {
    check(team>=0 && team<3);
    RandomStream rng(seed^(7483+271*team));
    Mechanics out;
    auto pick=[&](int a,int b) {return a+int(rng.below(b-a+1));};
    for (int i=0;i<8;++i)
        out.members[i]={std::string(names[team*8+i]),i<6 ? i : 2*i-11,pick(50,90),pick(53,90),
                        pick(45,90),pick(55,92),0,pick(30,80),70};
    return out;
}
void Mechanics::change(int i,int j) {
    check(i!=j && history.empty());std::swap(members.at(i),members.at(j));
}
void Mechanics::train(Drill job) {
    check(!trained && history.empty() && unsigned(job)<3);
    trained=true;
    if (job==Drill::drill) cohesion=bound(cohesion+4);
    for (auto& m:members) {
        if (job==Drill::rest) {m.fatigue=bound(m.fatigue-30);m.morale=bound(m.morale+6);}
        else if (job==Drill::drill) {m.speed=bound(m.speed+3);m.fatigue=bound(m.fatigue+12);}
        else {m.precision=bound(m.precision+3);m.composure=bound(m.composure+2);m.fatigue=bound(m.fatigue+5);}
    }
}
void Mechanics::between(bool winter) {
    trained=false;mode=1;history.clear();
    for (int i=0;i<8;++i) {
        auto& m=members[i];
        m.fatigue=winter ? 0 : bound(m.fatigue-(i>=6 ? 18 : 6));
        if (winter) m.morale=bound(nearest((m.morale+70)*.5));
    }
}
StopReport* Mechanics::latest(int car) {
    for (auto it=history.rbegin();it!=history.rend();++it) if (it->car==car) return &*it;
    return nullptr;
}

ServiceQuote Mechanics::estimate(double base,std::span<const int> roles,bool wet,bool rushed) const {
    check(!roles.empty() && base>0);
    ServiceQuote q;
    int lowest=100,total=0;
    for (int k:roles) {
        auto& m=members.at(k);
        int skill=m.ability(k);
        lowest=std::min(lowest,skill);total+=skill;
        const double focus=.38*m.precision+.28*m.composure+.34*skill;
        q.weights.push_back(std::max(.02,1.03-focus/100+m.fatigue*.004));
    }
    const double mean=double(total)/double(roles.size());
    const double score=.60*mean+.23*lowest+.17*cohesion;
    const double factor=1+(68-score)*.004+.035*wet+.03*rushed;
    q.clean=precise(base*factor*std::array{1.12,1.,.89}.at(mode));
    auto risk=std::accumulate(q.weights.begin(),q.weights.end(),0.)*.043+(100-cohesion)*.00055;
    risk+=.043*wet+.075*rushed+std::min(.09,std::max(0.,base-8)*.003);
    q.risk=std::min(.85,risk*std::array{.35,1.,2.25}.at(mode));
    return q;
}
StopReport& Mechanics::book(unsigned seed,int car,int lap,double start,double wait,bool tyres,double added,int repairs,bool wet) {
    StopReport r;
    r.car=car;r.lap=lap;r.mode=mode;r.start=start;r.wait=wait;r.base=serviceTime(tyres,added)+repairs;
    r.roles=tasks(tyres,added>0,repairs>0);
    const bool rushed=wait>0 || (!history.empty() && start-history.back().start-history.back().service+history.back().skipped<12);
    const auto q=estimate(r.base,r.roles,wet,rushed);
    r.service=q.clean;r.risk=q.risk;
    RandomStream rng((std::uint64_t(seed)<<20)+((car/2)<<16)+(lap<<8)+history.size());
    if (rng.unit()<q.risk) {
        auto draw=rng.unit()*std::accumulate(q.weights.begin(),q.weights.end(),0.);
        std::size_t n=0;
        while (n+1<q.weights.size() && draw>=q.weights[n]) {draw-=q.weights[n];++n;}
        r.error=r.roles[n];r.mechanic=members[r.error].name;
        auto& chief=members[0];
        const double duration=std::array{4.2,3.4,3.4,2.6,3.8,1.9}[r.error]*rng.uniform(.8,1.25);
        r.delay=precise(duration*(1.47-(chief.composure+chief.experience)*.0035),100.);
        r.service=precise(q.clean+r.delay);
        const double w=wheelTime(tyres,added>0);
        const double onset=std::array{repairs*.62,repairs+w*.42,repairs+w*.71,repairs+w*.12,
            repairs+w+(r.base-repairs-w)*.46,r.base*.94}[r.error];
        r.trigger=q.clean*onset/r.base;
    }
    history.push_back(std::move(r));return history.back();
}
Jam Mechanics::wheelJam(unsigned seed,StopReport& r,double added,int repairs) const {
    Jam jam;
    if (r.error!=1 && r.error!=2) return jam;
    RandomStream rng((std::uint64_t(seed)<<20)+(r.car<<16)+(r.lap<<8)+0xA670);
    auto& m=members[r.error];
    jam.needsBackup=rng.unit()<std::min(.88,.76-.004*m.precision+.004*m.fatigue);
    const double clean=r.service-r.delay;
    r.delay=1.25+(jam.needsBackup ? 3.65 : 0.);
    r.service=precise(clean+r.delay);
    r.trigger=clean*(repairs+wheelTime(true,added>0)*.21)/r.base;
    jam.corner=(r.error-1)*2+int(rng.below(2));
    return jam;
}
int Mechanics::missedWheel(unsigned seed,const StopReport& r) const {
    if (r.error>=0 || std::ranges::find(r.roles,1)==r.roles.end()) return -1;
    RandomStream rng((std::uint64_t(seed)<<20)+(r.car<<16)+(r.lap<<8)+0x71005e);
    return rng.unit()<std::min(.055,.13*r.risk) ? int(rng.below(4)) : -1;
}
void Mechanics::complete(StopReport& r) {
    if (r.done) return;
    r.done=true;
    cohesion=bound(cohesion+(r.error>=0 ? -2 : 1));
    for (int k=0;k<6;++k) {
        if (k && std::ranges::find(r.roles,k)==r.roles.end()) continue;
        auto& m=members[k]; ++m.stops;
        m.experience=bound(m.experience+1);
        double exertion=9+std::min(10.,r.base*.35)+4*(r.wait>0)+std::array{-2,0,4}.at(r.mode);
        m.fatigue=bound(m.fatigue+nearest(exertion*(1.3-m.fitness/160.)));
        if (r.mechanic==m.name) {++m.errors;m.morale=bound(m.morale-9);}
        else m.morale=bound(m.morale+(r.error<0));
    }
}
Json Mechanics::save() const {
    Json list=Json::array(),reports=Json::array();
    for (auto& m:members) list.push_back(m.save());
    for (auto& r:history) reports.push_back(r.save());
    return Json::object({{"members",list},{"cohesion",cohesion},{"mode",serviceModes.at(mode)},
                         {"trained",trained},{"history",reports}});
}
Mechanics Mechanics::load(const Json& v,int team,bool live) {
    check(v.size()==5 && v["members"].size()==8 && v["history"].size()<=(live ? 100u : 0u));
    Mechanics out;
    out.cohesion=v["cohesion"].get<int>();out.mode=indexOf(serviceModes,v["mode"].as_string());
    out.trained=v["trained"].as_bool();check(out.cohesion==bound(out.cohesion));
    std::set<std::string> present;
    for (int i=0;i<8;++i) {
        auto& m=out.members[i]=Mechanic::load(v["members"].at(i));
        check(indexOf(names,m.name)/8==team && present.insert(m.name).second);
    }
    double free=0;
    for (auto& row:v["history"].as_array()) {
        auto r=StopReport::load(row,team);
        if (r.error>=0) check(r.mechanic==out.members[r.error].name && r.trigger>0 && r.delay<=10 && (r.revealed || !r.done));
        check(r.start+1e-6>=free);
        free=r.start+r.service-r.skipped;
        out.history.push_back(std::move(r));
    }
    return out;
}
} // namespace df
