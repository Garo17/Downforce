#pragma once

#include "adelaide_tv.hpp"
#include "personnel_internal.hpp"

#include <map>

namespace df::tv::scene {

using personnel::detail::Builder;
using personnel::detail::at;
using personnel::detail::blend;
using personnel::detail::cross;
using personnel::detail::face;
using personnel::detail::norm;
using personnel::detail::point;
using personnel::detail::unit;
using personnel::detail::xyz;

constexpr unsigned black=0x161920, graphite=0x282f36, steel=0x61717d, sand=0xe8d7b5;
constexpr unsigned navy=0x182740, blue=0x1c4381, cream=0xfff2d7, white=0xf6f4e9;
constexpr unsigned red=0xdb352c, gold=0xffca56, cyan=0x8ce8e9, mint=0x78edac, wood=0x815139;

struct Team {std::string_view name,code;unsigned base,trim;};
const Team& team(int number);

inline void combine(Builder& mesh,const Builder& part,const Matrix& place)
{
    personnel::append(mesh.data,part.data,place);
}

inline void panel(Builder& m,Vec position,double width,double height,unsigned colour,float polish=.1f)
{
    m.box(position,xyz(width,.003,height),colour,polish);
}

// A small period display alphabet. In-world text shares the surface lighting.
void label(Builder& m,std::string_view text,Vec centre,double height,unsigned paint,bool light=false);
void checks(Builder& m,Vec centre,int columns,double size,unsigned even,unsigned odd);
void sign(Builder& m,Vec centre,double width,double height,std::string_view subtitle);
void chair(Builder& m,Vec position,bool front=true);
void deskMic(Builder& m,Vec position);

Builder room(Channel channel,bool japan);
void dress(Builder& mesh,const Frame& frame);

struct Outfit {
    unsigned coat,trousers,trim,skin,hair;
    bool headset=false,vest=false,tie=false,moustache=false,cap=false,longHair=false,glasses=false;
    std::string_view mark;
    double scale=1.,breadth=1.;
    auto operator<=>(const Outfit&) const = default;
};

class Cast {
public:
    void draw(Builder& mesh,const Frame& frame);
private:
    struct Person {Builder torso,head;};
    std::map<Outfit,Person> costumes_;
    void actor(Builder& mesh,Vec stance,double yaw,const Outfit& outfit,double time,bool sitting,
               Vec left,Vec right,double look,double nod,float mouth,double phase=0);
    void pit(Builder& mesh,const Frame& frame);
    void booth(Builder& mesh,const Frame& frame);
    void control(Builder& mesh,const Frame& frame);
    void press(Builder& mesh,const Frame& frame);
};

} // namespace df::tv::scene
