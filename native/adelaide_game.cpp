#include "adelaide_game.hpp"
#include "window.hpp"
#include "grid_networks.hpp"
#include "track_probe.hpp"
#include "suzuka.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace df::desktop {
RaceSettings Game::options(bool trial) const
{
    if (japan()) return suzuka::field(nodes,venue,trial?1:26);
    RaceSettings s;
    if (!trial && model && model->adelaide) {
        auto live=std::make_shared<LiveSettings>();
        live->marshalRecovery=true;
        s.live=std::move(live);
    }
    return s;
}

Game::Game(std::vector<Node> road,DriverModel drivers,std::shared_ptr<const TrackProbe> track)
    : nodes(std::move(road)),venue(std::move(track)),model(std::move(drivers)),race(nodes,26,3,model,options(false)) {}

void Game::resetView()
{
    const auto old=view;
    view={};
    view.muted=old.muted;
    view.helmet=old.helmet;
    view.pedals=old.pedals;
    view.stats=old.stats;
    view.fps=old.fps;
    shift=countdown=0;
    automaticGears=true;
    accumulator=ignitionLead=ttl=mediaTime=feedStart=0;
    message.clear();
    delayed=alongside=overview=classic=wallTiming=garage=help=false;
    drill=Drill::none;
    feed=Feed::race;
    incident=-1;
    television.reset();
    listening.reset();
    rehearsal.fill(-100.);
    map={};
    held.fill(false);
    previous.clear();
    visible.clear();
    mixer.reset();
}

void Game::grid(bool trial)
{
    programme=Showcase::manual;
    special.reset();
    const auto lens=view.lens;
    resetView();
    if (lens==Lens::cockpit || lens==Lens::aerial) view.lens=lens;
    solo=trial;
    race=Race(nodes,solo?1:26,solo?0:view.laps,model,options(solo));
}

void Game::start(Showcase mode,const std::filesystem::path& folder,unsigned randomSeed)
{
    if (mode==Showcase::manual) {grid(false);return;}
    if (!model || (!japan() && !model->adelaide)) throw std::runtime_error("Cannot load the DF-89 field.");
    std::unique_ptr<adelaide::Specialists> drivers;
    if (!japan() && mode!=Showcase::field)
        drivers=std::make_unique<adelaide::Specialists>(folder,model,randomSeed,mode==Showcase::pair);
    const int count=mode==Showcase::field?26:mode==Showcase::pair?2:1;
    const int laps=mode==Showcase::field?3:mode==Showcase::pair?2:0;
    auto settings=japan()?suzuka::field(nodes,venue,count):options(false);
    settings.seed=randomSeed;
    settings.variationSeed=randomSeed;
    settings.recoverStalled=false;
    race=drivers?drivers->start(model):Race(nodes,count,laps,model,std::move(settings));
    programme=mode;
    seed=randomSeed;
    data=folder;
    special=std::move(drivers);
    resetView();
    solo=mode==Showcase::attack;
    // The presentation session borrows this race. It is destroyed before
    // the race and never transferred to the persistent drive screen.
    map.race=std::shared_ptr<Race>(std::shared_ptr<Race>{},&race);
    view.lens=Lens::cockpit;
    view.laps=laps;
    view.automatic=true;
    if (solo) view.phase=Phase::running;
    else {
        view.phase=Phase::lights;
        countdown=360;
        view.lights=1;
        if (field()) view.gridTime=0;
    }
}

