#include "research_senses.hpp"
#include "research_recovery.hpp"
#include "inference.hpp"
#include "random_stream.hpp"

namespace df::research {

std::array<double, 2> PitLine::project(double worldX, double worldY) const
{
    return {(worldX-x)*dx+(worldY-y)*dy,(worldY-y)*dx-(worldX-x)*dy};
}

namespace {
using namespace sensing;

float sigmoid(float input)
{
    return 1.f/(1.f+std::exp(-std::clamp(input,-40.f,40.f)));
}

struct Pilot {
    Recovery recovery;
    Trace trace;
    Context context;
    Targets craft;
    std::array<drivers::DriverNoise<124>,6> noise;
    std::uint64_t seed = 0;
    unsigned delay = 0;
    int station = -1, lastCallLap = -1;
    Input command, actuated;
    double arc = 0., sidePressure = 0., offset = 0., check = 0., queue = 0.;
    bool launched = false, close = false;
    bool useMemoryTraffic = false, useRacecraftTraffic = false;

    void vary(unsigned tick, drivers::Channel channel, std::span<double> values, std::initializer_list<int> fixed = {}) {
        noise[unsigned(channel)].apply(tick,seed,channel,values,fixed);
    }
};

void runRacecraft(const Model& model, Pilot& pilot, int driver)
{
    auto weights = [&](std::string_view key) { return model.floats(key, driver); };
    auto& trace = pilot.trace;
    std::array<float,128> first{}, second{};
    std::array<float,64> candidate{}, history{};
    inference::matrix(weights("rc_w1"),trace.racecraftInputs,weights("rc_b1"),first,!pilot.useRacecraftTraffic);
    if (pilot.useRacecraftTraffic) {
        inference::addInputs(weights("rc_w1_traffic"),trace.racecraftTraffic,first);
        for (auto& value : first) value = std::max(0.f,value);
    }
    inference::matrix(weights("rc_w2"),first,weights("rc_b2"),second,true);
    inference::matrix(weights("rc_wx"),second,weights("rc_bh"),candidate);
    inference::matrix(weights("rc_wh"),trace.racecraft,{},history);
    for (std::size_t i = 0; i < history.size(); ++i)
        trace.racecraft[i] = .40f*trace.racecraft[i]+.60f*std::tanh(candidate[i]+history[i]);
    inference::matrix(weights("rc_wo"),trace.racecraft,weights("rc_bo"),trace.racecraftOutputs);
    for (int i = 0; i < 6; ++i) {
        const auto value = std::tanh(trace.racecraftOutputs[i]);
        trace.racecraftOutputs[i] = i == 0 ? value : .5f*value+.5f;
    }
    pilot.craft = racecraftTargets(trace.racecraftInputs,trace.racecraftOutputs,pilot.launched);
}

void runMemory(const Model& model, Pilot& pilot, int driver)
{
    auto weights = [&](std::string_view key) { return model.floats(key, driver); };
    auto& trace = pilot.trace;
    const auto mean = model.floats("mean"), scale = model.floats("scale");
    std::array<float,126> normalized{};
    std::array<float,384> input{}, history{};
    for (std::size_t i = 0; i < normalized.size(); ++i)
        normalized[i] = std::clamp((trace.memoryInputs[i]-mean[i])*scale[i],-4.f,4.f);
    inference::matrix(weights("wi"),normalized,weights("bi"),input);
    if (pilot.useMemoryTraffic) inference::addInputs(weights("wi_traffic"),trace.memoryTraffic,input);
    inference::matrix(weights("wh"),trace.memory,weights("bh"),history);
    for (int i = 0; i < 128; ++i) {
        const float reset = sigmoid(input[i]+history[i]);
        const float keep = sigmoid(input[i+128]+history[i+128]);
        const float candidate = std::tanh(input[i+256]+reset*history[i+256]);
        trace.memory[i] = candidate+keep*(trace.memory[i]-candidate);
    }
    inference::matrix(weights("out"),trace.memory,weights("bias"),trace.intent);
    for (std::size_t i = 0; i < trace.intent.size(); ++i)
        trace.intent[i] = std::clamp(trace.intent[i],(i==2 || i==3 || i==4)?-1.f:0.f,1.f);
}

bool inPits(PitPhase phase)
{
    return phase == PitPhase::approach || phase == PitPhase::entry || phase == PitPhase::queue ||
           phase == PitPhase::service || phase == PitPhase::ready || phase == PitPhase::exit;
}

bool departure(PitPhase phase) { return phase == PitPhase::exit || phase == PitPhase::aborted || phase == PitPhase::ready; }

} // namespace

class Actor::Impl {
public:
    std::shared_ptr<const Model> model;
    sensing::Course course;
    const drivers::Networks& networks;
    Case race;
    PitLine line;
    double lineHeading;
    std::array<sensing::Frame,25> history{};
    std::array<Pilot,driversCount> pilots{};
    Controls result{};
    unsigned nextTick = 0;
    int active = 0;
    bool observeTraffic = false;
    bool recovery = false;
    bool adaptive = false;

