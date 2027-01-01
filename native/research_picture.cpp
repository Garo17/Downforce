#include "window.hpp"
#include "research_film.hpp"
#include "board.hpp"
#include "capture.hpp"
#include "render.hpp"

#include <algorithm>
#include <cmath>
#include <format>
#include <iostream>
#include <set>

namespace df::film {
namespace {
using namespace ui;
constexpr std::array<const char*,13> teams{
    "WILLIAMS FW13","FERRARI 640","BENETTON B189","LOTUS 101","BRABHAM BT58","ONYX ORE-1",
    "ARROWS A11","MARCH CG891","MINARDI M189","LIGIER JS33","DALLARA BMS189","LARROUSSE LOLA LC89","MCLAREN MP4/5"};
constexpr Colour base=0x101e26, frost=0xe3ebe9, mint=0x73e6c2, yellow=0xffc34b, hot=0xff8065;
constexpr const char* pitStages[]{"ON TRACK","BOX CALL","PIT ENTRY","QUEUED","SERVICE","AWAIT RELEASE","PIT EXIT","ABORTED"};

View camera(const Shot& shot)
{
    View v;
    v.hud=false;v.automatic=true;v.phase=Phase::running;
    v.focus=shot.number-7;v.laps=research::raceRules.laps;
    if (shot.mode=="grid") v.lens=Lens::helicopter;
    else if (shot.mode=="air") v.lens=Lens::aerial;
    else if (shot.mode=="onboard") v.lens=Lens::cockpit;
    else if (shot.mode=="side") v.lens=Lens::trackside;
    else if (shot.mode=="reverse") v.lens=Lens::rear;
    else if (shot.mode=="pitfront") {
        v.lens=Lens::inspection;v.orbit=.64f;v.elevation=.46f;v.zoom=.63f;
    } else v.lens=Lens::chase;
    return v;
}

void overlay(Board& b,const Simulation& session,const Timeline& film,const Shot& shot)
{
    const auto& race=session.race();
    const auto index=shot.number-7;
    const auto& car=race.cars.at(index);
    const auto& trace=session.trace(index);
    const auto& pit=session.pit(index);
    const auto& record=film.source.grid.lineage;
    auto model=upper(record.at("models").at(index).as_string().substr(0,8));
    auto generation=record.at("model_generations").at(index).get<int>();
    b.begin(width,height,false);
    b.rect({0,25,333,66},base,.94f);
    b.rect({0,25,64,66},mint);
    b.title(32,32,digits(car.number),40,base,56,Align::centre);
    b.label(79,36,teams[index/2],17,white,Face::bold,242);
    b.label(80,64,std::format("MODEL  {}   /   G{}",model,generation),12,mint,Face::mono,238);
    b.rect({882,25,398,66},base,.94f);
    b.rect({882,25,6,66},yellow);
    b.label(903,36,"ADELAIDE   1989",14,yellow,Face::bold,164,Align::left,1);
    b.label(1262,36,std::format("P{:02}    LAP {} / {}",car.position,std::clamp(car.lap,1,research::raceRules.laps),research::raceRules.laps),15,white,Face::bold,158,Align::right);
    b.label(903,65,std::format("G{}  /  {}  /  {}",film.source.grid.generation(),film.source.arm,
        film.exact?"REPLAY":"RE-SIMULATED"),11,frost,Face::mono,205);
    b.label(1262,61,clockText(race.elapsed),16,frost,Face::mono,123,Align::right);

    constexpr float y=687;
    b.rect({0,y,429,58},base,.93f);
    b.rect({0,y,5,58},mint);
    b.label(18,y+10,"AI REQUEST",11,frost,Face::mono,88,Align::left,1);
    b.label(18,y+31,std::format("T{:06}",trace.sourceTick),13,mint,Face::mono,102);
    auto command=[&](float x,std::string_view key,double value,Colour colour,bool signedValue=false) {
        double f=std::clamp(value,signedValue?-1.:0.,1.);
        b.label(x,y+11,key,11,frost,Face::mono,54);
        b.label(x+87,y+10,std::format("{:.0f}",f*100),12,colour,Face::mono,35,Align::right);
        b.rect({x,y+34,88,6},0x485861);
        if (signedValue) {
            b.rect({x+44,y+31,1,12},white);
            b.rect({x+44+float(std::min(0.,f)*44),y+34,float(std::abs(f)*44),6},colour);
        } else b.rect({x,y+34,float(f*88),6},colour);
    };
    command(123,"GAS %",trace.request.gas,mint);
    command(224,"BRAKE %",trace.request.brake,hot);
    command(325,"STEER",trace.request.steer,yellow,true);
    b.rect({916,y,364,58},base,.93f);
    b.rect({1275,y,5,58},yellow);
    b.label(931,y+10,std::format("{:03} KM/H",int(std::round(std::abs(car.speed)*3.6))),16,white,Face::bold,92);
    b.label(1030,y+10,std::format("{} RPM",int(std::round(car.rpm))),15,frost,Face::bold,114);
    b.label(1258,y+10,"GEAR  "+std::to_string(car.gear),15,yellow,Face::mono,83,Align::right);
    const bool service=pit.phase==research::PitPhase::service;
    auto phase=std::string(pitStages[unsigned(pit.phase)]);
    if (service) phase+=std::format("  {:.1f} S",pit.timer);
    b.label(931,y+35,phase,12,service?yellow:mint,Face::mono,166);
    b.label(1258,y+35,std::format("WEAR {:02.0f}%   STOPS {}",pit.wear*100,pit.stops),12,frost,Face::mono,164,Align::right);
    b.end();
    gl::check("Five-lap telemetry");
}

void proofFrame(const Options& opt,Renderer& renderer,Board& b,const Timeline& film,const Shot& shot,
                const Simulation& session)
{
    const auto& race=session.race();
    auto view=camera(shot);
    view.hud=true;
    renderer.draw({race.cars,race.elapsed,&race},view,width,height);
    desktop::capturePng(opt.images/(shot.mode+"-before.png"),width,height);
    view.hud=false;
    renderer.draw({race.cars,race.elapsed,&race,nullptr,nullptr,&session},view,width,height);
    overlay(b,session,film,shot);
    desktop::capturePng(opt.images/(shot.mode+"-after.png"),width,height);
}
} // namespace

void render(const Options& settings,const Timeline& film,const DriverModel& street)
{
    desktop::Window window(GetModuleHandleW(nullptr),true);
    SetWindowLongPtrW(window.handle,GWL_STYLE,WS_POPUP);
    require(SetWindowPos(window.handle,nullptr,0,0,width,height,SWP_NOACTIVATE|SWP_FRAMECHANGED|SWP_NOZORDER)!=0,
            "Cannot size the recording surface.");
    RECT area{};
    require(GetClientRect(window.handle,&area) && area.right==width && area.bottom==height,
            "The OpenGL back buffer must hold exactly 2560 by 1440 pixels.");
    Renderer renderer(settings.assets/"Adelaide.dfpack");
    Board b;
    auto session=std::make_unique<Simulation>(film.source.grid.model,film.source.schedule,street,film.physics);
    const auto& race=session->race();
    const bool proof=settings.mode==Mode::proof;
    std::set<std::string> shown;
    Json samples=Json::array();
    std::vector<unsigned char> pixels(std::size_t(width)*height*4);
    std::unique_ptr<Encoder> encoder;
    if (!proof) encoder=std::make_unique<Encoder>(settings,film.frames());
    for (const auto& shot:film.shots) {
        auto view=camera(shot);
        for (int i=shot.start;i<shot.end;++i) {
            if (i && i%1800==0) std::cout<<"Frame "<<i<<" of "<<film.frames()<<std::endl;
            require(race.ticks()==unsigned(i)*2,"Replay tick drift.");
            if (proof) {
                if (!shown.contains(shot.mode) && i==shot.start+(shot.end-shot.start)*2/5) {
                    proofFrame(settings,renderer,b,film,shot,*session);
                    shown.insert(shot.mode);
                    samples.push_back(Json::object({{"mode",shot.mode},{"frame",i},{"ticks",race.ticks()},
                        {"driver",shot.number},{"source",session->trace(view.focus).sourceTick},
                        {"service",session->pit(view.focus).phase==research::PitPhase::service}}));
                }
            } else {
                renderer.draw({race.cars,race.elapsed,&race,nullptr,nullptr,session.get()},view,width,height);
                overlay(b,*session,film,shot);
                glReadBuffer(GL_BACK);
                glReadPixels(0,0,width,height,0x80E1,GL_UNSIGNED_BYTE,pixels.data()); // GL_BGRA
                gl::check("Read recording");
                encoder->send(pixels);
                if (i==shot.start+(shot.end-shot.start)/2 && shown.insert(shot.mode).second)
                    desktop::capturePng(settings.images/(shot.mode+".png"),width,height);
            }
            for (int step=0;step<2 && !session->done();++step) session->step();
        }
    }
    if (settings.mode!=Mode::preview)
        require(session->done() && score(*session,film,street)==film.timing,"Graphics pass changed the race result.");
    if (proof) {
        require(shown.contains("onboard") && shown.contains("grid"),"Missing cockpit or grid.");
        write_json_atomic(settings.out/"proof.json",samples);
    } else encoder->finish(film);
}
} // namespace df::film