void Game::pause()
{
    shift=0;
    held.fill(false);
    if (view.phase==Phase::running || view.phase==Phase::lights) {
        resume=view.phase;
        view.phase=Phase::paused;
        view.hud=true;
    }
}
void Game::press(unsigned key)
{
    if (software && !spectator()) {
        if (key==VK_TAB && !(japan() && (view.phase==Phase::grid || view.phase==Phase::flag))) {overview=!overview;return;}
        if (key=='C') {view.orbit=view.orbit==0?1.f:0.f;return;}
    }
    if (spectator()) {spectatorKey(key);return;}
    switch (key) {
    case VK_TAB:
        if (view.phase==Phase::grid || view.phase==Phase::flag) grid(!solo);
        break;
    case VK_RETURN:
        if (view.phase==Phase::paused || view.phase==Phase::flag) { grid(solo); break; }
        if (view.phase!=Phase::grid) break;
        [[fallthrough]];
    case VK_SPACE:
        if (view.phase==Phase::grid) {
            view.automatic=key==VK_RETURN;
            view.phase=Phase::lights;
            countdown=360;
            view.lights=1;
        } else if (view.phase==Phase::paused) view.phase=resume;
        else pause();
        break;
    case 'P':
        if (view.phase!=Phase::grid) { view.automatic=!view.automatic; view.focus=0; }
        break;
    case 'G': automaticGears=!automaticGears; shift=0; break;
    case 'E': case 'Q':
        if (!view.automatic && view.phase==Phase::running) {
            automaticGears=false;
            shift=key=='E' ? 1 : -1;
        }
        break;
    case 'C': view.lens=Lens((int(view.lens)+1)%3); break;
    case '1': view.lens=Lens::chase; break;
    case '2': view.lens=Lens::cockpit; break;
    case '3': view.lens=Lens::aerial; break;
    case 'F':
        if (view.automatic) view.focus=(view.focus+1)%int(race.cars.size());
        break;
    case 'R':
        if (view.phase==Phase::running || view.phase==Phase::paused) {
            view.focus=0;
            race.recover();
            previous.clear();
        }
        break;
    case 'M': view.muted=!view.muted; break;
    case '0': view.pedals=(view.pedals+1)%3; break;
    case 'H': if (view.phase==Phase::running) view.hud=!view.hud; break;
    case VK_F3: view.stats=!view.stats; break;
    }
}

std::vector<int> Game::order(bool includeRetired) const
{
    std::vector<int> result;
    for (int i=0;i<int(race.cars.size());++i)
        if (includeRetired || !race.cars[i].retired) result.push_back(i);
    std::ranges::sort(result,[&](int a,int b) {
        const auto& x=race.cars[a];
        const auto& y=race.cars[b];
        if (x.retired!=y.retired) return !x.retired;
        if (x.retired && race.live()) {
            const auto& entries=race.live()->entries;
            if (entries[a].retiredAt!=entries[b].retiredAt) return entries[a].retiredAt>entries[b].retiredAt;
        }
        return x.position!=y.position?x.position<y.position:a<b;
    });
    return result;
}

void Game::lights()
{
    if (!walk()) return;
    ignitionLead=view.startDelay?3.45:std::max(0.,view.gridTime-crank);
    view.gridTime=-1;
    view.startDelay=false;
}

void Game::setFeed(Feed channel)
{
    if (software && channel>=Feed::reporter) {notify("The TV studio needs the 3D renderer.");return;}
    feed=channel;feedStart=race.elapsed;
    mediaTime=0;wallTiming=false;
    listening.reset();
    television.reset();
    if (channel!=Feed::incident) incident=-1;
    if (channel!=Feed::race) {overview=false;classic=false;help=false;}
    if (media()) updateBroadcast(0);
}

void Game::updateBroadcast(double seconds)
{
    if (!media() || view.phase==Phase::paused) return;
    mediaTime+=seconds;
    const auto channel=feed==Feed::press?tv::Channel::press:feed==Feed::production?tv::Channel::control:
                       feed==Feed::booth?tv::Channel::booth:tv::Channel::pit;
    if (!television.update(channel,race,view.focus,mediaTime)) setFeed(Feed::race);
}

void Game::follow(int step)
{
    lights();
    if (feed==Feed::incident || feed==Feed::control) setFeed(Feed::race);
    const auto running=order();
    if (running.empty()) return;
    const auto it=std::ranges::find(running,view.focus);
    int n=int(running.size());
    view.focus=it==running.end()?running[0]:running[(int(it-running.begin())+step+n)%n];
    if (view.focus!=0 && view.lens==Lens::portrait) view.lens=beforePortrait;
    if (feed==Feed::reporter || feed==Feed::wall) setFeed(feed);
}

