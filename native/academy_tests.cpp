#include "academy_internal.hpp"

#include <chrono>
#include <iostream>
#include <numeric>

namespace {

using namespace df;
using namespace df::academy;
using namespace df::brain;

void near(double actual, double expected, double tolerance, std::string_view message) {
    if (std::abs(actual - expected) > tolerance)
        throw std::runtime_error(std::string(message) + " observed " + std::to_string(actual) + " expected " + std::to_string(expected));
}

void targets() {
    std::vector<Inputs> x(80);
    std::vector<Actions> actions(80);
    for (std::size_t t = 0; t < 16; ++t) {
        actions[t][5] = 1;
        actions[t][8] = 9;
    }
    actions[6][1] = 1.f;
    actions[0][2] = -.1f;
    actions[3][2] = -.3f;
    for (auto& row : x) {
        row[56] = .25f;
        row[76] = .05f;
        row[77] = -.10f;
        row[0] = .5f;
    }
    x[2][76] = 1.f;
    x[3][77] = 1.f;
    x[0][1] = 1.25f;
    x[12][0] = .75f;
    x.back()[1] = 1.25f;
    actions[3][0] = actions[15][0] = actions[16][0] = .1f;
    auto y = practiceTargets(x, actions);
    for (std::size_t t = 0; t < y.size(); ++t)
        require(y[t][11] == float(t >= 4 && t < 16), "Duel-ending labels ignored the original rival.");
    require(y[0][12] == 1.f && y[2][12] == 0.f && y[3][12] == 0.f && y[7][12] == 0.f,
            "Emergency labels must combine traffic and strong braking.");
    near(y[0][6], .2, 3e-7, "Steering correction target changed.");
    require(y[0][13] == 1.f && y[0][14] == 1.f && y[12][14] == 1.f && y[13][14] == .5f,
            "Steering build-up or chronological slide recovery changed.");
    require(y[0][15] == .75f, "Entry-speed forecast changed.");
    std::fill(x.begin() + 13, x.end(), Inputs{});
    std::fill(actions.begin() + 13, actions.end(), Actions{});
    require(practiceTargets(x, actions).front() == y.front(), "A label looked more than 12 decisions ahead.");
}

Sequence sequence() {
    Sequence sample{};
    float history = 0.f;
    for (std::size_t t = 0; t < window; ++t) {
        sample.x[t][0] = std::sin(static_cast<float>(t) * .24f);
        sample.x[t][1] = std::cos(static_cast<float>(t) * .12f);
        sample.x[t][2] = t < 23 ? 1.f : -.4f;
        history = .9f * history + .1f * sample.x[t][2];
        sample.y[t].fill(.5f);
        sample.y[t][0] = .5f + .3f * history;
        sample.y[t][1] = .25f + .15f * sample.x[t][0];
        sample.y[t][2] = .65f * sample.x[t][1];
        sample.y[t][11] = t > 40 ? 1.f : 0.f;
    }
    return sample;
}

void optimise() {
    auto sample = sequence();
    Network model(64), gradient(64);
    initialise(model, 330);
    const auto initial = model;
    const auto loss = backprop(model, sample, gradient);
    for (std::size_t b = 0; b < model.weights.size(); ++b) {
        const auto& grad = gradient.weights[b];
        const auto largest = std::max_element(grad.begin(), grad.end(), [](float a, float c) { return std::abs(a) < std::abs(c); });
        const auto index = largest - grad.begin();
        require(std::abs(*largest) > 1e-6f, "An entire DF-89 GRU parameter block has a zero gradient.");
        auto& parameter = model.weights[b][index];
        const float original = parameter;
        Network discard(64);
        parameter = original + .002f;
        const auto pos = backprop(model, sample, discard);
        const auto upper = parameter;
        parameter = original - .002f;
        const auto neg = backprop(model, sample, discard);
        const auto lower = parameter;
        parameter = original;
        near(*largest, (pos - neg) / (upper - lower), 1e-5 + std::abs(*largest) * .015,
             "Finite-difference GRU gradient for " + std::string(keys[b]));
    }
    Optimizer adam(64);
    const std::array<const Sequence*,1> examples{&sample};
    for (unsigned i = 0; i < 64; ++i) trainEpoch(model, adam, examples, .009f, i, 1, 1, Transfer::full);
    Network finalGrad(64);
    const auto finalLoss = backprop(model, sample, finalGrad);
    require(finalLoss < .10 * loss && adam.steps == 64, "The full GRU failed to fit the recurrent training sequence.");
    for (std::size_t b = 0; b < model.weights.size(); ++b)
        require(model.weights[b] != initial.weights[b], "Full training left a GRU parameter block frozen.");

    Network wider;
    initialise(wider, 42);
    widen(wider, model);
    brain::State originalState{}, wideState{};
    for (const auto& input : sample.x) {
        const auto original = step(model, input, originalState), wide = step(wider, input, wideState);
        for (std::size_t i = 0; i < nOutputs; ++i) near(wide[i], original[i], 2e-6, "Widening changed the teacher's output.");
    }
    const auto frozen = wider;
    Optimizer widerAdam(128);
    trainEpoch(wider, widerAdam, examples, .005f, 5, 1, 1, Transfer::widen);
    for (auto b : {Network::wi, Network::wh, Network::bi, Network::bh}) {
        const std::size_t cols = wider.weights[b].size() / (3 * wider.width);
        for (std::size_t g = 0; g < 3; ++g) {
            const auto begin = g * wider.width * cols;
            require(std::equal(wider.weights[b].begin() + begin, wider.weights[b].begin() + begin + 64 * cols,
                               frozen.weights[b].begin() + begin), "Widening mutated a protected teacher gate.");
        }
    }
    require(wider.weights[Network::out] != frozen.weights[Network::out] && wider.weights[Network::bias] == frozen.weights[Network::bias],
            "Widening failed to learn a correction with the original output bias held fixed.");

    const auto original = model;
    Optimizer transferAdam(64);
    auto distilled = sample;
    distill(original, distilled);
    const std::array<const Sequence*,1> extension{&distilled};
    distilled.x[0][80] = .4f;
    trainEpoch(model, transferAdam, extension, .005f, 5, 1, 1, Transfer::expand);
    for (auto b : {Network::wh, Network::bi, Network::bh})
        require(model.weights[b] == original.weights[b], "Schema expansion changed the frozen recurrent trunk.");
    require(std::equal(model.weights[Network::bias].begin(), model.weights[Network::bias].begin() + legacyOutputs,
                       original.weights[Network::bias].begin()), "Schema expansion changed an original head bias.");
    require(model.weights[Network::wi] != original.weights[Network::wi] && model.weights[Network::out] != original.weights[Network::out],
            "Schema expansion failed to train its new inputs and outputs.");
    std::cout << "BPTT finite differences over six parameter blocks, loss " << loss << " to " << finalLoss << ".\n";
}

void rewards() {
    Row row;
    row.time = 190;
    row.laps = 2;
    near(row.reward(2), 0., 0., "Clean reward changed.");
    row.passes = 1;
    row.defences = 2;
    row.contacts = 1;
    row.walls = 2;
    row.slides = 2;
    row.caught = 1;
    row.slideSeconds = .5;
    near(row.reward(2), -9.45, 1e-12, "DF-89 incident and recovery rewards changed.");
    row.crash = true;
    row.laps = 1;
    near(row.reward(2), -59.45, 1e-12, "DF-89 DNF and crash rewards changed.");

    Pair pair{23, {}, {}};
    pair.positive.grid.order = pair.negative.grid.order = lineup(pair.seed);
    pair.positive.drivers[0].time = 1;
    pair.negative.drivers[0].time = 2;
    pair.positive.drivers[1].time = 2;
    pair.negative.drivers[1].time = 1;
    const auto perturbation = noise(pair.seed);
    const auto theta = update({}, std::span(&pair, 1));
    for (std::size_t kind = 0; kind < 2; ++kind) {
        for (std::size_t o = 0; o < nOutputs; ++o) {
            require(theta[0][kind][o] * perturbation[0][kind][o] > 0 &&
                    theta[1][kind][o] * perturbation[1][kind][o] < 0 && theta[2][kind][o] == 0.f,
                    "A paired DF-89 policy update did not use the individual driver's advantage.");
        }
    }
    const std::array reduce{9, 9};
    const auto selected = scaled(perturbation, 2.f, reduce), original = scaled(perturbation, 2.f);
    for (std::size_t i = 0; i < nDrivers; ++i)
        for (std::size_t kind = 0; kind < 2; ++kind)
            for (std::size_t o = 0; o < nOutputs; ++o)
                require(selected[i][kind][o] == original[i][kind][o] * (i == 2 ? .25f : 1.f),
                        "A reduced policy adjustment moved to another starting slot.");

    std::array<Rollout,6> validation{};
    for (std::size_t i = 0; i < validation.size(); ++i) {
        auto& candidate = validation[i];
        candidate.grid.order = lineup(89001 + static_cast<unsigned>(i % 2));
        for (auto& driver : candidate.drivers) {
            driver.laps = candidate.grid.laps;
            driver.time = 280. - 10. * static_cast<double>(i / 2);
        }
    }
    validation[5].drivers[0].crash = true;
    auto choice = chooseOnValidation(validation, 2);
    require(choice.winner == 1 && choice.scores[0] && choice.scores[1] && !choice.scores[2],
            "DF-89 selection failed to compare clean matched validation candidates.");
    validation[1].invalid = validation[3].invalid = 1;
    choice = chooseOnValidation(validation, 2);
    require(!choice.winner, "DF-89 selection accepted candidates that did not complete the validation grids cleanly.");
}

void model(const Path& assets, const Path& scratch, const Path& legacy) {
    const auto base = assets / "Adelaide.dfai";
    const auto weights = Weights::load(base);
    const auto exported = scratch / "Real round trip.dfai";
    weights.save(exported);
    require(hashFile(base) == hashFile(exported), "The current playable DF-89 model changed on load and export.");
    if (!legacy.empty()) {
        const auto old = Weights::load(legacy / "grid_memory.npz", legacy / "grid_reinforced.npz");
        old.save(exported);
        require(hashFile(base) == hashFile(exported), "Original NPZ arrays and native DF-89 file differ.");
    }
    const auto runtime = Model::load(base);
    const auto sample = sequence();
    double error = 0.;
    for (std::size_t i = 0; i < nDrivers; ++i) {
        brain::State training{}, playing{};
        for (const auto& input : sample.x) {
            const auto raw = step(weights.drivers[i], normalize(input, weights.mean, weights.scale), training);
            const auto expected = runtime.stepBase(i, input, playing);
            error = std::max(error, double(std::abs(training.front() - playing.front())));
            for (std::size_t j = 0; j < nOutputs; ++j) {
                const auto lower = j >= 2 && j <= 4 ? -1.f : 0.f;
                error = std::max(error, double(std::abs(std::clamp(raw[j], lower, 1.f) - expected[j])));
            }
        }
    }
    near(error, 0., 2e-6, "Training forward pass differs from the playable recurrent network.");
    std::cout << "Real DF-89 model byte-identical after export, inference maximum delta " << error << ".\n";
}

void golden(const Path& path, const Path& assets) {
    const auto expected = npz::read(path);
    const auto order = expected.at("lineup").values<std::int64_t>({nDrivers});
    const auto actual = lineup(198912);
    require(std::equal(order.begin(), order.end(), actual.begin()), "Native shuffled starting order differs from NumPy.");
    const auto random = noise(23);
    const auto perturbation = expected.at("noise").values<float>({nDrivers, 2, nOutputs});
    double noiseError = 0.;
    for (std::size_t i = 0; i < nDrivers; ++i)
        for (std::size_t k = 0; k < 2; ++k)
            for (std::size_t j = 0; j < nOutputs; ++j)
                noiseError = std::max(noiseError, double(std::abs(random[i][k][j] - perturbation[(i*2+k)*nOutputs+j])));
    near(noiseError, 0., 1e-6, "Native mirrored noise differs from NumPy.");

    constexpr std::size_t frames = 80;
    const auto x = expected.at("x").values<float>({frames, nDrivers, nInputs});
    const auto actions = expected.at("actions").values<float>({frames, nDrivers, 9});
    const auto y = expected.at("targets").values<float>({frames, nDrivers, nOutputs});
    const auto base = expected.at("base").values<float>({frames, nDrivers, nOutputs});
    const auto reinforced = expected.at("reinforced").values<float>({frames, nDrivers, nOutputs});
    const auto runtime = Model::load(assets / "Adelaide.dfai");
    double labelError = 0., inferenceError = 0.;
    for (std::size_t i = 0; i < nDrivers; ++i) {
        std::array<Inputs, frames> driver{};
        std::array<Actions, frames> driverActions{};
        brain::State state{}, updated{};
        for (std::size_t t = 0; t < frames; ++t) {
            const auto row = t * nDrivers + i;
            std::copy_n(x.data() + row * nInputs, nInputs, driver[t].begin());
            std::copy_n(actions.data() + row * 9, 9, driverActions[t].begin());
            const auto a = runtime.stepBase(i, driver[t], state);
            const auto b = runtime.step(i, driver[t], updated);
            for (std::size_t j = 0; j < nOutputs; ++j) {
                inferenceError = std::max({inferenceError, double(std::abs(a[j] - base[row*nOutputs+j])),
                                           double(std::abs(b[j] - reinforced[row*nOutputs+j]))});
            }
        }
        const auto labels = practiceTargets(driver, driverActions);
        for (std::size_t t = 0; t < frames - forecast; ++t)
            for (std::size_t j = 0; j < nOutputs; ++j)
                labelError = std::max(labelError, double(std::abs(labels[t][j] - y[(t*nDrivers+i)*nOutputs+j])));
    }
    near(labelError, 0., 1e-6, "The new chronological labels differ from NumPy.");
    near(inferenceError, 0., 2e-5, "The shipped network differs from Python inference.");
    std::cout << "NumPy parity on 26 original drivers. Labels " << labelError << ", inference " << inferenceError
              << ", policy perturbations " << noiseError << ".\n";
}

void resume(const Path& scratch) {
    Practice practice;
    practice.delays.fill(12);
    constexpr std::size_t frames = 216;
    practice.lengths.fill(frames);
    const auto source = sequence();
    for (std::size_t t = 0; t < frames; ++t) {
        for (std::size_t d = 0; d < nDrivers; ++d) {
            const auto index = (t + d) % source.x.size();
            practice.observations.push_back(source.x[index]);
            const auto& y = source.y[index];
            practice.actions.push_back({y[0], y[1], y[2], .0f, .0f, .0f, .0f, .0f, .0f});
        }
    }
    const auto file = scratch / "Practice.npz";
    practice.save(file);
    const auto roundTrip = Practice::load(file);
    require(roundTrip.order == practice.order && roundTrip.delays == practice.delays && roundTrip.lengths == practice.lengths &&
            roundTrip.observations == practice.observations && roundTrip.actions == practice.actions,
            "Chronological practice archive changed on readback.");
    FitOptions opt;
    opt.practice = {file};
    opt.workers = 2;
    opt.epochs = 2;
    opt.individualEpochs = 1;
    opt.batch = 16;
    opt.folder = scratch / "Continuous";
    fit(opt);
    const auto continuous = hashFile(opt.folder / "Adelaide.dfai");
    opt.folder = scratch / "Resumed";
    opt.steps = 1;
    fit(opt);
    require(!std::filesystem::exists(opt.folder / "Adelaide.dfai"), "An incomplete fit exported a partially trained model.");
    const auto state = npz::read(opt.folder / "Optimizer.npz");
    require(state.at("epoch").scalar<std::uint32_t>() == 1 && state.at("updates").scalar<std::uint64_t>() > 0,
            "The paused fit failed to retain its Adam optimizer state.");
    opt.steps.reset();
    opt.workers = 1;
    fit(opt);
    require(hashFile(opt.folder / "Adelaide.dfai") == continuous, "Resumed training diverged from a consecutive fit.");
    std::cout << "Completed 26 networks after a pause with bitwise-identical Adam resume.\n";
}

} // namespace

int main(int argc, char** argv) {
    try {
        if (argc < 3 || argc > 6) throw std::invalid_argument("academy-tests ASSETS SCRATCH [LEGACY_DATA|-] [GOLDEN|-] [--resume]");
        const Path assets(argv[1]);
        const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
        const Path scratch = Path(argv[2]) / ("academy-tests-" + std::to_string(stamp));
        std::filesystem::create_directories(scratch);
        targets();
        optimise();
        rewards();
        model(assets, scratch, argc >= 4 && std::string_view(argv[3]) != "-" ? Path(argv[3]) : Path{});
        if (argc >= 5 && std::string_view(argv[4]) != "-") golden(argv[4], assets);
        if (argc == 6 && std::string_view(argv[5]) == "--resume") resume(scratch);
        std::cout << "DF-89 Academy tests passed. Evidence " << scratch.string() << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "DF-89 Academy tests failed: " << error.what() << '\n';
        return 1;
    }
}
