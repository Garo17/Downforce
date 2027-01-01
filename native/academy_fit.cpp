#include "academy_cuda.hpp"

#include <iomanip>
#include <iostream>
#include <numeric>
#include <sstream>

namespace df::academy {
namespace {

using namespace brain;
using enum Network::Block;

struct Data {
    std::array<std::vector<Sequence>, nDrivers> training, validation;
    Inputs mean{}, scale{};
    std::size_t seen = 0, heldOut = 0;
};

Data samples(const FitOptions& options, const Weights* teacher, bool expand) {
    Data result;
    std::array<double, nInputs> sum{}, squares{};
    const auto add = [&](std::vector<Sequence>& into, std::span<const Inputs> x, std::span<const Outputs> y,
                         std::size_t start, std::size_t stop, bool training) {
        if (start == stop) return;
        require(stop - start >= window + forecast, "Each chronological split needs 60 decisions and 12 forecast rows.");
        for (std::size_t t = start; t + window + forecast <= stop; t += window) {
            auto& seq = into.emplace_back();
            std::copy_n(x.begin() + t, window, seq.x.begin());
            std::copy_n(y.begin() + t, window, seq.y.begin());
            if (training) {
                for (const auto& row : seq.x) {
                    for (std::size_t j = 0; j < nInputs; ++j) {
                        sum[j] += row[j];
                        squares[j] += row[j] * row[j];
                    }
                }
                result.seen += window;
            } else {
                result.heldOut += window;
            }
        }
    };
    for (std::size_t s = 0; s < options.practice.size(); ++s) {
        const auto trace = Practice::load(options.practice[s]);
        for (std::size_t i = 0; i < nDrivers; ++i) {
            const auto total = trace.lengths[i];
            std::vector<Inputs> x(total);
            std::vector<Actions> actions(total);
            for (std::size_t t = 0; t < total; ++t) {
                x[t] = trace.observations[t * nDrivers + i];
                actions[t] = trace.actions[t * nDrivers + i];
            }
            auto y = practiceTargets(x, actions);
            if (expand && trace.planChannels) {
                for (std::size_t t = 0; t < total; ++t)
                    std::copy_n(trace.plans.data() + (t * nDrivers + i) * trace.planChannels, legacyOutputs, y[t].begin());
            }
            const auto split = options.practice.size() == 1 ? total * 2 / 3
                : s + 1 == options.practice.size() ? 0 : total;
            add(result.training[i], x, y, 0, split, true);
            add(result.validation[i], x, y, split, total, false);
        }
    }
    require(result.seen && result.heldOut, "DF-89 training and held-out data are required.");
    const double seen = static_cast<double>(result.seen);
    for (std::size_t j = 0; j < nInputs; ++j) {
        const double mean = sum[j] / seen;
        result.mean[j] = static_cast<float>(mean);
        result.scale[j] = static_cast<float>(1. / std::max(.08, std::sqrt(std::max(0., squares[j] / seen - mean * mean))));
    }
    if (teacher) {
        std::copy_n(teacher->mean.begin(), teacher->inputs, result.mean.begin());
        std::copy_n(teacher->scale.begin(), teacher->inputs, result.scale.begin());
    }
    const auto normalizeSet = [&](auto& set) {
        for (auto& driver : set)
            for (auto& seq : driver)
                for (auto& row : seq.x) row = normalize(row, result.mean, result.scale);
    };
    normalizeSet(result.training);
    normalizeSet(result.validation);
    return result;
}

Network average(const Weights& teacher) {
    Network pooled(teacher.drivers.front().width);
    for (std::size_t b = 0; b < pooled.weights.size(); ++b) {
        auto& result = pooled.weights[b];
        for (std::size_t i = 0; i < result.size(); ++i) {
            double sum = 0.;
            for (const auto& model : teacher.drivers) sum += model.weights[b][i];
            result[i] = static_cast<float>(sum / teacher.drivers.size());
        }
    }
    return pooled;
}

struct State {
    std::vector<Network> completed;
    Network active, shared;
    Optimizer optimizer;
    unsigned epoch = 0;
    bool pooledDone = false;