    Impl(std::shared_ptr<const Model> weights, const drivers::Road& road, const drivers::Networks& roadNet,
         Case c, PitLine pitLine, Barrier barrier, DriverRng rng, bool enableRecovery)
        : model(std::move(weights)), course(road,std::move(barrier)), networks(roadNet), race(Case::from(c.json())),
          line(pitLine), lineHeading(std::atan2(line.dy,line.dx))
    {
        if (!model || networks.stations != courseMetres || std::abs(std::hypot(line.dx,line.dy)-1.) > .00001)
            throw std::invalid_argument("Incompatible Adelaide research actor, map or pit line.");
        recovery = enableRecovery;
        observeTraffic = model->hasTrafficInputs();
        for (int i = 0; i < driversCount; ++i) {
            auto& p = pilots[i];
            p.seed = std::uint64_t(race.seed)*32u+i;
            if (rng==DriverRng::legacy) p.seed=unsigned(p.seed);
            for (auto& row:p.noise) row.rng=rng;
            const auto key = std::to_string(p.seed)+"/"+std::to_string(i)+"/reaction";
            p.delay = 17 + RandomStream(key).below(8);
            p.actuated.automatic = p.command.automatic = false;
            if (observeTraffic) {
                const auto nonzero = [](float weight) { return weight != 0.f; };
                p.useMemoryTraffic = std::ranges::any_of(model->floats("wi_traffic",i),nonzero);
                p.useRacecraftTraffic = std::ranges::any_of(model->floats("rc_w1_traffic",i),nonzero);
            }
        }
    }

    const Frame& frame(unsigned tick) const { return history[tick % history.size()]; }
    const drivers::Profile& profile(int driver,double distance) const {
        return networks.road[driver%6][course.wrap(distance)];
    }

    void update(unsigned tick, int index, const Observation& live, const PitObservation& livePit, const Gearbox& gears)
    {
        auto& p = pilots[index];
        const unsigned age = std::min(tick,p.delay), source = tick-age;
        auto& trace = p.trace;
        trace.sourceTick = source;
        const auto& delayed = frame(source);
        const auto& board = frame(source-source%decisionTicks);
        const auto& own = delayed.cars[index];
        const auto& style = networks.styles[index%6];
        trace.racecraftInputs = racecraftFeatures(course,delayed,p.context,index,source,age,style.brakeRate,board.ranks[index],
                                                 observeTraffic?&trace.racecraftTraffic:nullptr);
        runRacecraft(*model,p,index);
        if (!live.finished) {
            auto observations = memoryFeatures(course,delayed,p.context,index,source,p.delay,p.offset,p.check,p.queue,
                                               observeTraffic?&trace.memoryTraffic:nullptr);
            p.vary(tick,drivers::Channel::memory,observations,{6,20,25,30,35,42,73});
            std::transform(observations.begin(),observations.end(),trace.memoryInputs.begin(),[](double value) { return float(value); });
            for (int feature = 0; feature < 2; ++feature)
                trace.memoryInputs[124+feature] = std::clamp(2.f*(p.context.grip[feature]-1.f),-1.f,1.f);
            runMemory(*model,p,index);
        } else {
            trace.memory = {};
            trace.memoryInputs = {};
            trace.memoryTraffic = {};
            inference::matrix(model->floats("out",index),trace.memory,model->floats("bias",index),trace.intent);
            for (std::size_t i = 0; i < trace.intent.size(); ++i)
                trace.intent[i] = std::clamp(trace.intent[i],(i==2 || i==3 || i==4)?-1.f:0.f,1.f);
        }
        trace.usedPit = pit(tick,index,delayed,board,livePit);
        if (!trace.usedPit) drive(tick,index,delayed,board.pits[index].grip,gears);
        else p.station = course.road.nearest(own.motion.x,own.motion.y,p.station);

        auto& request = trace.request;
        trace.intent[0] = float(request.gas);
        trace.intent[1] = float(request.brake);
        trace.intent[2] = float(request.steer);
        trace.intent[3] = float(request.shift);
        trace.intent[4] = float(p.offset/5.);
        int shift = request.shift;
        if (own.motion.gear != gears.gear || gears.gear + shift < 1 || gears.gear + shift > gears.count) shift = 0;
        std::array variation{request.gas,request.brake,request.steer};
        p.vary(tick,drivers::Channel::controls,variation);
        p.command = {unit(variation[0]),unit(variation[1]),bound(variation[2]),shift,false,request.requestedGear};
    }

