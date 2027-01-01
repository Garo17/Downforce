#include "coachwork_internal.hpp"

namespace df::coachwork::detail {

std::vector<std::array<double, 2>> circle(int n)
{
    std::vector<std::array<double, 2>> samples;
    samples.reserve(n);
    for (int i = 0; i < n; ++i) {
        const double angle = tau * i / n;
        samples.push_back({std::cos(angle), std::sin(angle)});
    }
    return samples;
}

void Builder::triangle(Colour colour, const std::array<Vec,3>& points, double shine,
                       std::array<Vec,3> normals)
{
    // Compute flat faces from the actual float positions sent to the GPU.
    std::array<Point, 3> packed{points[0].point(), points[1].point(), points[2].point()};
    const Vec p = vec(packed[0]);
    const Vec flat = (vec(packed[1])-p).cross(vec(packed[2])-p);
    if (flat.dot(flat) == 0) return;
    if (normals[0].dot(normals[0]) == 0) normals.fill(flat.unit());
    if (flat.dot(normals[0] + normals[1] + normals[2]) < 0) {
        std::swap(packed[0], packed[2]);
        std::swap(normals[0], normals[2]);
    }
    const Point rgb{float((colour >> 16) & 255) / 255.f, float((colour >> 8) & 255) / 255.f,
                    float(colour & 255) / 255.f};
    for (std::size_t i = 0; i < packed.size(); ++i)
        mesh.vertices.push_back({packed[i], normals[i].point(), rgb, float(shine)});
}

void Builder::face(Colour colour, std::span<const Vec> points, double shine,
                   std::span<const Vec> normals)
{
    for (std::size_t i = 2; i < points.size(); ++i) {
        const std::array<Vec, 3> directions = normals.empty() ? std::array<Vec, 3>{} :
            std::array<Vec, 3>{normals[0], normals[i-1], normals[i]};
        triangle(colour, {points[0], points[i-1], points[i]}, shine, directions);
    }
}

void Builder::surface(Colour colour, std::span<const Surface> points, double shine)
{
    for (std::size_t i = 2; i < points.size(); ++i)
        triangle(colour, {points[0].point, points[i-1].point, points[i].point}, shine,
                 {points[0].normal, points[i-1].normal, points[i].normal});
}

void Builder::box(Vec c, Vec e, Colour colour, double shine)
{
    const Vec h = e * .5;
    const std::array<Vec, 8> p{{
        c + Vec{-h.x,-h.y,-h.z}, c + Vec{h.x,-h.y,-h.z},
        c + Vec{h.x,h.y,-h.z}, c + Vec{-h.x,h.y,-h.z},
        c + Vec{-h.x,-h.y,h.z}, c + Vec{h.x,-h.y,h.z},
        c + Vec{h.x,h.y,h.z}, c + Vec{-h.x,h.y,h.z},
    }};
    face(colour, {p[4],p[5],p[6],p[7]}, shine);
    face(colour, {p[3],p[2],p[1],p[0]}, shine);
    for (int i = 0; i < 4; ++i) {
        const int j = (i + 1) % 4;
        face(colour, {p[i],p[j],p[j+4],p[i+4]}, shine);
    }
}

void Builder::rod(Vec a, Vec b, double radius, Colour colour, int n, double shine, bool caps)
{
    const Vec d = (b-a).unit();
    const Vec u = (std::abs(d.z) < .99 ? Vec{d.y,-d.x,0} : Vec{0,d.z,-d.y}).unit();
    const Vec v = u.cross(d);
    std::vector<Vec> start, end, normals;
    for (const auto [c,s] : circle(n)) {
        const Vec normal = u*c + v*s;
        start.push_back(a + normal*radius);
        end.push_back(b + normal*radius);
        normals.push_back(normal);
    }
    for (int i = 0; i < n; ++i) {
        const int j = (i + 1) % n;
        face(colour, {start[i],end[i],end[j],start[j]}, shine,
             {normals[i],normals[i],normals[j],normals[j]});
    }
    if (caps) {
        face(colour, start, shine);
        std::reverse(end.begin(), end.end());
        face(colour, end, shine);
    }
}

void Builder::ball(Vec centre, Vec radii, Colour colour, double shine, int n, int m)
{
    std::vector<Surface> previous, row;
    const auto meridian = circle(n);
    for (int j = 1; j < m; ++j) {
        const double angle = pi * j / m;
        const double sn = std::sin(angle), cs = std::cos(angle);
        for (const auto [a,b] : meridian) {
            const Vec offset{radii.x*a*sn, radii.y*b*sn, radii.z*cs};
            row.push_back({centre+offset, Vec{a*sn/radii.x,b*sn/radii.y,cs/radii.z}.unit()});
        }
        for (int i = 0; i < n; ++i) {
            const int k = (i + 1) % n;
            if (j == 1)
                surface(colour, {{centre+Vec{0,0,radii.z}, {0,0,1}}, row[i], row[k]}, shine);
            else
                surface(colour, {previous[i], row[i], row[k], previous[k]}, shine);
            if (j == m - 1)
                surface(colour, {{centre-Vec{0,0,radii.z}, {0,0,-1}}, row[k], row[i]}, shine);
        }
        std::swap(previous, row);
        row.clear();
    }
}

void roundel(Builder& mesh, int number, const Mapping& map, double shine, bool small, bool flat)
{
    auto disk = [&](Colour colour, double x, double y, double rx, double ry, double z) {
        const int sides = rx > .2 ? (small ? 22 : 30) : 16;
        const int rings = flat ? 1 : (rx > .2 ? (small ? 6 : 8) : 3);
        std::vector<Surface> previous, row;
        const auto angles = circle(sides);
        for (int j = 1; j <= rings; ++j) {
            for (const auto [u,v] : angles)
                row.push_back(map(x + rx*u*j/rings, y + ry*v*j/rings, z));
            for (int i = 0; i < sides; ++i) {
                const int k = (i+sides-1) % sides;
                if (j == 1) mesh.surface(colour, {map(x,y,z),row[k],row[i]}, shine);
                else mesh.surface(colour, {previous[k],row[k],row[i],previous[i]}, shine);
            }
            std::swap(previous, row);
            row.clear();
        }
    };
    auto stroke = [&](std::initializer_list<std::array<double,2>> path) {
        for (auto p = path.begin(), q = p+1; q != path.end(); ++p, ++q) {
            const auto [x,y] = *p;
            const auto [u,v] = *q;
            const double dx = u-x, dy = v-y;
            const auto side = Vec{dy,-dx,0}.unit();
            const int steps = 1 + int(std::max(std::abs(dx),std::abs(dy)) / .044);
            auto point = [&](int j, double t) {
                return map(x+dx*j/steps+side.x*t, y+dy*j/steps+side.y*t, .015);
            };
            for (int i = 0; i < steps; ++i)
                mesh.surface(ink, {point(i,-.029),point(i+1,-.029),point(i+1,.029),point(i,.029)}, shine);
        }
    };
    const double r = number >= 10 ? .24 : .216;
    disk(ink, 1.033, 0, r+.012, r+.012, .007);
    disk(cream, 1.033, 0, r, r, .010);
    if (number >= 10) {
        auto one = [&](double y) { stroke({{1.085,y-.048},{1.149,y},{.895,y}}); };
        if (number == 11) {
            one(-.053);
            one(.071);
        } else one(-.092);
    }
    switch (number) {
    case 7:
        stroke({{1.14,-.095},{1.14,.096}});
        stroke({{1.14,.067},{1.11,.067},{.9,-.046}});
        break;
    case 8:
        for (double x : {.969,1.098}) {
            disk(ink,x,0,.085,.101,.015);
            disk(cream,x,0,.032,.039,.018);
        }
        break;
    case 9:
        disk(ink,1.09,-.005,.099,.101,.015);
        disk(cream,1.09,-.005,.045,.041,.018);
        stroke({{1.078,.064},{.986,.05},{.924,.004},{.922,-.075}});
        break;
    case 10:
        disk(ink,1.033,.06,.143,.087,.015);
        disk(cream,1.033,.06,.086,.032,.018);
        break;
    case 12:
        stroke({{1.083,.002},{1.143,.044},{1.128,.094},{1.061,.107},{.947,.014},{.92,.014},{.92,.134}});
        break;
    }
}

} // namespace df::coachwork::detail
