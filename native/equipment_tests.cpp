#include "window.hpp"
#include "capture.hpp"
#include "broadcast.hpp"
#ifndef DF_EQUIPMENT_BASELINE
#include "equipment.hpp"
#endif
#include "front.hpp"
#include "render.hpp"
#include <algorithm>
#include <iostream>

namespace {
using namespace df;
using journal::Command;
namespace fs=std::filesystem;

void require(bool valid,std::string_view message) {
    if (!valid) throw std::runtime_error(std::string(message));
}

struct Desk {
    ui::Front& app;
    desktop::Window& window;
    fs::path output;

    void draw(std::string_view filename={}) {
        app.render(desktop::width,desktop::height);
        gl::check("Garage equipment frame");
        require(app.error.empty(),app.error);
        if (!filename.empty()) desktop::capturePng(output/(std::string(filename)+".png"),desktop::width,desktop::height);
        window.flip();
    }
    void key(int key,std::string_view page,int selection=0) {
        app.key(key);
        app.held[key]=false;
        draw();
        require(app.page==page && app.selection==selection,"Equipment shortcut opened a different report.");
    }
    void click(std::string_view id) {
        const auto link=std::ranges::find(app.b.links,id,&ui::Link::id);
        require(link!=app.b.links.end(),"Missing control "+std::string(id));
        const auto& box=link->bounds;
        require(app.b.action({box.cx(),box.cy()})==id,"Overlapping control "+std::string(id));
        app.click(desktop::width,desktop::height,int(box.cx()),int(box.cy()));
        draw();
    }
};

SessionChoice practice() {
    SessionChoice plan;
    plan.run=Run::practice;
    plan.laps=1;
    return plan;
}

#ifdef DF_EQUIPMENT_BASELINE
void run(Desk& desk,const career::SessionSpec&,Venue,DriverModel,const fs::path& job) {
    auto& f=desk.app;
    desk.draw("01-before-weekend");
    desk.key(VK_F1,"weekend");
    desk.key('U',"run-setup");
    desk.draw("02-before-run-setup");
    for (const auto key:{VK_F1,VK_F6,VK_F7,VK_F10,VK_F11}) desk.key(key,"run-setup");
    auto& rec=*f.recording;
    rec.start(practice());
    for (int step=0;step<1300;++step) rec.step();
    rec.act(Command::practiceEnd);
    rec.start(practice());
    for (int step=0;step<180;++step) rec.step();
    write_json_atomic(job/"pre-equipment-journal.json",rec.snapshot());
    std::cout<<"Captured the old weekend and run sheet and saved a journal across two practice outings.\n";
}
#else
void validateImport(const career::SessionSpec& spec,Venue venue,DriverModel model) {
    auto entry=spec;
    const auto worn=Json::parse(R"({
        "fuel_setup":[[2,2,0.48,0.23],[1,1,0.12,0.36]],
        "electrical_setup":[[2,0,0.62,0.31,0.44,0.15,0.06],[0,1,0.82,0.11,0.14,0.05,0.16]],
        "hydraulic_setup":[[2,0.15,0.3,0.2,0.14,0.4,0.11,0.8,0.3,0.12],[0,0.94,0.03,0.02,0.04,0.1,0.9,0.8,0.02,0.03]],
        "steering_setup":[[0,2,0.38,0.17,-0.28],[2,1,0.27,0.13,0.14]],
        "oil_setup":[{"grade":2,"capacity":12,"pump":2,"scavenge":2},{"grade":0,"capacity":8,"pump":0,"scavenge":0}],
        "cooling_setup":[{"radiator":2,"opening":95,"oil":2},{"radiator":0,"opening":45,"oil":0}]
    })");
    equipment::restore(entry,worn);
    auto invalid=worn;
    invalid["cooling_setup"].at(0)["opening"]=97;
    bool rejected=false;
    try {equipment::restore(entry,invalid);} catch (const std::exception&) {rejected=true;}
    require(rejected && entry.setup["cooling_setup"]==worn["cooling_setup"],"Invalid equipment changed the desk.");
    auto early=spec;
    early.rules=career::periodRules(1967);
    rejected=false;
    try {equipment::restore(early,worn);} catch (const std::exception&) {rejected=true;}
    require(rejected && early.setup==spec.setup,"A manual chassis accepted assisted circuits.");
    journal::Recording imported(entry,venue,model);
    imported.start(practice());
    const auto& vehicle=imported.weekend().race().vehicle(0);
    const auto& power=vehicle.engine.state;
    require(power.delivery.backup && power.delivery.reserveWear==.23 && power.delivery.wear==.48 && power.delivery.running,
            "Fuel pump condition or selector was lost at fitment.");
    require(power.electrical.health==.62 && power.electrical.wear==.31 && power.electrical.charge==1. &&
            power.electrical.belt==.44,"Battery wear or fresh charge was lost at fitment.");
    require(power.hydraulics.fluid==.15 && power.hydraulics.wear==.2 && power.hydraulics.brakeFluid[0]==.11 &&
            power.hydraulics.brakeFactor[0]<.5 && power.hydraulics.pressure<100.,"Worn hydraulics lacked pressure or brake consequences.");
    require(vehicle.rack.bent==-.28 && vehicle.rack.servo==.17 && vehicle.rack.index==0 && vehicle.rack.mode==2,
            "Rack condition or selection was lost at fitment.");
    require(power.oil.litres==12. && vehicle.engine.coolingDrag()>.02,"Oil or cooling selection had no physical effect.");
}

