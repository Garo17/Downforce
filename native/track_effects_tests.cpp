#include "adelaide_game.hpp"
#include "capture.hpp"
#include "exhibition.hpp"
#include "grid_networks.hpp"
#include "track_probe.hpp"
#include "weather.hpp"
#include "window.hpp"

#include <fstream>
#include <iostream>
#include <numeric>

namespace {
namespace fs=std::filesystem;
using namespace df;
using namespace df::desktop;
constexpr int w=desktop::width,h=desktop::height;

void require(bool ok,const char* message) {
    if (!ok) throw std::runtime_error(message);
}

struct Review {
    Window& window;
    Renderer& renderer;
    const fs::path& out;
    const bool baseline;
    std::ofstream log;
    Json manifest=Json::array();

    void draw(Frame frame,View view) {
        const auto tick=frame.simulation->ticks();
        renderer.draw(frame,view,w,h);
        gl::check("Live track effects frame");
        require(frame.simulation->ticks()==tick,"Rendering changed the race tick.");
    }
    void shot(Frame frame,View view,std::string name,std::string label,std::string note) {
        // Initialising a new lens can upload its first-use models and terrain
        // maps. Compare the settled draw of exactly the same race sample.
        draw(frame,view);
        draw(frame,view);
        const auto prior="before-"+name+".png",later="after-"+name+".png";
        const auto path=out/(baseline?prior:later);
        capturePng(path,w,h);
        if (!baseline) {
            require(fs::is_regular_file(out/prior),"Missing matching before image.");
            manifest.push_back(Json::array({label,prior,later,"Same game camera and physics tick before track effects",note}));
            auto rgb=[] {
                std::vector<unsigned char> pixels(size_t(w)*h*3);
                glReadBuffer(GL_BACK);glReadPixels(0,0,w,h,GL_RGB,GL_UNSIGNED_BYTE,pixels.data());
                return pixels;
            };
            const auto first=rgb();
            draw(frame,view);
            const auto second=rgb();
            if (second!=first) {
                size_t changed=0;
                for (size_t i=0;i<first.size();++i) if (first[i]!=second[i]) ++changed;
                log<<name<<" repeat differed in "<<changed<<" of "<<first.size()<<" channels\n";
                require(changed*10000<=first.size(),"Repeated rendering changed more than the subpixel edge tolerance.");
            }
        }
        log<<name<<" tick="<<frame.simulation->ticks()<<" time="<<frame.elapsed
           <<" lens="<<renderer.cameraTitle()<<'\n'<<std::flush;
        window.flip();
    }
};

void fireDrill(Review& review,const fs::path& root,DriverModel model) {
    Game game(review.renderer.route(),std::move(model));
    game.start(Showcase::field,root/"data",1989);
    game.press(VK_F7);game.press(VK_RETURN);
    require(game.drill==df::desktop::Drill::medical,"The F7 medical drill did not arm.");
    View view;view.lens=Lens::incident;view.focus=1;view.phase=Phase::running;view.hud=false;
    bool flame=false,powder=false,out=false;
    for (int i=0;i<120*150 && !out;++i) {
        game.update(tickSeconds);
        const auto& live=*game.race.live();
        for (const auto& [post,call]:live.dispatch.calls) {
            if (call.driver!=1 || !call.fire) continue;
            const double now=game.race.elapsed;
            const auto [heat,spray]=call.suppression(now);
            if (!flame && now>=call.started+.55 && now<call.started+1 && heat>.8 && spray==0) {
                review.shot(game.frame(),view,"fire","F7 fire before the crew arrives",
                            "The incident camera shows the flames and rising smoke at car 08's engine.");
                flame=true;
            }
            if (!powder && heat>.05 && spray>.9) {
                review.shot(game.frame(),view,"powder","Dry-powder discharge",
                            "The fire response uses the deployed firefighter's nozzle and the engine target.");
                powder=true;
            }
            if (powder && now>call.nozzle()+4.55 && heat==0 && spray==0) {
                review.draw(game.frame(),view);
                out=true;
            }
        }
    }
    require(flame && powder && out,"F7 drill did not complete the test fire and discharge.");
}

void lockup(Review& review,DriverModel model,int count,Sky sky) {
    RaceSettings settings;settings.seed=1989;
    settings.entries.assign(size_t(count),VehicleSetup::adelaide(7));
    settings.entries.front().brakeFactor=2.05;
    settings.grid.resize(size_t(count));
    std::iota(settings.grid.begin(),settings.grid.end(),7);
    settings.live=std::make_shared<LiveSettings>();
    if (sky!=Sky::dry) settings.weather=std::make_shared<WeatherSettings>(WeatherSettings{sky,15,90,3,{}});
    Race race(review.renderer.route(),count,3,model,std::move(settings));
    View view;view.lens=Lens::chase;view.phase=Phase::running;view.hud=false;view.focus=0;view.zoom=1.75f;
    const std::string label=sky==Sky::dry?"dry":"wet";
    constexpr int release=453,endBrake=568;
    double greatest=0,peakSpeed=0,brakingDemand=0;
    for (int n=0;n<endBrake+176;++n) {
        Input player;
        player.gas=n<release ? 1 : 0;
        player.brake=n>=release && n<endBrake ? 1 : 0;
        race.step(player,false);
        peakSpeed=std::max(peakSpeed,race.cars[0].speed);
        if (n<release-8 || n%2) continue;
        double strength=0;
        for (const auto& contact:race.vehicle(0).forces.contacts) {
            strength=std::max(strength,contact.lock);
            brakingDemand=std::max(brakingDemand,-contact.longitudinalDemand);
        }
        greatest=std::max(greatest,strength);
        Frame frame{race.cars,race.elapsed,&race};
        review.draw(frame,view);
        if (n==release+31) review.shot(frame,view,label+"-lockup",
            std::to_string(count)+" cars, "+label+" braking",
            "The player applies full brake at the end of the run-up. Existing rain and tyre spray remain active in the wet race.");
        if (n==release+61) {
            auto cockpit=view;cockpit.lens=Lens::cockpit;cockpit.zoom=1;
            review.shot(frame,cockpit,label+"-mirror",std::to_string(count)+" cars, "+label+" mirrors",
                        "The cockpit mirrors use the same race-clock sample as the main camera.");
        }
        if (sky==Sky::dry && n==endBrake+174) {
            auto rear=view;rear.lens=Lens::rear;
            review.shot(frame,rear,"skids","Persistent dry skid marks",
                        "The lock-up smoke has gone. The original road material shades the four individual contact paths.");
        }
    }
    review.log<<label<<" maximum contact lock="<<greatest<<" peak speed="<<peakSpeed
              <<" maximum brake effort relative to grip="<<brakingDemand<<'\n'<<std::flush;
    require(greatest>.01,"The braking control did not produce a measurable lock-up.");
}

void fragmentsAndSparks(Review& review,DriverModel model) {
    RaceSettings settings;settings.seed=1989;settings.live=std::make_shared<LiveSettings>();
    Race race(review.renderer.route(),1,3,model,std::move(settings));
    // Begin the control run on a tyre previously punctured through the
    // standard Health operation. No renderer inputs are overridden.
    race.live()->entries[0].health.flat(race.vehicle(0),2);
    View view;view.lens=Lens::chase;view.phase=Phase::running;view.hud=false;view.zoom=1.45f;
    bool sparking=false;
    for (int n=0;n<120*8;++n) {
        Input player{1,0,n>405 ? 1. : n>290 ? -.02 : 0.};
        race.step(player,false);
        const auto& car=race.cars[0];
        if (!sparking && car.speed>23 && race.vehicle(0).forces.contacts[2].flat) {
            review.shot({race.cars,race.elapsed,&race},view,"sparks","Sparks from a punctured rim",
                        "The left rear tyre was punctured through the same damage operation used in live racing.");
            sparking=true;
        }
        const auto& hazards=race.live()->hazards.objects;
        if (std::ranges::none_of(hazards,[](const Hazard& debris){return !debris.liquid();})) continue;
        for (int i=0;i<14;++i) race.step(player,false);
        Frame frame{race.cars,race.elapsed,&race};
        auto chosen=view;
        float best=-1;
        const auto& circuit=*race.settings().track->circuit;
        for (const auto lens:{Lens::chase,Lens::rear,Lens::trackside,Lens::inspection,Lens::aerial}) {
            auto candidate=view;
            candidate.lens=lens;candidate.zoom=lens==Lens::chase?.80f:.68f;
            candidate.orbit=2.1f;candidate.elevation=.43f;
            review.draw(frame,candidate);
            float score=0;
            for (const auto& hazard:hazards) {
                if (hazard.liquid()) continue;
                const auto pos=hazard.pose(race.elapsed);
                const auto projected=review.renderer.projectWorld(float(pos.point.x),float(pos.point.y),
                    float(circuit.drivingHeight(pos.point.x,pos.point.y,car.z)+pos.height));
                if (projected[0]<.08f || projected[0]>.92f || projected[1]<.08f || projected[1]>.92f || projected[2]<=0) continue;
                if (lens==Lens::inspection && std::abs(projected[0]-.5f)<.24f && std::abs(projected[1]-.52f)<.19f) continue;
                score+=float(hazard.radius)/std::max(2.f,projected[2]);
            }
            if (score>best) {chosen=candidate;best=score;}
        }
        require(best>0,"No race camera can see the released collision hazards.");
        review.shot(frame,chosen,"debris","Live collision debris",
                    "A driven barrier contact spawned real collision hazards. Their flight, position and expiry come from race control.");
        review.log<<"collision hazards="<<hazards.size()<<" lens="<<int(chosen.lens)<<" projection score="<<best<<'\n'<<std::flush;
        require(sparking,"The punctured tyre did not reach the spark threshold.");
        return;
    }
    require(false,"The contact test did not produce live debris.");
}

void pitRelease(Review& review,const fs::path& root,DriverModel model) {
    auto venue=std::make_shared<PreparedTrack>();
    venue->course=Course::load(root/"circuits"/"Adelaide_1995.json",true);
    venue->plan=std::make_shared<drivers::Plan>(venue->course.nodes,venue->course.physics.get());
    venue->nominal=90;
    Weekend weekend(exhibition(*venue->course.physics->circuit,1989,1989,3,"dry","off"),venue,model);
    SessionChoice choice;
    choice.gridSequence=false;
    choice.strategy.plans[0]={{0,TyreCompound::hard,30},{1,TyreCompound::soft,0}};
    choice.strategy.plans[1]=choice.strategy.plans[0];
    choice.strategy.delegate=true;
    weekend.start(choice);
    require(weekend.pits().mapped(),"The pit fixture has no surveyed Adelaide pit lane.");
    auto& race=weekend.race();
    View view;view.lens=Lens::chase;view.phase=Phase::running;view.hud=false;view.zoom=2.2f;
    std::array<int,6> stages{-1,-1,-1,-1,-1,-1};
    for (int i=0;i<120*450 && !weekend.done();++i) {
        weekend.step();
        for (size_t seat=0;seat<race.cars.size();++seat) {
            const auto& visit=weekend.pits().visits[seat];
            if (!visit) continue;
            if (stages[seat]!=int(visit->phase)) {
                stages[seat]=int(visit->phase);
                review.log<<"pit car="<<race.cars[seat].number<<" stage="<<stages[seat]
                          <<" time="<<race.elapsed<<'\n'<<std::flush;
            }
            if (visit->phase!=PitVisit::Phase::leave || !race.visiting(seat) || race.cars[seat].speed<2.9) continue;
            view.focus=int(seat);
            review.shot({race.cars,race.elapsed,&race,&weekend},view,"pit-launch","1989 pit exit",
                        "A planned tyre stop is serviced before the real pit-lane release. Both tyres haze and the pipe trails refract the road.");
            return;
        }
    }
    for (size_t i=0;i<race.cars.size();++i)
        review.log<<"pit car="<<race.cars[i].number<<" progress="<<race.progress(i)<<" speed="<<race.cars[i].speed
                  <<" lap="<<race.cars[i].lap<<" reason="<<race.live()->entries[i].reason<<'\n'<<std::flush;
    require(false,"The planned tyre stop did not reach its guided release.");
}

void writeComparison(const fs::path& out,const Json& manifest) {
    write_json_atomic(out/"comparison.json",manifest);
    const auto html=std::string(R"html(<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DOWNFORCE track effects comparison</title>
<style>
body { background:#16181a; color:#f0f3f5; font:16px system-ui,sans-serif; max-width:1280px; margin:24px auto; padding:0 16px }
h1 { font-size:1.35rem }
select { font:inherit; padding:4px 8px; margin:0 0 10px }
.preview { position:relative; aspect-ratio:5/3 }
.preview img { position:absolute; inset:0; width:100%; height:100%; object-fit:contain }
#line { position:absolute; inset:0 auto 0 50%; border-left:2px solid #fff; pointer-events:none }
.control { display:flex; gap:12px; align-items:center; margin:10px 0 }
input { flex:1; accent-color:#eac24b }
#note { margin:.5em 0; max-width:80ch }
</style>
<h1>DOWNFORCE track effects comparison</h1>
<label for="case">Race view</label>
<select id="case"></select>
<div class="preview">
  <img id="after" alt="Integrated track effects">
  <img id="before" alt="Baseline at the matching race tick">
  <div id="line" aria-hidden="true"></div>
</div>
<div class="control"><span>Before</span><input aria-label="Before and after split" id="split" type="range" value="50"><span>After</span></div>
<p id="note"></p>
<script>
const views=)html")+manifest.dump()+R"html(;
const select=document.querySelector("#case");
const split=document.querySelector("#split");
const before=document.querySelector("#before");
const after=document.querySelector("#after");
const line=document.querySelector("#line");
for (const [title] of views) select.add(new Option(title));
function choose() {
    const [title, prior, later, caption, note]=views[select.selectedIndex];
    before.src=prior;
    before.alt=caption;
    after.src=later;
    after.alt=title+" with track effects";
    document.querySelector("#note").textContent=note;
}
function wipe() {
    const position=100-Number(split.value);
    before.style.clipPath="inset(0 "+(100-position)+"% 0 0)";
    line.style.left=position+"%";
}
select.addEventListener("change",choose);
split.addEventListener("input",wipe);
choose();
wipe();
</script>
</html>)html";
    write_file_atomic(out/"comparison.html",html);
}
} // namespace

int wmain(int argc,wchar_t** argv) {
    try {
        require(argc==4,"Usage: track-effects-tests RELEASE-DIR OUTPUT-DIR before|after");
        const fs::path root=argv[1],out=argv[2];
        const bool before=std::wstring_view(argv[3])==L"before";
        require(before || std::wstring_view(argv[3])==L"after","Expected before or after.");
        std::array<wchar_t,32768> home{};
        const auto count=GetEnvironmentVariableW(L"DOWNFORCE_HOME",home.data(),DWORD(home.size()));
        require(count && count<home.size() && fs::path(home.data()).is_absolute() && fs::is_empty(home.data()),
                "Set DOWNFORCE_HOME to a fresh absolute directory.");
        const auto model=drivers::loadModel(root/"Adelaide.dfai",root/"data");
        Window window(GetModuleHandleW(nullptr),true);
        Renderer renderer(root/"Adelaide.dfpack");
        Review review{window,renderer,out,before,std::ofstream(out/(before?"before.log":"after.log"))};
        require(bool(review.log),"Cannot open the WGL test log.");
        review.log<<glGetString(GL_RENDERER)<<" / "<<glGetString(GL_VERSION)<<'\n'<<std::flush;
        fireDrill(review,root,model);
        lockup(review,model,26,Sky::dry);
        lockup(review,model,6,Sky::rain);
        fragmentsAndSparks(review,model);
        pitRelease(review,root,model);
        if (!before) writeComparison(out,review.manifest);
        review.log<<"PASS\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr<<e.what()<<'\n';
        if (argc>2) std::ofstream(fs::path(argv[2])/"error.txt")<<e.what()<<'\n';
        return 1;
    }
}