int Game::activeIncident(int preferred) const
{
    if (!race.live()) return -1;
    const auto& d=race.live()->dispatch;
    int first=-1;
    auto take=[&](const rescue::Call& call) {
        int i=int(call.driver);
        if (first<0 || preferred==i) first=i;
    };
    for (const auto& job:d.medical) if (race.elapsed<job.end()+12) take(job.call);
    for (const auto& [key,call]:d.calls) if (!call.clear(race.elapsed)) take(call);
    for (const auto& job:d.recoveries) if (race.elapsed<job.end()) take(job.call);
    return first;
}

void Game::selectView(unsigned key)
{
    lights();setFeed(Feed::race);
    if (key==VK_TAB) {overview=!overview;return;}
    overview=false;
    if (key=='X') {classic=!classic;return;}
    classic=false;
    if (key=='J') {
        if (view.lens==Lens::portrait) view.lens=beforePortrait;
        else {beforePortrait=view.lens;view.focus=0;view.lens=Lens::portrait;}
        return;
    }
    if (view.lens==Lens::portrait) view.lens=beforePortrait;
    constexpr std::array cycle{Lens::chase,Lens::cockpit,Lens::trackside,Lens::broadcast,Lens::overhead,Lens::helicopter};
    auto p=std::ranges::find(cycle,view.lens);
    alongside=key==VK_F3 && (view.lens!=Lens::helicopter || !alongside);
    if (key=='V') view.lens=cycle[(p-cycle.begin()+1)%cycle.size()];
    if (key=='C') {view.lens=Lens::overhead;view.orbit=view.orbit==0?1.f:0.f;}
    else view.orbit=0;
    if (key==VK_F3) view.lens=Lens::helicopter;
    if (key=='1') view.lens=Lens::chase;
    if (key=='2') view.lens=Lens::cockpit;
    if (key=='3') view.lens=Lens::aerial;
    view.zoom=1;
}

void Game::fieldKey(unsigned key)
{
    auto& live=*race.live();
    const bool waiting=view.phase==Phase::lights;
    if (key=='B' && held[VK_SHIFT]) {
        if (!live.director.blackFlag(race,live,view.focus)) notify("Choose a running car without a black flag");
        else notify("Black flag   /   Report to the pits");
        return;
    }
    if (key==VK_F10) {
        if (media()) setFeed(Feed::race);
        else if (waiting) notify("GP1 TV starts after lights out");
        else if (view.phase==Phase::flag && std::ranges::none_of(race.cars,
                 [](const auto& c){return c.finished && !c.retired;})) notify("No finishers available");
        else setFeed(view.phase==Phase::flag?Feed::press:Feed::reporter);
        return;
    }
    if (key==VK_F4) {
        if (!waiting || view.startDelay) notify("Select a stall before the start");
        else {delayed=!delayed;notify(delayed?"Start delay   /   #07":"Stall drill cancelled");}
    }
    if (key==VK_F7 || key==VK_F9) {
        if (!waiting) {notify("Select a drill before lights out");return;}
        auto next=key==VK_F7?Drill::medical:Drill::blockage;
        drill=drill==next?Drill::none:next;
        notify(drill==Drill::none?"Drill cancelled":drill==Drill::medical?
               "Medical drill on lap one   /   #08":"Red flag drill on lap one   /   #08");
    }
    if (key==VK_F5) {
        if (waiting) {
            live.settings.safetyCar=!live.settings.safetyCar;
            notify(live.settings.safetyCar?"Safety car enabled":"Safety car disabled");
        } else setFeed(feed==Feed::control?Feed::race:Feed::control);
    }
    if (key==VK_F6) {
        if (feed==Feed::incident) setFeed(Feed::race);
        else if ((incident=activeIncident())>=0) setFeed(Feed::incident);
        else notify("No active incident");
    }
    if (key==VK_F1) {
        if (waiting) notify("Pit wall opens after the start");
        else setFeed(feed==Feed::wall?Feed::race:Feed::wall);
    }
    if (feed!=Feed::wall) return;
    if (key=='T') {wallTiming=!wallTiming;feedStart=race.elapsed;}
    if (key==VK_F2) {
        int i=view.focus;
        if (race.cars[i].retired || race.cars[i].finished) notify("Choose a running car");
        else if (race.elapsed-std::max(rehearsal[i],rehearsal[i^1])<9.) notify("Crew already on standby");
        else {rehearsal[i]=feedStart=race.elapsed;wallTiming=false;}
    }
}

