#include "federation_control.hpp"
#include "career_internal.hpp"
#include "live.hpp"
#include "weather.hpp"
#include <cctype>
#include <format>

namespace df::federation {
using namespace career;
using namespace career::detail;

namespace {

bool active(const Race& race,std::size_t i) {
    return !race.cars.at(i).retired && !race.cars.at(i).finished;
}

bool running(const Race& race) {
    return std::ranges::any_of(race.cars,[](const Car& car) { return !car.retired && !car.finished; });
}

bool wheelObstruction(const Race& race) {
    const auto* live=race.live();
    const auto& track=race.settings().track;
    if (!live || !track || !track->circuit) return false;
    for (const auto& entry:live->entries)
        if (const auto& wheel=entry.health.lost;wheel && wheel->obstruction(*track->circuit,race.elapsed)) return true;
    return false;
}

double deepestWater(const Race& race) {
    const auto* weather=race.environment();
    return weather ? std::ranges::max(weather->sector) : 0;
}

std::string shortName(std::string_view name) {
    std::string surname(name.substr(name.find_last_of(' ')+1));
    std::ranges::transform(surname,surname.begin(),[](unsigned char c) { return static_cast<char>(std::toupper(c)); });
    return surname;
}

} // namespace

RaceControl::RaceControl(const SessionSpec& session) : seed_(session.seed) {
    const auto& setup=session.setup["safety"];
    protection_=integer(setup,"safety");
    facilities_=integer(setup,"facilities");
    require(in(protection_,1,5) && in(facilities_,0,3),"Invalid race control safety setup.");
    caution_=toFixed<int>(setup["caution"]);
    for (std::size_t i=0;i<gridSize;++i) {
        const auto& entry=session.grid[i];
        require(in(caution_[i],0,45),"Invalid driver's restart caution.");
        aggression_[i]=entry.attack;
        owners_[i]=entry.team;
        names_[i]=shortName(entry.name);
    }
}

std::string_view RaceControl::flag(const Race& race) const {
    const auto phase=race.live()->director.phase;
    if (notice_.pending || phase==Flag::red || phase==Flag::restart) return "RED";
    if (race.elapsed<yellowUntil_ || wheelObstruction(race) || phase==Flag::yellow || phase==Flag::doubleYellow ||
        phase==Flag::safety || phase==Flag::in) return "YELLOW";
    return "GREEN";
}

void RaceControl::regulate(Race& race) const {
    race.live()->director.federationYellowUntil=wheelObstruction(race)
        ? std::max(yellowUntil_,race.elapsed+2*tickSeconds) : yellowUntil_;
}

void RaceControl::log(Race& race,std::string message) {
    interventions_.push_back(std::format("{:.1f}s   {}",race.elapsed,message));
    race.live()->event(race,0,LiveEvent::Kind::flag,message);
    notice_.message=std::move(message);
}

void RaceControl::requestDrivers(const Race& race) {
    notice_.objectors.clear();
    std::string names;
    for (std::size_t i=0;i<gridSize;++i) if (active(race,i)) {
        const auto limit=79-caution_[i]+(aggression_[i]-.5)*28+3*facilities_;
        if (notice_.risk<=limit) continue;
        notice_.objectors.push_back(static_cast<int>(i));
        if (!names.empty()) names+=", ";
        names+=names_[i];
    }
    notice_.ballot=names.empty() ? "All remaining drivers accept the restart." : names+" seek a longer clearance.";
}

void RaceControl::caution(Race& race,double seconds) {
    ++notice_.cautions;
    yellowUntil_=std::max(yellowUntil_,race.elapsed+seconds);
    regulate(race);
}

void RaceControl::suspend(Race& race,int delay,std::string_view cause) {
    ++notice_.stoppages;
    notice_.pending=true;
    notice_.extended=false;
    notice_.delay=std::clamp(delay,3,360);
    log(race,std::format("Red flag. {}. Officials propose a {} min hold.",cause,notice_.delay));
    requestDrivers(race);
}

void RaceControl::afterStep(Race& race) {
    auto& live=*race.live();
    int recovery=0;
    bool severe=false;
    while (processed_<live.majorImpacts.size()) {
        const auto& hit=live.majorImpacts[processed_++];
        auto assessed=assess(hit.driver,hit.elapsed,hit.hit,seed_,protection_,facilities_);
        const int condition=integer(assessed,"medical");
        if (condition) live.retire(race,hit.driver,"Medical stop");
        recovery=std::max(recovery,integer(assessed,"recovery"));
        severe|=condition>=2 || hit.hit.speed>=28;
        incidentAt_=hit.elapsed;
        reports_.push_back(std::move(assessed));
    }
    regulate(race);
    if (!running(race) || notice_.pending || (!recovery && race.ticks()%120!=0)) return;
    const auto now=race.elapsed;
    if (!recovery && reviewAt_>=0 && now-reviewAt_<22) return;
    const auto water=deepestWater(race);
    const auto hazards=std::ranges::count_if(live.hazards.objects,[&](const Hazard& h) {
        return h.expires>now && h.radius>=.5;
    });
    bool exposed=false;
    for (std::size_t i=0;i<gridSize;++i)
        exposed|=active(race,i) && race.vehicle(i).wheels.state.aquaplaning;
    const auto* weather=race.environment();
    const bool flooded=water>.82 && (exposed || (weather && weather->rain>.77));
    if (!recovery && hazards<3 && !flooded) return;
    reviewAt_=now;
    notice_.risk=roundEven(std::min(100.,18*water+9.*static_cast<double>(hazards)+35*flooded+recovery*1.05+12*exposed));
    const int delay=recovery+3*static_cast<int>(hazards)+16*flooded;
    if (severe || flooded || notice_.risk>=61)
        suspend(race,delay,recovery ? "Incident recovery" : flooded ? "Standing water" : "Debris on track");
    else {
        caution(race,std::min(18.,5+.45*delay));
        notice_.extended=false;
        log(race,"Yellow flags. Slow for recovery crews.");
    }
}

void RaceControl::object(Race& race) {
    ++notice_.disputes;
    notice_.extended=true;
    const auto hazards=race.live()->hazards.objects.size();
    if (!notice_.pending) {
        notice_.risk=roundEven(std::min(100.,deepestWater(race)*50+12.*static_cast<double>(hazards)+24*(flag(race)=="YELLOW")));
        reviewAt_=race.elapsed;
    }
    if (notice_.risk<38 && notice_.objectors.empty()) {
        log(race,"Race director rejects the objection. No extra recovery time.");
        return;
    }
    ++notice_.conceded;
    if (!notice_.pending) suspend(race,10+static_cast<int>(hazards),"Conditions reviewed");
    notice_.extended=true;
    notice_.delay=std::min(540,notice_.delay+15);
    notice_.risk=std::max(0,notice_.risk-37);
    requestDrivers(race);
    log(race,std::format("Review upheld. Marshals have {} minutes to clear the course.",notice_.delay));
}

void RaceControl::release(Race& race) {
    auto& live=*race.live();
    for (const auto driver:notice_.objectors) {
        const auto i=static_cast<std::size_t>(driver);
        if (active(race,i) && notice_.risk+caution_[i]>95+12*aggression_[i]) {
            live.retire(race,i,"Boycott");
            boycotts_.push_back(driver);
        }
    }
    notice_.minutes+=notice_.delay;
    notice_.pending=false;
    notice_.delay=0;
    notice_.objectors.clear();
    notice_.ballot.clear();
    live.hazards.objects.clear();
    if (running(race)) {
        caution(race,notice_.extended ? 10 : 6);
        log(race,"Race resumes under caution. Watch the marshal posts.");
    } else log(race,"No cars remaining. Officials close the race.");
}

void RaceControl::withdraw(Race& race) {
    auto& live=*race.live();
    for (std::size_t i=0;i<gridSize;++i) if (owners_[i]==0 && active(race,i)) {
        live.retire(race,i,"Withdrawn");
        withdrawn_.push_back(static_cast<int>(i));
    }
    if (notice_.pending) requestDrivers(race);
    log(race,"Your team withdrew from the race.");
    if (!running(race)) notice_.pending=false;
}

bool RaceControl::act(Race& race,RaceAction action) {
    if (!running(race)) return false;
    switch (action) {
    case RaceAction::object:
        if (notice_.extended) return false;
        object(race);
        return true;
    case RaceAction::release:
        if (!notice_.pending) return false;
        release(race);
        return true;
    case RaceAction::withdraw:
        for (std::size_t i=0;i<gridSize;++i) if (owners_[i]==0 && active(race,i)) {
            withdraw(race);
            return true;
        }
        return false;
    }
    return false;
}

bool RaceControl::beforeStep(Race& race,bool unattended) {
    if (notice_.pending) {
        if (!unattended) return false;
        if (!notice_.objectors.empty() && !notice_.extended) object(race);
        release(race);
    }
    regulate(race);
    return true;
}

Json RaceControl::save() const {
    return Json::object({{"reports",reports_},{"minutes",notice_.minutes},{"cautions",notice_.cautions},
        {"stoppages",notice_.stoppages},{"disputes",notice_.disputes},{"conceded",notice_.conceded},
        {"interventions",interventions_},{"objectors",toArray(notice_.objectors)},{"boycotts",toArray(boycotts_)},
        {"withdrawn",toArray(withdrawn_)},{"incident_at",incidentAt_},{"review_at",reviewAt_},{"yellow_until",yellowUntil_},
        {"pending",notice_.pending},{"extended",notice_.extended},{"delay",notice_.delay},{"risk",notice_.risk},
        {"message",notice_.message},{"ballot",notice_.ballot}});
}

Json RaceControl::report() const {
    auto result=save();
    result["protection"]=protection_;
    result["facilities"]=facilities_;
    return result;
}

} // namespace df::federation
