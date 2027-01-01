#include "career_internal.hpp"
#include <numeric>
#include <tuple>

namespace df::career::detail {
namespace {

bool validTime(double time) { return time>0 && time<1e9 && std::isfinite(time); }

double timing(const std::optional<double>& time) { return time.value_or(std::numeric_limits<double>::infinity()); }

void permutation(Positions indices) {
    std::ranges::sort(indices);
    require(indices==carOrder,"Each driver must appear exactly once.");
}

struct Row {
    Standing standing;
    Positions finishes{};
};

bool ranksAhead(const Row& left,const Row& right) {
    const auto& a=left.standing;
    const auto& b=right.standing;
    if (a.excluded!=b.excluded) return !a.excluded;
    if (a.points!=b.points) return a.points>b.points;
    if (left.finishes!=right.finishes) return left.finishes>right.finishes;
    if (a.scores!=b.scores)
        return std::lexicographical_compare(b.scores.rbegin(),b.scores.rend(),a.scores.rbegin(),a.scores.rend());
    return a.index<b.index;
}

} // namespace

Json timesJson(const Times& times) {
    Json::Array result;
    for (const auto& time:times) result.emplace_back(time ? Json(*time) : Json());
    return Json::array(std::move(result));
}

Times readTimes(const Json& column) {
    const auto& raw=column.as_array();
    require(raw.size()==gridSize,"Missing a driver's timing data.");
    Times result;
    for (std::size_t i=0;i<raw.size();++i) {
        if (raw[i].is_null()) continue;
        const auto value=raw[i].as_number();
        require(validTime(value),"Invalid timing data.");
        result[i]=value;
    }
    return result;
}

RaceRecord RaceRecord::load(const Json& row) {
    RaceRecord record;
    record.track=str(row,"track");
    record.seed=row["seed"].get<std::uint32_t>();
    record.entry=optional(row,"entry");
    auto& result=record.result;
    result.weather=str(row,"weather");
    result.grid=toFixed<int>(row["grid"]);
    result.order=toFixed<int>(row["order"]);
    result.laps=toFixed<int>(row["laps"]);
    result.qualifying=readTimes(row["qualifying"]);
    result.finish=readTimes(row["finish"]);
    result.reasons=toFixed<std::string>(row["reasons"]);
    if (present(row,"fastest")) {
        const auto& fastest=row["fastest"];
        require(fastest.is_array() && fastest.size()==2,"Invalid fastest lap.");
        result.fastest=std::pair{fastest.at(0).get<int>(),fastest.at(1).as_number()};
    }
    return record;
}

Json RaceRecord::save() const {
    auto row=Json::object({{"track",track},{"seed",seed},{"weather",result.weather},{"grid",toArray(result.grid)},
        {"order",toArray(result.order)},{"qualifying",timesJson(result.qualifying)},{"finish",timesJson(result.finish)},
        {"laps",toArray(result.laps)},{"reasons",toArray(result.reasons)},{"fastest",Json()}});
    if (result.fastest) row["fastest"]=Json::array({result.fastest->first,result.fastest->second});
    if (!entry.is_null()) row["entry"]=entry;
    return row;
}

void RaceRecord::validate(std::string_view expectedTrack,std::uint32_t expectedSeed,int distance) const {
    require(track==expectedTrack && seed==expectedSeed,"This result is for a different championship round.");
    require(result.weather=="DRY" || result.weather=="MIXED" || result.weather=="RAIN","Unknown race conditions.");
    permutation(result.grid);
    permutation(result.order);
    bool excluded=false;
    for (std::size_t i=0;i<gridSize;++i) {
        require(in(result.laps[i],0,distance),"Invalid lap count.");
        require(!result.finish[i] || validTime(*result.finish[i]),"Invalid finish time.");
        require(!result.qualifying[i] || validTime(*result.qualifying[i]),"Invalid qualifying time.");
        excluded|=!entry.is_null() && result.laps[i]==distance && result.reasons[i]=="Disqualified";
    }
    if (result.fastest) require(in(result.fastest->first,0,5) && validTime(result.fastest->second),"Invalid fastest lap.");
    if (const auto first=winner()) require(result.laps[static_cast<std::size_t>(*first)]==distance || excluded,
                                           "Race winner did not cover the race distance.");
    const auto byFinish=[&](int index) {
        const auto i=static_cast<std::size_t>(index);
        return std::tuple{!result.finish[i].has_value(),result.finish[i] ? -result.laps[i] : 0,timing(result.finish[i])};
    };
    require(std::ranges::is_sorted(result.order,{},byFinish),"Classification disagrees with finish times or lap counts.");
    require(std::ranges::is_sorted(result.grid,{},[&](int index) { return timing(result.qualifying[static_cast<std::size_t>(index)]); }),
            "Grid order disagrees with qualifying times.");
}

std::optional<int> RaceRecord::winner() const {
    const auto first=result.order.front();
    return result.finish.at(static_cast<std::size_t>(first)) ? std::optional{first} : std::nullopt;
}

std::optional<int> RaceRecord::pole() const {
    const auto first=result.grid.front();
    return result.qualifying.at(static_cast<std::size_t>(first)) ? std::optional{first} : std::nullopt;
}

int RaceRecord::position(int car) const {
    return static_cast<int>(std::ranges::find(result.order,car)-result.order.begin());
}

int RaceRecord::points(int car) const {
    if (!result.finish.at(static_cast<std::size_t>(car))) return 0;
    const auto slot=static_cast<std::size_t>(position(car));
    return entry.is_null() ? standardPoints.at(slot) : entry["scale"].at(slot).get<int>();
}

void validateEntry(const Json& reg,const Json& entry) {
    require(entry.is_object() && entry["scale"]==reg["scale"],"Entry points do not match the register.");
    const auto kind=str(entry,"kind");
    require(std::ranges::find(entryKinds,kind)!=entryKinds.end(),"Unknown entry licence.");
    const auto people=toFixed<int>(entry["people"]);
    const auto owners=toFixed<int>(entry["owners"]);
    const auto nominated=toFixed<bool>(entry["nominated"]);
    std::set<int> drivers;
    std::map<int,std::pair<int,int>> cars;
    for (std::size_t i=0;i<gridSize;++i) {
        require(in(people[i],0,count(reg["names"])-1) && in(owners[i],0,count(reg["teams"])-1),"Entry is outside the register.");
        require(drivers.insert(people[i]).second,"Each driver may enter only once.");
        auto& [total,votes]=cars[owners[i]];
        ++total;
        votes+=nominated[i];
    }
    for (const auto& [team,entries]:cars) {
        static_cast<void>(team);
        require(entries.second==std::min(2,entries.first),"Nominate two scoring cars before qualifying.");
    }
}

std::vector<Standing> standings(const Json& season,bool constructors,int through,
                                const std::vector<std::string>& teams,const std::vector<std::string>& names) {
    const auto& records=array(season,"records");
    require(in(through,0,static_cast<int>(records.size())),"Choose a completed round.");
    auto pool=constructors ? std::set{0,1,2} : std::set{0,1,2,3,4,5};
    const auto& reg=optional(season,"register");
    const bool registered=!reg.is_null();
    const auto label=registered ? strings(reg[constructors ? "teams" : "names"]) : constructors ? teams : names;
    const int keep=registered ? count(reg["calendar"])-integer(reg,"drop") : seasonRounds-2;
    std::vector<RaceRecord> races;
    for (int i=0;i<through;++i) {
        races.push_back(RaceRecord::load(records.at(static_cast<std::size_t>(i))));
        if (registered) {
            const auto column=toFixed<int>(races.back().entry[constructors ? "owners" : "people"]);
            pool.insert(column.begin(),column.end());
        }
    }
    std::vector<Row> rows;
    for (int index:pool) {
        auto& row=rows.emplace_back();
        auto& stats=row.standing;
        stats.index=index;
        if (index<static_cast<int>(label.size())) stats.name=label.at(static_cast<std::size_t>(index));
        else if (index<static_cast<int>(names.size()) && !constructors) stats.name=names.at(static_cast<std::size_t>(index));
        stats.excluded=constructors && registered && has(reg["excluded"],index);
        for (const auto& race:races) {
            int score=0;
            for (int i=0;i<6;++i) {
                bool counts=constructors ? i/2==index : i==index;
                if (registered) {
                    counts=constructors ? item(race.entry["owners"],i).get<int>()==index && item(race.entry["nominated"],i).as_bool()
                        : item(race.entry["people"],i).get<int>()==index;
                }
                if (!counts) continue;
                ++stats.starts;
                if (race.result.finish[static_cast<std::size_t>(i)]) {
                    ++row.finishes[static_cast<std::size_t>(race.position(i))];
                    score+=race.points(i);
                } else ++stats.retirements;
                stats.poles+=race.pole()==i;
                stats.fastest+=race.result.fastest && race.result.fastest->first==i;
            }
            stats.scores.push_back(score);
        }
        stats.gross=std::accumulate(stats.scores.begin(),stats.scores.end(),0);
        stats.points=stats.gross;
        if (!constructors && through>keep) {
            std::vector<int> order(static_cast<std::size_t>(through));
            std::iota(order.begin(),order.end(),0);
            std::ranges::stable_sort(order,std::greater{},[&](int r) { return stats.scores[static_cast<std::size_t>(r)]; });
            stats.dropped.assign(order.begin()+keep,order.end());
            std::ranges::sort(stats.dropped);
            for (int i:stats.dropped) stats.points-=stats.scores[static_cast<std::size_t>(i)];
        }
        if (stats.excluded) stats.points=0;
        stats.wins=row.finishes.front();
        stats.podiums=std::accumulate(row.finishes.begin(),row.finishes.begin()+3,0);
    }
    std::ranges::sort(rows,ranksAhead);
    std::vector<Standing> result;
    for (auto& row:rows) result.push_back(std::move(row.standing));
    return result;
}

} // namespace df::career::detail
