#include "academy_cuda.hpp"

#include "random_stream.hpp"

#include <chrono>
#include <iostream>

namespace {

using namespace df;
using namespace df::academy;

Sequence example(unsigned seed) {
    Sequence result{};
    RandomStream random(seed);
    float memory = 0;
    for (std::size_t tick = 0; tick < brain::window; ++tick) {
        auto& x = result.x[tick];
        auto& y = result.y[tick];
        for (auto& input : x) input = static_cast<float>(random.uniform(-1, 1));
        memory = .9f * memory + .1f * x[4];
        for (std::size_t j = 0; j < y.size(); ++j) y[j] = .5f + .2f * x[j] + .2f * memory;
        y[11] = tick > 40 ? 1.f : 0.f;
        y[12] = x[0] > .5f ? 1.f : 0.f;
    }
    return result;
}

struct Parity {
    double maxParameter = 0, maxMoment = 0, maxOutput = 0;
};

Parity compare(CudaTraining& gpu, unsigned width, Transfer mode) {
    std::array<Sequence, 7> sequences;
    std::array<const Sequence*, 7> training;
    for (unsigned i = 0; i < sequences.size(); ++i) {
        sequences[i] = example(i + 1989);
        training[i] = &sequences[i];
    }
    const auto heldOut = example(99);
    Network initial(width);
    initialise(initial, 330);
    Network cpu = initial, cuda = initial;
    Optimizer cpuAdam(width), gpuAdam(width);
    Parity result;
    const auto compareWeights = [&] {
        for (std::size_t b = 0; b < Network::count; ++b) {
            const auto& from = initial.weights[b];
            for (std::size_t i = 0; i < from.size(); ++i) {
                const auto a = cpu.weights[b][i], g = cuda.weights[b][i];
                if (frozenParameter(b, i, width, mode)) require(a == from[i] && g == from[i], "Training changed a frozen weight.");
                result.maxParameter = std::max(result.maxParameter, std::abs(double(a) - g));
                result.maxMoment = std::max(result.maxMoment,
                    std::abs(double(cpuAdam.first.weights[b][i]) - gpuAdam.first.weights[b][i]));
            }
        }
    };
    gpu.beginPhase(training, width, 7, mode);
    trainEpoch(cpu, cpuAdam, training, .002f, 5, 7, 1, mode);
    gpu.trainEpoch(cuda, gpuAdam, .002f, 5);
    compareWeights();
    require(result.maxMoment < 2e-6, "CUDA BPTT gradients differ from the CPU Adam first moments.");

    // Continue with a different batch size to exercise a leftover mini-batch
    // and uploading an optimizer checkpoint with nonzero Adam moments.
    gpu.beginPhase(training, width, 4, mode);
    for (unsigned epoch = 0; epoch < 5; ++epoch) {
        trainEpoch(cpu, cpuAdam, training, .002f, 6 + epoch, 4, 2, mode);
        gpu.trainEpoch(cuda, gpuAdam, .002f, 6 + epoch);
    }
    compareWeights();
    brain::State cpuState{}, gpuState{};
    for (const auto& input : heldOut.x) {
        const auto a = step(cpu, input, cpuState), b = step(cuda, input, gpuState);
        for (std::size_t channel = 0; channel < a.size(); ++channel)
            result.maxOutput = std::max(result.maxOutput, std::abs(double(a[channel]) - b[channel]));
    }
    const auto loss = [&](const Network& network) {
        Network gradient(width);
        return backprop(network, heldOut, gradient, mode);
    };
    require(cpuAdam.steps == 11 && gpuAdam.steps == cpuAdam.steps, "CPU and CUDA used different Adam step counts.");
    require(result.maxParameter < 2e-4 && result.maxMoment < 2e-6 && result.maxOutput < 2e-4,
            "CPU and CUDA fitting no longer agree on the recurrent model.");
    require(loss(cuda) < .95 * loss(initial) && std::abs(loss(cuda) - loss(cpu)) < 2e-5,
            "CUDA fitting failed to improve the held-out sequence consistently with the CPU.");
    return result;
}

} // namespace

int main() {
    try {
        CudaTraining gpu;
        std::cout << "DF-89 CUDA tests on " << gpu.deviceName() << '\n';
        for (const auto& [width, mode] : std::array{
                 std::pair{64u, Transfer::expand}, std::pair{128u, Transfer::full}, std::pair{128u, Transfer::widen}}) {
            const auto start = std::chrono::steady_clock::now();
            const auto result = compare(gpu, width, mode);
            std::cout << width << " units, mode " << static_cast<int>(mode) << " maximum differences: weights "
                      << result.maxParameter << ", first moment " << result.maxMoment << ", held-out outputs "
                      << result.maxOutput << ", seconds "
                      << std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count() << '\n';
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "DF-89 CUDA tests failed: " << error.what() << '\n';
        return 1;
    }
}
