#include "coachwork_internal.hpp"

#include <stdexcept>

namespace df::coachwork {
using namespace detail;

namespace {

struct Rotation {
    std::array<Vec,3> columns{{{1,0,0},{0,1,0},{0,0,1}}};
    Vec operator*(Vec p) const { return columns[0]*p.x+columns[1]*p.y+columns[2]*p.z; }
    Rotation operator*(const Rotation& b) const { return {{*this*b.columns[0],*this*b.columns[1],*this*b.columns[2]}}; }
    Rotation transpose() const
    {
        const auto [a,b,c] = columns;
        return {{{{a.x,b.x,c.x},{a.y,b.y,c.y},{a.z,b.z,c.z}}}};
    }
};

Rotation rotate(double yaw = 0, double pitch = 0, double roll = 0)
{
    const double a = std::cos(yaw), b = std::sin(yaw), c = std::cos(pitch), d = std::sin(pitch);
    const double e = std::cos(roll), f = std::sin(roll);
    return {{{{a*c,b*c,-d},{a*d*f-b*e,b*d*f+a*e,c*f},{a*d*e+b*f,b*d*e-a*f,c*e}}}};
}

Rotation frame(Vec a, Vec b)
{
    const auto [x,y,z] = b-a;
    return rotate(0,std::atan2(-z,x))*rotate(std::atan2(y,std::hypot(x,z)));
}

double clamp(double v) { return std::clamp(v,0.,1.); }
double ease(double v) { const double t = clamp(v); return t*t*(3-2*t); }

Vec elbowFor(Vec root, Vec goal, double upper, double lower, Vec pole)
{
    const Vec delta = goal-root;
    const double d2 = delta.dot(delta), sum = upper+lower, difference = upper-lower;
    if (d2 >= sum*sum) return root+delta*(upper/sum);
    if (d2 <= difference*difference) {
        if (d2 < 1e-12) return root+pole.unit()*std::min(upper,lower);
        const double t = upper > lower ? 1+lower/std::sqrt(d2) : -upper/std::sqrt(d2);
        return root+delta*t;
    }
    const double t = (d2+upper*upper-lower*lower)/(2*d2);
    Vec bend = pole-delta*(pole.dot(delta)/d2);
    if (bend.length() < 1e-8) bend = {delta.y,-delta.x,0};
    return root+delta*t+bend.unit()*std::sqrt(std::max(0.,upper*upper-t*t*d2));
}

struct Hand { Vec wrist; Rotation turn; };

Hand handFor(Vec idle, Vec pad, Vec shoulder, double length, const DriverMotion& motion, Vec contact)
{
    if (motion.gesture != Gesture::none && motion.tearoff == 0) {
        const double age = motion.gestureAge, w = clamp(motion.gestureWeight);
        Vec target{}, turn{};
        switch (motion.gesture) {
        case Gesture::stall: {
            const double wave = std::sin(tau*2.35*age);
            target = {.23,-.23-.037*wave,.883};
            turn = {.30,-1.36,-.25+.44*wave};
            break;
        }
        case Gesture::victory: {
            const double pump = std::cos(tau*1.65*(age-.32));
            target = {.19+.022*pump,-.25,.804+.061*pump};
            turn = {.07,-1.3-.19*pump,-.31};
            break;
        }
        default: {
            const double flick = std::sin(tau*2*(age-.14));
            target = {.255+.035*flick,-.276,.79+.032*flick};
            turn = {-.44,-.87-.14*flick,.81};
            break;
        }
        }
        auto wrist = idle+(target-idle)*w+Vec{-.025,-.042,.045}*(4*w*(1-w));
        const auto extension = wrist-shoulder;
        if (extension.length() > length) wrist = shoulder+extension.unit()*length;
        return {wrist,rotate(turn.x*w,turn.y*w,turn.z*w)};
    }
    const double phase = motion.tearoff;
    if (phase <= 0 || phase >= 1) return {idle,{}};
    const double reach = ease(phase/.34), back = ease((phase-.62)/.38), sweep = ease((phase-.34)/.28);
    const double w = reach*(1-back);
    const auto pinch = pad+(contact-pad)*w+Vec{-.025,-.045,.034}*(4*reach*(1-reach))+
        Vec{-.036,-.027,.013}*(4*back*(1-back));
    const auto turn = rotate((.31-.65*sweep)*w,-.93*w,-.84*w);
    return {pinch+turn*(idle-pad),turn};
}

Vec contactFor(const DriverMotion& motion)
{
    const Vec neck{.031,0,.630}, tab{.177,-.096,.750};
    const auto head = rotate(0,motion.pitch,motion.roll)*rotate(motion.yaw);
    return neck+head*(tab+Vec{.105,-.150,.025}*ease((motion.tearoff-.34)/.28)-neck)+Vec{0,0,motion.heave};
}

void move(std::span<Vertex> vertices, Vec pivot, Vec target, Rotation turn)
{
    for (auto& v : vertices) {
        v.position = (turn*(vec(v.position)-pivot)+target).point();
        v.normal = (turn*vec(v.normal)).point();
    }
}

Mesh classicArm(int side, const DriverMotion& motion)
{
    const Vec a{.046,.112*side,.565}, b{.217,.152*side,.509}, c{.354,.111*side,.618};
    const Vec pad{.374,.083*side,.640};
    Builder mesh(side < 0 ? Part::armLeft : Part::armRight,a);
    mesh.rod(a,b,.055,cream,7,.65,true);
    const auto upperEnd = mesh.size();
    mesh.rod(b,c,.045,cream,7,.65,true);
    const auto handStart = mesh.size();
    mesh.ball(c,{.044,.038,.052},leather,.45,8,5);
    auto result = mesh.finish();
    if (side < 0 && (motion.tearoff || motion.gesture != Gesture::none)) {
        const auto left = (b-a).length(), right = (c-b).length();
        const auto hand = handFor(c,pad,a,left+right,motion,contactFor(motion));
        const auto elbow = elbowFor(a,hand.wrist,left,right,b-a+Vec{-.03,-.15,.02}*clamp((hand.wrist.z-c.z)/.095));
        const auto all = std::span(result.vertices);
        move(all.first(upperEnd),a,a,frame(a,elbow)*frame(a,b).transpose());
        move(all.subspan(upperEnd,handStart-upperEnd),b,elbow,frame(elbow,hand.wrist)*frame(b,c).transpose());
        move(all.subspan(handStart),c,hand.wrist,hand.turn);
    }
    return result;
}

const Vec hub{.370,0,.577}, gpHub{.373,0,.58};
const Vec shaft = Vec{.112,0,.05}.unit();
const Rotation tilt = rotate(0,-std::atan2(shaft.z,shaft.x));
const Rotation fit = rotate(0,-std::atan2(.042,.109))*tilt.transpose();

Vec wheelPoint(double y,double height,double depth)
{
    return hub+Vec{depth*shaft.x-height*shaft.z,y,depth*shaft.z+height*shaft.x};
}

constexpr Colour palm = 0x25272e, gauntlet = 0x30323b, gpTrim = 0xd0c0a3;

Colour blend(Colour a,Colour b,unsigned left,unsigned right)
{
    Colour mixed = 0;
    for (const unsigned shift : {16u,8u,0u})
        mixed |= ((left*((a>>shift)&255)+right*((b>>shift)&255))/(left+right))<<shift;
    return mixed;
}

template<std::size_t N> using Ring = std::array<Vec,N>;
template<std::size_t N> using Panels = std::array<Colour,N>;

template<std::size_t N>
Vec centre(const Ring<N>& ring)
{
    Vec sum{};
    for (const auto p : ring) sum = sum+p;
    return sum/double(N);
}

template<std::size_t N>
void sew(Builder& mesh, const std::vector<Ring<N>>& rings, int side, const std::vector<Panels<N>>& colours)
{
    std::vector<std::array<Surface,N>> sections(rings.size());
    for (std::size_t i = 0; i < rings.size(); ++i) {
        const auto& line = rings[i];
        const auto& before = rings[i ? i-1 : i];
        const auto& after = rings[std::min(i+1,rings.size()-1)];
        for (std::size_t j = 0; j < N; ++j) {
            const auto across = line[(j+1)%N]-line[(j+N-1)%N];
            const auto normal = (across.cross(after[j]-before[j])*side).unit();
            sections[i][j] = {line[j],normal};
        }
    }
    for (std::size_t i = 1; i < rings.size(); ++i) {
        const auto& a = sections[i-1];
        const auto& b = sections[i];
        for (std::size_t j = 0; j < N; ++j) {
            const auto k = (j+N-1)%N;
            mesh.surface(colours[i-1][j],{a[k],a[j],b[j],b[k]},.11);
        }
    }
    auto first = rings.front(), last = rings.back();
    if (side > 0) std::reverse(first.begin(),first.end());
    else std::reverse(last.begin(),last.end());
    mesh.face(colours.front()[0],first,.11);
    mesh.face(colours.back()[0],last,.11);
}

struct Sleeve { std::vector<Ring<10>> rings; std::vector<Panels<10>> panels; };

Sleeve sleeve(int side)
{
    const auto back = blend(gauntlet,gpTrim,6,1);
    const Panels<10> glove{back,back,back,palm,palm,palm,palm,palm,back,back};
    constexpr struct { double x,y,z,width,height,rake; Colour cloth,piping; } sections[] = {
        {-54,113,536,22,28,12,cream,cream},{-25,121,554,48,56,12,cream,gpTrim},
        {9,128,556,57,66,18,cream,gpTrim},{54,132,544,57,62,29,cream,gpTrim},
        {87,136,519,54,56,34,cream,gpTrim},{95,136,514,54,55,34,gpTrim,gpTrim},
        {132,141,481,52,45,29,cream,gpTrim},{163,141,466,49,39,14,cream,gpTrim},
        {189,142,455,54,46,2,cream,gpTrim},{212,141,457,51,42,-10,cream,gpTrim},
        {234,139,469,53,45,-21,cream,gpTrim},{255,136,489,46,38,-29,cream,gpTrim},
        {267,135,499,45,38,-31,cream,gpTrim},{272,134,504,46,39,-31,palm,palm},
        {280,133,512,44,37,-30,gauntlet,gpTrim},{298,130,532,36,31,-27,gauntlet,gauntlet},
    };
    constexpr struct { double depth,y,height,width,span; } gauntlets[] = {
        {-65,129,-14,25,22},{-52,129,-6,23,25},{-39,132,1,21,32},
        {-29,135,5,17,38},{-18,136,7,12,36},{-11,136,7,7,29},
    };
    Sleeve result;
    const auto angles = circle(10);
    for (const auto [x,y,z,w,h,r,cloth,piping] : sections) {
        auto& ring = result.rings.emplace_back();
        for (std::size_t i = 0; i < ring.size(); ++i) {
            const auto [c,s] = angles[i];
            ring[i] = {(x+r*s)*.001,side*(y+w*c)*.001,(z+h*s)*.001};
        }
        if (result.rings.size() > 1) {
            auto& panel = result.panels.emplace_back();
            panel.fill(cloth);
            panel[2] = piping;
        }
    }
    for (const auto [depth,y,height,w,span] : gauntlets) {
        auto& ring = result.rings.emplace_back();
        for (std::size_t i = 0; i < ring.size(); ++i) {
            const auto [c,s] = angles[i];
            ring[i] = wheelPoint(side*(y+w*c)*.001,(height+span*s)*.001,depth*.001);
        }
        result.panels.push_back(glove);
    }
    return result;
}

void thumb(Builder& mesh, int side)
{
    constexpr struct { double depth,y,height,width,thickness,rake; } templateRings[] = {
        {-48,119,-1,13,12,2},{-42,113,12,13,12,4},{-36,110,24,11,11,6},
        {-28,110,34,10,9,7},{-20,112,41,8,7,8},{-15,113,44,5,4,5},{-13,113,45,1.5,1.3,1.5},
    };
    std::vector<Ring<10>> rings;
    const auto angles = circle(10);
    for (const auto [depth,y,height,width,thickness,rake] : templateRings) {
        auto& ring = rings.emplace_back();
        for (std::size_t i = 0; i < ring.size(); ++i) {
            const auto [c,s] = angles[i];
            ring[i] = wheelPoint(side*(y+width*c)*.001,(height+rake*s)*.001,(depth-thickness*s)*.001);
        }
    }
    const Panels<10> finish{gauntlet,gauntlet,gauntlet,gauntlet,palm,palm,palm,palm,palm,palm};
    sew(mesh,rings,side,std::vector<Panels<10>>(rings.size()-1,finish));
}

struct Finger { double level,width,wrap,drop,roll; };

void finger(Builder& mesh, int side, Finger profile, int paddleIndex = -1, double reach = 0, double pull = 0)
{
    constexpr std::array<std::array<double,2>,12> section{{
        {1,-.49},{1,.49},{.76,.83},{.33,1},{-.32,1},{-.77,.83},{-1,.49},{-1,-.49},
        {-.77,-.83},{-.32,-1},{.33,-1},{.76,-.83},
    }};
    constexpr struct { double fraction,centre,thickness,span; } templateRings[] = {
        {-.34,27,9.2,1.10},{-.16,26,9.5,1.00},{.08,23,7.1,.94},{.30,22,5.8,.85},
        {.42,22,6.4,.82},{.52,22,7.1,.85},{.63,21,5.3,.73},{.75,21,4.6,.69},
        {.88,22,4.6,.67},{.96,22,3.2,.57},{1,22,1.6,.36},
    };
    std::vector<Ring<12>> rings;
    for (const auto [fraction,mid,thickness,span] : templateRings) {
        const double f = std::max(0.,fraction), level = profile.level-profile.drop*std::pow(f,1.5);
        auto& ring = rings.emplace_back();
        for (std::size_t i = 0; i < ring.size(); ++i) {
            const auto [across,t] = section[i];
            const double angle = fraction*profile.wrap+f*profile.roll*t;
            const double radius = mid+thickness*across, h = level+profile.width*span*t;
            ring[i] = {std::sqrt(125*125-h*h)+radius*std::cos(angle),h,radius*std::sin(angle)};
        }
    }
    if (paddleIndex >= 0 && (reach || pull)) {
        constexpr std::array<double,10> ready{0,0,-16,-24,-32,-36,-45,-59,-82,-92};
        constexpr std::array<double,10> squeeze{0,0,5,12,18,22,22,20,14,8};
        constexpr std::array<double,10> curl{0,0,0,0,0,6,12,12,12,12};
        std::array<double,10> angles{};
        std::array<Vec,11> centres{};
        for (std::size_t i = 0; i < centres.size(); ++i) centres[i] = centre(rings[i]);
        const double lift = 8*reach*std::max(0.,1-2*reach);
        for (std::size_t i = 0; i < angles.size(); ++i) {
            const double r = ready[i]-(i > 1 && paddleIndex == 1 ? .25 : 0);
            const double open = i > 1 ? -50 : 0;
            angles[i] = (pull ? r+pull*squeeze[i] : reach*r+4*reach*(1-reach)*(open-.5*r)+lift*lift*curl[i])*pi/180;
        }
        Vec target = centres.front();
        for (std::size_t i = 0; i < rings.size(); ++i) {
            if (i) target = target+rotate(0,-angles[i-1])*(centres[i]-centres[i-1]);
            const double angle = (angles[i ? i-1 : 0]+angles[std::min(i,angles.size()-1)])/2;
            const auto turn = rotate(0,-angle);
            for (auto& p : rings[i]) p = target+turn*(p-centres[i]);
        }
    }
    for (auto& ring : rings)
        for (auto& p : ring) p = wheelPoint(side*p.x*.001,p.y*.001,p.z*.001);
    const auto back = blend(gauntlet,gpTrim,6,1), edge = blend(back,palm,3,1);
    const Panels<12> finish{edge,back,edge,gauntlet,palm,palm,palm,palm,palm,palm,palm,gauntlet};
    sew(mesh,rings,side,std::vector<Panels<12>>(rings.size()-1,finish));
}

Mesh paddledArm(int side,const DriverMotion& motion)
{
    auto [rings,panels] = sleeve(side);
    const Vec a = centre(rings[2]), b = centre(rings[8]), c = centre(rings[16]);
    const Vec pad{.349,-.105,.612};
    Hand hand{c,{}};
    const bool lift = side < 0 && (motion.tearoff || motion.gesture != Gesture::none);
    if (lift) {
        const auto contact = hub+fit.transpose()*(contactFor(motion)-gpHub);
        const auto left = (b-a).length(), right = (c-b).length();
        hand = handFor(c,pad,a,left+right,motion,contact);
        const auto elbow = elbowFor(a,hand.wrist,left,right,b-a+Vec{-.03,-.17,.035}*clamp((hand.wrist.z-c.z)/.095));
        const auto upper = frame(a,elbow)*frame(a,b).transpose();
        const auto forearm = frame(elbow,hand.wrist)*frame(b,c).transpose();
        for (std::size_t i = 0; i < rings.size(); ++i) {
            const double shoulderWeight = clamp(double(i)/2), elbowWeight = clamp((double(i)-6)/4);
            const double cuffWeight = clamp((double(i)-15)/2);
            for (auto& p : rings[i]) {
                const auto shoulder = p+(a+upper*(p-a)-p)*shoulderWeight;
                const auto fold = shoulder+(elbow+forearm*(p-b)-shoulder)*elbowWeight;
                p = fold+(hand.wrist+hand.turn*(p-c)-fold)*cuffWeight;
            }
        }
    }
    Builder mesh(side < 0 ? Part::armLeft : Part::armRight,fit*(a-hub)+gpHub);
    sew(mesh,rings,side,panels);
    const auto wrist = mesh.size();
    thumb(mesh,side);
    finger(mesh,side,{1,10.2,2.93,4,.07});
    finger(mesh,side,{-18,9.3,2.43,8,.16});
    const int i = side < 0 ? 0 : 1;
    const float reach = lift ? 0 : motion.paddleReach[i], pull = lift ? 0 : motion.paddlePull[i];
    finger(mesh,side,{40,10.5,3.02,3,-.12},0,reach,pull);
    finger(mesh,side,{20,10.8,3.14,4,-.03},1,reach,pull);
    auto result = mesh.finish();
    if (lift) move(std::span(result.vertices).subspan(wrist),c,hand.wrist,hand.turn);
    move(result.vertices,hub,gpHub,fit);
    return result;
}

} // namespace

Mesh paddle(int side, float pull)
{
    if (side != -1 && side != 1) throw std::invalid_argument("Unknown driver hand.");
    const double y = .032*side, depth = .039;
    const Vec pivot = wheelPoint(y,0,depth);
    Builder mesh(side < 0 ? Part::paddleLeft : Part::paddleRight,fit*(pivot-hub)+gpHub);
    mesh.rod(wheelPoint(side*.014,0,.007),pivot,.009,0x0d1117,6,.65,true);
    const auto mount = mesh.size();
    constexpr std::array<std::array<double,2>,8> outline{{
        {.030,-.007},{.073,-.010},{.102,.006},{.104,.020},{.097,.048},{.086,.057},{.073,.046},{.030,.007},
    }};
    std::array<Vec,8> rear{}, front{};
    for (std::size_t i = 0; i < outline.size(); ++i) {
        const auto [across,up] = outline[i];
        const auto k = side > 0 ? i : outline.size()-1-i;
        rear[k] = wheelPoint(side*across,up,.045-.17*across-.003);
        front[k] = wheelPoint(side*across,up,.045-.17*across+.003);
    }
    for (std::size_t i = 0; i < outline.size(); ++i) {
        const auto k = (i+outline.size()-1)%outline.size();
        mesh.face(0x9dabb8,{rear[k],rear[i],front[i],front[k]},.48);
    }
    std::reverse(rear.begin(),rear.end());
    mesh.face(0x727d88,rear,.29);
    mesh.face(0x49525c,front,.26);
    mesh.rod(wheelPoint(y,-.010,depth),wheelPoint(y,.010,depth),.008,0xabb8bd,8,.65,true);
    auto result = mesh.finish();
    if (pull) move(std::span(result.vertices).subspan(mount),pivot,pivot,tilt*rotate(side*.20*pull)*tilt.transpose());
    move(result.vertices,hub,gpHub,fit);
    result.axis = (fit*tilt*Vec{0,0,1}).point();
    return result;
}

Mesh driverArm(const Spec& spec, int side, const DriverMotion& motion)
{
    if (side != -1 && side != 1) throw std::invalid_argument("Unknown driver hand.");
    return spec.paddles ? paddledArm(side,motion) : classicArm(side,motion);
}

namespace detail {
Mesh makeHelmet(int number)
{
    constexpr std::array<Colour,6> colour{0xda3016,0xffbe18,0x174ba0,0xf8f5df,0xf37213,0x24b3a0};
    constexpr std::array<Colour,6> flashes{0,0x143731,0xffcf33,0xa51917,0x202334,0};
    Builder mesh(Part::helmet,{.031,0,.63});
    mesh.ball({.031,0,.729},{.144,.133,.15},colour[number-7],.75,20,12);
    mesh.ball({.031,0,.658},{.14,.13,.039},cream,.45,16,6);
    mesh.ball({.122,0,.747},{.075,.123,.066},black,.45,18,8);
    mesh.ball({.144,0,.748},{.058,.112,.051},0x335158,.95,16,7);
    if (const auto stripe = flashes[number-7]) {
        auto at = [](int t,double y) { return Vec{.031+.145*std::sin(t*pi/16),y,.729+.151*std::cos(t*pi/16)}; };
        for (int i = -7; i < 5; ++i)
            mesh.face(stripe,{at(i,-.025),at(i+1,-.025),at(i+1,.025),at(i,.025)},.6);
    }
    return mesh.finish();
}
} // namespace detail

} // namespace df::coachwork
