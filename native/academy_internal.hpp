#pragma once

#include "academy.hpp"
#include "arrays.hpp"

#include <functional>

namespace df::academy {

void require(bool condition, std::string_view message);
std::string hashFile(const Path& path);
std::string hashBytes(std::string_view bytes);
std::string hashWeights(const Weights& weights);
std::string hashTheta(const Theta& theta);
void replace(const Path& destination, const std::function<void(const Path&)>& write);
std::vector<std::int64_t> integers(const npz::Array& array, const npz::Shape& shape);
void checkOrder(const Order& order);

class RunLock {
public:
    explicit RunLock(const Path& folder);
    ~RunLock();
    RunLock(const RunLock&) = delete;
    RunLock& operator=(const RunLock&) = delete;

private:
#ifdef _WIN32
    void* file_ = nullptr;
#else
    int file_ = -1;
#endif
};

struct Sequence {
    std::array<brain::Inputs, brain::window> x;
    std::array<brain::Outputs, brain::window> y;
};

struct Optimizer {
    Network first, second;
    std::uint64_t steps = 0;
    explicit Optimizer(unsigned width) : first(width), second(width) {}
};

enum class Transfer { full, expand, widen };
void initialise(Network& model, unsigned seed);
void transfer(Network& model, const Network& teacher, std::size_t inputs, std::size_t outputs);
void widen(Network& model, const Network& teacher);
brain::Inputs normalize(const brain::Inputs& input, const brain::Inputs& mean,
                         const brain::Inputs& scale);
brain::Outputs step(const Network& model, const brain::Inputs& x, brain::State& state);
double backprop(const Network& model, const Sequence& sequence, Network& gradient,
                Transfer transferMode = Transfer::full);
void trainEpoch(Network& model, Optimizer& optimizer, std::span<const Sequence* const> examples,
                float rate, unsigned seed, unsigned batch, unsigned workers, Transfer mode);
void distill(const Network& model, Sequence& sequence);
std::array<brain::Outputs, 2> validate(const Network& model, std::span<const Sequence> tests);

struct ValidationChoice {
    std::vector<std::optional<double>> scores;
    std::optional<std::size_t> winner;
};
ValidationChoice chooseOnValidation(std::span<const Rollout> races, std::size_t grids);

constexpr std::array keys{"wi", "wh", "bi", "bh", "out", "bias"};
std::vector<float> setupBlock(const Weights& weights, Network::Block block);
npz::Archive modelArchive(const Weights& weights);
Weights readArchive(const npz::Archive& archive);

} // namespace df::academy
