#pragma once

#include "circuit.hpp"
#include "export.hpp"

namespace df::asset_export {

inline constexpr unsigned lap = 3780;
inline constexpr double border = 1000;
inline constexpr std::array<double, 3> defaultSun{-.62, -.88, 1};
inline constexpr std::array<float, 3> pitBoxes{-152, -96, -40};
inline constexpr std::array<float, 4> pavingLayout{lap, 315, 28, 2.5f};
inline constexpr int pitIn = -212, pitOut = 48;
inline constexpr double pitWall = 7.25;

struct Course {
    explicit Course(const std::filesystem::path& source);
    Circuit track;
    std::vector<CircuitPoint> normal;
    unsigned columns, rows;
    double sx, sy;
    float low, high;
    std::vector<float> terrain;
    std::vector<Node> nodes;
    std::array<float, 2> extent;
    std::array<float, 4> pitFrame;
    std::array<float, 4> borderSun{float(border), float(defaultSun[0]), float(defaultSun[1]), float(defaultSun[2])};
    std::array<float, 16> sunMatrix;
    std::vector<std::array<float, 3>> probeOrigins;
    double sample(double x, double y) const;
    double sampleSurfaceVertex(float x, float y) const;
    Mesh floor() const;
    Texture coverage() const;
private:
    double sampleGrid(double x, double y) const;
};

Mesh hills(const std::filesystem::path& source);
std::span<const std::string_view, 8> sceneShaders();
std::span<const std::string_view, 2> dashboardShaders();
std::span<const std::string_view, 2> treeShaders();

} // namespace df::asset_export
