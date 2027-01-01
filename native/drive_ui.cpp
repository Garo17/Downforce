#include "gl.hpp"
#include "drive_ui.hpp"
#include "drive_ui_internal.hpp"
#include "adelaide_specialists.hpp"
#include "collision.hpp"
#include "live.hpp"
#include "works_ui_internal.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>
#include <random>
#include <utility>

namespace df::ui {
namespace driving {
namespace {
constexpr std::array<double,3> paceScale{.64,.84,1.};
constexpr double startTime=2.45;
constexpr std::array audioTurbos{TurboSpec{.80,.18,141000},TurboSpec{1.6,.42,119000},TurboSpec{2.4,.86,98800}};
constexpr std::string_view livePage="drive-live",setupPage="duel-setup";

bool inDrive(const Front& f) {return f.page==livePage;}
VehicleSetup privateTestCar(Front& f) {
    auto car=worksExhibition(f,0);
    auto& works=works::exhibition(f);
    car.spec.standalone=true;
    car.engine.systems=false;car.engine.fuel=false;
    car.engine.clutch=true;
    car.wheels.suspension.active=car.floor.active || !works::row(works::child(works.setup,"suspension"),0).is_null();
    car.wheels.brakes.mode=BrakeMode::standalone;
    car.wheels.tyres.mode=TyreMode::fixed;
    if (const auto& engine=f.soundLab.fitted()) {
        car.spec.engine=*engine;
        const auto part=f.soundLab.fittedTurbo();
        if (part!=SoundLabTurbo::off) car.spec.turbo=audioTurbos.at(std::size_t(part)-1);
    }
    return car;
}

void start(Front& f,Session& s,Mode mode,Course source) {
    auto cfg=std::make_shared<drivers::PackSettings>();
    bool duel=mode==Mode::duel,hot=mode==Mode::v10;
    cfg->duel=duel;cfg->launch=false;
    if (hot && source.physics->circuit->originalSuzuka())
        cfg->plan=std::make_shared<drivers::Plan>(source.nodes,source.physics.get(),drivers::Plan::Pace{72.,9.2,5.5});
    cfg->assignments.push_back({});
    auto model=f.ground.drivers();
    RaceSettings settings;
    settings.track=source.physics;
    settings.pack=cfg;
    settings.recoverStalled=false;
    settings.seed=f.testing?1989u:std::random_device{}();
    settings.variationSeed=settings.seed;
    auto live=std::make_shared<LiveSettings>();
    live->officials=false;
    live->recovery=live->marshalRecovery=duel && source.physics->circuit->hasResponders();
    live->allowStranded=true;
    settings.live=live;
    if (duel) {
        cfg->plan=s.practice->plan;
        cfg->assignments.push_back({s.practice->scale*paceScale[s.pace]});
    }
    settings.entries.push_back(hot?adelaide::v10CornerCar():privateTestCar(f));
    if (duel) {
        auto rival=VehicleSetup::club();
        rival.spec.engine=engineGeometry(EngineFamily::v8);
        rival.wheels.brakes.mode=BrakeMode::standalone;
        settings.entries.push_back(rival);
    }
    if (!duel) {
        const auto& track=*source.physics->circuit;
        const auto& place=*track.spawn;
        Car at;
        at.x=place.center.x;at.y=place.center.y;at.heading=place.heading;
        at.z=track.drivingHeight(at.x,at.y,0);
        if (!collision::clear(track,at,0))
            throw std::invalid_argument("The car overlaps a barrier. Use Set Start to choose a wider straight.");
    }
    std::optional<HotLap> pilot;
    if (hot && source.physics->circuit->adelaide) {
        auto data=f.root/"data";
        if (!fs::is_regular_file(data/adelaide::cornerPlanName(adelaide::CornerModel::v10))) data=f.root/"downforce"/"data";
        pilot.emplace(adelaide::playableCornerPlan(data,adelaide::CornerModel::v10,model),model,source,settings.seed);
    }
    auto race=std::make_shared<Race>(source.nodes,duel?2:1,duel?distances[s.distance]:0,model,std::move(settings));
    s.race=std::move(race);
    s.map.reset();s.skids.clear();s.hotLap=std::move(pilot);s.mode=mode;
    s.record=hot?std::string{}:driveRecordKey(f);
    s.lens=hot?Lens::cockpit:Lens::chase;
    if (hot) s.classic=false;
    s.zoom=1;s.carUp=true;s.alongside=false;
    reset(f,s);
    if (hot) explain(f,s,upper(course(s).name)+"   /   V10   /   AI DRIVING",3);
    else s.notice.clear();
    f.go(std::string(livePage));
}

void prepareDuel(Front& f,Session& s) {
    f.go(std::string(setupPage));
    if (s.practice && f.recordId==s.courseKey) return;
    s.practice.reset();s.courseKey=f.recordId;
    f.run("Preparing "+f.circuit.name+" rival",[&f,&s](std::stop_token stop)->Action {
        auto prepared=f.ground.train(Course::from(f.circuit),stop);
        if (stop.stop_requested() || !prepared) return {};
        return [&s,prepared=std::move(prepared)]{s.practice=prepared;};
    });
}

void audio(Front& f,Session& s,double dt) {
    if (!f.output) return;
    auto& race=*s.race;
    auto& c=race.cars.front();
    const bool scene=!s.classic && !s.overview;
    const bool airborne=scene && s.lens==Lens::helicopter;
    const bool rail=scene && s.lens==Lens::trackside && s.listening;
    auto microphone=scene && s.lens==Lens::cockpit?Microphone::cockpit:
        airborne?Microphone::helicopter:rail?Microphone::trackside:Microphone::chase;
    RaceListener listener{c.x,c.y,c.z+.55,c.heading,microphone,0};
    if (rail) {
        const auto& ear=*s.listening;
        listener={ear[0],ear[1],ear[2],ear[3],microphone,0};
    }
    if (airborne && engine(f)) if (const auto point=engine(f)->aircraftPosition(race)) {
        listener.x=(*point)[0];listener.y=(*point)[1];listener.z=(*point)[2];
        listener.heading=std::atan2(c.y-listener.y,c.x-listener.x);
    }
    auto sample=f.raceAudio.sample(race,listener,s.paused || s.result,nullptr,f.output->radioBank(),dt);
    if (airborne && !s.alongside) sample.ambience.rotor=0;
    for (std::size_t i=0;i<sample.count;++i) if (auto cue=ignitionCue(s,i)) {
        sample.motors[i].rpm=cue->rpm;
        sample.motors[i].gain*=std::clamp(cue->rpm/500.,0.,1.);
        sample.ambience.starter=std::max(sample.ambience.starter,cue->starter);
        sample.ambience.firing=std::max(sample.ambience.firing,cue->firing);
        sample.ambience.rundown=std::max(sample.ambience.rundown,cue->rundown);
        sample.ambience.electrics=std::max(sample.ambience.electrics,cue->electrics);
    }
    sample.paused|=f.muted;
    f.output->update(std::move(sample));
}

Input driverInput(Front& f,Session& s) {
    auto held=[&](int a,int b){return f.held[a] || f.held[b];};
    return {double(held('W',VK_UP)),double(held('S',VK_DOWN)),double(held('D',VK_RIGHT))-double(held('A',VK_LEFT)),
        std::exchange(s.shift,0),s.automatic};
}

void saveSkids(Session& s) {
    if (s.race->ticks()%4) return;
    const auto& circuit=course(s);
    for (std::size_t i=0;i<s.race->cars.size();++i) {
        const auto& c=s.race->cars[i];
        auto& path=s.wheelPaths[i];
        if (c.finished || c.retired || c.slip<.36 || std::abs(c.speed)<5 || !circuit.racingSurfaceAt(c.x,c.y,c.z)) {
            path.reset();continue;
        }
        const auto axis=CircuitPoint{std::cos(c.heading),std::sin(c.heading)};
        const bool braking=c.brake>.10;
        const auto mid=CircuitPoint{c.x,c.y}+axis*(braking?1.42:-1.03);
        const auto halfTrack=axis.right()*.72;
        std::array ends{mid-halfTrack,mid+halfTrack};
        if (path) for (int j:{0,1}) {
            const auto from=(*path)[j],to=ends[j];
            if ((to-from).length()<2.9 && circuit.racingSurfaceAt(to.x,to.y,c.z))
                s.skids.push_back({from,to,braking?.21f:.29f,float(.40+.40*c.slip)});
        }
        path=ends;
    }
    while (s.skids.size()>6000) s.skids.pop_front();
}

void step(Front& f,Session& s) {
    if (s.countdown>0) {--s.countdown;return;}
    auto& race=*s.race;
    auto& car=race.cars.front();
    const auto oldLap=car.lap;
    const auto oldInvalid=car.invalidLaps;
    const auto rivalFinished=race.cars.back().finished;
    const auto input=s.hotLap?s.hotLap->next(race):driverInput(f,s);
    if (s.mode==Mode::solo && (input.gas>0 || std::abs(car.speed)>.2)) {
        if (s.ignitionOff) s.notice.clear();
        s.ignitionOff=false;s.ignitionAge=startTime;
    }
    s.ignitionAge+=tickSeconds;
    race.step(input,s.watchingV10() && !s.hotLap);
    saveSkids(s);
    if (s.hotLap) s.hotLap->moved(car);
    if (std::abs(car.speed)>.6) s.leftGrid=true;
    if (car.wallContact) s.barrierUntil=race.elapsed+.25;
    if (!race.contactsThisTick().empty() && race.elapsed>s.contactUntil) {
        s.contactUntil=race.elapsed+.35;
        explain(f,s,"WHEEL TO WHEEL CONTACT",.85);
    }
    const auto* timer=race.lapTimer(0);
    if (car.invalidLaps!=oldInvalid) explain(f,s,upper(timer->message),3.2);
    else if (car.lap!=oldLap || (car.finished && !s.result)) {
        if (car.last>0) {
            const bool best=s.watchingV10()?timer->best==timer->last:
                car.best==car.last && f.records.record(s.record,car.last);
            explain(f,s,(best?(s.watchingV10()?"V10 SESSION BEST   ":"PERSONAL BEST   "):"LAP COMPLETE   ")+clockText(car.last),3.2);
        }
    } else if (s.mode==Mode::duel && !car.retired && !rivalFinished && race.cars.back().finished) {
        explain(f,s,"09 FINISHED   /   COMPLETE YOUR RACE",3);
    }
    const auto* live=race.live();
    const bool recovery=live && live->settings.marshalRecovery && !live->entries.front().recovered;
    const auto& rival=race.cars.back();
    s.result=s.mode==Mode::duel && (car.finished || (car.retired && (!recovery || rival.finished || rival.retired)));
}
}

void trackRubber(Session& s) {saveSkids(s);}

void explain(Front& f,Session& s,std::string caption,double duration) {
    s.notice=std::move(caption);s.toastUntil=f.seconds+duration;
}

std::optional<IgnitionCue> ignitionCue(const Session& s,std::size_t seat) {
    if (s.watchingV10() || seat>=s.race->cars.size()) return {};
    const double age=s.mode==Mode::duel?3.-s.countdown*tickSeconds-.085*double(seat):s.ignitionAge;
    if (s.mode==Mode::duel && !s.countdown) return {};
    return engineCue(s.race->vehicle(seat).engine.spec.engine,age,s.ignitionOff);
}

std::optional<IgnitionCue> engineCue(const EngineGeometry& motor,double age,bool off) {
    const int cylinders=motor.cylinders;
    if (off) {
        const double coast=.71+.018*cylinders+.06*(motor.litres-2);
        const double fade=std::max(0.,1-age/coast);
        return IgnitionCue{motor.idleRpm*std::pow(fade,1.65),0,0,fade,.44*std::exp(-age*17)};
    }
    if (age>=startTime) return {};
    if (age<0) return IgnitionCue{};
    const double onset=.91+.017*cylinders+.055*(motor.litres-2);
    const double fire=std::max(0.,age-onset),crank=std::max(0.,age-.36),speed=320-7*cylinders;
    const double turns=2*std::numbers::pi*speed*cylinders/120*crank;
    const double cranking=speed*(1-std::exp(-22*crank))*(1-.14*std::sin(turns))*(1-.085*std::sin(29*crank)-.04*std::sin(15*crank));
    const double flare=motor.idleRpm*(1+.68*std::exp(-3.6*std::max(0.,fire-.31)))+145*std::sin(39*fire)*std::exp(-2.4*fire);
    auto smooth=[](double x){x=std::clamp(x,0.,1.);return x*x*(3-2*x);};
    const double starter=smooth(crank/.08)*(1-smooth(fire/.4));
    const double firing=smooth(fire/.065)*(1-smooth((fire-.15)/.22));
    return IgnitionCue{std::lerp(cranking,flare,smooth(fire/.34)),starter,firing,0,.32+.62*std::exp(-age*14)};
}

void reset(Front& f,Session& s) {
    if (s.race->ticks() || s.race->elapsed>0) s.race->reset();
    if (s.hotLap) s.hotLap->reset(s.race->cars.front());
    if (s.mode==Mode::duel) s.race->cars.back().number=9;
    f.held.fill(false);f.raceAudio.reset();
    s.countdown=s.mode==Mode::duel?360:0;
    s.wheelPaths={};
    s.listening.reset();
    s.accumulator=0;s.shift=0;s.ignitionAge=0;s.leftGrid=false;
    s.ignitionOff=s.result=s.paused=false;
    s.contactUntil=s.barrierUntil=0;
    explain(f,s,"BACK ON THE GRID");
}

void leave(Front& f,Session& s,bool setup) {
    f.silence();f.raceAudio.reset();f.held.fill(false);
    s.race.reset();s.map.reset();s.hotLap.reset();s.overview=false;
    f.go(std::string(setup?setupPage:"garage"));
}

void pause(Front& f,Session& s) {
    f.held.fill(false);s.shift=0;s.accumulator=0;s.paused=!s.paused;
    if (s.paused) f.silence();
}

std::string_view cameraName(Lens lens) {
    switch(lens) {
    case Lens::chase: return "CHASE";
    case Lens::cockpit: return "COCKPIT";
    case Lens::trackside: return "TRACKSIDE";
    case Lens::broadcast: return "GRANDSTAND";
    case Lens::overhead: return "OVERHEAD";
    case Lens::helicopter: return "HELICOPTER";
    default: return "CAMERA";
    }
}
}

std::string driveRecordKey(Front& f) {
    auto key=f.recordId;
    const auto car=driving::privateTestCar(f);
    if (car.spec.turbo) key+="-turbo";
    if (!works::row(works::child(works::exhibition(f).setup,"suspension"),0).is_null()) key+="-suspension";
    const auto& brakes=car.wheels.brakes;
    const auto plain=WheelBrakeSetup{};
    if (brakes.bias!=plain.bias || brakes.pressure!=plain.pressure || brakes.frontDuct!=plain.frontDuct || brakes.rearDuct!=plain.rearDuct)
        key+="-brakes";
    if (car.engine.gearbox && *car.engine.gearbox!=GearSetup::factory(car.spec.gears)) key+="-gears";
    return key;
}

bool driveEnter(Front& f,std::string_view action) {
    using namespace driving;
    if (action=="duel") {prepareDuel(f,session(f));return true;}
    if (action=="duel-grid" && f.page==setupPage) {
        auto& s=session(f);
        if (s.practice) start(f,s,driving::Mode::duel,s.practice->course);
        return true;
    }
    if (action!="drive" && action!="v10") return false;
    const bool hot=action=="v10";
    if (hot && !adelaide::originalAdelaide(f.circuit) && !f.circuit.originalSuzuka())
        throw std::invalid_argument("Select the original clockwise Adelaide circuit or Suzuka 1989 at its original start.");
    start(f,session(f),hot?driving::Mode::v10:driving::Mode::solo,Course::from(f.circuit));
    return true;
}

bool drivePage(Front& f) {
    using namespace driving;
    if (f.page==setupPage) {entryPage(f,session(f));return true;}
    if (inDrive(f) && session(f).race) {runningPage(f,session(f));return true;}
    return false;
}

void driveUpdate(Front& f,double dt) {
    using namespace driving;
    if (!inDrive(f)) return;
    auto& s=session(f);
    if (!s.race) return;
    const auto* live=s.race->live();
    const bool retired=s.race->cars.front().retired;
    if (!s.paused && !s.result && (!retired || (live && live->settings.marshalRecovery))) {
        s.accumulator+=std::clamp(dt,0.,.20);
        while (s.accumulator+1e-12>=tickSeconds && !s.result) {
            s.accumulator-=tickSeconds;
            step(f,s);
        }
    }
    audio(f,s,dt);
}

void driveBlur(Front& f) {
    using namespace driving;
    if (inDrive(f)) {
        auto& s=session(f);
        if (!s.paused && !s.result) pause(f,s);
    }
}

bool driveKey(Front& f,int code) {
    using namespace driving;
    if (!inDrive(f) || !session(f).race) return false;
    auto& s=session(f);
    if (code=='M') {f.toggleMute();return true;}
    if (code=='0' && s.lens==Lens::cockpit && s.race->vehicle(0).engine.spec.year==1989) {
        auto& selected=f.state<int>("pedals");selected=(selected+1)%3;return true;
    }
    if (code=='R') {reset(f,s);return true;}
    if (s.result || s.paused) {
        if (code=='G' || (s.result && code==VK_ESCAPE)) {leave(f,s);return true;}
        if (s.result && code=='H') {leave(f,s,true);return true;}
        if (s.paused && (code==VK_ESCAPE || code=='P' || code==VK_SPACE || code==VK_RETURN)) {
            pause(f,s);return true;
        }
        return false;
    }
    if (code==VK_ESCAPE || code=='P' || code==VK_SPACE) {pause(f,s);return true;}
    if (code==VK_TAB) {s.overview=!s.overview;f.b.focus.clear();return true;}
    if (code=='X' || code=='V' || code==VK_F3 || code=='C') {
        constexpr std::array order{Lens::chase,Lens::cockpit,Lens::trackside,Lens::broadcast,Lens::overhead,Lens::helicopter};
        s.listening.reset();
        s.overview=false;
        if (code=='C') {
            s.carUp=!s.carUp;
            if (!s.classic) s.lens=Lens::overhead;
            s.alongside=false;
            explain(f,s,s.carUp?"CAR UP":"NORTH UP",1.1);
            return true;
        }
        if (f.b.software()) {
            explain(f,s,"SOFTWARE VIEW   /   C  AXIS    TAB  MAP",1.6);
            return true;
        }
        if (code=='X' || (code=='V' && s.classic)) s.classic=!s.classic;
        else if (code==VK_F3) {
            s.alongside=s.lens!=Lens::helicopter || !s.alongside;
            s.classic=false;s.lens=Lens::helicopter;s.carUp=true;
        } else {
            s.alongside=false;s.carUp=true;
            s.lens=order[(std::ranges::find(order,s.lens)-order.begin()+1)%order.size()];
        }
        f.raceAudio.reset();
        explain(f,s,std::string(s.classic?"CLASSIC":cameraName(s.lens)),1);
        return true;
    }
    if (code==VK_OEM_PLUS || code==VK_OEM_MINUS || code==VK_ADD || code==VK_SUBTRACT) {
        const bool increase=code==VK_OEM_PLUS || code==VK_ADD;
        if (s.overview) s.overview=false;
        else s.zoom=std::clamp(s.zoom*(increase?1.23f:1/1.23f),.2f,2.2f);
        return true;
    }
    if (!s.watchingV10() && (code=='Q' || code=='E' || code=='G')) {
        if (!s.countdown) {
            if (code=='G') s.automatic=!s.automatic;
            else {s.automatic=false;s.shift=code=='Q'?-1:1;}
        }
        return true;
    }
    if (code=='I' && s.mode==driving::Mode::solo) {
        const auto& c=s.race->cars.front();
        if (std::abs(c.speed)>.2 || c.gas>0) explain(f,s,"STOP AND RELEASE THE THROTTLE FIRST");
        else {
            s.ignitionOff=!s.ignitionOff;s.ignitionAge=0;
            explain(f,s,s.ignitionOff?"IGNITION OFF":"STARTING ENGINE");
        }
        return true;
    }
    return false;
}

bool driveRender(Front& f,int width,int height) {
    using namespace driving;
    if (!inDrive(f) || !session(f).race) return false;
    auto& s=session(f);
    auto* renderer=engine(f);
    s.listening.reset();
    s.showScene=renderer && !s.overview && !s.classic;
    if (!s.showScene) {
        drawClassic(f,s,width,height);
        return true;
    }
    const auto& race=*s.race;
    const auto screen=Board::viewport(width,height);
    View v;
    v.left=int(screen.x);v.bottom=int(screen.y);
    v.lens=s.lens;v.zoom=s.zoom;v.orbit=s.carUp?0.f:1.f;
    if (race.vehicle(0).engine.spec.year==1989) v.pedals=f.state<int>("pedals");
    v.hud=false;v.laps=race.lapCount();v.automatic=s.watchingV10();
    v.phase=s.countdown>0?Phase::lights:s.paused?Phase::paused:s.result?Phase::flag:Phase::running;
    v.lights=s.countdown?std::clamp((360-s.countdown)/120+1,1,3):0;
    v.wide=s.mode==driving::Mode::duel && race.elapsed<2.;
    f.b.end();
    try {
        renderer->prepareAircraft(race.elapsed-s.countdown*tickSeconds,s.alongside);
        renderer->draw({race.cars,race.elapsed,&race},v,int(screen.w),int(screen.h));
        if (s.lens==Lens::trackside) s.listening=renderer->microphone();
        f.b.begin(width,height,false);
    } catch (const gl::Error&) {throw;}
    catch(const std::exception& e) {
        s.showScene=false;s.classic=true;
        explain(f,s,"CLASSIC VIEW   /   "+std::string(e.what()),4);
        gl::BindFramebuffer(gl::framebuffer,0);glDisable(GL_SCISSOR_TEST);
        f.b.begin(width,height);
        drawClassic(f,s,width,height);
    }
    return true;
}
}
