#include "research.hpp"

#include <cmath>

namespace df::research {
namespace {

struct Pose {
    double progress, x, y, vx, vy, side, speed;
    bool active, finished;
    bool racing() const { return active && !finished; }
};

double seconds(unsigned tick) { return tick*tickSeconds; }
double round5(double value) { return std::nearbyint(value*100000.)/100000.; }

int fault(const Pose& a,const Pose& b)
{
    const double dx = b.x-a.x, dy = b.y-a.y, length = std::max(.1,std::hypot(dx,dy));
    const double closing = ((a.vx-b.vx)*dx+(a.vy-b.vy)*dy)/length;
    if (closing < 3.) return -1;
    const double gap = std::remainder(b.progress-a.progress,courseMetres);
    if (std::abs(gap) >= 3.6) return gap > 0. ? 0 : 1;
    const double slide = std::abs(a.side)-std::abs(b.side);
    return slide > 2.5 ? 0 : slide < -2.5 ? 1 : -1;
}

struct Pass {
    int driver, rival, lap;
    double time, distance, bonus = 0.;
    std::optional<double> credited;
};

struct Fight {
    double start;
    int leader, samples;
};

struct Entry {
    double lastIncident = -100., cost = 0., bonus = 0.;
    int contacts = 0, faults = 0, cleanPasses = 0, defences = 0;
    std::optional<unsigned> retired;
};

using Pair = std::pair<int,int>;
Pair pairOf(int a, int b) { return a < b ? Pair{a,b} : Pair{b,a}; }
void indexCheck(int i)
{
    if (i < 0 || i >= driversCount) throw std::invalid_argument("Invalid research judge driver index.");
}

} // namespace

class Judge::Impl {
public:
    const drivers::Road& road;
    std::array<std::array<Pose,driversCount>,4> history{};
    std::array<Entry,driversCount> entries{};
    std::array<std::array<bool,driversCount>,driversCount> ahead{}, paid{};
    std::array<double,driversCount> progress{};
    Actor::Order ranking{};
    unsigned nextTick = 0;
    std::size_t processedPasses = 0;
    std::vector<Pass> passes;
    std::map<Pair,std::size_t> awaiting;
    std::map<Pair,Fight> fights;
    std::map<Pair,double> recentContact;
    Json collisions = Json::array(), penalties = Json::array(), defences = Json::array();

    Impl(const Case& course, const drivers::Road& layout) : road(layout)
    {
        if (road.points.size() != courseMetres) throw std::invalid_argument("Invalid research judge road.");
        std::array<bool,driversCount> seen{};
        for (int slot = 0; slot < driversCount; ++slot) {
            const auto driver = course.grid[slot]-7;
            indexCheck(driver);
            if (seen[driver]) throw std::invalid_argument("Invalid research judge starting order.");
            seen[driver] = true;
            ranking[slot] = driver;
            for (int front = 0; front < slot; ++front) {
                const auto rival = course.grid[front]-7;
                indexCheck(rival);
                ahead[driver][rival] = true;
            }
        }
    }

    auto& frame(unsigned tick) { return history[tick % history.size()]; }
    const auto& frame(unsigned tick) const { return history[tick % history.size()]; }

    void incident(unsigned tick,int index,std::string_view reason,double cost)
    {
        indexCheck(index);
        if (!std::isfinite(cost) || cost < 0. || reason.empty()) throw std::invalid_argument("Invalid research incident.");
        auto& driver = entries[index];
        driver.lastIncident = seconds(tick);
        driver.cost += cost;
        penalties.push_back(Json::array({round5(driver.lastIncident),index+7,reason,cost}));
    }

