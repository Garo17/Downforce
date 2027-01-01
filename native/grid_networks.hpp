#pragma once

#include "advice.hpp"
#include "arrays.hpp"
#include <optional>

namespace df::drivers {

struct Dense {
    std::vector<float> w,b,v,c,u,d;
    unsigned inputs=0;
    std::array<float,3> evaluate(std::span<const float> x, std::span<float> hidden={}) const;
    static Dense from(const npz::Archive& data, std::string name, unsigned first,
                      unsigned in, unsigned h, unsigned k, unsigned out, int driver=-1);
};

struct PilotWeights {
    Dense steer, pedals;
    std::array<double,72> shifts{};
    static PilotWeights from(const npz::Archive& data, int driver);
    int shift(double speed,int gear,bool attack) const;
};

struct Style {
    bool attack=false;
    double lowGear=1, reaction=0, gasRate=0, brakeRate=0;
};

struct PedalFeatures {
    double delta=0, speed=0, load=0, lowGear=1, risk=0, exitPush=0, slip=0, age=0;
    bool attack=false;
    int gear=1;
    std::array<float,20> encode() const;
};

struct Profile {
    std::array<double,3> line{};
    double queueOffset, speed, queueSpeed, exitPush, bias, gap, closing, acceleration;
    double velocity, pairedBias, pairedVelocity;
};

struct Manoeuvre {
    std::vector<double> w,b,v,u;
    unsigned inputs, outputs;
    std::array<double,4> evaluate(std::span<const double> x) const;
};

struct Networks {
    std::array<PilotWeights,26> individual;
    PilotWeights teacher;
    std::array<Style,6> styles{};
    std::array<std::vector<Profile>,6> road;
    std::array<double,2> gate{};
    std::array<Manoeuvre,5> contests;
    std::size_t stations=0;
    int challenge(double mid,double gap,double closing,double space,bool attack) const;
    std::array<double,3> hold(int mode,double mid,double gap) const;
    static std::shared_ptr<Networks> load(const std::filesystem::path& folder);
    void loadPersonal(const npz::Archive& data);
    void loadRoad(const npz::Archive& data);
    void loadPairs(const npz::Archive& data);
};

inline constexpr std::array<std::string_view,5> networkFiles{
    "driver.npz","grid_pedals.npz","grid_drivers.npz","grid_road.npz","grid_racecraft.npz"};

std::shared_ptr<brain::Model> loadModel(const std::filesystem::path& gru,
                                       const std::filesystem::path& data);
std::shared_ptr<brain::Model> loadModel(const std::filesystem::path& gru,
                                       const std::filesystem::path& data,
                                       const std::filesystem::path& candidates);
} // namespace df::drivers
