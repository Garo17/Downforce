#include "five_race.hpp"
#include "collision.hpp"
#include "live.hpp"
#include "random_stream.hpp"
#include "research_adaptive.hpp"
#include <iostream>
#include <sstream>
#include <cmath>
#include <atomic>
#include <future>
#include <tuple>
#include <algorithm>
#include <array>
namespace df::research {
constexpr std::array kinds{"emergency-stop",    "short-stop",      "stopped-car", "stopped-queue", "angled-wreck",
                           "restart-from-rest", "rolling-restart", "stop-and-go", "clear-road",    "boxed-in",
                           "braking-car", "spinning-car", "pileup"};
struct PlacementError : std::runtime_error { using std::runtime_error::runtime_error; };
int wrapStation(int station) {
    return (station % courseMetres + courseMetres) % courseMetres;
}
struct Trial {
    int car = 0, kind = 0, start = 0, delay = 0;
    unsigned seed = 0;
    bool classic = false;
    int attempt = 0;
    double trafficSpeed = 0;
    double speed = 0, range = 0, offset = 0, angle = 0, progress = 0, seconds = 0, approach = 0, goal = 0;
    double gasAfter = 0, brakeAfter = 0, afterTicks = 0, stalledTicks = 0, preBrakeMax = 0, preBrakeTicks = 0,
           preTicks = 0;
    double impact = 0, release = -1, exitSpeed = 0;
    bool reversed = false, forwardAgain = false;
    bool carHit = false, wall = false, crash = false, success = false;
    bool contact() const { return carHit || wall; }
};
void Simulation::drill(Trial &x) {
    RandomStream rnd(x.seed);
    const auto &road = race_.gridDrivers_->road();
    const int i = x.car;
    const int side = rnd.below(2) ? 1 : -1;
    int target = 2070 + int(rnd.below(405));
    if (!x.classic) {
        // Every station is eligible. Oversample the approaches with the most
        // race retirements, plus the other three common braking zones.
        RandomStream location(x.seed + 17737u + 100003u * x.attempt);
        constexpr std::array bends{1250, 1850, 1250, 1850, 2900, 3380, 300};
        target = location.below(2) ? int(location.below(courseMetres))
                                  : wrapStation(bends[location.below(bends.size())] + int(location.below(111)) - 55);
    }
    double speed = rnd.uniform(31., 46.);
    int gap = int(rnd.uniform(102., 156.));
    if (x.kind == 1) {
        speed = rnd.uniform(22., 36.);
        gap = int(rnd.uniform(64., 100.));
    }
    if (x.kind >= 2 && x.kind <= 4) {
        speed = rnd.uniform(25., 46.);
        gap = int(rnd.uniform(78., 137.));
    }
    if (x.kind == 5) {
        speed = 0;
        gap = int(rnd.uniform(11., 20.));
    }
    if (x.kind == 6) {
        speed = rnd.uniform(4., 10.);
        gap = int(rnd.uniform(17., 29.));
    }
    if (x.kind == 7) {
        speed = rnd.uniform(17., 29.);
        gap = int(rnd.uniform(54., 86.));
    }
    if (x.kind == 9) {
        speed = 0;
        gap = 6;
    }
    if (!x.classic && (x.kind == 8 || x.kind >= 10)) {
        speed = rnd.uniform(32., 60.);
        gap = int(rnd.uniform(90., 156.));
    }
    // Keep unwrapped progress for a drill that crosses the timing line.
    const int start = target - gap;
    const double jitter = rnd.uniform(-.65, .65);
    const double yaw = rnd.uniform(-.2, .2);

    x.start = wrapStation(start);
    x.speed = speed;
    x.range = target - start;
    x.delay = int(actor_.delay(i));
    for (int j = 0; j < 26; ++j) {
        auto &c = race_.cars[j];
        auto &d = race_.drivers_[j];
        // Unused grid slots are removed and outside all observation windows.
        c.retired = true;
        d.held = true;
        live_[j].removed = true;
        live_[j].motion.active = false;
        live_[j].progress = start + 1200. + j * 7.;
        const auto &p = road.points[wrapStation(start + 1200 + j * 7)];
        live_[j].motion.x = c.x = p.x;
        live_[j].motion.y = c.y = p.y;
    }
    std::vector<int> participants;
    auto place = [&](int j, int station, double offset, double velocity, double angle, bool wreck, bool crashed) {
        const int unwrapped = station;
        station = wrapStation(station);
        const auto &p = road.points.at(station);
        auto &c = race_.cars[j];
        auto &d = race_.drivers_[j];
        auto &v = race_.vehicles_[j];
        c.retired = wreck;
        d.held = false;
        c.x = p.x - p.dy * offset;
        c.y = p.y + p.dx * offset;
        c.heading = std::atan2(p.dy, p.dx) + angle;
        c.z = race_.settings_.track->circuit->drivingHeight(c.x, c.y, race_.nodes_[station].z);
        c.offset = offset;
        d.segment = station;
        c.trackDistance = d.progress = race_.segments_[station].start;
        d.vx = velocity * p.dx;
        d.vy = velocity * p.dy;
        c.speed = velocity;
        int gear = 1;
        while (gear < v.engine.gearCount() && velocity > v.engine.gearSpeed(gear) * .93)
            ++gear;
        c.gear = v.engine.state.gear = gear;
        v.engine.state.rpm = std::max(1800., 10500. * velocity / v.engine.gearSpeed(gear));
        c.rpm = wreck ? 0. : v.engine.displayRpm();
        status_[j].start = status_[j].marker = status_[j].progress = unwrapped;
        result_.drivers[j].crash = crashed;
        if (!collision::clear(*race_.settings_.track->circuit, c, 0.05))
            throw PlacementError("Invalid obstacle placement at " + std::to_string(station) + " offset " +
                                     std::to_string(offset) + " type " + std::to_string(x.kind));
        participants.push_back(j);
    };
    place(i, start, jitter, speed, rnd.uniform(-.012, .012), false, false);

    auto add = [&](int station, double off, double velocity, double heading, bool retired, bool crash) {
        int j = (i + int(participants.size())) % 26;
        place(j, station, off, velocity, heading, retired, crash);
        return j;
    };
    const auto &at = road.points[target];
    x.offset = rnd.uniform(-1.75, 1.75);
    x.angle = yaw;
    double goal = target + 31.;
    int moving = -1;
    switch (x.kind) {
    case 2:
        add(target, x.offset, 0., yaw, true, rnd.below(2) != 0);
        break;
    case 3: {
        x.offset = side * rnd.uniform(.1, 1.55);
        add(target, x.offset, 0., yaw * .25, true, false);
        add(target + 8, x.offset, 0., 0., true, false);
        add(target + 16, x.offset + side * .6, 0., yaw * .1, true, true);
        goal += 16.;
        break;
    }
    case 4: {
        x.angle = side * rnd.uniform(.5, 1.26);
        add(target, x.offset * .64, 0., x.angle, true, true);
        add(target + 9, side * 2.8, 0., 0., true, true);
        goal += 9.;
        break;
    }
    case 0:
    case 1:
    case 5:
    case 6:
    case 7: {
        auto edge = [&](int sign) {
            auto test = race_.cars[i];
            test.heading = std::atan2(at.dy, at.dx);
            double off = 0.;
            for (double gap = 0.; gap <= 18.; gap += .1) {
                test.x = at.x - at.dy * sign * gap;
                test.y = at.y + at.dx * sign * gap;
                test.z = race_.settings_.track->circuit->drivingHeight(test.x, test.y, race_.nodes_[target].z);
                if (!collision::clear(*race_.settings_.track->circuit, test, .22))
                    break;
                off = gap;
            }
            return sign * off;
        };
        double low = edge(-1), high = edge(1);
        int intervals = int(std::ceil((high - low) / 2.9));
        if (intervals < 2 || intervals > 18)
            throw PlacementError("Bad road block span");
        for (int j = 0; j <= intervals; j++)
            add(target, low + j * (high - low) / intervals, 0., 0., true, true);
        if (x.kind < 2)
            goal = target - 5.;
        break;
    }
    case 8:
        break;
    case 9:
        add(target, jitter, 0., 0., true, true);
        break;
    case 10: // A slower car brakes ahead.
    case 11: // A rotating car loses control while it is still moving.
    case 12: // A follower runs into a stationary queue in front of us.
        x.trafficSpeed = rnd.uniform(13., 23.);
        moving = add(target - 23, x.offset * .5, x.trafficSpeed, 0., false, false);
        if (x.kind == 12) {
            add(target, x.offset * .5, 0., 0., true, true);
            add(target + 8, x.offset * .5, 0., yaw, true, false);
            goal += 8.;
        }
        break;
    }
    x.goal = goal - start;
    race_.gridDrivers_->reset(race_.cars);
    const int openTick = 55 + int(rnd.below(80));
    int held = 0;
    const bool restart = x.kind >= 5 && x.kind <= 7;
    for (int t = 0; t < (x.kind == 9 ? 2400 : restart ? 1440 : 960); ++t) {
        if (restart && x.release < 0 && (x.kind == 7 ? held >= 60 : t >= openTick)) {
            x.release = t * tickSeconds;
            // Recovery opens the road. Remove stationary bodies from both physics and observations.
            for (size_t n = 1; n < participants.size(); n++) {
                const int j = participants[n];
                race_.drivers_[j].held = true;
                live_[j].removed = true;
                live_[j].motion.active = false;
            }
            participants.resize(1);
        }
        for (int j : participants)
            read(j);
        if (t % 4 == 0) {
            std::stable_sort(order_.begin(), order_.end(), [&](int a, int b) {
                if (race_.cars[a].retired != race_.cars[b].retired)
                    return !race_.cars[a].retired;
                return live_[a].progress > live_[b].progress;
            });
        }
        const auto &controls = actor_.step(t, live_, board_, gears_, order_);
        race_.inputs_[i] = controls[i].input;
        if (moving >= 0) {
            // Exogenous traffic sees the same event in both arms. Physics
            // handles braking, sliding, wall strikes and secondary contacts.
            auto &input = race_.inputs_[moving];
            input = {};
            input.automatic = false;
            input.brake = x.kind == 12 ? (t >= 204 ? 1. : 0.) : (t >= 30 ? .92 : 0.);
            if (x.kind == 11 && t == 30) race_.drivers_[moving].yaw = side * 4.8;
        }

        ++race_.ticks_;
        race_.elapsed = race_.ticks_ * tickSeconds;
        race_.physics(true, false, true);
        const auto &c = race_.cars[i];
        for (auto [a, b] : race_.pairs_)
            if (int(a) == i || int(b) == i)
                x.carHit = true;
        x.reversed |= c.gear == -1;
        x.forwardAgain |= x.reversed && c.gear == 1;
        x.wall = c.wallContact;
        x.crash = c.impact >= 20;
        x.seconds = race_.elapsed;
        x.progress = live_[i].progress - start;
        if (x.release >= 0) {
            ++x.afterTicks;
            x.gasAfter += race_.inputs_[i].gas;
            x.brakeAfter += race_.inputs_[i].brake;
            x.stalledTicks += race_.vehicles_[i].power.stalled;
        } else {
            ++x.preTicks;
            x.preBrakeMax = std::max(x.preBrakeMax, race_.inputs_[i].brake);
            x.preBrakeTicks += race_.inputs_[i].brake > .5;
        }
        x.impact = std::max(x.impact, double(c.impact));
        x.exitSpeed = c.speed;
        if (!std::isfinite(x.progress) || !std::isfinite(c.speed))
            throw std::runtime_error("Nonfinite drill");
        if (x.contact() || x.crash || c.retired)
            break;
        if (actor_.stranded(i, race_.ticks(), status_[i].moved))
            break;
        if (x.kind < 2 || (x.kind == 7 && x.release < 0)) {
            const auto distance = target - live_[i].progress;
            held = (std::abs(c.speed) < 1.5 && distance >= 4. && distance <= 35.) ? held + 1 : 0;
            if (x.kind < 2)
                x.success = held >= 120;
            if (distance < 0)
                break;
        } else if (live_[i].progress >= goal && (!restart || (x.release >= 0 && c.speed >= 8.))) {
            x.success = true;
            break;
        }
    }
    if (x.contact() || x.crash)
        x.success = false;
    x.approach = std::clamp(x.progress / x.goal, 0., 1.);
    if (x.kind < 2 || (x.kind == 7 && x.release < 0))
        x.approach = std::clamp(1. - std::abs(x.range - x.progress - 14.) / x.range, 0., 1.) * .7 +
                     .3 * std::min(1., held / 120.);
}
} // namespace df::research

