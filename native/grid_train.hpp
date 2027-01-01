#pragma once
#include "academy.hpp"
#include "grid_networks.hpp"

namespace df::grid_fit {
using Path=std::filesystem::path;
using Example=std::array<float,29>;
using Practice=std::array<std::vector<Example>,26>;

struct Options {
    Path assets,models,teacher,validation,output,corners;
    std::vector<Path> practice;
    std::optional<unsigned> seed,delay;
    unsigned workers=1,epochs=24;
    double strength=.05;
    std::array<bool,26> reduce{};
    std::array<double,26> brakeGain{};
    Options() { brakeGain.fill(1); }
};

Practice collect(const academy::Course& course,const Options& options);
Practice readPractice(const std::vector<Path>& files);
npz::Archive pack(const Practice& data);
npz::Archive fit(const academy::Course& course,const Options& options);
npz::Archive trainRoad(const Options& options);
npz::Archive trainPedals(unsigned epochs,unsigned seed=198926);
void comparePedals(const drivers::Dense& source,const drivers::Dense& candidate);
npz::Archive trainRacecraft(const academy::Course& course);
void saveNew(const Path& output,const npz::Archive& data);
} // namespace df::grid_fit
