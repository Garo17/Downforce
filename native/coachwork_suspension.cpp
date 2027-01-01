#include "coachwork_internal.hpp"
#include "axle_binding.hpp"

namespace df::coachwork {
using namespace detail;

namespace {

struct Link { std::size_t stop; Vec root, tip; };

struct Corner {
    std::vector<Vertex> vertices;
    std::vector<std::array<float,4>> anchors;
    std::size_t hubEnd, discEnd;
    Vec rotor, centre;
};

using Links = std::vector<Link>;

void df01Corner(Builder& mesh, Vec hub, Vec centre, int sign, bool discs, std::size_t& hubEnd, Links& links)
{
    const auto [x,y,z] = hub;
    mesh.box(hub,discs ? Vec{.106,.070,.162} : Vec{.18,.070,.204},gunmetal);
    mesh.rod({x,y-.034,z},{x,y+.034,z},discs ? .060 : .126,nickel,12,.65,true);
    mesh.box({x+.089,y,z},{.061,.079,.108},brass);
    mesh.rod(hub,centre,.042,steel,6,.65,true);
    hubEnd = mesh.size();
    auto link = [&](Vec a, Vec b, double r, Colour shade) {
        mesh.rod(a,b,r,shade);
        links.push_back({mesh.size(),a,b});
    };
    for (const auto [off,h] : {std::array{-.37,.18},std::array{.31,.18},std::array{-.16,.39},std::array{.21,.42}})
        link({x+off,.18*sign,h},{x,y-.028*sign,z+(h < .3 ? -.089 : .089)},.016,chrome);
    link({x-.23,.17*sign,z},{x-.085,y,z},.012,steel);
    const bool rear = x < 0;
    link(rear ? Vec{x,sign*.08,z} : Vec{x-.54,sign*.21,z-.1},
         {x,y,rear ? z : z-.09},rear ? .036 : .013,steel);

    const Vec a{x,sign*.14,.473}, b{x,y-.031*sign,z-.083}, axis = b-a;
    mesh.rod(a,b,.019,chrome);
    mesh.rod(a,a+axis*.68,.032,steel,6,.65,true);
    for (double f : {.23,.83}) mesh.rod(a+axis*f,a+axis*(f+.04),.05,gunmetal,6,.65,true);
    const auto side = Vec{0,axis.z,-axis.y}.unit(), along = axis.unit();
    std::array<Vec,4> old{};
    for (int i = 0; i < 36; ++i) {
        const double angle = i*tau/7;
        const auto radial = Vec{std::cos(angle),0,0}+side*std::sin(angle);
        const auto p = a+axis*(.27+i*.56/35)+radial*.04;
        const std::array ring{p+along*.01,p+radial*.01,p-along*.01,p-radial*.01};
        if (i) for (unsigned j = 0; j < ring.size(); ++j) {
            const auto k = (j+3)%4;
            mesh.face(0xce361b,{old[k],old[j],ring[j],ring[k]});
        }
        old = ring;
    }
    links.push_back({mesh.size(),a,b});
}

void caliper(Builder& mesh, Vec hub)
{
    constexpr std::array<std::array<double,2>,6> section{{
        {.099,-.032},{.125,-.032},{.140,-.019},{.140,.019},{.125,.032},{.099,.032}}};
    constexpr std::array<Colour,6> shades{0x967543,0xd3bd8b,0xb89a61,0xd3bd8b,0x967543,0x282724};
    constexpr std::array angles{-.54,-.27,0.,.27,.54};
    std::array<Vec,6> first{}, previous{};
    for (std::size_t i = 0; i < angles.size(); ++i) {
        std::array<Vec,6> ring{};
        const double angle = angles[i];
        for (std::size_t j = 0; j < section.size(); ++j) {
            const auto [r,y] = section[j];
            ring[j] = hub+Vec{-r*std::cos(angle),y,r*std::sin(angle)};
        }
        if (i) for (std::size_t j = 0; j < ring.size(); ++j) {
            const auto k = (j+1)%ring.size();
            mesh.face(shades[j],{previous[j],ring[j],ring[k],previous[k]},.47);
        }
        else first = ring;
        previous = ring;
    }
    mesh.face(0x826742,first);
    std::reverse(previous.begin(),previous.end());
    mesh.face(0x826742,previous);
    for (double z : {-.037,.037})
        mesh.rod(hub+Vec{-.128,0,z},hub+Vec{-.141,0,z},.009,0x3a3d45,6,.65,true);
}

void duct(Builder& mesh, Vec hub, int side)
{
    auto ring = [=](double dx,double inset,double w,double h) {
        const double y = -inset*side;
        return std::array{hub+Vec{dx,y-w,.02-h},hub+Vec{dx,y+w,.02-h},
                          hub+Vec{dx,y+w,.02+h},hub+Vec{dx,y-w,.02+h}};
    };
    auto back = ring(.035,.009,.029,.040);
    const std::array rings{ring(.139,.060,.046,.058),ring(.141,.060,.038,.050),ring(.104,.044,.031,.038)};
    constexpr std::array<Colour,3> colours{0x1a2229,0x62696d,0x14171f};
    for (std::size_t i = 0; i < rings.size(); ++i) {
        const auto& front = rings[i];
        for (unsigned j = 0; j < front.size(); ++j) {
            const auto k = (j+3)%4;
            mesh.face(colours[i],{back[k],back[j],front[j],front[k]},.30);
        }
        back = front;
    }
    mesh.face(0x04060b,back,.04);
}

void df89Corner(Builder& mesh, Vec hub, Vec centre, int side, bool servicing, bool pull,
                std::size_t& hubEnd, Links& links)
{
    const auto [x,y,z] = hub;
    const bool front = x > 0;
    if (servicing) {
        const double width = front ? .150 : .200, tip = .91*width;
        auto at = [=](double d) { return centre+Vec{0,side*d,0}; };
        mesh.rod(at(-width-.029),at(.725*width),.021,0x888c8f,16,.65,true);
        mesh.rod(at(.725*width),at(tip+.008),.013,0x766451,12,.65,true);
        for (int i = 0; i < 5; ++i) {
            const double start = tip-.019+i*.005;
            mesh.rod(at(start),at(start+.002),.014,0xd4cfc5,12);
        }
        mesh.rod(at(tip+.008),at(tip+.0085),.009,0x0b0e10,12,.65,true);
    } else mesh.rod(hub,centre,.036,0x44494f);
    mesh.rod({x,y-.009*side,z},{x,y+.036*side,z},.060,0x424448,16,.65,true);
    mesh.box(hub,{.115,.066,.215},0x454e58);
    caliper(mesh,hub);
    duct(mesh,hub,side);
    hubEnd = mesh.size();

    auto link = [&](Vec a,Vec b,double radius,Colour shade) {
        mesh.rod(a,b,radius,shade,6,.41);
        mesh.rod(a+(b-a)*.86,b,radius*1.22,0xa7a9a4,6,.65,true);
        links.push_back({mesh.size(),a,b});
    };
    const double root = side*(front ? .143 : .104), pickup = front ? .185 : .149;
    const Vec lower{x,y-side*.028,z-.093}, upper{x,y-side*.028,z+.093};
    for (double dx : {-.332,.281}) link({x+dx,root,pickup},lower,.014,0x18212b);
    for (double dx : {-.196,.168}) link({x+dx,root,z+.059},upper,.013,0x18212b);
    if (front) link({x-.22,root,z},{x-.086,y,z},.011,0x525a61);
    else link({x,root,.382},hub,.021,0x383d43);
    if (pull) link({x-.10,root,pickup},upper,.012,0x333b43);
    else link({x-.10,root,front ? .409 : .465},lower,.017,0x333b43);
}

Corner corner(int i, bool df89, bool discs, bool pull, bool servicing)
{
    const bool front = i < 2;
    const int sign = i%2 ? 1 : -1;
    const double x = front ? 1.42 : -1.03, z = front ? .306 : .344;
    const double width = df89 ? (front ? .150 : .200) : (front ? .112 : .160);
    const double y = sign*(.72-width-.029);
    const Vec centre = vec(restAxles()[i].translation), hub{x,y,z}, rotor{x,y+sign*.010,z};
    Builder mesh(Part::suspension);
    std::size_t discEnd = 0, hubEnd = 0;
    if (discs) {
        mesh.rod(rotor-Vec{0,.017,0},rotor+Vec{0,.017,0},.127,0x383535,32,.65,true);
        discEnd = mesh.size();
    }
    Links links;
    if (df89) df89Corner(mesh,hub,centre,sign,servicing,pull,hubEnd,links);
    else df01Corner(mesh,hub,centre,sign,discs,hubEnd,links);
    auto vertices = mesh.finish().vertices;
    std::vector<std::array<float,4>> anchors(vertices.size());
    auto anchor = [&](std::size_t k, Vec local, double weight) {
        anchors[k] = {float(local.x),float(local.y),float(local.z),float(weight)};
    };
    for (std::size_t k = 0; k < hubEnd; ++k) anchor(k,vec(vertices[k].position)-centre,1);
    std::size_t first = hubEnd;
    for (const auto& link : links) {
        const auto direction = link.tip-link.root;
        const double length2 = direction.dot(direction);
        for (std::size_t k = first; k < link.stop; ++k) {
            const double t = (vec(vertices[k].position)-link.root).dot(direction)/length2;
            anchor(k,(link.tip-centre)*t,t);
        }
        first = link.stop;
    }
    return {std::move(vertices),std::move(anchors),hubEnd,discEnd,rotor,centre};
}

std::array<Corner,4> corners(bool df89,bool discs,bool frontPull,bool rearPull,bool servicing)
{
    return {corner(0,df89,discs,frontPull,servicing),corner(1,df89,discs,frontPull,servicing),
            corner(2,df89,discs,rearPull,servicing),corner(3,df89,discs,rearPull,servicing)};
}

const std::array<Corner,4>& df89Gear(int layout,bool exposed)
{
    static const auto types = [] {
        std::array<std::array<Corner,4>,8> result;
        for (int i = 0; i < 8; ++i) result[i] = corners(true,true,i&1,i&2,i&4);
        return result;
    }();
    return types[layout+4*int(exposed)];
}

const std::array<Corner,4>& runningGear(const Spec& spec,bool servicing)
{
    if (spec.df89) return df89Gear(df89Layout(spec.number),servicing);
    static const auto drums = corners(false,false,false,false,false);
    static const auto discs = corners(false,true,false,false,false);
    return spec.paddles || spec.manualLever ? discs : drums;
}

double rotorReflection(Vec position)
{
    const double a = position.y/.048, b = (std::hypot(position.x,position.z)-.104)/.042;
    return std::exp(-a*a-b*b);
}

} // namespace

int df89Layout(int number)
{
    const int team = (number-7)/2;
    const bool both = team == 4 || team == 6 || team == 10;
    const bool front = both || team == 3 || team == 12, rear = both || team == 0 || team == 11;
    return int(front)+2*int(rear);
}

std::array<std::vector<AxleVertex>,4> df89Bindings(int layout,bool exposed)
{
    const auto& models = df89Gear(layout,exposed);
    std::array<std::vector<AxleVertex>,4> result;
    for (std::size_t i=0;i<models.size();++i) {
        const auto& model = models[i];
        auto& out = result[i];
        out.reserve(model.vertices.size());
        for (std::size_t k=0;k<model.vertices.size();++k) {
            auto vertex = model.vertices[k];
            float reflection = 0;
            if (k<model.discEnd) {
                vertex.colour = (vec(vertex.position)-model.rotor).point();
                vertex.shine = 8;
            } else if (k<model.hubEnd) {
                reflection = float(rotorReflection(vec(vertex.position)-model.rotor));
            }
            out.push_back({vertex,model.anchors[k],float(i),float(k<model.hubEnd),reflection});
        }
    }
    return result;
}

Mesh suspension(const Spec& spec, const std::array<Axle,4>& axes, bool servicing)
{
    const auto& models = runningGear(spec,servicing);
    Mesh mesh{Part::suspension,{}, {}};
    mesh.vertices.reserve(4*models[0].vertices.size());
    for (std::size_t i = 0; i < models.size(); ++i) {
        const auto& model = models[i];
        const auto& axle = axes[i];
        const auto shift = vec(axle.translation)-model.centre;
        auto rotate = [&](Vec p) { return vec(axle.axes[0])*p.x+vec(axle.axes[1])*p.y+vec(axle.axes[2])*p.z; };
        const double c = std::cos(axle.spin), s = std::sin(axle.spin);
        for (std::size_t k = 0; k < model.vertices.size(); ++k) {
            auto vertex = model.vertices[k];
            const auto [x,y,z,t] = model.anchors[k];
            const Vec local{x,y,z};
            vertex.position = (vec(vertex.position)+rotate(local)-local+shift*t).point();
            if (k < model.hubEnd) vertex.normal = rotate(vec(vertex.normal)).point();
            if (k < model.discEnd) {
                const auto p = vec(model.vertices[k].position)-model.rotor;
                vertex.colour = Vec{c*p.x-s*p.z,p.y,s*p.x+c*p.z}.point();
                vertex.shine = 8+axle.brakeGlow;
            } else if (k < model.hubEnd && model.discEnd && axle.brakeGlow > 0) {
                const auto p = vec(model.vertices[k].position)-model.rotor;
                const double heat = rotorReflection(p)*axle.brakeGlow*axle.brakeGlow;
                vertex.colour = (vec(vertex.colour)+Vec{.53,.105,.014}*heat).point();
            }
            mesh.vertices.push_back(vertex);
        }
    }
    return mesh;
}

} // namespace df::coachwork