    void drive(unsigned tick, int index, const Frame& field, double grip, const Gearbox& gears)
    {
        auto& p = pilots[index];
        const auto& sample = field.cars[index];
        const auto& car = sample.motion;
        const auto& style = networks.styles[index%6];
        const double delay = p.delay*tickSeconds, forecast = .8*delay, margin = .2*delay;
        const auto tuning = model->floats("tuning",index), spacing = model->floats("spacing",index);
        const auto contest = model->floats("contest",index);
        p.check = p.queue = 0.;
        if (recovery && !sample.finished) {
            if (adaptive) {
                p.recovery.trackMotion(p.trace.sourceTick,car.x,car.y);
                const auto weights=model->archive().contains("reverse") ? model->floats("reverse",index)
                                                                        : std::span<const float>(initialReverse);
                if (p.recovery.reverse(p.trace.sourceTick,course,field,index,p.context.stationarySince,
                                       gears.gear,p.trace.memory,weights,p.trace.request)) return;
            } else if (p.recovery.wall(p.trace.sourceTick,course,field,index,
                                       p.context.stationarySince,gears.gear,p.trace.request)) return;
        }
        if ((adaptive || active > 1) && field.ahead[index]!=index) {
            const auto ai = field.ahead[index];
            const auto& ahead = field.cars[ai];
            const auto& row = profile(index,sample.progress);
            std::array measure{course.positive(ahead.progress-sample.progress),car.speed-ahead.motion.speed,
                               car.speed,car.longG,ahead.motion.longG};
            p.vary(tick,drivers::Channel::traffic,measure);
            const auto [gap,closing,speed,accel,front] = measure;
            auto pressure = [&](double room,double closingSpeed,double frontAccel) {
                const double act = row.bias+row.gap*(room-(margin+spacing[0])*speed)+
                    row.closing*spacing[1]*(closingSpeed+forecast*accel*9.81)+
                    row.acceleration*spacing[2]*std::min(0.,frontAccel)+row.velocity*speed;
                return unit(tuning[3]*act+tuning[5]);
            };
            p.check = pressure(gap,closing,front);
            if (contest[0] != 0.f) {
                const auto& behind = field.cars[field.behind[index]];
                const int secondIndex = field.ahead[ai];
                const auto& second = field.cars[secondIndex];
                const double ownOffset = course.motion(sample).offset;
                std::array lateral{ownOffset-course.motion(ahead).offset,ownOffset-course.motion(behind).offset,
                    course.positive(sample.progress-behind.progress),ownOffset,
                    secondIndex == index ? double(courseMetres) : course.positive(second.progress-sample.progress),
                    car.speed-second.motion.speed,second.motion.longG,ownOffset-course.motion(second).offset};
                p.vary(tick,drivers::Channel::lateralTraffic,lateral);
                const auto [ds,dr,back,side,far,dv,ax,df] = lateral;
                const double near = unit((contest[1]+closing*contest[3]-gap)*.20), rear = unit((contest[11]-back)*.22);
                const auto separation = [&](double spread) { return unit((std::abs(spread)-contest[6])*contest[7]); };
                const double energy = unit(near+rear*separation(dr));
                const double diff = contest[2]*(near*ds+contest[9]*rear*dr);
                p.arc = bound(contest[0]*energy*std::tanh(diff+near*(contest[10]+.34*side)+contest[4]*p.arc));
                const double attention1 = unit(1.-contest[5]*separation(ds));
                const double attention2 = unit(1.-contest[5]*separation(df));
                p.check = std::max(p.check*attention1,pressure(far,dv,ax)*attention2);
                p.sidePressure = contest[8]*std::abs(p.arc);
            }
            p.queue = unit(tuning[4]*(networks.gate[0]+networks.gate[1]*gap));
        } else if (adaptive) {
            p.arc=p.sidePressure=0.;
        }
        p.check = unit(p.check+p.craft.following);

        const int at = p.station = course.road.nearest(car.x,car.y,p.station);
        const auto& here = course.road.points[at];
        const double speed = car.speed;
        const double look = at+here.dx*(car.x-here.x)+here.dy*(car.y-here.y)+std::max(11.,.70*speed)+delay*speed;
        const double floor = std::floor(look), fraction = look-floor;
        const auto station = course.wrap(floor);
        const auto& ahead = course.road.points[station];
        const auto& next = course.road.points[course.wrap(station+1)];
        const auto& lineProfile = profile(index,station);
        double target = tuning[2]*(lineProfile.line[1]+p.queue*lineProfile.queueOffset);
        target += std::max(0.,p.arc)*(lineProfile.line[2]-target)+std::max(0.,-p.arc)*(lineProfile.line[0]-target);
        target += p.craft.lateral;
        if (recovery && (p.launched || p.recovery.repositioned) && !sample.finished)
            p.recovery.manoeuvre(course,field,index,p.craft,p.check,target);
        const bool clearing=p.recovery.repositioned && p.recovery.side && speed<10.;
        const double slew=clearing ? .65 : .28;
        p.offset += std::clamp(target-p.offset,-slew,slew);
        const double aim = std::atan2(ahead.y+fraction*(next.y-ahead.y)+p.offset*ahead.dx-car.y-car.vy*delay,
                                     ahead.x+fraction*(next.x-ahead.x)-p.offset*ahead.dy-car.x-car.vx*delay);
        const double heading = speed > 5. ? std::atan2(car.vy,car.vx) : car.heading;
        // At walking speed the racing lookahead cuts directly across the
        // blocked lane. Aim at the same offset over a shorter distance.
        const double lowSpeedAim=clearing ? std::atan2(here.dy,here.dx)+
            std::atan2(p.offset-course.motion(sample).offset,3.+.4*std::max(0.,speed)) : aim;
        const double error = std::remainder(lowSpeedAim-heading-delay*car.yaw,tau);
        const double load = std::min(1.6,std::abs(car.yaw*speed/9.81));
        const double side = car.vy*std::cos(car.heading)-car.vx*std::sin(car.heading);
        const auto& pace = profile(index,at+std::nearbyint(speed*delay));
        const double bend = unit((72.-pace.speed)/30.);
        const double reference = tuning[0]*(1.-model->floats("tyre_response",index).front()*std::max(0.,1.-grip));
        const double delta = reference*pace.speed+tuning[1]*bend+p.queue*pace.queueSpeed-speed-forecast*car.longG*9.81-
                             p.sidePressure*bend+p.craft.pace;
        std::array pedals{delta,speed,double(car.gear),load,double(style.attack),style.lowGear,p.check,
                          unit(pace.exitPush),std::abs(side)/std::max(1.,speed),tick*tickSeconds-style.reaction};
        std::array wheel{2.*std::sin(std::clamp(error,-1.45,1.45)),std::clamp(speed/25.-1.,-1.,1.2),
                         bound(delta/10.),double(std::min(car.gear-2,1)),load,p.check};
        p.vary(tick,drivers::Channel::pedals,pedals,{2,4,5,9});
        p.vary(tick,drivers::Channel::wheel,wheel,{3});
        std::array<float,6> wheelInput{};
        std::transform(wheel.begin(),wheel.end(),wheelInput.begin(),[](double value) { return float(value); });
        const int observedGear = std::clamp(car.gear,1,gears.count);
        const int learned = gears.count == 7 && observedGear >= 6 ? observedGear - 1 : observedGear;
        const drivers::PedalFeatures encoder{pedals[0],pedals[1],pedals[3],pedals[5],pedals[6],pedals[7],
                                              pedals[8],pedals[9],style.attack,learned};
        const auto& weights = model->pilot(index);
        const auto pedal = weights.pedals.evaluate(encoder.encode());
        const double steer = weights.steer.evaluate(wheelInput)[0];
        std::array<float,4> residual{};
        inference::matrix(model->floats("motor",index),p.trace.memory,model->floats("offsets",index),residual);
        constexpr std::array sixSpeed{0,31,43,54,65,75,88};
        const int lower = int(observedGear > 1 && pedals[1] < gears.redline[observedGear-1]);
        const auto scaled = pedals[1]*sixSpeed[learned-lower]/gears.redline[observedGear-lower];
        const int shift = weights.shift(scaled+residual[3]+tuning[6],learned,style.attack);
        p.trace.request = {unit(pedal[0]+residual[0]),unit(pedal[1]+residual[1]),bound(tuning[7]*steer+residual[2]),shift,false,{}};
    }

