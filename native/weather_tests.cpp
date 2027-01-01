#include "weather.hpp"
#include "packed.hpp"

#include <iostream>
#include <numeric>

namespace {
using namespace df;

void check(bool ok,std::string_view message)
{
    if (!ok) throw std::runtime_error(std::string(message));
}

void encoding()
{
    for (unsigned n:{0,1,2,3,4,5,15,254,255,256,257,258,259,260,32768,65536,78093}) {
        npz::Bytes data(n);
        std::uint32_t x=42;
        for (unsigned i=0;i<n;++i) {
            x=x*1664525+1013904223;
            data[i]=i%19==0 ? std::uint8_t(x>>24) : std::uint8_t(i%7);
        }
        const auto raw=packed::compress(data);
        auto back=packed::unbase64(packed::base64(raw));
        check(packed::expand(back,n)==data,"Compressed layer round trip failed.");
        back.back()^=1;
        bool rejected=false;
        try { packed::expand(back,n); } catch (...) { rejected=true; }
        check(rejected,"Corrupt weather checksum accepted.");
    }
}

void forecast()
{
    const Forecast f(Sky::showers,1967,3,42.5);
    check(std::abs(f.bearing-5.8770460099765724)<1e-13 && f.outlook()=="Rain ~L1  /  Easing ~L2"
          && f.outlook(2.5)=="Rain in ~0:17","Forecast or arrival time differs.");
    check(npz::crc32(Environment::noise())==624982200,"Cloud noise differs from original sunlight field.");
    constexpr double expected[]={.2538724926886533,.16420732985984232,0,0,.7012867713149639,.8371477368384627};
    for (unsigned i=0;i<6;++i) {
        const Forecast r(Sky::random,i,4,42.5);
        check(std::abs(r.expectedWater(80)-expected[i])<1e-11,"Seeded weather bands differ.");
    }
}

void weatherMap(const Course& course)
{
    const auto& track=course.physics->circuit;
    const Forecast forecast(Sky::showers,1967,3,42.5);
    Environment w(track,forecast);
    check(w.thermalCells()==10525 && w.waterSize()==std::array{334,214},"Incorrect road cell layout.");
    const auto at=track->route[100];
    Car c; c.x=at.x; c.y=at.y;
    WheelForces f; f.brake=.72;
    for (auto& corner:f.contacts) {corner.lateralDemand=.63;corner.longitudinalDemand=-.81;}
    std::array<double,4> pickup{};
    struct Sample { int tick; double rain,water,local,road,ambient,grip; };
    constexpr Sample samples[]={
        {0,0,0,0,42.36877823,27.36119665,1},
        {54,.19298781,.02985424,0,41.86322784,26.38731618,1.03001929},
        {100,.80208468,.36848211,.03997625,37.61901093,23.13344658,1.02884913},
        {160,.95999998,.8303138,.71472842,27.2392807,22.24237679,.94230531},
        {270,.80979598,.97528148,1,20.48369598,23.10805374,.9519116},
        {400,0,.38147184,.51523948,31.90143013,27.8157295,.92735482},
        {508,0,.0433899,.0884361,38.1633873,27.29891174,1.01894997},
    };
    for (int t=0;t<=508;++t) {
        w.update(t/4.);
        if (t%4==0) w.updateClimate(t/4.);
        for (const auto& s:samples) if (s.tick==t) {
            check(std::abs(s.rain-w.rain)<2e-6 && std::abs(s.water-w.water)<2e-6
                  && std::abs(s.local-w.waterAt(c.x,c.y))<2e-6,"Storm evolution differs.");
            check(std::abs(s.ambient-w.ambient)<1e-5 && std::abs(s.road-w.road)<2e-5
                  && std::abs(s.grip-w.gripAt(c.x,c.y))<2e-6,"Thermal, rubber or drainage state differs.");
        }
        if (t==270) {
            const auto state=w.save();
            auto restored=Environment::load(track,forecast,Json::parse(state.dump()));
            check(restored.save().dump()==state.dump(),"Weather state changed on load.");
            check(restored.wet && !restored.pixels().empty(),"Lost wet status or rubber marks.");
            w=std::move(restored);
            Json bad=state;
            bad["surface"]["size"][1]=0;
            bool refused=false;
            try { w.loadSurface(bad["surface"]); } catch (...) { refused=true; }
            check(refused && w.save()==state,"Malformed surface modified the running race.");
        }
        for (int i=0;i<30;++i) {
            if (i%4==3) w.pass(c,34,TyreCompound::soft,f,pickup);
            w.displace(c,34);
        }
    }
    check(w.peak>.97 && !w.wet && w.water<.05 && w.lineRubber()>0,"No drying line after the shower.");
}

void mixedRace(const Course& course,DriverModel model)
{
    RaceSettings s;
    s.track=course.physics; s.seed=1967;
    auto gp=std::make_shared<drivers::PackSettings>();
    auto weather=std::make_shared<WeatherSettings>();
    weather->sky=Sky::showers; weather->lapSeconds=42.5;
    s.weather=weather;
    for (int i=0;i<6;++i) {
        auto car=VehicleSetup::grandPrix(1967,i/2,false,false);
        car.engine.failures=false;
        car.wheels.tyres.compound=i%2==0 ? TyreCompound::soft : TyreCompound::wet;
        s.entries.push_back(car);
        gp->assignments.push_back({.985-.012*i,1,drivers::Tactic::race,drivers::Learning{}});
    }
    s.pack=gp;
    Race race(course.nodes,6,3,model,s);
    bool wet=false,dry=false,film=false,distinct=false;
    double lowest=1,fastest=0;
    while (race.elapsed<400 && std::any_of(race.cars.begin(),race.cars.end(),[](const auto& c){return !c.finished;})) {
        race.step({},true);
        const auto& w=*race.environment();
        wet|=w.wet;
        dry|=wet && !w.wet;
        fastest=std::max(fastest,race.cars[0].speed);
        const auto& front=race.vehicle(0);
        const auto& tyres=front.wheels.state;
        film|=tyres.film[0]>.5;
        distinct|=std::abs(tyres.film[0]-tyres.film[3])>.03;
        lowest=std::min(lowest,front.stintPace());
    }
    int finished=0;
    for (auto& c:race.cars) finished+=c.finished;
    std::cout<<"Goldstone weather, 1967, 3 laps, "<<finished<<" finishers in "<<race.elapsed<<" s, water peak "
             <<race.environment()->peak<<", minimum AI pace factor "<<lowest<<", peak "<<fastest*3.6<<" km/h.\n";
    check(finished==6 && wet && dry && film && distinct && lowest<.86 && race.environment()->lineRubber()>0,
          "Weather did not reach the six cars and racing line.");
    race.reset();
    check(!race.environment()->wet && race.environment()->lineRubber()==0,"A new race inherited road state.");
}

} // namespace

int main(int argc,char** argv) try {
    if (argc!=2) throw std::invalid_argument("weather-tests <assets>");
    const std::filesystem::path assets=argv[1];
    encoding(); forecast();
    const auto route=Course::load(assets/"circuits"/"Goldstone.png");
    weatherMap(route);
    const auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    mixedRace(route,model);
    std::cout<<"Weather, daylight, grip and session layers passed.\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
