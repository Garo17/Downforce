// Export replayable fixed-input handling and decision traces from the actual game.
#include "memory.hpp"
#include "grid_networks.hpp"
#include "route.hpp"

#include <chrono>
#include <iomanip>
#include <iostream>

namespace {
using namespace df;
namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;

std::ofstream output(const fs::path& path)
{
    std::ofstream out;
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out.imbue(std::locale::classic());
    out.open(path);
    out << std::setprecision(12);
    return out;
}

void vehicle(std::ostream& out, unsigned tick, const Car& c)
{
    out << tick << ',' << c.number << ',' << c.x << ',' << c.y << ',' << c.z << ',' << c.heading
        << ',' << c.speed << ',' << c.rpm << ',' << c.gear << ',' << c.gas << ',' << c.brake
        << ',' << c.steer << ',' << c.slip << ',' << c.offset << ',' << c.trackDistance
        << ',' << c.lap << ',' << c.position << ',' << c.impact << '\n';
}

void record(const fs::path& folder, const std::vector<Node>& nodes, const DriverModel& model)
{
    fs::create_directories(folder);
    auto manual = output(folder / "Manual.csv");
    auto field = output(folder / "Field.csv");
    auto neural = output(folder / "Decisions.csv");
    auto times = output(folder / "Results.csv");
    for (auto stream : {&manual,&field})
        *stream << "tick,number,x,y,z,heading,speed,rpm,gear,throttle,brake,wheel_angle,slip,offset,distance,lap,position,impact\n";
    neural << "tick,number";
    for (auto key : brain::inputNames) neural << ",in_" << key;
    for (auto key : brain::outputNames) neural << ",out_" << key;
    neural << '\n';

    Race practice(nodes,1,0,model);
    for (unsigned t=0; t<1200; ++t) {
        const Input command{ t<480 ? 1. : t>=840 ? .5 : 0., t>=480 && t<840 ? 1. : 0.,
                             t>=120 && t<170 ? .15 : t>=170 && t<220 ? -.15 : 0. };
        practice.step(command,false);
        vehicle(manual,t+1,practice.cars[0]);
    }

    Race race(nodes,26,3,model);
    unsigned t=0, impacts=0;
    std::chrono::duration<double> simulation{0};
    for (; t<120*900; ++t) {
        const auto start=Clock::now();
        race.step({},true);
        simulation += Clock::now() - start;
        bool complete=true;
        for (std::size_t i=0; i<race.cars.size(); ++i) {
            const auto& c=race.cars[i];
            complete &= c.finished;
            impacts += c.impact>2;
            if (t%120==0 || c.impact>2) vehicle(field,t+1,c);
            if ((t%120==0 || (!i && t%4==0)) && !c.finished) {
                brain::Inputs x; brain::Outputs y;
                if (!race.neuralSample(i,x,y)) throw std::runtime_error("Missing controller output.");
                neural << t << ',' << c.number;
                for (auto sample : x) neural << ',' << sample;
                for (auto value : y) neural << ',' << value;
                neural << '\n';
            }
        }
        if (complete) break;
    }
    times << "number,place,laps,finish,fastest,last,recoveries\n";
    int finished=0;
    for (std::size_t i=0; i<race.cars.size(); ++i) {
        const auto& c=race.cars[i];
        finished+=c.finished;
        times << c.number << ',' << c.position << ',' << c.lap-!c.finished << ',' << race.finishTime(i)
              << ',' << c.best << ',' << c.last << ',' << race.recoveries(i) << '\n';
    }
    manual.close(); field.close(); times.close(); neural.close();
    std::cout << "26 cars, 3 laps, " << finished << " finished, " << impacts << " impacts over 2 m/s, "
              << race.decisions() << " decisions. " << race.elapsed << " sim s / "
              << simulation.count() << " compute s = " << race.elapsed/simulation.count()
              << "x real time (excludes trace output).\n";
    if (finished!=26) throw std::runtime_error("Incomplete baseline race.");
}
}

int main(int argc, char** argv)
{
    try {
        if (argc!=3) throw std::runtime_error("Usage: DOWNFORCE-Trace <asset directory> <output directory>");
        const fs::path assets=argv[1];
        record(argv[2],readRoute(assets / "Adelaide.dfpack"),
               drivers::loadModel(assets/"Adelaide.dfai",assets/"data"));
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
