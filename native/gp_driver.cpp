#include "gp_driver.hpp"
#include "circuit.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <numeric>

namespace df::drivers {
namespace {
constexpr double infinity=std::numeric_limits<double>::infinity();
// The championship fields six cars. The DF-89 exhibition can use the same
// route-aware controllers for a full starting grid.
constexpr int gridCapacity=26;
constexpr unsigned recoveryTicks=211;
double unit(double x) { return std::clamp(x,0.,1.); }
int rounded(double x) { return int(std::nearbyint(x)); }
double angle(const Station& p) { return std::atan2(p.dy,p.dx); }

void vary(Driver& p,Input& in,unsigned tick)
{
    if (!p.seed) return;
    std::array row{in.gas,in.brake,in.steer};
    p.noise[1].apply(tick,*p.seed,Channel::controls,row);
    in.gas=unit(row[0]); in.brake=unit(row[1]); in.steer=std::clamp(row[2],-1.,1.);
}

} // namespace

Plan::Plan(const std::vector<Node>& nodes,const TrackProbe* terrain)
    : Plan(nodes,terrain,{48,8.6,5.5}) {}

Plan::Plan(const std::vector<Node>& nodes,const TrackProbe* terrain,Pace pace)
    : road(nodes,terrain),limits(nodes.size()),space(nodes.size()),key(terrain ? terrain->key : "")
{
    if (!(pace.topSpeed>0 && pace.cornering>0 && pace.braking>0))
        throw std::invalid_argument("Driver speed and acceleration limits must be positive.");
    const auto n=int(nodes.size());
    const bool japanClub=terrain && terrain->circuit && terrain->circuit->originalSuzuka()
                         && pace.topSpeed<=48.;
    std::vector<double> gradient(n);
    for (int i=0;i<n;++i) {
        const auto& a=road.points[i];
        const auto& b=road.points[wrap(i+1)];
        const auto turn=angle(road.points[wrap(i+7)])-angle(road.points[wrap(i-7)]);
        const auto curvature=std::abs(std::atan2(std::sin(turn),std::cos(turn)))/14.;
        double grip=1;
        const bool probing=terrain && terrain->contact;
        if (probing) grip=std::min(grip,terrain->contact(a.x,a.y,nodes[i].z).surfaceGrip);
        if (!(grip>0)) throw std::invalid_argument("Road grip must be positive.");
        // Preserve room to run two abreast through hairpins and chicanes.
        const auto narrow=pace.packed ? unit((curvature-.013)*80.) : 0.;
        auto lateral=std::lerp(pace.cornering,8.6,narrow);
        if (japanClub) {
            // The six-car field brakes for Spoon while still loaded in
            // 200R. Keep a reserve for the uphill bend on worn tyres.
            // The DF-89 packs have their own braking and downforce plans.
            const double reserve=unit(std::min((i-3140)/85.,(3490-i)/85.));
            lateral=std::lerp(lateral,5.35,reserve);
        }
        limits[i]=lateral*grip/std::max(curvature,lateral/(pace.topSpeed*pace.topSpeed));
        gradient[i]=2*std::lerp(pace.braking,5.5,narrow)*std::hypot(a.x-b.x,a.y-b.y)*grip;
        for (int side:{-1,1}) {
            auto& room=space[i][side>0];
            room=3.6;
            for (int j=1;j<=10;++j) {
                const double d=j*.5;
                const bool paved=probing
                    ? terrain->contact(a.x-a.dy*d*side,a.y+a.dx*d*side,nodes[i].z).surface==DrivingSurface::road
                    : d<(side>0 ? a.right : a.left);
                if (!paved) { room=std::max(0.,d-1.6); break; }
            }
        }
    }
    for (int pass=0;pass<2;++pass)
        for (int i=n-1;i>=0;--i) limits[i]=std::min(limits[i],limits[wrap(i+1)]+gradient[i]);
    for (auto& speed:limits) speed=std::sqrt(speed);
}

Pack::Pack(const std::vector<Node>& nodes,const DriverModel& model,const RaceSettings& settings)
    : terrain_(settings.track),settings_(settings.pack),variation_(settings.variationSeed),driverRng_(settings.driverRng),
      weights_(model ? model->controls : nullptr)
{
    if (!settings_ || (!weights_ && !settings_->feedback) || settings_->assignments.empty() || settings_->assignments.size()>gridCapacity)
        throw std::invalid_argument("GP1 needs an assignment for each car and the shared driving network.");
    if (settings_->feedback && (settings_->practice || std::ranges::any_of(settings_->assignments,
            [](const Assignment& a){return a.learning.has_value();})))
        throw std::invalid_argument("Demonstration feedback cannot update live driver learning.");
    plan_=settings_->plan ? settings_->plan : std::make_shared<Plan>(nodes,terrain_.get());
    if (plan_->road.points.size()!=nodes.size() || (terrain_ && plan_->key!=terrain_->key)
        || (settings_->practice && settings_->practice->circuit!=plan_->key
          && !(terrain_ && terrain_->circuit && terrain_->circuit->matchesLearningKey(settings_->practice->circuit))))
        throw std::invalid_argument("Driver practice belongs to a different circuit.");
    if (settings_->duel && settings_->assignments.size()!=2)
        throw std::invalid_argument("Duel requires two cars.");
    if (!settings_->rolling.empty() && settings_->rolling.size()!=settings_->assignments.size())
        throw std::invalid_argument("Each car needs a rolling start.");
    for (auto& a:settings_->assignments)
        if (a.style<0 || a.style>2 || !(a.pace>0 && a.pace<=3))
            throw std::invalid_argument("Invalid driver pace or launch style.");
}

void Pack::reset(std::span<const Car> cars)
{
    if (cars.size()!=settings_->assignments.size()) throw std::invalid_argument("Driver list length mismatch.");
    pilots_.assign(cars.size(),{});
    for (std::size_t i=0;i<cars.size();++i) {
        auto& p=pilots_[i];
        p.team=settings_->assignments[i];
        p.practice=settings_->practice && !(settings_->practiceRival && i);
        p.pace=p.team.pace;
        if (p.team.learning) p.team.learning->newSession();
        if (variation_) {
            const auto seed=std::uint64_t(*variation_)*32u+i;
            p.seed=driverRng_==DriverRng::legacy ? unsigned(seed) : seed;
            for (auto& row:p.noise) row.rng=driverRng_;
        }
        recover(i,cars[i]);
    }
}

void Pack::locate(Driver& p,const Car& car) const
{
    const auto& road=plan_->road;
    p.index=road.nearest(car.x,car.y,p.index);
    const auto& q=road.points[p.index];
    const double u=car.x-q.x, v=car.y-q.y;
    p.position=p.index+u*q.dx+v*q.dy;
    p.offset=v*q.dx-u*q.dy;
    p.along=p.vx*q.dx+p.vy*q.dy;
}

void Pack::recover(std::size_t i,const Car& car)
{
    auto& p=pilots_.at(i);
    p.index=-1; p.vx=p.vy=p.yaw=p.speed=0;
    locate(p,car);
    p.side=settings_->duel ? 0 : p.offset>0 ? 1 : -1;
    p.lane=settings_->duel ? 0 : p.offset;
    p.cooldown=0; p.risk=p.target=0; p.ceiling=infinity;
    p.stalled=p.reversing=p.ticks=0;
    p.command=p.control={};
}

void Pack::capture(std::size_t i,const Car& car,double vx,double vy,double yaw,double progress,bool active)
{
    auto& p=pilots_[i];
    p.vx=vx; p.vy=vy; p.yaw=yaw;
    p.speed=vx*std::cos(car.heading)+vy*std::sin(car.heading);
    p.progress=progress; p.place=car.position; p.active=active;
}

int Pack::style(Driver& p,const Vision& input,bool traffic) const
{
    int preferred=0;
    if (p.practice) preferred=settings_->practice->action(p.index,int(plan_->limits.size()),traffic);
    if (!p.team.learning) return preferred;
    std::optional<Features> features;
    if (p.team.learning->needsDecision(traffic)) features=drivingFeatures(weights_->teacher.steer,input);
    return p.team.learning->select(traffic,preferred,features);
}

Input Pack::predict(const Vision& input) const
{
    if (settings_->feedback) return settings_->feedback(input);
    const auto raw=weights_->teacher.steer.evaluate(floats(input));
    return {unit(raw[1]*.6),unit(raw[2]*.5),std::clamp(double(raw[0]),-1.,1.),0,false};
}

bool Pack::wantsPass(Driver& p,const Car& car,const Driver& rival,double gap,int mode) const
{
    if (!p.team.learning && !p.practice) return true;
    const double v=std::max(0.,p.along);
    const auto& a=plan_->road.points[p.index];
    const auto& b=plan_->road.points[plan_->wrap(p.index+std::max(11,rounded(.7*v)))];
    const double free=plan_->limits[plan_->wrap(p.index+6)]*p.pace;
    const double closing=std::max(0.,v-rival.along);
    const double margin=gap-closing-8-.1*v;
    const double follow=std::min(free,rival.along+.65*margin);
    const double risk=unit((closing*.8+closing*closing/14-margin)/5);
    if (follow==free && !risk) return false;
    Vision held{2*(a.dx*b.dy-a.dy*b.dx),std::clamp(v/25-1,-1.,1.2),std::clamp((follow-v)/10,-1.,1.),
                double(std::min(car.gear,3)-2),std::min(1.6,std::abs(p.yaw*v/9.81)),risk};
    auto clear=held;
    clear[2]=std::clamp((free-v)/10,-1.,1.); clear[5]=0;
    const int arm=style(p,held,true);
    const auto stay=predict(adapt(held,arm)),pass=predict(adapt(clear,arm));
    const double threshold=std::array{.08,.04,.02}[mode]*std::array{1.,1.5,.75}[arm];
    return pass.gas-stay.gas+stay.brake-pass.brake>threshold;
}

void Pack::tactics(std::size_t i,const Car& car,int mode)
{
    auto& p=pilots_[i];
    const auto n=double(plan_->limits.size());
    using Neighbour=std::pair<double,std::size_t>;
    std::array<Neighbour,gridCapacity-1> near;
    unsigned count=0;
    double distance=infinity;
    bool blocked=false,leader=false,threat=false;
    for (std::size_t j=0;j<pilots_.size();++j) {
        const auto& other=pilots_[j];
        if (!other.active || j==i) continue;
        const double gap=std::remainder(other.position-p.position,n);
        if (gap<=-36 || gap>=52) continue;
        near[count++]={gap,j};
        distance=std::min(distance,std::abs(gap));
        blocked|=-12-std::max(0.,other.along-p.along)<gap && gap<12
                    && (other.side!=p.side || other.offset*p.side<-.5);
        leader|=gap>0 && gap<15 && other.side==p.side;
        threat|=gap>-28 && gap<-9;
    }
    p.ceiling=infinity;
    p.target=p.risk=0;
    p.cooldown=std::max(0,p.cooldown-1);
    if (!count) return;
    const auto traffic=std::span(near).first(count);
    const auto tactic=p.team.tactic;
    if (!blocked && !p.cooldown && (p.along<28 || p.control.brake<.04) && plan_->room(p.index,-p.side)>1.25) {
        bool pullOut=false;
        if (tactic==Tactic::yield) {
            for (auto [gap,j]:traffic) pullOut|=j==(i^1) && gap<0 && pilots_[j].side==p.side;
        } else if ((tactic==Tactic::defend || (mode==2 && tactic==Tactic::race && !leader)) && threat) {
            const auto& a=plan_->road.points[p.index];
            const auto& b=plan_->road.points[plan_->wrap(p.index+35)];
            pullOut=(a.dx*b.dy-a.dy*b.dx)*p.side<-.12;
        } else {
            for (auto [gap,j]:traffic) {
                const auto& rival=pilots_[j];
                if (gap>5 && gap<27 && rival.side==p.side && !(tactic==Tactic::hold && j==(i^1))
                    && (p.pace>rival.pace+std::array{.023,.003,0.}[mode]
                        || p.along>rival.along+std::array{2.,1.5,.9}[mode])
                    && wantsPass(p,car,rival,gap,mode)) {
                    pullOut=true;
                    break;
                }
            }
        }
        if (pullOut) { p.side*=-1; p.cooldown=90; }
    }
    p.target=p.side*std::min(1.85,plan_->room(p.index,p.side))*unit((35-distance)/12);
    for (auto [gap,j]:traffic) {
        if (gap<=0) continue;
        const auto& rival=pilots_[j];
        if (!(tactic==Tactic::hold && j==(i^1)) && p.side!=rival.side && std::abs(p.offset-rival.offset)>2.55)
            continue;
        const double closing=std::max(0.,p.along-rival.along);
        const double following=std::array{9.,8.,7.5}[mode]+.10*std::max(0.,p.along);
        p.ceiling=std::min(p.ceiling,rival.along+.80*(gap-following)-.30*closing);
        p.risk=std::max(p.risk,unit((6.+closing*.80+closing*closing/14-gap)/5));
    }
}

void Pack::duel(std::size_t i,std::span<const Car> cars)
{
    auto& p=pilots_[i];
    auto& other=pilots_[1-i];
    const auto& car=cars[i];
    const auto& rival=cars[1-i];
    const auto& road=plan_->road;
    const auto& a=road.points[p.index];
    const auto& b=road.points[plan_->wrap(p.index+1)];
    const double ox=car.x-a.x,oy=car.y-a.y,dx=b.x-a.x,dy=b.y-a.y;
    const double t=p.index+(dx*ox+dy*oy)/std::max(.01,dx*dx+dy*dy);
    const int j=plan_->wrap(int(std::floor(t+std::max(11.,.7*p.speed))));
    const double u=rival.x-car.x,v=rival.y-car.y;
    const double along=u*a.dx+v*a.dy,across=v*a.dx-u*a.dy;
    const double closing=(p.vx-other.vx)*a.dx+(p.vy-other.vy)*a.dy;
    const double reach=std::clamp(17+1.65*closing,14.,48.);
    p.target=p.risk=0;
    if (!other.active || std::abs(car.z-rival.z)>1.2 || along<=-8 || along>=reach || std::abs(across)>10) {
        p.side=0;
        return;
    }
    const auto offset=(rival.y-a.y)*a.dx-(rival.x-a.x)*a.dy;
    if (!p.side) {
        p.side=((along<9 && std::abs(across)>1.5) ? across : offset)>0 ? -1 : 1;
        if (plan_->room(j,p.side)-p.side*offset<2.4 && along>9) p.side*=-1;
    }
    const double room=std::min(plan_->room(p.index,p.side),plan_->room(j,p.side));
    p.target=p.side*std::min(room,std::max(0.,3.5+p.side*offset))*unit((reach-along)/7);
    if (along>1)
        p.risk=unit((2.65-std::abs(across))/.95)*unit((std::max(0.,closing)*1.15+6.6-along)/6);
}

void Pack::chooseLine(Driver& p,const LineSurface& line) const
{
    const int j=plan_->wrap(p.index+std::max(11,rounded(.7*p.along)));
    const auto& a=plan_->road.points[j];
    auto score=[&](double offset) {
        double value=0;
        for (double d:{offset-.72,offset+.72}) {
            const auto x=a.x-a.dy*d,y=a.y+a.dx*d;
            value+=line.grip(x,y);
            if (line.water) value-=.18*line.water(x,y);
        }
        return value*.5;
    };
    const auto base=score(p.target);
    p.pace*=1+.4*(base-1-.065*p.pickup+(line.water ? .18*line.water(a.x,a.y) : 0));
    if (p.target || p.risk || p.along<7) return;
    auto best=base+.007;
    for (int side:{p.side,-p.side}) {
        const auto offset=side*(line.wet ? 1.9 : 1.25);
        const auto value=score(offset);
        if (value>best && std::min(plan_->room(j,side),plan_->room(p.index,side))>=std::abs(offset)) {
            best=value;
            p.target=offset;
        }
    }
}

bool Pack::offroad(const Car& car) const
{
    return terrain_ && terrain_->contact
        && terrain_->contact(car.x,car.y,car.z).surface!=DrivingSurface::road;
}

Vision Pack::observe(Driver& p,const Car& car,const Vehicle& vehicle) const
{
    const auto& road=plan_->road;
    p.index=road.nearest(car.x,car.y,p.index);
    const auto& a=road.points[p.index];
    const auto& b=road.points[plan_->wrap(p.index+1)];
    const double dx=b.x-a.x,dy=b.y-a.y;
    const double t=p.index+(dx*(car.x-a.x)+dy*(car.y-a.y))/std::max(.01,dx*dx+dy*dy);
    const double v=std::max(0.,p.speed),look=t+std::max(11.,.7*v),f=look-std::floor(look);
    const int j=plan_->wrap(int(std::floor(look)));
    const double rate=settings_->duel ? .28 : std::clamp(.15-.002*p.speed,.065,.14);
    p.lane+=std::clamp(p.target-p.lane,-rate,rate);
    const auto& c=road.points[j];
    const auto& d=road.points[plan_->wrap(j+1)];
    const double aim=std::atan2(c.y+f*(d.y-c.y)+p.lane*c.dx-car.y,c.x+f*(d.x-c.x)-p.lane*c.dy-car.x);
    const double course=v>5 ? std::atan2(p.vy,p.vx) : car.heading;
    const double error=std::remainder(aim-course,2*std::numbers::pi);
    const int k=int(std::floor(t+6));
    const double blend=t+6-k;
    double target=((1-blend)*plan_->limits[plan_->wrap(k)]+blend*plan_->limits[plan_->wrap(k+1)])*p.pace;
    if (vehicle.setup.wing.stage)
        target=vehicle.setup.wing.cornerSpeed(target,vehicle.mass(),48*p.pace);
    if (vehicle.setup.floor.active) {
        const double lateral=p.vy*std::cos(car.heading)-p.vx*std::sin(car.heading);
        double bump=0;
        if (terrain_ && terrain_->contact) {
            const double x=.72*std::sin(car.heading),y=.72*std::cos(car.heading);
            for (double side:{-1.,1.}) bump=std::max(bump,std::abs(
                terrain_->contact(car.x-x*side,car.y+y*side,car.z).bump));
        }
        const auto load=vehicle.sampleFloor(target,lateral,bump).load;
        target=std::min(48*p.pace,target*std::sqrt(1+load/(vehicle.mass()*9.81)));
    }
    if (std::abs(error)>.55 || offroad(car)) target=std::min(target,8.);
    double delta=std::clamp((target-v)/10,-1.,1.);
    const auto& brakes=vehicle.wheels.state;
    const auto& pressure=vehicle.engine.state.hydraulics.brakeFactor;
    const double margin=1-std::min(pressure[0],pressure[1]);
    if (vehicle.wheels.setup.brakes.mode==BrakeMode::assembly
        && (brakes.brakeMargin>.02 || brakes.brakeCoast || margin>.02)) {
        const double extra=v*(.65*brakes.brakeMargin+.18*brakes.brakeCoast+margin);
        const double ahead=plan_->limits[plan_->wrap(p.index+6+rounded(extra))]*p.pace;
        delta=std::min(delta,std::max(-1.,(ahead-p.speed)/10));
    }
    delta=std::min(delta,std::max(-1.,(std::min(p.ceiling,p.limit)-p.speed)/10));
    return {2*std::sin(std::clamp(error,-1.45,1.45)),std::clamp(v/25-1,-1.,1.2),delta,
            double(std::min(car.gear,3)-2),std::min(1.6,std::abs(p.yaw*v/9.81)),p.risk};
}

int Pack::shiftForSpeed(const Vehicle& vehicle,double speed)
{
    const auto& engine=vehicle.engine;
    const auto& state=engine.state;
    const auto& clutch=state.clutch;
    if (clutch.retry || clutch.stalled || clutch.failure!=PowertrainFault::none) return 0;
    const int gear=state.gear;
    if (gear<1) return 1;
    if (state.shift>0) return 0;
    const int high=gear+1+(gear+1==clutch.lost),low=gear-1-(gear-1==clutch.lost);
    const int mode=engine.setup().gearbox ? engine.setup().gearbox->mode : 1;
    const double ceiling=state.oil.protectedMode ? .75 : engine.setup().oilSave ? .85 : 1.;
    if (high<=engine.gearCount()) {
        double target=gear==1 ? 25.4/29 : gear==2 ? 36.2/41 : .95;
        target+=std::array{-.055,0.,.025}[mode];
        target=std::min(.975,target+std::max(0.,.69-engine.gearSpeed(gear)/engine.gearSpeed(high))*.5);
        if (speed>engine.gearSpeed(gear)*target*ceiling) return 1;
    }
    const double down=(low==1 ? 20./29 : 31.5/41)+std::array{-.075,0.,.035}[mode];
    return low>0 && speed<engine.gearSpeed(low)*down*ceiling ? -1 : 0;
}

void Pack::drive(Driver& p,const Car& car,const Vehicle& vehicle)
{
    auto& in=p.control;
    in.shift=0;
    in.automatic=false;
    // A red flag calls for a positive brake hold, even on a slope. The
    // driving network would otherwise creep at idle, then try to reverse
    // out of a perceived stall and prevent race control from restarting.
    if (p.limit<=.01 && std::abs(p.speed)<3.) {
        p.stalled=p.reversing=0;
        p.command={};
        in.gas=0;in.brake=1;in.steer*=.9;
        in.shift=car.gear==1?0:car.gear>1?-1:1;
        p.ticks=0;
        return;
    }
    if (p.reversing) {
        --p.reversing;
        if (p.reversing>70) {
            in={.5,0.,-p.command.steer,car.gear>-1 ? -1 : 0,false};
        } else {
            in={0.,.5,0.,car.gear<1 && p.speed>-1 ? 1 : 0,false};
            p.ticks=0;
        }
        vary(p,in,recoveryTicks-p.reversing);
        return;
    }
    p.stalled=std::abs(p.speed)<.85 ? p.stalled+1 : 0;
    if (p.stalled>240) {
        p.stalled=0;
        p.reversing=recoveryTicks;
        ++p.recoveries;
    }
    if (p.ticks%4==0) {
        in.shift=shiftForSpeed(vehicle,p.speed);
        auto x=observe(p,car,vehicle);
        if (p.seed) p.noise[0].apply(p.ticks,*p.seed,Channel::wheel,x,{3});
        if (p.team.learning || p.practice) {
            const bool traffic=x[5]>.02 || p.ceiling<infinity || p.cooldown>0 || (settings_->duel && p.side);
            x=adapt(x,style(p,x,traffic));
        }
        p.observation=x;
        p.command=predict(x);
        vary(p,p.command,p.ticks);
        ++p.decisions;
    }
    ++p.ticks;
    in.gas+=.085*(p.command.gas-in.gas);
    in.brake+=.10*(p.command.brake-in.brake);
    in.steer+=.09*(p.command.steer-in.steer);
    const auto coast=vehicle.wheels.state.brakeCoast;
    if (coast && p.speed>12 && !p.reversing
        && plan_->limits[plan_->wrap(p.index+6+rounded(p.speed*.65))]*p.pace<p.speed)
        in.gas*=1-.65*coast;
}

unsigned Pack::decide(unsigned tick,std::span<const Car> cars,std::span<const Vehicle> vehicles,
                      bool human,const LineSurface* line,std::size_t seat)
{
    for (std::size_t i=0;i<pilots_.size();++i) {
        auto& p=pilots_[i];
        p.pace=p.team.pace*(settings_->paceIncludesTyres ? 1. : vehicles[i].stintPace());
        p.pickup=*std::max_element(cars[i].pickup.begin(),cars[i].pickup.end());
    }
    if (tick%4==0) {
        for (std::size_t i=0;i<pilots_.size();++i)
            if (pilots_[i].active) locate(pilots_[i],cars[i]);
        for (std::size_t i=0;i<pilots_.size();++i) {
            auto& p=pilots_[i];
            if (!p.active) continue;
            if (i==seat && human) {
                p.side=p.offset>0 ? 1 : -1;
                continue;
            }
            if (settings_->duel) duel(i,cars);
            else {
                const int mode=settings_->launch && tick<1440 ? vehicles[i].engine.setup().launch.style : p.team.style;
                tactics(i,cars[i],mode);
                if (line) chooseLine(p,*line);
            }
        }
    }
    unsigned count=0;
    for (std::size_t i=0;i<pilots_.size();++i) {
        auto& p=pilots_[i];
        if (!p.active || (i==seat && human)) continue;
        const auto before=p.decisions;
        drive(p,cars[i],vehicles[i]);
        count+=p.decisions-before;
    }
    return count;
}

void Pack::record(std::size_t i,const Car& car,double vx,double vy,bool contact,int gain)
{
    auto& p=pilots_[i];
    if (!p.team.learning || !p.active) return;
    const auto& a=plan_->road.points[p.index];
    p.team.learning->record((a.dx*vx+a.dy*vy)*tickSeconds,contact,offroad(car),p.reversing==recoveryTicks,gain);
}

std::vector<Slot> startingGrid(const std::vector<Node>& nodes,const TrackProbe* terrain,int count,double length,
                               bool duel)
{
    const int n=int(nodes.size());
    if (count<1 || count>gridCapacity || n<18 || length<12) throw std::invalid_argument("Cannot place GP1 grid.");
    const auto point=[&](int j) {
        const int i=(n+j%n)%n;
        if (terrain && !terrain->route.empty())
            return CircuitPoint{terrain->route[i][0],terrain->route[i][1]};
        return CircuitPoint{nodes[i].x,nodes[i].y};
    };
    const auto circuit=terrain ? terrain->circuit.get() : nullptr;
    const double step=length/n;
    std::vector<Slot> placed;
    auto trySlot=[&](int behind,double offset,bool spawn=false) {
        const auto index=(n-behind)%n;
        auto center=point(index);
        auto axis=point(index+2)-point(index-2);
        if (spawn && circuit && circuit->spawn) {
            center=circuit->spawn->center;
            axis={std::cos(circuit->spawn->heading),std::sin(circuit->spawn->heading)};
        }
        if (axis.dot(axis)<1e-8) return false;
        axis=axis*(1/axis.length());
        const auto side=axis.right();
        center=center+side*offset;
        if (circuit && !circuit->gates.empty()) {
            const auto& gate=circuit->gates.front();
            if (axis.dot(gate.forward)<=0 || (center+axis*2.4-gate.center).dot(gate.forward)
                +.88*std::abs(side.dot(gate.forward))>=0) return false;
        }
        if (terrain && terrain->contact) {
            for (double x:{-1.03,0.,1.42}) for (double y:{-.72,.72}) {
                const auto c=center+axis*x+side*y;
                if (terrain->contact(c.x,c.y,nodes[index].z).surface!=DrivingSurface::road) return false;
            }
            for (int x=-4;x<=5;++x) for (double y:{-.88,0.,.88}) {
                const auto c=center+axis*(.35+x*2.05/(x<0 ? 4 : 5))+side*y;
                if (terrain->contact(c.x,c.y,nodes[index].z).surface==DrivingSurface::barrier) return false;
            }
        } else if (offset+.88>nodes[index].right || offset-.88<-nodes[index].left) return false;
        for (const auto& prior:placed) {
            const CircuitPoint front{std::cos(prior.heading),std::sin(prior.heading)};
            const CircuitPoint delta=center-CircuitPoint{prior.x,prior.y}+(axis-front)*.35;
            bool clear=false;
            for (auto u:{axis,side,front,front.right()}) {
                const double overlap=2.05*(std::abs(u.dot(axis))+std::abs(u.dot(front)))
                    +.88*(std::abs(u.dot(side))+std::abs(u.dot(front.right())))-std::abs(delta.dot(u));
                if (overlap<=0) {clear=true; break;}
            }
            if (!clear) return false;
        }
        placed.push_back({index,offset,center.x,center.y,std::atan2(axis.y,axis.x)});
        return true;
    };
    if (count==1 && trySlot(rounded(4/step),0,true)) return placed;
    if (duel) {
        for (double width:{1.7,1.4,1.12}) {
            placed.clear();
            if (trySlot(rounded(4/step),-width,true) && trySlot(rounded(4/step),width,true)) return placed;
        }
        placed.clear();
        for (int j=rounded(3/step);j<std::min(n/3,rounded(21/step));++j) {
            if (!placed.empty() && (point(-j)-CircuitPoint{placed[0].x,placed[0].y}).length()<6) continue;
            for (double correction:{0.,.25,-.25}) if (trySlot(j,correction)) break;
            if (int(placed.size())==count) return placed;
        }
    } else {
        for (auto [width,pitch]:std::array<std::pair<double,int>,4>{{{1.85,10},{1.45,9},{1.15,8},{0.,6}}}) {
            placed.clear();
            for (int place=0;place<count;++place) {
                const int behind=count>6 && width && circuit && circuit->originalSuzuka()?place*8:
                    width ? place/2*pitch+place%2*3 : place*pitch;
                const int j=rounded((4+behind)/step);
                if (j>=n/2) break;
                for (double correction:{0.,.25,-.25})
                    if (trySlot(j,(place%2 ? width : -width)+correction)) break;
                if (int(placed.size())!=place+1) break;
            }
            if (int(placed.size())==count) return placed;
        }
    }
    throw std::invalid_argument("No room for the field. Move the start to a wider or straighter section.");
}

std::optional<RoutePolicy> learnRoute(const std::vector<Node>& nodes,DriverModel model,
                                      std::shared_ptr<const TrackProbe> track,std::stop_token cancel)
{
    if (cancel.stop_requested()) return {};
    const auto plan=std::make_shared<Plan>(nodes,track.get());
    const int n=int(nodes.size());
    RoutePolicy result{plan->key};
    auto probe=[&](int j,int arm,bool traffic) {
        auto pack=std::make_shared<PackSettings>();
        pack->plan=plan;
        pack->launch=false;
        pack->assignments.push_back({1.});
        pack->rolling.push_back({j,.86});
        RoutePolicy test{plan->key};
        test.clear.fill(arm); test.traffic.fill(arm);
        pack->practice=test;
        pack->practiceRival=true;
        if (traffic) {
            pack->assignments.push_back({.63});
            pack->rolling.push_back({plan->wrap(j+std::min(12,n/10)),.52});
        }
        const int count=traffic ? 2 : 1;
        RaceSettings settings;
        settings.track=track; settings.pack=pack;
        settings.entries.assign(count,VehicleSetup::club());
        Race run(nodes,count,0,model,std::move(settings));
        std::array<double,2> starts{},distance{};
        for (int i=0;i<count;++i) starts[i]=run.pack()->driver(i).position;
        int contacts=0,offroad=0;
        bool touching=false;
        for (unsigned tick=0;tick<windowTicks;++tick) {
            if (tick%32==0 && cancel.stop_requested()) return 0.;
            run.step({},true);
            const auto& c=run.cars[0];
            contacts+=c.touching && !touching;
            touching=c.touching;
            if (track && track->contact) offroad+=track->contact(c.x,c.y,c.z).surface!=DrivingSurface::road;
        }
        for (int i=0;i<count;++i) {
            auto& p=run.pack()->driver(i);
            run.pack()->locate(p,run.cars[i]);
            distance[i]=std::remainder(p.position-starts[i],double(n));
        }
        const bool passed=traffic && distance[0]>distance[1]+std::fmod(starts[1]-starts[0]+n,n)+3;
        return reward(distance[0],contacts,offroad,int(run.pack()->driver(0).recoveries),int(passed));
    };
    for (int section=0;section<sectors;++section) {
        const int lo=(section*n+sectors-1)/sectors,hi=((section+1)*n+sectors-1)/sectors;
        const int middle=(lo+hi)/2;
        int bend=lo;
        for (int j=lo+1;j<hi;++j) {
            if (plan->limits[j]<plan->limits[bend] ||
                (plan->limits[j]==plan->limits[bend] && std::abs(j-middle)<std::abs(bend-middle))) bend=j;
        }
        for (bool traffic:{false,true}) {
            const int j=std::max(lo,traffic ? middle-14 : bend-18);
            std::array<double,arms> scores;
            for (int arm=0;arm<arms;++arm) {
                if (cancel.stop_requested()) return {};
                scores[arm]=probe(j,arm,traffic);
            }
            const auto best=std::max_element(scores.begin(),scores.end());
            (traffic ? result.traffic : result.clear)[section]=*best>scores[0]+.3 ? int(best-scores.begin()) : 0;
        }
    }
    if (cancel.stop_requested()) return {};
    return result;
}

} // namespace df::drivers
