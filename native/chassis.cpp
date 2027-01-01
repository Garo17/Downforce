#include "chassis.hpp"

namespace df {
namespace {
constexpr double base=2.45, half=.72, share=1.03/base;
constexpr double degrees=180/std::numbers::pi;
struct Tunnel { std::string_view skirt; double lift, drag, leak; };
constexpr Tunnel tunnels[]={
    {"Flexible",.39,.039,.85}, {"Sliding",.76,.045,.48}, {"Sliding",.99,.051,.38},
    {"Sliding",1.20,.057,.32}, {"Fixed",1.05,.059,1.00}, {"Fixed",1.39,.061,.76}
};
}

void Wings::validate() const
{
    if (stage<0 || stage>3 || front<0 || front>3 || rear<0 || rear>3 || quality<75 || quality>125
        || (stage<2 && front) || (!stage && rear))
        throw std::invalid_argument("Wing trim unavailable for this car.");
}

WingLoads Wings::forces(double speed) const
{
    validate();
    const double v2=speed*speed, q=quality*.01;
    const double f=std::array{0.,.109,.178,.255}[front]*(stage==3 ? 1.10 : 1);
    const double r=std::array{0.,.166,.292,.413}[rear]*std::array{0.,.94,1.,1.10}[stage];
    const double d=(std::array{0.,.026,.061,.127}[front]+std::array{0.,.040,.100,.213}[rear])
                     *std::array{0.,1.2,1.,.82}[stage];
    return {f*q*v2,r*q*v2,d*v2/(q*q)};
}

double Wings::cornerSpeed(double speed, double mass, double ceiling, double frontFactor, double rearFactor) const
{
    const auto w=forces(speed);
    const double frontN=w.front*frontFactor, rearN=w.rear*rearFactor;
    const double balanced=std::min(frontN/share,rearN/(1-share));
    const double usable=balanced+.65*(rearN-balanced*(1-share));
    const double excess=std::max(0.,frontN/share-balanced);
    return std::min(ceiling,speed*std::sqrt((mass*9.81+usable)/(mass*9.81+excess)));
}

void Floor::validate() const
{
    if (year<1967 || year>1999 || (active && (year<1977 || year>1982)) ||
        ride<0 || ride>2 || (!active && ride!=1))
        throw std::invalid_argument("Illegal tunnel floor or ride height.");
}

int Floor::height() const
{
    validate();
    if (!active) return 0;
    return year==1981 ? std::array{60,68,82}[ride] : std::array{18,32,48}[ride];
}

std::string_view Floor::skirt() const
{
    validate();
    return active ? tunnels[year-1977].skirt : "None";
}

FloorReading Floor::sample(double speed, double pitch, double roll, double bump,
                            double slip, std::optional<double> clearance) const
{
    validate();
    if (!active) return {};
    const auto& k=tunnels[year-1977];
    const double v2=speed>0 ? speed*speed : 0;
    double drop=std::min(27.,v2*.0056);
    if (year==1981) drop+=34*std::min(1.,v2/1225);
    const double mean=clearance ? *clearance : height()-drop;
    const double tilt=std::abs(pitch)*205+std::abs(roll)*175;
    const double rough=std::min(1.,std::abs(bump));
    const double gap=std::max(0.,mean-tilt-30*rough);
    const double opening=std::max(0.,mean-12)+tilt+26*rough;
    const double seal=std::max(0.,1-k.leak*opening/64-.55*std::min(1.,std::abs(slip)))*std::min(1.,gap/7);
    const double resistance=v2*(k.drag+.04*(1-seal)+.14*std::max(0.,1-gap/3));
    return {k.lift*v2*seal,resistance,seal,gap,gap==0};
}

void RackSetup::validate() const
{
    if (year<1967 || year>1999 || index<0 || index>2 || mode<0 || mode>2 ||
        (year<1991 && (mode || servo!=0)) || !(wear>=0 && wear<=1 && servo>=0 && servo<=1 && std::abs(bent)<=1))
        throw std::invalid_argument("Invalid steering record.");
}

Steering::Steering(RackSetup initial) : RackSetup(initial) { validate(); }

double Steering::lock(double speed) { return std::min(.50,.052+std::atan(base*17/(speed*speed+50))); }
double Steering::ratio() const { return std::array{10.,14.,18.}[index]; }
double Steering::play() const { const double excess=std::max(0.,wear-.30)/.70; return 16*excess*excess; }

std::string_view Steering::fault() const
{
    if (failed()) return "Rack failure";
    if (mode && ticks && (servo>=1 || pressure<12)) return "Lost assistance";
    if (mode && ticks && pressure<68) return "Low pressure";
    if (wear>=.65) return "Rack wear";
    if (std::abs(bent)>.10) return "Bent linkage";
    if (servo>=.65) return "Servo wear";
    if (fatigue>.68) return "Heavy steering";
    return {};
}

void Steering::select(int assistMode)
{
    if (assistMode<0 || assistMode>(year>=1991 ? 2 : 0)) throw std::invalid_argument("Unavailable steering servo.");
    mode=assistMode;
    if (!mode) flow=assist=pressure=0;
}

void Steering::strike(bool leftHand, double severity)
{
    severity=std::max(0.,severity);
    kick=std::min(1.,kick+severity);
    bent=std::clamp(bent+(leftHand ? -.78 : .78)*severity,-1.,1.);
    wear=std::min(1.,wear+.68*severity);
    if (year>=1991) servo=std::min(1.,servo+.39*severity);
}

void Steering::service(bool rack, bool servoUnit)
{
    if (rack) wear=bent=kick=0;
    if (servoUnit && year>=1991) servo=0;
}

double Steering::draw(double dt)
{
    if (!(dt>0)) throw std::invalid_argument("Invalid hydraulic sampling interval.");
    const double average=volume*60/dt;
    volume=0;
    return average;
}

std::array<double,2> Steering::advance(const SteeringInput& in)
{
    ++ticks;
    const double dt=in.dt, speed=std::abs(in.speed), pinion=ratio();
    const double command=std::clamp(in.command,-1.,1.);
    pressure=mode && year>=1991 ? in.pressure : 0;
    const double support=std::clamp((pressure-12)/92,0.,1.);
    assist=std::array{0.,.40,.72}[mode]*support*(1-servo*servo)/(1+.008*speed);
    const double moving=std::min(1.,std::abs(command-demand)*6);
    const double scrub=8*moving/(1+.25*speed);
    const double front=in.mass/600+std::max(0.,-in.longG)*.18+in.frontLift/3000;
    const double trail=(.70+in.caster*.05)*std::min(2.5,std::abs(in.latG));
    const double torque=.65+1.2*moving+scrub+front*(6.4*trail+2*std::abs(demand))
                      +6*kick+3*std::abs(bent)+2*wear+(in.puncture ? 3 : 0);
    const double required=std::min(60.,torque*14/pinion*(1-assist));
    effort+=(required-effort)*std::min(1.,dt*15);
    double tired;
    if (in.armFatigue) {
        fatigue=*in.armFatigue;
        tired=std::max(0.,fatigue-.30)/.70;
    } else {
        const double exertion=std::max(0.,effort-5)/12;
        fatigue=std::clamp(fatigue+dt*(.004*exertion*exertion-.0015*(1-moving)),0.,1.);
        tired=fatigue;
    }
    double rate=command*demand>=0 && command!=0 ? 3.1 : 5.;
    if (!command) rate+=in.caster*.15*std::clamp(in.speed/20,0.,1.);
    const double resistance=1+std::max(0.,effort-12)*.040+.36*tired;
    const double step=rate*in.slew*dt*(14/pinion)*(1+.16*assist)/resistance;
    demand=std::clamp(command,demand-step,demand+step);
    double stop=lock(in.speed);
    if (year==1989 && index==1) stop=std::min(stop,270/degrees/14);
    const double wanted=demand*stop;
    rim=wanted*degrees*pinion;
    const double target=wanted*120, gap=play()/pinion/degrees*60, old=travel;
    travel=std::clamp(old,target-gap,target+gap);
    velocity=(travel-old)/dt;
    const double slope=std::tan(travel/120), split=slope*half/base;
    left=std::atan2(slope,1+split)+std::min(0.,bent)*.018;
    right=std::atan2(slope,1-split)+std::max(0.,bent)*.018;
    flow=assist*std::min(4.,std::abs(velocity)*.026+std::min(1.,torque*.045));
    volume+=flow*dt/60;
    if (in.failures) {
        wear=std::min(1.,wear+std::abs(travel-old)*(.0000007+kick*.00005+std::abs(bent)*.000004));
        const double heat=std::max(0.,in.hydraulicTemperature-90);
        servo=std::min(1.,servo+dt*flow*(.000028+heat*.000025));
    }
    kick=std::max(0.,kick-3.5*dt);
    return {left,right};
}

} // namespace df
