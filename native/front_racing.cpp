#include "gl.hpp"
#include "front.hpp"
#include "legacy.hpp"
#include "broadcast.hpp"
#include "works_ui.hpp"
#include "driver_ui.hpp"
#include "team_reports.hpp"
#include "equipment_ui.hpp"
#include <algorithm>

namespace df::ui {
namespace {
SessionChoice initialPlan(const Weekend& w) {
    SessionChoice choice;
    choice.run=w.qualified() || w.spec().kind!=career::SessionKind::Championship ? Run::race:
        w.spec().qualifyingRequired ? Run::qualifying:Run::practice;
    choice.strategy.delegate=true;
    return choice;
}
bool heldByControl(const Weekend& w) {
    auto control=w.federationControl();
    return control && control->notice().pending && !w.pits().delegate;
}
void keepRunningCarInView(Front& f,const Weekend& w) {
    const auto& race=w.race();
    const auto focus=f.recording->view.focus;
    auto running=[&](int i){return !race.cars[i].retired && !race.cars[i].finished;};
    if (running(focus)) return;
    const auto& loss=race.live()->entries[focus].health.lost;
    if (loss && race.elapsed>=loss->elapsed && race.elapsed-loss->elapsed<2.5) return;
    const auto& order=w.report().order;
    if (const auto next=std::ranges::find_if(order,running);next!=order.end()) {
        f.recording->view.focus=*next;
        tv(f).lastChange=f.seconds;
    }
}
}
void Front::startWork(int count,bool importLegacy) {
    if (!next) throw std::runtime_error("Register the team before entering a race.");
    bool history=!book->founded();
    bool resuming=!next->checkpoint.is_null();
    using Follow=legacy::SupportContinuation;
    // An explicit new delegation overrides the original request. With Resume,
    // an imported support race must finish before the intended GP can start.
    std::optional<Follow> after;
    if (resuming && journal::native(next->checkpoint)) journal::check(*next);
    if (resuming && !count && next->kind!=career::SessionKind::Championship)
        after=legacy::supportContinuation(*next);
    if (resuming && !journal::native(next->checkpoint) && !importLegacy) {
        auto kind=legacy::kind(*next);
        if (kind==legacy::Kind::unsupported || kind==legacy::Kind::none)
            throw std::runtime_error("This checkpoint format cannot be converted. Your original save is unchanged.");
        std::string details=kind==legacy::Kind::desk ?
            "Convert this weekend, including completed times, tyres and pit strategy? New driving uses the current simulation." :
            kind==legacy::Kind::race ?
            "Convert the saved race to the current simulation? Handling and subsequent lap times may change." :
            "Replay the recorded inputs in the current simulation? The clock will resume at the saved tick. Car positions and lap times may differ.";
        if (after) {
            details="Convert and finish the support races, then ";
            details+=*after==Follow::enterRound?"open the race weekend?":*after==Follow::one?"delegate one Grand Prix?":
                     *after==Follow::all?"delegate the rest of the season?":"return to the team office?";
        }
        confirm(details+" A separate native file will keep the converted session. The original stays intact.","CONVERT",
                [this,count]{startWork(count,true);});
        return;
    }
    auto title=count ? history?"The early years   /   1947 - 1966":"Delegating the race weekend":
        (resuming?"Reopening ":"Surveying ")+readable(next->track);
    run(title,[this,count,history,importLegacy,after](std::stop_token stop)->Action {
        if (count) goal=count;
        int ran=0;
        for (;;) {
            if (stop.stop_requested() || !next || (history && book->founded())) break;
            auto entry=book->nextSession(root/"circuits",home);
            if (!entry) throw std::runtime_error("The entry list changed before the session.");
            const bool grandPrix=entry->kind==career::SessionKind::Championship;
            if (grandPrix && after==Follow::office) break;
            auto venue=ground.survey(*entry,stop);
            if (stop.stop_requested()) break;
            if (!venue) throw std::runtime_error("Could not survey this circuit.");
            bool converting=!entry->checkpoint.is_null() && !journal::native(entry->checkpoint);
            if (converting && !importLegacy) throw std::runtime_error("Open this entry to review the original checkpoint first.");
            if (!entry->checkpoint.is_null()) {
                try {
                    auto resume=converting ? legacy::resume(*entry,venue,ground.drivers(),stop):
                        journal::Recording::resume(*entry,venue,ground.drivers(),stop);
                    recording=std::make_unique<journal::Recording>(std::move(resume));
                } catch (...) {if (stop.stop_requested()) break;throw;}
            } else recording=std::make_unique<journal::Recording>(*entry,venue,ground.drivers());
            submitted=false;
            lastCheckpoint=recording->inputs().size();
            if (converting) {
                if (stop.stop_requested()) {recording.reset();break;}
                commitEvent(recording->weekend().complete(),false);
            }
            if (!count && (!after || (grandPrix && after==Follow::enterRound))) {
                return [this,converting] {
                    auto& w=recording->weekend();
                    plan=initialPlan(w);timedRain=false;
                    if (recording->draft) {
                        plan=recording->draft->selection;
                        timedRain=recording->draft->timedRain;
                    }
                    states.erase("pit wall");
                    tv(*this).commentary=RaceCommentary{};
                    raceAudio.reset();paused=false;accumulator=0;shift=0;held.fill(false);
                    if (w.complete()) finishEvent();
                    else if (w.started() && !w.done()) {paused=true;go("live");}
                    else go("weekend");
                    if (converting) notify("Session converted to native physics. The original save is preserved.");
                };
            }
            recording->delegate(stop);
            if (!recording->weekend().complete()) {
                if (recording->weekend().started()) commitEvent(false,false);
                recording.reset();
                break;
            }
            commitEvent(true);recording.reset();
            progress=++ran;
            if (after ? (grandPrix && after==Follow::one) : ran>=count) break;
        }
        const bool interrupted=stop.stop_requested();
        return [this,ran,interrupted,after]{
            landing();
            if (book->founded() && !book->winter() && (interrupted || after!=Follow::office)) go("calendar");
            notify(interrupted ? "Suspended. Your progress is saved.":std::to_string(ran)+(ran==1 ? " event":" events")+" complete.");
        };
    });
}
void Front::commitEvent(bool final,bool savePlan) {
    commitEvent(final,savePlan,false);
}
void Front::commitEvent(bool final,bool savePlan,bool forceCheckpoint) {
    if (!recording || submitted) return;
    const auto& w=recording->weekend();
    if (isExhibition(w.spec())) {lastCheckpoint=recording->inputs().size();return;}
    if (final) {
        edit([&w](Book& draft){draft.submit(w.spec(),w.result());});
        submitted=true;
    } else {
        if (savePlan) {
            SessionChoice draftPlan=plan;
            if (draftPlan.run==Run::qualifying) draftPlan.seat.reset();
            if (!forceCheckpoint && !w.started() && recording->commands().empty() && !recording->draft &&
                !timedRain && journal::choice(draftPlan)==journal::choice(initialPlan(w))) return;
            recording->draft=journal::Recording::Draft{std::move(draftPlan),timedRain};
        }
        edit([this](Book& draft){recording->checkpoint(draft);});
        lastCheckpoint=recording->inputs().size();
    }
}
void Front::suspend() {
    bool standalone=recording && isExhibition(recording->weekend().spec());
    if (recording) {
        commitEvent(recording->weekend().complete());
        recording.reset();
    }
    if (standalone) {go("garage");return;}
    go("calendar");
    if (next && !next->checkpoint.is_null()) notify("Session saved. Choose Resume to continue.");
}
void Front::delegateRun(bool all) {
    if (!recording) throw std::runtime_error("Open a weekend first.");
    run(all?"Delegating weekend":"Finishing session",[this,all](std::stop_token stop)->Action {
        if (all) recording->delegate(stop);
        else {
            recording->act(journal::Command::delegate,0,true);recording->drive(stop);
        }
        return [this] {
            if (recording->weekend().done()) finishEvent();
            else {paused=true;go("live");commitEvent(false);}
        };
    });
}
void Front::launchSession() {
    auto choice=plan;
    if (choice.run==Run::qualifying) choice.seat.reset();
    if (choice.run!=Run::race) choice.sky=timedRain ? Sky::rain:Sky::dry;
    recording->start(choice);
    raceAudio.reset();
    states.erase("pit wall");
    recording->view.focus=int(choice.seat.value_or(0));
    recording->view.rate=1;
    auto& feed=tv(*this);feed=Broadcast{};
    if (engine(*this)) {
        feed.lens=choice.seat ? 2:1;
        recording->view.camera=feed.lens;recording->view.overview=false;
    } else if (b.software()) recording->view.overview=!choice.seat;
    paused=false;shift=0;accumulator=0;held.fill(false);
    go("live");
    commitEvent(false);
}
void Front::finishEvent() {
    auto& w=recording->weekend();
    if (w.complete()) tv(*this).commentary.finish(w);
    go("result");held.fill(false);paused=true;
    commitEvent(w.complete());
}
void Front::updateLive(double dt) {
    if (!recording || paused) return;
    auto& w=recording->weekend();
    if (w.done()) {finishEvent();return;}
    if (heldByControl(w)) return;
    const auto key=[this](int code,int other){return held[code] || held[other];};
    Input input{double(key('W',VK_UP)),double(key('S',VK_DOWN)),double(key('D',VK_RIGHT))-key('A',VK_LEFT)};
    input.automatic=automatic;
    auto& feed=tv(*this);
    const auto& race=w.race();
    const bool main=w.report().run==Run::race;
    const auto agreements=w.team().agreementSerials();
    if (main) feed.commentary.prepare(w,book && !isExhibition(w.spec())?&*book:nullptr);
    auto mistakes=[&race]{
        unsigned total=0;
        for (auto& car:race.cars) total+=car.invalidLaps;
        return total;
    };
    const bool raining=race.environment() && race.environment()->rain>.03;
    const unsigned priorInvalid=feed.autoPause?mistakes():0;
    const bool forming=w.forming();
    const bool lights=w.countdown() && !forming;
    accumulator+=lights?std::min(dt,w.countdown()*tickSeconds):std::min(dt,.2)*recording->view.rate;
    while (accumulator+1.e-10>=tickSeconds) {
        const auto previousTick=race.ticks();
        input.shift=shift;shift=0;
        recording->step(input);accumulator-=tickSeconds;
        if (forming && !w.forming()) {
            // Discard the fast-forward budget left over from the formation lap.
            accumulator=0;
            recording->view.rate=1;
        }
        if (w.done()) {
            finishEvent();
            if (main && !muted) finalRadio=raceAudio.finishAgreement(w,agreements,output?output->radioBank():nullptr);
            return;
        }
        if (heldByControl(w)) {accumulator=0;commitEvent(false);return;}
        if (feed.autoPause) {
            std::string alert;
            if (race.environment() && (race.environment()->rain>.03)!=raining) alert=raining?"Rain has stopped":"Rain beginning";
            if (priorInvalid!=mistakes()) alert="Lap invalidated";
            if (auto* live=race.live()) {
                for (auto it=live->events.rbegin();it!=live->events.rend() && it->tick>previousTick;++it) {
                    using Kind=LiveEvent::Kind;
                    if (it->kind==Kind::warning || it->kind==Kind::impact || it->kind==Kind::puncture ||
                        it->kind==Kind::retired || it->kind==Kind::flag || it->kind==Kind::penalty) {
                        alert=it->text;break;
                    }
                }
            }
            if (!alert.empty()) {notify(alert);paused=true;held.fill(false);accumulator=0;return;}
        }
        if (w.report().run==Run::race && !w.pits().delegate) for (int i=0;i<2;++i) {
            const auto& visit=w.pits().visits[i];
            if ((visit && visit->jam.pending) || w.pits().mismatch[i]>=0) {
                accumulator=0;seat=i;
                if (visit && visit->jam.pending && feed.area.w>0 && !recording->view.overview) {
                    recording->view.focus=i;
                    paused=true;held.fill(false);
                } else if (!driverLive(*this,'8')) {openWall("wall");seat=i;}
                commitEvent(false);return;
            }
        }
    }
    if (main) {
        keepRunningCarInView(*this,w);
        feed.commentary.update(w,dt,!muted && w.teamRadio() && raceAudio.radio().active());
    }
    if (recording->inputs().size()-lastCheckpoint>=120*(w.spec().ironman ? 10:60)) commitEvent(false);
}
void Front::weekend() {
    const auto& w=recording->weekend();auto& s=w.spec();
    bool gp=s.kind==career::SessionKind::Championship;
    b.header("RACE WEEKEND",s.year,upper(s.grid[0].teamName));
    b.title(50,103,upper(readable(s.track)),38,ink,662);
    b.label(1223,117,std::to_string(s.laps)+" LAPS   /   "+upper(s.weather)+"   /   "+fixed(w.venue().course.physics->circuit->length/1000,3)+" KM",12,teal,Face::mono,517,Align::right,1);
    b.panel({50,165,662,510});
    b.rect({50,165,662,45},teal);
    b.label(68,182,"RUN PLAN",12,card,Face::mono,390,Align::left,1);
    b.label(692,182,w.qualified()?"GRID CONFIRMED":"GARAGE OPEN",11,card,Face::mono,359,Align::right);
    driverWeekendLinks(*this);
    auto run=[this](std::string id,int code,Box area,Run stage,bool enabled) {
        bool active=plan.run==stage;
        std::string label=stage==Run::race?"RACE   R":stage==Run::qualifying?"QUALIFY   Q":"PRACTICE   P";
        button({id,label,code,!enabled ? Style::inactive:active?Style::selected:Style::soft},area,[this,stage]{
            recording->selectRun(plan,timedRain,stage,timedRain);
        });
    };
    run("practice",'P',{70,235,201,44},Run::practice,gp && !w.qualified());
    run("qualify",'Q',{280,235,201,44},Run::qualifying,gp && !w.qualified());
    run("race",'R',{490,235,201,44},Run::race,w.qualified() || !s.qualifyingRequired);
    b.label(70,308,"DRIVING SEAT",11,dim,Face::mono,330,Align::left,1);
    bool human=plan.run!=Run::qualifying && gp;
    select("watch-race",{70,338,201,40},"WATCH   0",'0',!plan.seat || !human,[this]{plan.seat.reset();});
    for (int i=0;i<2;++i) button({"seat"+std::to_string(i),digits(i+7)+"  "+upper(s.grid[i].name),'7'+i,
        !human ? Style::inactive:plan.seat==i ? Style::selected:Style::soft},{280.f+210*i,338,201,40},[this,i]{plan.seat=i;});
    b.label(70,407,"CONDITIONS",11,dim,Face::mono,238,Align::left,1);
    if (plan.run!=Run::race) {
        auto weather=[this](bool wet){recording->selectRun(plan,timedRain,plan.run,wet);timedRain=wet;};
        select("clear",{70,433,115,41},"DRY",0,!timedRain,[weather]{weather(false);});
        select("rain",{193,433,115,41},"RAIN",0,timedRain,[weather]{weather(true);});
        if (plan.run==Run::practice) {
            constexpr int distances[]={1,3,5,10};
            for (int i=0;i<4;++i) {
                int laps=distances[i];
                select("practice"+std::to_string(laps),Box{342,433,349,41}.column(i,4),std::to_string(laps)+(laps>1?" LAPS":" LAP"),0,
                    plan.laps==laps,[this,laps]{plan.laps=laps;});
            }
        } else b.label(352,448,"OUT LAP  /  THREE FLYING LAPS",11,ink,Face::mono,333);
    } else {
        b.label(70,448,upper(s.weather),13,teal,Face::mono,93);
        if (gp) {
            select("fault-trial",{175,433,151,41},"FAULT TRIAL",0,w.faultTrial(),[this] {
                recording->act(journal::Command::faultTrial,0,!recording->weekend().faultTrial());
                commitEvent(false);
            });
        }
        select("safety",{337,433,354,41},plan.safetyCar?"SAFETY CAR ON":"SAFETY CAR OFF",0,plan.safetyCar,[this]{plan.safetyCar=!plan.safetyCar;});
    }
    b.label(70,500,"START TIME",11,dim,Face::mono,271,Align::left,1);
    arrows("hour",{70,526,272,40},plan.hour<0?"Automatic":digits(plan.hour)+":00",[this]{plan.hour=plan.hour<0 ? 23:plan.hour-1;},
        [this]{plan.hour=plan.hour>=23 ? -1:plan.hour+1;});
    select("auto-pits",{354,526,337,40},plan.strategy.delegate?"STRATEGIST   /   AUTO":"STRATEGIST   /   MANUAL",0,
        plan.strategy.delegate,[this]{plan.strategy.delegate=!plan.strategy.delegate;});
    button({"run-setup","RUN SETUP    U",'U',Style::soft},{70,586,201,39});
    button({"run-tyres","TYRES    T",'T',Style::soft},{280,586,201,39});
    button({"race-plan","STRATEGY   B",'B',Style::soft},{490,586,201,39});
    button({"starts","RACE START    F5",VK_F5,Style::soft},{70,634,201,34},
        [this]{backPage="weekend";go("starts");});
    teamReportLink(*this,TeamReport::combustion,{280,634,201,34});
    teamReportLink(*this,TeamReport::ignition,{490,634,201,34});
    b.panel({731,165,496,447});
    b.lattice({731,165,496,224});
    trackPlan(b,*w.venue().course.physics->circuit,{746,175,464,204},false);
    b.rect({752,391,452,1},line);
    for (int i=0;i<6;++i) {
        int j=w.qualified()?w.report().grid[i]:i;
        float y=409.f+i*34;
        b.rect({750,y-8,453,32},i%2 ? paper:card);
        b.label(763,y,digits(j+7),13,teal);b.label(806,y,s.grid[j].name,13,ink,Face::bold,194);
        if (w.qualified()) b.label(1192,y,clockText(w.report().timing[j].best.value_or(0)),12,teal,Face::mono,173,Align::right);
        else b.label(1192,y,upper(s.grid[j].teamName),10,dim,Face::mono,174,Align::right);
    }
    weekendEngineering(*this,false);
    equipmentGarageKeys(*this);
    button({"suspend",w.started()?"ESC   SUSPEND":"ESC   BACK",VK_ESCAPE,Style::soft},{50,688,180,43},[this]{suspend();});
    button({"delegate-event","DELEGATE WEEKEND   D",'D',Style::soft},{246,688,266,43},[this]{delegateRun(true);});
    primary("start",{809,680,418,55},plan.run==Run::race?"TO THE GRID":plan.run==Run::practice?"START PRACTICE":"START QUALIFYING",
        [this]{launchSession();});
}
} // namespace df::ui
