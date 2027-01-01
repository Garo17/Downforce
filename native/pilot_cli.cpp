#include "pilot_internal.hpp"
#include "pilot_benchmark.hpp"

#include <charconv>
#include <iomanip>
#include <iostream>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

namespace {

using namespace df::pilot;

void usage() {
    std::cout << "DOWNFORCE-Pilot trains and compares GP1 drivers\n\n"
        "train [CIRCUIT] --output NEW.npz [--circuits DIRECTORY] [--start X Y] [--reverse]\n"
        "                [--epochs N] [--seed N] [--device cpu|auto|cuda]\n"
        "verify POLICY.npz CIRCUIT [--cars 1..6] [--laps 1..10] [--start X Y] [--reverse]\n"
        "                         [--assets DIRECTORY]\n"
        "benchmark [CIRCUIT] [--policy POLICY.npz] [--laps 1..10] [--start X Y] [--reverse]\n"
        "                    [--assets DIRECTORY]\n\n"
        "Omit CIRCUIT during training to learn from Goldstone and Mizuki alone.\n"
        "CIRCUIT accepts a routed PNG or Track Designer JSON. --start uses metres.\n"
        "--circuits defaults to the circuits folder beside the trainer. CPU fitting is the default.\n"
        "Choose auto or cuda to try NVIDIA GPU fitting with a same-seed CPU retry on failure.\n"
        "Benchmark defaults to Sandwort in the installed circuits folder and the bundled GP1 policy.\n"
        "Play from the game with DOWNFORCE-GL.exe --driver-policy POLICY.npz.\n";
}

template<class Number>
Number number(const Path& argument) {
    const auto token = pathText(argument);
    Number value{};
    const auto [end, error] = std::from_chars(token.data(), token.data() + token.size(), value);
    if (error != std::errc{} || end != token.data() + token.size() || !std::isfinite(value))
        throw std::invalid_argument("Invalid number " + token);
    return value;
}

Path installRoot(const Path& invoked) {
#ifdef _WIN32
    std::wstring full(32768, L'\0');
    const auto written = GetModuleFileNameW(nullptr, full.data(), static_cast<DWORD>(full.size()));
    if (written && written < full.size()) {
        full.resize(written);
        return Path(full).parent_path();
    }
#endif
    return std::filesystem::absolute(invoked).parent_path();
}

int command(std::span<const Path> args) {
    if (args.size() <= 1 || (args.size() == 2 && args[1] == "--help")) {
        usage();
        return 0;
    }
    const bool training = args[1] == "train";
    const bool verification = args[1] == "verify";
    const bool benchmarking = args[1] == "benchmark";
    if (!training && !verification && !benchmarking)
        throw std::invalid_argument("Choose train, verify or benchmark. See --help.");
    std::size_t index = 2;
    Layout layout;
    Path policy;
    TrainingOptions fit;
    auto device = TrainingDevice::cpu;
    unsigned cars = 1, laps = 3;
    auto next = [&]() -> const Path& {
        if (index == args.size() || pathText(args[index]).starts_with("--"))
            throw std::invalid_argument("Missing option value or input path.");
        return args[index++];
    };
    if (verification) policy = next();
    if (index < args.size() && !pathText(args[index]).starts_with("--")) layout.path = next();
    if (verification && layout.path.empty()) throw std::invalid_argument("Verification requires a circuit.");
    auto assets = installRoot(args.front());
    fit.circuits = assets / "circuits";
    std::vector<Path> used;
    while (index != args.size()) {
        const auto& option = args[index++];
        if (std::ranges::find(used, option) != used.end()) throw std::invalid_argument("Repeated option " + pathText(option));
        used.push_back(option);
        if (option == "--reverse") layout.reverse = true;
        else if (option == "--start") layout.start = df::CircuitPoint{number<double>(next()), number<double>(next())};
        else if (training && option == "--output") fit.output = next();
        else if (training && option == "--circuits") fit.circuits = next();
        else if (training && option == "--epochs") fit.epochs = number<unsigned>(next());
        else if (training && option == "--seed") fit.seed = number<unsigned>(next());
        else if (training && option == "--device") {
            const auto& value = next();
            if (value == "cpu") device = TrainingDevice::cpu;
            else if (value == "auto") device = TrainingDevice::automatic;
            else if (value == "cuda") device = TrainingDevice::cuda;
            else throw std::invalid_argument("Choose cpu, auto or cuda for --device.");
        } else if (verification && option == "--cars") cars = number<unsigned>(next());
        else if (!training && option == "--laps") laps = number<unsigned>(next());
        else if (!training && option == "--assets") assets = next();
        else if (benchmarking && option == "--policy") policy = next();
        else throw std::invalid_argument("Unknown option " + pathText(option));
    }
    if (training) {
        if (!layout.path.empty()) fit.player = std::move(layout);
        else if (layout.start || layout.reverse) throw std::invalid_argument("Start and direction require a training circuit.");
        if (fit.output.empty()) throw std::invalid_argument("Set --output to a new .npz file.");
        const auto model = train(fit, std::cout, device);
        std::cout << "Policy fingerprint " << model.fingerprint << '\n';
        return 0;
    }
    if (benchmarking && layout.path.empty()) layout.path = assets / "circuits" / "Sandwort.png";
    const auto course = layout.load();
    const auto stock = df::drivers::loadModel(assets / "Adelaide.dfai", assets / "data");
    const auto model = policy.empty() ? df::DriverModel(stock) : Policy::load(policy).apply(stock);
    if (benchmarking) {
        const auto report = benchmark(course, model, laps);
        printBenchmark(std::cout, report, laps, !policy.empty());
        return report.reference.laps.times.size() == laps && report.imitation.laps.times.size() == laps
               && report.prepared.laps.times.size() == laps ? 0 : 2;
    }
    const auto reports = verify(course, model, cars, laps);
    std::cout << course.physics->circuit->name << (course.physics->circuit->reverse ? " reverse" : " forward")
              << ", " << cars << " cars, " << laps << " laps\n" << std::fixed << std::setprecision(3);
    unsigned finished = 0;
    for (std::size_t i = 0; i < reports.size(); ++i) {
        const auto& report = reports[i];
        finished += report.laps == laps;
        std::cout << "Car " << 7 + i << ": " << report.laps << '/' << laps << " laps, best " << report.best
                  << " s, " << report.decisions << " decisions, " << report.contacts << " contacts, "
                  << report.offroad * df::tickSeconds << " s off road, " << report.recoveries << " recoveries, "
                  << report.invalid << " invalid laps\n";
    }
    return finished == cars ? 0 : 2;
}

} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) try {
#else
int main(int argc, char** argv) try {
#endif
    return command(std::vector<Path>(argv, argv + argc));
} catch (const std::exception& problem) {
    std::cerr << "GP1 driver training: " << problem.what() << '\n';
    return 1;
}
