#include "coachwork_internal.hpp"

#include <stdexcept>

namespace df::coachwork {
using namespace detail;

namespace {

constexpr std::array<Vec, 15> stations{{
    {-.31,.257,.21},{-.19,.343,.28},{-.11,.346,.28},{0,.350,.28},{.30,.361,.28},
    {.40,.367,.28},{.54,.354,.268},{.61,.348,.263},{.76,.335,.25},{1.18,.302,.214},
    {1.62,.282,.193},{2.00,.258,.166},{2.22,.236,.15},{2.33,.193,.123},{2.40,.127,.091},
}};
constexpr std::array<double,8> opening{0,.12,.195,.219,.219,.202,.154,.071};
constexpr std::array<Colour,6> palette{0x087562,0x8e44ab,0xf9880d,0x556774,0xeb3924,0x245dbb};

std::pair<Vec,Vec> sectionAt(double x)
{
    auto end = std::lower_bound(stations.begin()+1, stations.end(), x,
                               [](Vec p, double at) { return p.x < at; });
    if (end == stations.end()) throw std::invalid_argument("Outside DF-01 nose.");
    return {*(end-1),*end};
}

Surface shell(double x, double angle, double lift = 0)
{
    const auto [a,b] = sectionAt(x);
    const auto slope = (b-a) / (b.x-a.x);
    const auto width = a + slope*(x-a.x);
    const double s = std::sin(angle), c = std::cos(angle);
    return {{x,width.y*s,.32+width.z*c+lift},
            Vec{-(s*s*slope.y/width.y+c*c*slope.z/width.z),s/width.y,c/width.z}.unit()};
}

Surface skin(double x, double y, double lift)
{
    const auto [a,b] = sectionAt(x);
    const double w = a.y + (b.y-a.y)*(x-a.x)/(b.x-a.x);
    return shell(x,std::asin(y/w),lift);
}

void paint(Builder& mesh, int number)
{
    if (number == 9 || number == 10) {
        for (const auto [a,b] : {std::array{1.87,1.915},std::array{1.945,2.084}}) {
            auto chevron = [](double x, int i) {
                const double angle = i*pi/24;
                return shell(x+.115*(1-std::abs(std::sin(angle))),angle,.003);
            };
            for (int i = -12; i < 12; ++i)
                mesh.surface(number == 9 ? 0xffce37 : cream,
                             {chevron(a,i),chevron(b,i),chevron(b,i+1),chevron(a,i+1)}, .42);
        }
    } else {
        struct Band { double centre, half; Colour colour; };
        std::vector<Band> bands;
        if (number == 7 || number == 8) {
            const Colour centre = number == 7 ? cream : gold, edge = number == 7 ? gold : cream;
            bands = {{0,.064,centre},{.083,.008,edge},{-.083,.008,edge}};
        } else if (number == 11) bands = {{0,.074,cream}};
        else bands = {{-.052,.036,cream},{.052,.036,cream}};
        double x = .63;
        for (auto p = stations.begin()+8; p != stations.end(); ++p) {
            for (const auto [centre,w,colour] : bands) {
                const int steps = w > .03 ? 6 : 1;
                for (int i = 0; i < steps; ++i) {
                    const double a = centre-w+2*i*w/steps, b = a+2*w/steps;
                    mesh.surface(colour,{skin(x,a,.003),skin(p->x,a,.003),
                                         skin(p->x,b,.003),skin(x,b,.003)},.42);
                }
            }
            x = p->x;
        }
    }
    roundel(mesh, number, skin);
    for (const int side : {-1,1}) {
        auto flank = [=](double u, double v, double z) {
            const double theta = side*(pi/2-.115-std::asin((u-1.033)*.79/.28));
            auto surface = shell(.236+v*side*.82,theta);
            surface.point.y += side*z;
            return surface;
        };
        roundel(mesh, number, flank, .42, true);
    }
}

void body(Builder& mesh, int number, Colour colour)
{
    std::array<std::array<Surface,13>,2> previous{};
    std::array<std::array<Vec,7>,2> cut{};
    for (std::size_t i = 0; i < stations.size(); ++i) {
        const auto station = stations[i];
        const double edge = i < opening.size() ? std::asin(opening[i]/station.y) : 0;
        std::array<std::array<Surface,13>,2> ring{};
        for (int side = 0; side < 2; ++side) {
            const int sign = 2*side-1;
            auto& section = ring[side];
            const auto& last = previous[side];
            for (int j = 0; j <= 12; ++j)
                section[j] = shell(station.x,sign*(edge+(pi-edge)*j/12));
            if (i)
                for (int j = 0; j < 12; ++j)
                    mesh.surface(colour,{last[j],section[j],section[j+1],last[j+1]},.65);
            if (i && i < opening.size()) cut[side][i-1] = section.front().point;
        }
        if (!i || i+1 == stations.size()) {
            std::vector<Vec> cap;
            for (const auto& p : ring[1]) cap.push_back(p.point);
            for (int j = 11; j > 0; --j) cap.push_back(ring[0][j].point);
            if (i) std::reverse(cap.begin(),cap.end());
            mesh.face(i ? ink : steel,cap);
        }
        previous = ring;
    }
    mesh.face(colour,{{-.31,0,.53},cut[0].front(),cut[1].front()});
    mesh.face(colour,{{.76,0,.57},cut[1].back(),cut[0].back()});
    std::vector<Vec> rim(cut[0].begin(),cut[0].end()), floor;
    rim.insert(rim.end(),cut[1].rbegin(),cut[1].rend());
    floor.reserve(rim.size());
    for (const auto p : rim) floor.push_back({p.x,p.y,.35});
    for (std::size_t i = 0; i < rim.size(); ++i) {
        const auto j = (i+1)%rim.size();
        mesh.face(black,{rim[i],rim[j],floor[j],floor[i]});
        mesh.rod(rim[i],rim[j],.022,leather);
    }
    mesh.face(black,floor,.1);
    for (int j = -3; j <= 3; ++j)
        mesh.rod({2.401,.026*j,.262},{2.401,.026*j,.378},.005,steel,4);
    constexpr std::array angles{.43,.56,.70,.84};
    for (const int side : {-1,1}) {
        for (int i = 0; i < 6; ++i) {
            const double x = 1.49+.049*i;
            for (std::size_t a = 0; a+1 < angles.size(); ++a) {
                const double p = side*angles[a], q = side*angles[a+1];
                mesh.surface(ink,{shell(x,p,.002),shell(x+.025,p,.002),
                                  shell(x+.025,q,.002),shell(x,q,.002)},.1);
            }
        }
    }
    paint(mesh,number);
}

void cockpit(Builder& mesh)
{
    for (const int s : {-1,1}) {
        mesh.rod({.49,.25*s,.488},{.395,.434*s,.61},.014,chrome);
        mesh.ball({.395,.43*s,.615},{.049,.074,.04},chrome);
        mesh.ball({.362,.43*s,.615},{.02,.064,.032},0x435d63);
        mesh.rod({-.21,.189*s,.44},{-.19,.133*s,.811},.026);
        mesh.rod({-.51,.073*s,.43},{-.19,.133*s,.811},.018,steel);
        mesh.rod({-.19,.133*s,.811},{-.19,.064*s,.873},.026);
    }
    mesh.rod({-.19,-.064,.873},{-.19,.064,.873},.026);
    mesh.box({.02,0,.465},{.23,.325,.20},0x32231c);
    mesh.rod({.58,0,.46},{.375,0,.58},.024,steel);
}

Mesh steering()
{
    Builder mesh(Part::steering,{.373,0,.58});
    std::array<Vec,14> wheel{};
    const auto angles = circle(int(wheel.size()));
    for (std::size_t i = 0; i < wheel.size(); ++i) {
        const auto [c,s] = angles[i];
        wheel[i] = {.373-.042*c,.122*s,.58+.109*c};
    }
    for (std::size_t i = 0; i < wheel.size(); ++i)
        mesh.rod(wheel[i],wheel[(i+1)%wheel.size()],.014,leather,5);
    mesh.rod({.375,-.12,.58},{.375,.12,.58},.013);
    auto result = mesh.finish();
    result.axis = Vec{.109,0,.042}.unit().point();
    return result;
}

void engine(Builder& mesh)
{
    mesh.box({-.678,0,.344},{.821,.478,.362},gunmetal);
    mesh.box({-.658,0,.53},{.814,.108,.088},steel);
    mesh.box({-1.31,0,.308},{.464,.27,.208},steel);
    for (int j = 0; j < 5; ++j)
        mesh.box({-1.44+.078*j,0,.323},{.029,.304,.216},nickel);
    mesh.box({-1.546,0,.31},{.033,.285,.224},gunmetal);
    for (double y : {-.107,.107})
        for (double z : {.24,.377}) mesh.rod({-1.57,y,z},{-1.55,y,z},.013,chrome,6,.65,true);
    for (double z : {.24,.387}) mesh.box({-1.57,0,z},{.015,.149,.015},nickel);
    mesh.rod({-1.588,0,.314},{-1.55,0,.314},.064,chrome,14,.65,true);
    mesh.rod({-1.59,0,.314},{-1.583,0,.314},.057,black,14,.65,true);
    mesh.ball({-1.59,0,.314},{.021,.049,.049},0xdc3322,.45,12,5);
    constexpr struct { double z,r,h,t; Colour colour; } trumpet[] = {
        {.542,.034,.627,.055,chrome}, {.627,.055,.636,.041,cream}, {.636,.041,.578,.029,0x342e22},
    };
    const auto angles = circle(10);
    for (const int side : {-1,1}) {
        mesh.box({-.655,.152*side,.502},{.76,.184,.082},ink);
        mesh.rod({-1,.239*side,.543},{-.29,.239*side,.543},.012,gold);
        mesh.rod({-.42,.29*side,.26},{-1.22,.16*side,.22},.035);
        for (int j = 0; j < 6; ++j) {
            const double x = -.36-j*.118, y = side*.151;
            for (std::size_t i = 0; i < angles.size(); ++i) {
                const auto [a,b] = angles[(i+angles.size()-1)%angles.size()];
                const auto [u,v] = angles[i];
                for (const auto [z,r,h,t,colour] : trumpet)
                    mesh.face(colour,{{x+a*r,y+b*r,z},{x+u*r,y+v*r,z},
                                      {x+u*t,y+v*t,h},{x+a*t,y+b*t,h}},.67);
            }
            mesh.rod({x,y,.54},{x,y,.581},.031,black,8,.65,true);
            mesh.rod({x,.115*side,.547},{-.643,.015*side,.576},.008,0xc45025,4);
            const double e = (.44-j*.036)*side;
            const std::array<Vec,5> path{{{x,.20*side,.481},{x-.031,e*.89,.437},
                {x-.08,e,.36},{x-.19,e,.35},{-1.19,side*(j<3?.368:.274),.33}}};
            for (std::size_t i = 1; i < path.size(); ++i)
                mesh.rod(path[i-1],path[i],.03,0xd4c7b1,7);
        }
        for (double y : {.368*side,.274*side}) {
            mesh.rod({-1.698,y,.33},{-1.14,y,.33},.044,0xc9c4b7,10,.65,true);
            mesh.rod({-1.7,y,.33},{-1.69,y,.33},.035,ink,10,.65,true);
        }
    }
    mesh.rod({-.95,0,.58},{-.34,0,.58},.014,brass);
}

void bodyTransfers(Builder& mesh, const Spec& spec)
{
    transfer(mesh,spec.sponsors[0],[](double u,double v,double lift) {
        return skin(1.387-.143*v,.384*u,lift+.005);
    },7,9,2);
    if (spec.skirt == Skirt::none) {
        for (const int side : {-1,1}) {
            transfer(mesh,spec.sponsors[1],[=](double u,double v,double lift) {
                auto p = shell(.705+side*.421*u,side*(1.14+.59*v));
                p.point = p.point + p.normal*lift;
                return p;
            },7,4,9);
        }
    }
    if (!spec.rearWing && !spec.sponsors[2].empty()) {
        mesh.box({-1.487,0,.423},{.115,.25,.024},steel);
        transfer(mesh,spec.sponsors[2],[](double u,double v,double lift) {
            return Surface{{-1.487-.1*v,.232*u,.435+lift},{0,0,1}};
        },4);
    }
}

} // namespace

FuelFitting fuelFitting(Skirt skirt)
{
    if (skirt!=Skirt::none) return {{-.18f,-.63f,.524f},{0,.34f,-.94f}};
    const auto fitting=shell(-.175,-1.19,.010);
    return {fitting.point.point(),(fitting.normal*-1).point()};
}

std::vector<Mesh> build(const Spec& spec)
{
    if (spec.number < 7 || spec.number > 12 || spec.paint < 0 || spec.paint > 3 ||
        (spec.pigment && *spec.pigment > 0xffffff) ||
        spec.wingStage < 0 || spec.wingStage > 3 || spec.frontWing < 0 || spec.frontWing > 3 ||
        spec.rearWing < 0 || spec.rearWing > 3 || (spec.frontWing && spec.wingStage < 2) ||
        (spec.rearWing && !spec.wingStage))
        throw std::invalid_argument("Unknown DF-01 number, paint or wing setup.");
    const auto colour = spec.pigment.value_or(palette[spec.number < 9 ? spec.paint : (spec.number < 11 ? 4 : 5)]);
    const auto stripe = spec.number == 8 || spec.number == 9 ? gold : cream;
    std::vector<Mesh> parts;
    Builder chassis(Part::chassis);
    body(chassis,spec.number,colour);
    cockpit(chassis);
    engine(chassis);
    bodyTransfers(chassis,spec);
    parts.push_back(chassis.finish());
    parts.push_back(steering());
    if (!spec.vacant) {
        Builder driver(Part::driver);
        driver.ball({.05,0,.541},{.11,.163,.104},0xf2e4ca);
        parts.push_back(driver.finish());
        parts.push_back(driverArm(spec,-1));
        parts.push_back(driverArm(spec,1));
        parts.push_back(makeHelmet(spec.number));
        if (spec.paddles) {
            parts.push_back(paddle(-1));
            parts.push_back(paddle(1));
        }
    }
    makeWings(parts,spec,colour,stripe);
    if (spec.skirt != Skirt::none) {
        Builder pods(Part::sidepods);
        makeSidepods(pods,spec,colour,stripe);
        parts.push_back(pods.finish());
    }
    return parts;
}

} // namespace df::coachwork
