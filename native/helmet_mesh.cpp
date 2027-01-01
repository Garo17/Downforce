#include "helmet_mesh.hpp"

#include <stdexcept>
#include <tuple>

#include "adelaide_driver_helmet.hpp"

namespace df::helmet_export {
namespace {

using coachwork::Vertex;
using coachwork::detail::Builder;
using coachwork::detail::Colour;
using coachwork::detail::pi;
using coachwork::detail::Surface;
using coachwork::detail::Vec;
using coachwork::detail::vec;
using adelaide::helmet::Stroke;
using adelaide::helmet::word;

constexpr Colour indigo = adelaide::helmet::shell, ink = adelaide::helmet::trim,
    cream = adelaide::helmet::band, turquoise = adelaide::helmet::ribbon,
    violet = adelaide::helmet::accent, washer = adelaide::helmet::washer;
constexpr Colour seal = 0x14151d, foam = 0x20222b, graphite = 0x29282e;
constexpr Vec pivot{hinge[0], hinge[1], hinge[2]};
constexpr double portLimit = 1.276;
constexpr double visorLimit = 1.688;

struct Section {
    double height;
    Vec radius;
};

constexpr auto sections = [] {
    // Height, half width, forward projection and rearward projection in mm.
    std::array<Section,16> result{{
        Section{-129, {75,94,96}}, {-126, {92,107,106}}, {-119, {106,121,119}},
        {-107, {114,136,128}}, {-85, {118,148,137}}, {-56, {120,152,143}},
        {-23, {122,150,146}}, {15, {122,145,144}}, {40, {120,137,138}},
        {64, {114,124,126}}, {87, {102,107,111}}, {105, {83,83,91}},
        {118, {61,60,69}}, {125, {35,35,45}}, {128, {18,15,24}}, {129, {0,-6,6}}
    }};
    for (auto& [z, radius] : result) {
        z *= .00097;
        radius = {radius.x * .00090, radius.y * .00094, radius.z * .00088};
    }
    return result;
}();

const auto slopes = [] {
    std::array<Vec, sections.size()> result{};
    const auto secant = [](const Section& a, const Section& b) {
        return (b.radius - a.radius) / (b.height - a.height);
    };
    result.front() = secant(sections[0], sections[1]);
    result.back() = secant(sections[sections.size()-2], sections.back());
    for (std::size_t i = 1; i+1 < sections.size(); ++i) {
        const auto [before, centre, after] = std::tuple{sections[i-1], sections[i], sections[i+1]};
        const double dx1 = centre.height-before.height, dx2 = after.height-centre.height;
        result[i] = before.radius * (-dx2 / (dx1 * (dx1 + dx2))) +
            centre.radius * ((dx2 - dx1) / (dx1 * dx2)) +
            after.radius * (dx1 / (dx2 * (dx1 + dx2)));
    }
    return result;
}();

double sample(double low, double high, std::size_t index, std::size_t count)
{
    return index+1 == count ? high : low + double(index) * ((high-low) / double(count-1));
}

Surface profile(double angle, double z, double offset = 0)
{
    const auto next = std::ranges::lower_bound(sections, z, {}, &Section::height) - sections.begin();
    const auto index = std::size_t(std::clamp<std::ptrdiff_t>(next, 1, sections.size()-1)-1);
    const double h = sections[index+1].height-sections[index].height;
    const double u = (z-sections[index].height) / h;
    const auto a = sections[index].radius, b = sections[index+1].radius;
    const auto m = slopes[index] * h, n = slopes[index+1] * h;
    const Vec c = (b-a) * 3 - m * 2 - n, d = (a-b) * 2 + m + n;
    const auto [w, f, r] = a + (m + (c + d*u)*u)*u;
    const auto [dw, df, dr] = (m + (c*2 + d*(3*u))*u) / h;
    const double x = std::cos(angle), y = std::sin(angle), length = (f+r)*.5;
    const double nx = w*x, ny = length*y;
    const double nz = -nx*(df*(1+x) + dr*(x-1))*.5 - ny*dw*y;
    return {{(f-r)*.5 + (length+offset)*x, (w+offset)*y, z}, Vec{nx,ny,nz}.unit()};
}

Vec rgb(Colour colour)
{
    return {((colour>>16)&255)/255., ((colour>>8)&255)/255., (colour&255)/255.};
}

void append(std::vector<Vertex>& destination, const std::vector<Vertex>& source)
{
    destination.insert(destination.end(), source.begin(), source.end());
}

using Row = std::vector<Surface>;
using Grid = std::vector<Row>;

// Use the authored diagonal and the same central and one-sided differences
// for the rolled returns and padding, which have no analytic normals.
template<class Paint>
void patch(std::vector<Vertex>& mesh, const Grid& sheet, Paint paint, double shine, bool analytic = true)
{
    const auto height = sheet.size(), width = sheet.front().size();
    std::vector<Vertex> vertices;
    vertices.reserve(height*width);
    for (std::size_t i = 0; i < height; ++i) {
        for (std::size_t j = 0; j < width; ++j) {
            const auto [position, normal] = sheet[i][j];
            Vec direction = normal;
            if (!analytic) {
                const Vec across = sheet[i][std::min(width-1,j+1)].point-
                    sheet[i][j ? j-1 : 0].point;
                const Vec down = sheet[std::min(height-1,i+1)][j].point-
                    sheet[i ? i-1 : 0][j].point;
                direction = across.cross(down).unit();
            }
            vertices.push_back({position.point(), direction.point(), paint(i,j).point(), float(shine)});
        }
    }
    for (std::size_t i = 0; i+1 < height; ++i) {
        for (std::size_t j = 0; j+1 < width; ++j) {
            const auto a = i*width+j, b = a+1, c = b+width, d = a+width;
            for (const auto index : {a,b,c,a,c,d}) mesh.push_back(vertices[index]);
        }
    }
}

void patch(std::vector<Vertex>& mesh, const Grid& sheet, Colour paint, double shine, bool analytic = true)
{
    patch(mesh, sheet, [colour = rgb(paint)](auto, auto) { return colour; }, shine, analytic);
}

void orient(std::vector<Vertex>& mesh)
{
    for (std::size_t i = 0; i < mesh.size(); i += 3) {
        auto& a = mesh[i];
        auto& b = mesh[i+1];
        auto& c = mesh[i+2];
        const Vec p = vec(a.position);
        const Vec normal = vec(a.normal) + vec(b.normal) + vec(c.normal);
        if ((vec(b.position)-p).cross(vec(c.position)-p).dot(normal) < 0) std::swap(a,c);
    }
}

struct PaintCorner {
    Vec position, normal, colour;
    double shine, u = 0, v = 0;
};

using Triangle = std::array<PaintCorner, 3>;
using Triangles = std::vector<Triangle>;

Triangles forPaint(std::span<const Vertex> mesh)
{
    Triangles result;
    result.reserve(mesh.size()/3);
    for (std::size_t i = 0; i < mesh.size(); i += 3) {
        Triangle triangle{};
        for (std::size_t j = 0; j < triangle.size(); ++j) {
            const auto [p,n,c,s] = mesh[i+j];
            triangle[j] = {vec(p),vec(n),vec(c),s};
        }
        result.push_back(triangle);
    }
    return result;
}

void fromPaint(std::vector<Vertex>& mesh, const Triangles& triangles)
{
    for (const auto& triangle : triangles) {
        const Vec a = vec(triangle[0].position.point()), b = vec(triangle[1].position.point()),
            c = vec(triangle[2].position.point());
        if ((b-a).cross(c-a).length() <= 1e-11) continue;
        for (const auto& [p,n,paint,s,u,v] : triangle)
            mesh.push_back({p.point(),vec(n.point()).unit().point(),paint.point(),float(s)});
    }
}

PaintCorner between(const PaintCorner& a, const PaintCorner& b, double t)
{
    return {a.position + (b.position-a.position)*t, a.normal + (b.normal-a.normal)*t,
            a.colour + (b.colour-a.colour)*t, a.shine + (b.shine-a.shine)*t,
            a.u + (b.u-a.u)*t, a.v + (b.v-a.v)*t};
}

void split(const Triangle& triangle, const std::array<double,3>& distance, Triangles& low, Triangles& high)
{
    const auto [first,last] = std::ranges::minmax(distance);
    if (last <= 0) {
        low.push_back(triangle);
    } else if (first >= 0) {
        high.push_back(triangle);
    } else {
        const bool loneLow = std::ranges::count_if(distance, [](double value) { return value < 0; }) == 1;
        const auto lone = std::ranges::find_if(distance, [=](double value) { return (value < 0) == loneLow; });
        const auto i = std::size_t(lone-distance.begin()), j = (i+1)%3, k = (i+2)%3;
        const auto& a = triangle[i];
        const auto& b = triangle[j];
        const auto& c = triangle[k];
        const auto p = between(a,b,distance[i]/(distance[i]-distance[j]));
        const auto q = between(a,c,distance[i]/(distance[i]-distance[k]));
        (loneLow ? low : high).push_back({a,p,q});
        auto& opposite = loneLow ? high : low;
        opposite.push_back({p,b,c});
        opposite.push_back({p,c,q});
    }
}

template<class Distance>
Triangles cut(Triangles input, Distance distance, Triangles& scraps)
{
    Triangles result;
    result.reserve(input.size());
    for (const auto& t : input) split(t, {distance(t[0]),distance(t[1]),distance(t[2])}, scraps, result);
    return result;
}

void colour(Triangles& triangles, Colour paint)
{
    const Vec tint = rgb(paint);
    for (auto& triangle : triangles)
        for (auto& corner : triangle) corner.colour = tint;
}

template<class Measure>
Triangles bands(const Triangles& input, Measure measure, std::span<const double> edges,
                std::span<const std::optional<Colour>> paints)
{
    Triangles result;
    for (const auto& triangle : input) {
        auto marked = triangle;
        for (auto& corner : marked) corner.u = measure(corner.position);
        const auto low = std::min({marked[0].u,marked[1].u,marked[2].u});
        const auto high = std::max({marked[0].u,marked[1].u,marked[2].u});
        for (std::size_t i = 0; i < paints.size(); ++i) {
            if ((i && high <= edges[i-1]) || (i < edges.size() && low > edges[i])) continue;
            Triangles piece{marked}, scraps;
            if (i) piece = cut(std::move(piece), [&](const auto& p) { return p.u-edges[i-1]; }, scraps);
            if (i < edges.size()) {
                Triangles below;
                for (const auto& t : piece)
                    split(t,{t[0].u-edges[i],t[1].u-edges[i],t[2].u-edges[i]},below,scraps);
                piece = std::move(below);
            }
            if (paints[i]) colour(piece, *paints[i]);
            result.insert(result.end(),piece.begin(),piece.end());
        }
    }
    return result;
}

template<class Project>
Triangles print(Triangles input, Project project, std::span<const Stroke> strokes)
{
    for (auto& triangle : input) {
        for (auto& p : triangle) {
            const auto [u,v] = project(p.position);
            p.u = u;
            p.v = v;
        }
    }
    Triangles painted;
    for (const auto& mark : strokes) {
        const auto [left,lean,right,rake,bottom,top,inkColour] = mark;
        const double leftSlope = (lean-left)/(top-bottom), rightSlope = (rake-right)/(top-bottom);
        Triangles scraps;
        scraps.reserve(input.size());
        Triangles patch;
        for (const auto& triangle : input) {
            const auto lo = std::min({triangle[0].u,triangle[1].u,triangle[2].u});
            const auto hi = std::max({triangle[0].u,triangle[1].u,triangle[2].u});
            const auto base = std::min({triangle[0].v,triangle[1].v,triangle[2].v});
            const auto peak = std::max({triangle[0].v,triangle[1].v,triangle[2].v});
            auto& group = hi > std::min(left,lean) && lo < std::max(right,rake) &&
                peak > bottom && base < top ? patch : scraps;
            group.push_back(triangle);
        }
        patch = cut(std::move(patch), [&](const auto& p) { return p.v-bottom; }, scraps);
        patch = cut(std::move(patch), [&](const auto& p) { return -(p.v-top); }, scraps);
        patch = cut(std::move(patch), [&](const auto& p) { return p.u-left-leftSlope*(p.v-bottom); }, scraps);
        patch = cut(std::move(patch), [&](const auto& p) { return -(p.u-right-rightSlope*(p.v-bottom)); }, scraps);
        colour(patch,inkColour);
        painted.insert(painted.end(),patch.begin(),patch.end());
        input = std::move(scraps);
    }
    input.insert(input.end(),painted.begin(),painted.end());
    return input;
}

Vec pattern(Vec p)
{
    return {(p.x-.004)*1060, p.y*1170, (p.z-.029)*1200};
}

Vec centroid(const Triangle& t)
{
    return (t[0].position+t[1].position+t[2].position)/3;
}

int sign(double value)
{
    return (value > 0) - (value < 0);
}

void crown(std::vector<Vertex>& mesh, const std::vector<Vertex>& unpainted)
{
    constexpr double edges[]{0,3,11,14,20,24,31};
    constexpr std::optional<Colour> colours[]{cream,ink,violet,ink,turquoise,ink,cream,indigo};
    auto stripes = bands(forPaint(unpainted), [](Vec p) {
        const auto [x,y,z] = pattern(p);
        const double t = std::clamp((std::abs(x)-12)/92,0.,1.);
        return std::abs(y)-55*t*t*(3-2*t);
    }, edges, colours);
    Triangles front, rear, temples;
    for (const auto& triangle : stripes) {
        const auto x = pattern(centroid(triangle)).x;
        (x > 67 ? front : x < -67 ? rear : temples).push_back(triangle);
    }
    auto wren = word("WREN",88,21,ink);
    wren.push_back({-41,-38,38,41,-19,-14,washer});
    fromPaint(mesh,print(std::move(front),[](Vec p) {
        const auto [x,y,z] = pattern(p);
        return std::array{-y,z-34};
    },wren));
    auto number = word("07",59,38,ink);
    number.push_back({-29,-26,26,29,-26,-22,washer});
    fromPaint(mesh,print(std::move(rear),[](Vec p) {
        const auto [x,y,z] = pattern(p);
        return std::array{y,z-35};
    },number));
    constexpr double rings[]{32,34,36,39,42};
    constexpr std::optional<Colour> ringColours[]{ink,washer,ink,cream,ink,std::nullopt};
    auto roundels = bands(temples, [](Vec p) {
        const auto [x,y,z] = pattern(p);
        return std::hypot(x-5,z-45);
    }, rings, ringColours);
    fromPaint(mesh,print(std::move(roundels), [](Vec p) {
        const auto [x,y,z] = pattern(p);
        return std::array{sign(y)*(x-5),z-45};
    },word("%",42,42,turquoise)));
}

void chin(std::vector<Vertex>& mesh, const std::vector<Vertex>& unpainted)
{
    Triangles sides, rear, nose, plain;
    for (const auto& triangle : forPaint(unpainted)) {
        const auto [x,y,z] = centroid(triangle);
        const auto u = (x+.010)*1190;
        const bool side = std::abs(y) > .060 && std::abs(u) < 85;
        if (side) sides.push_back(triangle);
        if (x < -.090) rear.push_back(triangle);
        if (x > .120) nose.push_back(triangle);
        if (!side && x >= -.090 && x <= .120) plain.push_back(triangle);
    }
    fromPaint(mesh, plain);
    auto name = word("SIGMA",73,15,cream);
    double a = 42;
    for (const auto paint : {violet,turquoise,cream}) {
        name.push_back({a,a+4,a+4.5,a+8.5,-6,6,paint});
        a += 7;
    }
    fromPaint(mesh, print(std::move(sides), [](Vec p) {
        const double u = (p.x+.010)*1190;
        return std::array{sign(p.y)*u+9,(p.z+.057)*1160+.17*u};
    }, name));
    std::vector<Stroke> checks, slots;
    for (int x = -4; x < 4; ++x)
        for (int z : {-1,0})
            if ((x+z)%2) checks.push_back({8.*x,8.*x,8.*(x+1),8.*(x+1),8.*z,8.*(z+1),cream});
    for (const auto [left,right] : {std::array{-28.,-3.},std::array{3.,28.}})
        for (double height : {-83.,-76.,-69.})
            slots.push_back({left,left,right,right,height-2.1,height+2.1,0x0d1117});
    fromPaint(mesh, print(std::move(rear), [](Vec p) { return std::array{p.y*1000,(p.z+.044)*1000}; }, checks));
    fromPaint(mesh, print(std::move(nose), [](Vec p) { return std::array{p.y*1000,p.z*1000}; }, slots));
}

std::vector<Vertex> hardware()
{
    Builder mesh(coachwork::Part::helmet);
    constexpr struct { double radius, start, end; Colour paint; double gloss; } rods[]{
        {.0114,.106,.115,seal,.13}, {.0094,.115,.117,washer,.50},
        {.0079,.117,.118,0xb3afac,.78}, {.0054,.118,.1185,0x66656d,.60}
    };
    for (const double side : {-1.,1.}) {
        for (const auto [radius,start,end,paint,gloss] : rods)
            mesh.rod(pivot+Vec{0,side*start,0},pivot+Vec{0,side*end,0},radius,paint,32,gloss,true);
        const auto slot = [&](int i, int j) {
            return pivot + Vec{.002*i+.0007*j,side*.11865,.0035*i-.0004*j};
        };
        mesh.face(seal,{slot(-1,-1),slot(1,-1),slot(1,1),slot(-1,1)},.15);
    }
    return mesh.finish().vertices;
}

void liner(std::vector<Vertex>& mesh)
{
    constexpr std::array<std::array<double,3>,15> rings{{
        {-.013,.068,.039}, {-.004,.064,.037}, {.003,.064,.036}, {.010,.065,.037},
        {.013,.068,.039}, {.014,.073,.043}, {.014,.074,.044}, {.013,.075,.045},
        {.010,.080,.051}, {.009,.089,.062}, {.015,.099,.069}, {.017,.102,.070},
        {.005,.100,.074}, {-.023,.096,.076}, {-.053,.092,.074}
    }};
    Grid grid(rings.size());
    for (std::size_t row = 0; row < rings.size(); ++row) {
        const auto [forward,width,height] = rings[row];
        for (std::size_t i = 0; i < 97; ++i) {
            const double arc = sample(-pi,pi,i,97);
            const double c = std::cos(arc), s = std::sin(arc);
            const double y = sign(s)*std::pow(std::abs(s),.67), z = sign(c)*std::pow(std::abs(c),.67);
            const double x = .064-.031*y*y+.017*std::pow(std::max(-z,0.),3);
            grid[row].push_back({{x+forward,width*y,-.026+height*z},{}});
        }
    }
    patch(mesh,grid,[](std::size_t row,auto) {
        const Vec base{.14,.14,.18};
        if (row == 3 || row == 4) return base+Vec{.064,.064,.064};
        return row == 6 ? base*.4 : base;
    },.09,false);
}

std::vector<Vertex> makeShell()
{
    constexpr std::size_t mouthFirst = 48, mouthLast = 145, arcCount = 193;
    std::array<double,arcCount> arc{}, lower{}, upper{}, jaw{}, belt{};
    for (std::size_t j = 0; j < arcCount; ++j) {
        const double a = j < mouthFirst ? sample(-pi,-portLimit,j,49) :
            j < mouthLast ? sample(-portLimit,portLimit,j-mouthFirst,97) :
            sample(portLimit,pi,j-(mouthLast-1),49);
        const double turn = std::clamp((std::abs(a)-.96)/(portLimit-.96),0.,1.);
        const double corner = 1-std::sqrt(1-turn*turn);
        arc[j] = a;
        lower[j] = -.0595+.020*corner;
        upper[j] = .027-.023*corner;
        jaw[j] = -.089+.011*(1-std::cos(a));
        belt[j] = pivot.z-.004*std::cos(a);
    }
    std::vector<Vertex> shell, cheeks, dome;
    using Extent = std::array<std::size_t,2>;
    constexpr Extent all{0,arcCount}, mouth{mouthFirst,mouthLast};
    const auto offset = [](const auto& heights, double shift = 0.) {
        return [&heights,shift](std::size_t j) { return heights[j]+shift; };
    };
    const auto flat = [](double height) { return [height](std::size_t) { return height; }; };
    const auto panel = [&](auto low, auto high, std::size_t divisions, Colour paint,
                           double gloss, Extent span, std::vector<Vertex>& exterior) {
        const auto [first,last] = span;
        Grid outer(divisions+1), inner(divisions+1);
        for (std::size_t i = 0; i <= divisions; ++i) {
            for (std::size_t j = first; j < last; ++j) {
                const auto surface = profile(arc[j],sample(low(j),high(j),i,divisions+1));
                outer[i].push_back(surface);
                inner[i].push_back({surface.point-surface.normal*.006,surface.normal*(-1)});
            }
        }
        patch(exterior,outer,paint,gloss);
        patch(shell,inner,foam,.04);
    };
    constexpr double base = sections.front().height;
    panel(flat(base),flat(-.111),6,seal,.13,all,shell);
    panel(flat(-.111),offset(jaw,-.020),4,ink,.40,all,shell);
    panel(offset(jaw,-.020),offset(jaw,-.0165),1,violet,.40,all,shell);
    panel(offset(jaw,-.0165),offset(jaw,-.014),1,ink,.40,all,shell);
    panel(offset(jaw,-.014),offset(jaw,-.005),3,turquoise,.40,all,shell);
    panel(offset(jaw,-.005),offset(jaw),1,cream,.40,all,shell);
    panel(offset(jaw),offset(lower,-.003),6,indigo,.40,all,cheeks);
    panel(offset(lower,-.003),offset(lower),1,seal,.16,mouth,shell);
    panel(offset(upper),offset(upper,.003),1,seal,.16,mouth,shell);
    for (const Extent span : {Extent{0,49},Extent{144,arcCount}}) {
        panel(offset(lower,-.003),offset(belt,-.015),7,indigo,.40,span,cheeks);
        panel(offset(belt,-.015),offset(belt,-.010),1,ink,.40,span,shell);
        panel(offset(belt,-.010),offset(belt),2,turquoise,.40,span,shell);
        panel(offset(belt),offset(belt,.011),2,cream,.40,span,shell);
        panel(offset(belt,.011),offset(belt,.014),1,ink,.40,span,shell);
        panel(offset(belt,.014),offset(upper,.003),4,indigo,.40,span,shell);
    }
    chin(shell,cheeks);
    panel(offset(upper,.003),flat(.118),36,indigo,.46,all,dome);
    panel(flat(.118),flat(.12511),10,indigo,.46,all,dome);

    const auto rolledEdge = [&](std::size_t count, auto surfaceAt) {
        Grid edge(2);
        for (std::size_t j = 0; j < count; ++j) {
            const auto [p,n] = surfaceAt(j);
            edge[0].push_back({p,{}});
            edge[1].push_back({p-n*.006,{}});
        }
        patch(shell,edge,seal,.11,false);
    };
    rolledEdge(arcCount,[&](std::size_t j) { return profile(arc[j],base); });
    for (const auto* heights : {&lower,&upper}) {
        rolledEdge(mouthLast-mouthFirst,[&](std::size_t j) {
            return profile(arc[j+mouthFirst],(*heights)[j+mouthFirst]);
        });
    }
    for (double side : {-1.,1.}) {
        rolledEdge(15,[&](std::size_t j) {
            return profile(side*portLimit,sample(lower[mouthFirst],upper[mouthFirst],j,15));
        });
    }
    Builder cap(coachwork::Part::helmet);
    for (std::size_t j = 0; j+1 < arcCount; ++j) {
        const auto [a,na] = profile(arc[j],.12511);
        const auto [b,nb] = profile(arc[j+1],.12511);
        cap.face(violet,{a,b,{-.0054,0,sections.back().height}},.46,{na,nb,{0,0,1}});
    }
    append(dome,cap.finish().vertices);
    append(shell,hardware());
    liner(shell);
    crown(shell,dome);
    orient(shell);
    return shell;
}

Surface lens(double angle, double t, double offset)
{
    const double q = std::clamp(std::abs(angle)/visorLimit,0.,1.);
    const double rise = std::sqrt(1-.969*std::pow(q,6));
    const double z = -.016+.007*q*q+t*.049*rise;
    const double clearance = .007*std::pow(std::max(t,0.),1.4)*std::clamp((1.52-std::abs(angle))/.38,0.,1.);
    return profile(angle,z,offset+.0018*(1-t*t)+clearance);
}

Row lensRow(double t, double offset, double facing = 1)
{
    Row row;
    for (std::size_t j = 0; j < 145; ++j) {
        auto point = lens(sample(-visorLimit,visorLimit,j,145),t,offset);
        point.normal = point.normal*facing;
        row.push_back(point);
    }
    return row;
}

std::vector<Vertex> makeVisor()
{
    Grid sheet;
    for (std::size_t i = 0; i < 24; ++i) sheet.push_back(lensRow(sample(-.941,.941,i,24),.0059));
    std::vector<Vertex> visor;
    patch(visor,sheet,Colour{0xc1e7f1},.10);
    orient(visor);
    return visor;
}

std::vector<Vertex> makeRim()
{
    std::vector<Vertex> rim;
    constexpr struct { double low, high; Colour paint; double shine; } strips[]{
        {-1,-.958,seal,.17}, {-.958,-.941,0x646668,.52},
        {.941,.958,0x646668,.52}, {.958,1,seal,.17}
    };
    for (const auto [low,high,paint,shine] : strips) {
        patch(rim,{lensRow(low,.0059),lensRow(high,.0059)},paint,shine);
        patch(rim,{lensRow(low,.0038,-1),lensRow(high,.0038,-1)},Colour{0x141725},.16);
    }
    Builder posts(coachwork::Part::helmet);
    constexpr struct { double radius, start, end; Colour paint; } studs[]{
        {.0041,-.001,.0012,graphite}, {.0033,.0012,.0025,0xa6b0bb}, {.0017,.0025,.0027,0x424b5c}
    };
    for (const double side : {-1.,1.}) {
        patch(rim,{lensRow(side,.0038),lensRow(side,.0059)},seal,.18,false);
        Grid tabs(2);
        for (std::size_t i = 0; i < tabs.size(); ++i)
            for (std::size_t j = 0; j < 28; ++j)
                tabs[i].push_back(lens(side*visorLimit,sample(-1,1,j,28),i ? .0059 : .0038));
        patch(rim,tabs,seal,.18,false);

        const auto [p,n] = lens(side*.84,.39,.0059);
        for (const auto [radius,start,end,paint] : studs)
            posts.rod(p+n*start,p+n*end,radius,paint,16,.65,true);
    }
    append(rim,posts.finish().vertices);
    orient(rim);
    return rim;
}

} // namespace

Helmet makeHelmet()
{
    return {makeShell(),makeRim(),makeVisor()};
}

} // namespace df::helmet_export