    void update(unsigned tick,const std::array<Pose,driversCount>& cars,const Actor::PitBoard& pits)
    {
        const double now = seconds(tick);
        auto racePhase = [&](int i) { return pits[i].phase == PitPhase::race; };
        for (; processedPasses < passes.size(); ++processedPasses) {
            const auto& pass = passes[processedPasses];
            const auto key = pairOf(pass.driver,pass.rival);
            awaiting.erase(key);
            fights.erase(key);
            if (!paid[key.first][key.second] && racePhase(pass.driver) && racePhase(pass.rival))
                awaiting[key] = processedPasses;
        }
        for (auto pos = awaiting.begin(); pos != awaiting.end();) {
            auto& pass = passes[pos->second];
            const int i = pass.driver, j = pass.rival;
            const bool spoiled = !cars[i].racing() || !cars[j].racing() || progress[i] <= progress[j] ||
                                 std::max(entries[i].lastIncident,entries[j].lastIncident) >= pass.time-1.;
            if (spoiled) {
                pos = awaiting.erase(pos);
            } else if (now-pass.time >= 5.-1e-8) {
                paid[pos->first.first][pos->first.second] = true;
                pass.bonus = pass.lap > 1 ? 3. : 2.;
                pass.credited = now;
                ++entries[i].cleanPasses;
                entries[i].bonus += pass.bonus;
                pos = awaiting.erase(pos);
            } else {
                ++pos;
            }
        }
        if (tick % 12 || now < 12.) return;
        std::array<std::array<bool,driversCount>,driversCount> nearby{};
        for (int position = 0; position < driversCount-1; ++position) {
            const int i = ranking[position], j = ranking[position+1];
            if (!racePhase(i) || !racePhase(j) || !cars[i].racing() || !cars[j].active) continue;
            const auto key = pairOf(i,j);
            const double gap = progress[i]-progress[j];
            if (paid[key.first][key.second] || awaiting.contains(key) ||
                std::max(entries[i].lastIncident,entries[j].lastIncident) > now-3. || gap < 0. || gap > 23.) continue;
            nearby[key.first][key.second] = true;
            const auto& a = cars[i];
            const auto& b = cars[j];
            const auto speed = std::min(a.speed,b.speed);
            const bool alongside = gap < 4.2 && speed > 15. && std::hypot(a.x-b.x,a.y-b.y) > gap+.32;
            auto fight = fights.find(key);
            if (fight != fights.end() && (fight->second.leader != i || now-fight->second.start > 10.)) {
                fights.erase(fight);
                fight = fights.end();
            }
            if (alongside) {
                if (fight == fights.end()) fights.emplace(key,Fight{now,i,1});
                else ++fight->second.samples;
            } else if (fight != fights.end() && gap > 10.) {
                if (fight->second.samples >= 6 && now-fight->second.start >= 2. && speed > 8.) {
                    paid[key.first][key.second] = true;
                    ++entries[i].defences;
                    entries[i].bonus += .5;
                    defences.push_back(Json::object({{"time",now},{"driver",i+7},{"rival",j+7},{"bonus",.5}}));
                }
                fights.erase(fight);
            }
        }
        std::erase_if(fights,[&](const auto& item) { return !nearby[item.first.first][item.first.second]; });
    }
};

Judge::Judge(const Case& race, const drivers::Road& road) : self_(std::make_unique<Impl>(race,road)) {}
Judge::~Judge() = default;
Judge::Judge(Judge&&) noexcept = default;
Judge& Judge::operator=(Judge&&) noexcept = default;

void Judge::observe(unsigned tick,const Actor::Grid& field,const Actor::PitBoard& pits,const Actor::Order& order)
{
    auto& j = *self_;
    if (tick != j.nextTick) throw std::logic_error("Research judge calls must follow simulation ticks.");
    auto& current = j.frame(tick);
    for (int i = 0; i < driversCount; ++i) {
        const auto& o = field[i];
        const auto& c = o.motion;
        int index = static_cast<int>(std::nearbyint(o.progress)) % courseMetres;
        if (index < 0) index += courseMetres;
        const auto& p = j.road.points[index];
        current[i] = {o.progress,c.x,c.y,c.vx,c.vy,c.vy*p.dx-c.vx*p.dy,c.speed,c.active,o.finished};
        if (!c.active && !o.finished && !j.entries[i].retired) j.entries[i].retired = tick;
    }
    ++j.nextTick;
    if (tick && (tick % decisionTicks == 0 || j.processedPasses != j.passes.size())) j.update(tick,current,pits);
    if (tick % decisionTicks) return;
    for (int driver : order) indexCheck(driver);
    j.ranking = order;
    for (int i = 0; i < driversCount; ++i) j.progress[i] = current[i].progress;
    for (int i = 0; i < driversCount; ++i) {
        if (!current[i].racing()) continue;
        for (int rival = 0; rival < driversCount; ++rival) {
            if (!j.ahead[i][rival] || !current[rival].racing() || j.progress[i]-j.progress[rival] < 4.6) continue;
            const auto completed = field[i].timedLaps < 0 ? int(j.progress[i]/courseMetres) : field[i].timedLaps;
            const auto lap = 1+std::clamp(completed,0,raceRules.laps-1);
            j.passes.push_back({i,rival,lap,seconds(tick),j.progress[i],0.,{}});
            j.ahead[i][rival] = false;
            j.ahead[rival][i] = true;
        }
    }
}

bool Judge::contact(unsigned tick,int first,int second)
{
    indexCheck(first);
    indexCheck(second);
    auto& j = *self_;
    if (tick == 0 || tick != j.nextTick || first == second) throw std::logic_error("Invalid research contact timestamp or pair.");
    const auto pair = pairOf(first,second);
    const double now = seconds(tick);
    auto previous = j.recentContact.try_emplace(pair,-1.).first;
    const bool newContact = now-previous->second > .35;
    previous->second = now;
    if (!newContact) return false;
    const auto& old = j.frame(tick >= 4 ? tick-4 : 0);
    const auto& current = j.frame(tick-1);
    const int a = pair.first, b = pair.second;
    const int guess = fault(old[a],old[b]);
    int culprit = guess == 0 ? a : guess == 1 ? b : -1;
    const auto stale = [&](int i) { return j.entries[i].retired && seconds(*j.entries[i].retired) < now-.1; };
    if (stale(b)) culprit = a;
    if (stale(a)) culprit = b;
    j.collisions.push_back(Json::object({{"time",now},{"pair",Json::array({a+7,b+7})},
        {"fault",culprit<0?Json(nullptr):Json(culprit+7)}}));
    for (int driver : {a,b}) {
        if (!current[driver].racing()) continue;
        const bool initiated = driver == culprit;
        ++j.entries[driver].contacts;
        if (initiated) ++j.entries[driver].faults;
        j.incident(tick,driver,initiated?"initiated contact":"contact",initiated?10.:2.);
    }
    return true;
}

void Judge::incident(unsigned tick,int driver,std::string_view reason,double cost)
{
    self_->incident(tick,driver,reason,cost);
}

void Judge::apply(RaceResult& race) const
{
    const auto& j = *self_;
    auto order = std::vector<std::pair<double,int>>();
    for (const auto& driver : race.drivers) if (driver.finish) order.emplace_back(*driver.finish,driver.number);
    std::sort(order.begin(),order.end());
    std::array<int,driversCount> ranks{};
    for (int place = 0; place < static_cast<int>(order.size()); ++place) ranks.at(order[place].second-7) = place+1;
    for (int i = 0; i < driversCount; ++i) {
        auto& d = race.drivers[i];
        const auto& source = j.entries[i];
        const auto rank = ranks[i];
        const auto points = rank ? 27-rank : 0;
        d.contacts = source.contacts;
        d.cost = source.cost;
        d.bonus = rank ? source.bonus : 0.;
        d.detail["position"] = rank ? Json(rank) : Json(nullptr);
        d.detail["position_change"] = rank ? Json(d.slot-rank) : Json(nullptr);
        d.detail["points"] = points;
        d.detail["reward"] = points+d.bonus-d.cost;
        d.detail["net"] = d.detail.at("reward");
        d.detail["clean_passes"] = source.cleanPasses;
        d.detail["defences"] = source.defences;
        d.detail["faults"] = source.faults;
        d.detail["final"] = true;
    }
    race.contacts = int(j.collisions.size());
    race.detail["passes"] = j.passes.size();
    race.detail["collisions_log"] = j.collisions;
    race.detail["penalties"] = j.penalties;
    race.detail["defences"] = j.defences;
    Json moves = Json::array();
    for (const auto& pass : j.passes) moves.push_back(Json::object({{"time",pass.time},{"driver",pass.driver+7},{"rival",pass.rival+7},
        {"distance",pass.distance},{"lap",pass.lap},{"bonus",pass.bonus},{"credited",pass.credited?Json(*pass.credited):Json(nullptr)}}));
    race.detail["overtakes"] = std::move(moves);
}

} // namespace df::research