void Game::spectatorKey(unsigned key)
{
    if (key=='M') {view.muted=!view.muted;return;}
    if (key==VK_ESCAPE) {
        if (media()) setFeed(Feed::race);
        else if (help) help=false;
        else if (view.phase==Phase::paused) view.phase=resume;
        else if (view.phase==Phase::flag) garage=true;
        else pause();
        return;
    }
    if (key=='R') {start(programme,data,seed);return;}
    if (view.phase==Phase::paused) {
        if (key=='G') garage=true;
        if (key==VK_RETURN || key==VK_SPACE) view.phase=resume;
        return;
    }
    if (media()) {
        if (key==VK_SPACE) {television.cut();return;}
        if (key>='1' && key<='3') {
            if (feed!=Feed::press) setFeed(key=='1'?Feed::reporter:key=='2'?Feed::booth:Feed::production);
            return;
        }
    }
    if (view.phase==Phase::flag) {
        if (key=='G' || key==VK_RETURN) garage=true;
        if (key==VK_F10 && field()) fieldKey(key);
        return;
    }
    if (software && (key==VK_F3 || key=='V' || key=='X' || key=='J' || key=='H' || key=='0')) {
        notify("Software view   /   C  Axis    Tab  Map");
        return;
    }
    switch (key) {
    case VK_RETURN:case VK_SPACE:lights();return;
    case VK_LEFT:case VK_OEM_4:follow(-1);return;
    case VK_RIGHT:case VK_OEM_6:case 'F':follow(1);return;
    case 'V':case 'C':case 'J':case 'X':case VK_TAB:case VK_F3:
    case '1':case '2':case '3':selectView(key);return;
    case 'H':view.helmet=!view.helmet;notify(view.helmet?"SIGMA   /   Helmet on":"SIGMA   /   Helmet off");return;
    case '0':view.pedals=(view.pedals+1)%3;return;
    case VK_OEM_PLUS:case VK_ADD:view.zoom=std::min(3.f,view.zoom*1.12f);return;
    case VK_OEM_MINUS:case VK_SUBTRACT:view.zoom=std::max(.5f,view.zoom/1.12f);return;
    case VK_OEM_2:help=!help;return;
    case VK_F12:view.stats=!view.stats;return;
    case VK_BACK:view.hud=!view.hud;return;
    default:if (field()) fieldKey(key);
    }
}

void Game::afterStep()
{
    auto& live=*race.live();
    if (drill!=Drill::none && (race.cars[1].retired || race.progress(1)>=767.)) {
        if (!race.cars[1].retired) {
            live.strike(race,1,{24,0,HitEnd::rear,1,1,false});
            if (drill==Drill::blockage) live.director.blocked.set(1);
            if (feed!=Feed::wall && !media() && !classic && !overview) {
                incident=1;
                setFeed(Feed::incident);
            }
        }
        drill=Drill::none;
    }
    if (race.cars[view.focus].retired && feed!=Feed::wall) {
        auto active=order();
        if (!active.empty()) {
            view.focus=active.front();
            if (view.lens==Lens::portrait) view.lens=beforePortrait;
        }
    }
    // The incident is registered by Dispatch on its next update. Preserve
    // the selected camera through the hand-off to medical and recovery.
    if (feed==Feed::incident && race.elapsed-feedStart>.5 && activeIncident(incident)!=incident)
        setFeed(Feed::race);
}

