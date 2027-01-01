#pragma once

#include "pilot.hpp"

#include <memory>

namespace df::pilot {

class CudaFit {
public:
    CudaFit(std::span<const Example> examples, const drivers::Dense& initial, std::size_t batchSize);
    ~CudaFit();

    const std::string& deviceName() const;
    void beginEpoch(std::span<const unsigned> order);
    void update(unsigned offset, unsigned length, float rate, float correction, bool report);
    double loss();
    drivers::Dense weights();

private:
    class Impl;
    std::unique_ptr<Impl> impl_;
};

} // namespace df::pilot
