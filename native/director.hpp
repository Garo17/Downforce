#pragma once
#include "rescue.hpp"

namespace df {

enum class Flag : int { racing,yellow,doubleYellow,red,restart,safety,in,green };
inline constexpr std::array<std::string_view,8> flagNames{
    "Racing","Yellow flag, no passing","Double yellow, slow","Red flag, stop","Restart",
    "Safety car, hold position","Safety car in this lap","Green flag, racing"
};
struct Offence {
    std::string reason;
    int strikes=0;
    bool black=false;
};
struct Steward {
    int strikes=0,blackFlag=0;
    double wrongWay=0;
    bool reported=false,returning=false,boxRequested=false;
    std::optional<Offence> review(double reverse,bool forward,bool missed);
    std::optional<Offence> motion(CircuitPoint from,CircuitPoint to,CircuitPoint tangent,bool contact,bool missed);
};
class Director {
    void change(Race& race,Live& live,Flag next);
    double roadLimit(const Race& race,double position) const;
    std::vector<double> limits_;
    std::optional<std::size_t> leader(const Race& race) const;
    void plan(Race& race);
public:
    explicit Director(const Race& race);
    Flag phase=Flag::racing;
    double since=0,speed=0,release=0,returnAt=0,brakeAt=-1,brakeSpeed=0,launch=-1;
    std::optional<double> car;
    bool returning=false;
    unsigned nextReport=0;
    std::vector<double> posts;
    std::vector<Flag> warnings;
    std::vector<double> cleared;
    std::bitset<26> blocked,incidents,resolved,restricted;
    std::vector<std::size_t> queue;
    std::array<Steward,26> stewards{};
    double federationYellowUntil=0;
    bool stopped() const {return phase==Flag::red || phase==Flag::restart;}
    bool escort() const {return phase==Flag::safety || phase==Flag::in;}
    bool blackFlag(Race& race,Live& live,std::size_t i);
    void advance(Race& race,Live& live);
    void report(Race& race,Live& live);
    void review(Race& race,Live& live,std::size_t i);
    bool guide(Race& race,Live& live,std::size_t i);
    void hold(std::span<std::size_t> sorted,std::span<const std::size_t> old,const Race& race) const;
    void sectors(std::span<const rescue::Caution> incidents,double now,double length);
    Flag signal(std::size_t post,double now) const;
};

} // namespace df