void Game::update(double seconds)
{
    if (!std::isfinite(seconds) || seconds<=0) return;
    seconds=std::min(seconds,.2);
    ttl=std::max(0.,ttl-seconds);
    if (view.phase!=Phase::running && view.phase!=Phase::lights) {updateBroadcast(seconds);return;}
    Input input{double(held['W']||held[VK_UP]),double(held['S']||held[VK_DOWN]),
                double(held['D']||held[VK_RIGHT])-double(held['A']||held[VK_LEFT])};
    accumulator+=seconds;
    while (accumulator+1e-12>=tickSeconds) {
        accumulator=std::max(0.,accumulator-tickSeconds);
        if (view.phase==Phase::lights) {
            if (walk()) {
                view.gridTime+=tickSeconds;
                const double duration=view.startDelay?stallTime:ceremony;
                if (view.gridTime+1e-10>=duration) {view.gridTime=duration;lights();}
                continue;
            }
            view.lights=std::min(5,1+(360-countdown)/60);
            if (--countdown<=120 && delayed) {
                delayed=false;
                view.gridTime=0;view.startDelay=true;
                countdown=360;view.lights=1;
            } else if (!countdown) view.phase=Phase::running;
            continue;
        }
        previous=race.cars;
        input.shift=shift;
        input.automatic=automaticGears;
        shift=0;
        if (special) special->step(race);
        else race.step(input,view.automatic);
        // Keep the removed helmet's current film ready for refitting.
        if (!view.helmet && previous.front().number==7)
            race.cars.front().driverMotion.visor=previous.front().driverMotion.visor;
        if (field()) afterStep();
        if (spectator()) ui::driving::trackRubber(map);
        if ((!view.automatic && race.finished()) ||
            std::ranges::all_of(race.cars,[](const Car& c){return c.finished || c.retired;})) {
            if (spectator()) setFeed(Feed::race);
            view.focus=0;view.hud=true;view.phase=Phase::flag;
            break;
        }
    }
    updateBroadcast(seconds);
}

Frame Game::frame()
{
    if (view.phase!=Phase::running || previous.empty()) return {race.cars,race.elapsed,&race};
    // Smooth high-refresh displays without changing the 120 Hz integration
    // or interpolating discrete telemetry such as gear and position.
    double f=std::clamp(accumulator/tickSeconds,0.,1.);
    visible=race.cars;
    auto angle=[&](double from,double to) {
        return from+std::remainder(to-from,2*std::numbers::pi)*f;
    };
    for (size_t i=0; i<visible.size(); ++i) {
        const auto& a=previous[i];
        auto& b=visible[i];
        if (std::hypot(a.x-b.x,a.y-b.y)>1.5) continue; // recovery
        b.x=std::lerp(a.x,b.x,f);
        b.y=std::lerp(a.y,b.y,f);
        b.heading=angle(a.heading,b.heading);
        b.spin=angle(a.spin,b.spin);
        b.steer=std::lerp(a.steer,b.steer,f);
        b.rim=std::lerp(a.rim,b.rim,f);
        b.z=std::lerp(a.z,b.z,f);
        b.pitch=std::lerp(a.pitch,b.pitch,f);
        b.roll=std::lerp(a.roll,b.roll,f);
        for (int j=0;j<4;j++) {
            b.rotation[j]=angle(a.rotation[j],b.rotation[j]);
            b.wheelAngles[j]=std::lerp(a.wheelAngles[j],b.wheelAngles[j],f);
        }
    }
    return {visible,race.elapsed-(1-f)*tickSeconds,&race};
}

