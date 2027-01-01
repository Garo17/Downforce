#include "axle_gear.hpp"
#include "capture.hpp"
#include "exhibition.hpp"
#include "grid_networks.hpp"
#include "live.hpp"
#include "window.hpp"
#include "world.hpp"

#include <chrono>
#include <fstream>
#include <iostream>
#include <iterator>

namespace {
using namespace df;
using namespace df::graphics;
namespace fs=std::filesystem;
using desktop::Window;
constexpr int width=desktop::width,height=desktop::height;

void require(bool ok,const char* message)
{
    if (!ok) throw std::runtime_error(message);
}

float error(Vec a,Vec b)
{
    const auto d=a-b;
    return std::sqrt(d.dot(d));
}

Vec column(const Matrix& m,const std::array<float,4>& a)
{
    return m.axis(0)*a[0]+m.axis(1)*a[1]+m.axis(2)*a[2]+m.axis(3)*a[3];
}

void geometry(std::ostream& log)
{
    using axle_gear::Service;
    constexpr std::array numbers{9,13,7,15};
    const auto body=Matrix::rotate(-.61f,-.173f,.202f);
    auto axles=coachwork::restAxles();
    for (std::size_t i=0;i<axles.size();++i) {
        const float sign=i%2?1.f:-1.f;
        auto hub=Matrix::rotate(i<2?.31f:0.f,.021f,sign*.124f);
        hub.move(asVec(axles[i].translation)+Vec{.02f,sign*.039f,i<2?-.13f:.04f});
        axles[i]=axle_gear::relative(body,body*hub,.51f*float(i+1),.35f+.15f*float(i));
        require(error(asVec(axles[i].translation),hub.axis(3))<1e-6f,"Hub position changed in body space.");
        for (int k=0;k<3;++k)
            require(error(asVec(axles[i].axes[k]),hub.axis(k))<1e-6f,"Steer/camber changed in body space.");
    }
    const axle_gear::Pose motion(axles);
    float positionError=0,normalError=0,colourError=0;
    std::size_t vertices=0,roots=0,tips=0;
    for (bool exposed:{false,true}) for (int layout=0;layout<4;++layout) {
        coachwork::Spec spec;
        spec.df89=true;spec.number=numbers[layout];
        require(coachwork::df89Layout(spec.number)==layout,"Incorrect constructor suspension layout.");
        const auto reference=coachwork::suspension(spec,axles,exposed);
        const auto meshes=coachwork::df89Bindings(layout,exposed);
        std::size_t offset=0;
        for (std::size_t c=0;c<meshes.size();++c) for (const auto& bind:meshes[c]) {
            const auto& expected=reference.vertices.at(offset++);
            const auto& delta=motion.displacement[c];
            const auto& brake=motion.brakes[c];
            const auto normal=asVec(bind.surface.normal);
            require(bind.corner==float(c),"Vertex uses another corner's pose.");
            positionError=std::max(positionError,error(asVec(expected.position),asVec(bind.surface.position)+column(delta,bind.anchor)));
            normalError=std::max(normalError,error(asVec(expected.normal),normal+transform(delta,normal)*bind.rigid));
            auto rgb=asVec(bind.surface.colour);
            if (bind.surface.shine==8) {
                rgb={brake[0]*rgb.x-brake[1]*rgb.z,rgb.y,brake[1]*rgb.x+brake[0]*rgb.z};
                require(std::abs(expected.shine-8-brake[2])<1e-6f,"Wrong rotor heat.");
            } else rgb=rgb+Vec{.53f,.105f,.014f}*(brake[2]*brake[2]*bind.reflection);
            colourError=std::max(colourError,error(asVec(expected.colour),rgb));
            if (!bind.rigid && std::abs(bind.anchor[3])<1e-6f) {
                ++roots;
                require(error(column(delta,bind.anchor),{})<1e-6f,"An inboard root left the chassis.");
            }
            if (!bind.rigid && std::abs(bind.anchor[3]-1)<1e-6f) {
                ++tips;
                const auto lever=Vec{bind.anchor[0],bind.anchor[1],bind.anchor[2]};
                const auto& axle=axles[c];
                const auto rest=asVec(coachwork::restAxles()[c].translation);
                const auto driven=asVec(axle.axes[0])*lever.x+asVec(axle.axes[1])*lever.y+asVec(axle.axes[2])*lever.z;
                require(error(column(delta,bind.anchor),driven-lever+asVec(axle.translation)-rest)<1e-6f,
                        "A link tip lost the steering knuckle.");
            }
        }
        require(offset==reference.vertices.size(),"Suspension variant omitted vertices.");
        vertices+=offset;
    }
    require(positionError<1e-6f && normalError<1e-6f && colourError<1e-6f && roots>100 && tips>100,
            "Bound suspension deviates from its reference geometry.");
    require(!Service::at(-1).exposed && Service::at(0).load==1 && Service::at(1).load==1 &&
            Service::at(.104).load==0 && Service::at(.75).lift==.055f && Service::at(.92).load>0 &&
            !Service::offHub(.2349) && Service::offHub(.235) && Service::offHub(.7499) && !Service::offHub(.75),
            "Jack load or spindle exposure is out of sequence.");
    log<<"vertices="<<vertices<<" fixed roots="<<roots<<" upright tips="<<tips
       <<" position error="<<positionError<<" normal error="<<normalError<<" rotor/heat error="<<colourError<<'\n';
}

struct Review {
    Window& window;
    Renderer& renderer;
    const fs::path& out;
    bool before;
    std::ostream& log;
    Json manifest=Json::array();

