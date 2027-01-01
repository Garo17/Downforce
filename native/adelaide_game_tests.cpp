#include "window.hpp"
#include "adelaide_game.hpp"
#include "grid_networks.hpp"
#include "grid_walk.hpp"
#include "track_probe.hpp"
#include <iostream>

namespace {
using namespace df;
using namespace df::desktop;
using Drill=df::desktop::Drill;
using std::filesystem::path;
void check(bool b,const char* why) {if (!b) throw std::runtime_error(why);}
void ticks(Game& game,int count)
{
    while (count-->0) game.update(tickSeconds);
}
void presentation(Game& game,const path& data)
{
    static_assert(Game::ceremony==adelaide::gridDuration && Game::stallTime==adelaide::delayDuration);
    game.start(Showcase::field,data,1989);
    check(game.race.cars.size()==26 && game.race.cars[0].position==14 && game.walk(),"Opening grid order.");
    auto off=game.acousticFrame(.02,{});
    check(off.count==26 && !off.paused && !off.motors[0].rpm,"Early grid ignition.");
    game.press(VK_F4);game.press(VK_F7);game.press(VK_F9);
    check(game.drill==Drill::blockage && game.delayed,"Drill selection.");
    game.press(VK_F9);game.press(VK_F5);
    check(game.drill==Drill::none && game.race.live()->settings.safetyCar,"Toggle drill and safety car.");
    ticks(game,2400);
    auto crank=game.acousticFrame(.016,{});
    check(crank.ambience.starter>.1 && crank.motors[0].rpm>0 && crank.motors[0].rpm<400,"Starter sound.");
    auto t=game.view.gridTime;
    game.press(VK_ESCAPE);ticks(game,240);
    check(game.view.phase==Phase::paused && game.view.gridTime==t,"Grid walk pause.");
    game.press(VK_ESCAPE);ticks(game,1110);
    check(!game.walk() && game.countdown==360 && game.race.ticks()==0,"Parade cut lost race ticks.");
    ticks(game,240);
    check(game.walk() && game.view.startDelay && game.countdown==360,"Delayed start before green.");
    ticks(game,400);
    const auto stall=game.acousticFrame(.02,{});
    check(stall.motors[0].rpm==0 && stall.motors[1].rpm>0,"Stall switched off the entire field.");
    ticks(game,280);
    check(game.acousticFrame(.02,{}).ambience.starter>.1,"No second ignition.");
    ticks(game,640+360);
    check(game.race.ticks()==0 && !game.walk() && game.view.phase==Phase::running,"Start consumed race time.");
    ticks(game,1);check(game.race.ticks()==1 && game.race.decisions()==26,"First green tick.");
    game.press('V');check(game.view.lens==Lens::trackside,"Trackside.");
    game.press('V');check(game.view.lens==Lens::broadcast,"Grandstand.");
    game.press('J');game.press('H');game.press('0');
    check(game.view.lens==Lens::portrait && game.view.helmet && game.view.pedals==1,"Driver close-up.");
    game.press('J');game.press(VK_F3);check(game.alongside,"Helicopter camera.");
    game.press(VK_F3);check(!game.alongside && game.view.lens==Lens::helicopter,"Helicopter feed.");
    game.press(VK_F1);game.press('T');check(game.wallTiming,"Wall timing monitor.");
    game.press(VK_F2);const double called=game.rehearsal[0];ticks(game,3);game.press(VK_F2);
    check(called>0 && game.rehearsal[0]==called && !game.wallTiming,"Duplicate pit demonstration.");
    int was=game.race.cars[game.view.focus].position;
    game.press(VK_RIGHT);
    check(game.race.cars[game.view.focus].position==was+1 && game.feed==Feed::wall,"Next running driver.");
    game.press(VK_LEFT);game.press(VK_F10);game.press('2');
    const int before=game.television.frame().shot;
    game.press(VK_SPACE);ticks(game,466);
    check(game.feed==Feed::booth && game.television.frame().shot==(before+1)%3,"TV camera hold.");
    game.press('3');check(game.feed==Feed::production,"Production room.");
    game.press(VK_F5);check(game.feed==Feed::control,"Control feed.");
    game.press(VK_F5);game.press('R');
    check(game.walk() && game.view.helmet && game.drill==Drill::none && !game.delayed &&
          game.rehearsal[0]<0 && game.race.ticks()==0,"Restart retained stale race state.");
    game.press(VK_SPACE);ticks(game,360);
    check(!game.walk() && game.view.phase==Phase::running && !game.race.ticks(),"Early cut to lights.");
    std::cout<<"Parade, stall and restart, sounds, cameras and 26 decisions at green passed.\n";
}
void exercise(Game& g,const path& data,bool blocked)
{
    g.start(Showcase::field,data,1989);
    g.press(blocked?VK_F9:VK_F7);g.press(VK_F5);g.press(VK_RETURN);
    bool illness=false,dispatched=false,doctor=false,tow=false,released=false,red=false,escort=false;
    bool checked=false,flagged=false;
    int maxTicks=120*1200;
    for (int n=0;n<maxTicks && g.view.phase!=Phase::flag;++n) {
        g.update(tickSeconds);
        auto& live=*g.race.live();
        const auto phase=live.director.phase;
        if (g.race.ticks() && g.race.ticks()%14400==0) {
            std::cout<<g.race.elapsed<<" s, "<<flagNames[int(phase)]<<", running";
            for (const auto& car:g.race.cars) if (!car.finished && !car.retired)
                std::cout<<" #"<<car.number<<" L"<<car.lap<<" at "<<int(car.trackDistance)<<" m / "<<int(car.speed);
            std::cout<<std::endl;
        }
        if (phase==Flag::red) red=true;
        if (live.director.escort()) escort=true;
        if ((red || escort) && (phase==Flag::racing || phase==Flag::green)) released=true;
        if (g.drill==Drill::none && !checked) {
            checked=true;
            illness=g.race.cars[1].retired && live.entries[1].reason=="Engine failure" && live.entries[1].crash;
            check(illness && g.feed==Feed::incident && g.incident==1,"#08 incident not staged.");
        }
        for (const auto& [post,call]:live.dispatch.calls) dispatched|=call.driver==1 && call.fire;
        for (const auto& job:live.dispatch.medical) doctor|=job.call.driver==1;
        for (const auto& job:live.dispatch.recoveries) tow|=job.call.driver==1;
        if (doctor && !flagged && !blocked) {
            g.press(VK_F6);check(g.feed==Feed::race,"Leave incident camera.");
            g.press(VK_F6);check(g.feed==Feed::incident,"Find ongoing incident.");
            g.press(VK_F6);
            g.held[VK_SHIFT]=true;g.press('B');g.held[VK_SHIFT]=false;
            check(live.director.stewards[0].blackFlag>0,"Black flag request was ignored.");
            flagged=true;
        }
    }
    std::cout<<(blocked?"Blockage":"Medical")<<" at "<<g.race.ticks()<<" ticks. Dispatch "<<dispatched
             <<", medical "<<doctor<<", tow "<<tow<<", safety "<<escort<<", red "<<red<<", released "<<released
             <<", #07 "<<g.race.live()->entries[0].reason<<", #08 "<<g.race.live()->entries[1].reason<<std::endl;
    check(illness && dispatched && doctor && tow,"Incomplete response.");
    check((blocked?red:escort) && released,"No restriction or restart.");
    check(blocked || (flagged && g.race.live()->entries[0].reason=="Disqualified"),"Black flag classification.");
    check(g.view.phase==Phase::flag && !g.order().empty(),"Exhibition could not finish.");
    auto classification=g.order(true);
    g.press(VK_F10);ticks(g,960);
    check(g.feed==Feed::press && g.order(true)==classification,"Press interview changed results.");
    check(g.television.frame().japan==g.japan(),"Press room used the wrong venue.");
    g.press(VK_ESCAPE);check(g.view.phase==Phase::flag && !g.garage,"Press interview exit.");
}
void specialists(Game& g,const path& data)
{
    g.start(Showcase::attack,data,1989);ticks(g,120);
    check(g.race.ticks()==120 && g.race.cars.size()==1 && !g.race.live(),"Attack start.");
    g.press('R');ticks(g,120);const double x=g.race.cars[0].x;
    g.press('R');for (int n=0;n<60;++n) g.update(1./60);
    check(x==g.race.cars[0].x && g.race.ticks()==120,"Frame-dependent specialist inputs.");
    g.start(Showcase::pair,data,1989);ticks(g,360+120);
    check(g.race.ticks()==120 && g.race.cars.size()==2 && g.race.cars[1].number==9,"Paired restart.");
    g.grid(false);g.press(VK_SPACE);g.held['W']=true;
    double peak=0;
    unsigned touched=0,walls=0;
    for (int i=0;i<720;++i) {
        g.update(tickSeconds);
        peak=std::max(peak,double(g.race.cars.front().speed));
        touched+=g.race.cars.front().touching;
        walls+=g.race.cars.front().wallContact;
    }
    std::cout<<"Manual grid launch, peak "<<peak<<" m/s, final "<<g.race.cars.front().speed
             <<" m/s, ticks "<<g.race.ticks()<<", throttle "<<g.race.cars.front().gas
             <<", contact ticks "<<touched<<", wall "<<walls<<", gear "<<g.race.cars.front().gear<<std::endl;
    check(peak>10 && g.race.ticks()==360 && !g.spectator() && !g.view.automatic,"Manual launch regression.");
}
}

int wmain(int argc,wchar_t** argv) try {
    if (argc!=2) throw std::invalid_argument("Expected a Windows asset directory.");
    auto root=path(argv[1]);
    auto model=drivers::loadModel(root/"Adelaide.dfai",root/"data");
    auto road=model->adelaide->circuit->nodes();
    auto game=std::make_unique<Game>(road,model);
    presentation(*game,root/"data");
    specialists(*game,root/"data");
    exercise(*game,root/"data",false);
    exercise(*game,root/"data",true);
    std::cout<<"Adelaide exhibition controls and live drills passed.\n";
    const auto japan=Course::load(root/"circuits"/"Suzuka_1989.json");
    game=std::make_unique<Game>(japan.nodes,model,japan.physics);
    check(game->japan() && game->race.cars[0].position==14 && game->race.vehicle(0).setup.df89,
          "Suzuka did not open the DF-89 sprint.");
    game->press(VK_TAB);
    check(game->solo && game->race.cars.size()==1,"Suzuka sprint to trial switch failed.");
    presentation(*game,root/"data");
    exercise(*game,root/"data",true);
    std::cout<<"Suzuka sprint, exhibition, blockage and restart passed.\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
