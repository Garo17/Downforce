#pragma once
#include "hazards.hpp"
#include <bitset>

namespace df {

enum class Reliability { normal,trial,off };
enum class Work: unsigned {
    engine,clutch,brakes,front,rear,gearbox,driveshaft,differential,radiator,oil,pump,frontWing,rearWing,
    pistons,rings,rods,crankshaft,valves,headGasket,bearings,plugs,electrics,fuelPump,battery,alternator,
    hydraulicFluid,hydraulicLines,hydraulicPump,rack,servo,count
};
inline constexpr std::array<std::string_view,unsigned(Work::count)> workNames{
    "Engine","Clutch","Brakes","Front","Rear","Gearbox","Driveshaft","Differential","Radiator","Oil","Pump",
    "Front wing","Rear wing","Pistons","Rings","Rods","Crankshaft","Valves","Head gasket","Bearings",
    "Plugs","Electrics","Fuel pump","Battery","Alternator","Hydraulic fluid","Hydraulic lines","Hydraulic pump",
    "Steering rack","Steering servo"
};
inline constexpr std::array<int,unsigned(Work::count)> workTime{
    14,12,8,10,11,16,9,14,8,5,12,12,20,9,7,10,12,6,8,7,6,10,8,5,10,4,9,12,12,8
};
using Repairs=std::bitset<unsigned(Work::count)>;
int repairTime(Repairs jobs);
struct ComponentFault {
    enum class Origin { batch,design,part };
    Work component;
    Origin origin;
    double threshold,stress=0;
    bool diagnosed=false;
    Work engineJob() const;
};
struct Health {
    static constexpr std::size_t components=unsigned(Work::pistons);
    std::array<double,components> damage{},latent{};
    std::array<unsigned,components> warning{};
    std::array<std::string,components> cause{};
    std::optional<ComponentFault> fault;
    double defectShare=0,lastImpact=-10,lastOil=-10,lastCoolant=-10;
    double flatDistance=0;
    double pace=1;
    double transfer=1;
    std::array<double,3> buildStress{};
    std::array<double,4> slow{};
    int puncture=-1,lastGear=1;
    std::bitset<components> detached;
    std::optional<WheelLoss> lost;
    std::vector<std::pair<int,Repairs>> repairs;
    std::vector<std::string> messages;
    double& operator[](Work p) { return damage.at(unsigned(p)); }
    double operator[](Work p) const { return damage.at(unsigned(p)); }
    bool urgent() const;
    void apply(VehicleStep& step,bool exhibition) const;
    void updatePace();
    void flat(Vehicle& car,int corner);
    void collect(Vehicle& car,const DebrisContact& contact,bool exhibition);
    bool strike(const Circuit& track,MovingBody body,Vehicle& vehicle,const Strike& hit,double now,
                Hazards& surface,bool exhibition,Reliability reliability);
    void wear(const Circuit& track,const Car& car,Vehicle& vehicle,int paceIndex,double circuitLength);
    std::string check(Vehicle& vehicle,const Car& car,std::size_t i,double now,Hazards& surface,Reliability mode);
    void service(Vehicle& car,Repairs work,bool newTyres,int lap,double ambient=20);
    static void defects(std::span<Health> entries,unsigned seed,Reliability mode,
                        unsigned batchId=0,unsigned risk=0);
};

} // namespace df
