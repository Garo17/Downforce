#pragma once

#include "adelaide_specialists.hpp"
#include "adelaide_tv.hpp"
#include "audio_scene.hpp"
#include "live.hpp"
#include "render.hpp"

namespace df::ui {struct Front;}

namespace df::desktop {
enum class Showcase { manual, attack, pair, field };
enum class Drill { none, medical, blockage };
enum class Feed { race, wall, control, incident, reporter, booth, production, press };

struct Game {
    const std::vector<Node> nodes;
    const std::shared_ptr<const TrackProbe> venue;
    DriverModel model;
    Race race;
    View view;
    std::array<bool,256> held{};
    Phase resume=Phase::running;
    int countdown=0;
    bool solo=false;
    bool automaticGears=true;
    int shift=0;
    double accumulator=0;
    RaceAudio mixer;
    std::vector<Car> previous, visible;
    Showcase programme=Showcase::manual;
    std::unique_ptr<adelaide::Specialists> special;
    ui::driving::Session map;
    unsigned seed=1989;
    std::filesystem::path data;
    Drill drill=Drill::none;
    Feed feed=Feed::race;
    bool delayed=false,alongside=false,overview=false,classic=false,wallTiming=false;
    bool garage=false,help=false,software=false;
    double ignitionLead=0,feedStart=0,mediaTime=0;
    tv::Programme television;
    tv::Stage studio;
    std::optional<std::array<float,4>> listening;
    int incident=-1;
    std::array<double,26> rehearsal{};
    Lens beforePortrait=Lens::cockpit;
    std::string message;
    double ttl=0;
    static constexpr double ceremony=29.25,stallTime=11.,crank=19.2,recrank=5.;
    Game(std::vector<Node> road,DriverModel drivers,std::shared_ptr<const TrackProbe> track={});
    bool japan() const {return bool(venue);}
    const char* title() const {return japan()?"SUZUKA":"ADELAIDE";}
    RaceSettings options(bool trial) const;
    void grid(bool trial);
    void start(Showcase mode,const std::filesystem::path& folder,unsigned randomSeed=1989);
    void pause();
    void press(unsigned key);
    void update(double seconds);
    Frame frame();
    AudioFrame acousticFrame(double seconds,const std::shared_ptr<const RadioBank>& bank,bool includeFinish=false);
    void sound(Audio& audio,double seconds);
    void draw(ui::Front& front,Renderer& renderer,int width,int height);
    void drawSoftware(ui::Front& front,int width,int height);
    bool spectator() const {return programme!=Showcase::manual;}
    bool field() const {return programme==Showcase::field;}
    bool media() const {return feed>=Feed::reporter;}
    bool walk() const {return view.gridTime>=0;}
    std::vector<int> order(bool includeRetired=false) const;
    int activeIncident(int preferred=-1) const;
    void setFeed(Feed channel);
    void notify(std::string text) {message=std::move(text);ttl=2.5;}
private:
    void resetView();
    void lights();
    void follow(int step);
    void selectView(unsigned key);
    void spectatorKey(unsigned key);
    void fieldKey(unsigned key);
    void afterStep();
    void updateBroadcast(double seconds);
    RaceListener listener() const;
    void startSounds(AudioFrame& frame) const;
};
} // namespace df::desktop