namespace drills {
using namespace df;
using namespace df::research;
namespace fs = std::filesystem;
DriverModel street;
using Net = std::shared_ptr<const Model>;
Trial run(Net net, int i, int k, unsigned seed, bool classic = false) {
    // Keep the previous matched test setup, including fuel and grid.
    auto s = shuffledPair(664, 1).conditions;
    s.seed = seed;
    RandomStream rng(seed + 417);
    s.initialWear[i] = rng.uniform(.03, .24);
    s.setup[i][1] = rng.uniform(.990, 1.009);
    s.compound[i] = 1 + int(rng.below(2));
    Trial trial{};
    trial.car = i;
    trial.kind = k;
    trial.seed = seed;
    trial.classic = classic;
    // Reject unsound geometry before either model drives. Placement uses
    // only the schedule seed, so both sides retry the same locations.
    for (int attempt = 0; ; ++attempt) {
        auto sim = std::make_unique<Simulation>(net, s, street, Physics::v6);
        auto result = trial;
        result.attempt = attempt;
        try {
            sim->drill(result);
            return result;
        } catch (const PlacementError &) {
            if (classic || attempt >= 31) throw;
        }
    }
}
void init(const fs::path &assets) {
    raceRules = threeLapRules;
    street = drivers::loadModel(assets / "Adelaide.dfai", assets / "data");
    if (!street || !street->adelaide)
        throw std::runtime_error("No Adelaide model");
}
void smoke(Net net) {
    for (int k = 0; k < int(kinds.size()); ++k) {
        auto x = run(net, 0, k, 8125000 + k);
        auto y = run(net, 0, k, 8125000 + k);
        if (x.progress != y.progress || x.seconds != y.seconds || x.contact() != y.contact() ||
            !std::isfinite(x.progress))
            throw std::runtime_error("Pilot check failed");
        std::cout << kinds[k] << " " << x.speed << " m/s, " << x.range << " m, " << x.seconds << " s, " << x.progress
                  << " m, hit " << x.carHit << " wall " << x.wall << " success " << x.success << std::endl;
    }
}
struct Score {
    int hits = 0, success = 0, car = 0, wall = 0, crash = 0, stop = 0, restart = 0, n = 0;
    double progress = 0, time = 0, impact = 0;
    void add(const Trial &t) {
        ++n;
        hits += t.contact();
        success += t.success;
        car += t.carHit;
        wall += t.wall;
        crash += t.crash;
        stop += t.kind < 2 && t.success;
        restart += t.kind >= 5 && t.kind <= 7 && t.success;
        if (t.contact())
            impact += t.impact;
        // Conversion to a gate time happens only for a completed, unharmed passage.
        if (t.success) {
            progress += 1.;
            time += t.seconds;
        } else if (!t.contact())
            progress += t.approach;
    }
    auto rank() const {
        return std::tuple{success, -crash, -hits, int(std::round(progress * 1000. - impact * 20.)),
                          -int(std::round(time * 120.))};
    }
    std::string csv() const {
        std::ostringstream s;
        s << n << ',' << hits << ',' << car << ',' << wall << ',' << crash << ',' << success << ','
          << success - stop - restart << ',' << stop << ',' << restart << ',' << n - hits - success;
        return s.str();
    }
};
struct Pair {
    int round, first;
    unsigned seed;
    Trial arms[2];
};
const std::string cols =
    "attempts,contact_trials,car_hits,wall_hits,crashes,successes,passes,safe_stops,restarts,incomplete";
std::vector<Pair> batch(unsigned gen, Net incumbent, Net candidate, int rounds, int tasks, int workers, bool classic = false) {
    const bool test = !candidate;
    const int count = rounds * tasks * 26;
    std::vector<Pair> out(count);
    std::atomic<int> next{};
    auto work = [&]() {
        for (;;) {
            int n = next.fetch_add(1);
            if (n >= count)
                return;
            const int i = n % 26, k = n / 26 % tasks, r = n / (26 * tasks);
            auto &p = out[n];
            p.round = r + 1;
            p.seed = test ? 49300000u + n : 100000000u + gen * 10000u + n;
            p.first = test ? 0 : int(RandomStream(p.seed + 9911).below(2));
            for (int side = 0; side < (test ? 1 : 2); ++side) {
                const int arm = (side + p.first) % 2;
                try {
                    p.arms[arm] = run(arm ? candidate : incumbent, i, k, p.seed, classic);
                } catch (const std::exception &e) {
                    next = count;
                    throw std::runtime_error("Seed " + std::to_string(p.seed) + " " + e.what());
                }
            }
            if (!test) {
                auto &a = p.arms[0];
                auto &b = p.arms[1];
                if (a.start != b.start || a.delay != b.delay || a.range != b.range || a.speed != b.speed ||
                    a.goal != b.goal || a.trafficSpeed != b.trafficSpeed || a.attempt != b.attempt)
                    throw std::runtime_error("Unpaired trial");
            }
        }
    };
    std::vector<std::future<void>> jobs;
    for (int j = 0; j < workers; ++j)
        jobs.push_back(std::async(std::launch::async, work));
    for (auto &j : jobs)
        j.get();
    return out;
}
void details(const fs::path &dir, unsigned gen, const std::vector<Pair> &trials, int arms) {
    std::ostringstream csv;
    csv << "gen,round,seed,driver,drill,arm,trial_order,start_m,speed_m_s,approach_m,delay_ticks,progress_m,time_s,car_"
           "hit,wall_hit,crash,success,release_s,exit_speed_m_s,impact,gas_after,brake_after,stalled_fraction,max_"
           "brake_before,braking_fraction_before,reverse_engaged,returned_to_first,target_m,traffic_m_s,placement_retries\n";
    for (auto &pair : trials)
        for (int a = 0; a < arms; ++a) {
            auto &x = pair.arms[a];
            csv << gen << ',' << pair.round << ',' << x.seed << ',' << x.car + 7 << ',' << kinds[x.kind] << ','
                << (a           ? "challenger"
                    : arms == 1 ? "test"
                                : "incumbent")
                << ',' << (a == pair.first ? 1 : 2) << ',' << x.start << ',' << x.speed << ',' << x.range << ','
                << x.delay << ',' << x.progress << ',' << x.seconds << ',' << x.carHit << ',' << x.wall << ','
                << x.crash << ',' << x.success << ',' << x.release << ',' << x.exitSpeed << ',' << x.impact << ','
                << x.gasAfter / std::max(1., x.afterTicks) << ',' << x.brakeAfter / std::max(1., x.afterTicks) << ','
                << x.stalledTicks / std::max(1., x.afterTicks) << ',' << x.preBrakeMax << ','
                << x.preBrakeTicks / std::max(1., x.preTicks) << ',' << x.reversed << ',' << x.forwardAgain << ',' << wrapStation(x.start + int(x.range)) << ',' << x.trafficSpeed << ',' << x.attempt << '\n';
        }
    fs::create_directories(dir);
    write_file_atomic(dir / "trials.csv", csv.str());
}
void evaluateHeld(const fs::path &dest, const Checkpoint &ck, int workers, bool classic = false) {
    auto g = ck.generation();
    const auto dir = dest / ("G" + std::to_string(g));
    std::cout << "Testing G" << g << " on held-out hazards and clear roads." << std::endl;
    auto tests = batch(g, ck.model, {}, 4, classic ? 10 : int(kinds.size()), workers, classic);
    details(dir, g, tests, 1);
    std::array<Score, kinds.size()> totals{};
    Score all;
    for (auto &p : tests) {
        auto &x = p.arms[0];
        totals[x.kind].add(x);
        if (x.kind != 8)
            all.add(x);
    }
    std::ostringstream rows;
    rows << "gen,scenario," << cols << '\n';
    for (int k = 0; k < (classic ? 10 : int(kinds.size())); k++)
        rows << g << ',' << kinds[k] << ',' << totals[k].csv() << '\n';
    rows << g << ",hazards," << all.csv() << '\n';
    write_file_atomic(dir / "results.csv", rows.str());
    std::cout << "TEST " << g << " " << all.csv() << " clear " << totals[8].csv() << std::endl;
}

// A block competes with its last accepted ancestor on fresh paired starts.
// These races are read-only evaluations, never additional mutations or votes.
constexpr unsigned checkEvery = 10;
constexpr int checkStarts = 6;
struct RaceCounts {
    int crashes = 0, finishes = 0, stranded = 0, timedOut = 0;
    void add(const RaceResult &r) {
        for (const auto &d : r.drivers) {
            if (d.crash) ++crashes;
            else if (d.finish) ++finishes;
            else if (d.detail.at("reason").as_string() == "Stranded") ++stranded;
            else ++timedOut;
        }
    }
    Json json() const {
        return Json::object({{"crashes",crashes},{"finishes",finishes},{"stranded",stranded},{"timeouts",timedOut}});
    }
};
bool passes(const RaceCounts &base, const RaceCounts &trial) {
    constexpr int tolerance = checkStarts * driversCount * 5 / 100;
    return trial.crashes <= base.crashes + tolerance && trial.finishes + tolerance >= base.finishes &&
           trial.stranded <= base.stranded + tolerance;
}
Json checkRaces(const fs::path &dir, const Checkpoint &base, const Checkpoint &trial, int workers) {
    const auto g = trial.generation();
    std::cout << "G" << g << " checking six paired starts against G" << base.generation() << std::endl;
    const auto path = dir / "Race check";
    fs::create_directories(path);
    std::array<std::array<RaceCounts,2>,checkStarts> totals{};
    std::array<Json,checkStarts> comparisons{};
    std::atomic<int> next{0};
    auto work = [&]() {
        while (true) {
            int k = next.fetch_add(1);
            if (k >= checkStarts) return;
            const auto pair = shuffledPair((k < 3 ? 400000u : 600000u) + g, k % 3 + 1);
            for (int arm : pair.order) {
                const auto &ck = arm ? trial : base;
                auto race = evaluate(street,ck.model,pair.conditions,Physics::v6);
                totals[k][arm != 0].add(race);
                const auto name = std::to_string(pair.conditions.seed) + (arm ? "-proposal.json" : "-base.json");
                write_json_atomic(path / name,race.json(ck.hash(),versionTag(Physics::v6,street->adelaide->key)));
            }
            comparisons[k] = Json::object({{"seed",pair.conditions.seed},{"proposal_first",pair.order[0] == 5},
                                           {"base",totals[k][0].json()},{"proposal",totals[k][1].json()}});
        }
    };
    std::vector<std::future<void>> jobs;
    for (int j=0;j<std::min(workers,checkStarts);++j)
        jobs.push_back(std::async(std::launch::async,work));
    for (auto &job:jobs) job.get();
    RaceCounts sum[2];
    for (const auto &race : totals) for (int i=0;i<2;++i) {
        sum[i].crashes += race[i].crashes;
        sum[i].finishes += race[i].finishes;
        sum[i].stranded += race[i].stranded;
        sum[i].timedOut += race[i].timedOut;
    }
    const bool accepted = passes(sum[0],sum[1]);
    std::cout << "CHECK G" << g << " crashes " << sum[0].crashes << " -> " << sum[1].crashes
              << " finishes " << sum[0].finishes << " -> " << sum[1].finishes
              << " stranded " << sum[0].stranded << " -> " << sum[1].stranded
              << (accepted ? " accepted" : " rolled back") << std::endl;
    return Json::object({{"base_generation",base.generation()},{"base_hash",base.hash()},
                         {"proposal_hash",trial.hash()},{"base",sum[0].json()},{"proposal",sum[1].json()},
                         {"starts",checkStarts*driversCount},{"max_regression_pp",5},{"accepted",accepted},
                         {"races",Json::array({comparisons.begin(),comparisons.end()})}});
}


void evolve(const fs::path &output, Checkpoint current, int workers, unsigned count) {
    fs::create_directories(output);
    std::string totals = "generation,grid," + cols + ",challengers_retained\n";
    const auto initial = current.generation();
    const auto end = initial + count;
    auto accepted = current;
    if (passes({10,80,60},{18,80,60}) || passes({10,80,60},{10,72,60}) ||
        passes({10,80,60},{10,80,68}) || !passes({10,80,60},{17,73,67}))
        throw std::runtime_error("Invalid race acceptance threshold");
    for (unsigned g = current.generation() + 1; g <= end; ++g) {
        auto dir = output / "Series" / ("Gen" + std::to_string(g));
        if (fs::exists(dir / "selection.json")) {
            auto saved = read_json(dir / "selection.json");
            if (saved.at("training").as_string() != "avoidance-v7" || saved.at("parent").as_string() != current.hash())
                throw std::runtime_error("Unexpected parent");
            current = Checkpoint::load(dir / "GRID");
            if (current.hash() != saved.at("grid").as_string())
                throw std::runtime_error("Unexpected grid");
            if (saved.at("generation").get<unsigned>() != g || current.generation() != g)
                throw std::runtime_error("Generation mismatch");
            if (auto check = saved.find("race_check"); check && !check->is_null()) {
                if (check->at("base_hash").as_string() != accepted.hash())
                    throw std::runtime_error("Wrong comparison grid");
                if (check->at("accepted").as_bool()) accepted = current;
                else if (current.hash() != accepted.hash()) throw std::runtime_error("Rollback mismatch");
            } else if ((g-initial) % checkEvery == 0 || g == end)
                throw std::runtime_error("Missing race check");
            totals += saved.at("summary").as_string();
            continue;
        }
        std::cout << "Starting G" << g << " drills." << std::endl;
        auto parent = withRecoveryInputs(current.model);
        const Inheritance inheritance{parent};
        auto candidate = obstacleChallenger(*inheritance.model, g);
        auto pairs = batch(g, parent, candidate, 3, int(kinds.size()), workers);
        details(dir, g, pairs, 2);
        std::array<std::array<std::array<Score, 2>, 3>, 26> points{};
        Score inc, chall, chosen;
        for (auto &p : pairs) {
            for (int a = 0; a < 2; ++a)
                points[p.arms[a].car][p.round - 1][a].add(p.arms[a]);
            inc.add(p.arms[0]);
            chall.add(p.arms[1]);
        }
        auto generations = current.generations();
        std::array<int, 26> select{}, ids{};
        int retained = 0;
        std::ostringstream decisions;
        decisions << "driver,round1,round2,round3,challenger_wins,selected,challenger_control_donor\n";
        for (int i = 0; i < 26; ++i) {
            decisions << i + 7;
            int votes = 0;
            for (auto &r : points[i]) {
                bool win = r[1].rank() > r[0].rank();
                votes += win;
                decisions << ',' << (win ? "challenger" : "incumbent");
            }
            if (votes >= 2) {
                select[i] = 1;
                ids[i] = 5;
                generations[i] = g;
                ++retained;
            }
            decisions << ',' << votes << ',' << (select[i] ? "challenger" : "incumbent") << ',' << inheritance.donors[i]
                      << '\n';
        }
        std::array<Score, driversCount> individual{};
        for (auto &p : pairs) {
            const auto &picked = p.arms[select[p.arms[0].car]];
            chosen.add(picked);
            individual[picked.car].add(picked);
        }
        Json merit = Json::array();
        // A clean completion outranks any difference in the number of contacts.
        for (const auto &s : individual)
            merit.push_back(s.success * 100 - s.crash * 2 - s.hits);
        write_file_atomic(dir / "choices.csv", decisions.str());
        auto model = mix(*parent, *candidate, select);
        auto labels = Json::array({ids.begin(), ids.end()});
        Json::Object fields{{"generation", g},         {"parent", current.hash()},
                            {"choices", labels},       {"training", "avoidance-v7"},
                            {"control_scores", merit}, {"control_donors", inheritance.labels()}};
        fields["independent_controls"] = true;
        Json check;
        if ((g-initial) % checkEvery == 0 || g == end) {
            auto proposal = Checkpoint::save(dir / "Proposal",model,generations,fields);
            check = checkRaces(dir,accepted,proposal,workers);
            if (check.at("accepted").as_bool()) {
                accepted = proposal;
            } else {
                // Keep the failed proposal and votes for analysis. Both continuation
                // checkpoints must contain the last accepted weights and ancestry.
                model = accepted.model;
                generations = accepted.generations();
                fields.erase("choices");
                fields.erase("control_scores");
                fields["restored_from"] = accepted.generation();
                fields["restored_hash"] = accepted.hash();
            }
        }
        auto mixed = Checkpoint::save(dir / "Mixed", model, generations, fields);
        if (!check.is_null() && mixed.hash() != accepted.hash())
            throw std::runtime_error("Accepted weights were not restored");
        fs::create_directories(dir / "GRID");
        if (!fs::exists(dir / "GRID" / "actor.npz"))
            fs::copy_file(dir / "Mixed" / "actor.npz", dir / "GRID" / "actor.npz");
        auto grid = Checkpoint::save(dir / "GRID", model, generations, fields);
        if (mixed.hash() != grid.hash())
            throw std::runtime_error("Different grid");
        const auto label = std::to_string(g) + ",";
        const auto summary = label + "incumbent," + inc.csv() + ",\n" + label + "challenger," + chall.csv() + ",\n" +
                             label + "selected," + chosen.csv() + "," + std::to_string(retained) + "\n";
        write_json_atomic(dir / "selection.json",
                          Json::object({{"generation", g},
                                        {"parent", current.hash()},
                                        {"grid", grid.hash()},
                                        {"driver_choices", labels},
                                        {"race_check", check},
                                        {"independent_controls",true},
                                        {"rounds", 3},
                                        {"drills_per_round", int(kinds.size())},
                                        {"training", "avoidance-v7"},
                                        {"control_donors", inheritance.labels()},
                                        {"summary", summary},
                                        {"method", "independent paired avoidance, best of three"}}));
        totals += summary;
        write_file_atomic(output / "Generation results.csv", totals);
        current = std::move(grid);
        std::cout << "SAVED G" << g << " " << chosen.csv() << " retained " << retained << std::endl;
    }
}
} // namespace drills
int wmain(int argc, wchar_t **argv) try {
    using namespace drills;
    if (argc != 3 && argc != 6 && argc != 7)
        throw std::runtime_error("assets founder [test|classic output workers | train output workers generations]");
    init(argv[1]);
    fs::path src = argv[2];
    auto ck = Checkpoint::load(src / "GRID");
    if (argc == 3) {
        smoke(ck.model);
        return 0;
    }
    std::wstring mode = argv[3];
    fs::path out = argv[4];
    int workers = std::stoi(argv[5]);
    if (workers < 1 || workers > 10)
        throw std::runtime_error("Bad worker count");
    if ((mode == L"test" || mode == L"classic") && argc == 6)
        evaluateHeld(out, ck, workers, mode == L"classic");
    else if (mode == L"train" && argc == 7) {
        const int count = std::stoi(argv[6]);
        if (count <= 0 || count > 10000 || ck.generation() > 390000)
            throw std::runtime_error("Bad generation count");
        evolve(out, ck, workers, unsigned(count));
    } else
        throw std::runtime_error("Invalid training command");
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << std::endl;
    return 1;
}
