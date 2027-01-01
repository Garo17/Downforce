#include "window.hpp"
#include "adelaide_body.hpp"
#include "adelaide_driver_controls.hpp"
#include "adelaide_visor.hpp"
#include "export_models.hpp"
#include <iostream>
#include <map>

namespace {
using namespace df;
using namespace df::graphics;
using namespace df::graphics::adelaide_driver;
void check(bool value,const char* why) {if (!value) throw std::runtime_error(why);}
float length(Vec v) {return std::sqrt(v.dot(v));}
Vec toWorld(const Matrix& m,Vec p) {return transform(m,p)+m.axis(3);}
void exposure()
{
    using namespace df::adelaide;
    Visor lens{};
    Grime paint{};
    DriverExposure e;
    e.dt=tickSeconds;
    e.speed=52;
    e.metres=e.speed*e.dt;
    e.freeHand=false;
    e.looseLeft=1;
    e.wet=.65;
    e.pickup=.2;e.slip=.05;
    for (int i=0;i<20000;++i) {paint.advance(e);lens.advance(e);}
    check(paint.left>paint.right && paint.left<1 && paint.right>0 && paint.wheels>paint.rubber,"Road spray sides");
    check(!lens.phase && lens.dirt==1 && lens.rubber==1,"Premature film release");
    e.freeHand=true;
    for (auto property:{&DriverExposure::steer,&DriverExposure::yaw,&DriverExposure::lateralG,&DriverExposure::brake}) {
        e.*property=.8;lens.advance(e);e.*property=0;
        check(lens.phase==0,"Changing visor under load");
    }
    for (int i=1;i<=3;++i) {
        for (int n=0;n<20000 && !lens.phase;++n) lens.advance(e);
        check(lens.phase>0 && lens.phase<.01,"Failed to begin film removal");
        int steps=1;
        while (lens.phase>0 && steps<160) {
            auto old=lens;
            lens.advance(e);
            ++steps;
            if (old.phase>=Visor::pinch && lens.phase<Visor::release && lens.phase)
                check(old.dirt==lens.dirt && old.rubber==lens.rubber,"Detached spots were repainted");
            if (old.phase<Visor::release && lens.phase>=Visor::release)
                check(lens.layer==i && lens.discardedDirt==old.dirt && lens.discardedRubber==old.rubber &&
                      lens.dirt<.01 && lens.rubber<.01,"Lost film during release");
        }
        check(steps>=144 && steps<=145 && lens.layer==i && !lens.discardedDirt && !lens.discardedRubber,
              "Tear-off did not last 1.20 s");
    }
    for (int i=0;i<24000;++i) lens.advance(e);
    check(!lens.phase && lens.layer==3 && lens.dirt==1,"Unlimited visor supply");
    lens.phase=.1;lens.advance(e);
    check(!lens.phase,"Incompatible fourth film in imported race");
    DriverMotion d;
    d.contact(10);d.contact(13.999);
    check(d.lastProtest==10,"Contact cooldown");
    d.contact(14);check(d.lastProtest==14,"Contact rearm");
}
void films()
{
    for (int shell=0;shell<3;++shell) {
        auto fitted=Films::sheet(shell);
        for (int i=34;i<100;++i) {
            const auto sheet=Films::peel(fitted,shell,i*.01f);
            for (int j=1;j<int(sheet.size());++j) {
                if (j%Films::columns==0) continue;
                auto delta=[j](const Films::Sheet& s){return length(asVec(s[j].position)-asVec(s[j-1].position));};
                check(std::abs(delta(sheet)-delta(fitted))<.000002f,"Visor strip stretched in flight");
            }
        }
    }
    for (float aspect:{1.25f,1.6666667f,1.92f}) for (float roll:{-.35f,.04f,.32f}) {
        const auto eye=eyePose({.015f,.007f,roll*.03f,.002f});
        Camera c;
        c.eye=eye.axis(3);c.forward=eye.axis(0);
        c.project(eye.axis(1),eye.axis(2),.99f,aspect,1.324f*.6f*aspect-1,.12f);
        for (float phase:{.34f,.45f,.52f,.62f}) {
            Matrix hand;
            liftFilm(hand,c.matrix,phase,roll,-.4f);
            const auto p=toWorld(hand,{.005f,-.019f,.021f});
            auto point=[&](int row){
                const auto* m=c.matrix.m[row];return m[0]*p.x+m[1]*p.y+m[2]*p.z+m[3];
            };
            const float u=(1+point(0)/point(3))*.5f,v=(1+point(1)/point(3))*.5f;
            check(std::abs(u-(.15f-.135f*peeled(phase)))<.00001f &&
                  std::abs(v-(.24f+.03f*peeled(phase)))<.00001f,"Hand missed cockpit tab");
            for (auto pad:{Vec{.387f,-.116f,.603f},Vec{.349f,-.105f,.612f}}) {
                const auto pull=tearoff(tabs[pad.x>.37f?2:1],phase);
                check(length(toWorld(tearoffHand(wheelTurn(roll),pad,pull),pad)-pull.tab)<1.e-6f,"Hand missed shell tab");
            }
        }
    }
}
void seams(std::span<const Vertex> base,const Vertices& bent) {
    check(base.size()==bent.size() && !base.empty(),"Lost sleeve or fingers");
    std::map<coachwork::Point,Vec> positions;
    bool moved=false;
    for (size_t i=0;i<base.size();++i) {
        auto p=asVec(bent[i].position);
        const auto [it,first]=positions.emplace(base[i].position,p);
        if (!first) check(length(it->second-p)<.00001f,"Shared arm vertex split");
        moved|=length(p-asVec(base[i].position))>.0002f;
    }
    check(moved,"Arm stayed in rest pose");
}
void bodies(const std::filesystem::path& recipes)
{
    asset_export::ModelSource cars(recipes/"cars.npz");
    for (int number=7;number<=32;++number) {
        auto parts=cars.at("car"+std::to_string(number)+"_parts").values<int>();
        auto model=cars.model(parts.at(0));
        Assembly body;
        body.load(model.vertices,10,number);
        const auto& l=body.layout;
        check(!body.panels({1,-2,1,-2,false,false}).empty(),"Empty damaged car");
        if (l.sigma) continue;
        Car car;car.rim=33;car.number=number;
        const bool blades=number==9 || number==10;
        for (int i=0;i<2;++i) {
            car.driverMotion.shift.changed(3,i?4:2,blades);
            car.driverMotion.shift.advance(.052f,i?4:2,true);
            Assembly::Pose p;
            body.pose(p,car,{});
            auto arm=std::span(body.original).subspan(i?l.right:l.left,l.right-l.left);
            seams(arm.first(p.sleeve[i].size()),p.sleeve[i]);
            if (blades) {
                seams(arm.last(p.fingers[i].size()),p.fingers[i]);
                check(std::abs(p.blades[i].m[0][1])>.10f,"Paddle is not turning");
            }
        }
        Assembly::Pose p;
        const auto peel=tearoff(tabs[1],.49f);
        body.pose(p,car,peel);
        check(length(toWorld(p.hands[0],{.349f,-.105f,.612f})-peel.tab)<1.e-6f,"Lost the film tab");
    }
}
}
int wmain(int argc,wchar_t** argv) try {
    check(argc==2,"Expected Adelaide source data");
    exposure();films();bodies(argv[1]);
    std::cout<<"26 bodies, both paddle hands, 3 helmet fits, cockpit projection, dirt and 3 tear-offs passed.\n";
    return 0;
} catch (const std::exception& error) {
    std::cerr<<error.what()<<'\n';return 1;
}
