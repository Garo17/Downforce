#pragma once
#include "visor.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <numbers>

namespace df::adelaide {

struct HeadPose {
    float yaw=0, pitch=0, roll=0, heave=0;
};

inline HeadPose headTarget(double speed,double steer,double yawRate,double longitudinalG,double lateralG)
{
    const double moving=speed*speed/(speed*speed+25.);
    return {float(.44*moving*std::tanh(5.5*steer+.82*yawRate)),
            float(-.155*std::tanh(longitudinalG*.63)),
            float(.17*std::tanh(lateralG*.56))};
}

class Neck {
    HeadPose position, velocity;
    float enginePhase=0, roadPhase=0, buzz=0, shake=0;
    float glance=0, cooldown=0;

    static void spring(float& x,float& through,float target,float frequency,float damping,float dt)
    {
        const float k=frequency*frequency*dt;
        through=(through+k*(target-x))/(1+dt*(damping+k));
        x+=dt*through;
    }
public:
    void impulse(double heading,double vx,double vy)
    {
        const double c=std::cos(heading),s=std::sin(heading);
        velocity.pitch=std::clamp(velocity.pitch-float(.85*(c*vx+s*vy)),-5.f,5.f);
        velocity.roll=std::clamp(velocity.roll+float(.85*(c*vy-s*vx)),-5.f,5.f);
    }
    bool canGlance() const { return cooldown<=0; }
    void alongside(double ahead,double right)
    {
        if (canGlance() && ahead>-2.4 && ahead<1.8 && std::abs(right)>1.3) {
            glance=right>0 ? .52f:-.52f;
            cooldown=2.4f;
        }
    }
    void advance(float dt,double speed,double steer,double yawRate,double longitudinalG,double lateralG,
                 double bump,float rev,float rough,bool puncture)
    {
        auto target=headTarget(speed,steer,yawRate,longitudinalG,lateralG);
        if (cooldown>0) {
            cooldown-=dt;
            if (cooldown>2.05f && speed>4) {
                const double attention=std::max(0.,1-.48*std::abs(lateralG)-.55*std::max(0.,-longitudinalG));
                target.yaw=std::lerp(target.yaw,glance,float(attention));
            }
        }
        spring(position.yaw,velocity.yaw,target.yaw,17,30,dt);
        spring(position.pitch,velocity.pitch,target.pitch,24,27,dt);
        spring(position.roll,velocity.roll,target.roll,21,25,dt);
        velocity.heave-=float(7*bump);
        spring(position.heave,velocity.heave,0,35,30,dt);

        constexpr float turn=2*std::numbers::pi_v<float>;
        speed=std::abs(speed);
        enginePhase=std::fmod(enginePhase+turn*(8+8*rev)*dt,turn);
        roadPhase=std::fmod(roadPhase+turn*(5+std::min(7.f,float(speed*.10)))*dt,turn);
        buzz=rev;
        const float road=std::min(1.f,float(speed/45))*(.22f+rough+(puncture ? .6f:0.f));
        shake=std::lerp(shake,road,std::min(1.f,25*dt));
    }
    HeadPose pose(int number) const
    {
        const float motor=buzz*std::sin(enginePhase+2.4f*number);
        const float road=shake*std::sin(roadPhase+1.7f*number);
        return {position.yaw,std::clamp(position.pitch+.006f*motor+.014f*road,-.17f,.21f),
                std::clamp(position.roll+.004f*motor-.009f*road,-.23f,.23f),
                .014f*std::tanh(position.heave/.014f)+.0014f*motor+.004f*road};
    }
};

inline float ease(float t)
{
    t=std::clamp(t,0.f,1.f);
    return t*t*(3-2*t);
}

inline float gate(int gear)
{
    return gear==0 ? 0.f:gear>0 && gear%2 ? 1.f:-1.f;
}

class ShiftMotion {
    static constexpr float reachTime=.10f, throwTime=.065f, hold=.10f, returnTime=.155f;
    static constexpr float contact=.024f, pullTime=.045f, bladeHold=.065f, release=.085f, regrip=.095f;
    float time=hold+returnTime, gateFrom=0, gateTo=0;
    struct Blade {
        float elapsed=bladeHold+release+regrip, contactTime=contact, fromPull=0, fromReach=0;
        float reach() const
        {
            if (elapsed<contactTime) return std::lerp(fromReach,1.f,ease(elapsed/contactTime));
            return 1-ease((elapsed-bladeHold-release)/regrip);
        }
        float pull() const
        {
            if (elapsed<pullTime) return std::lerp(fromPull,1.f,ease((elapsed-contactTime)/(pullTime-contactTime)));
            return 1-ease((elapsed-bladeHold)/release);
        }
        void trigger()
        {
            fromPull=pull();
            fromReach=reach();
            contactTime=contact*(1-fromReach);
            elapsed=0;
        }
    };
    std::array<Blade,2> blades;
    float travel() const { return time<0 ? 1+time/reachTime:1-std::max(0.f,time-hold)/returnTime; }
public:
    float reach() const { return time>=hold+returnTime ? 0.f:ease(travel()); }
    float lever(int gear) const { return time>=hold+returnTime ? gate(gear):std::lerp(gateFrom,gateTo,ease(time/throwTime)); }
    float finger(unsigned side) const { return blades[side].reach(); }
    float paddle(unsigned side) const { return blades[side].pull(); }
    void changed(int previous,int next,bool fittedPaddles)
    {
        if (fittedPaddles) {
            if (next>0) blades[previous<next ? 1:0].trigger();
            return;
        }
        // A failed shift can be retried while the hand is still on the lever.
        gateFrom=lever(previous);
        gateTo=gate(next);
        time=-reachTime*(1-std::clamp(travel(),0.f,1.f));
    }
    void advance(float dt,int gear,bool cut)
    {
        if (time<hold+returnTime) {
            time+=dt;
            if (cut) time=std::min(time,hold);
            if (gate(gear)!=gateTo) {
                gateFrom=lever(gear);
                gateTo=gate(gear);
                time=std::min(time,0.f);
            }
        }
        for (auto& blade:blades)
            blade.elapsed=std::min(blade.elapsed+dt,bladeHold+release+regrip);
    }
};

struct PedalPose {
    float clutch=0, brake=0, gas=0, brakeReach=0;
};

class PedalMotion {
    float clutch=0,brake=0,gas=0,reach=0,launchLeft=0;
    bool launchReady=true;

