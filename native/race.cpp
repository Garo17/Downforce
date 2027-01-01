#include "race.hpp"
#include "live.hpp"
#include "advice.hpp"
#include "grid_driver.hpp"
#include "gp_driver.hpp"
#include "weather.hpp"
#include "collision.hpp"
#include "circuit_period.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numbers>
#include <numeric>
#include <stdexcept>

namespace df {
namespace {

constexpr double pi = std::numbers::pi;
constexpr double front = 1.42;
constexpr double rear = 1.03;
constexpr double wheelbase = front + rear;
constexpr double halfLength = 2.12;
constexpr double halfWidth = 0.88;
constexpr double maxPace = 82.0;
constexpr int checkpoints = 8;
constexpr std::array grid{9, 16, 14, 8, 12, 15, 18, 21, 10, 17, 22, 23, 11,
                          7, 24, 13, 26, 20, 19, 28, 29, 25, 30, 31, 27, 32};

double approach(double value, double target, double delta)
{
    return value + std::clamp(target - value, -delta, delta);
}

double distanceSquared(double x, double y)
{
    return x * x + y * y;
}

} // namespace

// The delayed inputs and recurrent state belong to the race. A shared model
// contains only immutable weights and can be evaluated by multiple races.
struct Race::Pilot {
    brain::State state{};
    brain::Outputs intent{};
    brain::Inputs observation{};
    std::array<brain::Inputs, 7> history{};
    unsigned samples = 0;
    double previousSteer = 0;
};

Race::~Race() = default;
Race::Race(Race&&) noexcept = default;
const CircuitLapTimer* Race::lapTimer(std::size_t index) const {
    return timers_.empty() ? nullptr : &timers_.at(index);
}

std::optional<double> Race::interval(std::size_t index,std::size_t leader,bool handTimed) const {
    if (index==leader) return 0.;
    const auto* runner=lapTimer(index);
    if (handTimed) {
        if (!runner || !runner->laps || cars.at(index).retired) return {};
        const auto from=lapStamp(leader,runner->laps),to=lapStamp(index,runner->laps);
        return from && to?std::optional<double>(*to-*from):std::nullopt;
    }
    if (!runner || !runner->active || runner->invalid || cars.at(index).retired) return {};
    if (cars[index].finished && cars.at(leader).finished)
        return std::max(0.,drivers_[index].finishTime-drivers_[leader].finishTime);
    const auto& first=timers_.at(leader);
    if (first.passages_.empty() || runner->passages_.empty()) return {};
    const auto n=first.gates_.size();
    const auto gate=runner->laps*n+(runner->nextGate+n-1)%n;
    const auto& start=first.passages_[gate%first.passages_.size()];
    if (start.gate!=gate || start.at<0) return {};
    const auto& end=first.passages_[(gate+1)%first.passages_.size()];
    const bool crossed=end.gate==gate+1 && end.at>=start.at;
    const auto distance=(crossed?end.position:progress(leader))-start.position;
    const auto fraction=std::clamp((progress(index)-start.position)/std::max(1.e-6,distance),0.,1.);
    return std::max(0.,elapsed-std::lerp(start.at,crossed?end.at:elapsed,fraction));
}
std::optional<double> Race::lapStamp(std::size_t index,std::size_t lap) const {
    const auto* timer=lapTimer(index);
    if (timer && lap<timer->validLaps_.size() && timer->validLaps_[lap]>=0) return timer->validLaps_[lap];
    return {};
}
std::optional<double> Race::forwardLine(std::size_t index) const {
    const auto* timer=lapTimer(index);
    return timer && timer->raceClock_==elapsed ? timer->forwardLine_ : std::nullopt;
}
Race& Race::operator=(Race&&) noexcept = default;

bool Race::neuralSample(std::size_t index, brain::Inputs& observation, brain::Outputs& intent) const
{
    if (gridDrivers_) {
        const auto& p=gridDrivers_->pilot(index);
        if (!p.intentValid) return false;
        observation=p.sensors;
        intent=p.intent;
        return true;
    }
    if (!model_ || pilots_.empty() || !pilots_.at(index).samples) return false;
    const auto& p = pilots_[index];
    observation = p.observation;
    intent = p.intent;
    return true;
}

Race::Race(const std::vector<Node>& nodes, int count, int laps, DriverModel model, RaceSettings settings)
    : nodes_(nodes), settings_(std::move(settings)), model_(std::move(model)), laps_(laps)
{
    if (count < 1 || count > static_cast<int>(grid.size()) || nodes.size() < 3)
        throw std::invalid_argument("Race requires a circuit and between one and 26 cars.");

    segments_.reserve(nodes.size());
    for (std::size_t i = 0; i < nodes.size(); ++i) {
        const auto& a = nodes[i];
        const auto& b = nodes[(i + 1) % nodes.size()];
        const double dx = static_cast<double>(b.x) - a.x;
        const double dy = static_cast<double>(b.y) - a.y;
        const double length = std::hypot(dx, dy);
        if (!std::isfinite(length) || length < 0.001 || !std::isfinite(a.z)
            || !std::isfinite(a.left) || !std::isfinite(a.right) || a.left < .88 || a.right < .88)
            throw std::invalid_argument("Circuit samples need finite coordinates, distinct points and usable widths.");
        segments_.push_back({length_, length, dx / length, dy / length});
        length_ += length;
    }

    cars.resize(count);
    if (!settings_.track && !settings_.pack && model_ && model_->adelaide
        && model_->adelaide->route.size()==nodes_.size()) {
        const auto& coordinates=model_->adelaide->route;
        for (std::size_t i=0;i<nodes_.size();++i)
            if (std::hypot(nodes_[i].x-coordinates[i][0],nodes_[i].y-coordinates[i][1])>.005)
                throw std::invalid_argument("Adelaide asset pack and road model are from different surveys.");
        settings_.track=model_->adelaide;
    }
    if (settings_.track && !settings_.track->route.empty() && settings_.track->route.size()!=nodes_.size())
        throw std::invalid_argument("Road probe centreline differs from the physics circuit.");
    drivers_.resize(count);
    if (settings_.pack) {
        pack_=std::make_unique<drivers::Pack>(nodes_,model_,settings_);
        if (settings_.grid.empty()) {
            settings_.grid.resize(count);
            std::iota(settings_.grid.begin(),settings_.grid.end(),7);
        }
    } else if (count==26 && model_ && model_->controls && model_->controls->stations==nodes.size()
        && (settings_.entries.empty() || settings_.entries.front().df89)) {
        gridDrivers_=std::make_unique<drivers::Field>(nodes_,model_,settings_);
        if (settings_.grid.empty()) settings_.grid.assign(grid.begin(),grid.end());
    } else if (model_) pilots_.resize(count);
    if (!settings_.entries.empty() && settings_.entries.size()!=cars.size())
        throw std::invalid_argument("Each entry must have a vehicle specification.");
    if (!(settings_.roadHalfWidth>0 && std::isfinite(settings_.roadHalfWidth)))
        throw std::invalid_argument("Invalid road width.");
    if (!settings_.grid.empty()) {
        if (settings_.grid.size()!=cars.size()) throw std::invalid_argument("Grid size differs from field.");
        auto sorted=settings_.grid;
        std::sort(sorted.begin(),sorted.end());
        for (int i=0;i<count;++i)
            if (sorted[i]!=7+i) throw std::invalid_argument("Grid requires each car number exactly once.");
    }
    vehicles_.reserve(count);
    buildKerbs();
    inputs_.resize(count);
    order_.resize(count);
    buildPace();
    reset();
}

std::size_t Race::wrap(std::ptrdiff_t index) const
{
    const auto size = static_cast<std::ptrdiff_t>(nodes_.size());
    index %= size;
    return static_cast<std::size_t>(index < 0 ? index + size : index);
}

double Race::wrapDistance(double distance) const
{
    const double wrapped = std::fmod(distance, length_);
    return wrapped < 0.0 ? wrapped + length_ : wrapped;
}

Race::RoadPoint Race::roadPoint(std::size_t index, double along) const
{
    const auto& segment = segments_[index];
    const auto& a = nodes_[index];
    const auto& b = nodes_[(index + 1) % nodes_.size()];
    const double fraction = along / segment.length;
    return {index, segment.start + along, a.x + along * segment.dx, a.y + along * segment.dy,
            std::lerp<double>(a.z, b.z, fraction), std::lerp<double>(a.left, b.left, fraction),
            std::lerp<double>(a.right, b.right, fraction), segment.dx, segment.dy};
}

Race::RoadPoint Race::sample(double distance) const
{
    distance = wrapDistance(distance);
    const auto next = std::upper_bound(segments_.begin(), segments_.end(), distance,
                                      [](double at, const Segment& segment) { return at < segment.start; });
    const auto index = static_cast<std::size_t>(next - segments_.begin() - 1);
    return roadPoint(index, distance - segments_[index].start);
}

Race::RoadPoint Race::project(const Car& car, std::size_t hint) const
{
    double nearest = std::numeric_limits<double>::infinity();
    double bestAlong = 0.0;
    std::size_t best = hint;
    // Track a local section even when two stretches of road run alongside each other.
    for (int turn = -8; turn <= 8; ++turn) {
        const auto index = wrap(static_cast<std::ptrdiff_t>(hint) + turn);
        const auto& node = nodes_[index];
        const auto& segment = segments_[index];
        const double dx = car.x - node.x;
        const double dy = car.y - node.y;
        const double along = std::clamp(dx * segment.dx + dy * segment.dy, 0.0, segment.length);
        const double squared = distanceSquared(dx - along * segment.dx, dy - along * segment.dy);
        if (squared < nearest) {
            nearest = squared;
            best = index;
            bestAlong = along;
        }
    }
    return roadPoint(best, bestAlong);
}

double Race::Kerb::rise(double px, double py) const
{
    const double u=px-x, v=py-y;
    const double end=.76-std::abs(u*dx+v*dy), offset=side*(v*dx-u*dy);
    const double edge=std::min(offset,1.05-offset);
    if (end<=0 || edge<=0) return 0.;
    auto ramp=[](double t) { t=std::min(1.,t); return t*t*(3-2*t); };
    return .020*ramp(edge/.38)*ramp(end/.16);
}

void Race::buildKerbs()
{
    // Adelaide's road has authored height data. Other GP1 venues use
    // smooth 20 mm ramps only on the inside of qualifying bends.
    if (!settings_.kerbs) return;
    kerbs_.resize(nodes_.size());
    auto tangent=[&](double at) {
        const auto a=sample(at-4.8), b=sample(at+4.8);
        const double n=std::max(1e-8,std::hypot(b.x-a.x,b.y-a.y));
        return std::pair{(b.x-a.x)/n,(b.y-a.y)/n};
    };
    for (double at=0;at<length_;at+=1.2) {
        const auto [ax,ay]=tangent(at-8.4);
        const auto [bx,by]=tangent(at+8.4);
        const double bend=ax*by-bx*ay;
        if (std::abs(bend)<.15) continue;
        const auto p=sample(at);
        const double side=bend>0 ? 1 : -1;
        if ((bend>0 ? p.right : p.left)<settings_.roadHalfWidth+.4) continue;
        const auto [dx,dy]=tangent(at);
        const double lateral=side*(settings_.roadHalfWidth-.5);
        Kerb k{p.x-lateral*dy,p.y+lateral*dx,dx,dy,side};
        for (int j=-4;j<=4;++j) kerbs_[wrap(std::ptrdiff_t(p.segment)+j)].push_back(k);
    }
}

WheelRoad Race::ground(std::size_t index, double forward, double across, double c, double s) const
{
    const auto& car=cars[index];
    const auto& d=drivers_[index];
    const auto& dir=segments_[d.segment];
    const double dx=c*forward-s*across, dy=s*forward+c*across;
    if (settings_.track && settings_.track->contact)
        return settings_.track->contact(car.x+dx,car.y+dy,car.z);
    const double at=wrapDistance(car.trackDistance+dx*dir.dx+dy*dir.dy);
    auto j=d.segment;
    // Normal contact patches are at most two one-metre samples away.
    // Preserve the actual course station on crossings and elevation changes.
    for (int n=0;n<8;++n) {
        const double diff=std::remainder(at-segments_[j].start,length_);
        if (diff>=0 && diff<=segments_[j].length) break;
        j=wrap(std::ptrdiff_t(j)+(diff>0 ? 1 : -1));
    }
    const auto& line=segments_[j];
    const double along=std::remainder(at-line.start,length_);
    const auto point=(along>=0 && along<=line.length) ? roadPoint(j,along) : sample(at);
    const double x=car.x+dx, y=car.y+dy;
    const double lateral=point.dx*(y-point.y)-point.dy*(x-point.x);
    WheelRoad probe;
    probe.height=point.z;
    if (lateral>point.right || lateral<-point.left) probe.surface=DrivingSurface::barrier;
    else if (std::abs(lateral)>settings_.roadHalfWidth) probe.surface=DrivingSurface::runoff;
    if (!kerbs_.empty() && probe.surface!=DrivingSurface::barrier)
        for (const auto& k:kerbs_[point.segment]) probe.bump=std::max(probe.bump,k.rise(x,y));
    return probe;
}

void Race::buildPace()
{
    for (auto& segment : segments_) {
        const double at = segment.start;
        const auto a = sample(at - 7.0);
        const auto b = sample(at);
        const auto c = sample(at + 7.0);
        const double headingIn = std::atan2(b.y - a.y, b.x - a.x);
        const double headingOut = std::atan2(c.y - b.y, c.x - b.x);
        const double curve = std::abs(std::remainder(headingOut - headingIn, 2.0 * pi)) / 7.0;
        const double lateral = 11.0;
        segment.paceSquared = std::min(maxPace * maxPace, lateral / std::max(curve - 0.0016, 0.0001));
    }
    double next = segments_.front().paceSquared;
    for (int pass = 0; pass < 2; ++pass) {
        for (auto it = segments_.rbegin(); it != segments_.rend(); ++it) {
            it->paceSquared = std::min(it->paceSquared, next + 2.0 * 12.0 * it->length);
            next = it->paceSquared;
        }
    }
}

void Race::reset()
{
    elapsed = 0.0;
    ticks_ = decisions_ = 0;
    pairs_.clear();
    timers_.clear();
    if (settings_.track && settings_.track->circuit)
        timers_.assign(cars.size(),CircuitLapTimer(*settings_.track->circuit));
    if (settings_.weather) {
        if (!settings_.track || !settings_.track->circuit)
            throw std::invalid_argument("Live weather requires a mapped circuit.");
        const auto& w=*settings_.weather;
        Forecast forecast(w.sky,settings_.seed,w.laps>0 ? w.laps : std::max(1,laps_),
                          w.lapSeconds>0 ? w.lapSeconds : length_/30.);
        environment_=std::make_unique<Environment>(settings_.track->circuit,std::move(forecast),w.hour);
        if (w.surface) environment_->loadSurface(*w.surface);
    }
    const double separation = std::min(8.0, length_ * 0.48 / cars.size());
    const std::size_t playerSlot = std::min(std::size_t{13}, cars.size() - 1);
    std::vector<drivers::Slot> slots;
    if (pack_ && settings_.pack->rolling.empty())
        slots=drivers::startingGrid(nodes_,settings_.track.get(),int(cars.size()),length_,settings_.pack->duel);
    vehicles_.clear();
    for (std::size_t i = 0; i < cars.size(); ++i) {
        auto& car = cars[i] = {};
        auto& driver = drivers_[i] = {};
        std::size_t slot = i == 0 ? playerSlot : i <= playerSlot ? i - 1 : i;
        car.number = i == 0 ? 7 : grid[slot];
        if (!settings_.grid.empty()) {
            car.number=7+int(i);
            slot=std::size_t(std::find(settings_.grid.begin(),settings_.grid.end(),car.number)-settings_.grid.begin());
        }
        auto spec=settings_.entries.empty() ? (pack_ ? VehicleSetup::club() : VehicleSetup::adelaide(car.number,cars.size()>2))
                                            : settings_.entries[i];
        spec.spec.carNumber=car.number;
        if (settings_.steeringRate) spec.steeringRate=*settings_.steeringRate;
        spec.engine.courseLength=length_;
        spec.engine.raceLaps=std::max(0,laps_);
        if (environment_ && spec.wheels.tyres.mode!=TyreMode::stint) {
            spec.wheels.tyres.mode=TyreMode::stint;
            if (environment_->wet) spec.wheels.tyres.compound=TyreCompound::wet;
        }
        vehicles_.emplace_back(spec,settings_.seed+unsigned(car.number)*0x9e3779b9u,
                               environment_ ? environment_->ambient : settings_.ambient);
        car.redline=static_cast<int>(spec.spec.redlineRpm);
        driver.pace = i == 0 ? 1.015 : 0.946 + 0.0038 * static_cast<double>((i * 11) % 23);
        driver.reaction = i == 0 ? 0.0 : 0.11 + 0.021 * static_cast<double>((i * 13) % 19);
        car.position = static_cast<int>(slot) + 1;
        const double offset = cars.size() == 1 ? 0.0 : slot % 2 == 0 ? -2.0 : 2.0;
        const double progress = -std::min(5.0, length_ * 0.04) - separation * slot;
        place(i, progress, offset);
        if (!spec.df89 && laps_>0 && (!pack_ || (settings_.pack->launch && settings_.pack->rolling.empty()))) {
            LaunchConditions launch;
            launch.seed=settings_.seed;
            launch.driverIndex=int(i);
            launch.lane=slot%2 ? LaunchLane::dirty : LaunchLane::clean;
            launch.explicitPlan=i<2;
            vehicles_.back().engine.prepareLaunch(launch);
        }
        if (pack_) {
            if (!slots.empty()) {
                const auto& start=slots[slot];
                driver.segment=start.station;
                car.heading=start.heading;
                car.x=start.x; car.y=start.y;
                car.offset=driver.lane=start.offset;
            } else {
                const auto& plan=pack_->plan();
                const auto& start=settings_.pack->rolling.at(i);
                driver.segment=plan.wrap(start.station);
                const auto& p=plan.road.points[driver.segment];
                car.heading=std::atan2(p.dy,p.dx);
                car.x=p.x; car.y=p.y; car.offset=driver.lane=0;
                car.speed=plan.limits[driver.segment]*start.speedFraction;
                driver.vx=p.dx*car.speed; driver.vy=p.dy*car.speed;
                car.gear=vehicles_.back().engine.state.gear=car.speed>36 ? 3 : car.speed>25 ? 2 : 1;
            }
            car.z=nodes_[driver.segment].z;
            car.trackDistance=segments_[driver.segment].start;
            driver.progress=car.trackDistance-length_;
        } else if (gridDrivers_) {
            const auto j=wrap(std::ptrdiff_t(progress));
            const auto point=[&](std::size_t k) {
                if (settings_.track && !settings_.track->route.empty()) return settings_.track->route[k];
                return std::array{double(nodes_[k].x),double(nodes_[k].y)};
            };
            const auto origin=point(j),a=point(wrap(std::ptrdiff_t(j)-3)),b=point(wrap(std::ptrdiff_t(j)+3));
            car.heading=std::atan2(b[1]-a[1],b[0]-a[0]);
            car.x=origin[0]-std::sin(car.heading)*offset;
            car.y=origin[1]+std::cos(car.heading)*offset;
            car.trackDistance=segments_[j].start;
            driver.progress=car.trackDistance-length_;
            driver.segment=j;
        }
    }
    if (gridDrivers_) gridDrivers_->reset(cars);
    if (pack_) pack_->reset(cars);
    std::iota(order_.begin(), order_.end(), std::size_t{0});
    if (settings_.live) {
        if (!settings_.track || !settings_.track->circuit) throw std::invalid_argument("Live race needs circuit data.");
        live_=std::make_unique<Live>(*this);
        classify();
    }
}

void Race::place(std::size_t index, double progress, double offset)
{
    inputs_[index]={};
    if (!pilots_.empty()) pilots_[index] = {};
    auto& car = cars[index];
    auto& driver = drivers_[index];
    const auto point = sample(progress);
    const double safeOffset = std::clamp(offset, -point.left + halfWidth, point.right - halfWidth);
    car.x = point.x - point.dy * safeOffset;
    car.y = point.y + point.dx * safeOffset;
    car.z = point.z;
    car.heading = std::atan2(point.dy, point.dx);
    car.trackDistance = point.distance;
    car.offset = safeOffset;
    car.gear = 1;
    auto& vehicle=vehicles_[index];
    vehicle.resetMotion();
    car.rpm = vehicle.engine.spec.idleRpm;
    car.roll=car.pitch=car.rim=0.;
    car.wheelAngles={}; car.rotation={}; car.suspension={};
    car.driverMotion={};
    car.impact = car.speed = car.steer = car.slip = car.gas = car.brake = 0.0;
    driver.segment = point.segment;
    driver.progress = progress;
    driver.vx = driver.vy = driver.yaw = driver.steering = driver.shift = 0.0;
    driver.stalled = driver.pass = driver.avoidance = 0.0;
    driver.lane = safeOffset;
}

void Race::recover(std::size_t index)
{
    if (cars[index].finished || cars[index].retired)
        return;
    auto& driver = drivers_[index];
    const double progress = driver.progress;
    // Rejoin on the same stretch. Keep elapsed time and invalidate this lap's best.
    double offset = 0.0;
    for (std::size_t other = 0; other < cars.size(); ++other) {
        if (other == index)
            continue;
        if (std::abs(std::remainder(drivers_[other].progress - progress, length_)) < 8.0)
            offset = cars[other].offset > 0.0 ? -3.0 : 3.0;
    }
    place(index, progress, offset);
    if (gridDrivers_) gridDrivers_->recover(index,cars[index],ticks_);
    if (pack_) pack_->recover(index,cars[index]);
    ++driver.recoveries;
    driver.lapValid = false;
}

void Race::recover()
{
    recover(seat_);
}

void Race::selectSeat(std::size_t index)
{
    if (index>=cars.size() || (index && !pack_))
        throw std::invalid_argument("No such player seat in this event.");
    seat_=index;
}

void Race::retire(std::size_t index)
{
    retire(index,false);
}

void Race::retire(std::size_t index,bool keepMomentum)
{
    auto& car=cars.at(index);
    if (car.finished || car.retired) return;
    car.retired=true;
    auto& driver=drivers_[index];
    if (!keepMomentum) driver.vx=driver.vy=driver.yaw=car.speed=0;
    car.rpm=car.gas=car.brake=0;
    inputs_[index]={};
    if (gridDrivers_) gridDrivers_->release(index);
    if (pack_) pack_->driver(index).active=false;
    classify();
}

// Each contact carries its own measured demand and available normal load.
void Race::think(std::size_t i)
{
    static_assert(brain::nInputs == 88 && brain::nOutputs == 16);
    auto& p = pilots_[i];
    const auto& car = cars[i];
    const auto& d = drivers_[i];
    const auto& vehicle=vehicles_[i];
    const auto& e=vehicle.engine.spec;
    const auto& motion=vehicle.wheels.state;
    const auto& road = segments_[d.segment];
    const double sn = std::sin(car.heading), cs = std::cos(car.heading);
    const auto id = static_cast<std::size_t>(car.number - 7);
    const unsigned delay = 5 + unsigned(id % 2);
    constexpr double period = tickSeconds * 4;
    auto& x = p.history[p.samples % p.history.size()];
    std::size_t k = 0;
    auto put = [&](double value) { x.at(k++) = static_cast<float>(value); };
    put(car.speed / 80);
    put((d.vy * cs - d.vx * sn) / 4);
    put(d.yaw); put(motion.longitudinalG/2); put(motion.lateralG/2);
    put(vehicle.engine.state.rpm/10500.); put(car.gear/7.);
    put(car.speed/std::max(1.,vehicle.engine.gearSpeed(car.gear))); put(motion.spin); put(car.slip);
    put(car.steer*4); put(d.shift*10);
    put(car.gas); put(car.brake); put(inputs_[i].steer);
    put(motion.roll*12);
    for (const auto& patch : vehicle.forces.contacts) {
        put(vehicle.grounded ? patch.load/3000 : .5);
        put(patch.lateralDemand); put(patch.longitudinalDemand);
        put(patch.bump*40); put(patch.surface==DrivingSurface::runoff);
    }
    const int top=vehicle.engine.gearCount();
    put((vehicle.mass()-577)/3); put((e.powerWatts-460000)/25000);
    put((vehicle.inertia()-720)/45); put((e.load-1)*35);
    put((e.dragCoefficient-.75)*150); put((e.shiftSeconds-.1)*40);
    put(top-6); put((vehicle.engine.gearSpeed(top)-88)/2);
    const auto here = sample(car.trackDistance);
    put(car.offset / 6); put((road.dx * sn - road.dy * cs) * 4);
    put((here.left + car.offset) / 12); put((here.right - car.offset) / 12);
    for (double metres : {10., 30., 65., 120.}) {
        const auto a = sample(car.trackDistance + metres);
        put(road.dx * a.dy - road.dy * a.dx);
        put((a.left + a.right) / 24);
    }
    const double forward = d.vx * road.dx + d.vy * road.dy;
    const double sideways = road.dx * d.vy - road.dy * d.vx;
    // Two leaders, one follower and the closest car on each side.
    struct Rival {
        double gap = 1e6, across = 0, speed = 0, decel = 0, along = 0, side = 0;
        bool present() const { return gap < 1e6; }
    };
    std::array<Rival, 5> rivals{};
    for (std::size_t j = 0; j < cars.size(); ++j) {
        if (j == i) continue;
        const auto& c = cars[j];
        const double gap = std::remainder(c.trackDistance - car.trackDistance, length_);
        if (std::abs(gap) > 100) continue;
        const double across = c.offset - car.offset;
        int slot = std::abs(gap) < 6 && std::abs(across) > 1 ? (across < 0 ? 2 : 3) : (gap < 0 ? 1 : 0);
        if (slot == 0) {
            if (gap >= rivals[0].gap) slot = 4;
            else rivals[4] = rivals[0];
        }
        if (std::abs(gap) >= std::abs(rivals[slot].gap)) continue;
        const auto& other = drivers_[j];
        const auto& lane = segments_[other.segment];
        rivals[slot] = {gap, across, c.speed, -vehicles_[j].wheels.state.longitudinalG / 2,
                        lane.dx * other.vx + lane.dy * other.vy,
                        lane.dx * other.vy - lane.dy * other.vx};
    }
    for (int j = 0; j < 4; ++j) {
        const auto& r = rivals[j];
        put(r.present() ? r.gap / 50 : 0);
        put(r.across / 6); put(r.present() ? (car.speed - r.speed) / 12 : 0);
        put(r.decel);
    }
    const auto& leader = rivals[0];
    const double space = std::max(0.0, leader.gap - 4.1);
    const double speed = std::max(0.0, forward);
    const double ahead = std::max(0.0, leader.along);
    const double closing = speed - ahead;
    const double ttc = closing > 0 ? std::min(1.0, space / (5 * closing)) : 1;
    const double margin = space - speed * delay * period + (ahead * ahead - speed * speed) / 32;
    put(d.lane / 5); put((d.pass > 0) - (d.pass < 0));
    put(1 - ttc); put(std::clamp(1 - space / 15, 0.0, 1.0));
    put(ttc); put(std::clamp(margin / 50, -1.0, 1.0));
    const auto& second = rivals[4];
    put(second.present() ? second.gap / 50 : 0);
    put(second.present() ? (forward - second.along) / 12 : 0); put(second.decel);
    put(rivals[2].present() ? (rivals[2].side - sideways) / 4 : 0);
    put(rivals[3].present() ? (sideways - rivals[3].side) / 4 : 0);

    constexpr double dt = 0.4;
    const auto future = sample(car.trackDistance + dt * forward);
    const double turn = d.yaw * dt;
    const double px = car.x + dt * (std::cos(turn / 2) * d.vx - std::sin(turn / 2) * d.vy);
    const double py = car.y + dt * (std::sin(turn / 2) * d.vx + std::cos(turn / 2) * d.vy);
    const double heading = car.heading + turn - std::atan2(future.dy, future.dx);
    const double centre = future.dx * (py - future.y) - future.dy * (px - future.x) + 0.35 * std::sin(heading);
    const double width = 2.05 * std::abs(std::sin(heading)) + halfWidth * std::abs(std::cos(heading));
    put((future.left + centre - width) / 12); put((future.right - centre - width) / 12);
    put((car.steer - p.previousSteer) / (2 * period));
    put(vehicle.reserve(0)); put(vehicle.reserve(1));
    p.previousSteer = car.steer;
    const auto observed = p.samples - std::min(p.samples, delay);
    p.observation = p.history[observed % p.history.size()];
    p.intent = model_->step(id, p.observation, p.state);
    ++p.samples;
    ++decisions_;
}

Input Race::command(std::size_t index)
{
    const auto& car = cars[index];
    auto& driver = drivers_[index];
    const double speed = car.speed;
    const auto* intent = !pilots_.empty() ? &pilots_[index].intent : nullptr;
    const double blend = intent ? 0.20 * std::clamp(speed / 15, 0.0, 1.0) : 0.0;
    const auto point = sample(car.trackDistance);
    const auto preview = sample(car.trackDistance + 8.0);
    const auto behind = sample(car.trackDistance - 6.0);
    const double paceSquared = std::min(segments_[preview.segment].paceSquared,
                                        segments_[behind.segment].paceSquared + 145.0);
    double targetSpeed = std::min(maxPace, driver.pace * std::sqrt(paceSquared));
    const auto approachPoint = sample(car.trackDistance - 4.0);
    const auto exitPoint = sample(car.trackDistance + 17.0);
    const double turn = std::abs(std::atan2(exitPoint.dy * approachPoint.dx - exitPoint.dx * approachPoint.dy,
                                           exitPoint.dx * approachPoint.dx + exitPoint.dy * approachPoint.dy));
    const bool straight = paceSquared > 35.0 * 35.0 && turn < 0.15;
    const double offCenter = std::max(std::abs(car.offset), std::abs(driver.lane));
    if (!straight && offCenter > 1.4)
        targetSpeed *= std::max(0.83, 1.0 - 0.050 * (offCenter - 1.4));
    double desiredLane = elapsed < 4.0 ? driver.lane : 0.0;
    if (intent && elapsed >= 4.0) {
        // Advice from the trained readout is bounded by the live stopping
        // envelope. A delayed prediction must never override an obstruction.
        desiredLane += 2.0 * blend * (*intent)[advice::line];
        targetSpeed *= 1.0 + blend * (0.04 * (*intent)[advice::risk] - 0.05 * (*intent)[advice::brakeLead]);
    }
    const double sight = std::min(235.0, 27.0 + speed * speed / 15.0);
    double leadDistance = sight;
    std::size_t leader = cars.size();
    const double plannedOffset = std::lerp(car.offset, driver.lane, 0.6);
    for (std::size_t j = 0; j < cars.size(); ++j) {
        if (j == index)
            continue;
        const auto& other = cars[j];
        const double ahead = std::remainder(other.trackDistance - car.trackDistance, length_);
        if (ahead <= 0.10 || ahead >= leadDistance)
            continue;
        const auto& otherDriver = drivers_[j];
        const auto& otherSegment = segments_[otherDriver.segment];
        const double lateralSpeed = otherDriver.vy * otherSegment.dx - otherDriver.vx * otherSegment.dy;
        const double drift = std::clamp(lateralSpeed * 0.45, -4.0, 4.0);
        const double plannedOther = std::lerp(other.offset, otherDriver.lane, 0.6) + drift;
        const double gap = std::min(std::abs(other.offset - car.offset),
                                    std::abs(plannedOther - plannedOffset));
        if (gap < 2.35 + std::min(1.8, 0.19 * std::abs(lateralSpeed))) {
            leader = j;
            leadDistance = ahead;
        }
    }

    if (leader != cars.size()) {
        const auto& other = cars[leader];
        const auto& otherSegment = segments_[drivers_[leader].segment];
        const auto& otherDriver = drivers_[leader];
        const double otherSpeed = std::max(0.0, otherDriver.vx * otherSegment.dx + otherDriver.vy * otherSegment.dy);
        const double left = -std::clamp(point.left - 1.45, 0.0, 3.5);
        const double right = std::clamp(point.right - 1.45, 0.0, 3.5);
        const auto freeLane = [&](double offset) {
            if (std::abs(offset - other.offset) < 2.65)
                return false;
            for (std::size_t j = 0; j < cars.size(); ++j) {
                if (j == index || j == leader)
                    continue;
                const double gap = std::remainder(cars[j].trackDistance - car.trackDistance, length_);
                const double clearance = std::min(std::abs(cars[j].offset - offset),
                                                  std::abs(drivers_[j].lane - offset));
                if (gap > -9.0 && gap < leadDistance + 12.0 && clearance < 2.55)
                    return false;
            }
            return true;
        };
        const double first = car.offset < other.offset ? left : right;
        const double second = first == left ? right : left;
        const bool roomToPass = straight || (otherSpeed < 4.0 && speed < 12.0);
        const double challenge = intent ? 75.0 + 10 * ((*intent)[advice::commit] - (*intent)[advice::abandon]) : 75.0;
        if (driver.pass == 0.0 && elapsed > 3.5 && roomToPass && leadDistance < challenge
            && targetSpeed > otherSpeed + 1.7) {
            if (freeLane(first))
                driver.pass = first;
            else if (freeLane(second))
                driver.pass = second;
        }
        // Leave a speed-dependent gap and brake early enough for a stopped car.
        const double caution = intent ? blend * ((*intent)[advice::gap] + (*intent)[advice::emergency]) : 0;
        const double gapError = leadDistance - (5.5 + 0.26 * otherSpeed + caution);
        const double following = otherSpeed + 0.72 * gapError;
        const double braking = std::sqrt(otherSpeed * otherSpeed + 16.0 * std::max(0.0, gapError));
        targetSpeed = std::min(targetSpeed, std::min(following, braking));
    }
    if (driver.pass != 0.0) {
        bool clear = true;
        for (std::size_t j = 0; j < cars.size(); ++j) {
            if (j == index)
                continue;
            const double gap = std::remainder(cars[j].trackDistance - car.trackDistance, length_);
            if (gap > -10.0 && gap < 13.0 + speed * 0.34 && std::abs(cars[j].offset) < 2.7) {
                clear = false;
                break;
            }
        }
        if (clear && (leader == cars.size() || leadDistance > 75.0))
            driver.pass = 0.0;
    }
    if (driver.pass != 0.0)
        desiredLane = driver.pass;
    // A stopped player can occupy an opponent's chosen passing lane.
    // Plan around the obstruction before braking to a standstill and
    // retain that side until the whole car has cleared the obstacle.
    if (index && elapsed > 4 && (cars[0].speed < 2.0 || driver.avoidance)) {
        const auto& player = cars[0];
        const double gap = std::remainder(player.trackDistance - car.trackDistance, length_);
        if (gap > -9 && gap < std::max(36.0, speed * 2.1)) {
            const double side = std::abs(player.offset) > 1.2 ? -player.offset : car.offset - player.offset;
            desiredLane = side < 0 ? std::min(-2.6, player.offset - 3.0)
                                   : std::max(2.6, player.offset + 3.0);
            driver.pass = std::clamp(desiredLane, -3.6, 3.6);
        }
        if (driver.avoidance && gap>-12 && gap<55) {
            desiredLane=driver.pass=driver.avoidance;
            // Leave space before committing to the bypass, then match the
            // queue until the car ahead has cleared its rear wheels.
            targetSpeed=std::min(targetSpeed,std::sqrt(15*15+15*std::max(0.,gap-16.)));
        }
    }
    if (car.finished)
        targetSpeed *= 0.84;

    driver.lane = approach(driver.lane, desiredLane, tickSeconds * 2.7);
    const double ahead = std::clamp(6.0 + speed * 0.25, 7.0, 26.0);
    const auto target = sample(car.trackDistance + ahead);
    const double offset = std::clamp(driver.lane, -std::max(0.0, target.left - 1.35),
                                    std::max(0.0, target.right - 1.35));
    const double dx = target.x - target.dy * offset - car.x;
    const double dy = target.y + target.dx * offset - car.y;
    const double travelling = std::atan2(driver.vy, driver.vx);
    const double sideSlip = std::remainder(travelling - car.heading, 2.0 * pi);
    const double aim = car.heading + std::clamp(sideSlip, -0.25, 0.25) * std::clamp(speed / 10.0, 0.0, 1.0);
    const double s = std::sin(aim);
    const double c = std::cos(aim);
    const double across = dy * c - dx * s;
    const double steering = std::atan2(2.0 * wheelbase * across, std::max(4.0, distanceSquared(dx, dy)));
    // The original patch signal also measures driven-wheel overspeed. A
    // standing start can saturate it with zero sideways motion.
    const double driftAngle=speed>2 ? std::abs(sideSlip) : 0.;
    if (dx * c + dy * s < 0.0 || driftAngle > 0.40)
        targetSpeed = std::min(targetSpeed, 6.5);

    if (elapsed < driver.reaction)
        return {};
    const double error = targetSpeed - speed;
    const double cornerThrottle = std::clamp(1.0 - 4.5 * std::abs(steering) - 1.8 * driftAngle, 0.16, 1.0);
    const auto& rack=vehicles_[index].rack;
    const double lock=rack.year==1989 && rack.index==1
        ? std::min(Steering::lock(speed),1.5*pi/14) : Steering::lock(speed);
    Input control{std::clamp(0.13 + 0.24 * error, 0.0, cornerThrottle),
                  std::clamp(-0.16 * error, 0.0, 1.0),
                  std::clamp(steering / lock, -1.0, 1.0)};
    if (intent && blend > 0 && !car.finished) {
        const auto& y = *intent;
        control.gas = std::clamp(control.gas + blend * std::clamp(y[advice::gas] - control.gas, -0.4, 0.4),
                                 0.0, control.brake > 0 ? 0.0 : cornerThrottle);
        if (control.brake > 0 && error > -4)
            control.brake += blend * std::clamp(y[advice::brake] - control.brake, -0.25, 0.25);
        control.steer += blend * std::clamp(y[advice::steer] - control.steer, -0.1, 0.1);
        control.brake = std::clamp(control.brake, 0.0, 1.0);
    }
    return control;
}

Input Race::avoidObstruction(std::size_t i,Input ai,bool human)
{
    if (!i || !human || elapsed<4 || cars[0].finished) {
        drivers_[i].avoidance=0;
        return ai;
    }
    auto& d=drivers_[i];
    const auto& player=cars[0];
    const auto& car=cars[i];
    const double gap=std::remainder(player.trackDistance-car.trackDistance,length_);
    const double pace=std::sqrt(segments_[drivers_[0].segment].paceSquared);
    const bool blocked=player.speed<3 || (player.brake>.65 && player.speed<pace*.80);
    const double sight=std::clamp(45+car.speed*car.speed/17,75.,225.);
    if (gap<-15 || gap>sight+10 || (!blocked && player.speed>pace*.85)) {
        d.avoidance=d.pass=0;
        return ai;
    }
    if (!d.avoidance && blocked && gap>0 && gap<sight) {
        d.avoidance=player.offset<0 ? std::max(2.6,player.offset+3.2) : std::min(-2.6,player.offset-3.2);
        d.lane=car.offset;
        gridDrivers_->release(i);
    }
    if (!d.avoidance) return ai;
    return command(i);
}

void Race::advance(std::size_t index)
{
    advance(index,elapsed);
}

void Race::advance(std::size_t index,double eventTime)
{
    auto& car=cars[index];
    auto& driver=drivers_[index];
    auto& vehicle=vehicles_[index];
    const auto& in=inputs_[index];
    const double c=std::cos(car.heading), s=std::sin(car.heading);
    VehicleStep step;
    step.heading=car.heading;
    step.steering=in.steer;
    step.power.raceSeconds=eventTime;
    step.power.throttle=in.gas;
    step.power.brake=in.brake;
    step.power.shift=in.shift;
    step.power.requestedGear=in.requestedGear;
    step.power.autoGearbox=in.automatic;
    if (pack_) {
        auto& pilot=pack_->driver(index);
        step.power.driverRisk=pilot.risk;
        step.power.pace=pilot.runPace;
        step.contact.pace=TyrePace(pilot.runPace);
        step.power.fatigue=pilot.fatigue;
        step.power.driverExperience=pilot.experience;
        step.armFatigue=pilot.armFatigue;
    }
    step.power.ambient=environment_ ? environment_->ambient : settings_.ambient;
    if (environment_) {
        step.power.rain=environment_->rainAt(car.x,car.y);
        step.contact.useLocalClimate=true;
        step.contact.brakeWater=environment_->waterAt(car.x,car.y)+.55*step.power.rain;
    }
    step.contact.circuitLength=length_;
    step.contact.inPitLane=driver.inLane;
    step.power.suspendStint=car.finished || car.retired;
    step.contact.brakeFailures=step.contact.tyreFailures=vehicle.engine.setup().failures;
    for (std::size_t k=0;k<4;++k) {
        step.contact.road[k]=ground(index,wheelLongitudinal[k],wheelLateral[k],c,s);
        if (environment_) {
            const auto x=car.x+c*wheelLongitudinal[k]-s*wheelLateral[k];
            const auto y=car.y+s*wheelLongitudinal[k]+c*wheelLateral[k];
            environment_->sample(step.contact.road[k],x,y,car.pickup[k]);
        }
    }
    if (vehicle.setup.floor.active)
        step.podBump=std::max(std::abs(ground(index,0,-.72,c,s).bump),std::abs(ground(index,0,.72,c,s).bump));
    if (live_) live_->prepare(*this,index,step);
    vehicle.advance(step,driver.vx,driver.vy,driver.yaw);
    driver.shift=vehicle.engine.state.shift;
    driver.steering=vehicle.rack.demand;
    car.gas=step.power.throttle; car.brake=step.power.brake;
    car.steer=vehicle.rack.angle(); car.rim=vehicle.rack.rim;
    if ((vehicle.setup.df89 || vehicle.engine.spec.year==1989) && car.gear!=vehicle.power.gear)
        car.driverMotion.shift.changed(car.gear,vehicle.power.gear,vehicle.engine.hasPaddles());
    car.rpm=vehicle.power.rpm; car.gear=vehicle.power.gear;
    const auto& motion=vehicle.wheels.state;
    car.spin=motion.wheelSpin; car.slip=motion.slip;
    car.pitch=motion.pitch; car.roll=motion.roll;
    for (std::size_t k=0;k<4;++k) {
        const auto& patch=vehicle.forces.contacts[k];
        car.wheelAngles[k]=patch.steer; car.rotation[k]=patch.rotation;
        car.suspension[k]=motion.suspension.travel[k]*.001;
        car.brakeGlow[k]=motion.brakes[k].glow;
    }
    if (!timers_.empty()) {
        const double vx=driver.vx,vy=driver.vy,heading=car.heading;
        collision::move(*settings_.track->circuit,{car,driver.vx,driver.vy,driver.yaw,vehicle.mass(),vehicle.inertia()});
        if (vehicle.setup.df89 && car.wallContact)
            car.driverMotion.neck.impulse(heading,driver.vx-vx,driver.vy-vy);
    } else {
        car.x+=driver.vx*tickSeconds;
        car.y+=driver.vy*tickSeconds;
        car.heading=std::remainder(car.heading+driver.yaw*tickSeconds,2*pi);
    }
}
void Race::collide(std::size_t a,std::size_t b)
{
    auto& first=cars[a];
    auto& second=cars[b];
    auto& left=drivers_[a];
    auto& right=drivers_[b];
    const bool poseA=vehicles_[a].setup.df89,poseB=vehicles_[b].setup.df89;
    if (std::abs(first.z-second.z)<.85 && first.speed>4 && second.speed>4 &&
        ((poseA && first.driverMotion.neck.canGlance()) || (poseB && second.driverMotion.neck.canGlance())) &&
        std::cos(first.heading-second.heading)>.8) {
        auto glance=[](Car& subject,const Car& other) {
            const double x=other.x-subject.x,y=other.y-subject.y;
            const double c=std::cos(subject.heading),s=std::sin(subject.heading);
            subject.driverMotion.neck.alongside(c*x+s*y,c*y-s*x);
        };
        if (poseA) glance(first,second);
        if (poseB) glance(second,first);
    }
    const double avx=left.vx,avy=left.vy,bvx=right.vx,bvy=right.vy;
    const auto body=[&](std::size_t i) {
        auto& d=drivers_[i];
        const auto& v=vehicles_[i];
        return collision::Body{cars[i],d.vx,d.vy,d.yaw,v.mass(),v.inertia()};
    };
    if (collision::resolve(timers_.empty() ? nullptr : settings_.track->circuit.get(),body(a),body(b))) {
        first.driverMotion.contact(elapsed);
        second.driverMotion.contact(elapsed);
        if (poseA) first.driverMotion.neck.impulse(first.heading,left.vx-avx,left.vy-avy);
        if (poseB) second.driverMotion.neck.impulse(second.heading,right.vx-bvx,right.vy-bvy);
        pairs_.emplace_back(std::min(a,b),std::max(a,b));
    }
}

void Race::poseDriver(std::size_t index)
{
    const auto& vehicle=vehicles_[index];
    if (!vehicle.setup.df89 && vehicle.engine.spec.year!=1989) return;
    auto& car=cars[index];
    const auto& driver=drivers_[index];
    auto& pose=car.driverMotion;
    const auto& engine=vehicle.engine.state;
    const auto& clutch=engine.clutch;
    pose.pedals.advance(float(tickSeconds),float(car.gas),float(car.brake),!vehicle.engine.hasPaddles(),car.gear,
                        engine.shift>0,clutch.active,float(clutch.engagement),clutch.stalled,
                        clutch.failure!=PowertrainFault::none);
    const auto& forces=vehicle.forces;
    float rough=0;
    bool puncture=false;
    for (const auto& contact:forces.contacts) {
        if (contact.surface!=DrivingSurface::road) rough+=.25f;
        puncture|=contact.flat;
    }
    const float rev=vehicle.power.failure==PowertrainFault::none
        ? std::clamp(float(car.rpm/car.redline),0.f,1.f):0.f;
    const bool guided=driver.guided;
    if (vehicle.setup.df89) {
        pose.neck.advance(float(tickSeconds),car.speed,car.steer,driver.yaw,
                          guided ? 0.:forces.longitudinalG,guided ? 0.:forces.lateralG,
                          guided ? 0.:forces.bumpStep,rev,rough,puncture);
        pose.head=pose.neck.pose(car.number);
    }
    pose.shift.advance(float(tickSeconds),car.gear,engine.shift>0);
    adelaide::DriverExposure e;
    e.dt=tickSeconds;
    e.metres=std::hypot(driver.vx,driver.vy)*tickSeconds;
    e.speed=driver.vx*std::cos(car.heading)+driver.vy*std::sin(car.heading);
    if (environment_)
        e.wet=std::clamp(environment_->waterAt(car.x,car.y)+.55*environment_->rainAt(car.x,car.y),0.,1.);
    e.slip=car.slip;
    e.pickup=*std::max_element(car.pickup.begin(),car.pickup.end());
    for (unsigned i=0;i<4;++i) if (forces.contacts[i].surface==DrivingSurface::runoff)
        ++(i%2?e.looseRight:e.looseLeft);
    e.brake=car.brake;e.steer=car.steer;e.yaw=driver.yaw;e.lateralG=forces.lateralG;
    e.freeHand=car.gear>=3 && (car.gear>=vehicle.engine.spec.gears || e.speed<.79*vehicle.engine.gearSpeed(car.gear)) &&
               !engine.shift && !pose.shift.reach() && !pose.shift.finger(0) && !pose.shift.finger(1);
    pose.grime.advance(e);
    pose.visor.advance(e);
}
void Race::updateRoad(std::size_t index)
{
    auto& car = cars[index];
    auto& driver = drivers_[index];
    auto point = project(car, driver.segment);
    if (driver.guided && settings_.track && settings_.track->circuit && settings_.track->circuit->originalPeriod()) {
        // A long curving branch can bypass several corners. Keep progress
        // on its corresponding lap section until the actual merge point.
        const auto& lane=*settings_.track->circuit->period;
        const auto u=lane.nearest({car.x,car.y}).x;
        point=sample(lane.station(u));
    }
    double offset = (car.y - point.y) * point.dx - (car.x - point.x) * point.dy;
    const double c = std::cos(car.heading);
    const double s = std::sin(car.heading);
    const double width = halfWidth * std::abs(c * point.dx + s * point.dy)
                         + halfLength * std::abs(s * point.dx - c * point.dy);
    const double target = std::clamp(offset, -point.left + std::min(width, point.left),
                                    point.right - std::min(width, point.right));
    if (timers_.empty() && offset != target) {
        car.touching=true;
        const double sign = offset > target ? 1.0 : -1.0;
        const double nx = -point.dy * sign;
        const double ny = point.dx * sign;
        const double push = std::abs(offset - target) + 0.012;
        car.x -= nx * push;
        car.y -= ny * push;
        const double closing = driver.vx * nx + driver.vy * ny;
        if (closing > 0.0) {
            const double scrape = std::clamp(1.0 - 0.022 * closing, 0.63, 0.99);
            driver.vx = (driver.vx - 1.18 * closing * nx) * scrape;
            driver.vy = (driver.vy - 1.18 * closing * ny) * scrape;
            driver.yaw *= 0.65;
            car.impact = std::max(car.impact, closing);
        }
        point = project(car, point.segment);
        offset = (car.y - point.y) * point.dx - (car.x - point.x) * point.dy;
    }
    driver.segment = point.segment;
    car.z = timers_.empty() ? point.z : settings_.track->circuit->drivingHeight(car.x,car.y,car.z);
    car.speed = std::hypot(driver.vx, driver.vy);
    car.offset = offset;
    const double distance = wrapDistance(point.distance);
    const double delta = std::remainder(distance - car.trackDistance, length_);
    car.trackDistance = distance;
    if (car.finished)
        return;

    const double previous = driver.progress;
    driver.progress += delta;
    if (!timers_.empty()) {
        auto& timer=timers_[index];
        using Event=CircuitLapTimer::Event;
        timer.raceClock_=elapsed;timer.progress_=previous;timer.travel_=delta;
        CircuitPoint from{driver.oldX,driver.oldY},to{car.x,car.y};
        auto level=car.z;
        const auto& circuit=*settings_.track->circuit;
        if (offset>7 && offset<31 && circuit.originalSuzuka() &&
            (driver.guided || (circuit.surfaceAt(car.x,car.y,car.z)==DrivingSurface::road &&
                               !circuit.racingSurfaceAt(car.x,car.y,car.z)))) {
            // The pit lane has parallel timing loops on the straight.
            // Project only the paved branch onto those gates. Never widen
            // a racing checkpoint across the grass or the pit wall.
            const auto& start=circuit.gates.front();
            auto station=[&](CircuitPoint p){return start.forward.dot(p-start.center);};
            const auto s=station(to);
            if (s>=-300 && s<=275) {
                from=start.center+start.forward*station(from);
                to=start.center+start.forward*s;
                level=circuit.heightAt(to.x,to.y);
            }
        }
        const auto event=timer.step(from,to,tickSeconds,level);
        if (event==Event::invalid) { ++car.invalidLaps; driver.lapValid=false; }
        if (event==Event::start) driver.lapValid=true;
        driver.timed=timer.active;
        if (event==Event::lap || event==Event::best) {
            car.last=*timer.last;
            if (driver.lapValid && (!car.best || car.last<car.best)) car.best=car.last;
            driver.lapStart=elapsed-timer.elapsed;
            driver.lapValid=true;
            if (laps_>0 && int(timer.laps)>=laps_) {
                car.finished=true;
                driver.finishTime=driver.lapStart;
                car.lapTime=car.last;
                return;
            }
            car.lap=int(timer.laps)+1;
        }
        car.lapTime=timer.elapsed;
        return;
    }
    if (!driver.timed && previous < 0.0 && driver.progress >= 0.0) {
        driver.timed = true;
        if (cars.size() == 1)
            driver.lapStart = elapsed - tickSeconds * driver.progress / delta;
        driver.lapValid = true;
    }

    const double lapOrigin = (car.lap - 1) * length_;
    const double gate = lapOrigin + driver.checkpoint * length_ / checkpoints;
    if (driver.timed && previous < gate && driver.progress >= gate) {
        if (driver.checkpoint < checkpoints) {
            ++driver.checkpoint;
        } else {
            const double crossing = elapsed - tickSeconds * (driver.progress - gate) / delta;
            car.last = crossing - driver.lapStart;
            if (driver.lapValid && (car.best == 0.0 || car.last < car.best))
                car.best = car.last;
            if (laps_ > 0 && car.lap >= laps_) {
                car.finished = true;
                driver.finishTime = crossing;
                car.lapTime = car.last;
                return;
            }
            ++car.lap;
            driver.checkpoint = 1;
            driver.lapStart = crossing;
            driver.lapValid = true;
        }
    }
    if (driver.timed || cars.size() > 1)
        car.lapTime = elapsed - driver.lapStart;
}

void Race::classify()
{
    if (cars.size() == 1)
        return;
    std::array<std::size_t,26> old{};
    if (live_) std::copy(order_.begin(),order_.end(),old.begin());
    std::sort(order_.begin(), order_.end(), [this](std::size_t a, std::size_t b) {
        if (live_ && cars[a].retired && cars[b].retired) {
            const auto& field=live_->entries;
            const bool dqA=field[a].reason=="Disqualified",dqB=field[b].reason=="Disqualified";
            if (dqA!=dqB) return !dqA;
        }
        if (cars[a].retired!=cars[b].retired) return !cars[a].retired;
        if (cars[a].finished != cars[b].finished)
            return cars[a].finished;
        if (cars[a].finished && cars[a].lap!=cars[b].lap)
            return cars[a].lap>cars[b].lap;
        if (cars[a].finished && drivers_[a].finishTime != drivers_[b].finishTime)
            return drivers_[a].finishTime < drivers_[b].finishTime;
        if (drivers_[a].progress != drivers_[b].progress)
            return drivers_[a].progress > drivers_[b].progress;
        return a < b;
    });
    if (live_) live_->director.hold(order_,std::span{old}.first(order_.size()),*this);
    for (std::size_t i = 0; i < order_.size(); ++i)
        cars[order_[i]].position = static_cast<int>(i) + 1;
}

void Race::step(Input input, bool autopilot)
{
    step(input,autopilot,{});
}
void Race::step(Input input, bool autopilot,const Response& response)
{
    if (live_) live_->begin(*this);
    drivers::LineSurface line;
    if (environment_) {
        if (ticks_%30==0) environment_->update(elapsed);
        if (ticks_%120==0) {
            environment_->updateClimate(elapsed);
            for (auto& v:vehicles_) v.engine.state.clutch.ambient=environment_->ambient;
        }
        if (ticks_%4==0) {
            auto* env=environment_.get();
            line.grip=[env](double x,double y) { return env->gripAt(x,y); };
            if (env->enabled()) line.water=[env](double x,double y) { return env->waterAt(x,y); };
            line.wet=env->wet;
        }
    }
    if (pack_) {
        for (std::size_t i=0;i<cars.size();++i) {
            const auto& d=drivers_[i];
            pack_->capture(i,cars[i],d.vx,d.vy,d.yaw,d.progress,!cars[i].finished && !cars[i].retired && !d.held && !d.inLane);
        }
        std::array<double,26> normalPace{};
        if (live_) for (std::size_t i=0;i<cars.size();++i) {
            auto& pace=pack_->driver(i).team.pace;
            normalPace[i]=pace;
            pace*=live_->entries[i].health.pace;
        }
        decisions_+=pack_->decide(ticks_,cars,vehicles_,!autopilot,environment_ ? &line : nullptr,seat_);
        if (live_) for (std::size_t i=0;i<cars.size();++i) pack_->driver(i).team.pace=normalPace[i];
    } else if (gridDrivers_) {
        for (std::size_t i=0;i<cars.size();++i) {
            const auto& d=drivers_[i];
            gridDrivers_->capture(i,ticks_,cars[i],vehicles_[i],d.vx,d.vy,d.yaw,inputs_[i],!cars[i].retired);
        }
        if (ticks_%4==0) {
            gridDrivers_->decide(ticks_,vehicles_);
            if (settings_.recurrent) decisions_+=unsigned(cars.size());
        }
    } else if (model_ && ticks_ % 4 == 0) {
        // All 26 read the same instant before any driver changes lane or moves.
        for (std::size_t i = 0; i < cars.size(); ++i) {
            if (!cars[i].finished) think(i);
        }
    }
    ++ticks_;
    elapsed += tickSeconds;
    const auto pedal = [](double value) { return std::isfinite(value) ? std::clamp(value, 0.0, 1.0) : 0.0; };
    input.gas=pedal(input.gas);
    input.brake=pedal(input.brake);
    input.steer=std::isfinite(input.steer) ? std::clamp(input.steer,-1.,1.) : 0.;
    input.shift=std::clamp(input.shift,-1,1);
    if (!autopilot && !cars[seat_].finished) {
        drivers_[seat_].lane = cars[seat_].offset;
        drivers_[seat_].pass = 0.0;
    }
    for (std::size_t i = 0; i < cars.size(); ++i) {
        if (cars[i].retired) continue;
        const auto ai=gridDrivers_ ? gridDrivers_->advance(i,ticks_-1) : Input{};
        if (i==seat_ && !autopilot && !cars[i].finished) {
            inputs_[i]=input;
            if (pack_) pack_->driver(i).control=input;
        } else if (pack_) inputs_[i]=cars[i].finished ? Input{0.,.4} : pack_->driver(i).control;
        else inputs_[i]=gridDrivers_ ? avoidObstruction(i,ai,!autopilot) : command(i);
        if (response && (i!=seat_ || autopilot) && !cars[i].finished && !drivers_[i].held && !drivers_[i].inLane)
            inputs_[i]=response(i,inputs_[i]);
    }
    physics(autopilot,settings_.recoverStalled && !live_);
}

void Race::physics(bool autopilot,bool allowRecovery)
{
    physics(autopilot,allowRecovery,false);
}

void Race::physics(bool autopilot,bool allowRecovery,bool keepRetiredCars)
{
    pairs_.clear();
    for (std::size_t i=0;i<cars.size();++i) {
        auto& c=cars[i];
        c.impact=c.wallImpact=c.impactAlong=c.impactAcross=c.scrape=0;
        c.touching=c.wallContact=c.impactFromWall=false;
        auto& d=drivers_[i];
        d.oldX=c.x; d.oldY=c.y;
        if (d.held || (pack_ && c.finished)) continue;
        if (c.retired) {
            if (!keepRetiredCars || (live_ && live_->entries[i].recovered)) continue;
            // Research wrecks retain their last impulse but receive no driver commands.
            if (d.vx*d.vx+d.vy*d.vy>.01 || std::abs(d.yaw)>.06) {
                inputs_[i]={0.,1.,0.,0,false,{}};
                advance(i);
                c.rpm=0.;
            } else d.vx=d.vy=d.yaw=0.;
            continue;
        }
        if (d.guided) {
            c.x=d.guideX; c.y=d.guideY; c.heading=d.guideHeading;
            d.vx=d.guideSpeed*std::cos(c.heading);
            d.vy=d.guideSpeed*std::sin(c.heading);
            c.speed=d.guideSpeed; d.yaw=0; c.gas=c.brake=c.steer=c.rim=0;
            for (double& angle:c.rotation) angle+=tickSeconds*c.speed/.31;
        } else if (!(live_ && live_->director.guide(*this,*live_,i))) advance(i);
    }
    if (environment_ && ticks_%4==0) {
        for (std::size_t i=0;i<cars.size();++i) if (!cars[i].finished && !cars[i].retired && !drivers_[i].held && !drivers_[i].guided) {
            const auto& d=drivers_[i];
            environment_->pass(cars[i],std::hypot(d.vx,d.vy),vehicles_[i].wheels.setup.tyres.compound,
                               vehicles_[i].forces,cars[i].pickup);
        }
    }
    std::array<std::size_t,26> bodies{};
    std::size_t count=0;
    for (std::size_t i=0;i<cars.size();++i)
        if ((!cars[i].retired || (keepRetiredCars && !(live_ && live_->entries[i].recovered))) &&
            !drivers_[i].held && !drivers_[i].guided &&
            (!pack_ || !cars[i].finished)) bodies[count++]=i;
    if (gridDrivers_) std::sort(bodies.begin(),bodies.begin()+count,[&](auto a,auto b){
        return cars[a].x==cars[b].x ? a<b : cars[a].x<cars[b].x;
    });
    for (std::size_t a=0;a<count;++a)
        for (std::size_t b=a+1;b<count;++b) {
            const auto i=bodies[a],j=bodies[b];
            if (gridDrivers_ && cars[j].x-cars[i].x>5.2) break;
            if (std::abs(cars[j].y-cars[i].y)<=5.2) collide(i,j);
        }
    if (live_) live_->contactsAfterMovement(*this,keepRetiredCars);
    for (std::size_t i = 0; i < cars.size(); ++i) {
        if (cars[i].retired) {
            if (keepRetiredCars) {
                auto& c=cars[i];
                const auto& d=drivers_[i];
                c.speed=std::hypot(d.vx,d.vy);
                if (!timers_.empty() && (c.x!=d.oldX || c.y!=d.oldY))
                    c.z=settings_.track->circuit->drivingHeight(c.x,c.y,c.z);
            }
            continue;
        }
        if (drivers_[i].held || (pack_ && cars[i].finished)) continue;
        updateRoad(i);
        poseDriver(i);
        if (allowRecovery && !pack_ && (i != 0 || autopilot)) {
            auto& stalled = drivers_[i].stalled;
            const auto& car = cars[i];
            const bool blocked = !autopilot && elapsed > 5 && cars[0].speed < 2.0
                && std::abs(std::remainder(cars[0].trackDistance - car.trackDistance, length_)) < 50;
            stalled = car.speed < 2.2 && (blocked || inputs_[i].gas > 0.3 || std::abs(car.offset) > 4.0)
                          ? stalled + tickSeconds : 0.0;
            if (stalled > 3.5)
                recover(i);
        }
    }
    if (live_) live_->finishStep(*this,autopilot);
    classify();
    if (environment_ && environment_->water>0) {
        for (std::size_t i=0;i<cars.size();++i) if (!cars[i].finished && !cars[i].retired && !drivers_[i].held && !drivers_[i].guided) {
            const auto& d=drivers_[i];
            const auto& car=cars[i];
            environment_->displace(car,d.vx*std::cos(car.heading)+d.vy*std::sin(car.heading));
        }
    }
    if (pack_) for (std::size_t i=0;i<cars.size();++i) {
        if ((i==seat_ && !autopilot) || drivers_[i].held || drivers_[i].inLane) continue;
        const auto& d=drivers_[i];
        int gain=0;
        if (!cars[i].finished && cars[i].position!=pack_->driver(i).place)
            for (std::size_t j=0;j<cars.size();++j)
                if (j!=i && !cars[j].finished && pack_->driver(j).active)
                    gain+=(pack_->driver(j).place<pack_->driver(i).place)-(cars[j].position<cars[i].position);
        pack_->record(i,cars[i],d.vx,d.vy,cars[i].touching,gain);
    }
}

} // namespace df
