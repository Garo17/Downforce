#include "weekend.hpp"
#include <algorithm>
#include <chrono>
#include <iostream>
#include <limits>
#include <string>

namespace {
using namespace df;
using namespace df::career;
namespace fs=std::filesystem;

void require(bool valid,std::string_view message) {
    if (!valid) throw std::runtime_error(std::string(message));
}
void usage() {
    std::cout<<"DOWNFORCE-Season --out <empty directory> [--mode gp1|quick|championship]\n"
        <<"    [--seed 1967] [--laps 3] [--through 1999] [--weather random|dry|rain|showers]\n"
        <<"    [--reliability normal|off] [--assets <game folder>] [--home <custom data>]\n"
        <<"    [--sessions N] [--resume]\n"
        <<"Delegates each actual weekend. GP1 begins with the 1947 heats. The test principal\n"
        <<"signs the cheapest free drivers for one season and registers each winter.\n"
        <<"--resume takes the last checkpoint in --out. Supply the same data folders.\n";
}
unsigned number(const std::wstring& s,unsigned limit=std::numeric_limits<unsigned>::max()) {
    require(!s.empty() && s.size()<=10 && s.find_first_not_of(L"0123456789")==s.npos,"Expected a whole number.");
    auto n=std::stoull(s);require(n<=limit,"Number outside range.");return static_cast<unsigned>(n);
}
std::string word(std::wstring_view w) {
    require(std::ranges::all_of(w,[](wchar_t c){return c>=L'a' && c<=L'z';}),"Expected a lower case setting.");
    std::string result;
    for (const auto c:w) result.push_back(static_cast<char>(c));
    return result;
}
void enter(Career& c) {
    for (int seat=0;seat<2;++seat) {
        auto roster=c.roster();
        if (std::ranges::any_of(roster,[seat](const Driver& d){return d.seat==seat;})) continue;
        std::stable_sort(roster.begin(),roster.end(),[](const Driver& l,const Driver& r){return l.asking<r.asking;});
        bool hired=false;
        for (const auto& d:roster) if (!d.seat && !d.retired) {
            auto proposal=c.quote(seat,d.id,d.asking,0,1);
            if (proposal.counter<=0) continue;
            auto terms=c.quote(seat,d.id,proposal.counter,0,1);
            if (!terms.accepted) continue;
            c.sign(seat,d.id,proposal.counter,0,1);hired=true;break;
        }
        require(hired,"No affordable driver for this vacant seat.");
    }
    c.registerSeason();
}
Json proof(const Weekend& w) {
    const auto& s=w.spec();const auto& r=w.result();const auto& race=w.race();
    auto kind=std::array{"gp","history","junior"}.at(int(s.kind));
    auto entries=Json::array(),order=Json::array(),grid=Json::array();
    require(r.completed && r.clocks && r.clocks==race.ticks(),"Invalid simulation clock.");
    require(r.hardware["race"].size()==s.grid.size(),"Incomplete fitted car ledger.");
    for (std::size_t i=0;i<s.grid.size();++i) {
        const auto& v=race.vehicle(i);auto& car=s.grid[i];
        auto row=Json::object({{"number",car.carNumber},{"name",car.name},{"team",car.teamName},
            {"laps",r.laps[i]},{"reason",r.reasons[i]},{"pits",w.pits().history[i].size()},
            {"turbo",v.engine.spec.turbo.has_value()},{"floor",v.setup.floor.active},
            {"engine_hp",v.engine.spec.powerWatts/745.7},{"mass_kg",v.engine.spec.massKg},
            {"windows",drivers::Learning::load(r.learning[i]).windows()},
            {"previous_windows",drivers::Learning::load(car.learning).windows()}});
        require(row["windows"].as_unsigned()>=row["previous_windows"].as_unsigned(),"Lost completed driver decisions.");
        row["qualifying"]=r.qualifying[i] ? Json(*r.qualifying[i]) : Json{};
        row["orders"]=Json::array();
        for (auto& review:w.strategyHistory()) if (review.car==i && review.advice.actionable)
            row["orders"].push_back(Json::array({review.lap,review.elapsed,review.water,review.advice.call}));
        row["receipts"]=Json::array();
        for (auto& stop:w.pits().history[i])
            row["receipts"].push_back(Json::array({stop.stop.lap,stop.stop.compound ? int(*stop.stop.compound):-1,
                stop.added,stop.loss,stop.repairSeconds}));
        row["finish"]=r.finish[i] ? Json(*r.finish[i]) : Json{};
        entries.push_back(std::move(row));
        order.push_back(s.grid.at(r.order[i]).carNumber);
        grid.push_back(s.grid.at(r.grid[i]).carNumber);
    }
    unsigned qualifying=0;
    for (const auto& prior:w.history()) if (prior.run==Run::qualifying) qualifying=prior.ticks;
    require(!s.qualifyingRequired || (r.qualified && qualifying>0),"Missing qualifying clock.");
    return Json::object({{"kind",kind},{"year",s.year},{"round",s.round+1},{"track",s.track},
        {"seed",s.seed},{"course",w.venue().course.physics->key},{"laps",s.laps},{"layout",s.layout},
        {"rules_year",s.rules.year},{"safety",s.rules.safety},{"refuelling",s.rules.refuelling},
        {"weather",r.weather},{"water_peak",race.environment()->peak},{"contacts",r.contacts},
        {"clocks",w.clocks()},{"race_ticks",r.clocks},{"qualifying_ticks",qualifying},
        {"grid",std::move(grid)},{"order",std::move(order)},{"entries",std::move(entries)}});
}
struct RunLog {
    fs::path root;
    Json timeline=Json::array();
    void checkpoint(const Career& c) const {
        Json file=Json::object({{"version",1},{"timeline",timeline},{"career",c.document()}});
        write_json_atomic(root/"checkpoint.json",file,-1);
    }
    Career load() {
        auto doc=read_json(root/"checkpoint.json");
        require(doc["version"].get<int>()==1 && doc["timeline"].is_array(),"Incompatible season checkpoint.");
        timeline=std::move(doc["timeline"]);
        auto c=Career::load(std::move(doc["career"]));
        std::size_t n=c.rounds();
        if (c.mode()!=Mode::Championship) n+=12*(c.year()-firstYear);
        if (c.mode()==Mode::GP1) n+=c.campaign()["past"]["races"].size()+c.campaign()["academy"]["races"].size();
        require(timeline.size()==n,"Weekend count differs from the career record.");
        return c;
    }
    void deliver(const Career& c,const fs::path& circuits,const fs::path& home) const {
        write_json_atomic(root/"career.json",c.document(),-1);
        require(Career::open(root/"career.json").document()==c.document(),"Saved career changed on reload.");
        write_json_atomic(root/"sessions.json",timeline,-1);
        if (c.decisionDue()) {
            auto retirement=Career::load(c.document());retirement.retire();
            require(retirement.retired() && !retirement.nextSession() && !retirement.decisionDue(),"Retirement failed.");
            auto next=Career::load(c.document());next.advance(circuits,home);
            require(next.year()==c.year()+1 && next.winter() && next.rules().year==1999 && next.teams(1967)==c.teams(1967),
                    "Continuing lost a season or changed its regulations.");
            const auto total=(c.year()-firstYear+1)*12;
            require(int(next.campaign()["archive"]["races"].size())==total &&
                    int(next.campaign()["chassis"]["starts"].size())==total &&
                    int(next.campaign()["academy"]["races"].size())==total/4,"Missing GP1 archive results.");
            std::cout<<"Retirement verified. Continuing enters "<<next.year()<<" with "<<total<<" archived Grands Prix.\n";
        }
        std::uint64_t ticks=0,contacts=0,stops=0,laps=0,finishers=0,qualifying=0,main=0,heats=0;
        for (auto& run:timeline.as_array()) {
            ticks+=run["clocks"].as_unsigned();contacts+=run["contacts"].as_unsigned();
            if (run["kind"].as_string()=="gp") ++main;
            else ++heats;
            if (run["qualifying_ticks"].as_unsigned()) ++qualifying;
            for (auto& row:run["entries"].as_array()) {
                stops+=row["pits"].as_unsigned();laps+=row["laps"].as_unsigned();finishers+=!row["finish"].is_null();
            }
        }
        auto summary=Json::object({{"sessions",timeline.size()},{"grands_prix",main},{"heats",heats},
            {"qualifying",qualifying},{"clocks",ticks},{"laps",laps},{"contacts",contacts},
            {"pits",stops},{"finishers",finishers},{"year",c.year()},{"decision_verified",c.decisionDue()}});
        write_json_atomic(root/"summary.json",summary);
        std::cout<<summary.dump()<<"\n";
    }
};
} // namespace

