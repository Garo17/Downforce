#include "career_internal.hpp"
#include "factory.hpp"
#include "office.hpp"
#include "mechanics.hpp"
#include "federation.hpp"

namespace df::career {
namespace detail {
namespace {

Json newFactory() {
    auto team=Json::object({{"staff",Json::array({1,1,0})},{"morale",75},{"fatigue",0},{"knowledge",0}});
    return Json::object({{"teams",Json::array(Json::Array(5,std::move(team)))},{"levels",Json::array(Json::Array(7,0))},
        {"jobs",Json::array()}});
}

bool contains(std::string_view value,const auto& choices) {
    return std::ranges::find(choices,value)!=choices.end();
}

std::string normalizedTeam(std::string raw) {
    const auto first=raw.find_first_not_of(" \t\r\n"), last=raw.find_last_not_of(" \t\r\n");
    return first==std::string::npos ? "" : raw.substr(first,last-first+1);
}

std::string folded(std::string value) {
    for (auto& c:value) if (c>='A' && c<='Z') c=static_cast<char>(c-'A'+'a');
    return value;
}

Json teamsFor(RandomStream& rng,const std::string& name) {
    constexpr std::array<std::string_view,16> names{"Halden","Orsin","Lynx","Verdi","Merle","Argo","Quill","Atla",
        "Osprey","Mistral","Kestel","Neris","Doran","Corvo","Renaud","Bex"};
    constexpr std::array<std::string_view,4> suffix{"GP","Racing","Sport","Corse"};
    std::vector<std::string> choices;
    for (auto brand:names) {
        auto rival=std::string(brand)+" "+std::string(suffix[rng.below(static_cast<unsigned>(suffix.size()))]);
        if (folded(rival)!=folded(name)) choices.push_back(std::move(rival));
    }
    const auto i=rng.below(static_cast<unsigned>(choices.size()));
    auto first=choices[i];
    choices[i]=choices.back();
    const auto j=rng.below(static_cast<unsigned>(choices.size()-1));
    return Json::array({name,std::move(first),std::move(choices[j])});
}

bool sameSession(const SessionSpec& expected,const SessionSpec& supplied) {
    if (expected.kind!=supplied.kind || expected.year!=supplied.year || expected.seed!=supplied.seed ||
        expected.track!=supplied.track || expected.round!=supplied.round || expected.laps!=supplied.laps ||
        expected.layout!=supplied.layout || expected.entry!=supplied.entry || expected.setup!=supplied.setup ||
        expected.rules!=supplied.rules || expected.weather!=supplied.weather || expected.reliability!=supplied.reliability)
        return false;
    for (std::size_t i=0;i<gridSize;++i) {
        const auto& a=expected.grid[i];
        const auto& b=supplied.grid[i];
        if (a.uid!=b.uid || a.name!=b.name || a.teamName!=b.teamName || a.design!=b.design ||
            a.turbo!=b.turbo || a.tunnels!=b.tunnels || a.ride!=b.ride) return false;
    }
    return true;
}

void noteEra(Json& data,const EraRules& rule) {
    const auto y=year(data);
    if (rule.turboAllowed) note(data,std::to_string(y)+(flag(data,"turbo") ? "   1.5 L turbo" : "   Naturally aspirated")+" engines for both cars");
    const std::map<int,std::string_view> changes{
        {1977,"First 1.5 L turbo engines and sidepod tunnels available."},
        {1978,"Sliding skirts help seal the tunnels over bumps."},
        {1981,"Sliding skirts banned. Ride height must be at least 60 mm at rest."},
        {1982,"Fixed skirts remain. A low car can choke its tunnels over bumps."},
        {1983,"Flat bottoms compulsory. All six cars lose their sidepod tunnels."},
        {1984,rule.refuelling ? "The federation retains fuel stops under the current rules." :
                              "Refuelling banned. Start with enough fuel to cover the race."},
        {1986,"Turbo engines required for every entry."},
        {1987,"3.5 L atmospheric engines return. Turbo manifold pressure capped at 4 bar."},
        {1988,"Last turbo season. Manifold pressure capped at 2.5 bar and fuel at 150 L."},
        {1989,"Turbo engines banned. Both cars switch to the 3.5 L atmospheric formula."}
    };
    if (const auto event=changes.find(y);event!=changes.end()) note(data,std::to_string(y)+"   "+std::string(event->second));
}

} // namespace

Json newSeason(const Founding& options,std::uint32_t seed) {
    require(std::ranges::find(distances,options.laps)!=distances.end(),"Invalid race distance.");
    require(contains(options.weather,weatherModes) && contains(options.reliability,reliabilityModes),"Invalid championship settings.");
    return Json::object({{"version",1},{"seed",seed},{"laps",options.laps},{"weather",options.weather},
        {"reliability",options.reliability},{"records",Json::array()},{"checkpoint",nullptr},{"technical",technicalOffices(seed)},
        {"mechanics",Mechanics::build(seed).save()}});
}

std::vector<std::string> calendar(const Json& season) {
    if (present(season,"register")) return strings(season["register"]["calendar"]);
    return {stockCalendar.begin(),stockCalendar.end()};
}

Json& memories(Json& data) {
    if (data.contains("campaign")) return data["campaign"]["memories"];
    if (!data.contains("native_memories")) data["native_memories"]=Json::object();
    return data["native_memories"];
}

const Json& memories(const Json& data) {
    return data.contains("campaign") ? data["campaign"]["memories"] : optional(data,"native_memories");
}

} // namespace detail

namespace {
using namespace detail;
}

Founding defaultsFor(Mode mode) {
    Founding options;
    options.mode=mode;
    if (mode==Mode::Championship) options.laps=5;
    return options;
}

Career Career::create(const Founding& options,const Config& config) {
    require(options.mode==Mode::Championship || options.mode==Mode::Quick || options.mode==Mode::GP1,"Invalid career mode.");
    auto seasonData=newSeason(options,options.seed);
    if (options.mode==Mode::Championship) {
        office::initializeSeason(seasonData);
        return Career(std::move(seasonData));
    }
    const auto name=normalizedTeam(options.name);
    require(teamName(name),"Use 2 to 14 characters. Start the team name with a letter or number.");
    require(in(options.paint,0,3) && in(options.origin,0,2),"Invalid livery or founding background.");
    constexpr std::array openingCapital{345,290,280};
    constexpr std::array<std::array<int,3>,3> design{{{0,0,0},{0,2,0},{2,0,1}}};
    const auto capital=openingCapital.at(static_cast<std::size_t>(options.origin));
    const auto& initial=design.at(static_cast<std::size_t>(options.origin));
    RandomStream rng(options.seed^8181u);
    auto teams=teamsFor(rng,name);
    auto designs=Json::array({stockDesign(initial[0],initial[1],initial[2]),stockDesign(2,1,integer(rng,0,1)),
                              stockDesign(1,2,integer(rng,0,1))});
    auto data=Json::object({{"version",3},{"seed",options.seed},{"paint",options.paint},{"origin",options.origin},
        {"teams",std::move(teams)},{"funds",capital},{"designs",std::move(designs)},{"journal",Json::array()},
        {"aero",newAero()},{"turbo",false},{"turbo_rounds",Json::array()},{"market",newMarket(options.seed)},
        {"season",std::move(seasonData)},{"history",Json::array()},{"factory",newFactory()},{"tunnel",Json::array()},
        {"pending",nullptr},{"build_quote",nullptr}});
    note(data,"Founding capital   +£"+std::to_string(capital)+"k");
    if (options.mode==Mode::GP1) data["campaign"]=newWorld(data,options,config);
    factory::initialize(data);
    office::initialize(data);
    return Career(std::move(data));
}

Career Career::enterChampionship(const Founding& options,const ChampionshipEntry& entry) {
    require(options.mode==Mode::Championship,"Register this formula in a standalone championship.");
    const bool historical=in(entry.year,firstChampionshipEra,lastChampionshipEra);
    require(historical || entry.year==firstYear,"Choose 1967 or a historical championship from 1977 to 1989.");
    require(historical || !entry.turbo,"Turbos are unavailable in 1967.");
    auto result=create(options);
    result.mutate([&](Json& season) {
        if (historical) {
            season["formula"]=Json::object({{"year",entry.year},{"turbo",entry.turbo}});
            season["historical_aero"]=true;
        }
        if (in(entry.year,firstChampionshipEra,1983) || entry.tunnels || entry.ride!=std::array{1,1}) {
            season["ground"]=Json::object({{"year",entry.year},{"tunnels",entry.tunnels},
                {"ride",Json::array({entry.ride[0],entry.ride[1]})}});
        }
        factory::applyWeekendSetup(season,entry.setup,entry.year);
    });
    return result;
}

Career Career::load(Json document) {
    upgradeDocument(document);
    validateDocument(document);
    return Career(std::move(document));
}

Career Career::open(const std::filesystem::path& path) { return load(read_json(path)); }

void Career::save(const std::filesystem::path& path) const { write_json_atomic(path,data_); }

void Career::mutate(const Mutation& mutation) {
    if (!mutation) return;
    auto copy=data_;
    mutation(copy);
    require(copy.is_object() && copy.contains("market")==data_.contains("market") &&
            copy.contains("campaign")==data_.contains("campaign"),"A career transaction cannot change its game mode.");
    if (mode()==Mode::GP1) require(copy["campaign"]["config"]==data_["campaign"]["config"],"The founding data pack is fixed for this campaign.");
    validateDocument(copy);
    data_=std::move(copy);
}

const Json& Career::season(int want) const {
    if (want==0 || want==year()) return detail::season(data_);
    require(mode()!=Mode::Championship && in(want,firstYear,year()-1),"No such season in the archives.");
    return item(data_["history"],want-firstYear)["season"];
}

const Json& Career::campaign() const { return optional(data_,"campaign"); }

Mode Career::mode() const { return data_.contains("campaign") ? Mode::GP1 : data_.contains("market") ? Mode::Quick : Mode::Championship; }
int Career::year() const { return detail::year(data_); }
int Career::rounds() const { return count(season()["records"]); }
int Career::raceDistance() const { return integer(season(),"laps"); }
bool Career::winter() const { return data_.contains("market") && !flag(data_["market"],"locked"); }
bool Career::founded() const { return mode()!=Mode::GP1 || flag(campaign(),"founded"); }
bool Career::complete() const { return rounds()==seasonRounds; }
bool Career::retired() const { return mode()==Mode::GP1 && flag(campaign()["legacy"],"retired"); }
bool Career::decisionDue() const { return mode()==Mode::GP1 && !retired() && complete() && year()>=lastHistoricalYear; }
bool Career::ironman() const { return campaign().value("ironman",false); }
int Career::funds() const { return data_.value("funds",0); }
int Career::reserved() const { return reserves(data_); }
int Career::due() const { return payroll(data_); }
EraRules Career::rules() const { return currentRules(data_); }

std::vector<std::string> Career::teams(int want) const {
    const auto& s=season(want);
    if (present(s,"register")) return strings(s["register"]["teams"]);
    if (data_.contains("teams")) return strings(data_["teams"]);
    return {stockTeams.begin(),stockTeams.end()};
}

std::vector<std::string> Career::names(int want) const {
    const auto& s=season(want);
    if (present(s,"register") && !s["register"]["names"].empty()) return strings(s["register"]["names"]);
    return want && want!=year() ? strings(item(data_["history"],want-firstYear)["names"]) : activeNames(data_);
}

std::vector<std::string> Career::calendar(int want) const { return detail::calendar(season(want)); }

std::string Career::currentTrack() const {
    if (const auto support=supportSession(data_)) return support->track;
    return complete() ? std::string() : calendar().at(static_cast<std::size_t>(rounds()));
}

std::vector<Standing> Career::standings(bool constructors,std::optional<int> through,int want) const {
    const auto& s=season(want);
    return detail::standings(s,constructors,through.value_or(count(s["records"])),teams(want),names(want));
}

std::vector<Driver> Career::roster(bool includeRetired) const {
    std::vector<Driver> records;
    const auto market=data_.find("market");
    if (!market) return records;
    for (const auto& person:array(*market,"drivers")) {
        Driver p;
        p.retired=flag(person,"retired");
        if (p.retired && !includeRetired) continue;
        p.id=integer(person,"id");
        p.name=str(person,"name");
        p.age=integer(person,"age");
        p.asking=integer(person,"ask");
        p.pace=person["_pace"].as_number();
        p.scatter=person["_scatter"].as_number();
        p.attack=person["_attack"].as_number();
        p.starts=integer(person,"starts");
        p.wins=integer(person,"wins");
        p.podiums=integer(person,"podiums");
        p.poles=integer(person,"poles");
        p.fastest=integer(person,"fastest");
        p.retirements=integer(person,"retirements");
        p.points=integer(person,"points");
        p.titles=integer(person,"titles");
        if (const auto seat=existingSeat(*market,p.id);seat>=0) p.seat=seat;
        if (mode()==Mode::GP1) p.nation=nationality(data_,p.id);
        records.push_back(std::move(p));
    }
    if (rounds() && !flag(*market,"finished")) {
        bool champion=complete();
        for (const auto& row:standings()) {
            const auto uid=mode()==Mode::GP1 ? item(season()["register"]["drivers"],row.index).get<int>()
                : integer(item((*market)["seats"],row.index),"driver");
            auto driver=std::ranges::find(records,uid,&Driver::id);
            if (driver!=records.end()) {
                driver->starts+=row.starts;
                driver->wins+=row.wins;
                driver->podiums+=row.podiums;
                driver->poles+=row.poles;
                driver->fastest+=row.fastest;
                driver->retirements+=row.retirements;
                driver->points+=row.points;
                driver->titles+=champion;
            }
            champion=false;
        }
    }
    return records;
}

Quote Career::quote(int seat,int driver,int salary,int bonus,int years) const { return makeQuote(data_,seat,driver,salary,bonus,years); }

Quote Career::sign(int seat,int driver,int salary,int bonus,int years,const Mutation& specialist) {
    require(winter() && founded(),"Contracts open after founding and remain fixed during the season.");
    const auto offer=quote(seat,driver,salary,bonus,years);
    require(offer.accepted,offer.message);
    mutate([&](Json& d) {
        auto& market=d["market"];
        auto& seats=market["seats"];
        const auto name=str(item(market["drivers"],driver),"name");
        const auto source=existingSeat(market,driver);
        const auto old=item(seats,seat);
        const auto deal=newDeal(driver,salary,bonus,years);
        if (source>=2) item(seats,source)=nullptr;
        item(seats,seat)=deal;
        add(d,"funds",-offer.fee());
        require(integer(d,"funds")>=reserves(d),"Insufficient funds after reserving wages and bonuses.");
        if (old!=deal) {
            auto& news=market["news"].as_array();
            news.insert(news.begin(),name+(source==seat ? " renews for #0" : " signs for #0")+std::to_string(7+seat)+".");
            if (news.size()>24) news.resize(24);
        }
        if (mode()==Mode::GP1) signWorldAgreement(d,seat);
        note(d,"0"+std::to_string(7+seat)+"   "+name+"   £"+std::to_string(salary)+"k / yr   £"+std::to_string(bonus)+
             "k / win   "+std::to_string(years)+" yr   Fees £"+std::to_string(offer.fee())+"k");
        if (specialist) specialist(d);
    });
    return offer;
}

void Career::registerSeason(const Mutation& specialist) {
    require(winter() && founded(),"Registration is only open in winter after founding.");
    require(available()>=0,"Insufficient funds.");
    mutate([&](Json& d) {
        auto& market=d["market"];
        require(!item(market["seats"],0).is_null() && !item(market["seats"],1).is_null(),"Sign drivers for both seats before registering.");
        RandomStream rng((d["seed"].as_unsigned()<<16)+static_cast<unsigned>(year()));
        fillRivals(market,rng);
        market["locked"]=true;
        office::registerSeason(d);
        if (specialist) specialist(d);
        if (mode()==Mode::GP1) {
            registerWorldContracts(d);
            defaultInvitation(d);
        }
    });
}

void Career::fileEntries(const Invitation& invitation) {
    require(mode()==Mode::GP1 && !winter() && !complete() && !lockActive(data_),"The entry book is closed.");
    mutate([&](Json& data) { fileInvitation(data,invitation); });
}

void Career::sponsorJunior(int club) { mutate([&](Json& data) { sponsorAcademy(data,club); }); }

void Career::trainCrew(Drill job) {
    require(mode()!=Mode::Championship && !complete() && !lockActive(data_),"Pit crew training is closed.");
    const int cost=drillCost.at(unsigned(job));
    require(available()>=cost,"Insufficient funds after driver reserves.");
    mutate([&](Json& d) {
        auto& s=detail::season(d);
        auto crew=Mechanics::load(s["mechanics"]);
        crew.train(job);s["mechanics"]=crew.save();
        add(d,"funds",-cost);
        note(d,"Pit crew "+std::string(std::array{"drill","checks","rest"}[unsigned(job)])+"   £"+std::to_string(cost)+"k");
    });
}
void Career::swapMechanics(int first,int second) {
    require(!complete() && !lockActive(data_),"Finish the current weekend before changing crew.");
    mutate([&](Json& d) {
        auto& s=detail::season(d);
        auto crew=Mechanics::load(s["mechanics"]);
        crew.change(first,second);s["mechanics"]=crew.save();
    });
}

void Career::setTurbo(bool turbo) {
    require(mode()!=Mode::Championship && !complete() && !lockActive(data_),"The engine formula is locked for this weekend.");
    const auto law=rules();
    require(!turbo || law.turboAllowed,"Turbos can race from 1977 to 1988.");
    require(turbo || !law.turboRequired,"The 1986 grid runs 1.5 litre turbos only.");
    mutate([&](Json& data) {
        if (flag(data,"turbo")==turbo) return;
        if (present(data,"suppliers") && !data["suppliers"].at(0).is_null())
            throw std::runtime_error("The signed engine supply uses a different induction.");
        const auto& lab=optional(data,"engine_lab");
        require(!present(lab,"build") && (!present(lab,"proofs") || lab["proofs"].empty()),
                "The works engine revision fixes induction until winter.");
        data["turbo"]=turbo;
        const auto n=count(detail::season(data)["records"])+1;
        note(data,std::string("R")+(n<10 ? "0" : "")+std::to_string(n)+
             (turbo ? "   1.5 L turbo selected for both cars" : "   Naturally aspirated engine selected for both cars"));
    });
}

void Career::setGround(bool tunnels,std::array<int,2> ride) {
    require(mode()!=Mode::Championship && in(year(),1977,1983) && !complete() && !lockActive(data_),"The floors are locked for this weekend.");
    mutate([&](Json& data) { setFloor(data,tunnels,ride); });
}

std::optional<SessionSpec> Career::nextSession(const std::filesystem::path& assets,const std::filesystem::path& home) const {
    auto spec=supportSession(data_);
    if (!spec) {
        if (winter() || complete() || retired()) return {};
        spec.emplace();
        spec->year=year();
        spec->round=rounds();
        spec->seed=roundSeed(season()["seed"].get<std::uint32_t>(),spec->round);
        spec->track=calendar().at(static_cast<std::size_t>(spec->round));
        spec->laps=raceDistance();
        spec->weather=str(season(),"weather");
        spec->reliability=str(season(),"reliability");
        spec->rules=rules();
        spec->layout=optional(optional(season(),"register"),"layouts").value(spec->track,0);
        spec->ironman=ironman();
        spec->qualifyingRequired=mode()!=Mode::Championship;
        spec->checkpoint=optional(season(),"checkpoint");
        if (spec->checkpoint.is_null()) spec->checkpoint=optional(campaign(),"interruption");
        prepareMainGrid(data_,*spec);
        spec->setup["mechanics"]=season()["mechanics"];
        office::prepare(data_,*spec);
    }
    const auto local=mode()==Mode::GP1 ? home : std::filesystem::path{};
    if (!assets.empty()) spec->path=circuitPath(assets,spec->track,local);
    else if (!local.empty()) {
        const auto folder=local/"circuits";
        if (std::filesystem::exists(folder/(spec->track+".png")) || std::filesystem::exists(folder/(spec->track+".json")))
            spec->path=circuitPath({},spec->track,local);
    }
    return spec;
}

void Career::submit(const SessionSpec& session,const Classification& result,const Mutation& specialist) {
    const auto expected=nextSession();
    require(expected && sameSession(*expected,session),"This classification belongs to a stale session or entry list.");
    require(result.completed,"The race is still in progress.");
    require(!expected->qualifyingRequired || result.qualified,"Completed qualifying is required for this Grand Prix.");
    for (const auto& learned:result.learning) require(learned.is_null() || learned.is_object(),"Invalid driver experience record.");
    mutate([&](Json& d) {
        if (session.kind!=SessionKind::Championship) finishSupport(d,session,result);
        else {
            auto& s=detail::season(d);
            if (const auto* garage=result.hardware.find("garage"))
                factory::applyWeekendSetup(s,*garage,session.rules.year);
            RaceRecord race{session.track,session.seed,result,session.entry};
            race.validate(expected->track,expected->seed,session.laps);
            if (present(s,"register")) validateEntry(s["register"],race.entry);
            auto entry=race.save();
            for (auto key:{"suspension","brake_setup","gear_setup"}) if (present(s,key)) entry[key]=s[key];
            s["records"].push_back(std::move(entry));
            s["checkpoint"]=nullptr;
            if (present(s,"formula")) s["historical_aero"]=true;
            auto crew=result.mechanics.is_null() ? Mechanics::load(s["mechanics"]) : Mechanics::load(result.mechanics,0,true);
            crew.between();
            s["mechanics"]=crew.save();
            office::classify(d,session,result);
            if (mode()==Mode::GP1) finishWorldRound(d,race,result);
            else for (std::size_t i=0;i<gridSize;++i) if (!result.learning[i].is_null())
                memories(d)[session.grid[i].name]=result.learning[i];
            office::publishRound(d,session,result);
            if (mode()!=Mode::Championship) {
                d["turbo_rounds"].push_back(session.setup["formula"].is_null() ? Json() : d["turbo"]);
                if (d.contains("ground_rounds")) d["ground_rounds"].push_back(optional(session.setup,"ground"));
                finishAeroRound(d);
                factory::classify(d,session,result);
                const auto n=count(s["records"]);
                if (n==4 || n==8) {
                    RandomStream rng(s["seed"].as_unsigned()+static_cast<unsigned>(n));
                    developRivals(d,rng);
                }
                if (mode()==Mode::Quick && year()==lastHistoricalYear && n==seasonRounds) {
                    bankStandings(d);
                    d["market"]["finished"]=true;
                }
            }
        }
        if (specialist) specialist(d);
        if (mode()==Mode::GP1 && session.kind==SessionKind::Championship) federation::finishDocket(d);
    });
}

void Career::advance(const Mutation& specialist) {
    advance({}, {}, specialist);
}

void Career::advance(const std::filesystem::path& assets,const std::filesystem::path& home,const Mutation& specialist) {
    require(mode()!=Mode::Championship && !retired() && complete(),"Finish the current season before opening the next winter.");
    require(mode()==Mode::GP1 || year()<lastHistoricalYear,"Quick Career ends after 1999.");
    require(year()<9999,"The career calendar has reached its maximum year.");
    mutate([&](Json& d) {
        if (mode()==Mode::GP1) {federation::settleDocket(d);office::settle(d);closeWorldSeason(d,false);}
        const auto tables=detail::standings(detail::season(d),true,rounds(),teams(),names());
        const auto placing=static_cast<std::size_t>(std::ranges::find(tables,0,&Standing::index)-tables.begin());
        constexpr std::array prizes{90,55,30};
        const auto prize=prizes[std::min(prizes.size()-1,placing)];
        const auto balance=integer(d,"funds")-payroll(d);
        auto journal=d["journal"];
        for (const auto& line:array(d["market"],"news")) journal.push_back(line);
        auto archived=Json::object({{"season",d["season"]},{"names",toArray(activeNames(d))},{"contracts",d["market"]["seats"]},
            {"designs",d["designs"]},{"prize",prize},{"balance",balance},{"journal",std::move(journal)},
            {"fitments",d["aero"]["rounds"]},{"turbo_rounds",d["turbo_rounds"]}});
        for (auto key:{"ground_rounds","suppliers","engine_lab"}) if (present(d,key)) archived[key]=d[key];
        advanceMarket(d);
        d["history"].push_back(archived);
        const auto carry=std::min(balance,100);
        d["funds"]=240+prize+carry;
        d["journal"]=Json::array({"Sponsor +£240k    Prize +£"+std::to_string(prize)+"k    Carry +£"+std::to_string(carry)+"k"});
        const auto y=detail::year(d);
        if ((y-firstYear)%3==0) {
            for (auto& design:d["designs"].as_array()) for (auto part:departments)
                design[part]=std::max(0,integer(design,part)-2);
            note(d,"New design cycle   All teams retool and lose up to two steps per department");
        }
        auto settings=defaultsFor(mode());
        settings.laps=raceDistance();
        settings.weather=str(season(),"weather");
        settings.reliability=str(season(),"reliability");
        const auto seed=d["seed"].get<std::uint32_t>()+100003u*static_cast<unsigned>(d["history"].size());
        d["season"]=newSeason(settings,seed);
        const auto& preserved=archived["season"];
        for (auto key:{"technical","mechanics","strategist","staff","suspension","brake_setup","gear_setup"})
            if (present(preserved,key)) d["season"][key]=preserved[key];
        auto crew=Mechanics::load(d["season"]["mechanics"]);
        crew.between(true);
        d["season"]["mechanics"]=crew.save();
        RandomStream rng(d["seed"].as_unsigned()^static_cast<unsigned>(y));
        developRivals(d,rng);
        const auto law=currentRules(d);
        d["turbo"]=law.turboRequired || (law.turboAllowed && flag(d,"turbo"));
        d["turbo_rounds"]=Json::array();
        for (auto key:{"suppliers","workshop_credit","engine_lab"}) d.as_object().erase(key);
        newAeroYear(d);
        updateGround(d,y-1);
        factory::winter(d);
        noteEra(d,law);
        if (mode()==Mode::GP1) openWorldSeason(d,assets,home);
        else office::winter(d);
        if (specialist) specialist(d);
    });
}

void Career::retire(const Mutation& specialist) {
    require(decisionDue(),"Finish the 1999 season before retiring.");
    mutate([&](Json& data) {
        federation::settleDocket(data);
        office::settle(data);
        closeWorldSeason(data,true);
        data["campaign"]["legacy"]["retired"]=true;
        note(data,std::to_string(year())+"   Principal retired. The team records are open for inspection.");
        if (specialist) specialist(data);
    });
}

} // namespace df::career
