#include "adelaide_body.hpp"
#include "adelaide_driver.hpp"
#include <cstring>
#include <tuple>

namespace df::graphics::adelaide_driver {
namespace {
constexpr unsigned armCount=4836, cloth=21*10*6+2*8*3;
constexpr unsigned bladeCount=228;
constexpr unsigned driverStart=396, suitCount=1920;
void require(bool ok)
{
    if (!ok) throw std::runtime_error("This Adelaide chassis has an unknown assembly layout.");
}
bool close(float a,float b) {return std::abs(a-b)<.00001f;}
bool marker(const Vertex& v,Vec p) {
    return close(v.position[0],p.x) && close(v.position[1],p.y) && close(v.position[2],p.z);
}
using State=std::tuple<int,int,int,int,bool,bool>;
State key(const coachwork::Damage& h) {
    return {h.front,h.rear,h.frontWing,h.rearWing,h.frontPanelLost,h.rearPanelLost};
}
void write(const Matrix& transform,GLint model) {
    gl::UniformMatrix4fv(model,1,GL_TRUE,transform.m[0]);
}
}

Layout Layout::read(std::span<const Vertex> data,int number)
{
    Layout result;
    auto& l=result;
    require(number>=7 && number<=32 && data.size()%3==0);
    l.total=unsigned(data.size());
    l.sigma=number==7;
    // Landmarks in the source recipes. Nose and wing tessellation differ
    // by constructor. A missing landmark must not detach the wrong part.
    auto find=[&](unsigned first,Vec position){
        for (unsigned i=first;i<l.total;i+=3) if (marker(data[i],position)) return i;
        throw std::runtime_error("Missing DF-89 landmark on car "+std::to_string(number));
    };
    l.wings=find(0,{.49f,-.315f,.491f});
    l.cover=find(l.wings,{-1.365f,-.127f,.288f});
    if (l.sigma) {
        l.rim=l.jacket=l.cover;
        l.left=l.right=l.blades=l.total;
    } else {
        l.jacket=find(l.wings,{-.151f,-.161f,.562f})+driverStart;
        l.rim=l.jacket+suitCount;
        l.blades=l.total-((number==9 || number==10)?2*bladeCount:0);
        require(l.blades>2*armCount);
        l.right=l.blades-armCount;
        l.left=l.right-armCount;
        require(l.wings<l.jacket && l.rim<l.cover && l.cover<l.left);
        require(marker(data[l.left+1],{-.054f,-.135f,.536f}) &&
                marker(data[l.right+1],{-.054f,.135f,.536f}));
    }
    return result;
}

void Assembly::load(std::span<const float> values,unsigned stride,int number)
{
    require(stride==10 && values.size()%stride==0);
    original.resize(values.size()/stride);
    std::memcpy(original.data(),values.data(),values.size_bytes());
    layout=Layout::read(original,number);
}

Vertices Assembly::panels(const coachwork::Damage& health) const
{
    using namespace coachwork;
    const auto& l=layout;
    coachwork::Mesh nose{coachwork::Part::frontWing},tail{coachwork::Part::rearWing},tub{coachwork::Part::chassis};
    for (unsigned i=0;i<l.wings;i+=3) {
        auto& piece=original[i].position[0]>0?nose:tail;
        piece.vertices.insert(piece.vertices.end(),original.begin()+i,original.begin()+i+3);
    }
    auto span=[&](unsigned begin,unsigned end) {
        tub.vertices.insert(tub.vertices.end(),original.begin()+begin,original.begin()+end);
    };
    span(l.wings,l.jacket);
    span(l.cover,l.left);
    Vertices combined;
    combined.reserve(l.left);
    for (const auto* part:{&nose,&tail,&tub}) {
        auto updated=coachwork::damaged(*part,health);
        combined.insert(combined.end(),updated.vertices.begin(),updated.vertices.end());
    }
    return combined;
}

namespace {
constexpr unsigned lastFingers=2*(10*12*6+2*10*3);
Vec place(const Matrix& m,Vec p) {return transform(m,p)+m.axis(3);}
float length(Vec p) {return std::sqrt(p.dot(p));}
float clip(float x) {return std::clamp(x,0.f,1.f);}
Vec blend(Vec a,Vec b,float t) {return a+(b-a)*t;}
Matrix segment(Vec a,Vec b,Vec from,Vec to) {
    auto m=armFrame(from,to)*transpose(armFrame(a,b));
    m.move(from-transform(m,a));return m;
}

void joint(Assembly::Pose& result,std::span<const Vertex> arm,int i,float angle,
           const Car& car,Gesture gesture,bool paddles)
{
    const auto& motion=car.driverMotion.shift;
    const float sign=i==1?1.f:-1.f;
    const Vec a{.009f,.128f*sign,.556f},b{.189f,.142f*sign,.455f},c{.317f,.129f*sign,.537f};
    const auto first=length(b-a),second=length(c-b);
    auto& hand=result.hands[i];
    hand=result.wheel;
    auto pole=b-a;
    const auto shift=i==1 && !paddles?motion.reach():0.f;
    const auto lift=i==0?gesture.weight:0.f;
    if (lift>0) {
        hand=gesture.kind==Gesture::peel ? tearoffHand(hand,{.349f,-.105f,.612f},gesture)
                                        : raisedHand(hand,c,gesture,a,first+second);
        pole=pole+Vec{-.03f,-.17f,.035f}*lift;
    } else if (shift>0) {
        const Vec palm{.370f,.125f,.577f},lever{.310f+motion.lever(car.gear)*.024f,.148f,.490f};
        const auto grip=blend(place(hand,palm),lever,shift);
        hand=Matrix::rotate(0,.43f*shift)*wheelTurn(angle*(1-shift));
        hand.move(grip-transform(hand,palm));
        pole=blend(pole,Vec{0,-.048f,-.129f},shift);
    }
    auto& vertices=result.sleeve[i];
    vertices.clear();
    if (!angle && !lift && !shift) return;
    const auto wrist=place(hand,c);
    const auto elbow=elbowFor(a,wrist,first,second,pole);
    const auto upper=segment(a,b,a,elbow),lower=segment(b,c,elbow,wrist);
    // The first 21 strips are ten-sided sleeve rings, followed by their
    // two end caps. Shared corners always use the same bend weight.
    vertices.assign(arm.begin(),arm.begin()+cloth);
    for (unsigned k=0;k<cloth;++k) {
        auto& v=vertices[k];
        const auto j=k%6;
        const float section=k>=cloth-48?(k<cloth-24?0.f:21.f):
            float(k/60+unsigned(i==0 ? (j==0||j==3||j==4) : (j==2||j==4||j==5)));
        const auto shoulder=clip(section*.5f),bend=clip((section-6)*.25f),cuff=clip((section-15)*.5f);
        const auto interpolate=[&](Vec p,auto apply) {
            const auto sleeve=blend(p,apply(upper,p),shoulder);
            return blend(blend(sleeve,apply(lower,p),bend),apply(hand,p),cuff);
        };
        v.position=components(interpolate(asVec(v.position),place));
        v.normal=components(unit(interpolate(asVec(v.normal),transform)));
    }
}

unsigned station(unsigned vertex,unsigned sides,unsigned strips,bool left)
{
    if (vertex>=sides*strips*6) return vertex<sides*strips*6+(sides-2)*3?0:strips;
    const auto j=vertex%6;
    return vertex/(sides*6)+unsigned(left?(j==0||j==3||j==4):(j==2||j==4||j==5));
}

void pull(Assembly::Pose& result,std::span<const Vertex> arm,int i,const Car& car,bool busy)
{
    const auto& motion=car.driverMotion.shift;
    const float sign=i?1.f:-1.f;
    const float d=motion.paddle(i),reach=busy?0:motion.finger(i);
    static const auto tilt=std::atan2(.050f,.112f);
    const auto wheelRotation=[&](float theta){
        return Matrix::rotate(0,-tilt)*Matrix::rotate(theta,0)*Matrix::rotate(0,tilt);
    };
    const Vec pivot=Vec{.370f,sign*.032f,.577f}+Vec{std::cos(tilt),0,std::sin(tilt)}*.039f;
    result.blades[i]=about(wheelRotation(sign*.20f*d),pivot);
    auto& tips=result.fingers[i];
    tips.clear();
    if (busy || (reach<=0 && d<=0)) return;
    tips.assign(arm.end()-lastFingers,arm.end());
    // Eleven cross sections on each of the index and middle fingers.
    // Preserve every phalanx length while opening, curling and pulling.
    constexpr float ready[]{0,0,-16,-24,-32,-36,-45,-59,-82,-92};
    constexpr float curl[]{0,0,0,0,0,6,12,12,12,12};
    constexpr float squeeze[]{0,0,5,12,18,22,22,20,14,8};
    const float open=4*reach*(1-reach);
    const float rise=8*reach*std::max(0.f,1-2*reach);
    for (unsigned finger=0;finger<2;++finger) {
        auto section=std::span(tips).subspan(finger*(lastFingers/2),lastFingers/2);
        Vec centre[11]{},target[11]{};
        Matrix orientation[11];
        float angles[10]{};
        for (unsigned ring=0;ring<11;++ring) {
            const auto offset=ring==10?(9*72+(i?2u:0u)):ring*72+1;
            for (unsigned j=0;j<12;++j)
                centre[ring]=centre[ring]+asVec(section[offset+j*6].position)*(1.f/12);
        }
        target[0]=centre[0];
        for (int j=0;j<10;++j) {
            const float a=ready[j]-(finger && j>=2?.25f:0.f);
            const float degrees=d>0?a+d*squeeze[j]:reach*a+open*((j<2?0.f:-50.f)-.5f*a)+rise*rise*curl[j];
            angles[j]=-sign*degrees*(std::numbers::pi_v<float>/180);
            target[j+1]=target[j]+transform(wheelRotation(angles[j]),centre[j+1]-centre[j]);
        }
        for (int j=0;j<=10;++j) {
            const auto angle=.5f*(angles[std::max(0,j-1)]+angles[std::min(j,9)]);
            orientation[j]=wheelRotation(angle);
            orientation[j].move(target[j]-transform(orientation[j],centre[j]));
        }
        for (unsigned k=0;k<section.size();++k) {
            auto& vertex=section[k];
            auto& local=orientation[station(k,12,10,!i)];
            vertex.position=components(place(local,asVec(vertex.position)));
            vertex.normal=components(transform(local,asVec(vertex.normal)));
        }
    }
}
}

void Assembly::pose(Pose& result,const Car& car,Gesture action) const
{
    if (layout.sigma) return;
    const float angle=rimAngle(car);
    result.wheel=wheelTurn(angle);
    const bool paddles=layout.blades!=layout.total;
    for (int i=0;i<2;++i) {
        auto arm=std::span(original).subspan(i?layout.right:layout.left,armCount);
        joint(result,arm,i,angle,car,action,paddles);
        if (paddles) pull(result,arm,i,car,!i && action.weight>0);
    }
}

void Body::draw(const Mesh& shell,GLint model,const Matrix& body,const Car& car,
                const coachwork::Damage& damage,Gesture gesture,bool occupied)
{
    auto& l=shape.layout;
    if (dirty) {
        if (key(state)!=key(damage)) {
            state=damage;
            changed=key(state)!=State{};
            if (changed) repaired.upload(shape.panels(state));
        }
        if (!occupied && !l.sigma) movement.wheel=wheelTurn(rimAngle(car));
        if (occupied && !l.sigma) {
            shape.pose(movement,car,gesture);
            for (int i=0;i<2;++i) {
                sleeve[i].upload(movement.sleeve[i],true);
                fingers[i].upload(movement.fingers[i],true);
            }
        }
        dirty=false;
    }
    if (l.sigma) {if (changed) repaired.draw();else shell.draw();return;}
    const auto range=[&](unsigned first,unsigned end) {
        gl::BindVertexArray(shell.vao);
        shell.range(first,end-first);
    };
    if (changed) {
        repaired.draw();
        if (occupied) range(l.jacket,l.rim);
    } else {
        range(0,occupied?l.rim:l.jacket);
        range(l.cover,l.left);
    }
    write(body*movement.wheel,model);
    range(l.rim,l.cover);
    if (!occupied) return;
    for (int i=0;i<2;++i) {
        const auto start=i?l.right:l.left;
        write(body,model);
        if (sleeve[i].count) sleeve[i].draw();
        else range(start,start+cloth);
        write(body*movement.hands[i],model);
        range(start+cloth,start+armCount-unsigned(movement.fingers[i].size()));
        if (fingers[i].count) fingers[i].draw();
        if (l.blades<l.total) {
            const auto blade=l.blades+i*bladeCount;
            write(body*movement.wheel,model);
            range(blade,blade+60);
            write(body*movement.wheel*movement.blades[i],model);
            range(blade+60,blade+bladeCount);
        }
    }
}
} // namespace df::graphics::adelaide_driver