int wmain(int argc,wchar_t** argv) try {
    using Clock=std::chrono::steady_clock;
    using namespace df;
    using namespace df::career;
    const auto start=Clock::now();
    fs::path assets=fs::absolute(argv[0]).parent_path(),home;
    Founding f=defaultsFor(Mode::GP1);f.seed=1967;
    RunLog log;
    unsigned limit=0;
    int end=0;
    bool resume=false,configured=false;
    if (argc==1) {usage();return 0;}
    for (int j=1;j<argc;++j) {
        std::wstring arg=argv[j];
        if (arg==L"--help") {usage();return 0;}
        if (arg==L"--resume") {resume=true;continue;}
        require(++j<argc,"Missing option value.");
        std::wstring val=argv[j];
        if (arg==L"--assets") assets=fs::absolute(val);
        else if (arg==L"--out") log.root=fs::absolute(val);
        else if (arg==L"--home") home=fs::absolute(val);
        else if (arg==L"--through") end=int(number(val,9999));
        else if (arg==L"--sessions") {limit=number(val);require(limit>0,"Choose at least one session.");}
        else {
            configured=true;
            if (arg==L"--seed") f.seed=number(val);
            else if (arg==L"--laps") f.laps=int(number(val,50));
            else if (arg==L"--weather") f.weather=word(val);
            else if (arg==L"--reliability") f.reliability=word(val);
            else if (arg==L"--mode") {
                if (val==L"gp1") f.mode=Mode::GP1;
                else if (val==L"quick") f.mode=Mode::Quick;
                else if (val==L"championship") f.mode=Mode::Championship;
                else throw std::invalid_argument("Choose gp1, quick or championship.");
            } else throw std::invalid_argument("Unknown option.");
        }
    }
    require(!log.root.empty(),"Choose --out for evidence and checkpoint files.");
    require(!resume || !configured,"Resumed runs keep their original settings.");
    require(resume || !fs::exists(log.root) || fs::is_empty(log.root),"Use an empty output directory or --resume.");
    fs::create_directories(log.root);
    auto c=resume ? log.load() : Career::create(f,home.empty()?Config{}:Config::load(home));
    if (!end) end=c.mode()==Mode::Championship ? firstYear : lastHistoricalYear;
    require(end>=c.year() && (c.mode()!=Mode::Championship || end==firstYear) &&
        (c.mode()!=Mode::Quick || end<=lastHistoricalYear),"Target year is outside this career.");
    const auto circuits=assets/"circuits";
    TrainingGround ground(drivers::loadModel(assets/"Adelaide.dfai",assets/"data"));
    if (!resume) log.checkpoint(c);
    const auto initial=log.timeline.size();
    while (!limit || log.timeline.size()-initial<limit) {
        if (c.complete()) {
            if (c.year()>=end) break;
            c.advance(circuits,home);
        }
        if (c.founded() && c.winter()) enter(c);
        auto next=c.nextSession(circuits,home);
        require(next.has_value(),"No race available.");
        auto& spec=*next;
        std::cout<<"["<<log.timeline.size()+1<<"] "<<spec.year<<" "<<int(spec.kind)<<"/"<<spec.round+1<<" "
                 <<spec.track<<" seed "<<spec.seed<<" "<<std::flush;
        const auto then=Clock::now();
        auto venue=ground.survey(spec);
        Weekend weekend(spec,venue,ground.drivers());
        weekend.delegate();
        auto entry=proof(weekend);
        auto& result=weekend.result();
        c.submit(spec,result);
        log.timeline.push_back(std::move(entry));
        if (c.complete() || !(log.timeline.size()%6)) log.checkpoint(c);
        std::cout<<result.weather<<" winner "<<(result.finish[result.order[0]] ? 7+result.order[0] : 0)
                 <<" finished "<<std::ranges::count_if(result.finish,[](auto p){return bool(p);})
                 <<" ticks "<<weekend.clocks()<<" wall "<<std::chrono::duration<double>(Clock::now()-then).count()<<"s\n"<<std::flush;
    }
    log.checkpoint(c);
    log.deliver(c,circuits,home);
    std::cout<<"Total elapsed "<<std::chrono::duration<double>(Clock::now()-start).count()<<" s\n";
    return 0;
} catch(const std::exception& e) {
    std::cerr<<"Season stopped. "<<e.what()<<"\n";return 1;
}
