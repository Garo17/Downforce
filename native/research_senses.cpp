#include "research_senses.hpp"

#include <numeric>

namespace df::research::sensing {

void Frame::sort()
{
    Actor::Order positions{};
    std::array<double, driversCount> progress{};
    int count = 0;
    for (int i = 0; i < driversCount; ++i) {
        ahead[i] = behind[i] = i;
        if (excludeRemoved && cars[i].removed) continue;
        positions[count++] = i;
        const double value = std::fmod(cars[i].progress, courseMetres);
        progress[i] = value < 0. ? value + courseMetres : value;
    }
    // A retired car still blocks the road until it is actually removed.
    std::stable_sort(positions.begin(), positions.begin()+count, [&](int a, int b) { return progress[a] > progress[b]; });
    for (int j = 0; j < count; ++j) {
        const auto index = positions[j];
        ahead[index] = positions[(j + count - 1) % count];
        behind[index] = positions[(j + 1) % count];
    }
}

Course::Course(const drivers::Road& layout, Actor::Barrier test)
    : road(layout), barrier(std::move(test)), curvature(courseMetres), cornerDirection(courseMetres),
      cornerLength(courseMetres), cornerWall(courseMetres)
{
    if (layout.points.size() != courseMetres || !barrier)
        throw std::invalid_argument("The research actor requires the 3780 m Adelaide road and barrier sampler.");
    for (int i = 0; i < courseMetres; ++i) {
        const auto& a = road.points[wrap(i-4)];
        const auto& b = road.points[wrap(i+4)];
        const float ax = float(a.dx), ay = float(a.dy), bx = float(b.dx), by = float(b.dy);
        curvature[i] = std::atan2(ax * by - ay * bx, ax * bx + ay * by) / 8.f;
    }
    std::vector<float> curve(courseMetres);
    std::vector<int> bends;
    for (int i = 0; i < courseMetres; ++i) {
        float average = 0.;
        for (int j = -7; j <= 7; ++j) average += float(curvature[wrap(i-j)]);
        curve[i] = average / 15.f;
        if (std::abs(curve[i]) > .005f) bends.push_back(i);
    }
    for (int i = 0; i < courseMetres; ++i) {
        if (bends.empty()) {
            cornerDirection[i] = 1.;
            cornerLength[i] = 90.;
            cornerWall[i] = {road.points[i].left, road.points[i].right};
            continue;
        }
        auto found = std::lower_bound(bends.begin(), bends.end(), i);
        const int entry = found == bends.end() ? bends.front() + courseMetres : *found;
        const double direction = curve[wrap(entry)] > 0 ? 1. : -1.;
        int exit = entry;
        while (exit < entry + 120 && direction * curve[wrap(exit)] > .0025) ++exit;
        cornerDirection[i] = direction;
        const int reach = std::min(courseMetres - 1, exit + 12 - i);
        cornerLength[i] = reach;
        auto& wall = cornerWall[i];
        wall = {32.,32.};
        for (int j = 0; j <= reach; ++j) {
            const auto& point = road.points[wrap(i+j)];
            wall[0] = std::min(wall[0], point.left);
            wall[1] = std::min(wall[1], point.right);
        }
    }
}

int Course::wrap(double distance) const
{
    const int index = static_cast<int>(std::nearbyint(distance)) % courseMetres;
    return index < 0 ? index + courseMetres : index;
}

double Course::positive(double distance) const
{
    const double m = std::fmod(distance, courseMetres);
    return m < 0. ? m + courseMetres : m;
}

Motion Course::motion(const Observation& sample) const
{
    const auto& point = road.points[wrap(sample.progress)];
    const auto& c = sample.motion;
    return {(c.y-point.y)*point.dx-(c.x-point.x)*point.dy,
            c.vx*point.dx+c.vy*point.dy, c.vy*point.dx-c.vx*point.dy};
}

namespace {

struct Prediction {
    double lateral, heading, bodySide, width;
    int station;
};

Prediction predict(const Course& layout, const Observation& sample, double forward, double seconds)
{
    const auto& c = sample.motion;
    const auto j = layout.wrap(sample.progress + seconds * forward);
    const auto& p = layout.road.points[j];
    const double turn = seconds * c.yaw;
    const double cs = std::cos(turn/2), sn = std::sin(turn/2);
    const double x = c.x + seconds * (cs*c.vx-sn*c.vy), y = c.y + seconds * (sn*c.vx+cs*c.vy);
    const double a = std::cos(c.heading+turn), b = std::sin(c.heading+turn);
    const double side = p.dx*b-p.dy*a, along = p.dx*a+p.dy*b;
    return {p.dx*(y-p.y)-p.dy*(x-p.x), std::atan2(side, along), side,
            2.05*std::abs(side)+.88*std::abs(along), j};
}

double reserve(const std::array<double, 44>& values, int axle)
{
    const auto load = values[axle] + values[axle+5];
    double free = 0.;
    for (int index : {axle, axle+5})
        free += values[index] * std::max(0., 1. - std::hypot(values[index+1], values[index+2]));
    return load > 0. ? free / load : 0.;
}

std::array<double, 10> wallRays(const Course& course, const Observation& sample)
{
    std::array<double, 10> values{};
    const auto& car = sample.motion;
    for (int i = 0; i < 9; ++i) {
        const float angle = float(car.heading) + float((i-4)*std::numbers::pi/12.);
        const float x = float(car.x), y = float(car.y), dx = std::cos(angle), dy = std::sin(angle);
        auto hit = [&](float distance) { return course.barrier(x+dx*distance,y+dy*distance,sample.roadHeight); };
        float at = 0.;
        while (at <= 90.f && !hit(at)) at += .5f;
        values[i] = std::clamp(at / 90.f, 0.f, 1.f);
        if (i == 4) {
            if (at > 90.f) {
                at = 91.f;
                while (at <= 350.f && !hit(at)) ++at;
            }
            values[9] = at > 350.f ? 1.f : std::clamp(at-2.4f, 0.f, 350.f)/350.f;
        }
    }
    return values;
}

template<std::size_t Cars>
void trafficState(const Course& course, const Frame& frame, int driver, const std::array<int,Cars>& monitored,
                  std::array<float,Cars*trafficStateInputs+hazardDistanceInputs>& inputs)
{
    constexpr double hazardRange = 250.;
    constexpr double stationarySpeed = .5;
    const auto& ego = frame.cars[driver];
    inputs.fill(0.f);
    for (std::size_t slot = 0; slot < monitored.size(); ++slot) {
        const auto index = monitored[slot];
        if (index < 0 || frame.cars[index].removed) continue;
        const auto& other = frame.cars[index];
        const auto& motion = other.motion;
        const bool stationary = motion.vx*motion.vx+motion.vy*motion.vy < stationarySpeed*stationarySpeed;
        const bool normal = !(other.damaged || other.engineOff || other.crashed || stationary);
        const double heading = motion.heading-ego.motion.heading;
        const std::array<float,trafficStateInputs> state{
            float(normal),float(other.damaged),float(other.engineOff),float(stationary),float(other.crashed),
            float(std::sin(heading)),float(std::cos(heading))};
        std::copy(state.begin(),state.end(),inputs.begin()+slot*trafficStateInputs);
    }

    double closestSquared = hazardRange*hazardRange, ahead = hazardRange;
    for (int i = 0; i < driversCount; ++i) {
        const auto& other = frame.cars[i];
        if (i == driver || other.removed || !(other.crashed || other.engineOff)) continue;
        const double dx = other.motion.x-ego.motion.x, dy = other.motion.y-ego.motion.y;
        closestSquared = std::min(closestSquared,dx*dx+dy*dy);
        const double gap = course.positive(other.progress-ego.progress);
        if (gap >= ahead) continue;
        const auto& point = course.road.points[course.wrap(other.progress)];
        const double side = course.motion(other).offset;
        if (side >= -point.left-.5*bodyWidth && side <= point.right+.5*bodyWidth) ahead = gap;
    }
    inputs[inputs.size()-2] = float(unit(1.-std::sqrt(closestSquared)/hazardRange));
    inputs.back() = float(unit(1.-ahead/hazardRange));
}

std::array<double, 27> traffic(const Course& course, const Frame& frame, const Observation& car,
                               const Motion& self, int driver, double delay, double offset, double check, double queue,
                               std::array<int,memoryTrafficCars>& monitored)
{
    std::array<double, 27> result{};
    std::array<bool, 4> present{};
    result[16] = offset / 5.;
    result[18] = check;
    result[19] = queue;
    result[20] = result[21] = 1.;
    for (const int step : {-1, 1}) {
        const auto& neighbours = step < 0 ? frame.behind : frame.ahead;
        int index = driver;
        for (int j = 1; j < driversCount; ++j) {
            index = neighbours[index];
            if (index == driver) break;
            const auto& other = frame.cars[index];
            const auto gap = std::remainder(other.progress - car.progress, courseMetres);
            if (gap * step < 0 || std::abs(gap) > 100.) break;
            const auto relative = course.motion(other);
            const auto across = relative.offset - self.offset;
            const int slot = std::abs(gap) < 6 && std::abs(across) > 1 ? (across < 0 ? 2 : 3) : int(step < 0);
            if (step > 0 && present[0]) {
                if (slot != 0) continue;
                monitored[4] = index;
                result[22] = gap / 50.;
                result[23] = (self.forward - relative.forward) / 12.;
                result[24] = -other.motion.longG / 2.;
                break;
            }
            if (!present[slot] || std::abs(gap) < std::abs(result[slot*4] * 50.)) {
                present[slot] = true;
                monitored[slot] = index;
                result[slot*4] = gap / 50.;
                result[slot*4+1] = across / 6.;
                result[slot*4+2] = (car.motion.speed - other.motion.speed) / 12.;
                result[slot*4+3] = -other.motion.longG / 2.;
                if (slot == 0) {
                    const auto room = std::max(0., gap - 4.1);
                    const auto v = std::max(0., self.forward), ahead = std::max(0., relative.forward);
                    const auto closing = v - ahead;
                    result[20] = closing > 0. ? std::min(1., room / (5. * closing)) : 1.;
                    result[21] = bound((room - v*delay + (ahead*ahead-v*v)/32.) / 50.);
                } else if (slot >= 2) {
                    result[23+slot] = (slot == 2 ? 1 : -1) * (relative.lateral - self.lateral) / 4.;
                }
            }
            if (slot == 1) break;
        }
    }
    return result;
}

} // namespace

std::array<double, 124> memoryFeatures(const Course& course, const Frame& frame, Context& ctx, int driver,
                                       unsigned source, unsigned delay, double offset, double check, double queue,
                                       MemoryTraffic* trafficInputs)
{
    const auto& sample = frame.cars[driver];
    const auto& car = sample.motion;
    const auto& instruments = car.instruments;
    const int at = course.wrap(sample.progress);
    const auto& p = course.road.points[at];
    const auto motion = course.motion(sample);
    const double alignment = p.dx*std::cos(car.heading)+p.dy*std::sin(car.heading);
    std::array<double, 124> row{};
    auto out = std::copy(instruments.begin(), instruments.end(), row.begin());
    auto put = [&](double value) { *out++ = value; };
    put(motion.offset / 6.);
    put((p.dx*std::sin(car.heading)-p.dy*std::cos(car.heading))*4.);
    put((p.left + motion.offset) / 12.);
    put((p.right - motion.offset) / 12.);
    for (int metres : {10, 30, 65, 120}) {
        const auto& ahead = course.road.points[course.wrap(at+metres)];
        put(p.dx*ahead.dy - p.dy*ahead.dx);
        put((ahead.left + ahead.right) / 24.);
    }
    std::array<int,memoryTrafficCars> monitored{};
    monitored.fill(-1);
    const auto rivals = traffic(course, frame, sample, motion, driver, delay*tickSeconds, offset, check, queue, monitored);
    if (trafficInputs) trafficState(course,frame,driver,monitored,*trafficInputs);
    out = std::copy(rivals.begin(), rivals.end(), out);
    const auto walls = predict(course, sample, motion.forward, .4);
    const auto& next = course.road.points[walls.station];
    const auto centre = walls.lateral + .35 * walls.bodySide;
    put((next.left + centre - walls.width) / 12.);
    put((next.right - centre - walls.width) / 12.);
    put(ctx.motionStarted ? (instruments[10] - ctx.wheel) / (8 * decisionTicks * tickSeconds) : 0.);
    ctx.wheel = instruments[10];
    put(reserve(instruments, 16));
    put(reserve(instruments, 26));
    if (!ctx.motionStarted) {
        ctx.motionStarted = true;
        ctx.start = ctx.marker = sample.progress;
        ctx.progress.fill(sample.progress);
    }
    if (car.speed >= 1.) ctx.stationarySince = -1;
    else if (ctx.stationarySince < 0) ctx.stationarySince = int(source);
    if (sample.progress >= ctx.marker + 4.6) {
        ctx.marker = sample.progress;
        ctx.movedAt = source;
    }
    ctx.contactTick = std::max(ctx.contactTick, sample.lastWallTick);
    ctx.progress[(source / decisionTicks) % ctx.progress.size()] = sample.progress;
    for (int horizon : {60, 120, 360, 600}) {
        const double old = source <= unsigned(horizon) ? ctx.start : ctx.progress[((source-horizon)/decisionTicks) % ctx.progress.size()];
        put(bound((sample.progress - old) / (80. * horizon * tickSeconds)));
    }
    put(ctx.stationarySince < 0 ? 0. : std::min(1., (double(source) - ctx.stationarySince) * tickSeconds / 10.));
    put(std::min(1., (source - ctx.movedAt) * tickSeconds / 10.));
    put(ctx.contactTick < 0 ? 1. : std::min(1., (double(source)-ctx.contactTick)*tickSeconds / 10.));
    const double gas = instruments[12], brake = instruments[13];
    put(std::min(gas, brake));
    put(gas * bound(car.longG / 2.));
    put(brake * bound(-car.longG / 2.));
    const double phase = tau * course.positive(sample.progress) / courseMetres;
    put(std::sin(phase));
    put(std::cos(phase));
    for (int metres : {180, 250, 350}) {
        const auto& a = course.road.points[course.wrap(at+metres-7)];
        const auto& b = course.road.points[course.wrap(at+metres+7)];
        put(bound(std::remainder(std::atan2(b.dy,b.dx) - std::atan2(a.dy,a.dx), tau) / (.035 * 14.)));
        const auto& point = course.road.points[course.wrap(at+metres)];
        put(std::clamp((point.left + point.right) / 24., 0., 2.));
    }
    const auto rays = wallRays(course, sample);
    out = std::copy_n(rays.begin(), 9, out);
    for (double seconds : {.5, 1.}) {
        const auto path = predict(course, sample, motion.forward, seconds);
        put(bound(path.lateral / 12.));
        put(bound(path.heading / std::numbers::pi));
    }
    put(std::min(1., car.speed * car.speed / (32. * 350.)));
    put(rays.back());
    put(bound(motion.forward / 80.));
    put(bound(motion.lateral / 8.));
    put(alignment);
    return row;
}

namespace {

constexpr double range = 115.;
constexpr std::array horizons{.25,.5,1.};

struct Projection {
    double along, across;
};

struct Body {
    float progress, offset, forward, lateral, speed, accel, sideAccel, sideG, offroad;
    Projection at(double t) const {
        const double dt = forward * accel < 0. ? std::min(t, std::abs(forward) / std::max(.001, double(std::abs(accel)))) : t;
        return {(forward + .5 * accel * dt) * dt, offset + std::clamp((lateral + .5 * sideAccel * t) * t, -8., 8.)};
    }
};

Body pack(const Course& course, const Observation& sample)
{
    const auto& car = sample.motion;
    const auto& p = course.road.points[course.wrap(float(sample.progress))];
    const float x = float(car.x), y = float(car.y), dx = float(p.dx), dy = float(p.dy);
    const float vx = float(car.vx), vy = float(car.vy), heading = float(car.heading);
    const float forward = vx*dx+vy*dy;
    const float alignment = std::cos(heading)*dx+std::sin(heading)*dy;
    const auto& q = car.instruments;
    return {float(sample.progress), (y-float(p.y))*dx-(x-float(p.x))*dy, forward, vy*dx-vx*dy,
            float(car.speed), car.speed < .20 ? 0.f : std::clamp(9.81f*float(car.longG)*alignment,-20.f,10.f),
            std::clamp(forward*(float(car.yaw)-forward*float(course.curvature[course.wrap(float(sample.progress))])),-6.f,6.f),
            float(q[4]), (float(q[20])+float(q[25])+float(q[30])+float(q[35]))*.25f};
}

struct Pair {
    bool valid = false;
    double gap = 0., across = 0., closing = 0., side = 0.;
    double lastS = 0., lastD = 0., swept = 0., cross = 0.;
};

double sweptRisk(double startS, double startD, double endS, double endD)
{
    const double s = startS/bodyLength, d = startD/bodyWidth;
    const double ds = endS/bodyLength-s, dd = endD/bodyWidth-d;
    const double t = unit(-(s*ds+d*dd)/std::max(1e-4, ds*ds+dd*dd));
    return unit(1.65 - std::max(std::abs(s+t*ds), std::abs(d+t*dd)));
}

} // namespace

std::array<float, 52> racecraftFeatures(const Course& course, const Frame& frame, Context& ctx, int driver,
                                       unsigned source, unsigned age, double brakeRate, int rank, RacecraftTraffic* trafficInputs)
{
    std::array<Body, driversCount> bodies{};
    std::array<Pair, driversCount> pairs{};
    for (int i = 0; i < driversCount; ++i) bodies[i] = pack(course, frame.cars[i]);
    const auto& ego = bodies[driver];
    const auto station = course.wrap(ego.progress);
    const double speed = ego.speed, corner = 2. * std::abs(ego.sideG);
    const double capacity = (13. + 5.*unit(speed/72.))*std::sqrt(std::max(.1,1.-std::pow(corner/1.65,2)))*(1.-.5*ego.offroad);
    const double stopping = speed*speed/(2.*capacity);
    const double brake = frame.cars[driver].motion.instruments[13];
    const bool fresh = int(source) > ctx.previousSource;
    ctx.previousSource = int(source);
    if (fresh && speed > 9. && ego.offroad == 0.f) {
        const double decel = -ego.accel;
        if (brake > .70 && decel > 3. && decel < 28. && corner < 1.1)
            ctx.grip[0] += .055f*(float(std::clamp(decel/std::max(1.,capacity*brake),.55,1.55))-ctx.grip[0]);
        if (corner > .88 && corner < 2.8 && brake < .35)
            ctx.grip[1] += .055f*(float(std::clamp(corner/(1.12+.58*std::min(1.,std::pow(speed/65.,2))),.55,1.55))-ctx.grip[1]);
    }

    int front = 0, rear = 0, second = -1, threat = -1;
    std::array adjacent{-1,-1};
    double frontGap = range, secondGap = range, rearGap = range, threatCost = 1e9;
    double threatTime = 1.6, threatAlong = 18., threatAcross = 0.;
    double stationaryGap = range, stationaryAhead = 0.;
    std::array<double, 2> sideGap{range, range}, sideClosing{}, overlap{}, free{100.,100.};
    const double duration = std::min(4.,course.cornerLength[station]/std::max(6.,double(ego.forward)));
    auto wallSpace = [&](double along, double across) {
        const auto& p = course.road.points[course.wrap(along)];
        return std::array{p.left+across-.5*bodyWidth,p.right-across-.5*bodyWidth};
    };
    const auto wall = wallSpace(ego.progress,ego.offset);
    auto escapeWall = wall;
    for (int j = 0; j < driversCount; ++j) {
        if (j == driver || (frame.excludeRemoved && frame.cars[j].removed)) continue;
        const auto& rival = bodies[j];
        auto& pair = pairs[j];
        pair.gap = course.positive(rival.progress - ego.progress + .5f * courseMetres) - .5 * courseMetres;
        if (std::abs(pair.gap) >= range) continue;
        const double gap = pair.gap, across = pair.across = rival.offset - ego.offset;
        const double closing = pair.closing = ego.forward - rival.forward, side = pair.side = ego.lateral - rival.lateral;
        pair.valid = true;
        pair.lastS = gap;
        pair.lastD = across;
        if (gap > 0. && std::abs(across) < 3.4) {
            if (gap < frontGap) {
                if (frontGap < range) second = front;
                secondGap = frontGap;
                frontGap = gap;
                front = j;
            } else if (gap < secondGap) {
                secondGap = gap;
                second = j;
            }
        }
        if (gap < 0. && std::abs(across) < 4.2 && -gap < rearGap) {
            rearGap = -gap;
            rear = j;
        }
        const auto drift = std::clamp(gap*closing/std::max(.01,closing*closing),0.,duration);
        const auto passAlong = gap-closing*drift, passAcross = across-side*std::min(drift,1.);
        for (int k = 0; k < 2; ++k) {
            const double sign = k ? 1. : -1.;
            if (sign * across > .4 && sign * across < 7.) {
                overlap[k] = std::max(overlap[k],unit(1.-std::abs(gap)/(bodyLength*1.45)));
                if (std::abs(gap) < sideGap[k]) {
                    sideGap[k] = std::abs(gap);
                    sideClosing[k] = sign*side;
                    adjacent[k] = j;
                }
            }
            if (std::abs(passAlong) < bodyLength+1.5 && sign*passAcross > -.25)
                free[k] = std::min(free[k],sign*passAcross-bodyWidth);
        }
        if (rival.speed < 3. && gap > -1.) {
            if (std::abs(across) < 3.6) stationaryGap = std::min(stationaryGap,std::max(0.,gap));
            stationaryAhead = std::max(stationaryAhead,unit(1.-std::abs(across)/3.4)*
                unit(1.-std::max(0.,gap-bodyLength)/(12.+.85*speed)));
        }
        const double a = gap/bodyLength, b = across/bodyWidth, u = closing/bodyLength, v = side/bodyWidth;
        const double t = std::clamp((a*u+b*v)/std::max(u*u+v*v,1.e-5),0.,1.6);
        const double x = gap-closing*t, y = across-side*t;
        const double cost = std::pow(x/bodyLength,2)+std::pow(y/bodyWidth,2)+.24*t-(ctx.threat == j ? .12 : 0.);
        if (cost < threatCost) {
            threat = j;
            threatCost = cost;
            threatTime = t;
            threatAlong = x;
            threatAcross = y;
        }
    }
    ctx.threat = threat;
    const bool hasFront = frontGap < range, hasRear = rearGap < range;
    if (trafficInputs) {
        const std::array monitored{hasFront?front:-1,hasRear?rear:-1,adjacent[0],adjacent[1],second,threat};
        trafficState(course,frame,driver,monitored,*trafficInputs);
    }
    const double frontClosing = hasFront ? pairs[front].closing : 0.;
    const double buffer = std::max(0.,frontGap-bodyLength);
    const double targetStop = hasFront ? std::pow(std::max(0.,double(bodies[front].forward)),2)/30. : 0.;
    const double brakingMargin = hasFront ? buffer+targetStop-stopping-.15*speed : range;
    std::array<double, 3> risk{}, clearance{1.,1.,1.}, blocked{};
    double intersection = 0.;
    for (int h = 0; h < static_cast<int>(horizons.size()); ++h) {
        const auto horizon = horizons[h];
        const auto ownPath = ego.at(horizon);
        const auto pathWall = wallSpace(ego.progress + ownPath.along, ownPath.across);
        for (int d = 0; d < 2; ++d) escapeWall[d] = std::min(escapeWall[d],pathWall[d]);
        const double reach = std::min(2.9,1.25+2.6*horizon);
        for (int j = 0; j < driversCount; ++j) {
            auto& p = pairs[j];
            if (!p.valid) continue;
            const auto next = bodies[j].at(horizon);
            const double along = p.gap+next.along-ownPath.along, across = next.across-ownPath.across;
            const double interval = sweptRisk(p.lastS,p.lastD,along,across);
            p.swept = std::max(p.swept,interval);
            risk[h] = std::max(risk[h],p.swept);
            if (hasFront && j == front) clearance[h] = (along-bodyLength)/45.;
            intersection = std::max(intersection,interval*unit((std::abs(p.across)-1.)/2.)*
                                    unit((std::abs(p.lastD)-std::abs(across))*2.));
            const double longitudinal = unit(1.-std::abs(along-1.5)/(9.+.1*speed));
            for (int lane = 0; lane < 3; ++lane) {
                const double occupancy = longitudinal*unit(1.-std::abs(across-(lane-1)*reach)/2.7);
                blocked[lane] = std::max(blocked[lane],occupancy);
            }
            p.lastS = along;
            p.lastD = across;
        }
    }
    const double escapeLeft = unit((escapeWall[0]-1.25)/3.9)*(1.-blocked[0]);
    const double escapeRight = unit((escapeWall[1]-1.25)/3.9)*(1.-blocked[2]);
    const double opportunity = unit((frontClosing+2.)/12.)*unit((40.-frontGap)/35.)*
        std::max(escapeLeft,escapeRight)*(1.-stationaryAhead);
    const double ttc = frontClosing > .1 ? buffer/frontClosing : 10.;
    const double seconds = age*tickSeconds;
    double nose = 50., ratio = 0., relativeSide = 0., sameLap = 0.;
    if (threat >= 0) {
        const auto& p = pairs[threat];
        const auto& rival = bodies[threat];
        const double eta = seconds - tickSeconds/std::log(1.-brakeRate);
        const double delta = std::max(0.,ego.forward+ego.accel*eta)-std::max(0.,rival.forward+rival.accel*eta);
        nose = p.gap-.5*(p.closing+delta)*eta-bodyLength;
        if (p.gap > 0. && delta > 0.)
            ratio = (delta*delta/(2.*std::max(.5,nose))+std::max(0.,double(-rival.accel)))/std::max(2.,capacity*ctx.grip[0]);
        relativeSide = -p.side;
        sameLap = std::abs(rival.progress-ego.progress) < courseMetres*.5 ? 1. : -1.;
    }
    for (int i = 0; i < 2; ++i) {
        const double sign = i ? 1. : -1.;
        free[i] = std::min(free[i],course.cornerWall[station][i]-sign*ego.offset-.5*bodyWidth)/5.;
    }
    const bool rightTurn = course.cornerDirection[station] > 0.;
    const std::array<double, 52> raw{
        ego.forward/85.,ego.lateral/10.,ego.accel/18.,corner/1.6,ego.offset/8.,capacity/18.,stopping/240.,wall[0]/12.,wall[1]/12.,
        frontGap/range,hasFront?pairs[front].across/6.:0.,frontClosing/28.,hasFront?bodies[front].accel/18.:0.,
        brakingMargin/90.,ttc/5.,rearGap/range,hasRear?-pairs[rear].closing/28.:0.,hasRear?pairs[rear].across/6.:0.,
        sideGap[0]/range,sideGap[1]/range,sideClosing[0]/8.,sideClosing[1]/8.,overlap[0],overlap[1],stationaryAhead,stationaryGap/range,
        blocked[0],blocked[1],blocked[2],escapeLeft,escapeRight,risk[0],risk[1],risk[2],clearance[0],clearance[1],clearance[2],
        intersection,opportunity,secondGap/range,threatTime/1.6,threatAlong/18.,threatAcross/6.,relativeSide/8.,
        seconds/.25,nose/50.,ratio/2.,free[rightTurn?1:0],free[rightTurn?0:1],(rank-1.)/25.,
        unit(1.-ego.progress/(raceRules.laps*double(courseMetres))),sameLap};
    std::array<float, 52> result{};
    std::transform(raw.begin(),raw.end(),result.begin(),[](double value) { return float(bound(value)); });
    return result;
}

Targets racecraftTargets(const std::array<float, 52>& rows, const std::array<float, 6>& output, bool& launched)
{
    const auto [lateral, follow, confidence, commit, defend, abort] = output;
    const double moving = unit((85.*rows[0]-3.)/18.);
    launched = launched || 85.*rows[0] > 10.;
    const double defence = defend*unit((.23-rows[15])/.23)*unit(rows[16]+.25);
    const double hazard = std::max(.62*rows[27],double(rows[33]));
    const double central = std::max(rows[24],rows[31]), initiative = commit*(1.-abort);
    const double scope = std::max({hazard,double(rows[24]),double(rows[38]),defence});
    const double space = lateral < 0. ? rows[29] : rows[30];
    double line = .48*lateral*space*scope*moving*(1.08+.62*initiative+.46*defence+.62*central);
    const double pace = -moving*(1.8*hazard*confidence*abort+7.2*rows[24]*confidence);
    double following = moving*(.10*hazard*follow+.26*central*confidence*(.55+.45*abort)-.06*rows[38]*initiative*(1.-rows[31]));
    const double creep = launched*(1.-moving)*rows[24];
    line += 5.2*lateral*space*creep;
    const double nose = unit((rows[9]*range-bodyLength-.3)/3.);
    const double corridor = unit((space-.52)/.35)*unit(std::abs(line)/2.4);
    following -= .65*(1.-moving)*launched*corridor*nose*commit*(1.-rows[31]);
    return {line,pace,following};
}

std::array<float, 35> pitFeatures(const PitSample& p)
{
    auto blend = [](double value) { const double t = unit(value); return t*t*(3.-2.*t); };
    auto lane = [&](double s) {
        if (p.away) return pitLane+(pitStall-pitLane)*(1.-blend((s-p.box)/23.))-10.65*blend((s-51.)/80.);
        return pitLane*blend((s-pitDecision)/76.)+(pitStall-pitLane)*blend((s-p.box+33.)/29.);
    };
    const double lead = (p.age+.045)*(std::abs(p.accel)>1. ? .38 : .50);
    const double along = p.along+p.speed*p.age+.5*p.accel*p.age*p.age, offset = p.offset+p.side*p.age;
    const double look = std::clamp(.58*p.speed+3.8,5.,17.);
    const double direction = p.heading+std::min(.17,p.age+.04)*p.yaw;
    const double lock = std::min(std::numbers::pi*1.5/14.,.052+std::atan(2.45*17./(p.speed*p.speed+50.)));
    auto bearing = [&](double length) { return std::sin(std::atan2(lane(along+length)-offset,length)-direction)*4.9/(length*lock); };
    const double distance = p.box-along;
    double stop = p.away ? 150. : distance;
    if (p.busy && !p.away) stop = std::min(stop,distance-13.);
    stop = std::min(stop,p.laneGap);
    if (p.away && p.mergeGap<6. && along<62.) stop = std::min(stop,59.-along);
    const double envelope = std::sqrt(2.*4.35*std::max(0.,stop-.12));
    double cap = pitSpeed-1.45;
    if (p.away && along>72.) cap += std::min(9.,(along-72.)*.17);
    if (along < -212.) cap -= 1.1;
    double margin = std::min(envelope,cap)-std::max(0.,p.speed+std::clamp(p.accel,-15.,10.)*lead);
    if (p.hold || stop<.09) margin = std::min(margin,-4.);
    const std::array<double, 35> values{
        bearing(look),bearing(1.48*look),p.heading/.5,p.yaw/1.4,p.side/6.,p.speed/30.,margin/8.,
        (stop-p.speed*p.speed/9.)/45.,p.accel/16.,double(along<-212.),double(stop<45.),double(p.hold),
        distance/190.,(p.offset-8.25)/10.,(17.9-p.offset)/10.,(pitDecision-along)/260.,(pitRejoin-along)/330.,
        (pitStall-p.offset)/6.,double(!p.busy),p.progress,double(p.away),p.mergeGap/30.,p.laneGap/70.,p.wear,
        (p.temperature-80.)/65.,double(p.damage),p.remainingLaps/7.,double(p.mate),double(p.due),double(p.done),
        (p.gear-1.)/6.,p.age/.25,p.life/24.,unit((p.remainingLaps-p.life)/3.+.5),p.compound/2.};
    std::array<float, 35> row{};
    std::transform(values.begin(),values.end(),row.begin(),[](double value) { return float(bound(value)); });
    return row;
}

} // namespace df::research::sensing
