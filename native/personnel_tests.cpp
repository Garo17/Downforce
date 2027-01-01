#include "personnel.hpp"
#include "adelaide_pit_boards.hpp"
#include "five_race.hpp"
#include "live.hpp"
#include "grid_networks.hpp"
#include "personnel_internal.hpp"
#include "pit_crew_art.hpp"
#include "pit_service_art.hpp"
#include "strategy.hpp"
#include "suzuka.hpp"

#include <bit>
#include <iostream>
#include <stdexcept>

namespace {
using namespace df;
using namespace df::personnel;
using df::personnel::Floor;
using df::personnel::Frame;
using df::personnel::Part;
using df::personnel::View;

void check(bool ok,const char* message)
{
    if (!ok) throw std::runtime_error(message);
}

void near(double value,double expected,double tolerance=1e-5)
{
    if (std::abs(value-expected)>tolerance || !std::isfinite(value))
        throw std::runtime_error("Measured "+std::to_string(value)+", expected "+std::to_string(expected));
}

bool has(const Frame& frame,Part part,Role role)
{
    return std::ranges::any_of(frame.instances,[&](const Instance& p){return p.mesh.part==part && p.role==role;});
}

std::array<double,6> bounds(std::span<const Vertex> vertices)
{
    check(!vertices.empty() && vertices.size()%3==0,"Invalid triangle stream");
    std::array<double,6> result{1e20,1e20,1e20,-1e20,-1e20,-1e20};
    for (const auto& v:vertices) {
        double nn=0;
        for (int j=0;j<3;++j) {
            check(std::isfinite(v.position[j]) && std::isfinite(v.normal[j]) && std::isfinite(v.colour[j]),"Non-finite vertex");
            nn+=v.normal[j]*v.normal[j];
            result[j]=std::min(result[j],double(v.position[j]));
            result[j+3]=std::max(result[j+3],double(v.position[j]));
        }
        near(nn,1,2e-5);
        check(v.shine>=0 && v.shine<=1,"Invalid specular strength");
    }
    return result;
}

std::uint64_t fingerprint(const Kit& kit,const Frame& frame)
{
    std::uint64_t result=14695981039346656037ull;
    auto feed=[&](std::uint64_t x){result=(result^x)*1099511628211ull;};
    auto transform=[&](const Matrix& m) {
        for (const auto& row:m.m) for (float v:row) {
            check(std::isfinite(v),"Non-finite model transform");
            feed(std::bit_cast<std::uint32_t>(v));
        }
    };
    for (const auto& instance:frame.instances) {
        const auto mesh=kit.vertices(instance.mesh);
        check(!mesh.empty(),"Empty instance mesh");
        feed(unsigned(instance.mesh.part));feed(instance.mesh.variant);feed(unsigned(instance.role));feed(instance.subject);
        transform(instance.model);
    }
    for (const auto& sheet:frame.cloth) {
        feed(unsigned(sheet.station));
        transform(sheet.model);
        bounds(sheet.vertices);
        for (const auto& v:sheet.vertices) for (float x:v.position) feed(std::bit_cast<std::uint32_t>(x));
    }
    return result;
}

void garageRounds(const Race& race,const Kit& kit) {
    const auto& circuit=*race.settings().track->circuit;
    const Floor floor=[](double,double){return 0.;};
    const View view{};
    Frame frame;
    const auto time=race.ticks();
    personnel::sample(race,*race.live(),0,frame,floor,view);
    auto count=[&](Part part) {
        return std::ranges::count_if(frame.instances,[part](const Instance& instance) {
            return instance.role==Role::garage && instance.mesh.part==part;
        });
    };
    check(count(Part::tyreTrolley)==4 && count(Part::trolleyWheel)==16 && count(Part::tyre)==8 &&
          count(Part::pressureGauge)==4 && count(Part::clipboard)==12,"Missing Adelaide garage workers or equipment");
    const auto initial=fingerprint(kit,frame);
    bool checked=false,stacked=false;
    for (int k=0;k<420 && !(checked && stacked);++k) {
        frame.clear();
        detail::garageActivity({race,circuit,k*.5,frame,floor,view});
        for (const auto& instance:frame.instances) {
            const auto height=instance.model.axis(3).z;
            if (instance.mesh.part==Part::pressureGauge && height>.58f && height<.69f) checked=true;
            if (instance.mesh.part==Part::tyre && std::abs(height-.135f)<1e-5f) stacked=true;
        }
    }
    check(checked && stacked,"Garage rounds never stacked and checked tyres on the apron.");
    personnel::sample(race,*race.live(),0,frame,floor,view);
    check(fingerprint(kit,frame)==initial && race.ticks()==time,"Garage rounds did not survive a seek.");
}

void suzukaCrews(const std::filesystem::path& dir,const DriverModel& model,const Kit& kit)
{
    const auto course=Course::load(dir/"circuits"/"Suzuka_1989.json");
    Race race(course.nodes,26,3,model,suzuka::field(course.nodes,course.physics,26));
    Frame frame;
    sample(race,*race.live(),0,frame);
    const auto n=rescue::sites(*course.physics->circuit).lifts.size();
    check(n==9,"Expected nine Suzuka recovery sites");
    for (auto part:{Part::craneUpper,Part::craneCarrier,Part::outriggerJack,Part::outriggerPad}) {
        const auto count=std::ranges::count(frame.instances,part,[](const auto& i){return i.mesh.part;});
        const auto expected=(part==Part::outriggerPad || part==Part::outriggerJack)?4*n:n;
        check(std::size_t(count)==expected,"Missing Suzuka lifting equipment");
        bounds(kit.vertices({part,0}));
    }
    for (auto part:{Part::controlTower,Part::fireAppliance,Part::hospital,Part::ambulance})
        bounds(kit.vertices({part,1}));
    (void)fingerprint(kit,frame);
}

void geometry(const Kit& kit)
{
    // Legacy medical_crew._stretcher() and rescue_mesh.nozzle() in f32.
    const auto bed=kit.vertices({Part::stretcher,0});
    const auto b=bounds(bed),n=bounds(kit.vertices({Part::nozzle,0}));
    near(double(bed.size()),3336,0);
    near(b[0],-1.046);near(b[1],-.291);near(b[2],-.19);
    near(b[3],1.046);near(b[4],.291);near(b[5],.20158981);
    near(n[1],-.058);near(n[4],.255);
    for (auto part:{Part::lollipop,Part::wheelGun,Part::socket,Part::airHose,Part::jack,Part::jackHandle,
                    Part::craneUpper,Part::craneHead,Part::craneBlock,Part::responseCar,Part::ambulance,Part::tractor,Part::heavyTruck})
        bounds(kit.vertices({part,0}));
    std::vector<Vertex> mirrored;
    Matrix reflection{{{-1,0,0,2},{0,2,0,0},{0,0,.5f,0},{0,0,0,1}}};
    append(mirrored,bed,reflection);
    check(mirrored.size()==bed.size(),"Batched vertex count");
    const auto m=bounds(mirrored);
    near(m[0],2-b[3]);near(m[3],2-b[0]);near(m[4],2*b[4]);near(m[2],.5*b[2]);
    const auto a=mirrored[0].position,u=mirrored[1].position,v=mirrored[2].position;
    const auto gy=(u[1]-a[1])*(v[2]-a[2])-(u[2]-a[2])*(v[1]-a[1]);
    const auto gz=(u[0]-a[0])*(v[1]-a[1])-(u[1]-a[1])*(v[0]-a[0]);
    const auto gx=(u[2]-a[2])*(v[0]-a[0])-(u[0]-a[0])*(v[2]-a[2]);
    const auto normal=mirrored[0].normal;
    check(gy*normal[0]+gx*normal[1]+gz*normal[2]>0,"Mirrored winding");
}

const Cloth& sheet(const Frame& f,int station)
{
    const auto it=std::ranges::find(f.cloth,station,&Cloth::station);
    check(it!=f.cloth.end(),"Missing flag sheet");
    return *it;
}

void flags(Race& race,Live& live,const Kit& kit)
{
    Frame f;
    const View active{std::nullopt,220,false};
    const Floor flat=[](double,double){return 0.;};
    live.director.warnings[0]=Flag::yellow;
    sample(race,live,4.25,f,flat,active);
    const auto& flag=sheet(f,133);
    check(flag.vertices.size()==576,"Legacy yellow cloth topology");
    const auto& x=flag.vertices[1];
    near(x.position[0],.03833146);near(x.position[1],.08851164);near(x.position[2],1.05528);
    near(x.colour[0],1.55);near(x.colour[1],1.325098);near(x.shine,.04);
    const auto digest=fingerprint(kit,f);
    sample(race,live,40.,f,flat,active);
    sample(race,live,4.25,f,flat,active);
    check(fingerprint(kit,f)==digest,"Non-reproducible seek or resample");
    live.director.warnings[0]=Flag::doubleYellow;
    sample(race,live,4.25,f,flat,active);
    check(std::ranges::count(f.cloth,133,&Cloth::station)==2,"Double yellow missing cloth");
    live.director.phase=Flag::safety;
    sample(race,live,4.25,f,flat,active);
    check(has(f,Part::safetyBoard,Role::marshal),"Missing safety-car boards");
    live.director.phase=Flag::red;
    sample(race,live,4.25,f,flat,active);
    near(sheet(f,133).vertices[1].colour[1],.045);
    live.director.phase=Flag::racing;
    race.cars.front().finished=true;
    sample(race,live,4.25,f,flat,active);
    const auto& finish=sheet(f,0);
    near(finish.vertices[1].position[0],.07245822);
    near(finish.vertices[1].position[1],.03162706);
    near(finish.vertices[1].position[2],1.1186303);
    near(finish.model.m[2][0],0);
    near(finish.model.m[2][1],-.99198437);
    near(finish.model.m[2][2],-.12636063);
    near(finish.model.m[2][3],1.34+1.1540796);
    race.cars.front().finished=false;
}

void pit(Race& race,const Kit& kit)
{
    PitLane pits;
    auto& visit=pits.visits[0].emplace();
    visit.phase=PitVisit::Phase::approach;
    visit.stop.compound=TyreCompound::soft;
    Frame f;
    samplePit(race,pits,1,f);
    check(f.instances.empty(),"Pit crew on the road before service");
    visit.phase=PitVisit::Phase::service;
    visit.progress=.61;
    samplePit(race,pits,1,f);
    check(has(f,Part::lollipop,Role::pit) && has(f,Part::jack,Role::pit) && has(f,Part::wheelGun,Role::pit),"Pit service equipment missing");
    check(std::ranges::count_if(f.instances,[](const Instance& p){return p.mesh.part==Part::torso && p.role==Role::pit;})==15,"Wheel service roles");
    const auto first=fingerprint(kit,f);
    auto previous=first;
    for (int choice=1;choice<=3;++choice) {
        auto dressed=f;
        dressPit(dressed,choice);
        const auto signature=fingerprint(kit,dressed);
        check(signature!=first && signature!=previous,"Pit crew selection did not change the working models.");
        check(dressed.instances.size()==f.instances.size(),"Changing pit crew altered service roles.");
        previous=signature;
    }
    f.clear();
    visit.progress=.85;
    samplePit(race,pits,1,f);
    check(fingerprint(kit,f)!=first,"Crew did not follow service progress");
}

void pitChoreography(const Race& race)
{
    using namespace df::personnel::detail;
    PitArtwork art;
    const auto& circuit=*race.settings().track->circuit;
    const auto sample=[&](double phase){samplePitArtwork(race,circuit,phase*7,0,art);};
    const auto shoe=[&](unsigned variant) {
        const auto part=std::ranges::find(art.crew.instances,Model{Part::shoe,variant},&Instance::mesh);
        check(part!=art.crew.instances.end(),"Missing front-left gunner's boot");
        return origin(part->model);
    };
    sample(.216);
    const auto front=shoe(garageBase+2),back=shoe(garageBase+8);
    sample(.231);
    check(norm(shoe(garageBase+2)-front)>.02,"Gunner did not lift the leading foot to step back");
    near(norm(shoe(garageBase+8)-back),0.,.001);

    for (const auto& [wheel,phase]:{std::pair{0u,.235},std::pair{1u,.75}}) {
        sample(phase-.001);
        const auto before=origin(art.wheels[wheel]);
        sample(phase+.001);
        near(norm(origin(art.wheels[wheel])-before),0.,.005);
        near(norm(art.wheels[wheel].axis(1)-xyz(0,1)),0.,.005);
    }
}

void pitBoards(Race& race,const Kit& kit)
{
    using namespace df::personnel::detail;
    auto& car=race.cars[0];
    auto& following=race.cars[1];
    const auto saved=car;
    const auto& track=*race.settings().track->circuit;
    const auto route=track.baseRoute();
    const auto i=route.size()-190;
    const auto ahead=unit(xyz(route[i+1]-route[i-1]));
    PitBoards boards;
    Frame f;
    const auto read=[&](double time,float position) {
        const auto p=xyz(route[i])+ahead*(track.reverse?-position:position);
        car.x=p.x;car.y=p.y;
        f.clear();
        boards.sample(race,time,true,f,{},{});
        const auto& face=sheet(f,car.number).vertices;
        return std::array{face[18].colour,face[24].colour};
    };
    const auto first=read(6,-14);
    check(car.number==7 && f.cloth.size()==26,"Missing per-car pit boards");
    check(has(f,Part::pitBoard,Role::board) && has(f,Part::pitBoardStep,Role::board),"Missing board or step");
    fingerprint(kit,f);
    std::swap(car.position,following.position);
    check(read(6.2,-5)==first,"Pit-board cards changed during a pass");
    read(8,125);
    check(read(65,-14)!=first,"Pit-board position did not change on the next pass");
    std::swap(car.position,following.position);
    car=saved;
}

void serviceArt(Race& race,const Kit& kit)
{
    using namespace df::personnel::detail;
    PitLane lane;
    auto& visit=lane.visits[0].emplace();
    visit.added=40;
    visit.progress=.52;
    const auto body=at(xyz(11,22,.1),.73,.04,-.07);
    coachwork::Spec spec;
    spec.year=1969;spec.wingStage=2;spec.frontWing=2;spec.rearWing=2;
    std::array<WingBounds,2> wings{};
    for (const auto& mesh:coachwork::build(spec)) {
        if (mesh.part==coachwork::Part::frontWing) wings[0]=wingBounds(mesh.vertices,{},true);
        if (mesh.part==coachwork::Part::rearWing) wings[1]=wingBounds(mesh.vertices,{},false);
    }
    Frame f;
    const auto sample=[&] {
        f.clear();
        return samplePitService(race,lane,0,25,body,spec,wings,f,{},{});
    };
    auto& allowed=race.vehicle(0).engine.spec.rules.refuelling;
    const bool before=allowed;
    allowed=true;
    sample();
    check(f.instances.empty(),"Fuel rig appeared on pit entry");
    visit.phase=PitVisit::Phase::service;
    sample();
    const auto part=[&](Part id) -> const Matrix& {
        const auto found=std::ranges::find(f.instances,id,[](const Instance& p){return p.mesh.part;});
        check(found!=f.instances.end(),"Missing fuel fitting");
        return found->model;
    };
    near(norm(point(part(Part::fuelNozzle),xyz(0,.32))-origin(part(Part::fuelPort))),0,.00002);
    check(has(f,Part::fuelRig,Role::pit) && has(f,Part::fuelHose,Role::pit),"Missing fuel rig or hose");
    fingerprint(kit,f);
    allowed=false;
    sample();
    check(f.instances.empty(),"Fuel rig appeared outside refuelling rules");
    allowed=before;

    visit.added=0;
    visit.stop.repairs.set(unsigned(Work::frontWing)).set(unsigned(Work::rearWing));
    visit.repairs=repairTime(visit.stop.repairs);
    visit.progress=.14;
    auto swap=sample();
    check(swap[0].exchanging && !swap[1].exchanging,"Wing jobs overlapped or started out of order");
    check(norm(origin(swap[0].removed)-origin(body))>.2,"Front wing did not leave the chassis");
    visit.progress=.65;
    swap=sample();
    check(swap[1].exchanging && has(f,Part::wingStand,Role::pit),"Missing rear wing handover");
    near(norm(origin(swap[0].replacement)-origin(body)),0,.00002);
    visit.progress=1;
    swap=sample();
    near(norm(origin(swap[1].replacement)-origin(body)),0,.00002);
    fingerprint(kit,f);
}

void demoPit(const std::filesystem::path& dir,const DriverModel& model,const Kit& kit)
{
    research::Simulation session(research::Model::load(dir/"data"/"demo_1989.npz"),research::schedule(382),model);
    const auto& race=session.race();
    const auto& gate=race.settings().track->circuit->gates.front();
    const research::PitLine line{gate.center.x,gate.center.y,gate.forward.x,gate.forward.y};
    Frame f;
    auto sample=[&] {
        f.clear();
        samplePit(session,f);
        check(std::ranges::count(f.instances,Part::torso,[](const Instance& p){return p.mesh.part;})==13*15,
              "Expected one crew per team");
    };
    auto inGarage=[&](int team) {
        for (const auto& p:f.instances) if (int(p.subject/2)==team && p.mesh.part==Part::torso) {
            const auto v=p.model.axis(3);
            if (line.project(v.x,v.y)[1]<19.) return false;
        }
        return true;
    };
    auto seated=[&](unsigned team) {
        int occupied=0;
        for (const auto& seat:f.instances) if (seat.subject/2==team && seat.mesh.part==Part::stool) {
            for (const auto& p:f.instances) if (p.subject/2==team && p.mesh.part==Part::torso) {
                auto v=p.model.axis(3)-seat.model.axis(3);
                if (std::hypot(v.x,v.y)<.02 && std::abs(v.z-.54)<.02) ++occupied;
            }
        }
        return occupied;
    };
    auto picture=[&] {
        auto it=std::ranges::find(f.instances,Part::picture,[](const Instance& p){return p.mesh.part;});
        check(it!=f.instances.end(),"Missing garage channel");
        return it->mesh;
    };
    sample();
    constexpr unsigned colours[]{0x122851,0xD61414,0x008247,0xFFD12A,0xF2F4E9,0x243989,0xF2F4E9,
        0x38BFD0,0x171820,0x215BA9,0xB41021,0xFFCC25,0xF2F4E9};
    for (int team=0;team<13;++team) {
        check(inGarage(team) && seated(team)==11,"Expected eleven occupied stools per crew");
        int screens=0;
        for (const auto& p:f.instances) if (int(p.subject/2)==team) {
            if (p.mesh.part==Part::picture) ++screens;
            if (p.mesh.part!=Part::torso) continue;
            const auto shirt=kit.vertices(p.mesh);
            check(std::ranges::any_of(shirt,[&](const Vertex& v) {
                unsigned rgb=0;
                for (float channel:v.colour) rgb=(rgb<<8)+unsigned(std::lround(channel*255));
                return rgb==colours[team];
            }),"Wrong constructor workwear");
        }
        check(screens==2,"Expected one television per door");
    }
    const auto first=picture();
    const auto idle=fingerprint(kit,f);
    for (int i=0;i<120;++i) session.step();
    sample();
    const auto later=fingerprint(kit,f);
    check(kit.vertices(picture()).data()!=kit.vertices(first).data(),"Frozen garage channel");
    check(later!=idle,"Idle poses are frozen");
    sample();
    check(fingerprint(kit,f)==later,"Drawing a paused race advanced the crew");

    int driver=-1;
    while (race.elapsed<300 && !session.done() && driver<0) {
        session.step();
        for (int i=0;i<research::driversCount;++i)
            if (session.pit(i).phase==research::PitPhase::service) {driver=i;break;}
    }
    check(driver>=0,"Demo never reached service");
    const auto& stall=session.stall(driver/2);
    const auto& pit=session.pit(driver);
    const auto& car=race.cars[driver];
    for (unsigned j=0;j<crewJobs.size();++j) near(stall.call.position(stall.crew,j,race.elapsed),1);
    while (!session.done() && pit.phase==research::PitPhase::service && pit.timer<1.2) session.step();
    sample();
    int guns=0;
    for (const auto& p:f.instances) if (p.subject==unsigned(driver) && p.mesh.part==Part::wheelGun) {
        const auto v=p.model.axis(3),aim=p.model.axis(1);
        check((car.x-v.x)*aim.x+(car.y-v.y)*aim.y>.75,"Gun points away from its axle");
        near(aim.x*std::cos(car.heading)+aim.y*std::sin(car.heading),0.,.001);
        ++guns;
    }
    check(guns==4,"Missing wheel gun");
    const auto end=race.elapsed+30;
    while (stall.call.driver>=0 && race.elapsed<end && !session.done()) session.step();
    sample();
    check(stall.call.completed && !inGarage(driver/2),"Crew vanished at release");
    while (race.elapsed<stall.call.changed+stall.crew.returnTime && !session.done()) session.step();
    sample();
    check(inGarage(driver/2) && seated(driver/2)==11,"Crew did not return to the stools");
}

void routes(Race& race,Live& live,const Kit& kit)
{
    Frame f;
    const View active{std::nullopt,220,false};
    const Floor flat=[](double,double){return 27.5;};
    const auto& track=*race.settings().track->circuit;
    using namespace df::rescue;
    const Call call{2,150,205,1,verge(track,1,205),0,true,false};
    const Recovery direct{call,204,0,5,false,true,false};
    live.dispatch.recoveries.push_back(direct);
    // Original recovery_cranes.crane_pose with the shipped Adelaide survey
    // and a flat test floor at 27.5 metres.
    const double fixture[][5]{
        {17,728.25875253,704.38836273,30.325,3.064524716},
        {20,728.63972483,703.58089385,33.15,3.075887435},
        {29.5,733.4018786,693.48753278,27.5,3.114524711},
    };
    for (const auto& row:fixture) {
        sample(race,live,row[0],f,flat,active);
        check(f.loads.size()==1,"Direct recovery fixture");
        near(f.loads[0].origin.x,row[1],.0005);
        near(f.loads[0].origin.y,row[2],.0005);
        near(f.loads[0].origin.z,row[3]);
        near(f.loads[0].heading,row[4],1e-5);
        const auto hook=std::ranges::find_if(f.instances,[](const Instance& p){return p.mesh.part==Part::craneBlock;});
        check(hook!=f.instances.end(),"Missing travelling block");
        near(hook->model.m[0][3],row[1],.0005);
        near(hook->model.m[2][3],row[3]+2.60,.0001);
    }
    live.dispatch.recoveries.clear();
    auto roll=call;
    roll.station=234;
    roll.point=verge(track,1,roll.station);
    const auto push=Recovery::schedule(track,roll,roll.leave(),false,true,{});
    check(push.push,"Fixture did not select marshal push");
    live.dispatch.recoveries.push_back(push);
    sample(race,live,push.depart+2,f,flat,active);
    check(has(f,Part::torso,Role::recovery) && !has(f,Part::tractor,Role::recovery),"Marshal-push route");
    const auto pushed=f.loads[0].origin;
    const auto station2=push.along(push.depart+2);
    const auto where2=verge(track,roll.side,station2);
    std::cout<<"Marshal path "<<roll.station<<" -> "<<push.crane<<" departs "<<push.depart<<" at 2s "<<station2
        <<" xy "<<roll.point.x<<","<<roll.point.y<<" to "<<pushed.x<<","<<pushed.y<<" reference "
        <<where2.x<<","<<where2.y<<" ground travel "<<(where2-roll.point).length()<<'\n';
    // Progress is measured in survey stations. The inside verge travels a
    // shorter distance than the centreline on this particular bend.
    near(station2,232.5,1e-7);
    near(pushed.x,where2.x,.0001);
    near(pushed.y,where2.y,.0001);
    near((CircuitPoint{pushed.x,pushed.y}-roll.point).length(),.960488,.0001);
    live.dispatch.recoveries.clear();

    WheelLoss wheel;
    wheel.corner=2;
    Pickup pickup{0,7,wheel,{{200,201},27.5},{{{200,196},27.5},{{200,200.5},27.5}},2,4.5};
    live.dispatch.pickups.push_back(pickup);
    Clearance clearance{1,2,{{1,{201,201},3.,4.2}},{{201,195},27.5}};
    live.dispatch.clearances.push_back(clearance);
    sample(race,live,3.5,f,flat,active);
    check(has(f,Part::torso,Role::wheel) && has(f,Part::radio,Role::wheel),"Missing picker or lookout");
    check(has(f,Part::debrisBag,Role::debris),"Missing debris cleanup kit");
    auto count=[&](Role role,Part part) {
        return std::ranges::count_if(f.instances,[&](const auto& p){return p.mesh.part==part && p.role==role;});
    };
    check(count(Role::debris,Part::torso)==2,"Both surveyed debris workers must be visible.");
    sample(race,live,pickup.picked()+.35,f,flat,active);
    check(has(f,Part::tyre,Role::wheel),"Picker returned without the collected wheel");
    fingerprint(kit,f);
    sample(race,live,std::max(pickup.end(),clearance.end())+.01,f,flat,active);
    check(!has(f,Part::torso,Role::wheel) && !has(f,Part::debrisBag,Role::debris),"Cleanup cast failed to withdraw");

    Casualty hit;
    hit.key=pickup.key();hit.struck=2.5;hit.started=4.;hit.treatment=true;
    hit.knock={.38,-.13};hit.heading=1.25;
    hit.path={{{200,200.5},27.5},{{200,196},27.5}};hit.measure();
    live.dispatch.casualties.push_back(hit);
    sample(race,live,3.5,f,flat,active);
    check(count(Role::wheel,Part::torso)==1 && count(Role::patient,Part::torso)==1,
          "The injured worker appeared in two places.");
    check(!has(f,Part::stretcher,Role::medic),"Treatment started before the dispatch.");
    for (double now:{hit.arrival()+.7,hit.lift()+.12,hit.lift()+.4,hit.withdraw()+.6}) {
        sample(race,live,now,f,flat,active);
        fingerprint(kit,f);
        check(count(Role::patient,Part::torso)==1 && count(Role::doctor,Part::torso)==1 &&
              count(Role::medic,Part::torso)==1 && count(Role::medic,Part::stretcher)==1,
              "Incomplete aid team during assessment or transfer.");
        const auto find=[&](Part part,Role role)->Matrix {
            return std::ranges::find_if(f.instances,[&](auto& p) {return p.mesh.part==part && p.role==role;})->model;
        };
        const auto torso=find(Part::torso,Role::patient);
        for (int j=0;j<3;++j) near(torso.axis(j).dot(torso.axis(j)),1,.0001);
        if (now>hit.withdraw()) {
            const auto bed=find(Part::stretcher,Role::medic);
            const auto offset=torso.axis(3)-bed.axis(3);
            near(offset.dot(bed.axis(2)),.203,.001);
            near(torso.axis(2).dot(bed.axis(0)),-1,.001);
            check(has(f,Part::straps,Role::patient),"The loaded stretcher is missing its restraints.");
        }
    }
    sample(race,live,hit.end()+.02,f,flat,active);
    check(!has(f,Part::torso,Role::patient) && !has(f,Part::stretcher,Role::medic),"Aid failed to leave the site.");
    std::cout<<"On-foot assessment, stretcher transfer, original worker suppression and withdrawal passed.\n";
}

void response(Race& race,Live& live,const Kit& kit)
{
    Frame f;
    const View active{std::nullopt,220,false};
    const auto count=race.cars.size();
    for (int i=0;i<240;++i) race.step({},true);
    live.strike(race,4,{25,5,HitEnd::rear,-1,1,true});
    check(race.cars[4].retired && live.entries[4].reason=="Engine failure","Fixture did not trigger engine retirement");
    race.step({},true);
    const auto& calls=live.dispatch.calls;
    const auto it=std::ranges::find_if(calls,[](const auto& item){return item.second.driver==4;});
    check(it!=calls.end() && it->second.fire,"Native dispatch omitted the fire");
    const auto call=it->second;
    sample(race,live,call.nozzle()+.5,f,{},active);
    check(f.suppression.size()==1 && f.suppression[0].driver==4,"Missing spray from the assigned fire crew");
    near(f.suppression[0].spray,1.);
    check(has(f,Part::extinguisher,Role::fire) && has(f,Part::nozzle,Role::fire) && has(f,Part::blanket,Role::fire),"Missing fire equipment");
    const auto nozzle=std::ranges::find_if(f.instances,[](const Instance& p){return p.mesh.part==Part::nozzle && p.role==Role::fire;});
    near(f.suppression[0].muzzle.x,nozzle->model.m[0][3]+.255*nozzle->model.m[0][1],1e-4);
    near(f.suppression[0].muzzle.z,nozzle->model.m[2][3]+.255*nozzle->model.m[2][1]);
    fingerprint(kit,f);
    const auto med=std::ranges::find_if(live.dispatch.medical,[](const rescue::Medical& p){return p.call.driver==4;});
    check(med!=live.dispatch.medical.end(),"Native dispatch omitted medical");
    const auto job=*med;
    sample(race,live,job.assessment()+1,f,{},active);
    const auto parked=std::ranges::find(f.loads,4,&Load::driver);
    check(parked!=f.loads.end() && !parked->suspended,"Missing car at doctor's station");
    near(parked->origin.x,job.call.point.x,.0001);
    near(parked->origin.y,job.call.point.y,.0001);
    check(has(f,Part::responseCar,Role::medic) && has(f,Part::torso,Role::doctor),"Missing assessment phase");
    sample(race,live,job.lift()+3,f,{},active);
    check(has(f,Part::ambulance,Role::medic) && has(f,Part::stretcher,Role::medic) && has(f,Part::straps,Role::patient),"Missing stretcher transfer");
    check(has(f,Part::torso,Role::extraction),"Missing wall-side extraction specialists");
    check(std::ranges::find(f.extracted,4)!=f.extracted.end(),"Original seated driver overlaps the patient");
    fingerprint(kit,f);
    for (int i=0;i<120*90 && live.dispatch.recoveries.empty();++i) race.step({},true);
    const auto recovery=std::ranges::find_if(live.dispatch.recoveries,[](const rescue::Recovery& p){return p.call.driver==4;});
    check(recovery!=live.dispatch.recoveries.end(),"Native dispatch omitted recovery");
    const auto j=*recovery;
    sample(race,live,j.lift()+4,f,{},active);
    check(f.loads.size()>=1 && has(f,Part::craneBoom,Role::recovery) && has(f,Part::webbing,Role::recovery),"Missing suspended load");
    const auto& load=*std::ranges::find(f.loads,4,&Load::driver);
    check(load.suspended,"Lift state lost");
    const auto lifted=load.origin;
    const auto parts=fingerprint(kit,f);
    sample(race,live,j.landed()+.5,f,{},active);
    const auto& landed=*std::ranges::find(f.loads,4,&Load::driver);
    check(!landed.suspended && lifted.z>landed.origin.z+4,"Car failed to lower to the apron");
    sample(race,live,j.lift()+4,f,{},active);
    check(fingerprint(kit,f)==parts,"Crane pose depends on drawing order");
    check(race.cars.size()==count && race.cars[4].retired,"Sampling mutated race state");
}

} // namespace

int main(int argc,char** argv) try {
    check(argc==2,"Usage: personnel-check <native game folder>");
    const auto dir=std::filesystem::path(argv[1]);
    const auto model=drivers::loadModel(dir/"Adelaide.dfai",dir/"data");
    check(bool(model->adelaide),"Missing Adelaide circuit fixture");
    RaceSettings spec;
    spec.live=std::make_shared<LiveSettings>();
    Race race(model->adelaide->circuit->nodes(),26,3,model,spec);
    check(race.live()!=nullptr,"Missing live racing");
    Kit kit;
    kit.loadGarage(dir/"data");
    geometry(kit);
    suzukaCrews(dir,model,kit);
    garageRounds(race,kit);
    flags(race,*race.live(),kit);
    pit(race,kit);
    pitChoreography(race);
    pitBoards(race,kit);
    serviceArt(race,kit);
    demoPit(dir,model,kit);
    routes(race,*race.live(),kit);
    race.reset();
    response(race,*race.live(),kit);
    std::cout<<"Personnel geometry, legacy cloth and crane transforms, pit crews, Demo garage and service, pickups, live fire, medical transfer and lift passed.\n";
    return 0;
} catch (const std::exception& error) {
    std::cerr<<error.what()<<'\n';
    return 1;
}
