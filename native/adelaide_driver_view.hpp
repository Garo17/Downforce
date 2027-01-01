#pragma once

#include "world.hpp"

namespace df::graphics::adelaide_driver {

inline float rimAngle(const Car& car)
{
    return float(car.rim*std::numbers::pi/180);
}

inline Matrix aroundNeck(adelaide::HeadPose head,bool sigma)
{
    auto turn=Matrix::rotate(0,head.pitch,head.roll)*Matrix::rotate(head.yaw,0);
    turn=about(turn,sigma ? Vec{.042f,0,.704f}:Vec{.038f,0,.645f});
    turn.m[2][3]+=head.heave;
    return turn;
}

inline Matrix eyePose(adelaide::HeadPose head)
{
    auto eye=Matrix::rotate(.068f*head.yaw,.055f*head.pitch,.045f*head.roll);
    eye.move({.1f+.10f*head.pitch,-.08f*head.roll,.84f+.32f*head.heave});
    return eye;
}

inline Matrix wheelTurn(float angle)
{
    static const float tilt=std::atan2(.050f,.112f);
    return about(Matrix::rotate(0,-tilt)*Matrix::rotate(0,0,-angle)*Matrix::rotate(0,tilt),{.370f,0,.577f});
}

inline Vec elbowFor(Vec a,Vec target,float upper,float lower,Vec pole)
{
    const Vec delta=target-a;
    const float d2=delta.dot(delta),sum=upper+lower,difference=upper-lower;
    if (d2>=sum*sum) return a+delta*(upper/sum);
    if (d2<=difference*difference) {
        if (d2<1.e-12f) return a+unit(pole)*std::min(upper,lower);
        const float distance=std::sqrt(d2),t=upper>lower ? 1+lower/distance:-upper/distance;
        return a+delta*t;
    }
    const float t=(d2+upper*upper-lower*lower)/(2*d2);
    Vec bend=pole-delta*(pole.dot(delta)/d2);
    if (bend.dot(bend)<1.e-16f) bend={delta.y,-delta.x,0};
    return a+delta*t+unit(bend)*std::sqrt(std::max(0.f,upper*upper-t*t*d2));
}

struct Gesture {
    enum Kind { stall, victory, protest, peel };
    Kind kind=stall;
    float age=0,weight=0;
    Vec tab{};
};

inline Gesture gesture(Gesture::Kind kind,float age,float duration,float strength=1)
{
    return {kind,age,strength*adelaide::ease(age/.30f)*adelaide::ease((duration-age)/.38f)};
}

inline constexpr Vec tabs[]={{.177f,-.096f,.750f},{.121f,-.121f,.750f},{.131f,-.104f,.787f}};
inline float peeled(float phase)
{
    return adelaide::ease((phase-float(adelaide::Visor::pinch))/float(adelaide::Visor::release-adelaide::Visor::pinch));
}
inline Vec tearoffContact(Vec tab,float phase)
{
    return tab+Vec{.105f,-.150f,.025f}*peeled(phase);
}
inline Gesture tearoff(Vec tab,float phase)
{
    const float reaching=adelaide::ease(phase/float(adelaide::Visor::pinch));
    const float returning=adelaide::ease((phase-float(adelaide::Visor::release))/float(1-adelaide::Visor::release));
    return {Gesture::peel,phase,reaching*(1-returning),tearoffContact(tab,phase)};
}

inline Matrix tearoffHand(const Matrix& grip,Vec pad,Gesture action)
{
    const float reaching=adelaide::ease(action.age/float(adelaide::Visor::pinch));
    const float returning=adelaide::ease((action.age-float(adelaide::Visor::release))/float(1-adelaide::Visor::release));
    const auto idle=transform(grip,pad)+grip.axis(3);
    auto contact=idle+(action.tab-idle)*action.weight;
    contact=contact+Vec{-.025f,-.045f,.034f}*(4*reaching*(1-reaching));
    contact=contact+Vec{-.036f,-.027f,.013f}*(4*returning*(1-returning));
    const auto t=action.weight,roll=std::atan2(grip.m[2][1],grip.m[1][1]);
    auto posed=Matrix::rotate((.31f-.65f*peeled(action.age))*t,-.93f*t,-.84f*t)*Matrix::rotate(0,0,-t*roll)*grip;
    posed.move(contact-transform(posed,pad));
    return posed;
}

inline Matrix raisedHand(const Matrix& grip,Vec pivot,Gesture action,Vec shoulder,float reach,bool cockpit=false)
{
    constexpr float tau=2*std::numbers::pi_v<float>;
    const float weight=action.weight;
    Vec target,turn;
    if (action.kind==Gesture::stall) {
        const float wave=std::sin(tau*2.35f*action.age);
        target={.23f,-.23f-.037f*wave,.883f};
        turn={.30f,-1.36f,-.25f+.44f*wave};
    } else if (action.kind==Gesture::victory) {
        const float pump=std::cos(tau*1.65f*(action.age-.32f));
        target={.19f+.022f*pump,-.25f,.804f+.061f*pump};
        turn={.07f,-1.30f-.19f*pump,-.31f};
    } else {
        const float flick=std::sin(tau*2.f*(action.age-.14f));
        target={.255f+.035f*flick,-.276f,.79f+.032f*flick};
        turn={-.44f,-.87f-.14f*flick,.81f};
    }
    if (cockpit) target=target+Vec{.092f,.110f,-.031f};
    const Vec from=transform(grip,pivot)+grip.axis(3);
    Vec wrist=from+(target-from)*weight+Vec{-.025f,-.042f,.045f}*(4*weight*(1-weight));
    const Vec extension=wrist-shoulder;
    const float distance=std::sqrt(extension.dot(extension));
    if (distance>reach) wrist=shoulder+extension*(reach/distance);
    auto raised=Matrix::rotate(turn.x*weight,turn.y*weight,turn.z*weight)*grip;
    raised.move(wrist-transform(raised,pivot));
    return raised;
}

} // namespace df::graphics::adelaide_driver
