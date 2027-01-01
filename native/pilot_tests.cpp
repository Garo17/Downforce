#include "pilot_benchmark.hpp"

#include <chrono>
#include <iostream>
#include <sstream>

namespace {

using namespace df;

void check(bool condition, std::string_view message) {
    if (!condition) throw std::runtime_error(std::string(message));
}

void checkLabels() {
    // These values are from tools/train_rival.py labels() with float64 inputs.
    const std::array<drivers::Vision, 4> input{{
        {0., -1., 1., -1., 0., 0.}, {.1, .6, .5, 1., .3, .9},
        {2., 1.2, -1., 0., 1.6, 0.}, {-.02, .2, .02, 0., .5, .02}
    }};
    const std::array<std::array<double, 3>, 4> expected{{
        {0., .708333333333, 0.}, {.42032003, 0., 1.17},
        {.96, 0., .72}, {-.06147821, .25832, .026}
    }};
    for (std::size_t i = 0; i < input.size(); ++i) {
        const auto actual = pilot::labels(input[i]);
        for (std::size_t j = 0; j < actual.size(); ++j)
            check(std::abs(actual[j] - expected[i][j]) < 1.e-8, "Conventional driver labels differ from the legacy reference.");
    }
}

void checkBenchmark(const Course& course, const DriverModel& model) {
    const auto report = pilot::benchmark(course, model);
    check(report.practice->policy.circuit == course.physics->key && !report.practice->trials.empty()
          && report.learningSeconds > 0 && report.practiceSeconds >= report.learningSeconds,
          "The benchmark did not measure the actual GP1 shakedown and route learning.");
    for (const auto* driver : {&report.reference, &report.imitation, &report.prepared}) {
        check(driver->laps.times.size() == 3 && driver->laps.clean == 3 && driver->laps.decisions > 100
              && !driver->laps.invalid && !driver->laps.offroad && !driver->laps.walls.episodes && !driver->laps.recoveries,
              "A Sandwort benchmark policy failed to complete three clean laps.");
        check(driver->wall.started && driver->wall.recovered && driver->wall.attempts
              && driver->wall.walls.episodes && driver->wall.walls.ticks && driver->wall.ticks < 30 * 120,
              "A Sandwort benchmark policy failed the separate wall challenge.");
    }
    check(report.reference.laps.times != report.imitation.laps.times,
          "The benchmark ran identical controls for the conventional and imitation policies.");
    check(std::ranges::min(report.prepared.laps.times) + .1 < std::ranges::min(report.imitation.laps.times),
          "The benchmark failed to apply the learned Sandwort route policy.");
    pilot::printBenchmark(std::cout, report, 3, false);
}

void checkModels(const pilot::Path& circuits, const pilot::Path& stockPath, const pilot::Path& destination,
                 std::string_view acceleratorTest) {
    const auto stock = pilot::Policy::load(stockPath);
    check(stock.fingerprint == "022ed37aade6907ca1d1c1680f9e29be4aa96ebf2d33d80dde90ca0ea73cd7e1",
          "The shared policy profile differs from the legacy raw-weights digest.");
    const auto saved = destination / "stock-export.npz";
    pilot::saveNewPolicy(saved, stock.network);
    const auto copy = pilot::Policy::load(saved);
    check(stock.profile(destination) == copy.profile(destination), "Repackaging identical weights changed their profile.");
    bool refused = false;
    try { pilot::saveNewPolicy(saved, stock.network); }
    catch (const std::invalid_argument&) { refused = true; }
    check(refused && pilot::Policy::load(saved).fingerprint == stock.fingerprint, "Training replaced an existing policy.");
    auto malformed = npz::read(saved);
    const std::array invalid{std::numeric_limits<float>::infinity(), 0.f, 0.f};
    malformed["p5"] = npz::Array::make<float>({3}, invalid);
    const auto rejected = destination / "invalid.npz";
    npz::write(rejected, malformed);
    refused = false;
    try { (void)pilot::Policy::load(rejected); }
    catch (const std::runtime_error&) { refused = true; }
    check(refused, "The GP1 loader accepted non-finite weights.");

    const auto track = circuits / "Sandwort.png";
    const auto original = pilot::Layout{track}.load();
    const auto anchor = original.physics->circuit->route.at(50);
    const auto edited = pilot::Layout{track, anchor, true}.load();
    check(edited.physics->circuit->reverse && edited.physics->circuit->route.front().x == anchor.x
          && edited.physics->circuit->route.front().y == anchor.y && edited.physics->key != original.physics->key,
          "Training ignored the custom circuit start or direction.");
    const auto design = pilot::Layout{circuits / "Sussy_Circuit_II.json"}.load();
    check(!design.physics->circuit->decks.empty(), "A Track Designer bridge was lost during circuit loading.");

    std::ostringstream log;
    const auto path = destination / "learned.npz";
    const auto learned = pilot::train({circuits, pilot::Layout{track}, path, 6}, log);
    std::cout << log.str();
    check(learned.fingerprint != stock.fingerprint && learned.profile(destination) != stock.profile(destination),
          "The fitted network did not create a distinct policy profile.");
    const auto assets = stockPath.parent_path().parent_path();
    const auto base = drivers::loadModel(assets / "Adelaide.dfai", assets / "data");
    checkBenchmark(original, base);
    const auto installed = learned.apply(base);
    check(installed->controls->teacher.steer.w == learned.network.w && base->controls->teacher.steer.w == stock.network.w,
          "Loading a local policy changed stock GP1 weights or kept the wrong network.");
    const auto reports = pilot::verify(original, installed, 1, 1);
    check(reports.front().laps == 1 && reports.front().best > 0 && reports.front().decisions > 100
          && reports.front().invalid == 0, "The fitted policy did not drive a valid lap in the native GP1 engine.");
    std::cout << "Fitted policy completed a Sandwort lap in " << reports.front().best << " s.\n";

    if (acceleratorTest.empty()) return;
    const bool fallback = acceleratorTest == "--fallback";
    std::ostringstream acceleratorLog;
    const auto accelerated = pilot::train({circuits, pilot::Layout{track}, destination / "accelerated.npz", 6},
                                          acceleratorLog, fallback ? pilot::TrainingDevice::automatic : pilot::TrainingDevice::cuda);
    const auto transcript = acceleratorLog.str();
    std::cout << transcript;
    if (fallback) {
        check(transcript.find("Restarting on CPU from the same seed.") != std::string::npos
              && learned.fingerprint == accelerated.fingerprint, "CUDA fallback changed the CPU policy.");
        return;
    }
    check(transcript.find("Training with CUDA on ") != std::string::npos
          && transcript.find("Restarting on CPU") == std::string::npos,
          "The CUDA regression test requires a working NVIDIA CUDA device.");
    const std::array<pilot::Features, 3> samples{{{0.f, -1.f, 1.f, -1.f, 0.f, 0.f},
                                                {.1f, .6f, .5f, 1.f, .3f, .9f},
                                                {-.02f, .2f, .02f, 0.f, .5f, .02f}}};
    for (const auto& input : samples) {
        const auto cpu = learned.network.evaluate(input);
        const auto cuda = accelerated.network.evaluate(input);
        for (std::size_t i = 0; i < cpu.size(); ++i)
            check(std::abs(cpu[i] - cuda[i]) < .01f, "CUDA policy predictions diverged from the same-seed CPU fit.");
    }
    const auto gpuReports = pilot::verify(original, accelerated.apply(base), 1, 1);
    check(gpuReports.front().laps == 1 && gpuReports.front().invalid == 0
          && std::abs(gpuReports.front().best - reports.front().best) < 1.,
          "The CUDA policy differed from the CPU trained driver's Sandwort lap by more than one second.");
    std::cout << "CUDA fitted policy completed a Sandwort lap in " << gpuReports.front().best << " s.\n";
}

} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) try {
#else
int main(int argc, char** argv) try {
#endif
    if (argc != 4 && argc != 5)
        throw std::invalid_argument("pilot-tests CIRCUITS STOCK.npz OUTPUT_DIRECTORY [--cuda|--fallback]");
    std::string acceleratorTest;
    if (argc == 5) {
        const pilot::Path value(argv[4]);
        if (value == "--cuda") acceleratorTest = "--cuda";
        else if (value == "--fallback") acceleratorTest = "--fallback";
        else throw std::invalid_argument("Choose --cuda or --fallback for an accelerator test.");
    }
    const auto run = std::chrono::steady_clock::now().time_since_epoch().count();
    const auto folder = pilot::Path(argv[3]) / ("pilot-tests-" + std::to_string(run));
    checkLabels();
    checkModels(argv[1], argv[2], folder, acceleratorTest);
    std::cout << "GP1 driver training tests passed.\n";
    return 0;
} catch (const std::exception& problem) {
    std::cerr << problem.what() << '\n';
    return 1;
}