void run(Desk& desk,const career::SessionSpec& spec,Venue venue,DriverModel model,const fs::path& job) {
    auto& f=desk.app;
    desk.key(VK_F1,"run-setup",1);
    desk.draw("01-after-weekend-fuel-shortcut");
    desk.key(VK_ESCAPE,"weekend");
    desk.key('U',"run-setup");
    desk.draw("02-after-run-setup");
    desk.click("garage-equipment");
    desk.click("equipment-tank-0-2");
    desk.click("equipment-pump-0-1");
    desk.click("equipment-tank-1-1");
    desk.click("equipment-pump-1-2");
    desk.draw("03-after-fuel");
    desk.key(VK_F6,"run-setup",2);
    desk.click("equipment-radiator-0-2");
    desk.click("equipment-opening-0+");
    desk.click("equipment-cooler-1-2");
    desk.draw("04-after-cooling");
    desk.key(VK_F7,"run-setup",3);
    desk.click("equipment-oil-grade-0-0");
    desk.click("equipment-oil-capacity-0-");
    desk.click("equipment-oil-capacity-1+");
    desk.click("equipment-feed-1-2");
    desk.click("equipment-scavenge-1-2");
    desk.draw("05-after-oil");
    desk.key(VK_F10,"run-setup",4);
    desk.click("equipment-battery-0-2");
    desk.click("equipment-battery-1-0");
    desk.click("equipment-electrical-1-1");
    desk.draw("06-after-electrical");
    desk.key(VK_F11,"run-setup",5);
    desk.click("equipment-hydraulic-1-2");
    desk.draw("07-after-hydraulics");
    desk.key(VK_ESCAPE,"run-setup");
    auto& rec=*f.recording;
    const auto& w=rec.weekend();
    rec.act(Command::steering,0,Json::array({0,2}));
    rec.act(Command::steering,1,Json::array({2,1}));
    rec.start(practice());
    const auto& first=w.race().vehicle(0);
    const auto& second=w.race().vehicle(1);
    require(first.engine.setup().tank==2 && first.engine.setup().pumpMode==1 && second.engine.state.delivery.backup,
            "Garage fuel settings did not reach their cars.");
    require(first.engine.setup().cooling.radiator==2 && first.engine.setup().cooling.opening==80 &&
            second.engine.setup().cooling.oil==2 && first.engine.coolingDrag()>second.engine.coolingDrag(),
            "Radiator, duct and oil cooler were not fitted.");
    require(first.engine.setup().oil.grade==0 && first.engine.state.oil.litres==9 && second.engine.state.oil.litres==11 &&
            second.engine.setup().oil.scavenge==2 && second.engine.state.oil.pressure>first.engine.state.oil.pressure,
            "Dry-sump settings missed oil pressure or starting fill.");
    require(first.engine.setup().batterySize==2 && second.engine.setup().batterySize==0 &&
            second.engine.setup().electricalMode==1 && second.engine.setup().hydraulicMode==2 && first.rack.index==0 &&
            second.rack.index==2 && first.rack.mode==2,"Battery, charging, hydraulic or rack settings were swapped.");
    for (int step=0;step<1800;++step) rec.step();
    rec.act(Command::practiceEnd);
    const auto used=equipment::captureChassis(w.race());
    require(used["fuel_setup"].at(0).at(2).as_number()>0 && used["electrical_setup"].at(0).at(2).as_number()<1 &&
            used["hydraulic_setup"].at(0).at(5).as_number()>0 && used["steering_setup"].at(0).at(2).as_number()>0,
            "Practice did not exercise all chassis systems.");
    for (const auto key:equipment::chassisKeys) require(w.fitted().setup[key]==used[key],"Practice lost equipment wear.");
    desk.key(VK_F10,"run-setup",4);
    desk.draw("08-after-practice-health");
    rec.start(practice());
    require(equipment::captureChassis(w.race())==used && w.race().vehicle(0).engine.state.electrical.charge==1.,
            "The second outing lost wear or retained a discharged battery.");
    for (int step=0;step<180;++step) rec.step();
    const auto snapshot=rec.snapshot();
    auto replay=journal::Recording::restore(spec,venue,model,snapshot);
    require(replay.snapshot()==snapshot,"A new journal did not replay exact garage equipment.");
    const auto baseline=job/"pre-equipment-journal.json";
    auto old=fs::exists(baseline)?read_json(baseline):Json{};
    if (old.is_null()) {
        journal::Recording preEquipment(spec,venue,model,{},false);
        preEquipment.start(practice());
        for (int step=0;step<1300;++step) preEquipment.step();
        preEquipment.act(Command::practiceEnd);
        preEquipment.start(practice());
        for (int step=0;step<180;++step) preEquipment.step();
        old=preEquipment.snapshot();
    }
    auto older=journal::Recording::restore(spec,venue,model,old);
    require(!older.snapshot().contains("equipment_version") && older.snapshot()["state"]==old["state"],
            "The pre-equipment journal no longer replays across practice runs.");
    rec.act(Command::practiceEnd);
    SessionChoice qualifying;
    qualifying.run=Run::qualifying;
    rec.start(qualifying);
    rec.drive();
    require(w.qualified(),"The equipment test did not reach a classified qualifying session.");
    bool locked=false;
    try {rec.act(Command::equipment,0,Json::array({int(equipment::Setting::tank),0}));}
    catch (const std::exception&) {locked=true;}
    require(locked && w.fitted().setup["fuel_setup"].at(0).at(0).get<int>()==2,"A tank changed after qualifying.");
    rec.act(Command::equipment,0,Json::array({int(equipment::Setting::pumpMode),2}));
    rec.start(SessionChoice{});
    require(w.race().vehicle(0).engine.state.delivery.backup && w.race().vehicle(0).engine.setup().tank==2 &&
            w.race().vehicle(0).engine.setup().cooling.opening==80,"The race missed garage hardware or a grid pump order.");
    validateImport(spec,venue,model);
    std::cout<<"Garage keyboard and mouse controls, individual physics, four carried chassis systems, legacy rows, "
               "and recordings from both sides of the equipment change passed.\n";
}
#endif
} // namespace

