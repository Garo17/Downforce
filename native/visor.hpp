#pragma once

#include <array>
#include <algorithm>
#include <cmath>

namespace df::adelaide {
// All deposits and hand timing belong to the 120 Hz driver state. Drawing
// a mirror, photograph, gallery or replay never consumes a fresh layer.
struct DriverExposure {
    double dt=0,metres=0,speed=0,wet=0,slip=0,pickup=0;
    int looseLeft=0,looseRight=0;
    double brake=0,steer=0,yaw=0,lateralG=0;
    bool freeHand=false;
};

struct Grime {
    double left=0,right=0,rubber=0,wheels=0;
    static double coat(double coverage,double dose)
    {
        const double clean=1-coverage;
        return coverage+clean*clean*dose/(1+clean*dose);
    }
    void advance(const DriverExposure& e)
    {
        if (e.metres<=0) return;
        const double spray=e.metres*(1+2.5*e.wet)/12500;
        const double soil=e.metres*(1+e.wet)/160;
        const double debris=e.metres*(1+4*e.slip+15*e.pickup)*(1-.65*e.wet)/10500;
        left=coat(left,spray+soil*e.looseLeft);
        right=coat(right,spray+soil*e.looseRight);
        rubber=coat(rubber,debris);
        wheels=coat(wheels,spray+debris+.4*soil*(e.looseLeft+e.looseRight));
    }
};

struct Visor {
    static constexpr double pinch=.34,release=.62,duration=1.20;
    static constexpr int limit=3;
    double dirt=0,rubber=0,phase=0;
    int layer=0;
    double discardedDirt=0,discardedRubber=0;
    bool visible() const {return dirt>0 || rubber>0 || phase>0;}
    void advance(const DriverExposure& e)
    {
        if (layer>=limit && phase>0 && phase<release) phase=0;
        else if (phase>0) {
            const auto before=phase;
            phase+=e.dt/duration;
            if (before<release && phase>=release) {
                discardedDirt=dirt;discardedRubber=rubber;
                dirt=rubber=0;
                ++layer;
            }
            if (phase>=1) phase=discardedDirt=discardedRubber=0;
        } else if (!e.metres) return;
        if (phase<pinch || phase>=release) {
            dirt=std::min(1.,dirt+e.metres*(1+2.8*e.wet+13*(e.looseLeft+e.looseRight))/5900);
            rubber=std::min(1.,rubber+e.metres*(1+2*e.slip+12*e.pickup)*(1-.65*e.wet)/7400);
        }
        if (!phase && layer<limit && dirt+rubber>=1.55 && e.speed>25 && e.brake<.05 &&
            std::abs(e.steer)<.015 && std::abs(e.yaw)<.12 && std::abs(e.lateralG)<.45 && e.freeHand)
            phase=e.dt/duration;
    }
};
} // namespace df::adelaide