    void draw(Frame frame,const View& view) {
        renderer.draw(frame,view,width,height);
    }
    void shot(Frame frame,const View& view,std::string name,std::string title,std::string note) {
        const auto prior="before-"+name+".png",later="after-"+name+".png";
        const auto tick=frame.simulation->ticks();
        draw(frame,view);draw(frame,view);
        gl::check("Adelaide suspension capture");
        require(tick==frame.simulation->ticks(),"The suspension draw advanced physics.");
        desktop::capturePng(out/(before?prior:later),width,height);
        if (!before) {
            require(fs::is_regular_file(out/prior),"Missing matching baseline image.");
            manifest.push_back(Json::array({title,prior,later,"Existing native renderer at the matching state",note}));
        }
        log<<name<<" tick="<<tick<<" car="<<frame.cars[view.focus].number<<'\n'<<std::flush;
        window.flip();
    }
    void benchmark(Frame frame) {
        View view;view.lens=Lens::cockpit;view.phase=Phase::running;view.hud=true;view.automatic=true;view.muted=true;
        const auto render=[&] { draw(frame,view);window.flip(); };
        for (int i=0;i<64;++i) render();
        GLint samples=0;
        glGetIntegerv(0x80A9,&samples);
        const auto settings=renderer.rasterSettings();
        log<<"26 cars, fixed cockpit with mirrors and HUD, muted, vsync="<<window.swapInterval
           <<", samples="<<samples<<", filter="<<settings[3]<<", "<<width<<"x"<<height<<'\n';
        constexpr int frames=240;
        for (int batch=0;batch<5;++batch) {
            glFinish();
            const auto start=std::chrono::steady_clock::now();
            for (int i=0;i<frames;++i) render();
            glFinish();
            const auto cost=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count()/frames;
            log<<"batch="<<batch<<" ms/frame="<<cost<<" fps="<<1000/cost<<'\n'<<std::flush;
        }
    }
};

void exterior(Review& review,const Course& course,const DriverModel& model)
{
    RaceSettings setup;setup.track=course.physics;setup.live=std::make_shared<LiveSettings>();
    Race field(course.nodes,26,3,model,setup);
    View inspection;inspection.lens=Lens::inspection;inspection.hud=false;inspection.phase=Phase::paused;
    inspection.orbit=-.83f;inspection.elevation=.49f;inspection.zoom=1.11f;
    const auto frame=[&] {return Frame{field.cars,field.elapsed,&field};};
    auto& car=field.cars[0];
    review.shot(frame(),inspection,"grid","DF89 on the starting grid","Sigma #07 on its starting slot. The wishbones meet the loaded hubs at rest.");
    View full=inspection;full.lens=Lens::overhead;full.wide=true;
    review.shot(frame(),full,"field","The 26-car starting grid","All four constructor suspension layouts share the same culling and shadow passes.");
    for (int i=0;i<360;++i) field.step({},true);
    car.steer=.35;car.wheelAngles={.39,.31,.02,-.015};car.roll=.11;car.pitch=-.03;
    auto& contacts=field.vehicle(0).forces.contacts;
    contacts[0].camber=-.12;contacts[1].camber=-.07;
    contacts[0].load=3100;contacts[1].load=1550;
    review.shot(frame(),inspection,"steer","Steering and camber","A staged front-axle load and steering lock shows the wishbones, track rods and uprights.");
    View cockpit=inspection;cockpit.lens=Lens::cockpit;cockpit.hud=true;cockpit.phase=Phase::running;
    review.shot(frame(),cockpit,"cockpit","Front wishbones from the cockpit","The same locked steering state through the normal cockpit and its mirrors.");
    car.brakeGlow={.76,.58,.32,.20};
    review.shot(frame(),cockpit,"heat","Inboard brake rotors","The same cockpit view with staged per-corner brake heat. The disc faces and ducts follow the turned uprights.");
    car.brakeGlow={};
    auto& health=field.live()->entries[0].health;
    health[Work::front]=.42;health.cause[unsigned(Work::front)]="Left front impact";
    health.puncture=0;
    review.shot(frame(),inspection,"flat","Front-left puncture","The left upright and links follow the bent, collapsed front corner.");
    health.puncture=-1;
    WheelLoss loss;loss.corner=0;loss.elapsed=field.elapsed-.28;
    const CircuitPoint axis{std::cos(car.heading),std::sin(car.heading)};
    loss.origin=CircuitPoint{car.x,car.y}+axis*1.45-axis.right()*1.18;
    loss.heading=car.heading;loss.z=car.z;loss.lift=.16;
    loss.velocity=axis*1.8-axis.right()*.42;
    health.lost=loss;
    review.shot(frame(),inspection,"loose","Detached wheel in motion","The wheel moves independently of the suspension at a staged impact state.");
    loss.collected=field.elapsed-.08;
    health.lost=loss;
    review.shot(frame(),inspection,"lost","Front-left wheel removed by impact","A staged recorded wheel loss exposes the hub, brake and spindle after recovery collects the loose wheel.");
    if (!review.before) {
        Fleet fleet;Terrain ground;
        std::array<Matrix,26> bodies;
        health[Work::front]=0;
        fleet.pose(frame(),inspection,ground,bodies,false);
        require(!fleet.packedWheel(0,0) && fleet.packedWheel(0,1),"The missing wheel changed another corner's state.");
        const auto freeHeight=fleet.wheel(0,0).axis(3).z;
        require(fleet.wheel(0,0).m[3][2]==0,"The missing tyre still carries a contact load.");
        health.lost.reset();
        fleet.pose(frame(),inspection,ground,bodies,false);
        require(fleet.packedWheel(0,0) && freeHeight-fleet.wheel(0,0).axis(3).z>.03f,
                "Replacing the wheel did not restore the loaded contact patch.");
    }
    Race grid(course.nodes,26,3,model,setup);
    review.benchmark({grid.cars,grid.elapsed,&grid});
}

void service(Review& review,const Course& course,const DriverModel& model)
{
    auto prepared=std::make_shared<PreparedTrack>();
    prepared->course=course;
    prepared->plan=std::make_shared<drivers::Plan>(course.nodes,course.physics.get());
    prepared->nominal=90;
    Weekend weekend(exhibition(*course.physics->circuit,1989,1989,3,"dry","off"),prepared,model);
    SessionChoice choice;choice.gridSequence=false;
    weekend.start(choice);
    auto& race=weekend.race();
    race.vehicle(0)=Vehicle(VehicleSetup::adelaide(7));
    require(race.vehicle(0).setup.df89,"Service fixture did not fit the DF89.");
    const auto& gate=course.physics->circuit->gates.front();
    const auto pit=gate.center-gate.forward*152+gate.forward.right()*15.5;
    auto& car=race.cars[0];
    car.x=pit.x;car.y=pit.y;
    car.z=course.physics->circuit->drivingHeight(pit.x,pit.y,car.z);
    car.heading=std::atan2(gate.forward.y,gate.forward.x);
    race.elapsed=6;
    View view;view.lens=Lens::inspection;view.orbit=-.87f;view.elevation=.56f;view.zoom=1.06f;view.hud=false;
    const Frame frame{race.cars,race.elapsed,&race,&weekend};
    PitVisit stop;stop.phase=PitVisit::Phase::service;stop.stop.compound=TyreCompound::soft;
    stop.progress=.49;
    weekend.pits().visits[0]=stop;
    if (!review.before) {
        Fleet fleet;Terrain ground;
        std::array<Matrix,6> bodies;
        fleet.pose(frame,view,ground,bodies,false);
        require(std::abs(bodies[0].axis(3).z-.055f)<.001f,"The DF89 is not supported at the original jack height.");
        for (int j=0;j<4;++j) {
            require(!fleet.packedWheel(0,j),"The wheel change drew a packed wheel.");
            require(std::abs(fleet.wheel(0,j).axis(3).z-(j<2?.306f:.344f)-.055f)<.001f,
                    "A service spindle missed its unladen wheel centre.");
        }
    }
    review.shot(frame,view,"service","Suspension on the jacks","A staged pit visit at 49% of tyre service. The removed wheel leaves the upright, caliper and spindle visible.");
}

void historic(Review& review,const fs::path& assets,const DriverModel& model)
{
    const auto course=Course::load(assets/"circuits"/"Goldstone.png");
    RaceSettings setup;setup.track=course.physics;
    setup.grid={7,8,9,10,11,12};
    for (int i=0;i<6;++i) setup.entries.push_back(VehicleSetup::grandPrix(1968,i/2,false,false));
    Race field(course.nodes,6,3,model,setup);
    for (int i=0;i<480;++i) field.step({},true);
    field.cars[0].wheelAngles={.29,.33,.008,0.};
    View view;view.lens=Lens::inspection;view.hud=false;view.orbit=-1.06f;view.zoom=1.10f;
    const Frame frame{field.cars,field.elapsed,&field};
    review.draw(frame,view);review.draw(frame,view);
    gl::check("Historic suspension regression capture");
    const auto before=review.out/"before-historic.png",after=review.out/"after-historic.png";
    desktop::capturePng(review.before?before:after,width,height);
    if (!review.before) {
        std::ifstream a(before,std::ios::binary),b(after,std::ios::binary);
        require(a && b && std::ranges::equal(std::istreambuf_iterator<char>(a),std::istreambuf_iterator<char>(),
                                            std::istreambuf_iterator<char>(b),std::istreambuf_iterator<char>()),
                "The historic render changed after the DF89 work.");
    }
    review.log<<"historic tick="<<field.ticks()<<" car="<<field.cars[0].number<<'\n'<<std::flush;
    review.window.flip();
}

} // namespace

