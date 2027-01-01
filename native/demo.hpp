#pragma once
#include "broadcast.hpp"
#include "five_race.hpp"

namespace df::ui {
enum class DemoCamera { free, alongside, feed };

struct Demo {
    std::shared_ptr<research::Exhibition> simulation;
    FreeCamera camera;
    DemoCamera cameraMode=DemoCamera::free;
    int countdown=360;
    std::optional<research::RaceResult> result;
};
inline Demo& demo(Front& f) {return f.state<Demo>("demo");}
void startDemo(Front&);
void demoKey(Front&,int key);
void lookFreeCamera(Front&,double dx,double dy);
void updateDemo(Front&,double dt);
void drawDemo(Front&,int width,int height);
void demoSound(Front&,double dt);
void demoResults(Front&);
}
