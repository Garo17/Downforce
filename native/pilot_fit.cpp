#include "pilot_internal.hpp"
#include "pilot_cuda.hpp"
#include "pilot_cuda_layout.hpp"
#include "dense_fit.hpp"

#include <chrono>
#include <numeric>
#include <ostream>

namespace df::pilot {
namespace {

using gpu::firstWidth, gpu::inputCount, gpu::outputCount, gpu::secondWidth;
constexpr std::size_t syntheticCount = 42'000;
static_assert(Features{}.size() == inputCount && Targets{}.size() == outputCount);

using Stream = research::EvolutionStream;

void addExample(std::vector<Example>& examples, const Features& features) {
    drivers::Vision input;
    std::copy(features.begin(), features.end(), input.begin());
    const auto [steer, gas, brake] = labels(input);
    examples.push_back({features, {static_cast<float>(steer), static_cast<float>(gas), static_cast<float>(brake)}});
}

std::vector<Example> collect(const TrainingOptions& options, Stream& random, std::ostream& progress) {
    std::vector<Features> observed;
    auto lap = [&](const Course& course, double pace) {
        const auto demo = demonstrate(course, pace);
        const auto& circuit = *course.physics->circuit;
        progress << circuit.name << (circuit.reverse ? " reverse" : " forward") << " at " << pace << " pace, ";
        if (demo.lap.laps) progress << demo.lap.last << " s, " << demo.observations.size() << " decisions\n";
        else progress << "no valid demonstration lap, " << demo.lap.invalid << " invalid laps, "
                      << demo.lap.contacts << " contacts and " << demo.lap.recoveries << " recoveries\n";
        progress.flush();
        return demo.observations;
    };
    for (auto name : {"Goldstone.png", "Mizuki.png"}) {
        const auto path = options.circuits / name;
        for (bool reverse : {false, true}) {
            const auto examples = lap(Layout{path, {}, reverse}.load(), reverse ? .76 : 1.);
            if (examples.empty()) throw std::runtime_error("No valid shared demonstration on " + pathText(path));
            observed.insert(observed.end(), examples.begin(), examples.end());
        }
    }
    if (options.player) {
        const auto course = options.player->load();
        auto custom = lap(course, 1.);
        const auto slower = lap(course, .76);
        custom.insert(custom.end(), slower.begin(), slower.end());
        if (custom.empty()) throw std::runtime_error("No valid demonstration on the selected circuit. Check its route and start.");
        for (int repetition = 0; repetition < 4; ++repetition)
            observed.insert(observed.end(), custom.begin(), custom.end());
    }
    progress << observed.size() << " driving observations before mirroring\n" << std::flush;

    // NumPy consumes the samples column by column and draws both risk arrays
    // even when the second draw disables the first. Keep the same seed stream.
    std::vector<double> speed(syntheticCount);
    std::vector<Features> synthetic(syntheticCount);
    for (auto& v : speed) v = random.unit() * 55.;
    for (std::size_t i = 0; i < speed.size(); ++i) {
        const auto v = speed[i];
        synthetic[i][0] = static_cast<float>(std::clamp(random.normal(0., .33) * 24. / (v + 4), -1.98, 1.98));
        synthetic[i][1] = static_cast<float>(v / 25. - 1.);
        synthetic[i][3] = v < 24 ? -1.f : v < 35 ? 0.f : 1.f;
    }
    for (auto& example : synthetic) example[2] = static_cast<float>(std::clamp(random.normal(0., .8), -1., 1.));
    for (auto& example : synthetic) example[4] = static_cast<float>(random.unit() * 1.6);
    for (auto& example : synthetic) example[5] = static_cast<float>(random.unit());
    for (auto& example : synthetic) if (random.unit() >= .32) example[5] = 0;
    observed.insert(observed.end(), synthetic.begin(), synthetic.end());

    std::vector<Example> examples;
    examples.reserve(observed.size() * 2);
    for (const auto& input : observed) addExample(examples, input);
    for (auto input : observed) {
        input[0] = -input[0];
        addExample(examples, input);
    }
    return examples;
}

using fitting::Layer, fitting::forward, fitting::propagate, fitting::accumulate, fitting::shuffle;

struct Parameters {
    Layer<inputCount, firstWidth> first;
    Layer<firstWidth, secondWidth> second;
    Layer<secondWidth, outputCount> output;

    explicit Parameters(Stream& random) {
        first.initialize(random);
        second.initialize(random);
        output.initialize(random);
    }

    Parameters() = default;

    drivers::Dense network() const {
        auto vec = [](const auto& values) { return std::vector<float>(values.begin(), values.end()); };
        return {vec(first.weights), vec(first.bias), vec(second.weights), vec(second.bias),
                vec(output.weights), vec(output.bias), inputCount};
    }
};

struct AdamSchedule {
    double meanDecay = 1., varianceDecay = 1.;

    std::pair<float, float> next(double rate) {
        meanDecay *= .9;
        varianceDecay *= .999;
        return {static_cast<float>(rate / (1. - meanDecay)), static_cast<float>(1. / (1. - varianceDecay))};
    }
};

struct Adam {
    Parameters first, second;
    AdamSchedule schedule;

