#include "adelaide_audience.hpp"
#include "assets.hpp"
#include "personnel_internal.hpp"
#include "gl.hpp"
#include "weather.hpp"

#include <map>

namespace df::adelaide {
using personnel::detail::ease;
namespace {
using namespace personnel::detail;
struct Flight {
    double x,y,yaw,tread,rise,seconds,turn;
    std::optional<double> z;
    int steps;
    double duration() const {return (steps+1)*seconds;}
};
struct Ticket {
    std::size_t seat;
    double period,depart,absence,arrival,exit,duration,sit,bearing,seatYaw,chair,ground,glance;
    std::array<double,4> basis;
    int lead;
    float scale;
    std::vector<double> ends;
    std::vector<Flight> flights;
};
struct Step {double distance,hip,ly,lz,ry,rz,swing;};
struct Cue {Vec origin;float c,s;AudienceInstance joints;};
struct Conversation {float seed=0,yaw=0,pitch=0;std::size_t partner=0;};

double cycleTime(double t,double period)
{
    return t-period*std::floor(t/period);
}
double smoothLimit(double height,double limit,double margin)
{
    const double overlap=std::max(0.,margin-std::abs(height-limit));
    return std::min(height,limit)-overlap*overlap/(4*margin);
}

Step steps(const Flight& f,double age,double size,bool leaving,int lead)
{
    const auto rise=leaving?-f.rise:f.rise;
    const double hip=.845*size,ankle=.09*size;
    if (age<=0) return {0,hip,0,ankle-hip,0,ankle-hip,0};
    if (age>=f.duration()) return {f.steps*f.tread,hip+f.steps*rise,0,ankle-hip,0,ankle-hip,0};
    const int support=std::min(int(age/f.seconds),f.steps);
    const double u=age/f.seconds-support,v=1-u;
    const double progress=support==0?u*u*u*(1-.5*u):
        support==f.steps?f.steps-v*v*v*(1-.5*v):support+u-.5;
    const double distance=progress*f.tread;
    const int start=std::max(0,support-1),end=std::min(f.steps,support+1);
    const bool ascending=rise>=0;
    const double phase=ascending?u:1-u;
    double fwd=rise?std::max(0.,(phase-.20)/.80):phase;
    fwd=fwd*fwd*fwd*(10+fwd*(-15+6*fwd));
    const double movingY=(start+(end-start)*(ascending?fwd:1-fwd))*f.tread-distance;
    const double plantedY=support*f.tread-distance;
    const double low=(ascending?start:end)*rise,high=(ascending?end:start)*rise;
    const double clearance=.045*size,apex=high+clearance,lift=end-start==1?.44:.60;
    const double movingZ=ankle+(phase<lift?std::lerp(low,apex,ease(phase,0,lift)):
        apex-clearance*ease(phase,lift,1));
    const double plantedZ=support*rise+ankle;
    const double reach=.775*size,margin=.018*size;
    auto height=smoothLimit(hip+progress*rise,plantedZ+std::sqrt(std::max(0.,reach*reach-plantedY*plantedY)),margin);
    height=smoothLimit(height,movingZ+std::sqrt(std::max(0.,reach*reach-movingY*movingY)),margin);
    const bool left=(support%2==0)==(lead>0);
    const double ly=left?movingY:plantedY,ry=left?plantedY:movingY;
    return {distance,height,ly,(left?movingZ:plantedZ)-height,ry,
            (left?plantedZ:movingZ)-height,std::clamp((ly-ry)/f.tread,-1.,1.)};
}

Cue journey(const Ticket& ticket,double duration,bool leaving,const Terrain& terrain)
{
    const double t=leaving?ticket.duration-duration:duration,size=ticket.scale;
    const auto index=std::min(ticket.ends.size()-1,std::size_t(std::ranges::upper_bound(ticket.ends,t)-ticket.ends.begin()));
    const auto& leg=ticket.flights[index];
    double age=t-(ticket.ends[index]-leg.duration());
    double body=.845*size,ly=0,ry=0,lz=-.755*size,rz=lz,swing=0,turning=0;
    double lean=0,pitch=0,stand=1,yaw=leg.yaw+pi*leaving,x=leg.x,y=leg.y;
    if (age<0 || t>=ticket.ends.back()) {
        double u;
        if (t>=ticket.ends.back()) {
            x-=leg.steps*leg.tread;
            age=t-ticket.ends.back();
            u=std::min(1.,age/leg.turn);
            turning=std::remainder(ticket.seatYaw-yaw,tau);
            yaw+=turning*ease(u,0,1);
            const auto sit=ease(age,leg.turn,leg.turn+ticket.sit);
            stand=1-sit;
            y=std::lerp(y,ticket.chair,sit);
            body=std::lerp(body,.435,sit);
            lean=-.41*std::sin(pi*sit);
            ly=ry=.35*sit;
            lz=rz=.09*size-body;
        } else {
            const auto& previous=ticket.flights[index-1];
            u=1+age/previous.turn;
            turning=std::remainder(leg.yaw-previous.yaw,tau);
            yaw-=turning*ease(u,1,0);
        }
        const auto lift=[&](double phase){const double foot=std::sin(tau*phase);return .058*size*foot*foot;};
        lz+=lift(std::min(.5,u));
        rz+=lift(std::max(.5,u));
        turning*=std::sin(pi*u);
    } else {
        const auto p=steps(leg,leaving?leg.duration()-age:age,size,leaving,ticket.lead);
        body=p.hip+(leaving?leg.steps*leg.rise:0);
        ly=p.ly;lz=p.lz;ry=p.ry;rz=p.rz;swing=p.swing;
        const auto dist=leaving?leg.steps*leg.tread-p.distance:p.distance;
        x-=std::sin(leg.yaw)*dist;
        y+=std::cos(leg.yaw)*dist;
        const auto walking=ease(age,0,leg.seconds)*ease(age,leg.duration(),leg.duration()-leg.seconds);
        lean=walking*(leg.rise && !leaving?-.14:-.043);
        pitch=walking*(leg.rise?-.33:-.065);
    }
    const auto [ox,oy,vx,vy]=ticket.basis;
    const double wx=ox+vy*x+vx*y,wy=oy-vx*x+vy*y;
    double ground=leg.z.value_or(terrain.sample(float(wx),float(wy)));
    if (!leg.z && index==2) ground=std::lerp(ground,ticket.ground,ease(y,leg.y,ticket.flights[3].y));
    const double gait=yaw+ticket.bearing;
    const auto gaze=(.29*turning+ticket.glance*stand*std::sin(.83*t))*(leaving?-1:1);
    const auto knee=[](double a,double b){
        const auto lift=std::sqrt(std::max(0.,.39*.39/std::max(1.e-8,a*a+b*b)-.25));
        return std::array{float(.5*a-lift*b),float(.5*b+lift*a)};
    };
    const auto a=knee(ly/size,lz/size),b=knee(ry/size,rz/size);
    Cue result{xyz(wx,wy,ground+body),float(std::cos(gait)),float(std::sin(gait)),{}};
    result.joints.watch={float(stand),float(lean),float(swing)};
    result.joints.reaction={a[0],a[1],float(pitch)};
    result.joints.pointing={b[0],b[1],float(gaze)};
    result.joints.exchange={float(ly/size),float(lz/size),float(ry/size),float(rz/size)};
    return result;
}

struct Moving {Vec position,forward;float speed,battle=0;unsigned index;};
struct Moment {Vec position;double time;bool crash;int pair;};
}

struct AudienceMotion::Data {
    std::vector<Ticket> tickets;
    std::vector<int> lookup;
    std::vector<Conversation> neighbours;
    std::vector<float> occupation;
    std::vector<Cue> walkers;
    std::vector<int> walking;
    std::vector<std::size_t> aisles;
    std::vector<Moving> cars;
    std::vector<Moment> moments;
    std::array<std::array<int,26>,26> leaders{};
    double time=-1,density=1;
    const Race* race=nullptr;

