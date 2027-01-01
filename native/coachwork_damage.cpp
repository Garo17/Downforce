#include "coachwork_internal.hpp"

namespace df::coachwork {
using namespace detail;

namespace {
double unitRange(double x) { return std::clamp(x,0.,1.); }

void foldBody(Vertex& vertex, int damage, bool front)
{
    if (!damage) return;
    const double sign = damage < 0 ? -1 : 1;
    auto [x,y,z] = vec(vertex.position);
    const double end = unitRange((front ? x-1.42 : -1.03-x)+.12);
    const double edge = unitRange((y*sign+.23)*2.1);
    const double fold = end*edge*std::abs(damage)*.5;
    const double crease = std::sin(y*41+x*18);
    x += (front ? -1 : 1)*fold*(.18+crease*.039);
    y -= sign*fold*.102;
    z += fold*((front ? .21 : -.12-.17*unitRange(z-.39))+crease*.035);
    vertex.position = Vec{x,y,z}.point();
    if (fold > .061 && z > .18 && (std::abs(y) > .105 || z > .45)) {
        vertex.colour = {.31f,.32f,.29f};
        if (crease < -.47) vertex.colour = {.08f,.09f,.095f};
        if (crease > .43) vertex.colour = {.91f,.84f,.68f};
        vertex.shine = .25f;
    }
}

void brokenPanel(Vertex& vertex, float baseX, bool front)
{
    const double cut = front ? 1.64 : 1.45, direction = front ? 1 : -1;
    if (baseX*direction <= cut) return;
    auto& [x,y,z] = vertex.position;
    x = float(direction*(cut+.025*std::sin(27*y)));
    y *= .56f;
    z = .21f+.25f*z;
    vertex.colour = {.34f,.35f,.33f};
}

void foldWing(Mesh& mesh, int severity, bool front)
{
    if (std::abs(severity) >= 3) {
        mesh.vertices.clear();
        return;
    }
    if (!severity || mesh.vertices.empty()) return;
    double width = 0;
    for (const auto& vertex : mesh.vertices) width = std::max(width,std::abs(double(vertex.position[1])));
    if (!width) return;
    const double sign = severity < 0 ? -1 : 1;
    for (auto& vertex : mesh.vertices) {
        auto [x,y,z] = vec(vertex.position);
        const double outboard = unitRange((sign*y/width-.36)/.64);
        const double fold = outboard*outboard*std::abs(severity)*.5;
        const double crease = std::sin(y*57+x*26);
        x += (front ? -1 : 1)*fold*(.112+.017*crease);
        y -= sign*.092*fold;
        z += (front ? .215 : -.19)*fold;
        vertex.position = Vec{x,y,z}.point();
        if (fold > .24 && crease > .18) {
            vertex.colour = {.55f,.53f,.49f};
            vertex.shine = .17f;
        }
    }
}
} // namespace

Mesh damaged(const Mesh& base, const Damage& state)
{
    Mesh mesh = base;
    if (mesh.part == Part::frontWing) foldWing(mesh,state.frontWing,true);
    else if (mesh.part == Part::rearWing) foldWing(mesh,state.rearWing,false);
    else if (mesh.part == Part::chassis || mesh.part == Part::sidepods) {
        for (auto& vertex : mesh.vertices) {
            const float x = vertex.position[0];
            foldBody(vertex,state.front,true);
            foldBody(vertex,state.rear,false);
            if (state.frontPanelLost) brokenPanel(vertex,x,true);
            if (state.rearPanelLost) brokenPanel(vertex,x,false);
        }
    }
    return mesh;
}

} // namespace df::coachwork
