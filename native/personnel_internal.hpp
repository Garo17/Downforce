#pragma once

#include "personnel.hpp"
#include "live.hpp"

#include <cmath>
#include <initializer_list>
#include <numbers>

namespace df::personnel::detail {

constexpr double pi = std::numbers::pi, tau = 2 * pi;
constexpr unsigned ink = 0x141C2B, white = 0xFFF6DE, metal = 0xB2BBC5;
constexpr unsigned red = 0xD8271B, navy = 0x23334A, gold = 0xFFB815;
constexpr unsigned rubber = 0x22252D, glass = 0x294655, steel = 0x64727D;
constexpr double strideLength = 1.52;

inline Vec xyz(double x, double y, double z = 0) {return {float(x), float(y), float(z)};}
inline Vec xyz(CircuitPoint p, double z = 0) {return xyz(p.x, p.y, z);}
inline CircuitPoint xy(Vec p) {return {p.x, p.y};}
inline Vec cross(Vec a, Vec b) {return {a.y*b.z-a.z*b.y, a.z*b.x-a.x*b.z, a.x*b.y-a.y*b.x};}
inline double norm(Vec p) {return std::sqrt(p.dot(p));}
inline Vec unit(Vec p) {const double n=norm(p);return n>1e-10 ? p*float(1/n) : Vec{};}
inline Vec blend(Vec a, Vec b, double t) {return a+(b-a)*float(t);}
inline Vec origin(const Matrix& a) {return {a.m[0][3],a.m[1][3],a.m[2][3]};}
inline Vec direction(const Matrix& a, Vec p) {return a.axis(0)*p.x+a.axis(1)*p.y+a.axis(2)*p.z;}
inline Vec point(const Matrix& a, Vec p) {return origin(a)+direction(a,p);}
inline Vec inverse(const Matrix& a, Vec p)
{
    const auto d=p-origin(a);
    return {d.dot(a.axis(0)),d.dot(a.axis(1)),d.dot(a.axis(2))};
}
inline double fraction(double x) {return std::clamp(x,0.,1.);}
inline double ease(double t, double from, double to)
{
    const auto u=fraction((t-from)/(to-from));
    return u*u*(3-2*u);
}
inline double cycle(double t) {return t-std::floor(t);}
inline double face(Vec v) {return std::atan2(-v.x,v.y);}
inline double yaw(CircuitPoint d) {return std::atan2(d.y,d.x);}
inline double heading(const Matrix& model) {return std::atan2(model.m[1][0],model.m[0][0]);}
inline double turn(double a,double b,double t) {return a+std::remainder(b-a,tau)*t;}
inline Matrix at(Vec position, double yaw = 0, double pitch = 0, double bank = 0)
{
    Matrix model=Matrix::rotate(float(yaw),float(pitch),float(bank));
    model.move(position);
    return model;
}
inline Matrix pivot(Vec joint, double yaw, double pitch = 0, double bank = 0, double heading = 0)
{
    auto model=at({},heading+yaw,pitch,bank)*at({},-heading);
    model.move(joint-direction(model,joint));
    return model;
}
inline Matrix basis(Vec x, Vec y, Vec z, Vec p)
{
    return {{{x.x,y.x,z.x,p.x},{x.y,y.y,z.y,p.y},{x.z,y.z,z.z,p.z},{0,0,0,1}}};
}
// Longitudinal parts (limbs, cable and strapping) extend along their +Y axis.
Matrix bone(Vec from, Vec to, double length, Vec across = {1,0,0});

struct Builder {
    std::vector<Vertex> data;
    void face(unsigned paint,std::span<const Vec> points,float shine=.09f);
    void face(unsigned paint,std::initializer_list<Vec> points,float shine=.09f)
    {
        face(paint,std::span(points),shine);
    }
    void box(Vec centre,Vec size,unsigned paint,float shine=.09f);
    void rod(Vec from,Vec to,double radius,unsigned paint,int sides=8,float shine=.35f,bool caps=true);
    void ball(Vec centre,Vec radius,unsigned paint,int around=12,int rows=6,float shine=.09f);
    struct Ring { std::vector<Vec> points;unsigned paint; };
    struct Limb { double along,radius;unsigned paint; };
    void loft(std::span<const Ring> rings,float shine=.09f);
    void limb(Vec from,Vec to,std::initializer_list<Limb> rows,int sides=9);
};

inline constexpr unsigned figuresPerRole=8;
// The archived summer rigs have one entry per team, job and articulated part.
inline constexpr unsigned garageBase=65536, rigParts=14, garageProps=garageBase+13*15*rigParts;
inline constexpr double shin=.425, thigh=.435, upperArm=.32, forearm=.36;
enum class Outfit : unsigned { marshal, fire, recovery, doctor, medic, patient, wheel, pit, extraction,
                               catCrew, schoolCrew, maidCrew, count };
unsigned variant(Outfit outfit,unsigned detail=0);

struct Stage {
    const Race& race;
    const Circuit& track;
    double now;
    Frame& frame;
    const Floor& floor;
    const View& view;
    bool visible(Vec p,double margin=0) const;
    double ground(CircuitPoint p) const;
    Vec ground(CircuitPoint p,double offset) const {return xyz(p,ground(p)+offset);}
    void push(Part part,unsigned v,const Matrix& model,Role role,unsigned subject) const
    {
        frame.instances.push_back({{part,v},model,role,subject});
    }
};

// A research race has its own incident judge and no GP1 race director.
// The mechanics use only the surface, physical car and service clock.
struct Scene : Stage {
    const Live& live;
    Scene(const Race& raceValue,const Live& control,const Circuit& circuit,double clock,
          Frame& out,const Floor& level,const View& camera)
        :Stage{raceValue,circuit,clock,out,level,camera},live(control) {}
};

// The visible terrain is the lower road at a crossover. Keep the response
// vehicles, paramedics and parked chassis together on the dispatch level.
struct ResponseScene {
    Floor floor;
    Scene scene;
    ResponseScene(const Scene& s,double station)
        : scene(s.race,s.live,s.track,s.now,s.frame,floor,s.view) {
        const auto& track=s.track;
        if (!track.originalSuzuka() || std::abs(std::remainder(station-4773.,5859.))>85) {
            floor=s.floor;
            return;
        }
        const auto levels=track.surveyHeight();
        const int n=int(levels.size());
        const double height=levels[(int(std::round(station))%n+n)%n];
        floor=[&track,height](double x,double y){return track.drivingHeight(x,y,height);};
    }
    ResponseScene(const ResponseScene&)=delete;
};

struct Actor {
    Vec hip;
    double lean=0, yaw=0, pitch=0, twist=0;
    std::array<Matrix,2> boots;
    std::array<Vec,2> hands;
    std::array<std::optional<Matrix>,2> wrists{};
    std::array<std::optional<Vec>,2> elbows{};
    double breadth=1;
};
struct Step {double forward,pitch,rise;};
Step stride(double gait);
Matrix foot(int side,double gait,double walk);
Actor walking(double distance,double walk,double bend=0);
void actor(const Stage&,const Matrix&,const Actor&,Outfit,unsigned face,Role,unsigned subject,int garageJob=-1);

void cast(const Scene&);
void garageActivity(const Stage&);
void garageEquipment(std::map<Model,std::vector<Vertex>>&);
void responders(const Scene&);
void medical(const Scene&);
double workerFloor(std::span<const Instance> body);
void recoveries(const Scene&);
void equipment(std::map<Model,std::vector<Vertex>>&);
void responseEquipment(std::map<Model,std::vector<Vertex>>&);

} // namespace df::personnel::detail