    bool pit(unsigned tick, int index, const Frame& field, const Frame& board, const PitObservation& live)
    {
        auto& p = pilots[index];
        const auto& observed = field.cars[index];
        const auto& status = board.pits[index];
        const int lap = 1+int(std::max(0.,observed.progress)/courseMetres);
        if (live.phase == PitPhase::race) {
            const double station = course.positive(observed.progress);
            p.close = false;
            if (station < courseMetres-305 || station > courseMetres-289 || p.lastCallLap == lap ||
                observed.progress <= 0. || lap >= raceRules.laps || live.stops != 0) return false;
            p.lastCallLap = lap;
        }
        const auto& car = observed.motion;
        const auto [along, across] = line.project(car.x,car.y);
        const double v = car.vx*line.dx+car.vy*line.dy;
        const double side = car.vy*line.dx-car.vx*line.dy;
        const double box = pitBox(index);
        double laneGap = 150., merge = 150.;
        bool launchClear = true, busy = status.crew >= 0 && status.crew != index;
        bool away = departure(status.phase);
        for (int j = 0; j < driversCount; ++j) {
            if (j == index || (recovery && field.cars[j].removed)) continue;
            const auto& rival = field.cars[j].motion;
            const auto [a,b] = line.project(rival.x,rival.y);
            if (a <= -320. || a >= 220. || std::abs(b) > 19.) continue;
            const double dv = rival.vx*line.dx+rival.vy*line.dy, rel = a-along;
            if (status.phase == PitPhase::ready && across >= 13.3 && b >= 13.7 && rel > 0. && rel < 22.) launchClear = false;
            if (!away && a > box-22. && a < box-7. && b >= 13.7 && rel > 0. && rel < 48. && across >= 8.6)
                laneGap = std::min(laneGap,rel-10.-std::max(0.,v-dv)*.28);
            if (b >= 9. && (b < 13.7 || (std::abs(a-box) < 7. && !away))) {
                if (rel > 0. && rel < 75. && (across > 6. || a > -228.))
                    laneGap = std::min(laneGap,rel-7.-std::max(0.,v-dv)*.28);
                if (rel > -std::max(9.,dv*1.45) && rel < 9. && b < 13.7) launchClear = false;
            }
            if (j == (index^1) && std::abs(a-box) < 8. && b > 13.) busy = true;
            if (b < 8. && a < 138. && a > -150. && dv > 4.) {
                const auto eta = std::max(0.,(95.-along)/std::max(14.,v));
                merge = std::min(merge,std::abs(a+dv*eta-95.)*.32);
            }
        }
        const bool ready = status.phase == PitPhase::ready && status.serviceComplete && launchClear;
        auto& decision = result[index].pit;
        decision.release = ready && live.phase == PitPhase::ready;
        bool hold = status.phase == PitPhase::service || (status.phase == PitPhase::ready && !ready);
        if (hold) away = false;
        if (status.phase == PitPhase::ready && (live.phase == PitPhase::exit || decision.release)) {
            away = true;
            hold = false;
        }
        const PitSample sample{along,across,v,side,std::remainder(car.heading-lineHeading,tau),car.yaw,car.longG*9.81,
            std::min(tick,p.delay)*tickSeconds,box,laneGap,merge,std::min(1.,status.timer/std::max(.001,status.duration)),
            status.wear,status.temperature,status.life,std::max(0.,raceRules.laps-observed.progress/courseMetres),
            car.gear,status.compound,away,hold,busy,status.damage,inPits(board.pits[index^1].phase),race.callLap[index] > 0 && lap >= race.callLap[index],status.stops != 0};
        auto& trace = p.trace;
        trace.pitInputs = pitFeatures(sample);
        std::array<float,128> hidden{};
        inference::matrix(model->floats("pit_w",index),trace.pitInputs,model->floats("pit_b",index),hidden,true);
        inference::matrix(model->floats("pit_head",index),hidden,model->floats("pit_bias",index),trace.pitOutputs);
        p.close = (laneGap<4. || (busy && std::abs(along-box)<22.) || (merge<6. && along>20. && along<65.)) && std::abs(v)<2.;
        if (live.phase == PitPhase::race) {
            decision.callLap=lap;
            if (trace.pitOutputs[3] <= 0.f) return false;
            decision.callCompound = trace.pitOutputs[4] > 0.f ? 1 : 2;
        } else if (live.phase == PitPhase::entry && busy) {
            decision.queueChange = PitPhase::queue;
        } else if (live.phase == PitPhase::queue && !busy) {
            decision.queueChange = PitPhase::entry;
        }
        const auto& y = trace.pitOutputs;
        trace.request = {unit(y[1]),unit(-y[1]),bound(y[0]),y[2]<-.5f?-1:y[2]>.5f?1:0,false,{}};
        return true;
    }
};

Actor::Actor(std::shared_ptr<const Model> model, const drivers::Road& road, const drivers::Networks& networks,
             Case raceCase, PitLine line, Barrier barrier, DriverRng rng, bool recovery)
    : self_(std::make_unique<Impl>(std::move(model),road,networks,std::move(raceCase),line,std::move(barrier),rng,recovery)) {}

Actor::~Actor() = default;
Actor::Actor(Actor&&) noexcept = default;
Actor& Actor::operator=(Actor&&) noexcept = default;

const Actor::Controls& Actor::step(unsigned tick, const Grid& live, const PitBoard& pits,
                                 const Gearboxes& gears, const Order& order)
{
    auto& actor = *self_;
    if (tick != actor.nextTick) throw std::logic_error("Research actor calls must follow the 120 Hz simulation ticks.");
    ++actor.nextTick;
    auto& frame = actor.history[tick % actor.history.size()];
    frame.cars = live;
    frame.pits = pits;
    frame.excludeRemoved = actor.recovery;
    frame.sort();
    const bool decide = tick % decisionTicks == 0;
    if (decide) {
        std::array<bool, driversCount> seen{};
        for (int position = 0; position < driversCount; ++position) {
            const auto i = order[position];
            if (i < 0 || i >= driversCount || seen[i]) throw std::invalid_argument("Research race order must contain every car index.");
            seen[i] = true;
            frame.ranks[i] = position+1;
        }
        actor.active = int(std::ranges::count_if(live,[](const auto& o) { return o.motion.active; }));
    }
    for (int i = 0; i < driversCount; ++i) {
        auto& p = actor.pilots[i];
        auto& decision = actor.result[i];
        decision.pit = {};
        if (!live[i].motion.active) {
            p.trace.memory.fill(0.f);
            p.trace.racecraft.fill(0.f);
            decision.input = {0.,1.,0.,0,false,{}};
            continue;
        }
        if (decide) {
            const auto& g = gears[i];
            if (g.count < 1 || g.count > 7 || (g.gear < 1 && !(actor.recovery && g.gear == -1)) || g.gear > g.count ||
                !std::all_of(g.redline.begin()+1,g.redline.begin()+g.count+1,[](double v) { return std::isfinite(v) && v > 0.; }))
                throw std::invalid_argument("Invalid research gearbox feedback.");
            actor.update(tick,i,live[i],pits[i],g);
        }
        const auto& style = actor.networks.styles[i%6];
        p.actuated.gas += style.gasRate*(p.command.gas-p.actuated.gas);
        p.actuated.brake += style.brakeRate*(p.command.brake-p.actuated.brake);
        p.actuated.steer += .10*(p.command.steer-p.actuated.steer);
        p.actuated.shift = decide ? p.command.shift : 0;
        p.actuated.requestedGear = p.command.requestedGear;
        decision.input = p.actuated;
        decision.pit.close = p.close;
    }
    return actor.result;
}

void Actor::enableAdaptiveRecovery() { self_->adaptive=true; }
bool Actor::stranded(int driver,unsigned tick,unsigned moved) const {
    return self_->adaptive ? self_->pilots.at(driver).recovery.stranded(tick,moved) : tick-moved>=1200;
}
const Trace& Actor::trace(int driver) const { return self_->pilots.at(driver).trace; }
unsigned Actor::delay(int driver) const { return self_->pilots.at(driver).delay; }

} // namespace df::research