    static float approach(float value,float target,float dt,float seconds)
    {
        const float step=dt/seconds;
        return value+std::clamp(target-value,-step,step);
    }
public:
    PedalPose pose() const { return {clutch,brake,gas,ease(reach)}; }
    void advance(float dt,float throttle,float brakeDemand,bool manual,int gear,bool cut,
                 bool fittedClutch,float engagement,bool stalled,bool failed)
    {
        gas=approach(gas,std::clamp(throttle,0.f,1.f),dt,.055f);
        brake=approach(brake,std::clamp(brakeDemand,0.f,1.f),dt,.055f);
        if (!manual) return;
        float clutchDemand=0;
        if (cut) clutchDemand=1;
        else if (fittedClutch) {
            if ((gear || stalled) && !failed) clutchDemand=1-std::clamp(engagement,0.f,1.f);
        } else {
            if (gear==0) {
                launchReady=true;
                launchLeft=0;
            } else if (gear>1) launchReady=false;
            else if (launchReady && throttle>.03f) {
                launchReady=false;
                launchLeft=.30f;
            }
            clutchDemand=std::min(1.f,launchLeft/.23f);
            launchLeft=std::max(0.f,launchLeft-dt);
        }
        clutch=approach(clutch,clutchDemand,dt,clutchDemand>clutch ? .05f:.095f);
        const bool braking=brakeDemand>.005f;
        reach=approach(reach,braking ? 1.f:0.f,dt,braking ? .085f:.12f);
    }
};

struct DriverMotion {
    Neck neck;
    ShiftMotion shift;
    HeadPose head;
    PedalMotion pedals;
    Visor visor;
    Grime grime;
    double lastProtest=-10;
    void contact(double now) {
        if (now-lastProtest>=4) lastProtest=now;
    }
};

} // namespace df::adelaide
