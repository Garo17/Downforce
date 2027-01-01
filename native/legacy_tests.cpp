#include "legacy.hpp"
#include "legacy_envelope.hpp"
#include "legacy_fixtures.hpp"
#include "legacy_support_fixture.hpp"
#include "packed.hpp"
#include "save_files.hpp"
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>

using namespace df;
namespace fs=std::filesystem;
namespace {
void require(bool okay,std::string_view label) {
    if (!okay) throw std::runtime_error(std::string(label));
}
void reject(auto operation) {
    try {operation();} catch (const std::exception&) {return;}
    throw std::runtime_error("Accepted invalid original checkpoint.");
}
std::string bytes(const fs::path& path) {
    std::ifstream file(path,std::ios::binary);
    require(bool(file),"Missing original fixture.");
    return {std::istreambuf_iterator<char>(file),{}};
}
void timed(const fs::path& fixture,const fs::path& home,const fs::path& circuits,TrainingGround& ground,
           legacy::Kind expected) {
    const auto before=bytes(fixture);
    auto career=career::Career::open(fixture);
    const auto original=*career.nextSession(circuits);
    require(legacy::kind(original)==expected,"Wrong legacy session kind.");
    auto venue=ground.survey(original);
    auto model=ground.drivers();
    const auto paused=original.checkpoint["timed"]["ticks"].as_unsigned();
    const auto run=legacy::resume(original,venue,model);
    const auto& w=run.weekend();
    require(w.started() && !w.done() && w.report().ticks==paused && run.inputs().size()==paused,
            "Original timed session progress changed.");
    const auto& timed=original.checkpoint["timed"];
    require(run.view.focus==timed["focus"].get<int>() && run.view.rate==timed["rate"].get<int>() &&
            run.view.overview==timed["overview"].as_bool(),"Original timed view was lost.");
    if (expected==legacy::Kind::practice) {
        const auto& tune=w.race().vehicle(0).engine.setup();
        require(w.choice().seat==0 && w.choice().set[0]==setIndex("W02") &&
                w.stock().fitted[0]==setIndex("W02") && w.race().environment()->enabled() &&
                tune.engineMode==2 && tune.mixtureTrim==1 && tune.ignitionTrim==-1 &&
                tune.gearbox && tune.gearbox->mode==2 && tune.gearbox->bite==55,
                "Original manual driving, selected tyres or saved-tick trim was lost.");
        require(run.inputs().frames().size()==2 && !run.inputs().frames()[0].input.automatic &&
                run.inputs().frames()[0].input.steer==.1 && run.inputs().frames()[1].input.steer==-.1,
                "Original manual input tape changed.");
    } else {
        require(!w.choice().seat && w.choice().release==std::array{1,2} &&
                w.report().orders[0].pace==0 && w.report().orders[1].pace==2 && w.race().waiting(1),
                "Original qualifying queue or saved-tick pace was lost.");
    }
    auto originalCopy=home/"career.json";
    fs::create_directories(home);
    fs::copy_file(fixture,originalCopy);
    storage::RollingFile files(home,storage::Shelf::career);
    auto opened=files.open();
    require(opened.legacy,"Did not open the read-only legacy copy.");
    run.checkpoint(opened.book);
    files.save(opened.book);
    auto stored=files.open();
    require(!stored.legacy,"Conversion did not write to the native shelf.");
    auto nativeEntry=*stored.book.nextSession(circuits);
    journal::check(nativeEntry);
    auto restored=journal::Recording::resume(nativeEntry,venue,model);
    auto direct=journal::Recording::restore(original,venue,model,run.snapshot());
    require(restored.snapshot()==run.snapshot(),"Migrated timed session changed when reopened.");
    for (int tick=0;tick<120;++tick) {
        Input input{.7,0,-.12,0,false};
        direct.step(input);
        restored.step(input);
    }
    require(restored.snapshot()==direct.snapshot(),"Migrated timed session diverged after continuing.");
    restored.checkpoint(stored.book);
    files.save(stored.book);
    auto advanced=*files.open().book.nextSession(circuits);
    require(journal::Recording::resume(advanced,venue,model).snapshot()==direct.snapshot(),
            "Continuing and suspending the migrated timed session lost progress.");
    require(bytes(fixture)==before && bytes(originalCopy)==before,"Original save changed during migration.");
    for (const auto field:{"version","ticks","state","circuit","inputs","orders"}) {
        auto damaged=original;
        damaged.checkpoint["timed"][field]=nullptr;
        reject([&]{legacy::resume(damaged,venue,model);});
    }
    auto damaged=original;
    damaged.checkpoint["seed"]=original.seed+1;
    reject([&]{legacy::resume(damaged,venue,model);});
    damaged=original;
    damaged.checkpoint["timed"]["circuit"]=std::string(64,'0');
    reject([&]{legacy::resume(damaged,venue,model);});
    auto invalid=run.snapshot();
    invalid["origin"]["baseline"]["original_state"]=std::string(64,'0');
    reject([&]{journal::Recording::restore(original,venue,model,invalid);});
    std::stop_source cancelled;
    cancelled.request_stop();
    reject([&]{legacy::resume(original,venue,model,cancelled.get_token());});
    std::cout<<fixture.filename()<<" restored "<<paused<<" source ticks, then continued and reopened at "<<
        restored.weekend().report().ticks<<" ticks. Original bytes unchanged.\n";
}

// The source saves use the same weekend payload at the desk and inside
// sessions. Remove just the live tape or race to reproduce each desk phase.
void weekendDesk(const fs::path& fixture,const fs::path& home,const fs::path& circuits,TrainingGround& ground,
                 bool grid,bool ironman,bool standalone=false) {
    const auto original=bytes(fixture);
    auto book=career::Career::open(fixture);
    auto data=book.document();
    auto cp=data["season"]["checkpoint"];
    for (const auto key:{"timed","race","focus","overview"}) cp.as_object().erase(key);
    require(cp.contains("grid")==grid,"Wrong weekend desk fixture.");
    auto main=home/"career.json";
    fs::create_directories(home);
    if (standalone) {
        auto options=career::defaultsFor(career::Mode::Championship);
        options.laps=1;
        options.seed=data["season"]["seed"].get<unsigned>();
        auto season=career::Career::create(options);
        auto entry=*season.nextSession(circuits);
        require(entry.track==cp["track"].as_string(),"Standalone fixture needs Goldstone.");
        cp["seed"]=entry.seed;
        for (const auto key:{"era","suppliers","mind_setup","training","politics","gear_setup","brake_setup",
                            "suspension","ground","crew","personnel","strategist"})
            cp.as_object().erase(key);
        data=season.document();
        data["checkpoint"]=cp;
        main=home/"season.json";
    } else {
        data["season"]["checkpoint"]=cp;
        if (ironman) data["campaign"]["ironman"]=true;
    }
    auto old=career::Career::load(data);
    old.save(main);
    const auto copy=bytes(main);
    auto verify=[](const career::Career& opened){
        const auto entry=*opened.nextSession();
        if (journal::native(entry.checkpoint)) journal::check(entry);else legacy::check(entry);
    };
    storage::RollingFile files(home,standalone?storage::Shelf::season:storage::Shelf::career,verify);
    auto saved=files.open();
    require(saved.legacy && saved.book.ironman()==ironman,"Expected the original weekend desk.");
    const auto entry=*saved.book.nextSession(circuits);
    require(legacy::kind(entry)==legacy::Kind::desk,"Ordinary weekend not recognised.");
    const auto venue=ground.survey(entry);
    const auto model=ground.drivers();
    auto run=legacy::resume(entry,venue,model);
    const auto& w=run.weekend();
    require(!w.started() && !w.complete() && w.qualified()==grid && run.inputs().size()==0 &&
            run.draft && run.draft->timedRain==(cp["weather"].as_string()=="rain"),"Wrong converted weekend phase.");
    require(w.stock().save()==Allocation::load(cp["allocation"]).save(),"Weekend tyre allocation changed.");
    require(w.fitted().setup["factory"]["engines"]==cp["engine_pool"],"Installed engines changed.");
    for (int i=0;i<6;++i) {
        require(w.learned()[i]==cp["learned"].at(i).get<int>(),"Practice experience changed.");
        if (cp.contains("fitness_setup"))
            require(w.condition(i).core==cp["fitness_setup"].at(i).at(6).as_number(),"Driver temperatures changed.");
        if (grid) {
            require(w.report().timing[i].laps.size()==cp["grid"]["times"].at(i).size(),"Lost qualifying laps.");
            require(w.report().grid==timingOrder(w.report().timing,entry.seed),"Starting grid order was lost.");
        }
    }
    auto& plan=run.draft->selection;
    require(plan.run==(grid?Run::race:Run::practice) && plan.hour==cp["start_hour"].get<int>() &&
            plan.strategy.plans[1].front().fuel==cp["strategy"].at(1).at(0)["fuel"].get<int>() &&
            plan.strategy.mixtures[0]==cp["mixes"].at(0).get<int>(),"Weekend starting strategy changed.");
    if (!grid) {
        const bool wet=run.draft->timedRain;
        require(run.timedPresets && plan.tyre[0]==cp["session_plans"].at(wet?2:0).at(0).at(0).get<int>(),
                "Lost practice tyre selection.");
        plan.pace[1]=2;
        run.selectRun(plan,wet,Run::qualifying,false);
        require(!plan.seat && plan.tyre[1]==cp["session_plans"].at(1).at(1).at(0).get<int>(),
                "Wrong dry qualifying plan.");
        run.selectRun(plan,false,Run::practice,wet);
        require(plan.pace[1]==2,"The edited run plan was discarded.");
    }
    run.checkpoint(saved.book);files.save(saved.book);
    auto opened=files.open();
    auto restored=journal::Recording::resume(*opened.book.nextSession(circuits),venue,model);
    require(!opened.legacy && run.snapshot()==restored.snapshot(),"Desk did not survive native save conversion.");
    if (ironman) {
        restored.checkpoint(opened.book);files.save(opened.book);
        std::ofstream(home/"Native"/"career.json",std::ios::trunc)<<"interrupted";
        const auto recovered=files.open();
        require(recovered.recovered && recovered.book.ironman() &&
            journal::Recording::resume(*recovered.book.nextSession(circuits),venue,model).snapshot()==run.snapshot(),
            "Ironman did not recover the converted desk.");
    }
    auto next=restored.draft->selection;
    if (!grid) next.sky=restored.draft->timedRain?Sky::rain:Sky::dry;
    restored.start(next);
    for (int i=0;i<480;++i) restored.step();
    require(restored.weekend().started() && restored.weekend().report().run==next.run,
            "The desk launched the wrong run.");
    if (grid) require(restored.weekend().report().grid==w.report().grid,"Qualifying grid changed at the start.");
    else require(restored.weekend().sessionSeed()==(entry.seed^(0x7000u+cp["attempt"].get<unsigned>())),
                 "Wrong converted practice seed.");
    auto replay=journal::Recording::restore(entry,venue,model,restored.snapshot());
    require(replay.snapshot()==restored.snapshot(),"Converted weekend did not replay after leaving the desk.");
    auto bad=entry;
    for (const auto key:{"focus","overview","timed","state","check","kind"}) {
        bad=entry;
        bad.checkpoint[key]=nullptr;
        require(legacy::kind(bad)!=legacy::Kind::desk,"A partial live checkpoint was treated as a desk.");
        reject([&]{legacy::resume(bad,venue,model);});
    }
    bad=entry;bad.checkpoint["start_hour"]=8;
    reject([&]{legacy::check(bad);});
    bad=entry;bad.checkpoint["learned"].at(3)=cp["attempt"].get<int>()*10+1;
    reject([&]{legacy::check(bad);});
    bad=entry;bad.checkpoint["best_setups"]["rain"]=Json::array();
    reject([&]{legacy::check(bad);});
    bad=entry;
    bad.checkpoint["strategy"].at(0).at(0)["lap"]=5;
    reject([&]{legacy::check(bad);});
    bad=entry;
    bad.checkpoint["set_choices"].at(2).at(0)="SS01";
    reject([&]{legacy::resume(bad,venue,model);});
    if (grid) {
        bad=entry;bad.checkpoint["grid"]["set_ids"].at(1)="SS01";
        reject([&]{legacy::check(bad);});
    }
    require(bytes(fixture)==original && bytes(main)==copy,"Conversion changed the source weekend.");
    std::cout<<"Original desk: "<<(standalone?"championship":ironman?"Ironman":"career")
             <<(grid?" after qualifying":" before qualifying")<<", plans and stock restored, 480 ticks replayed.\n";
}

void convertedNomination(const fs::path& fixture,const fs::path& circuits,TrainingGround& ground) {
    // Model a guest entry using an actual legacy wet practice, preserving
    // its locked setup, recorded inputs and original surface.
    const auto before=bytes(fixture);
    auto career=career::Career::open(fixture);
    const auto source=career.nextSession(circuits)->checkpoint;
    career.mutate([](Json& d) {d["season"]["checkpoint"]=nullptr;});
    bool filed=false;
    for (const auto& driver:career.roster()) if (!driver.seat && !driver.retired) {
        try {career.fileEntries({career::EntryKind::Guest,driver.id,5,{},false});}
        catch (const std::exception&) {continue;}
        filed=true;
        break;
    }
    require(filed,"No guest available for original practice.");
    auto spec=career.nextSession(circuits).value();
    spec.checkpoint=source;
    auto venue=ground.survey(spec);
    auto converted=legacy::resume(spec,venue,ground.drivers());
    converted.checkpoint(career);
    const auto paused=converted.snapshot();
    require(journal::nominationOpen(*career.nextSession()),"Converted practice locked the guest nominations.");
    journal::amendNomination(career,1);
    auto changed=career.nextSession(circuits).value();
    require(!changed.grid[1].nominated && changed.grid[5].nominated,"Guest nomination did not change.");
    auto restored=journal::Recording::resume(changed,venue,ground.drivers());
    for (const auto key:{"inputs","commands","state","ticks","drivers","circuit","origin"})
        require(paused[key]==changed.checkpoint[key],"Guest nomination changed original practice history.");
    require(restored.snapshot()==changed.checkpoint,"Converted practice failed to replay after a nomination.");
    restored.act(journal::Command::practiceEnd);
    SessionChoice q;q.run=Run::qualifying;
    restored.start(q);restored.checkpoint(career);
    require(!journal::nominationOpen(*career.nextSession()),"Scoring nomination still open at qualifying.");
    reject([&]{journal::amendNomination(career,5);});
    require(bytes(fixture)==before,"Modified original practice when changing a guest nomination.");
    std::cout<<"Converted practice with a guest retained its baseline and inputs through nomination and locked at qualifying.\n";
}

void race(const fs::path& fixture,const fs::path& home,const fs::path& circuits,TrainingGround& ground) {
    const auto before=bytes(fixture);
    fs::create_directories(home);
    fs::copy_file(fixture,home/"career.json");
    storage::RollingFile files(home,storage::Shelf::career);
    auto original=files.open();
    auto entry=*original.book.nextSession(circuits);
    require(original.legacy && legacy::kind(entry)==legacy::Kind::race,"Missing original race.");
    const auto* envelope=entry.checkpoint.find("state");
    const auto& prior=(envelope ? *envelope : entry.checkpoint)["race"];
    auto venue=ground.survey(entry);
    auto model=ground.drivers();
    auto active=legacy::resume(entry,venue,model);
    const auto& w=active.weekend();
    require(w.started() && !w.done() && w.qualified() && w.report().run==Run::race &&
            w.report().ticks==prior["ticks"].get<unsigned>() && w.race().elapsed==prior["race"]["elapsed"].as_number(),
            "Original race clock or status changed.");
    if (!prior["formation"].is_null())
        require(w.formationTick()==prior["formation"].get<int>(),"Original formation clock changed.");
    if (const auto* wet=prior.find("water")) {
        const auto water=w.race().environment()->waterMap();
        const auto originalWater=packed::decode(wet->as_string(),water.size());
        require(w.race().environment()->enabled() && std::ranges::equal(water,originalWater),
                "Original water map changed.");
    } else require(!w.race().environment()->enabled(),"Dry original race acquired a different forecast.");
    const auto& priorControl=prior["control"];
    const bool pending=priorControl["pending"].as_bool();
    require(w.federationControl() && w.federationControl()->notice().pending==pending &&
            w.federationControl()->notice().minutes==priorControl["minutes"].get<int>() &&
            w.race().live()->hazards.objects.size()==prior["hazards"].size(),
            "Original race-control state or hazards changed.");
    if (const auto* clearances=prior.find("clearances")) {
        require(w.race().live()->dispatch.clearances.size()==clearances->size(),
                "Original track clearance dispatch disappeared.");
    }
    if (const auto* services=prior.find("rescue")) {
        const auto& dispatch=w.race().live()->dispatch;
        const auto& jobs=(*services)["recoveries"];
        require(dispatch.calls.size()==(*services)["calls"].size() &&
                dispatch.medical.size()==(*services)["medical"].size() &&
                dispatch.recoveries.size()==jobs.size(),"Original recovery dispatch changed.");
        for (std::size_t i=0;i<jobs.size();++i) {
            const auto& saved=jobs.at(i);
            const auto& recovery=dispatch.recoveries[i];
            require(recovery.call.station==saved["station"].get<int>() &&
                    recovery.crane==saved["crane"].get<int>() && recovery.depart==saved["depart"].as_number() &&
                    recovery.push==saved["push"].as_bool(),"Original marshal or crane assignment changed.");
        }
    }
    std::size_t finishers=0;
    std::size_t stops=0;
    for (int i=0;i<6;++i) {
        const auto& car=w.race().cars[i];
        const auto& source=prior["cars"].at(i);
        const auto& finish=prior["race"]["finish"].at(i);
        finishers+=car.finished;
        require(car.x==source["x"].as_number() && car.y==source["y"].as_number() && car.gear==source["gear"].get<int>() &&
                car.finished==!finish.is_null() && (!car.finished || w.race().finishTime(i)==finish.as_number()),
                "Original race positions, gears or finish times changed.");
        require(w.race().vehicle(i).engine.state.fuel==prior["stints"].at(i)["fuel"].as_number() &&
                std::abs(w.stock().current(i,w.race().vehicle(i).wheels).km-prior["allocation"]["sets"].at(i)
                    [prior["allocation"]["fitted"].at(i).as_string()]["km"].as_number())<1e-12,
                "Original fuel or tyre mileage changed.");
        require(w.race().pack()->driver(i).team.learning->save()==
                drivers::Learning::load(prior["training"]["people"].at(i)).save(),"Original driver learning changed.");
        const auto& plan=w.race().vehicle(i).engine.state.launch.plan;
        const auto& originalPlan=prior["launch"]["rows"].at(i)["plan"];
        require(plan.style==originalPlan["style"].get<int>() && plan.rpm==originalPlan["rpm"].get<int>() &&
                plan.bite==originalPlan["bite"].get<int>(),"Original grid launch plan changed.");
        const auto& visit=prior["pits"]["visits"].at(i);
        const auto& receipts=prior["pits"]["history"].at(i);
        stops+=receipts.size()+!visit.is_null();
        require(w.pits().history[i].size()==receipts.size(),"Original pit receipts changed.");
        require(bool(w.pits().visits[i])==!visit.is_null(),"Original pit service status changed.");
        if (!visit.is_null())
            require(w.pits().visits[i]->arrived==visit["arrived"].as_number() &&
                    w.pits().visits[i]->remaining==visit["remaining"].as_number() &&
                    w.pits().visits[i]->service==visit["service"].as_number() && w.race().visiting(i),
                    "Original pit service work or time changed.");
    }
    active.checkpoint(original.book);
    files.save(original.book);
    auto converted=files.open();
    auto native=*converted.book.nextSession(circuits);
    auto replay=journal::Recording::resume(native,venue,model);
    require(replay.snapshot()==active.snapshot(),"Imported race anchor changed when loaded.");
    if (pending) {
        const auto priorSnapshot=replay.snapshot();
        replay.step();
        require(replay.snapshot()==priorSnapshot && replay.weekend().race().elapsed==w.race().elapsed,
                "The migrated red flag no longer holds the clock.");
        for (auto* simulator:{&active,&replay})
            require(simulator->act(journal::Command::release),"The original restart could not be released.");
        require(!w.federationControl()->notice().pending &&
                w.federationControl()->notice().minutes==priorControl["minutes"].get<int>()+priorControl["delay"].get<int>(),
                "Original stopped time was lost.");
    }
    if (w.forming()) {
        for (auto* simulator:{&active,&replay}) {
            while (simulator->weekend().forming()) simulator->step();
            require(simulator->weekend().countdown()==360 && simulator->weekend().race().elapsed==0 &&
                    simulator->weekend().report().ticks==0,"Formation lap did not hand over to the full grid countdown.");
            simulator->step();
            require(simulator->weekend().countdown()==359 && simulator->weekend().race().elapsed==0,
                    "Grid countdown advanced the race clock.");
        }
        require(active.snapshot()==replay.snapshot(),"Resumed formation lap diverged before lights.");
    }
    for (int n=0;n<48 && !active.weekend().done();++n) {
        active.step();
        replay.step();
    }
    require(replay.snapshot()==active.snapshot(),"Reopened race diverged after advancing.");
    if (!active.weekend().done()) {
        active.checkpoint(converted.book);
        files.save(converted.book);
        converted=files.open();
        native=*converted.book.nextSession(circuits);
        replay=journal::Recording::resume(native,venue,model);
        require(replay.snapshot()==active.snapshot(),"Race changed after suspension.");
    }
    for (auto* run:{&active,&replay}) run->drive();
    require(replay.snapshot()==active.snapshot() && replay.weekend().complete(),
            "Imported original race failed to produce a stable native classification.");
    const auto& result=replay.weekend().result();
    if (const auto* flags=prior.find("black_flags")) {
        for (const auto& row:(*flags)["pending"].as_array()) {
            const auto i=row.at(0).get<unsigned>();
            if (!prior["pits"]["visits"].at(i).is_null() &&
                prior["pits"]["visits"].at(i)["black_flag"].as_bool())
                require(!result.finish[i] && result.reasons[i]=="Disqualified",
                        "A saved black-flag pit return did not disqualify the car.");
        }
    }
    for (int i=0;i<6;++i) {
        const auto& priorTime=prior["race"]["finish"].at(i);
        if (!priorTime.is_null()) require(result.finish[i]==priorTime.as_number(),"Original finisher lost their time.");
    }
    converted.book.submit(native,result);
    files.save(converted.book);
    require(files.open().book.rounds()==1 && bytes(fixture)==before && bytes(home/"career.json")==before,
            "Original race mutated or classification was not submitted exactly once.");
    auto bad=entry;
    if (envelope) {
        bad.checkpoint["state"]["race"]["weather"]["water"]=.561;
    } else {
        bad.checkpoint["race"]["training"]["route"]["circuit"]=std::string(64,'0');
        reject([&]{legacy::resume(bad,venue,model);});
        bad=entry;
        bad.checkpoint["race"]["event"].at(3)=entry.seed+1;
    }
    reject([&]{legacy::resume(bad,venue,model);});
    std::cout<<fixture.filename()<<" restored "<<prior["ticks"].get<unsigned>()<<" source ticks and "<<finishers<<
        " classified finishers and "<<stops<<" pit visits/receipts, advanced and reopened, then submitted the native finish. Original bytes unchanged.\n";
}

void delegatedQualifying(const fs::path& fixture,const fs::path& circuits,TrainingGround& ground) {
    const auto before=bytes(fixture);
    auto career=career::Career::open(fixture);
    auto entry=*career.nextSession(circuits);
    auto venue=ground.survey(entry);
    auto model=ground.drivers();
    auto live=legacy::resume(entry,venue,model);
    auto saved=entry.checkpoint["state"]["ticks"].as_unsigned();
    require(legacy::kind(entry)==legacy::Kind::qualifying && live.inputs().size()==saved &&
            live.weekend().report().ticks==saved && live.weekend().report().run==Run::qualifying,
            "Original delegated qualifying lost progress.");
    for (int n=0;n<120;++n) live.step();
    auto replay=journal::Recording::restore(entry,venue,model,live.snapshot());
    require(replay.snapshot()==live.snapshot() && bytes(fixture)==before,
            "Original delegated qualifying changed after continuing or saving.");
    entry.checkpoint["state"]["ticks"]=saved+1;
    reject([&]{legacy::resume(entry,venue,model);});
    std::cout<<fixture.filename()<<" verified the original checksum, imported "<<saved<<" ticks, then resumed at "<<
        replay.inputs().size()<<" ticks.\n";
}
void recoverOriginal(const fs::path& fixture,const fs::path& home) {
    fs::create_directories(home);
    const auto before=bytes(fixture);
    auto damaged=read_json(fixture);
    damaged["campaign"]["interruption"]["state"]["ticks"]=361;
    const auto main=home/"career.json";
    const auto backup=home/"career.bak";
    fs::copy_file(fixture,backup);
    write_json_atomic(main,damaged,-1);
    const auto damagedBytes=bytes(main);
    storage::RollingFile file(home,storage::Shelf::career,[](const career::Career& book) {
        if (auto entry=book.nextSession()) {
            if (journal::native(entry->checkpoint)) journal::check(*entry);
            else legacy::check(*entry);
        }
    });
    auto opened=file.open();
    require(opened.recovered && opened.legacy && bytes(backup)==before && bytes(main)==damagedBytes,
            "Original delegated checksum did not trigger read-only backup recovery.");
    std::cout<<"An edited original unattended save reopened from its valid backup without changing either source.\n";
}

void supportHeat(const fs::path& fixture,const fs::path& home,const fs::path& circuits,TrainingGround& ground) {
    fs::create_directories(home);
    const auto before=bytes(fixture);
    fs::copy_file(fixture,home/"career.json");
    storage::RollingFile files(home,storage::Shelf::career,[](const career::Career& book) {
        if (auto next=book.nextSession()) {
            if (journal::native(next->checkpoint)) journal::check(*next);
            else legacy::check(*next);
        }
    });
    auto opened=files.open();
    const auto entry=*opened.book.nextSession(circuits);
    const auto& source=legacy::detail::delegated(entry.checkpoint);
    const auto& saved=source["race"];
    require(opened.legacy && entry.kind!=career::SessionKind::Championship && entry.laps==1 &&
            legacy::kind(entry)==legacy::Kind::race && legacy::supportContinuation(entry).has_value(),
            "Original support interruption was not recognised.");
    const auto venue=ground.survey(entry);
    const auto model=ground.drivers();
    auto live=legacy::resume(entry,venue,model);
    const auto& race=live.weekend().race();
    require(!live.weekend().qualified() && live.weekend().report().run==Run::race && live.weekend().pits().delegate &&
            race.ticks()==saved["ticks"].get<unsigned>() && race.elapsed==saved["race"]["elapsed"].as_number() &&
            live.weekend().countdown()==saved["director"]["countdown"].get<unsigned>(),"Original support heat clock changed.");
    for (int i=0;i<6;++i) {
        const auto& c=race.cars[i];
        const auto& from=saved["cars"].at(i);
        require(c.x==from["x"].as_number() && c.y==from["y"].as_number() && c.gear==from["gear"].get<int>() &&
                race.pack()->driver(i).team.learning->save()==drivers::Learning::load(saved["training"]["people"].at(i)).save(),
                "Original support heat lost vehicle or driver progress.");
    }
    for (int i=0;i<120;++i) live.step();
    live.checkpoint(opened.book);
    files.save(opened.book);
    auto converted=files.open();
    const auto convertedEntry=*converted.book.nextSession(circuits);
    auto replay=journal::Recording::resume(convertedEntry,venue,model);
    require(!converted.legacy && live.snapshot()==replay.snapshot() &&
            legacy::supportContinuation(convertedEntry)==legacy::supportContinuation(entry),
            "Support heat or its continuation changed when reopened.");
    for (auto* run:{&live,&replay}) run->drive();
    require(live.weekend().complete() && live.snapshot()==replay.snapshot() &&
            replay.weekend().result().clocks>saved["ticks"].get<unsigned>(),"Support heat did not finish deterministically.");
    converted.book.submit(convertedEntry,replay.weekend().result());
    files.save(converted.book);
    const auto after=files.open();
    const auto cup=entry.kind==career::SessionKind::Historical ? "past" : "academy";
    require(after.book.document()["campaign"][cup]["races"].size()==opened.book.document()["campaign"][cup]["races"].size()+1 &&
            !after.book.document()["campaign"].contains("interruption") &&
            bytes(fixture)==before && bytes(home/"career.json")==before,
            "Support heat was not banked correctly or original files changed.");
    auto damaged=entry;
    damaged.checkpoint["state"]["race"]["ticks"]=saved["ticks"].as_unsigned()+1;
    reject([&]{legacy::check(damaged);});
    reject([&]{legacy::resume(damaged,venue,model);});
    damaged.checkpoint["check"]=legacy::detail::unattendedChecksum(damaged.checkpoint["state"]);
    reject([&]{legacy::check(damaged);});
    reject([&]{legacy::resume(damaged,venue,model);});
    constexpr std::array<std::string_view,4> continuations{"office","enter-round","one","all"};
    for (std::size_t i=0;i<continuations.size();++i) {
        auto intention=entry;
        intention.checkpoint["state"]["after"]=continuations[i];
        intention.checkpoint["check"]=legacy::detail::unattendedChecksum(intention.checkpoint["state"]);
        require(legacy::supportContinuation(intention)==legacy::SupportContinuation(i),"Original continuation choice changed.");
    }
    damaged=entry;
    ++damaged.seed;
    reject([&]{legacy::check(damaged);});
    std::cout<<fixture.filename()<<" restored a support heat at "<<saved["ticks"].as_unsigned()<<" source ticks, "
        "advanced and reopened, then submitted the matching native result once. Original bytes unchanged.\n";
}

void marshalTreatment(const fs::path& fixture,const fs::path& circuits,TrainingGround& ground) {
    const auto before=bytes(fixture);
    const auto book=career::Career::open(fixture);
    auto entry=*book.nextSession(circuits);
    const auto venue=ground.survey(entry);
    const auto model=ground.drivers();
    const auto& course=*venue->course.physics->circuit;
    const auto& original=entry.checkpoint["race"];
    const auto elapsed=original["race"]["elapsed"].as_number();
    const auto& point=course.baseRoute()[course.baseRoute().size()/2];
    const auto height=course.heightAt(point.x,point.y);
    const auto activeSeat=original["race"]["active"].at(0).get<std::size_t>();
    // Keep the final runner away from the line while exercising the treatment
    // stages on this copied original race, which otherwise finishes at once.
    const auto& remote=course.baseRoute()[course.baseRoute().size()/4];
    auto& running=entry.checkpoint["race"]["cars"].at(activeSeat);
    running["x"]=remote.x;running["y"]=remote.y;running["vx"]=0.;running["vy"]=0.;
    entry.checkpoint["race"]["race"]["distance"].at(activeSeat)=course.length*.25;
    const auto waypoints=Json::array({Json::array({point.x,point.y,height}),Json::array({point.x,point.y+3.,height})});
    const auto patient=Json::object({{"key","pickup/0/24.000000000/picker"},{"outfit",0},{"cause","car"},
        {"elapsed",elapsed-6},{"heading",0.},{"knock",Json::array({.4,0.})},{"path",waypoints},{"exposed",true},
        {"treatment",true},{"medical_started",elapsed-4.8},{"medical_recall",nullptr}});
    entry.checkpoint["race"]["incident_state"]["npc_hits"]=Json::array({patient});
    legacy::check(entry);
    auto live=legacy::resume(entry,venue,model);
    const auto& race=live.weekend().race();
    const auto& dispatch=race.live()->dispatch;
    const auto& active=dispatch.casualties.front();
    require(dispatch.casualties.size()==1 && active.key==patient["key"].as_string() && active.aidActive(elapsed) &&
            active.aid(elapsed).carrying && active.patient(elapsed).fallen==1 &&
            active.patient(elapsed).point.xy==active.aid(elapsed).point.xy &&
            active.aidEnd()>elapsed && active.aidEnd()<elapsed+1.7,"Original carrying phase changed during import.");
    const auto sites=dispatch.warnings(race,*race.live());
    require(sites.size()>=2 && std::ranges::all_of(sites.end()-2,sites.end(),&rescue::Caution::serious),
            "A casualty or the medical party was omitted from double yellows.");
    for (int i=0;i<24;++i) live.step();
    auto replay=journal::Recording::restore(entry,venue,model,live.snapshot());
    require(replay.snapshot()==live.snapshot() && replay.weekend().race().live()->dispatch.casualties.front().aid(elapsed+.2).carrying,
            "An active treatment changed after reopening the converted session.");
    for (int i=0;i<180;++i) {live.step();replay.step();}
    require(replay.snapshot()==live.snapshot() && race.live()->dispatch.casualties.empty(),
            "Evacuation did not complete at the saved treatment clock.");

    auto damaged=entry;
    auto& bad=damaged.checkpoint["race"]["incident_state"]["npc_hits"];
    bad.push_back(patient);
    reject([&]{legacy::check(damaged);});
    bad.as_array().pop_back();
    bad.at(0)["medical_recall"]=elapsed;
    reject([&]{legacy::check(damaged);});
    reject([&]{legacy::resume(damaged,venue,model);});
    bad.at(0)=patient;
    bad.at(0)["path"].at(1).at(1)=point.y+500.;
    reject([&]{legacy::check(damaged);});
    bad.at(0)=patient;
    for (const auto field:{"treatment","medical_started","medical_recall"}) bad.at(0).as_object().erase(field);
    bad.at(0)["elapsed"]=elapsed-.42;
    auto older=legacy::resume(damaged,venue,model);
    const auto& selfRecovery=older.weekend().race().live()->dispatch.casualties.front();
    require(!selfRecovery.treatment && selfRecovery.patient(elapsed).fallen>.9,"Older on-foot hit cannot stand and retreat.");
    require(bytes(fixture)==before,"Original race fixture changed during marshal conversion.");
    std::cout<<fixture.filename()<<" imported an active medical evacuation and an older untreated injury, "
        "verified double yellows and deterministic clearance, then rejected malformed injuries.\n";
}

void onFootCollision(const fs::path& fixture,const fs::path& circuits,TrainingGround& ground) {
    const auto book=career::Career::open(fixture);
    const auto entry=*book.nextSession(circuits);
    const auto venue=ground.survey(entry);
    const auto& course=*venue->course.physics->circuit;
    const auto route=course.baseRoute();
    const auto index=route.size()/2;
    const auto point=route[index];
    const auto tangent=route[index+1]-route[index-1];
    const auto along=tangent*(1/tangent.length());
    const auto height=course.heightAt(point.x,point.y);
    RaceSettings settings;
    settings.track=venue->course.physics;
    settings.live=std::make_shared<LiveSettings>();
    Race race(venue->course.nodes,2,0,{},settings);
    race.elapsed=10.;
    auto& live=*race.live();
    auto& dispatch=live.dispatch;
    auto& car=race.cars[1];
    const auto p=point-along*2.62;
    car.x=p.x;car.y=p.y;car.z=height;car.heading=std::atan2(along.y,along.x);
    double vx=23*along.x,vy=23*along.y,yaw=0.;
    const MovingBody runner{1,{car,vx,vy,yaw,600,760},point-along*2.81};
    WheelLoss wheel;
    wheel.elapsed=1.;wheel.origin=point;wheel.z=height;wheel.awaiting=true;
    live.entries[0].health.lost=wheel;
    live.entries[0].health.lost->awaiting=false;
    live.entries[0].health.lost->collected=9.95;
    rescue::Pickup job{0,7,wheel,{point,height},{{point-along*1.6,height},{point,height}},7.8,1.6};
    dispatch.pickups.push_back(job);
    dispatch.collisions(race,live,std::span{&runner,1});
    require(dispatch.casualties.size()==1 && dispatch.casualties.front().key==job.key() &&
            dispatch.casualties.front().treatment && !dispatch.casualties.front().wheel &&
            std::hypot(vx,vy)<23 && dispatch.pickups.front().recall==10 &&
            live.entries[0].health.lost->active(10.),"Swept car contact did not injure the picker and release the carried wheel.");
    dispatch.collisions(race,live,std::span{&runner,1});
    require(dispatch.casualties.size()==1,"A swept car contact duplicated a casualty.");

    race.cars[0].retired=race.cars[1].retired=true;
    race.elapsed=11.2;
    dispatch.advance(race,live,false);
    const auto& injured=dispatch.casualties.front();
    require(injured.started==11.2 && injured.aidActive(11.2) && !injured.aid(11.2).carrying,
            "Medics did not take the first clear dispatch window.");
    race.cars[1].retired=false;
    race.elapsed=injured.arrival()+.1;
    dispatch.advance(race,live,false);
    require(injured.recall==race.elapsed && !injured.aid(race.elapsed).carrying,
            "Medics did not withdraw before lifting the casualty when traffic returned.");
    race.cars[1].retired=true;
    race.elapsed=injured.aidEnd()+.1;
    dispatch.advance(race,live,false);
    require(injured.started==race.elapsed && injured.recall<0,"Safe window did not allow recall and redispatch.");
    race.elapsed=injured.aidEnd()+.1;
    dispatch.advance(race,live,false);
    require(dispatch.casualties.empty(),"Medical evacuation did not release the incident scene.");

    dispatch.pickups.clear();
    dispatch.clearances.clear();
    race.elapsed=29.;
    const auto staging=point+along.right()*1.6;
    rescue::Clearance cleanup{0,26.4,{{1,point,28.9,31.9}},{staging,height}};
    dispatch.clearances.push_back(cleanup);
    const auto worker=cleanup.worker(course,race.elapsed,0).point;
    wheel.origin=worker.xy-along*2.80;
    wheel.velocity=along*9;
    wheel.z=height;
    wheel.elapsed=race.elapsed-.27;
    wheel.awaiting=false;
    wheel.lift=4.;
    wheel.rise=3.3;
    live.entries[0].health.lost=wheel;
    dispatch.collisions(race,live,{});
    require(dispatch.casualties.empty(),"A loose tyre over the worker registered a strike.");
    wheel.rise=0.;
    live.entries[0].health.lost=wheel;
    dispatch.collisions(race,live,{});
    require(dispatch.casualties.size()==1 && dispatch.casualties.front().wheel &&
            dispatch.casualties.front().key==cleanup.key(0) &&
            dispatch.clearances.front().recall==race.elapsed && live.entries[0].health.lost->redirected==race.elapsed,
            "A swept airborne tyre failed to strike the cleaner and recall the cleanup crew.");
    std::cout<<"Live swept contacts struck a picker and a cleaner, dropped the carried wheel, "
        "recalled the cleanup crew, and recalled and redispatched the medics.\n";
}
void writeFixture(const fs::path& file,const auto& chunks,std::size_t length) {
    std::string encoded;
    for (const auto chunk:chunks) encoded+=chunk;
    const auto data=packed::expand(packed::unbase64(encoded),length);
    write_file_atomic(file,{reinterpret_cast<const char*>(data.data()),data.size()});
}

void writeBundledFixtures(const fs::path& dir) {
    fs::create_directories(dir);
    for (const auto& fixture:legacy::testdata::fixtures)
        writeFixture(dir/fixture.name,fixture.encoded,fixture.length);
}
} // namespace

