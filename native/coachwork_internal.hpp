#pragma once

#include "coachwork.hpp"

#include <algorithm>
#include <cmath>
#include <functional>
#include <initializer_list>
#include <numbers>
#include <span>
#include <string_view>
#include <utility>

namespace df::coachwork::detail {

constexpr double pi = std::numbers::pi, tau = 2 * pi;
using Colour = std::uint32_t;
constexpr Colour ink = 0x091a1d, nickel = 0xb9c3b8, steel = 0x5c6a69, cream = 0xfff1cc,
    gold = 0xd39b46, black = 0x0d1516, chrome = 0xd6ddd9, brass = 0xcc9144,
    gunmetal = 0x344449, leather = 0x8b4625;

struct Vec {
    double x, y, z;
    Vec operator+(Vec b) const { return {x+b.x, y+b.y, z+b.z}; }
    Vec operator-(Vec b) const { return {x-b.x, y-b.y, z-b.z}; }
    Vec operator*(double s) const { return {x*s, y*s, z*s}; }
    Vec operator/(double s) const { return *this * (1 / s); }
    double dot(Vec b) const { return x*b.x + y*b.y + z*b.z; }
    Vec cross(Vec b) const { return {y*b.z-z*b.y, z*b.x-x*b.z, x*b.y-y*b.x}; }
    double length() const { return std::sqrt(dot(*this)); }
    Vec unit() const { return *this / length(); }
    Point point() const { return {float(x), float(y), float(z)}; }
};

inline Vec vec(Point p) { return {p[0], p[1], p[2]}; }

struct Surface {
    Vec point, normal;
};

using Mapping = std::function<Surface(double, double, double)>;

std::vector<std::array<double, 2>> circle(int n);

class Builder {
public:
    explicit Builder(Part part, Vec pivot = {}) : mesh{part, pivot.point(), {}} {}
    void face(Colour colour, std::span<const Vec> points, double shine = .34,
              std::span<const Vec> normals = {});
    void face(Colour colour, std::initializer_list<Vec> points, double shine = .34,
              std::initializer_list<Vec> normals = {})
    {
        face(colour, std::span(points), shine, std::span(normals));
    }
    void surface(Colour colour, std::span<const Surface> points, double shine);
    void surface(Colour colour, std::initializer_list<Surface> points, double shine)
    {
        surface(colour, std::span(points), shine);
    }
    void box(Vec centre, Vec extent, Colour colour, double shine = .3);
    void rod(Vec a, Vec b, double radius, Colour colour = nickel, int n = 6,
             double shine = .65, bool caps = false);
    void ball(Vec centre, Vec radii, Colour colour, double shine = .45, int n = 12, int m = 7);
    std::size_t size() const { return mesh.vertices.size(); }
    bool empty() const { return mesh.vertices.empty(); }
    Mesh finish() { return std::move(mesh); }

private:
    Mesh mesh;
    void triangle(Colour colour, const std::array<Vec,3>& positions, double shine,
                  std::array<Vec,3> normals);
};

void roundel(Builder& mesh, int number, const Mapping& surface, double shine = .42,
             bool small = false, bool flat = false);
void transfer(Builder& mesh, std::string_view name, const Mapping& surface, int limit,
              int horizontal = 1, int vertical = 1);

void makeWings(std::vector<Mesh>& parts, const Spec& spec, Colour colour, Colour stripe);
void makeSidepods(Builder& mesh, const Spec& spec, Colour colour, Colour stripe);
Mesh makeHelmet(int number);

} // namespace df::coachwork::detail
