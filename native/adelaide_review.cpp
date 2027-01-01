#include "window.hpp"
#include "ui_review.hpp"
#include "adelaide_game.hpp"
#include "front.hpp"
#include "capture.hpp"
#include <cmath>
#include <fstream>
#include <set>

namespace df::desktop {
void reviewAdelaide(Window& window,Renderer& renderer,const std::filesystem::path& root,
                    const std::filesystem::path& out,DriverModel model,bool capture)
{
    auto check=[](bool b,const char* message){if (!b) throw std::runtime_error(message);};
    std::ofstream log(out/"adelaide.log");
    auto game=std::make_unique<Game>(renderer.route(),model);
    auto& g=*game;
    ui::Front front(root,out/"profile",model,true,true);
    front.state<Renderer*>("renderer")=&renderer;
    auto tick=[&](int n){while (n-->0) g.update(tickSeconds);};
    auto manifest=Json::array();
    auto shot=[&](std::string name,std::string label) {
        auto tickBefore=g.race.ticks();
        if (capture) {
            View original=g.view;
            original.lens=Lens::cockpit;original.gridTime=-1;original.startDelay=false;
            original.helmet=false;original.pedals=0;original.hud=true;
            renderer.draw(g.frame(),original,width,height);
            gl::check("Reference race frame");
            capturePng(out/("before-"+name+".png"),width,height);
            window.flip();
        }
        g.draw(front,renderer,width,height);
        gl::check("Adelaide exhibition frame");
        check(g.race.ticks()==tickBefore,"Renderer advanced the race.");
        const auto subject=g.feed==Feed::incident?g.incident:g.view.focus;
        log<<name<<"   /   #"<<g.race.cars.at(subject).number<<"   /   "<<tickBefore<<" ticks";
        if (!g.media() && !g.classic && !g.overview) {
            log<<"   /   "<<renderer.cameraTitle();
            if (g.feed!=Feed::race) {
                check(!renderer.cameraTitle().empty(),"Cutaway missing its camera.");
                check(g.listening && *g.listening==renderer.microphone(),"Unmatched broadcast microphone.");
            }
        }
        log<<"\n"<<std::flush;
        if (capture) {
            capturePng(out/("after-"+name+".png"),width,height);
            manifest.push_back(Json::array({label,"before-"+name+".png","after-"+name+".png","Sprint cockpit at the same tick",
                "Car "+std::to_string(g.race.cars.at(subject).number)+" at "+ui::fixed(g.race.elapsed,3)+
                " seconds of race time. The camera and presentation change while the field remains at the same physics tick."}));
        }
        window.flip();
    };
    const auto data=root/"data";
    g.start(Showcase::attack,data,1989);tick(1520);
    check(g.race.cars.size()==1 && g.race.cars[0].speed>4,"Single car did not leave the grid.");
    shot("attack","Attack lap");
    g.press('J');shot("driver","Driver close-up");
    g.press('H');tick(306);shot("visor","Helmet and visor");g.press('J');
    g.press('0');shot("pedals","Brake and throttle");g.press('0');shot("boots","Footwell");g.press('0');
    g.press('X');shot("classic","Classic driving view");g.press(VK_TAB);shot("atlas","Circuit overview");
    g.start(Showcase::pair,data,1989);tick(360+100);
    shot("pair","Two-car start");g.press(VK_RIGHT);g.press('V');shot("pass","Trackside, car 09");
    g.start(Showcase::field,data,1989);g.press(VK_F5);g.press(VK_F7);g.press(VK_F4);
    tick(480);shot("crew","Grid walk");
    g.press(VK_SPACE);tick(240+425);check(g.view.startDelay && g.race.ticks()==0,"Missing stalled start.");
    shot("stall","Stalled start");
    g.press(VK_RETURN);tick(298);shot("lights","Start sequence");
    tick(62+300);shot("field","Opening straight");
    g.press(VK_TAB);shot("order","Running order on the map");g.press(VK_TAB);
    g.press('V');shot("track","Trackside broadcast");
    g.press('V');shot("grandstand","Grandstand");
    g.press(VK_F3);shot("aircraft","Alongside the helicopter");
    g.press(VK_F3);shot("air","From the helicopter");
    g.press(VK_ESCAPE);shot("pause","Race controls");g.press(VK_ESCAPE);
    g.press('2');
    g.press(VK_F1);shot("wall","Williams pit wall");
    g.press('T');shot("timing","Pit wall timing");
    g.press(VK_F2);tick(91);shot("call","Pit call");
    tick(348);shot("standby","Wheel crew rehearsal");
    g.press(VK_F1);
    g.press(VK_F10);tick(185);shot("report","Pit lane report");
    g.press(VK_SPACE);shot("report2","Manual TV cut");
    g.press('2');tick(158);shot("booth","Commentary booth");
    g.press('3');tick(149);shot("production","TV control room");
    g.press(VK_F10);
    g.press(VK_F5);shot("control","Race control tower");g.press(VK_F5);
    for (int i=0;i<120*45 && !g.race.cars[1].retired;++i) g.update(tickSeconds);
    check(g.race.cars[1].retired && g.feed==Feed::incident,"Did not cut to #08.");
    tick(258);shot("dispatch","East Terrace response");
    check(renderer.cameraTitle()=="FIRE ENGINE","Missing fire response.");
    if (capture) {
        std::set<std::string> captured;
        auto once=[&](double target,std::string name,std::string label) {
            if (g.race.elapsed>=target && !captured.contains(name)) {
                captured.insert(name);
                shot(name,label);
            }
        };
        for (int n=0;n<120*340 && g.feed==Feed::incident;++n) {
            g.update(tickSeconds);
            if (g.feed!=Feed::incident) break;
            auto& live=*g.race.live();
            if (live.director.car && !captured.contains("safety")) {
                g.press(VK_F5);once(0,"safety","Deployed safety car");
                check(renderer.cameraTitle()=="SAFETY CAR","Wrong control camera.");
                g.press(VK_F6);
                check(g.incident==1,"Wrong incident after safety car.");
            }
            for (const auto& m:live.dispatch.medical) if (m.call.driver==1) {
                once(m.call.started+4.18,"pump","Fire pump");
                once(m.call.started+6.42,"firefighter","Firefighter");
                if (m.call.started+15<=m.call.arrival()) {
                    once(m.call.started+8.3,"pilot","Air rescue pilot");
                    once(m.call.started+10.1,"flightmedic","Flight medic");
                    once(m.call.started+12.72,"liftoff","Rescue helicopter");
                }
                once(m.call.arrival()+1,"fire","On-site fire suppression");
                once(m.arrival()-2.3,"medical","Medical car");
                once(m.assessment()+1.6,"ambulance","Ambulance response");
                once(m.extract()-2,"assessment","Medical assessment");
                once(m.extract()+2.08,"team","Rescue team");
                once(m.lift()+1.02,"lift","Driver extraction");
                once(m.lift()+5.07,"transfer","Stretcher transfer");
                once(m.depart()+1.1,"depart","Ambulance departure");
            }
            for (const auto& r:live.dispatch.recoveries) if (r.call.driver==1) {
                if (r.medical && !r.push) {
                    once(r.started+8.37,"hospital","Medical centre");
                    once(r.started+11.21,"handover","Medical handover");
                    once(r.depart-2.5,"winch","Winch operator");
                    once(r.depart-.57,"truckdriver","Recovery cab");
                    once(r.depart+1.52,"recovery","Heavy recovery");
                }
                once(r.lift()+4.51,"crane","Crane lift");
            }
        }
        check(captured.contains("lift") && captured.contains("safety") && captured.contains("crane"),
              "Incomplete medical and recovery sequence.");
        g.press('2');
        for (int i=0;i<120*900 && g.view.phase!=Phase::flag;++i) g.update(tickSeconds);
        check(g.view.phase==Phase::flag,"Medical race not classified.");
        shot("flag","Three-lap result");
        g.press(VK_F10);tick(157);shot("press","Post-race press conference");
        tick(365);shot("interview","Podium interview");g.press(VK_ESCAPE);
        // Use the live specialist until it elects to remove the film on a
        // straight. Only the reference copy drops the accumulated dirt.
        g.start(Showcase::attack,data,1989);
        if (!g.view.helmet) g.press('H');
        auto compare=[&](std::string id,std::string label,Lens lens) {
            const auto now=g.race.ticks();
            const auto frame=g.frame();
            auto clean=frame.cars;
            clean[0].driverMotion.visor={};
            clean[0].driverMotion.grime={};
            View close=g.view;
            close.lens=lens;close.hud=false;close.pedals=0;
            renderer.draw({clean,frame.elapsed,frame.simulation},close,width,height);
            capturePng(out/("before-"+id+".png"),width,height);
            window.flip();
            renderer.draw(frame,close,width,height);
            capturePng(out/("after-"+id+".png"),width,height);
            window.flip();
            check(g.race.ticks()==now,"Film review advanced a race");
            const auto& v=frame.cars[0].driverMotion.visor;
            log<<id<<"   /   #7   /   "<<now<<" ticks   /   layer "<<v.layer<<" phase "<<v.phase
               <<" dirt "<<v.dirt<<" rubber "<<v.rubber<<"\n"<<std::flush;
            manifest.push_back(Json::array({label,"before-"+id+".png","after-"+id+".png",
                "Clean film and body at the same tick","Adelaide attack lap at "+ui::fixed(frame.elapsed,3)+
                " s. The specialist responds to the measured visor deposits and waits for a straight."}));
        };
        bool fouled=false,peeling=false,released=false;
        for (int n=0;n<120*350 && !released;++n) {
            g.update(tickSeconds);
            const auto& v=g.race.cars[0].driverMotion.visor;
            if (!fouled && v.dirt+v.rubber>1.46 && v.phase==0) {
                compare("dust","Dust and rubber in the driver's view",Lens::cockpit);
                compare("deposits","Road spray on the body and wheels",Lens::portrait);
                fouled=true;
            }
            if (fouled && !peeling && v.phase>.48 && v.phase<.55) {
                compare("tearoff","Pulling the visor tab",Lens::portrait);
                compare("pull","Removing a dirty film",Lens::cockpit);
                peeling=true;
            }
            if (peeling && v.phase>.735 && v.phase<.80) {
                compare("strip","Discarded film in the air",Lens::portrait);
                released=true;
            }
        }
        check(released,"Driver did not release a dirty visor film.");
        write_json_atomic(out/"comparison.json",manifest);
    }
    log<<"PASS\n";
}
} // namespace df::desktop