    void add(Vec origin,double when,bool crash,int pair) {
        if (std::ranges::any_of(moments,[&](const Moment& m){
            return m.crash==crash && m.pair==pair && (m.time==when ||
                (std::abs(m.time-when)<1.25 && norm(m.position-origin)<14));
        })) return;
        moments.push_back({origin,when,crash,pair});
    }
};

AudienceMotion::AudienceMotion():data(std::make_unique<Data>()) {}
AudienceMotion::~AudienceMotion()=default;

void AudienceMotion::load(const std::filesystem::path& file,std::span<const AudienceSeat> seats)
{
    if (!std::filesystem::exists(file)) return;
    const auto raw=read_json(file);
    if (raw["version"]!=Json(1) || raw["seats"].get<std::size_t>()!=seats.size())
        throw std::runtime_error("Grandstand routes belong to a different Adelaide pack.");
    data->lookup.assign(seats.size(),-1);
    data->neighbours.resize(seats.size());
    data->occupation.resize(seats.size());
    data->walking.assign(seats.size(),-1);
    for (const auto& row:raw["tickets"].as_array()) {
        const auto n=[&](std::string_view key){return row.at(key).as_number();};
        Ticket t{row["seat"].get<std::size_t>(),n("period"),n("departure"),n("absence"),n("arrival"),
            n("exit"),n("duration"),n("sit"),n("bearing"),n("seatYaw"),n("chair"),n("ground"),
            n("glance"),{},row["lead"].get<int>(),0,{},{}};
        for (int i=0;i<4;++i) t.basis[i]=row["basis"].at(i).as_number();
        for (const auto& time:row["ends"].as_array()) t.ends.push_back(time.as_number());
        for (const auto& f:row["flights"].as_array())
            t.flights.push_back({f["x"].as_number(),f["y"].as_number(),f["yaw"].as_number(),f["tread"].as_number(),
                f["rise"].as_number(),f["seconds"].as_number(),f["turn"].as_number(),
                f["z"].is_null()?std::nullopt:std::optional(f["z"].as_number()),f["count"].get<int>()});
        if (t.seat>=seats.size() || data->lookup[t.seat]!=-1 || seats[t.seat].look[1]!=-1 ||
            t.period<=0 || t.duration<=0 || t.ends.size()<4 || t.flights.size()!=t.ends.size() ||
            !std::ranges::is_sorted(t.ends) || std::ranges::any_of(t.flights,[](const auto& f) {
                return f.seconds<=0 || f.turn<=0 || f.tread<=0 || f.steps<1;
            })) throw std::runtime_error("Invalid Adelaide grandstand route.");
        t.scale=seats[t.seat].scale;
        data->lookup[t.seat]=int(data->tickets.size());
        data->tickets.push_back(std::move(t));
    }
    std::map<float,std::size_t> peers;
    for (const auto& row:raw["conversations"].as_array()) {
        const auto i=row.at(0).get<std::size_t>();
        auto& relation=data->neighbours.at(i);
        relation={float(row.at(1).as_number()),float(row.at(2).as_number()),float(row.at(3).as_number()),i};
        auto [it,inserted]=peers.try_emplace(relation.seed,i);
        if (!inserted) {relation.partner=it->second;data->neighbours[it->second].partner=i;}
    }
    // The authored seats keep their wardrobe and identity even in the aisle.
    for (std::size_t i=0;i<seats.size();++i) {
        const auto& seat=seats[i];
        const auto seed=data->neighbours[i].seed;
        data->occupation[i]=seat.look[1]>=0 || seat.look[1]==-2?0.f:
            float(cycle(std::abs(seed?seed:seat.stance[3])*931.327));
    }
}

void AudienceMotion::prepare(Frame frame,const Terrain& terrain)
{
    auto& d=*data;
    if (frame.elapsed<d.time || frame.simulation!=d.race) {d.moments.clear();d.leaders={};}
    d.time=frame.elapsed;
    d.race=frame.simulation;
    const auto* climate=d.race?d.race->environment():nullptr;
    const auto start=climate?climate->startHour():15;
    const auto rate=climate?climate->solarRate():1.;
    constexpr std::array hours{9.,13.,15.,17.,18.5},density{.61,.86,.98,.81,.54};
    const auto hi=std::clamp(std::ranges::upper_bound(hours,start)-hours.begin(),std::ptrdiff_t(1),std::ptrdiff_t(4));
    const double share=fraction((start-hours[hi-1])/(hours[hi]-hours[hi-1]));
    d.density=std::lerp(density[hi-1],density[hi],share);
    d.walkers.clear();
    d.aisles.clear();
    std::ranges::fill(d.walking,-1);
    if (d.race) {
        std::erase_if(d.moments,[&](const Moment& m){return d.time-m.time>=5;});
        if (const auto* live=d.race->live()) {
            for (auto it=live->events.rbegin();it!=live->events.rend() && d.time-it->tick*tickSeconds<5;++it) {
                const auto& e=*it;
                const auto when=e.tick*tickSeconds;
                if (when>d.time+tickSeconds || e.driver>=frame.cars.size()) continue;
                const auto location=xyz(e.location,e.elevation);
                if (e.kind==LiveEvent::Kind::impact && e.value>=6)
                    d.add(location,when,true,-1);
                else if (e.kind==LiveEvent::Kind::pass && e.other>=0) {
                    const int driver=int(e.driver);
                    const auto pair=std::minmax(driver,e.other);
                    d.add(location,when,false,pair.first*26+pair.second);
                }
            }
        }
    }
    d.cars.clear();
    for (std::size_t i=0;i<frame.cars.size();++i) {
        const auto& c=frame.cars[i];
        if (c.speed<1 || c.retired || (d.race && d.race->visiting(i))) continue;
        d.cars.push_back({xyz(c.x,c.y,c.z+.62),xyz(std::cos(c.heading),std::sin(c.heading)),float(c.speed),0,unsigned(i)});
    }
    auto current=decltype(d.leaders){};
    for (std::size_t i=0;i<d.cars.size();++i) for (std::size_t j=i+1;j<d.cars.size();++j) {
        auto& a=d.cars[i];auto& b=d.cars[j];
        const auto delta=a.position-b.position;
        if (delta.dot(delta)>625) continue;
        const auto speed=std::min(a.speed,b.speed);
        const auto battle=ease(std::abs(delta.dot(a.forward)),18,5)*ease(std::abs(cross(delta,a.forward).z),7,3.8)*
            ease(a.forward.dot(b.forward),.66,.95)*ease(std::abs(delta.z),3.5,1)*ease(speed,7,16);
        a.battle=std::max(a.battle,float(battle));b.battle=std::max(b.battle,float(battle));
        if (!d.race || speed<5) continue;
        const double gap=d.race->progress(a.index)-d.race->progress(b.index);
        if (std::abs(gap)>25) continue;
        const int previous=d.leaders[a.index][b.index];
        const int lead=std::abs(gap)<2.5?previous:gap>0?1:-1;
        if (previous && previous!=lead && !d.race->live())
            d.add((a.position+b.position)*.5f,d.time,false,int(a.index*26+b.index));
        current[a.index][b.index]=lead;
    }
    d.leaders=current;
    // The ticket clock schedules departures and returns. The gait clock is
    // measured in real seconds, even when the race accelerates the sun.
    for (const auto& ticket:d.tickets) {
        const auto id=ticket.seat;
        const auto offset=ticket.depart+ticket.absence;
        const double first=offset+std::ceil(((ticket.arrival-start)*3600/rate-offset)/ticket.period)*ticket.period;
        const double last=ticket.depart+std::floor(((ticket.exit-start)*3600/rate-ticket.depart)/ticket.period)*
            ticket.period+ticket.duration;
        const auto phase=cycleTime(d.time-ticket.depart,ticket.period);
        const bool leaving=phase<ticket.duration;
        if (d.time<first || d.time>=last) {d.walking[id]=-2;continue;}
        if (leaving || (phase>=ticket.absence && phase<ticket.absence+ticket.duration)) {
            d.walking[id]=int(d.walkers.size());
            d.aisles.push_back(id);
            d.walkers.push_back(journey(ticket,leaving?phase:phase-ticket.absence,leaving,terrain));
        } else if (phase<ticket.absence+ticket.duration) d.walking[id]=-2;
    }
}

std::span<const std::size_t> AudienceMotion::inAisles() const {return data->aisles;}

bool AudienceMotion::position(std::size_t id,const AudienceSeat& s,bool inAisle,AudienceInstance& out) const
{
    const auto& d=*data;
    if (d.lookup.empty()) {out={s};return true;}
    const auto walking=d.walking[id];
    if (walking==-2 || (walking>=0)!=inAisle) return false;
    if (inAisle) {
        const auto& pose=d.walkers[std::size_t(walking)];
        out=pose.joints;out.seat=s;
        out.seat.origin=pose.origin;
        out.seat.stance[0]=pose.c;out.seat.stance[1]=pose.s;
        out.seat.look[1]=-6;
        return true;
    }
    const auto ticket=d.lookup[id];
    if (ticket>=0) {
        const auto& t=d.tickets[std::size_t(ticket)];
        const auto phase=cycleTime(d.time-t.depart,t.period);
        out={s};
        out.seat.look[2]=float(ease(std::min(phase-t.absence-t.duration,t.period-phase),0,.58)-1);
        return true;
    }
    if (d.occupation[id]>=d.density) return false;
    out={s};
    return true;
}

void AudienceMotion::attention(std::size_t id,AudienceInstance& f) const
{
    const auto& d=*data;
    const auto& s=f.seat;
    if (s.look[1]==-6) return;
    const auto along=xyz(s.stance[0],s.stance[1]),forward=xyz(-along.y,along.x);
    const auto eye=s.origin+xyz(0,0,.68);
    const auto trait=cycle(s.stance[3]*3797.);
    auto aim=[&](Vec p,double amount) {
        const auto offset=p-eye;
        const double yaw=std::atan2(-offset.dot(along),offset.dot(forward));
        const auto pitch=std::atan2(offset.z,std::hypot(offset.x,offset.y));
        f.watch={float(std::clamp(yaw,-1.2,1.2)),float(pitch),float(amount)};
    };
    for (const auto& c:d.cars) {
        const auto delta=c.position-eye;
        const auto square=delta.dot(delta);
        if (square>10000 || square<.01) continue;
        const auto distance=std::sqrt(square);
        const auto seen=(1-ease(distance,22,100))*ease(delta.dot(forward)/distance,-.26,.28);
        if (seen>f.watch[2]) aim(c.position,seen);
        f.reaction[0]=std::max(f.reaction[0],float(c.battle*seen*(.51+.49*trait)));
    }
    for (const auto& event:d.moments) {
        const auto delta=event.position-eye;
        const auto square=delta.dot(delta);
        if (square>=11664 || square<.01) continue;
        const auto distance=std::sqrt(square);
        const auto local=(1-ease(distance,37,event.crash?108:88))*ease(delta.dot(forward)/distance,-.34,.17);
        const auto t=d.time-event.time-.07-distance*.003-.76*trait;
        const auto end=(event.crash?1.05:.72)+1.84*cycle(s.stance[3]*5323+event.time*.739);
        const auto reaction=local*ease(t,0,event.crash?.12:.26)*(1-ease(t,.54*end,end));
        const auto channel=event.crash?2:1;
        if (s.look[1]!=-2 || event.crash) f.reaction[channel]=std::max(f.reaction[channel],float(reaction));
        if (event.crash && reaction>0) aim(event.position,std::max<double>(f.watch[2],reaction));
    }
    if (d.neighbours.empty()) return;
    const auto& partner=d.neighbours[id];
    if (!partner.seed || d.walking[partner.partner]!=-1 || f.reaction[2]>.32) return;
    const double clock=cycleTime(d.time+std::abs(partner.seed)*19,5.4+4*trait);
    const auto glance=ease(clock,.2,.83)*(1-ease(clock,1.67,2.42))*(1-.65*f.watch[2]);
    const double speak=partner.yaw*std::sin(d.time*2.+partner.seed*3)>0;
    f.exchange={partner.yaw,partner.pitch,float(glance),float(glance*speak)};
    f.pointing={f.watch[0],f.watch[1],float((trait>.5?1:-1)*glance*f.reaction[0])};
}

void AudienceMotion::wake(const graphics::Program& scene) const
{
    std::array<float,104> positions{};
    std::array<float,52> velocities{};
    unsigned size=0;
    for (const auto& c:data->cars) {
        if (c.speed<8) continue;
        positions[4*size]=c.position.x;positions[4*size+1]=c.position.y;
        positions[4*size+2]=c.position.z;positions[4*size+3]=c.speed;
        velocities[2*size]=c.forward.x*c.speed;velocities[2*size+1]=c.forward.y*c.speed;
        ++size;
    }
    scene.set("wakeCount",int(size));
    if (size) {
        gl::Uniform4fv(scene.location("wakeCars"),GLsizei(size),positions.data());
        gl::Uniform2fv(scene.location("wakeVelocity"),GLsizei(size),velocities.data());
    }
}
} // namespace df::adelaide
