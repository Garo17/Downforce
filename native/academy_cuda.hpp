#pragma once

#include "academy_internal.hpp"

#include <memory>

namespace df::academy {

bool frozenParameter(std::size_t block, std::size_t index, std::size_t width, Transfer mode);

class CudaTraining {
public:
    CudaTraining();
    ~CudaTraining();
    const std::string& deviceName() const;
    void beginPhase(std::span<const Sequence* const> examples, unsigned width, unsigned batch, Transfer mode);
    void trainEpoch(Network& model, Optimizer& optimizer, float rate, unsigned seed);

private:
    class Impl;
    std::unique_ptr<Impl> impl_;
};

} // namespace df::academy