    explicit State(unsigned width) : active(width), shared(width), optimizer(width) {}
};

void saveNetwork(npz::Archive& archive, const std::string& prefix, const Network& network) {
    for (std::size_t b = 0; b < keys.size(); ++b) {
        const auto& values = network.weights[b];
        archive.emplace(prefix + keys[b], npz::Array::make<float>({values.size()}, values));
    }
}

void restoreNetwork(const npz::Archive& archive, const std::string& prefix, Network& network) {
    for (std::size_t b = 0; b < keys.size(); ++b) {
        auto& values = network.weights[b];
        values = archive.at(prefix + keys[b]).values<float>({values.size()});
        require(std::all_of(values.begin(), values.end(), [](float x) { return std::isfinite(x); }),
                "Non-finite DF-89 optimizer checkpoint.");
    }
}

void saveState(const Path& path, const State& state) {
    npz::Archive archive;
    archive["epoch"] = npz::Array::number<std::uint32_t>(state.epoch);
    archive["pooled"] = npz::Array::number<std::uint32_t>(state.pooledDone);
    archive["completed"] = npz::Array::number<std::uint32_t>(static_cast<unsigned>(state.completed.size()));
    archive["updates"] = npz::Array::number<std::uint64_t>(state.optimizer.steps);
    saveNetwork(archive, "active_", state.active);
    saveNetwork(archive, "shared_", state.shared);
    saveNetwork(archive, "first_", state.optimizer.first);
    saveNetwork(archive, "second_", state.optimizer.second);
    for (std::size_t i = 0; i < state.completed.size(); ++i)
        saveNetwork(archive, "driver" + std::to_string(i) + "_", state.completed[i]);
    replace(path, [&](const Path& pending) { npz::write(pending, archive); });
}

State restore(const Path& path, unsigned width, unsigned limit, bool hasPooled) {
    const auto archive = npz::read(path);
    State result(width);
    result.epoch = archive.at("epoch").scalar<std::uint32_t>();
    const auto pooled = archive.at("pooled").scalar<std::uint32_t>();
    const auto completed = archive.at("completed").scalar<std::uint32_t>();
    require(pooled <= 1 && completed <= nDrivers && result.epoch < limit &&
            (pooled || (hasPooled && completed == 0)), "Invalid DF-89 training phase in optimizer checkpoint.");
    result.pooledDone = pooled != 0;
    result.optimizer.steps = archive.at("updates").scalar<std::uint64_t>();
    restoreNetwork(archive, "active_", result.active);
    restoreNetwork(archive, "shared_", result.shared);
    restoreNetwork(archive, "first_", result.optimizer.first);
    restoreNetwork(archive, "second_", result.optimizer.second);
    for (const auto& block : result.optimizer.second.weights)
        require(std::all_of(block.begin(), block.end(), [](float v) { return v >= 0; }), "Invalid DF-89 second moments.");
    for (unsigned i = 0; i < completed; ++i) {
        result.completed.emplace_back(width);
        restoreNetwork(archive, "driver" + std::to_string(i) + "_", result.completed.back());
    }
    return result;
}

Network seedPhase(const FitOptions& options, const Weights* previous, const State& state, Transfer mode) {
    auto net = state.shared;
    const bool pooled = !state.pooledDone;
    const auto i = state.completed.size();
    if (pooled || mode == Transfer::widen)
        initialise(net, options.seed + static_cast<unsigned>(i) + (pooled ? 0u : 1u));
    if (!previous) return net;
    if (mode == Transfer::widen) {
        widen(net, previous->drivers[i]);
    } else if (mode == Transfer::expand) {
        if (pooled) {
            std::fill(net.weights[wi].begin(), net.weights[wi].end(), 0.f);
            std::fill(net.weights[out].begin(), net.weights[out].end(), 0.f);
            const std::array<float,5> biasDefaults{0.f, 0.f, .5f, .5f, .5f};
            std::copy(biasDefaults.begin(), biasDefaults.end(), net.weights[bias].begin() + legacyOutputs);
            transfer(net, average(*previous), legacyInputs, legacyOutputs);
        } else {
            transfer(net, previous->drivers[i], legacyInputs, legacyOutputs);
        }
    } else {
        net = previous->drivers[i];
    }
    return net;
}

std::vector<const Sequence*> examples(const Data& data, const State& state) {
    std::vector<const Sequence*> result;
    const auto append = [&](const auto& training) {
        for (const auto& sequence : training) result.push_back(&sequence);
    };
    if (state.pooledDone) append(data.training[state.completed.size()]);
    else for (const auto& training : data.training) append(training);
    return result;
}

void fallback(Network& model, const Network& pooled, std::span<const Sequence> training) {
    for (const std::size_t index : {11u, 12u}) {
        const bool observed = std::any_of(training.begin(), training.end(), [=](const Sequence& seq) {
            return std::any_of(seq.y.begin(), seq.y.end(), [=](const Outputs& row) { return row[index] > .5f; });
        });
        if (observed) continue;
        const auto start = index * model.width;
        std::copy_n(pooled.weights[out].begin() + start, model.width, model.weights[out].begin() + start);
        model.weights[bias][index] = pooled.weights[bias][index];
    }
}

void deliver(const Path& folder, const Data& data, State& state) {
    std::array<std::array<double, nOutputs>, 2> mse{};
    for (std::size_t i = 0; i < nDrivers; ++i) {
        const auto values = validate(state.completed[i], data.validation[i]);
        for (std::size_t k = 0; k < values.size(); ++k)
            for (std::size_t j = 0; j < nOutputs; ++j) mse[k][j] += values[k][j] / nDrivers;
    }
    std::ostringstream scores;
    scores << "intent,reset_rmse,recurrent_rmse\n" << std::setprecision(10);
    for (std::size_t j = 0; j < nOutputs; ++j)
        scores << outputNames[j] << ',' << std::sqrt(mse[0][j]) << ',' << std::sqrt(mse[1][j]) << '\n';
    Weights weights;
    weights.mean = data.mean;
    weights.scale = data.scale;
    weights.drivers = std::move(state.completed);
    weights.save(folder / "grid_memory.npz");
    weights.save(folder / "Adelaide.dfai");
    write_file_atomic(folder / "Validation.csv", scores.str());
    std::cout << scores.str() << "Exported 26 playable DF-89 controllers.\n";
}

} // namespace

void fit(const FitOptions& options) {
    require(!options.folder.empty() && !options.practice.empty() && options.epochs && options.individualEpochs &&
            options.batch && options.workers && options.blend > 0 && options.blend <= 1,
            "Invalid DF-89 fitting configuration.");
    require(!options.teacher.empty() || options.reinforced.empty(), "Supply a base model for the reinforced teacher.");
    // The fit directory owns these filenames. Reject any input that would be
    // replaced when the fit completes, including an alias through a symlink.
    for (const auto name : {"grid_memory.npz", "Adelaide.dfai", "Optimizer.npz", "Fit.json", "Validation.csv"}) {
        const auto output = std::filesystem::weakly_canonical(options.folder / name);
        const auto same = [&](const Path& input) {
            return !input.empty() && (std::filesystem::weakly_canonical(input) == output ||
                (std::filesystem::exists(input) && std::filesystem::exists(output) && std::filesystem::equivalent(input, output)));
        };
        require(!same(options.teacher) && !same(options.reinforced) &&
                std::none_of(options.practice.begin(), options.practice.end(), same),
                "Use a fit directory separate from the source model and practice recordings.");
    }
    const RunLock lock(options.folder);
    std::optional<Weights> teacher;
    if (!options.teacher.empty()) {
        teacher = Weights::load(options.teacher, options.reinforced);
        teacher->applyReinforced();
    }
    const auto mode = teacher && teacher->inputs == legacyInputs ? Transfer::expand
        : teacher && teacher->drivers.front().width == 64 ? Transfer::widen : Transfer::full;
    const auto label = mode == Transfer::expand ? "expand-76-11" : mode == Transfer::widen ? "widen-64"
        : teacher ? "warm-start-128" : "from-scratch";
    const bool pooled = !teacher || mode == Transfer::expand;
    const unsigned width = mode == Transfer::expand ? 64 : hidden;
    const auto labelConfig = options.folder / "Fit.json";
    const auto checkpoint = options.folder / "Optimizer.npz";
    Json recordings = Json::array();
    for (const auto& path : options.practice) recordings.push_back(hashFile(path));
    const auto config = Json::object({{"format", "df89-fit-1"}, {"mode", label}, {"epochs", options.epochs},
        {"individual_epochs", options.individualEpochs}, {"batch", options.batch}, {"seed", options.seed},
        {"blend", static_cast<double>(options.blend)}, {"practice", recordings},
        {"teacher", teacher ? hashWeights(*teacher) : ""}});
    if (std::filesystem::exists(labelConfig)) {
        require(read_json(labelConfig).dump() == config.dump(), "DF-89 fit settings or training material changed.");
    } else {
        require(!std::filesystem::exists(checkpoint), "The DF-89 fit identity is missing.");
        write_json_atomic(labelConfig, config);
    }
    auto state = std::filesystem::exists(checkpoint)
        ? restore(checkpoint, width, std::max(options.epochs, options.individualEpochs), pooled) : State(width);
    if (!pooled) state.pooledDone = true;
    const auto data = samples(options, teacher ? &*teacher : nullptr, mode == Transfer::expand);
    std::cout << label << ", " << data.seen << " training decisions, " << data.heldOut
              << " held out. Resume at " << (state.pooledDone ? "driver " + std::to_string(state.completed.size() + firstNumber) : "pool")
              << " epoch " << (state.epoch + 1) << ".\n" << std::flush;
    unsigned budget = options.steps.value_or(std::numeric_limits<unsigned>::max());
    std::unique_ptr<CudaTraining> cuda;
    const auto tryCuda = [&](const auto& operation) {
        try {
            operation();
        } catch (const std::exception& error) {
            if (options.device == FitDevice::cuda) throw;
            cuda.reset();
            std::cout << "DF-89 CUDA unavailable (" << error.what() << "). Continuing on CPU.\n" << std::flush;
        }
    };
    if (budget && state.completed.size() < nDrivers) {
        if (options.device == FitDevice::cpu) std::cout << "DF-89 fitting on CPU.\n" << std::flush;
        else tryCuda([&] {
            cuda = std::make_unique<CudaTraining>();
            std::cout << "DF-89 fitting on CUDA (" << cuda->deviceName() << ").\n" << std::flush;
        });
    }
    while (state.completed.size() < nDrivers && budget) {
        const auto start = seedPhase(options, teacher ? &*teacher : nullptr, state, mode);
        if (state.epoch == 0) {
            state.active = start;
            state.optimizer = Optimizer(width);
        }
        auto train = examples(data, state);
        std::vector<Sequence> distilled;
        if (mode == Transfer::expand) {
            distilled.reserve(train.size());
            for (auto& sequence : train) {
                auto& copy = distilled.emplace_back(*sequence);
                distill(start, copy);
                sequence = &copy;
            }
        }
        const unsigned epochs = state.pooledDone && pooled ? options.individualEpochs : options.epochs;
        require(state.epoch < epochs, "Invalid DF-89 epoch for this training phase.");
        const float rate = !state.pooledDone ? .003f : pooled ? .00065f : .002f;
        const auto phase = state.pooledDone ? static_cast<unsigned>(state.completed.size() + 1) : 0u;
        if (cuda) tryCuda([&] { cuda->beginPhase(train, width, options.batch, mode); });
        while (state.epoch < epochs && budget) {
            const auto epochRate = state.epoch >= epochs * 4 / 5 ? rate * .25f : rate;
            const auto seed = options.seed + phase * 0x9e3779b9u + state.epoch;
            if (cuda) tryCuda([&] { cuda->trainEpoch(state.active, state.optimizer, epochRate, seed); });
            if (!cuda) trainEpoch(state.active, state.optimizer, train, epochRate, seed, options.batch, options.workers, mode);
            ++state.epoch;
            --budget;
            std::cout << (phase ? "Car " + std::to_string(phase + firstNumber - 1) : "Pooled")
                      << " epoch " << state.epoch << '/' << epochs << ", Adam step " << state.optimizer.steps << '\n' << std::flush;
            if (state.epoch < epochs) saveState(checkpoint, state);
        }
        if (state.epoch < epochs) break;
        if (!state.pooledDone) {
            state.shared = state.active;
            state.pooledDone = true;
        } else {
            if (mode == Transfer::widen) {
                for (std::size_t j = 0; j < nOutputs; ++j)
                    for (std::size_t i = 64; i < width; ++i) state.active.weights[out][j * width + i] *= options.blend;
            } else if (pooled) {
                fallback(state.active, state.shared, data.training[state.completed.size()]);
            }
            state.completed.push_back(state.active);
        }
        state.epoch = 0;
        state.optimizer = Optimizer(width);
        saveState(checkpoint, state);
    }
    if (state.completed.size() == nDrivers) deliver(options.folder, data, state);
}

} // namespace df::academy
