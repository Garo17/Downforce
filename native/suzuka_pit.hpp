#pragma once
#include <algorithm>
#include <array>
#include <cmath>

namespace df::suzuka::pit {

// Local coordinates of the 1989 branch, measured along the start straight.
// The lap is still turning right where the pit road diverges, so the entry
// point has different lap and straight coordinates.
constexpr double decision=-358, entry=-356, exit=283;
constexpr double hold=205, speed=20, ramp=2.5;
constexpr double safetyBay=186;
inline double blend(double t) {t=std::clamp(t,0.,1.);return t*t*(3-2*t);}

inline double centre(double s)
{
    struct Point {double along, across, gradient;};
    constexpr Point path[]{
        {-356,12.63,.026},{-284,14.5,.026},{-277,15.03,.133},
        {-201,25.12,.133},{-192,25.73,-.0045},{106,24.39,-.0045},
        {121,23.67,-.089},{224,14.49,-.089},{245,10.64,-.281},
        {265,5.02,-.281},{283,1.65,0}
    };
    if (s<=entry) return path[0].across;
    if (s>=exit) return path[std::size(path)-1].across;
    const auto b=std::ranges::upper_bound(path,s,{},&Point::along);
    const auto a=b-1;
    const auto d=b->along-a->along,t=(s-a->along)/d,u=1-t;
    return std::lerp(a->across,b->across,blend(t))+t*u*d*(u*a->gradient-t*b->gradient);
}
inline double garage(double box) {return centre(box)+1.55;}
inline double approach(double s,double box,double old,double offset)
{
    // Take the car from its own entry line and ease it across to its stall.
    if (s<-325) {
        auto weight=[](double x){return 1-blend((x-entry)/31.);};
        return centre(s)+(offset-centre(old))*weight(s)/std::max(1.e-8,weight(old));
    }
    return centre(s)+std::lerp(-1.38*blend((s+325)/28),1.55,blend((s-box+37)/30));
}
inline double departure(double s,double box)
{
    return centre(s)+std::lerp(1.55,-1.38,blend((s-box)/27))*(1.-blend((s-210)/48));
}
} // namespace df::suzuka::pit
