#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <numbers>
#include <stdexcept>

namespace df {

// Stiffness is measured in Nm per degree on the factory rig. The live
// suspension uses SI units. Condition, fatigue and impact losses are per mille.
struct Shell {
    int material = 0;
    double nominal = 2500, proof = 4300, exponent = 3.1, damping = 0.34;
    int condition = 1000;

    static Shell fromBuild(int recipe, int transfer, int condition) {
        if (recipe<0 || recipe>=12 || condition<0 || condition>1000)
            throw std::invalid_argument("Invalid monocoque.");
        struct Profile { double rate, proof, exponent, damping; int nominal; };
        constexpr Profile profiles[] = {{2700,4550,3.1,.34,99}, {4350,5200,3.5,.30,96},
                                         {5100,5400,3.8,.38,89}, {9900,7200,4.6,.23,87}};
        const int material=recipe/3, skin=recipe%3;
        const auto& p=profiles[material];
        const double load=transfer-(1000-condition)/50;
        const double quality=1+(p.nominal+std::array{14,0,-11}[skin]-load)/100;
        if (!(quality>0)) throw std::invalid_argument("Invalid impact test.");
        const double factor=std::array{.80,1.,1.22}[skin];
        return {material,std::nearbyint(p.rate*factor*quality),std::nearbyint(p.proof*factor*quality),
                p.exponent,p.damping,condition};
    }

    double stiffness(double loss=0) const {
        const double wear=std::min(1.,(1000-condition+loss)/1000);
        return std::nearbyint(nominal*(1-.32*wear-(.13+material*.08)*wear*wear));
    }

    std::array<double,3> stress(double torque, double fore=0, double side=0, double loss=0) const {
        constexpr double sections[4][3]={{1.12,.99,1.05},{1.02,1.13,1.06},
                                          {1.04,1.08,1.12},{1.09,1.02,1.14}};
        const auto& k=sections[material];
        const double shear=std::abs(torque), lat=std::abs(side);
        const double limit=proof*(.5+.5*stiffness(loss)/nominal);
        return {(k[0]*shear+std::max(0.,-fore)*930+230*lat)/limit,
                (k[1]*shear+405*std::abs(fore)+530*lat)/limit,
                (k[2]*shear+std::max(0.,fore)*1130+270*lat)/limit};
    }

    double fatigue(double stressRatio, double cycles) const {
        return cycles*.19*std::pow(std::min(1.5,stressRatio),exponent);
    }

    struct Test {
        double twist;
        std::array<double,3> stress;
        int projected;
    };
    Test bench(int torque, int cycles) const {
        if (torque < -6000 || torque>6000 || cycles<0 || cycles>10000)
            throw std::invalid_argument("Invalid torsion test.");
        double loss=0;
        for (int i=0; i<cycles && loss<condition; i+=250) {
            auto loads=stress(torque,0,0,loss);
            loss+=fatigue(*std::max_element(loads.begin(),loads.end()),std::min(250,cycles-i));
        }
        return {torque/stiffness(),stress(torque),std::max(0,condition-int(std::nearbyint(loss)))};
    }
};

struct Flex {
    Shell shell;
    double angle=0, velocity=0, fore=0, side=0, torque=0, peak=0, fatigue=0, shock=0;
    std::array<double,3> maxima{};
    double loss() const { return std::min(1000.,fatigue+shock); }
    double stiffness() const { return shell.stiffness(loss()); }
    double remaining() const { return std::max(0.,shell.condition-loss()); }
    double twist() const { return angle*180/std::numbers::pi; }
    double distress() const {
        return std::clamp(std::max((500-remaining())/300,std::abs(twist())-.55),0.,1.);
    }
    void integrate(double dt, double moment) {
        // Backward Euler keeps the stiff twist mode stable at suspension substeps.
        const double rate=stiffness()*180/std::numbers::pi, inertia=34;
        const double damping=2*shell.damping*std::sqrt(inertia*rate);
        torque=std::clamp(moment,-16000.,16000.);
        velocity=std::clamp((inertia*velocity+dt*(torque-rate*angle))/
                            (inertia+dt*(damping+dt*rate)),-9.,9.);
        constexpr double limit=std::numbers::pi/36;
        angle=std::clamp(angle+dt*velocity,-limit,limit);
        peak=std::max(peak,std::abs(twist()));
    }
    void observe(double dt, double longG, double latG, double downforce, double previous) {
        const double compliance=3400/stiffness(), response=std::min(1.,dt*24);
        fore+=(std::clamp(longG*1.6*compliance,-12.,12.)-fore)*response;
        side+=(std::clamp(latG*2.1*compliance,-12.,12.)-side)*response;
        const auto loads=shell.stress(std::abs(torque)+.09*downforce,longG,latG,loss());
        for (std::size_t i=0;i<3;++i) maxima[i]=std::clamp(loads[i],maxima[i],10.);
        const double cycles=std::abs(torque-previous)/std::max(800.,4*std::abs(torque))+.45*dt;
        fatigue=std::min(1000.,fatigue+shell.fatigue(*std::max_element(loads.begin(),loads.end()),cycles));
    }
    void strike(std::size_t zone, double severity) {
        const double load=std::clamp(severity*5300/shell.proof,0.,3.);
        maxima.at(zone)=std::max(maxima.at(zone),load);
        shock=std::min(1000.,shock+300*std::pow(load,1.35));
    }
};

} // namespace df
