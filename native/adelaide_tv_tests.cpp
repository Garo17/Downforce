#include "window.hpp"

#include "adelaide_tv.hpp"
#include "board.hpp"
#include "capture.hpp"
#include "grid_networks.hpp"
#include "live.hpp"
#include "render.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <iostream>
#include <numeric>
#include <thread>

namespace {
using namespace df;
using namespace df::tv;
using namespace std::chrono_literals;
using std::filesystem::path;

void check(bool ok,const char* detail)
{
    if (!ok) throw std::runtime_error(detail);
}

int finishers(const Race& race)
{
    return int(std::ranges::count_if(race.cars,[](const Car& car){return car.finished && !car.retired;}));
}

void script(const std::vector<Node>& route,const DriverModel& model,RaceSettings settings)
{
    Race race(route,26,3,model,settings);
    Programme tv(false);
    check(tv.update(Channel::pit,race,1,0.) && tv.frame().number==8 && tv.frame().shot==0,"Opening pit interview.");
    check(tv.frame().caption.line=="How are the tyres?","Opening reporter caption.");
    check(tv.update(Channel::pit,race,1,4.22) && tv.frame().shot==1 &&
          tv.frame().caption.speaker==Speaker::engineer,"Engineer takes the interview.");
    tv.cut();check(tv.frame().shot==2,"Cut uses the current camera.");
    tv.cut();check(tv.frame().shot==0,"Repeated cut wraps.");
    tv.update(Channel::pit,race,1,7.03);check(tv.frame().shot==0,"Four-second hold.");
    tv.update(Channel::pit,race,1,8.22);check(tv.frame().shot==2,"Automatic cut resumes at four seconds.");

    auto& field=race.cars;
    const auto leader=std::ranges::min_element(field,{},&Car::position);
    const auto front=std::size_t(leader-field.begin());
    const int first=field[front].number;
    tv.update(Channel::booth,race,0,0.);
    check(tv.frame().leaders[0].number==first && tv.frame().caption.speaker==Speaker::max,"Booth follows running order.");
    const auto before=tv.frame().caption.line;
    field[front].retired=true;
    race.live()->director.phase=Flag::doubleYellow;
    tv.update(Channel::booth,race,0,1.);
    check(tv.frame().caption.line==before && tv.frame().leaders[0].number!=first && tv.frame().status==Status::yellow,
          "Leader and flag change without rewriting the line being read.");
    tv.update(Channel::booth,race,0,4.1);
    check(tv.frame().caption.speaker==Speaker::eva && tv.frame().caption.line=="The drivers have to leave room.",
          "Yellow flag is handled by the next commentator.");
    race.live()->director.phase=Flag::restart;
    tv.update(Channel::booth,race,0,8.1);
    check(tv.frame().status==Status::red && tv.frame().caption.line=="Red flag. The race is stopped.","Red flag announcement.");
    race.live()->director.phase=Flag::in;
    tv.update(Channel::booth,race,0,12.1);
    check(tv.frame().status==Status::safety && tv.frame().caption.line=="Hold position. No room for a move.",
          "Safety car announcement.");
    tv.update(Channel::control,race,0,0.);
    check(tv.frame().leaders[0].number!=first && tv.frame().source==0,"First CRT excludes the retirement.");
    tv.update(Channel::control,race,0,4.1);
    check(tv.frame().source==1 && tv.frame().caption.line=="Camera two on. Sound is good.","CRT source and scripted tally.");
    check(!tv.update(Channel::press,race,0,0.),"Press rejects an empty classification.");

    field[front].finished=true;
    const auto guest=(front+8)%field.size();
    field[guest].finished=true;
    tv.reset();
    check(tv.update(Channel::press,race,0,0.) && tv.frame().count==1 && tv.frame().leaders[0].number==field[guest].number,
          "Retired and unclassified entries cannot appear at the press conference.");
    tv.cut();tv.cut();
    check(tv.frame().shot==4,"Press cuts skip vacant seats.");
    tv.update(Channel::press,race,0,4.7);
    check(tv.frame().shot==1 && tv.frame().caption.number==field[guest].number,"Winner speaks after the moderator.");
    check(!tv.update(Channel::press,race,0,6.) && race.ticks()==0,"One finished driver gets exactly six seconds.");
}

void voice(const Race& race)
{
    Programme tv;
    const auto take=[&](double at) {
        tv.update(Channel::booth,race,0,at);
        const auto end=std::chrono::steady_clock::now()+6s;
        for (;!tv.speech() && std::chrono::steady_clock::now()<end;) {
            std::this_thread::sleep_for(20ms);
            tv.update(Channel::booth,race,0,at);
        }
        auto pcm=tv.speech();
        check(pcm && pcm->samples.size()>24000 && pcm->samples.size()<4*48000,"SAPI produces complete 48 kHz dialogue.");
        float peak=0;
        for (const auto sample:pcm->samples) peak=std::max(peak,std::abs(sample));
        check(peak>.18f && peak<1.f,"Dialogue is audible and unclipped.");
        std::cout<<tv.frame().caption.name<<" synthesized "<<pcm->samples.size()<<" samples, peak "<<peak<<'\n';
        return pcm;
    };
    const auto opening=take(0.);
    const auto analyst=take(4.);
    check(analyst!=opening && analyst->samples!=opening->samples,"Distinct programme exchanges.");
    tv.reset();
    const auto replay=take(0.);
    check(replay!=opening && replay->samples==opening->samples,"Replaying a line has a new playback identity.");
}

void capture(const path& package,const path& images)
{
    desktop::Window window(GetModuleHandleW(nullptr),true);
    Renderer view(package/"Adelaide.dfpack");
    const auto model=drivers::loadModel(package/"Adelaide.dfai",package/"data");
    RaceSettings settings;
    settings.seed=1989;
    settings.variationSeed=1989;
    settings.recoverStalled=false;
    settings.live=std::make_shared<LiveSettings>();
    script(view.route(),model,settings);
    if (images.empty()) {
        std::cout<<"GP1 TV live standings, flags, camera cuts and interview state passed.\n";
        return;
    }
    Race race(view.route(),26,3,model,settings);
    voice(race);
    ui::Board b;
    Stage stage;
    Programme tv(false);
    const auto shot=[&](Channel channel,double at,std::string name,bool before,bool muted=false) {
        if (tv.frame().channel!=channel || tv.frame().time>at) tv.reset();
        for (double time=tv.frame().time;time<at;time+=1./60)
            check(tv.update(channel,race,0,time),"Programme stays open until the capture.");
        check(tv.update(channel,race,0,at),"Requested programme frame.");
        if (before) {
            View camera;
            camera.phase=channel==Channel::press?Phase::flag:Phase::running;
            camera.lens=Lens::cockpit;
            camera.automatic=true;
            view.draw({race.cars,race.elapsed,&race},camera,desktop::width,desktop::height);
            desktop::capturePng(images/(name+"-before.png"),desktop::width,desktop::height);
        }
        stage.draw(tv.frame(),b,desktop::width,desktop::height,muted);
        desktop::capturePng(images/(name+"-after.png"),desktop::width,desktop::height);
        const auto& sample=tv.frame();
        std::cout<<name<<" at tick "<<race.ticks()<<", camera "<<sample.shot<<", "<<sample.caption.name
                 <<", leader #"<<sample.leaders[0].number<<std::endl;
    };
    const auto wait=[&](double seconds) {
        const auto ticks=unsigned(std::round(seconds/tickSeconds));
        for (unsigned i=0;i<ticks;++i) race.step({},true);
    };
    wait(6.35);
    shot(Channel::pit,1.35,"01-pit-lane",true);
    wait(2.87);
    shot(Channel::pit,4.22,"02-engineer",true);
    wait(3.31);
    shot(Channel::pit,7.53,"03-camera-crew",false);
    wait(1.57);
    shot(Channel::booth,1.57,"04-commentary",true);
    wait(3.49);
    shot(Channel::booth,5.06,"05-eva-kent",false,true);
    wait(1.21);
    shot(Channel::control,1.21,"06-tv-control",true);
    wait(4.36);
    shot(Channel::control,5.57,"07-producer",false);
    wait(4.05);
    shot(Channel::control,9.62,"08-vision-mixer",false);

    const auto top=std::chrono::steady_clock::now();
    unsigned rendered=0;
    while (rendered<90) {
        tv.update(Channel::control,race,0,10.+rendered/60.);
        stage.draw(tv.frame(),b,desktop::width,desktop::height,false);
        glFinish();
        ++rendered;
    }
    const auto span=std::chrono::duration<double>(std::chrono::steady_clock::now()-top).count();
    std::cout<<rendered/span<<" TV frames per second, control view at 1280 x 768, VSync disabled, GL finished.\n";

    while (finishers(race)<3 && race.elapsed<1200.) race.step({},true);
    check(finishers(race)>=3,"Three actual drivers completed an Adelaide race.");
    const auto ticks=race.ticks();
    shot(Channel::press,.88,"09-press-conference",true);
    shot(Channel::press,3.29,"10-winner",false);
    shot(Channel::press,9.51,"11-second",false);
    shot(Channel::press,15.74,"12-third",false);
    for (const auto& car:tv.frame().leaders) std::cout<<"P"<<car.position<<" #"<<car.number<<" finished at "<<car.finishTime<<" s.\n";
    check(!tv.update(Channel::press,race,0,18.) && race.ticks()==ticks,"End of press countdown leaves the race frozen.");
    tv.reset();
    check(tv.update(Channel::press,race,0,0.) && tv.frame().count==3 && race.ticks()==ticks,"Press replay preserves classification.");
    gl::check("GP1 TV render");
}
}

int wmain(int argc,wchar_t** argv) try
{
    if (argc!=2 && argc!=3) throw std::invalid_argument("Usage: adelaide-tv-tests <assets folder> [capture folder]");
    capture(argv[1],argc==3?path(argv[2]):path{});
    return 0;
}
catch (const std::exception& e)
{
    std::cerr<<e.what()<<'\n';
    return 1;
}