int wmain(int argc,wchar_t** argv)
{
    try {
        require(argc==4,"Usage: axle-tests ASSET-DIR OUTPUT-DIR before|after");
        const fs::path assets=argv[1],out=argv[2];
        const bool before=std::wstring_view(argv[3])==L"before";
        require(before || std::wstring_view(argv[3])==L"after","Expected before or after.");
        std::array<wchar_t,32768> home{};
        const auto count=GetEnvironmentVariableW(L"DOWNFORCE_HOME",home.data(),DWORD(home.size()));
        require(count && count<home.size() && fs::path(home.data()).is_absolute() && fs::is_directory(home.data())
                && fs::is_empty(home.data()),"Set DOWNFORCE_HOME to a fresh absolute test directory.");
        std::ofstream log(out/(before?"before.log":"after.log"));
        require(bool(log),"Could not open axle test log.");
        Window window(GetModuleHandleW(nullptr),true);
        log<<glGetString(GL_RENDERER)<<" / "<<glGetString(GL_VERSION)<<'\n';
        Renderer renderer(assets/"Adelaide.dfpack");
        const auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
        const auto course=Course::load(assets/"circuits"/"Adelaide_1995.json",true);
        Review review{window,renderer,out,before,log};
        if (!before) geometry(log);
        exterior(review,course,model);
        service(review,course,model);
        historic(review,assets,model);
        if (!before) write_json_atomic(out/"comparison.json",review.manifest);
        log<<"PASS\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr<<error.what()<<'\n';
        return 1;
    }
}