int main(int argc,char** argv) try {
    require(argc==3 || argc==4 || argc==5,"Usage: legacy-tests <native assets> [legacy fixtures | --support <fixture>] <isolated home>");
    const bool extended=argc==4;
    const fs::path assets=argv[1],home=fs::path(argv[argc-1])/
        ("case-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    const fs::path source=extended ? fs::path(argv[2]) : home/"original-fixtures";
    TrainingGround ground(drivers::loadModel(assets/"Adelaide.dfai",assets/"data"));
    if (argc==5) {
        require(std::string_view(argv[2])=="--support","Expected --support <fixture>.");
        supportHeat(argv[3],home,assets/"circuits",ground);
        return 0;
    }
    if (!extended) writeBundledFixtures(source);
    timed(source/"practice.json",home/"practice",assets/"circuits",ground,legacy::Kind::practice);
    convertedNomination(source/"practice.json",assets/"circuits",ground);
    weekendDesk(source/"practice.json",home/"desk-practice",assets/"circuits",ground,false,false);
    weekendDesk(source/"qualifying.json",home/"desk-repeat",assets/"circuits",ground,false,true);
    weekendDesk(source/"race.json",home/"desk-grid",assets/"circuits",ground,true,true);
    weekendDesk(source/"race.json",home/"desk-season",assets/"circuits",ground,true,false,true);
    timed(source/"qualifying.json",home/"qualifying",assets/"circuits",ground,legacy::Kind::qualifying);
    race(source/"race.json",home/"race",assets/"circuits",ground);
    marshalTreatment(source/"race.json",assets/"circuits",ground);
    onFootCollision(source/"race.json",assets/"circuits",ground);
    delegatedQualifying(source/"delegated-qualifying.json",assets/"circuits",ground);
    recoverOriginal(source/"delegated-qualifying.json",home/"source-recovery");
    fs::create_directories(home/"original-fixtures");
    const auto historical=home/"original-fixtures"/"v0.15.0-historical-heat.json";
    writeFixture(historical,legacy::testdata::historicalHeat,legacy::testdata::historicalHeatLength);
    supportHeat(historical,home/"historical",assets/"circuits",ground);
    if (extended) {
        race(source/"pit-service.json",home/"pit-service",assets/"circuits",ground);
        race(source/"pit-receipt.json",home/"pit-receipt",assets/"circuits",ground);
        race(source/"delegated-race.json",home/"delegated-race",assets/"circuits",ground);
        race(source/"red-flag.json",home/"red-flag",assets/"circuits",ground);
        race(source/"clearance.json",home/"clearance",assets/"circuits",ground);
        race(source/"black-flag.json",home/"black-flag",assets/"circuits",ground);
        race(source/"formation-active.json",home/"formation-active",assets/"circuits",ground);
        race(source/"formation-complete.json",home/"formation-complete",assets/"circuits",ground);
        if (fs::is_regular_file(source/"adelaide-recovery.json"))
            race(source/"adelaide-recovery.json",home/"adelaide-recovery",assets/"circuits",ground);
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
