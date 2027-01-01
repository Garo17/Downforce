#include "academy_cuda.hpp"
#include "academy_cuda_layout.hpp"

#include "random_stream.hpp"

#include <future>
#include <numeric>

namespace df::academy {
namespace {

using namespace brain;
using enum Network::Block;

struct Frame {
    State before, reset, keep, candidate, candidateRecurrence, after;
};

float hiddenDot(unsigned width, const float* weights, const float* values) {
    return width == 64 ? detail::dot<64>(weights, values) : detail::dot<hidden>(weights, values);
}

void accumulate(float* target, const float* source, std::size_t length, float factor) {
#if defined(_M_X64) || defined(__SSE2__)
    const auto amount = _mm_set1_ps(factor);
    for (std::size_t i = 0; i < length; i += 4)
        _mm_storeu_ps(target + i, _mm_add_ps(_mm_loadu_ps(target + i), _mm_mul_ps(amount, _mm_loadu_ps(source + i))));
#else
    for (std::size_t i = 0; i < length; ++i) target[i] += factor * source[i];
#endif
}

Outputs forward(const Network& model, const Inputs& x, State& state, Frame* frame = nullptr) {
    const auto width = model.width;
    const auto& w = model.weights;
    const auto before = state;
    if (frame) frame->before = before;
    const auto input = [&](std::size_t row) {
        return detail::dot<nInputs>(w[wi].data() + row * nInputs, x.data()) + w[bi][row];
    };
    const auto recurrent = [&](std::size_t row) {
        return hiddenDot(width, w[wh].data() + row * width, before.data()) + w[bh][row];
    };
    for (std::size_t i = 0; i < width; ++i) {
        const float reset = detail::sigmoid(input(i) + recurrent(i));
        const float keep = detail::sigmoid(input(i + width) + recurrent(i + width));
        const float memory = recurrent(i + 2 * width);
        const float candidate = std::tanh(input(i + 2 * width) + reset * memory);
        state[i] = candidate + keep * (before[i] - candidate);
        if (frame) {
            frame->reset[i] = reset;
            frame->keep[i] = keep;
            frame->candidate[i] = candidate;
            frame->candidateRecurrence[i] = memory;
        }
    }
    if (frame) frame->after = state;
    Outputs y{};
    for (std::size_t i = 0; i < nOutputs; ++i)
        y[i] = hiddenDot(width, w[out].data() + i * width, state.data()) + w[bias][i];
    return y;
}

} // namespace

bool frozenParameter(std::size_t block, std::size_t index, std::size_t width, Transfer mode) {
    using enum Network::Block;
    using brain::nInputs;
    if (mode == Transfer::widen) {
        switch (block) {
        case wi: return (index / nInputs) % width < 64;
        case wh: return (index / width) % width < 64;
        case bi:
        case bh: return index % width < 64;
        case out: return index % width < 64;
        case bias: return true;
        }
    } else if (mode == Transfer::expand) {
        switch (block) {
        case wi: return index % nInputs < legacyInputs;
        case wh:
        case bi:
        case bh: return true;
        case out: return index / width < legacyOutputs;
        case bias: return index < legacyOutputs;
        }
    }
    return false;
}

namespace {

void adam(Network& model, Optimizer& optimizer, const Network& gradient,
          float rate, std::size_t sequences, Transfer mode) {
    const auto width = model.width;
    const float inverse = 1.f / static_cast<float>(sequences);
    double squares = 0;
    const auto& values = gradient.weights;
    for (std::size_t block = 0; block < values.size(); ++block) {
        for (std::size_t i = 0; i < values[block].size(); ++i) {
            if (!frozenParameter(block, i, width, mode)) {
                const double g = values[block][i] * inverse;
                squares += g * g;
            }
        }
    }
    require(std::isfinite(squares), "The DF-89 recurrent gradient diverged.");
    const auto norm = std::sqrt(squares);
    const float clip = inverse * static_cast<float>(std::min(1., 1. / (norm + 1e-6)));
    ++optimizer.steps;
    const double steps = static_cast<double>(optimizer.steps);
    const double correctFirst = 1. - std::pow(.9, steps);
    const double correctSecond = std::sqrt(1. - std::pow(.999, steps));
    const float decay = mode == Transfer::full ? 1.f - .001f * rate : 1.f;
    for (std::size_t block = 0; block < values.size(); ++block) {
        for (std::size_t i = 0; i < values[block].size(); ++i) {
            if (frozenParameter(block, i, width, mode)) continue;
            const float g = values[block][i] * clip;
            auto& m = optimizer.first.weights[block][i];
            auto& v = optimizer.second.weights[block][i];
            auto& parameter = model.weights[block][i];
            m = .9f * m + .1f * g;
            v = .999f * v + .001f * g * g;
            parameter = decay * parameter - static_cast<float>((rate / correctFirst) * m / (std::sqrt(v) / correctSecond + 1e-8));
            require(std::isfinite(parameter), "The DF-89 recurrent parameters diverged.");
        }
    }
}

} // namespace

void initialise(Network& model, unsigned seed) {
    RandomStream rng(seed);
    const double range = 1. / std::sqrt(model.width);
    for (auto& weights : model.weights)
        for (auto& val : weights) val = static_cast<float>(rng.uniform(-range, range));
    for (unsigned i = 0; i < model.width; ++i)
        model.weights[bi][model.width + i] = -1.f + 5.f * static_cast<float>(i) / (model.width - 1);
}

void transfer(Network& model, const Network& teacher, std::size_t inputs, std::size_t outputs) {
    require(model.width == teacher.width && inputs <= nInputs && outputs <= nOutputs,
            "DF-89 reference model uses a different schema.");
    const auto width = model.width;
    auto& w = model.weights;
    const auto& src = teacher.weights;
    for (std::size_t r = 0; r < 3 * width; ++r)
        std::copy_n(src[wi].data() + r * nInputs, inputs, w[wi].data() + r * nInputs);
    for (auto block : {wh, bi, bh}) w[block] = src[block];
    std::copy_n(src[out].begin(), outputs * width, w[out].begin());
    std::copy_n(src[bias].begin(), outputs, w[bias].begin());
}

void widen(Network& model, const Network& teacher) {
    require(model.width >= teacher.width, "Cannot widen into a smaller DF-89 recurrent model.");
    const auto width = model.width, previous = teacher.width;
    for (std::size_t gate = 0; gate < 3; ++gate) {
        for (std::size_t i = 0; i < previous; ++i) {
            const auto src = gate * previous + i, dst = gate * width + i;
            auto& w = model.weights;
            const auto& old = teacher.weights;
            std::copy_n(old[wi].data() + src * nInputs, nInputs, w[wi].data() + dst * nInputs);
            std::fill_n(w[wh].data() + dst * width, width, 0.f);
            std::copy_n(old[wh].data() + src * previous, previous, w[wh].data() + dst * width);
            w[bi][dst] = old[bi][src];
            w[bh][dst] = old[bh][src];
        }
    }
    auto& output = model.weights[out];
    std::fill(output.begin(), output.end(), 0.f);
    for (std::size_t j = 0; j < nOutputs; ++j)
        std::copy_n(teacher.weights[out].data() + j * previous, previous, output.data() + j * width);
    model.weights[bias] = teacher.weights[bias];
}

Inputs normalize(const Inputs& input, const Inputs& mean, const Inputs& scale) {
    Inputs normalized{};
    for (std::size_t j = 0; j < nInputs; ++j)
        normalized[j] = std::clamp((input[j] - mean[j]) * scale[j], -4.f, 4.f);
    return normalized;
}

Outputs step(const Network& model, const Inputs& x, State& state) {
    return forward(model, x, state);
}

double backprop(const Network& model, const Sequence& sequence, Network& gradient, Transfer mode) {
    require(model.width == gradient.width, "DF-89 gradient width differs from the model.");
    const auto width = model.width;
    std::array<Frame, window> frames;
    std::array<Outputs, window> outputs;
    State state{};
    for (std::size_t t = 0; t < window; ++t)
        outputs[t] = forward(model, sequence.x[t], state, &frames[t]);

    double loss = 0.;
    State stateGradient{};
    const auto& w = model.weights;
    auto& grad = gradient.weights;
    for (std::size_t t = window; t-- > 0;) {
        const auto& frame = frames[t];
        for (std::size_t o = 0; o < nOutputs; ++o) {
            const float target = sequence.y[t][o];
            const float error = outputs[t][o] - target;
            const float weight = gpu::lossWeight(static_cast<unsigned>(t), static_cast<unsigned>(o), target,
                                                 mode == Transfer::expand);
            const float delta = 2.f * error * weight;
            loss += double(error) * error * weight;
            grad[bias][o] += delta;
            accumulate(grad[out].data() + o * width, frame.after.data(), width, delta);
            accumulate(stateGradient.data(), w[out].data() + o * width, width, delta);
        }
        State previousGradient{};
        for (std::size_t i = 0; i < width; ++i) {
            const float dh = stateGradient[i];
            const float keep = frame.keep[i], reset = frame.reset[i], candidate = frame.candidate[i];
            const float candidateGrad = dh * (1 - keep) * (1 - candidate * candidate);
            const float keepGrad = dh * (frame.before[i] - candidate) * keep * (1 - keep);
            const float resetGrad = candidateGrad * frame.candidateRecurrence[i] * reset * (1 - reset);
            previousGradient[i] += dh * keep;
            const std::array input{resetGrad, keepGrad, candidateGrad};
            const std::array recurrent{resetGrad, keepGrad, candidateGrad * reset};
            for (std::size_t gate = 0; gate < 3; ++gate) {
                const auto row = gate * width + i;
                grad[bi][row] += input[gate];
                grad[bh][row] += recurrent[gate];
                accumulate(grad[wi].data() + row * nInputs, sequence.x[t].data(), nInputs, input[gate]);
                accumulate(grad[wh].data() + row * width, frame.before.data(), width, recurrent[gate]);
                accumulate(previousGradient.data(), w[wh].data() + row * width, width, recurrent[gate]);
            }
        }
        stateGradient = previousGradient;
    }
    return loss;
}

void trainEpoch(Network& model, Optimizer& optimizer, std::span<const Sequence* const> examples,
                float rate, unsigned seed, unsigned batch, unsigned workers, Transfer mode) {
    require(!examples.empty() && batch && workers && rate > 0, "Invalid DF-89 training batch.");
    std::vector<const Sequence*> order(examples.begin(), examples.end());
    RandomStream(seed).shuffle(order);
    // Use the same contiguous partitions at every worker count, so resuming
    // on a different CPU preserves the order of floating-point accumulation.
    constexpr std::size_t partitionSize = 8;
    for (std::size_t begin = 0; begin < order.size(); begin += batch) {
        const auto end = std::min(begin + batch, order.size());
        Network gradient(model.width);
        const auto chunk = [&](std::size_t start) {
            Network partial(model.width);
            for (std::size_t n = start; n < std::min(start + partitionSize, end); ++n)
                (void)backprop(model, *order[n], partial, mode);
            return partial;
        };
        const auto add = [&](const Network& partial) {
            for (std::size_t b = 0; b < Network::count; ++b) {
                auto& values = gradient.weights[b];
                const auto& addend = partial.weights[b];
                // Every parameter array has a width divisible by four.
                accumulate(values.data(), addend.data(), values.size(), 1.f);
            }
        };
        if (workers == 1) {
            for (auto n = begin; n < end; n += partitionSize) add(chunk(n));
        } else {
            std::vector<std::future<Network>> jobs;
            for (auto n = begin; n < end;) {
                jobs.clear();
                for (unsigned i = 0; i < workers && n < end; ++i, n += partitionSize)
                    jobs.push_back(std::async(std::launch::async, chunk, n));
                for (auto& pending : jobs) add(pending.get());
            }
        }
        adam(model, optimizer, gradient, rate, end - begin, mode);
    }
}

void distill(const Network& model, Sequence& sequence) {
    State state{};
    for (std::size_t t = 0; t < window; ++t) {
        auto x = sequence.x[t];
        std::fill(x.begin() + legacyInputs, x.end(), 0.f);
        const auto output = step(model, x, state);
        std::copy_n(output.begin(), legacyOutputs, sequence.y[t].begin());
    }
}

std::array<Outputs, 2> validate(const Network& model, std::span<const Sequence> tests) {
    require(!tests.empty(), "DF-89 validation requires a complete held-out window.");
    std::array<Outputs, 2> mse{};
    for (const auto& sequence : tests) {
        State state{};
        for (std::size_t t = 0; t < window; ++t) {
            const auto prediction = step(model, sequence.x[t], state);
            if (t < window / 2) continue;
            State empty{};
            const auto reset = step(model, sequence.x[t], empty);
            for (std::size_t j = 0; j < nOutputs; ++j) {
                const auto fullError = prediction[j] - sequence.y[t][j];
                const auto resetError = reset[j] - sequence.y[t][j];
                mse[0][j] += resetError * resetError;
                mse[1][j] += fullError * fullError;
            }
        }
    }
    for (auto& row : mse)
        for (auto& error : row) error /= static_cast<float>(tests.size() * (window / 2));
    return mse;
}

} // namespace df::academy
