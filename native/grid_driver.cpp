#include "grid_driver.hpp"
#include "random_stream.hpp"

#include <numeric>

namespace df::drivers {
namespace {
constexpr double tau=std::numbers::pi*2;
double unit(double x) { return std::clamp(x,0.,1.); }
int roundInt(double x) { return static_cast<int>(std::nearbyint(x)); }
auto& weights(const DriverModel& model) { return *model->controls; }
}

Road::Road(const std::vector<Node>& nodes,const TrackProbe* terrain) : points(nodes.size())
{
    const int n=int(nodes.size());
    if (n<18 || (terrain && !terrain->route.empty() && terrain->route.size()!=nodes.size()))
        throw std::invalid_argument("Mismatched or undersized racing line.");
    const bool precise=terrain && !terrain->route.empty();
    for (int i=0;i<n;++i) {
        points[i].x=precise ? terrain->route[i][0] : nodes[i].x;
        points[i].y=precise ? terrain->route[i][1] : nodes[i].y;
    }
    for (int pass=0;pass<2;++pass) {
        const auto old=points;
        for (int i=0;i<n;++i) {
            double x=0,y=0;
            for (int j=-6;j<=6;++j) {
                const auto& a=old[wrap(i-j)];
                x+=a.x; y+=a.y;
            }
            points[i].x=x/13; points[i].y=y/13;
        }
    }
    for (int i=0;i<n;++i) {
        const auto& a=points[wrap(i-8)];
        const auto& b=points[wrap(i+8)];
        auto& p=points[i];
        const double angle=std::atan2(b.y-a.y,b.x-a.x);
        p.dx=std::cos(angle); p.dy=std::sin(angle);
        auto ray=[&](int side,double width) {
            if (terrain && terrain->contact) {
                for (int j=1;j<64;++j) {
                    const double d=side*j*.5;
                    if (terrain->contact(p.x-d*p.dy,p.y+d*p.dx,nodes[i].z).surface==DrivingSurface::barrier)
                        return .5*j;
                }
                return 32.;
            }
            return std::ceil(2*width)*.5;
        };
        p.left=ray(-1,nodes[i].left);
        p.right=ray(1,nodes[i].right);
    }
}

int Road::nearest(double x,double y,int hint) const
{
    double best=std::numeric_limits<double>::infinity();
    int result=0;
    const int start=hint<0 ? 0 : hint-4, end=hint<0 ? int(points.size()) : hint+6;
    for (int j=start;j<end;++j) {
        const auto& a=points[wrap(j)];
        const double distance=(a.x-x)*(a.x-x)+(a.y-y)*(a.y-y);
        if (distance<best) { result=wrap(j); best=distance; }
    }
    return result;
}

void GridPilot::vary(unsigned tick, Channel channel,std::span<double> values,std::initializer_list<int> fixed)
{
    if (seed) noise[unsigned(channel)].apply(tick,*seed,channel,values,fixed);
}

Field::Field(const std::vector<Node>& nodes,const DriverModel& model,const RaceSettings& settings)
    : road_(nodes,settings.track.get()),model_(model),personal_(settings.personal),recurrent_(settings.recurrent),
      fixedDelay_(settings.delayTicks),variation_(settings.variationSeed),driverRng_(settings.driverRng)
{
    if (nodes.size()<256 || !model || !model->controls || model->controls->stations!=nodes.size() || (fixedDelay_ && *fixedDelay_>24))
        throw std::invalid_argument("Adelaide driver data does not match the selected circuit.");
}

void Field::reset(std::span<const Car> cars,unsigned tick)
{
    if (cars.size()!=count) throw std::invalid_argument("Expected all 26 entries.");
    for (auto& p:pilots_) p.rival=-1;
    for (std::size_t i=0;i<count;++i) recover(i,cars[i],tick);
}

void Field::release(std::size_t i)
{
    for (auto& p:pilots_) if (p.rival>=0 && (&p==&pilots_[i] || p.rival==int(i))) {
        pilots_[p.rival].lane=0;
        p.mode=p.lane=0;
        p.rival=-1;
    }
}

void Field::recover(std::size_t i,const Car& car,unsigned tick)
{
    release(i);
    auto& p=pilots_[i];
    p=GridPilot{};
    for (auto& row:p.noise) row.rng=driverRng_;
    p.resetAt=tick;
    p.configureReaction(unsigned(car.number-7),variation_,fixedDelay_);
    p.nearest=road_.nearest(car.x,car.y,-1);
}

void GridPilot::configureReaction(unsigned driver,std::optional<unsigned> variation,std::optional<unsigned> fixedDelay)
{
    index=driver;
    seed.reset();
    if (variation) seed=std::uint64_t(*variation)*32u+index;
    const auto key=(seed ? std::to_string(*seed) : "None")+"/"+std::to_string(index)+"/reaction";
    delay=fixedDelay ? *fixedDelay : 17+RandomStream(key).below(8);
    rate=delay ? .10 : .09;
}

void Field::capture(std::size_t i,unsigned tick,const Car& car,const Vehicle& vehicle,
                    double vx,double vy,double yaw,Input input,bool active)
{
    auto& o=history_[tick%history_.size()][i];
    auto& p=pilots_[i];
    const auto& motion=vehicle.wheels.state;
    const auto& engine=vehicle.engine;
    const auto& spec=engine.spec;
    const int index=road_.nearest(car.x,car.y,p.nearest);
    if (tick%4==0) p.nearest=index;
    const auto& station=road_.points[index];
    o.active=active;
    o.x=car.x; o.y=car.y; o.heading=car.heading; o.vx=vx; o.vy=vy;
    o.speed=car.speed; o.yaw=yaw; o.longG=motion.longitudinalG; o.gear=car.gear;
    o.station=road_.wrapDistance(index+station.dx*(o.x-station.x)+station.dy*(o.y-station.y));
    const auto& lane=road_.points[road_.wrap(roundInt(o.station))];
    o.offset=lane.dx*(o.y-lane.y)-lane.dy*(o.x-lane.x);
    o.forward=lane.dx*vx+lane.dy*vy;
    o.lateral=lane.dx*vy-lane.dy*vx;
    std::size_t k=0;
    auto put=[&](double v){ o.instruments[k++]=v; };
    put(o.speed/80); put((vy*std::cos(o.heading)-vx*std::sin(o.heading))/4);
    put(o.yaw); put(o.longG/2); put(motion.lateralG/2);
    put(engine.state.rpm/10500); put(o.gear/7.);
    put(o.speed/std::max(1.,engine.gearSpeed(o.gear))); put(motion.spin); put(car.slip);
    put(car.steer*4); put(engine.state.shift*10);
    put(input.gas); put(input.brake); put(input.steer); put(car.roll*12);
    for (const auto& wheel:vehicle.forces.contacts) {
        put(vehicle.grounded ? wheel.load/3000 : .5); put(wheel.lateralDemand);
        put(wheel.longitudinalDemand); put(wheel.bump*40); put(wheel.surface==DrivingSurface::runoff);
    }
    put((vehicle.mass()-577)/3); put((spec.powerWatts-460000)/25000);
    put((vehicle.inertia()-720)/45); put((spec.load-1)*35);
    put((spec.dragCoefficient-.75)*150); put((spec.shiftSeconds-.1)*40);
    put(engine.gearCount()-6); put((engine.gearSpeed(engine.gearCount())-88)/2);
}

void Field::sort(unsigned tick)
{
    std::array<bool,25> ready{};
    oldest_=0;
    for (int i=0;i<int(count);++i) {
        const auto& p=pilots_[i];
        const auto age=std::min(p.delay,tick-p.resetAt);
        const auto slot=(tick-age)%history_.size();
        const auto& view=history_[slot];
        auto& order=orders_[slot];
        if (!ready[slot]) {
            order.active=0;
            for (int j=0;j<int(count);++j) {
                if (snapshot(tick)[j].active) order.order[order.active++]=j;
            }
            std::sort(order.order.begin(),order.order.begin()+order.active,[&](int a,int b) {
                if (view[a].station==view[b].station) return pilots_[a].index<pilots_[b].index;
                return view[a].station>view[b].station;
            });
            for (int k=0;k<order.active;++k) {
                const int a=order.order[k],b=order.order[(k+order.active-1)%order.active];
                order.ahead[a]=b;
                order.behind[b]=a;
            }
            ready[slot]=true;
        }
        if (snapshot(tick)[i].active && (p.delay>pilots_[oldest_].delay || !snapshot(tick)[oldest_].active))
            oldest_=i;
        fields_[i]=&view;
        order_[i]=&order;
    }
}

const Profile& Field::profile(const GridPilot& p,int at) const
{
    return weights(model_).road[p.index%6][road_.wrap(at)];
}

void Field::traffic(unsigned tick)
{
    const auto& net=weights(model_);
    const auto& group=*order_[oldest_];
    const auto& now=snapshot(tick);
    const double length=double(road_.points.size());
    if (group.active<2) {
        for (auto& p:pilots_) {
            p.check=p.queue=0; p.closingRisk=false; p.rival=-1; p.mode=p.lane=0;
        }
        return;
    }
    std::array<double,count> lift{};
    struct Follow { double gap, perceived; bool keep; double lift; };
    auto hold=[&](int i,int j,int observer) {
        const auto& cars=*fields_[observer];
        const double gap=std::remainder(cars[j].station-cars[i].station,length);
        std::array perceived{gap};
        pilots_[observer].vary(tick,Channel::traffic,perceived);
        const auto values=net.hold(pilots_[i].mode,road_.wrapDistance(cars[i].station+gap*.5),perceived[0]);
        return Follow{gap,perceived[0],bool(values[0]),values[observer==i ? 1 : 2]};
    };
    for (int i=0;i<int(count);++i) {
        auto& p=pilots_[i];
        const int j=p.rival;
        if (j<0) continue;
        if (!now[i].active || !now[j].active) { release(i); continue; }
        const auto us=hold(i,j,i);
        const auto them=hold(i,j,j);
        lift[i]=us.lift; lift[j]=them.lift;
        bool keep=us.keep || them.keep;
        if (std::isfinite(p.limit) || std::isfinite(pilots_[j].limit)) {
            keep=std::min(std::abs(us.gap),std::abs(them.gap))<9.5;
            lift[i]=lift[j]=0;
        } else if (tick<p.yieldUntil || (us.perceived>=0 && p.intentValid && p.intent[advice::abandon]>.5)) {
            p.yieldUntil=tick+48;
            keep=std::min(std::abs(us.gap),std::abs(them.gap))<9.5;
            lift[i]=us.gap>-4.6 ? .23 : 0;
            lift[j]=0;
        }
        if (!keep) release(i);
    }

    // All proposals see the same lane allocations, then the oldest shared
    // observation resolves conflicts in track order.
    Index requests{};
    for (int k=0;k<group.active;++k) {
        const auto i=group.order[k];
        const auto& cars=*fields_[i];
        const auto& ahead=order_[i]->ahead;
        const int j=ahead[i];
        auto& p=pilots_[i];
        const double gap=road_.wrapDistance(cars[j].station-cars[i].station);
        std::array x{gap-4*p.blend*p.intent[advice::commit],cars[i].speed-cars[j].speed,
                     road_.wrapDistance(cars[ahead[j]].station-cars[j].station)};
        p.vary(tick,Channel::traffic,x);
        requests[i]=net.challenge(road_.wrapDistance(cars[i].station+gap*.5),x[0],x[1],x[2],
                                  net.styles[p.index%6].attack);
    }
    for (int k=0;k<group.active;++k) {
        const int i=group.order[k], j=order_[i]->ahead[i];
        auto& p=pilots_[i];
        auto& q=pilots_[j];
        if (requests[i] && tick>=p.yieldUntil && !p.lane && !q.lane
            && !std::isfinite(p.limit) && !std::isfinite(q.limit)) {
            p.rival=j; p.mode=requests[i];
            p.lane=1; q.lane=-1;
        }
    }
    for (int k=0;k<group.active;++k) {
        const int i=group.order[k];
        auto& p=pilots_[i];
        const auto& cars=*fields_[i];
        const auto& ahead=order_[i]->ahead;
        int j=ahead[i];
        if (p.lane*pilots_[j].lane<0) {
            j=ahead[j];
            if (j==i) { p.check=lift[i]; p.queue=0; p.closingRisk=false; continue; }
        }
        const auto& a=cars[i];
        const auto& b=cars[j];
        const auto& row=profile(p,roundInt(a.station));
        std::array x{road_.wrapDistance(b.station-a.station),a.speed-b.speed,a.speed,a.longG,b.longG};
        p.vary(tick,Channel::traffic,x);
        const auto [gap,closing,v,acceleration,otherG]=x;
        p.closingRisk=gap<100 && (closing>1 || otherG<-.5);
        const double delay=p.delay*tickSeconds;
        double pressure=row.bias+row.closing*.8*delay*acceleration*9.81-row.gap*.2*delay*v
            +row.gap*gap+row.closing*closing+row.acceleration*std::min(0.,otherG)+row.velocity*v
            +std::abs(p.lane)*(row.pairedBias+row.pairedVelocity*v);
        if (p.delay) pressure*=.5+.5*unit(v/15);
        if (p.intentValid) {
            const double spacing=5+20*p.intent[advice::gap];
            pressure-=row.gap*p.blend*std::clamp(spacing-gap,-1.,1.);
        }
        p.check=unit(std::max(pressure,lift[i]));
        p.queue=unit(net.gate[0]+net.gate[1]*gap)*(1-std::abs(p.lane));
    }
}

void Field::sense(std::size_t i,unsigned tick)
{
    auto& p=pilots_[i];
    const auto& view=*fields_[i];
    const auto& o=view[i];
    const auto& order=*order_[i];
    const auto& road=road_.points;
    auto station=road_.wrap(roundInt(o.station));
    const auto& here=road[station];
    std::array<double,88> x{};
    std::copy(o.instruments.begin(),o.instruments.end(),x.begin());
    unsigned k=44;
    auto put=[&](double value) { x.at(k++)=value; };
    put(o.offset/6);
    put((here.dx*std::sin(o.heading)-here.dy*std::cos(o.heading))*4);
    put((here.left+o.offset)/12); put((here.right-o.offset)/12);
    for (auto advance:{10,30,65,120}) {
        const auto& a=road[road_.wrap(station+advance)];
        put(here.dx*a.dy-here.dy*a.dx);
        put((a.left+a.right)/24);
    }

    std::array<std::array<double,4>,4> slots{};
    std::array<bool,4> used{};
    std::array<double,3> second{};
    std::array<double,2> squeeze{};
    double ttc=1, margin=1;
    for (int direction:{-1,1}) {
        int j=int(i);
        for (int n=1;n<order.active;++n) {
            j=direction<0 ? order.behind[j] : order.ahead[j];
            const auto& other=view[j];
            const double gap=std::remainder(other.station-o.station,double(road.size()));
            if (gap*direction<0 || std::abs(gap)>100) break;
            const double across=other.offset-o.offset;
            const int slot=std::abs(gap)<6 && std::abs(across)>1 ? (across<0 ? 2 : 3) : int(direction<0);
            if (direction>0 && used[0]) {
                if (slot!=0) continue;
                second={gap/50,(o.forward-other.forward)/12,-other.longG/2};
                break;
            }
            if (!used[slot] || std::abs(gap)<std::abs(slots[slot][0]*50)) {
                used[slot]=true;
                slots[slot]={gap/50,across/6,(o.speed-other.speed)/12,-other.longG/2};
                if (!slot) {
                    const double space=std::max(0.,gap-4.1);
                    const double v=std::max(0.,o.forward), ahead=std::max(0.,other.forward);
                    ttc=v>ahead ? std::min(1.,space/(5*(v-ahead))) : 1.;
                    margin=std::clamp((space-v*p.delay*tickSeconds+(ahead*ahead-v*v)/32)/50,-1.,1.);
                } else if (slot>=2) {
                    squeeze[slot-2]=(other.lateral-o.lateral)*(slot==2 ? .25 : -.25);
                }
            }
            if (slot==1) break;
        }
    }
    for (const auto& row:slots) for (auto z:row) put(z);
    put(p.offset/5); put(p.lane); put(p.check); put(p.queue);
    put(ttc); put(margin);
    for (auto v:second) put(v);
    for (auto v:squeeze) put(v);
    const auto& future=road[road_.wrap(roundInt(o.station+.4*o.forward))];
    const double turn=.4*o.yaw;
    const double c=std::cos(turn/2),s=std::sin(turn/2);
    const double x1=o.x+.4*(c*o.vx-s*o.vy), y1=o.y+.4*(s*o.vx+c*o.vy);
    const double cs=std::cos(o.heading+turn),sn=std::sin(o.heading+turn);
    const double side=future.dx*sn-future.dy*cs;
    const double centre=future.dx*(y1-future.y)-future.dy*(x1-future.x)+.35*side;
    const double width=2.05*std::abs(side)+.88*std::abs(future.dx*cs+future.dy*sn);
    put((future.left+centre-width)/12); put((future.right-centre-width)/12);
    put(p.decisions ? (x[10]-p.previousSteer)/(32*tickSeconds) : 0.);
    p.previousSteer=x[10];
    for (int a:{16,26}) {
        const double force=x[a]+x[a+5];
        auto reserve=[&](int index) {
            return x[index]*std::max(0.,1-std::hypot(x[index+1],x[index+2]));
        };
        put(force>0 ? (reserve(a)+reserve(a+5))/force : 0.);
    }
    p.vary(tick,Channel::memory,x,{6,20,25,30,35,42,73});
    for (int j=0;j<88;++j) p.sensors[j]=float(x[j]);
    if (recurrent_) {
        p.intent=model_->step(p.index,p.sensors,p.state);
        p.intentValid=true;
        p.blend=.20*unit(o.speed/15);
        p.rate=(p.delay ? .10 : .09)+p.blend*.16*p.intent[advice::correction];
    }
    ++p.decisions;
}

PedalFeatures PolicyInputs::features(int gears) const
{
    const auto& x=pedals;
    const int gear=int(x[2]);
    return {x[0],x[1],x[3],x[5],x[6],x[7],x[8],x[9],x[4]!=0,gear-(gear>=6 && gears==7)};
}

PolicyInputs Field::inputs(GridPilot& p,const Observation& o,unsigned tick,const Vehicle& car) const
{
    const auto& style=weights(model_).styles[p.index%6];
    const auto& intent=p.intent;
    const auto& road=road_.points;
    const int station=p.station=road_.nearest(o.x,o.y,p.station);
    const auto& current=road[station];
    const double dt=p.delay*tickSeconds, v=o.speed;
    const double distance=station+current.dx*(o.x-current.x)+current.dy*(o.y-current.y)+std::max(11.,.70*v)+dt*v;
    const double fraction=distance-std::floor(distance);
    const int ahead=road_.wrap(int(std::floor(distance)));
    const auto& bend=profile(p,ahead);
    double target=bend.line[1+p.lane]+p.queue*bend.queueOffset;
    target+=p.blend*(std::clamp(5*intent[advice::line]-target,-.8,.8)+intent[advice::defend]*p.lane);
    p.offset+=std::clamp(target-p.offset,-.28,.28);
    const auto& a=road[ahead];
    const auto& b=road[road_.wrap(ahead+1)];
    const double aim=std::atan2(a.y+fraction*(b.y-a.y)+p.offset*a.dx-o.y-o.vy*dt,
                                a.x+fraction*(b.x-a.x)-p.offset*a.dy-o.x-o.vx*dt);
    const double course=v>5 ? std::atan2(o.vy,o.vx) : o.heading;
    const double error=std::remainder(aim-course-dt*o.yaw,tau);
    const double load=std::min(1.6,std::abs(o.yaw*v/9.81));
    const double side=o.vy*std::cos(o.heading)-o.vx*std::sin(o.heading);
    const auto& here=profile(p,station+roundInt(v*dt));
    double delta=here.speed+p.queue*here.queueSpeed-v-.8*dt*o.longG*9.81;
    if (p.intentValid) {
        const double margin=13.5*std::max(0.,dt-.1);
        delta-=margin*unit((72-here.speed)/30);
        delta-=p.blend*3*intent[advice::brakeLead];
        if (intent[advice::entry]>0) {
            const double slowdown=profile(p,station).speed-profile(p,station+roundInt(.4*v)).speed;
            if (slowdown>1) delta+=.5*p.blend*std::clamp(80*intent[advice::entry]-v+slowdown,-2.,2.);
        }
        if (v>12 && std::abs(side)>.105*v) p.recoverUntil=tick+48;
    }
    const int gear=std::clamp(o.gear,1,car.engine.gearCount());
    std::array<double,10> x{delta,v,double(gear),load,double(style.attack),style.lowGear,p.check,
        unit(here.exitPush)*(1-std::abs(p.lane)),std::abs(side)/std::max(1.,v),tick*tickSeconds-style.reaction};
    std::array<double,6> wheel{2*std::sin(std::clamp(error,-1.45,1.45)),std::clamp(v/25-1,-1.,1.2),
        std::clamp(delta/10,-1.,1.),double(std::min(gear-2,1)),load,p.check};
    return {x,wheel};
}

void Field::command(std::size_t i,unsigned tick,const Vehicle& car)
{
    auto& p=pilots_[i];
    const auto& o=observation(i);
    const auto& net=weights(model_);
    const auto& style=net.styles[p.index%6];
    const auto& control=personal_ ? net.individual[p.index] : net.teacher;
    const auto& intent=p.intent;
    auto observationInputs=inputs(p,o,tick,car);
    auto& [x,wheel]=observationInputs;
    const int gear=int(x[2]);
    p.vary(tick,Channel::pedals,x,{2,4,5,9});
    p.vary(tick,Channel::wheel,wheel,{3});
    p.feature=observationInputs.features(car.engine.gearCount());
    const int learned=p.feature.gear;
    const auto pedals=control.pedals.evaluate(p.feature.encode());
    double gas=unit(pedals[0]), brake=unit(pedals[1]);
    constexpr double reference[]{0,31,43,54,65,75,88};
    const int lower=gear>1 && x[1]<car.engine.gearSpeed(gear-1);
    const double rev=(x[1]+2*p.blend*intent[advice::shift])*reference[learned-lower]/car.engine.gearSpeed(gear-lower);
    int shift=gear==car.engine.state.gear ? control.shift(rev,learned,style.attack) : 0;
    if ((shift<0 && gear==1) || (shift>0 && gear==car.engine.gearCount())) shift=0;
    if (!p.delay && shift) wheel[3]=std::min(gear+shift-2,1);
    for (int j=0;j<6;++j) p.wheelFeatures[j]=float(wheel[j]);
    double steer=std::clamp(double(control.steer.evaluate(p.wheelFeatures)[0]),-1.,1.);
    if (p.intentValid) {
        const double requestGas=std::max(0.,intent[advice::gas]-.02)/.98;
        const double requestBrake=std::max(0.,intent[advice::brake]-.035)/.965;
        gas+=p.blend*std::clamp(requestGas-gas,-.4,.4);
        gas=unit(gas+p.blend*intent[advice::risk]*(1-p.check)*.12);
        brake+=p.blend*std::clamp(requestBrake-brake,-.25,.25);
        steer+=p.blend*std::clamp(intent[advice::steer]-steer,-.15,.15);
        if (p.closingRisk && intent[advice::emergency]>.15) {
            const double urgency=(intent[advice::emergency]-.15)/.85;
            gas*=std::max(0.,1-2*urgency);
            brake=std::max(brake,urgency);
        }
    }
    std::array command{gas,brake,steer};
    p.vary(tick,Channel::controls,command);
    gas=unit(command[0]); brake=unit(command[1]); steer=std::clamp(command[2],-1.,1.);
    if (std::isfinite(p.limit)) {
        const double margin=p.limit-o.speed;
        gas=std::min(gas,std::max(0.,.19+.16*margin));
        brake=std::max(brake,std::clamp(-.052*margin,0.,.58));
        if (p.limit==0) { gas=0; brake=std::max(.38,brake); }
    }
    p.request={gas,brake,steer,shift,false,{}};
    p.sensedYaw=o.yaw;
}

void Field::decide(unsigned tick,std::span<const Vehicle> vehicles)
{
    sort(tick);
    traffic(tick);
    for (std::size_t i=0;i<count;++i) {
        if (!snapshot(tick)[i].active) continue;
        sense(i,tick);
        command(i,tick,vehicles[i]);
    }
}

Input Field::advance(std::size_t i,unsigned tick)
{
    auto& p=pilots_[i];
    const auto& style=weights(model_).styles[p.index%6];
    const auto& goal=p.request;
    auto& value=p.control;
    double gasRate=style.gasRate, steerRate=p.rate;
    if (p.intentValid) {
        if (goal.gas>value.gas && tick+1<=p.recoverUntil)
            gasRate*=1+4*p.blend*(p.intent[advice::recovery]-.5);
        if (std::abs(goal.steer)>std::abs(value.steer) && goal.steer*value.steer>=0 &&
            (std::abs(p.sensedYaw)<.1 || goal.steer*p.sensedYaw>0))
            steerRate*=1+p.blend*(p.intent[advice::aggression]-.5);
    }
    value.gas+=gasRate*(goal.gas-value.gas);
    value.brake+=style.brakeRate*(goal.brake-value.brake);
    value.steer+=steerRate*(goal.steer-value.steer);
    value.shift=tick%4==0 ? goal.shift : 0;
    value.automatic=false;
    return value;
}

} // namespace df::drivers
