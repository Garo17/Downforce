#include "grid_walk_internal.hpp"
#include <iostream>

namespace {

using namespace df;
using namespace df::adelaide;
using namespace df::adelaide::grid;

void require(bool condition,const char* detail)
{
    if (!condition) throw std::runtime_error(detail);
}

bool closeVec(Vec a,Vec b)
{
    const auto d=a-b;
    return d.dot(d)<1.e-5f;
}

void checkCameras()
{
    std::vector<Car> cars(26);
    for (int i=0;i<26;++i) {
        cars[i].number=i+7;
        cars[i].x=16.f*i;
    }
    const Terrain ground;
    const Frame race{cars,0};
    View view;
    require(!gridCamera(race,view,ground,1280.f/768),"An inactive presentation changed the player camera.");
    struct Shot { double time; bool delayed; int driver; Vec relative; };
    constexpr Shot checks[]{
        {0,false,7,{4.4f,-3.3f,1.48f}}, {9.75,false,9,{13,5.9f,5.3f}},
        {12,false,9,{.74f,.78f,1.44f}}, {19.53,false,16,{-3.48f,2.18f,.86f}},
        {27.75,false,7,{2.21f,-1.06f,1.16f}}, {0,true,7,{.74f,.78f,1.44f}},
        {4.65,true,7,{-3.48f,2.18f,.86f}}, {8.35,true,7,{-7.1f,-4.5f,3.3f}},
    };
    for (const auto& test : checks) {
        view.gridTime=test.time;
        view.startDelay=test.delayed;
        Vec subject{};
        const auto camera=gridCamera(race,view,ground,1280.f/768,&subject);
        require(camera.has_value(),"Missing grid camera at a director cut.");
        require(closeVec(subject,{float(cars[test.driver-7].x),0,0}),"Grid camera followed the wrong car number.");
        require(closeVec(camera->eye,subject+test.relative),"Director cut used the wrong tripod position.");
        require(camera->matrix.m[1][2]>0 && camera->rays[5]>0,"Grid camera has an inverted vertical axis.");
    }
    cars.pop_back();
    require(!gridCamera(race,view,ground,1280.f/768),"Grid walk activated for an incomplete field.");
}

void checkGear()
{
    const auto first=board(0,false,poleNumber),second=board(5,false,poleNumber);
    require(first.toolCount==2 && second.toolCount==2,"Missing seconds board.");
    require(first.tools[1].model.axis(2).z>.99f && second.tools[1].model.axis(2).z<-.99f,
            "The seconds board must flip without releasing the handles.");
    const auto delay=board(0,true,stallNumber),exit=board(8.88,true,stallNumber);
    require(delay.tools[1].variant==1 && exit.tools[1].model.axis(2).z>.9f && exit.root.axis(3).y>4,
            "Delayed-start marshal did not carry the same sign off the track.");

    const auto arrival=starter(-5,3.92),seated=starter(5.2,3.92),withdrawn=starter(6.94,3.92);
    require(seated.toolCount==1 && seated.tools[0].kind==Gear::starter,"The rear mechanic lost the starter.");
    const auto tool=seated.tools[0].model;
    require(closeVec(point(seated.root,tool.axis(3)),{-1.488f,.102f,.275f}),
            "The starter shaft must stay seated under torque.");
    require(closeVec(seated.bones[leftHand].axis(3),point(tool,{-.174f,-.61f,.124f})) &&
            closeVec(seated.bones[rightHand].axis(3),point(tool,{.174f,-.61f,.124f})),
            "The starter operator's hands lost their tool grips.");
    require(arrival.root.axis(3).y>3.9f && withdrawn.tools[0].model.axis(3).z>.36f,
            "The operator must return from the verge and withdraw the tool.");

    for (bool front:{false,true}) for (int s:{-1,1}) {
        const auto fitted=blanket(front,s,0),rolled=blanket(front,s,4.82),carried=blanket(front,s,10);
        require(fitted.tools[0].variant==0 && rolled.tools[0].variant==56 &&
                carried.tools[0].model.axis(3).y<-3,"The warmer did not wrap, coil and clear its tyre.");
    }
}

} // namespace

int main() try {
    checkCameras();
    checkGear();
    std::cout<<"Adelaide grid cameras, board, shaft, hand grips and tyre warmers passed.\n";
    return 0;
} catch (const std::exception& failure) {
    std::cerr<<failure.what()<<'\n';
    return 1;
}