    void update(Parameters& p, const Parameters& gradient, std::size_t batchSize, double rate) {
        const auto [step, correction] = schedule.next(rate);
        const auto scale = 1.f / static_cast<float>(batchSize);
        auto adjust = [&](auto& parameter, auto& mean, auto& variance, const auto& grad) {
            for (std::size_t i = 0; i < parameter.size(); ++i) {
                const auto g = grad[i] * scale;
                mean[i] = .9f * mean[i] + .1f * g;
                variance[i] = .999f * variance[i] + .001f * g * g;
                parameter[i] -= step * mean[i] / (std::sqrt(variance[i] * correction) + 1.e-8f);
            }
        };
        auto layer = [&](auto& parameter, auto& mean, auto& variance, const auto& grad) {
            adjust(parameter.weights, mean.weights, variance.weights, grad.weights);
            adjust(parameter.bias, mean.bias, variance.bias, grad.bias);
        };
        layer(p.first, first.first, second.first, gradient.first);
        layer(p.second, first.second, second.second, gradient.second);
        layer(p.output, first.output, second.output, gradient.output);
    }
};

double learningRate(unsigned epoch) { return epoch < 50 ? .004 : epoch < 84 ? .0015 : .0004; }

bool reportLoss(unsigned epoch, unsigned epochs) { return (epoch + 1) % 10 == 0 || epoch + 1 == epochs; }

void showLoss(std::ostream& progress, unsigned epoch, double loss, std::size_t samples) {
    if (!std::isfinite(loss)) throw std::runtime_error("Driver fitting produced a non-finite loss");
    progress << epoch + 1 << " training RMSE " << std::sqrt(loss / (samples * outputCount)) << '\n' << std::flush;
}

drivers::Dense fitCpu(std::span<const Example> examples, Stream random, std::size_t batch, unsigned epochs,
                      std::ostream& progress) {
    progress << "Training with CPU on " << examples.size() << " examples\n" << std::flush;
    Parameters p(random);
    Adam optimizer;
    std::vector<unsigned> order(examples.size());
    for (unsigned epoch = 0; epoch < epochs; ++epoch) {
        shuffle(order, random);
        const double rate = learningRate(epoch);
        const bool report = reportLoss(epoch, epochs);
        double loss = 0.;
        for (std::size_t offset = 0; offset < order.size(); offset += batch) {
            const auto length = std::min(order.size() - offset, batch);
            Parameters gradient;
            for (auto i : std::span(order).subspan(offset, length)) {
                const auto& [input, target] = examples[i];
                const auto h = forward<true>(p.first, input);
                const auto k = forward<true>(p.second, h);
                auto error = forward<false>(p.output, k);
                for (std::size_t j = 0; j < outputCount; ++j) {
                    error[j] -= target[j];
                    if (report) loss += double(error[j]) * error[j];
                }
                const auto dk = propagate(p.output, k, error, gradient.output);
                const auto dh = propagate(p.second, h, dk, gradient.second);
                accumulate(gradient.first, input, dh);
            }
            optimizer.update(p, gradient, length, rate);
        }
        if (report) showLoss(progress, epoch, loss, examples.size());
    }
    return p.network();
}

drivers::Dense fitGpu(std::span<const Example> examples, Stream random, unsigned batch, unsigned epochs,
                      std::ostream& progress) {
    const Parameters initial(random);
    CudaFit fit(examples, initial.network(), batch);
    progress << "Training with CUDA on " << examples.size() << " examples using " << fit.deviceName() << '\n' << std::flush;
    AdamSchedule optimizer;
    std::vector<unsigned> order(examples.size());
    const auto size = static_cast<unsigned>(order.size());
    for (unsigned epoch = 0; epoch < epochs; ++epoch) {
        shuffle(order, random);
        fit.beginEpoch(order);
        const double rate = learningRate(epoch);
        const bool report = reportLoss(epoch, epochs);
        for (unsigned offset = 0; offset < size; offset += batch) {
            const auto length = std::min(size - offset, batch);
            const auto [step, correction] = optimizer.next(rate);
            fit.update(offset, length, step, correction, report);
        }
        if (report) showLoss(progress, epoch, fit.loss(), size);
    }
    return fit.weights();
}

drivers::Dense fit(std::span<const Example> examples, const Stream& random, unsigned batch, unsigned epochs,
                   std::ostream& progress, TrainingDevice device) {
    if (device != TrainingDevice::cpu) {
        try {
            progress << "Starting CUDA fitting\n" << std::flush;
            return fitGpu(examples, random, batch, epochs, progress);
        } catch (const std::runtime_error& problem) {
            progress << "CUDA fitting failed (" << problem.what() << "). Restarting on CPU from the same seed.\n" << std::flush;
        }
    }
    return fitCpu(examples, random, batch, epochs, progress);
}

} // namespace

Policy train(const TrainingOptions& options, std::ostream& progress) {
    return train(options, progress, TrainingDevice::cpu);
}

Policy train(const TrainingOptions& options, std::ostream& progress, TrainingDevice device) {
    if (options.output.extension() != ".npz" || std::filesystem::exists(options.output))
        throw std::invalid_argument("Choose a new driver policy output ending in .npz.");
    if (options.epochs < 1 || options.epochs > 100) throw std::invalid_argument("Choose 1–100 fitting epochs.");
    const auto start = std::chrono::steady_clock::now();
    Stream random(options.seed);
    const auto examples = collect(options, random, progress);
    const auto fitting = std::chrono::steady_clock::now();
    const auto network = fit(examples, random, options.player ? 2048 : 512, options.epochs, progress, device);
    const auto saved = std::chrono::steady_clock::now();
    saveNewPolicy(options.output, network);
    progress << "Fitting took " << std::chrono::duration<double>(saved - fitting).count() << " s. Trained in "
             << std::chrono::duration<double>(saved - start).count() << " s. Saved " << pathText(options.output) << '\n';
    return Policy::load(options.output);
}

} // namespace df::pilot
