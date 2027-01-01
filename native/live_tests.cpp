#include "live.hpp"
#include "track_probe.hpp"
#include <algorithm>
#include <filesystem>
#include <iostream>

namespace {
using namespace df;
void check(bool condition,const char* why) { if (!condition) throw std::runtime_error(why); }
void close(double n,double ref,double tolerance=1e-10) {
    if (std::abs(n-ref)>tolerance || !std::isfinite(n))
        throw std::runtime_error("Expected "+std::to_string(ref)+", got "+std::to_string(n));
}

void trajectories()
{
    WheelLoss wheel{1,3,{110,90},{4.7,19.3},0,3.6,.8,.2,false,-1,.7};
    Flight flight{{5,9},{-4,3.7},0,.28,2.98,-.1,4.4,.6,1.2};
    // Reference wheel_loss.position/height and debris.Flight from the original session.
    const std::array<std::array<double,7>,5> samples{{
        {.27,111.269,95.211,1.3144255,3.92,9.999,.7270255},
        {.8,113.76,105.44,.4408,1.8401536882155831,11.922857838400585,.06990914060590722},
        {1.15,115.28276254269129,111.69304618594506,.1942030718678866,1.1045814522161739,12.603262156700039,0},
        {1.6,116.69614934663971,117.4969537000312,0,1.0390190240010115,12.663907402799065,0},
        {6.5,119.65065425098265,129.62928234977986,0,1.0390190240010115,12.663907402799065,0}
    }};
    for (auto [t,x,y,z,u,v,w]:samples) {
        const auto p=wheel.position(t),q=flight.position(t);
        close(p.x,x);close(p.y,y);close(wheel.height(t),z);
        close(q.x,u);close(q.y,v);close(flight.height(t),w);
    }
    check(!wheel.settled(9.49) && wheel.settled(9.5) && !wheel.active(27),"Wheel expiry");
    wheel.awaiting=true;
    check(wheel.active(27),"Awaiting a marshal");
    wheel.collected=27;
    check(!wheel.active(27),"Picked up wheel still live");
}

void faults()
{
    std::array<Health,6> h{};
    Health::defects(h,3,Reliability::normal);
    check(h[0].fault->component==Work::brakes && h[0].fault->origin==ComponentFault::Origin::design,"Team faults");
    close(h[0].fault->threshold,4.650882910287812);close(h[1].fault->threshold,4.359819752410729);
    Health::defects(h,1967,Reliability::normal);
    check(h[0].fault->component==Work::front && !h[1].fault,"Single part failure");
    close(h[0].fault->threshold,4.161505529409107);
    Health::defects(h,8472,Reliability::normal);
    close(h[1].fault->threshold,3.2087745092707314);close(h[3].fault->threshold,7.417758426721887);
    Health::defects(h,1989,Reliability::trial);
    check(h[0].fault->engineJob()==Work::valves,"Trial batch");
    close(h[0].fault->threshold,.54);close(h[1].fault->threshold,1.47);
    Health::defects(h,1989,Reliability::off);
    check(std::ranges::none_of(h,[](auto& e){return bool(e.fault);}),"Unrequested defect");
    Repairs jobs;
    jobs.set(unsigned(Work::engine)).set(unsigned(Work::rings));
    bool rejected=false;
    try { (void)repairTime(jobs); } catch (const std::invalid_argument&) { rejected=true; }
    check(rejected,"Invalid engine job list accepted");
}

void contact(const Circuit& track)
{
    Car car{};
    const auto p=track.gates.front().center;
    car.x=p.x;car.y=p.y;
    car.z=track.drivingHeight(p.x,p.y,0);
    double vx=30,vy=0,yaw=0;
    std::array moving{MovingBody{1,{car,vx,vy,yaw,590,720},{p.x-.25,p.y}}};
    WheelLoss wheel{0,0,{p.x+2.5,p.y-.4},{0,0},car.z,0};
    check(!Hazards::collide(track,7,moving,1,wheel),"Hit own wheel");
    const auto hit=Hazards::collide(track,7,moving,0,wheel);
    check(hit && hit->punctures() && hit->corner==0 && vx<30 && yaw!=0,"Loose wheel impulse");
    close(hit->speed,30);
    check(wheel.redirected==7 && wheel.velocity.length()<=29.00001 && wheel.lift>0,"Wheel redirection");
    Hazards surface;
    const auto mark=CircuitPoint{p.x+1.42,p.y+.72};
    surface.add({Part::shard,mark,.18,80,2,0,Flight{mark,{},car.z}});
    surface.spill(1,p,2,Part::oil);
    close(surface.grip(1,car,2.3),1);close(surface.grip(0,car,2.3),.7);
    std::vector<DebrisContact> hits;
    surface.collect(track,8,moving,hits);
    surface.collect(track,8+tickSeconds,moving,hits);
    check(hits.size()==1 && hits[0].corner==1 && hits[0].punctures(),"Fragment sweep or repeated hit");
    surface.collect(track,40,moving,hits);
    check(surface.objects.empty(),"Expired spill");
    Health h;
    Vehicle machine(VehicleSetup::grandPrix(1967,0,false,false));
    h.collect(machine,hits[0],false);
    check(h.puncture==1 && h.urgent() && machine.engine.state.cooling.blockage>0,"Debris consequence");
    h.strike(track,moving[0],machine,{11,7,HitEnd::front,1,0,true},10,surface,false,Reliability::normal);
    check(h[Work::front]>.40 && h[Work::brakes]>.20 && h[Work::radiator]>.30 && h.pace<=.67,"Front damage");
    VehicleStep step;
    h.apply(step,false);
    check(step.contact.axleGrip[0]<1 && step.contact.brakeFactor<1 && step.contact.corner[1].punctured,"Damage to forces");
    Repairs jobs;
    jobs.set(unsigned(Work::front)).set(unsigned(Work::brakes)).set(unsigned(Work::radiator));
    check(repairTime(jobs)==26,"Pit time");
    machine.wheels.fitTyres(machine.wheels.setup.tyres);
    h.service(machine,jobs,true,3);
    close(h.pace,1);
    check(!h.urgent() && h.repairs.size()==1 && h.puncture<0 && h.latent[3]==0,"Service");
}

void dispatchClocks(const Circuit& track)
{
    using namespace df::rescue;
    const Call call{3,1762,1742,1,{50,50},12,true,true};
    close(call.route(),-16.35);close(call.arrival(),18.29705882352941);
    close(call.leave(),25.777058823529412);close(call.travel(call.leave()+1),5.237647058823529);
    close(call.suppression(call.nozzle()+.5)[0],.9005941910455708);
    close(call.suppression(call.nozzle()+.5)[1],1.);
    const auto med=Medical::schedule(call,{});
    check(med.site==1696,"Wrong ambulance");
    close(med.assessment(),32.277058823529416);close(med.end(),60.277058823529416);
    const auto job=Recovery::schedule(track,call,med.end(),true,false,{});
    check(job.crane==805,"Crane on wrong side");
    close(job.route(),-937);close(job.end(),194.97705882352943);
    close(job.along(job.depart+job.duration()*.5),1273.5);
    const auto queued=Recovery::schedule(track,call,med.end(),true,false,std::span{&job,1});
    close(queued.depart,job.end()+5);
    const Call near{2,150,205,1,verge(track,1,205),0,true,false};
    auto direct=Recovery::schedule(track,near,near.leave(),false,true,{});
    check(direct.direct && !direct.push && direct.duration()==0,"Direct lift range");
    auto push=near;
    push.station=234;push.point=verge(track,1,234);
    const auto team=Recovery::schedule(track,push,push.leave(),false,true,{});
    check(!team.direct && team.push && team.marshalsAt(team.depart),"Push to crane");
    Pickup pickup{0,7,{},{{0,1},0},{{{0,0},0},{{0,1},0}},2,1};
    close(pickup.arrival(),3.25);close(pickup.pose(2.625).point.xy.y,.5);
    check(pickup.carrying(4.2) && !pickup.carrying(pickup.end()),"Wheel carried on retreat");
}

void officials(const DriverModel& model)
{
    Steward officer;
    check(!officer.review(14,false,false),"Premature warning");
    const auto caution=officer.review(1,false,false);
    check(caution && !caution->black && caution->strikes==1,"Missing warning at 15 m");
    check(!officer.review(29,false,false),"Double counted warning");
    check(officer.review(1,false,false)->black,"Missing sustained wrong-way flag");
    officer={};
    (void)officer.review(0,false,true);
    (void)officer.review(0,false,true);
    check(officer.review(0,false,true)->black,"Three missed checkpoints");
    const auto& track=*model->adelaide->circuit;
    dispatchClocks(track);
    RaceSettings s;
    auto config=std::make_shared<LiveSettings>();
    config->safetyCar=true;
    s.live=config;
    Race race(track.nodes(),26,3,model,s);
    auto& flags=race.live()->director;
    const std::array<rescue::Caution,3> cautions{{{3,false},{2644,true},{2931,false}}};
    flags.sectors(cautions,0,3780);
    check(flags.signal(18,0)==Flag::yellow && flags.signal(11,0)==Flag::doubleYellow &&
          flags.signal(12,0)==Flag::doubleYellow && flags.signal(13,0)==Flag::yellow &&
          flags.signal(14,0)==Flag::green,"Overlapping yellow sectors or wrap");
    flags.sectors({},2,3780);
    check(flags.signal(11,5)==Flag::green && flags.signal(11,7)==Flag::racing,"Local green duration");
    race.reset();
    auto& live=*race.live();
    race.step({},true);
    const auto lead=std::size_t(std::ranges::find(race.cars,1,&Car::position)-race.cars.begin());
    const auto second=std::size_t(std::ranges::find(race.cars,2,&Car::position)-race.cars.begin());
    live.strike(race,lead,{21,4,HitEnd::front,1,0,true});
    live.strike(race,second,{21,4,HitEnd::front,1,0,true});
    bool red=false,restart=false,green=false,recovery=false;
    for (int i=0;i<120*480 && !(red && restart && green && recovery);++i) {
        race.step({},true);
        const auto phase=live.director.phase;
        red|=phase==Flag::red;
        restart|=phase==Flag::restart;
        green|=phase==Flag::green;
        recovery|=!live.dispatch.recoveries.empty();
        if (i%7200==0) {
            double fastest=0;
            for (auto& c:race.cars) fastest=std::max(fastest,c.speed);
            std::cout<<"At "<<race.elapsed<<" s, blocked "<<live.director.blocked.count()
                     <<", fastest "<<fastest<<", current cranes";
            for (auto& job:live.dispatch.recoveries)
                std::cout<<" "<<job.crane<<"/"<<job.call.driver+7<<" clears at "<<job.lift()+6;
            std::cout<<'\n';
        }
    }
    std::cout<<"Double retirement, "<<race.elapsed<<" s, phase "<<int(live.director.phase)
             <<", medical "<<live.dispatch.medical.size()<<", cranes "<<live.dispatch.recoveries.size()<<'\n';
    check(red && restart && green && recovery,"Red flag and recovery sequence");
    check(std::ranges::count_if(race.cars,[](const auto& c){return c.retired;})==2,"False stranding under red");
    for (int n=0;n<120*6;++n) race.step({},true);
    check(std::ranges::any_of(race.cars,[](const auto& c){return c.speed>5;}),"Restart did not move");
    race.reset();
    auto& control=*race.live();
    race.step({},true);
    check(control.director.blackFlag(race,control,0),"Order to pit");
    check(!control.director.blackFlag(race,control,0),"Duplicate black flag");
    for (int i=0;i<185*120 && !race.cars[0].retired;++i) race.step({},true);
    check(race.cars[0].retired && control.entries[0].reason=="Disqualified" &&
          control.director.stewards[0].returning,"Black flag return to pit");
}

void stalledCar(const DriverModel& model)
{
    RaceSettings settings;
    settings.track=model->adelaide;
    settings.entries.push_back(VehicleSetup::club());
    auto config=std::make_shared<LiveSettings>();
    config->officials=false;
    config->marshalRecovery=true;
    settings.live=config;
    Race race(settings.track->circuit->nodes(),1,2,{},settings);
    auto& clutch=race.vehicle(0).engine.state.clutch;
    clutch.stalled=true;clutch.restart=1;
    for (int t=0;t<240;++t) race.step({0.,1.},false);
    check(!race.cars.front().retired && !clutch.stalled,"A successful restart sent the marshals out");
    clutch.stalled=true;clutch.restart=10;
    for (int t=0;t<600;++t) race.step({0.,1.},false);
    check(race.cars.front().retired && race.live()->entries.front().reason=="Stalled" &&
          race.live()->dispatch.pushing(),"A persistent stall did not send marshals to the car");
}

void field(const DriverModel& model)
{
    RaceSettings settings;
    settings.live=std::make_shared<LiveSettings>();
    const auto road=model->adelaide->circuit->nodes();
    Race race(road,26,3,model,settings);
    for (int t=0;t<240;++t) race.step({},true);
    auto& live=*race.live();
    live.strike(race,4,{25,5,HitEnd::rear,-1,1,true});
    const auto& entry=live.entries[4];
    check(race.cars[4].retired && entry.reason=="Engine failure" && race.cars[4].speed==0,"Retirement");
    check(entry.health.lost && entry.health.lost->corner==2 && entry.health.detached[4] &&
          entry.health.detached[12] && live.hazards.objects.size()==6,"Breakaway parts");
    live.strike(race,5,{12,8,HitEnd::front,1,0,false});
    check(!race.cars[5].retired && live.entries[5].health[Work::frontWing]>.5,"Wing damage");
    const auto frozen=race.progress(4);
    for (int t=0;t<180;++t) race.step({},true);
    close(race.progress(4),frozen);
    race.reset();
    check(race.live()->events.empty() && !race.cars[4].retired && !race.live()->entries[4].health.lost,"Live reset");
    unsigned complete=0;
    for (unsigned t=0;t<120*450 && complete<26;++t) {
        race.step({},true);
        complete=unsigned(std::ranges::count_if(race.cars,[](auto& c){return c.retired || c.finished;}));
    }
    const auto finishers=std::ranges::count_if(race.cars,[](auto& c){return c.finished;});
    std::cout<<"Live Adelaide, "<<finishers<<" finishers, "<<race.live()->passes<<" passes, "
             <<race.live()->contacts<<" contact episodes at "<<race.elapsed<<" s\n";
    check(finishers==26 && race.cars[9].position==1 && race.live()->passes>15 &&
          race.live()->contacts<10,"Live field result");
}

} // namespace
int main(int argc,char** argv) try {
    if (argc!=2) throw std::invalid_argument("live-tests <game folder>");
    const auto dir=std::filesystem::path(argv[1]);
    const auto model=drivers::loadModel(dir/"Adelaide.dfai",dir/"data");
    trajectories();faults();contact(*model->adelaide->circuit);stalledCar(model);officials(model);field(model);
    std::cout<<"Loose wheels, debris, damage, service, reliability and live race passed.\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<"\n";
    return 1;
}
