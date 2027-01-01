#pragma once

#include "driver_ui.hpp"
#include "front.hpp"

namespace df::ui::driver_desk {

enum class Panel { fitness,mind,team,politics,crew,strategy,engineers };
struct Desk {
    std::string from="weekend";
    bool paused=false;
    std::shared_ptr<journal::Recording> forecast;
    Json forecastChoice;
    std::string forecastIdentity;
    std::size_t forecastCommands=0;
};
inline Desk& desk(Front& f) {return f.state<Desk>("driver desk");}
inline const Weekend& run(Front& f) {return f.recording->weekend();}
using Command=journal::Command;
inline constexpr Colour mint=0x8be8c4,blue=0x76caeb,steel=0xbdd3cc,heat=0xf77149,
    cell=0x0a1b1f,cellLine=0x3d575a,shade=0xe8e7d4;
inline constexpr Box leftSheet{48,149,578,538},rightSheet{654,149,578,538};
inline constexpr std::array panels{
    Panel::fitness,Panel::mind,Panel::team,Panel::politics,Panel::crew,Panel::strategy,Panel::engineers};

void open(Front&,Panel);
void heading(Front&,Panel,std::string_view tag={});
void footer(Front&,std::string_view note={},std::initializer_list<Panel> links={});
void sheet(Front&,Box,int seat,std::string_view state={},bool inverse=false);
std::string location(const Weekend&,int seat);
std::string percent(double);
bool preRace(Front&);
bool liveRace(Front&);
bool onTrack(Front&,int seat);
bool lab(const Weekend&,Panel);
void order(Front&,Command,int seat,Json value={});
void control(Front&,std::string id,Box,std::string caption,Action call,bool available=true,
             bool selected=false,int key=0,std::string help={});
void small(Board&,float x,float y,std::string_view text,Colour shade=dim,float width=0,Align alignment=Align::left);
void fitness(Front&);
void mind(Front&);
void team(Front&);
void politics(Front&);
void crew(Front&);
void strategy(Front&);
void engineers(Front&);
Json demonstrationEngineers();
}
