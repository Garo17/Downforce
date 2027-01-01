#pragma once
#include "front.hpp"
#include "render.hpp"
#include "exhibition.hpp"
#include "race_commentary.hpp"

namespace df::ui {
struct Broadcast {
    int lens=1;
    bool log=false;
    bool expanded=false,numbers=true,autoPause=false,wide=false,trackUp=true;
    RaceCommentary commentary;
    std::string_view pitShot{};
    float zoom=1;
    unsigned event=0;
    Box area{};
    std::optional<std::array<float,4>> listening;
    double lastChange=0;
};
inline Broadcast& tv(Front& f){return f.state<Broadcast>("broadcast");}
inline Renderer*& engine(Front& f){return f.state<Renderer*>("renderer");}
void exhibitionWeekend(Front& f,std::string id);
bool cameraKeys(Front&,int key);
bool coverage(Front&,int width,int height);
void production(Front&);
void teamDesk(Front&);
void cockpitPanel(Board&,Box,const Car&,const Vehicle&,Colour,unsigned rear,bool v10=false);
} // namespace df::ui