int main(int argc,char** argv) try {
    require(argc==3,"equipment-tests <assets> <job>");
    const auto assets=fs::canonical(argv[1]);
    const auto job=fs::canonical(argv[2]);
    wchar_t configured[32768]{};
    const DWORD length=GetEnvironmentVariableW(L"DOWNFORCE_HOME",configured,DWORD(std::size(configured)));
    require(length>0 && length<std::size(configured),"Supply a fresh DOWNFORCE_HOME under the test job.");
    const fs::path data(configured);
    require(data.is_absolute() && data==fs::canonical(data) && data.parent_path()==job && fs::is_empty(data),
            "Use an empty absolute save directory directly under the test job.");
    auto options=career::defaultsFor(career::Mode::Championship);
    options.seed=331; options.laps=5; options.weather="dry";
    auto spec=*career::Career::create(options).nextSession(assets/"circuits",data);
    spec.year=1994;
    spec.rules=career::periodRules(spec.year);
    spec.setup["exhibition"]=true;
    auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    auto window=desktop::Window(GetModuleHandleW(nullptr),true);
    auto renderer=Renderer(assets/"Adelaide.dfpack");
    ui::Front app(assets,data,model,true,true);
    ui::engine(app)=&renderer;
    auto venue=app.ground.survey(spec);
    app.recording=std::make_unique<journal::Recording>(spec,venue,model);
    app.plan=practice();
    app.go("weekend");
    Desk desk{app,window,job/"images"};
    fs::create_directories(desk.output);
    desk.draw();
    run(desk,spec,venue,model,job);
    return 0;
} catch (const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
