#pragma once

#include "world.hpp"

namespace df::graphics {

// Translation and both rotors share the session clock, including mirrors.
class BroadcastAircraft {
public:
    void follow(Frame race,int focus,const Terrain& terrain,double time);
    Camera camera(Frame race,const View& view,float aspect,bool alongside) const;
    void draw(const Program& scene,const Camera& camera);
    Vec location() const {return body_.axis(3);}
    bool following(const Race& race) const {return source_==&race;}

private:
    const Race* source_=nullptr;
    double time_=0,bearing_=0,yaw_=0,bank_=0,speed_=0;
    Vec centre_{},last_{};
    Matrix body_,lens_;
    Geometry cabin_,windows_,mainRotor_,tailRotor_,gimbal_;
    void upload();
};

}
