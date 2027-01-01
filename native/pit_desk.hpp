#pragma once
#include "front.hpp"
#include "factory.hpp"
#include <algorithm>

namespace df::ui::pit {
using C=journal::Command;
inline constexpr std::array<std::string_view,4> type{"HARD","SOFT","SUPERSOFT","WET"};
inline constexpr std::array<std::string_view,4> shortType{"H","S","SS","W"};
inline constexpr std::array<Colour,4> stripe{0x3c5a69,0xb5650c,red,0x185a91};
inline constexpr std::array<std::string_view,4> corner{"FL","FR","RL","RR"};
inline constexpr std::array<std::string_view,3> preset{"LOW","STANDARD","HIGH"},blend{"LEAN","STANDARD","RICH"},
    pace{"EASY","NORMAL","PUSH"},departure{"EARLY","NORMAL","LATE"};
inline constexpr std::array<std::string_view,4> tactics{"RACE","HOLD","YIELD","DEFEND"};
inline constexpr Colour mint=0x8cdebb;
inline std::string pct(double value,int precise=0) {return fixed(100*value,precise)+"%";}
inline std::string setupName(const Pressure& p) {
    for (int i=0;i<3;++i) if (pressurePresets[i]==p) return std::string(preset[i]);
    return "CUSTOM";
}
inline void name(Board& board,float x,float y,std::string_view caption,float width=300,Colour colour=dim) {
    board.label(x,y,caption,11,colour,Face::mono,width,Align::left,1);
}
inline void badge(Board& board,Point c,TyreCompound t,float radius=12) {
    int k=int(t);
    board.ellipse(c,radius+1,radius+1,ink);
    board.ellipse(c,radius-1,radius-1,stripe[k]);
    board.label(c.x,c.y-5,shortType[k],10,white,Face::mono,2*radius-3,Align::centre);
}
struct ControlRoom {
    bool live=false;
    StrategySettings draft;
    std::array<int,2> chosen{},store{};
    std::array<PowertrainSpec,2> power;
    std::string from;
    Forecast forecast;
    bool wet=false;
    std::array<bool,2> changed{};
    explicit ControlRoom():forecast(Sky::dry,1,3,60) {}
    int stop(int i) const {return std::clamp(chosen[i],0,std::max(0,int(draft.plans[i].size())-1));}
    void chooseSet(Front& f,int id);
    void prepareStore(Front& f,std::string parent);
    void plan(Front& f);
    void drivers(Front& f,Box row,int key='1');
    void pressures(Front& f,Box box,Pressure& target);
    void confirmPlan(Front& f);
    bool available(const Weekend& w,int i) const {
        if (!live) return true;
        auto& car=w.race().cars[i];
        return w.report().run==Run::race && !car.finished && !car.retired && !w.pits().visits[i];
    }
};
inline ControlRoom& room(Front& f) {return f.state<ControlRoom>("pit wall");}
inline std::string carName(const Weekend& w,int i) {return digits(i+7)+"    "+upper(w.spec().grid[i].name);}
inline void top(Board& b,const Weekend& w,std::string text,std::string right) {
    b.header(upper(text)+"   /   "+upper(w.spec().grid[0].teamName),w.spec().year,right,false);
    b.rect({22,698,1236,1},ink);
}
} // namespace df::ui::pit