RaceListener Game::listener() const
{
    auto index=std::size_t(feed==Feed::incident && incident>=0?incident:view.focus);
    const auto& car=race.cars.at(index);
    const auto lens=walk() || feed!=Feed::race?Lens::trackside:view.lens;
    auto mic=lens==Lens::cockpit?Microphone::cockpit:
             lens==Lens::aerial || lens==Lens::helicopter?Microphone::helicopter:
             lens==Lens::trackside?Microphone::trackside:
             lens==Lens::broadcast || lens==Lens::overhead?Microphone::grandstand:Microphone::chase;
    RaceListener at{car.x,car.y,car.z+.55,car.heading,mic,index};
    if (listening && mic!=Microphone::cockpit && mic!=Microphone::chase) {
        const auto& m=*listening;
        return {m[0],m[1],m[2],m[3],mic,index};
    }
    if (mic==Microphone::trackside && race.settings().track && race.settings().track->circuit) {
        auto& path=race.settings().track->circuit->route;
        if (path.size()>1) {
            int n=int(path.size()),sector=int(car.trackDistance/74.);
            int k=int(std::fmod((sector*74.+61.)*n/race.length(),double(n))+n)%n;
            const auto d=path[(k+1)%n]-path[(k+n-1)%n];
            auto p=path[k]+d.right()*((sector%2?-15.:15.)/std::max(.001,d.length()));
            at.x=p.x;at.y=p.y;at.z=car.z+4.2;
            at.heading=std::atan2(car.y-at.y,car.x-at.x);
        }
    }
    return at;
}

void Game::startSounds(AudioFrame& frame) const
{
    if (frame.paused) return;
    auto& a=frame.ambience;
    const double lead=walk()?view.gridTime-crank:ignitionLead+(360-countdown)*tickSeconds;
    for (size_t n=0;n<frame.count;++n) {
        auto& motor=frame.motors[n];
        const size_t i=motor.identity-1;
        if (i>=race.cars.size() || (view.startDelay && i)) continue;
        const bool off=view.startDelay && view.gridTime<recrank;
        const double age=view.startDelay?(off?view.gridTime:view.gridTime-recrank):lead-.085*double(i%6);
        const auto cue=ui::driving::engineCue(race.vehicle(i).engine.spec.engine,age,off);
        if (!cue) continue;
        motor.rpm=cue->rpm;
        motor.gain*=std::clamp(cue->rpm/500.,0.,1.);
        a.electrics=std::max(a.electrics,cue->electrics);
        a.starter=std::max(a.starter,cue->starter);
        a.firing=std::max(a.firing,cue->firing);
        a.rundown=std::max(a.rundown,cue->rundown);
    }
}

AudioFrame Game::acousticFrame(double seconds,const std::shared_ptr<const RadioBank>& bank,bool includeFinish)
{
    const bool silent=view.muted || (view.phase!=Phase::running && view.phase!=Phase::lights &&
                                    !((includeFinish || feed==Feed::press) && view.phase==Phase::flag));
    auto frame=mixer.sample(race,listener(),silent,nullptr,bank,seconds);
    if (media()) {
        frame.radio.reset();
        frame.broadcast=television.speech();
        frame.speechSample=std::size_t(std::max(0.,television.speechAge())*audioSampleRate);
        frame.trackGain=feed==Feed::press?0.f:.15f;
    }
    if (view.phase==Phase::lights && spectator()) startSounds(frame);
    if (field() && feed==Feed::wall) {
        const double age=race.elapsed-std::max(rehearsal[view.focus],rehearsal[view.focus^1]);
        if (age>=0 && age<9) {
            frame.ambience.service=1;
            if ((age>2.6 && age<2.92) || (age>5.7 && age<6.05)) frame.ambience.wheelGun=1;
        }
    }
    return frame;
}

void Game::sound(Audio& audio,double seconds)
{
    if (mixer.radio().channel()!=audio.preferences().channel) mixer.radio().setChannel(audio.preferences().channel);
    audio.update(acousticFrame(seconds,audio.radioBank()));
}
} // namespace df::desktop
