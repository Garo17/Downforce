#include "academy.hpp"

#include <iostream>
#include <numeric>
#include <set>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#endif

namespace {

using namespace df::academy;

void usage() {
    std::cout << "DOWNFORCE-Academy trains the playable Adelaide DF-89 drivers\n"
        "\n"
        "collect OUTPUT.npz [--laps N] [--seed N] [--observation-ms 100] [--teacher MODEL] [--readout NPZ]\n"
        "fit RUN --practice INPUT.npz [--practice INPUT.npz ...] [--teacher MODEL] [--readout NPZ]\n"
        "        [--epochs N] [--individual-epochs N] [--batch N] [--workers N] [--seed N] [--blend F] [--steps N]\n"
        "        [--device auto|cpu|cuda] (default auto)\n"
        "reinforce RUN [--model MODEL] [--seed N] [--pairs N] [--laps N] [--workers N] [--rate 1|2 ...]\n"
        "evaluate RUN [--model MODEL] [--workers N] [--split validation|test | --select [--reduce CAR ...]]\n"
        "report RUN --out REPORTS [--model MODEL] [--export NEW.dfai]\n"
        "rollout OUTPUT.json [--model MODEL] [--laps N] [--seed N] [--rate 1|2] [--observation-ms 100] [--base 1]\n"
        "export NEW.dfai --model MODEL [--readout NPZ]\n"
        "\n"
        "Race commands accept --assets DIRECTORY (default beside this program) and --grid-models DIRECTORY.\n"
        "MODEL accepts original .npz or native .dfai. Teacher may be a directory with grid_memory.npz.\n"
        "Repeat fit or reinforce with identical inputs to resume. Fit --steps pauses at an epoch boundary.\n"
        "Fit exports grid_memory.npz, Adelaide.dfai and Validation.csv to RUN.\n"
        "\n"
        "The specialist-only standard grid can get stranded with variable reaction delays.\n"
        "Practice saves only after all 26 drivers finish without an invalid lap.\n"
        "Reference-delay practice:   collect practice.npz --laps 1 --observation-ms 100\n"
        "Recurrent teacher practice: collect practice.npz --laps 1 --teacher Adelaide.dfai\n";
}

unsigned integer(const Path& path, unsigned low, unsigned high) {
    const auto value = path.string();
    if (value.empty() || value.size() > 10 || value.find_first_not_of("0123456789") != std::string::npos)
        throw std::invalid_argument("Expected an unsigned integer.");
    const auto number = std::stoull(value);
    if (number < low || number > high) throw std::invalid_argument("Option is outside the supported range.");
    return static_cast<unsigned>(number);
}

float real(const Path& path) {
    const auto value = path.string();
    std::size_t consumed = 0;
    const auto number = std::stof(value, &consumed);
    if (consumed != value.size() || !std::isfinite(number)) throw std::invalid_argument("Expected a finite decimal value.");
    return number;
}

struct Arguments {
    std::vector<std::pair<std::string, Path>> options;
    bool select = false;

    explicit Arguments(std::span<const Path> args) {
        for (std::size_t i = 0; i < args.size(); ++i) {
            const auto name = args[i].string();
            if (name == "--select") {
                if (select) throw std::invalid_argument("Repeated --select option.");
                select = true;
                continue;
            }
            if (!name.starts_with("--") || i + 1 == args.size() || args[i + 1].string().starts_with("--"))
                throw std::invalid_argument("An option is missing its argument: " + name);
            options.emplace_back(name.substr(2), args[++i]);
        }
    }

    std::vector<Path> all(std::string_view name) const {
        std::vector<Path> values;
        for (const auto& [key, value] : options)
            if (key == name) values.push_back(value);
        return values;
    }

    Path one(std::string_view name, const Path& fallback = {}) const {
        const auto values = all(name);
        if (values.size() > 1) throw std::invalid_argument("Repeated --" + std::string(name) + " option.");
        return values.empty() ? fallback : values.front();
    }

    unsigned count(std::string_view name, unsigned fallback, unsigned low, unsigned high) const {
        return integer(one(name, std::to_string(fallback)), low, high);
    }

    void check(std::initializer_list<std::string_view> known, bool allowSelect = false) const {
        if (select && !allowSelect) throw std::invalid_argument("--select is available only for evaluate.");
        for (const auto& [key, value] : options)
            if (std::find(known.begin(), known.end(), key) == known.end()) throw std::invalid_argument("Unknown option --" + key);
    }
};

struct Source {
    Path model, readout;
};

Source source(Path model, Path readout) {
    if (std::filesystem::is_directory(model)) {
        const auto original = model / "grid_reinforced.npz";
        if (readout.empty() && std::filesystem::is_regular_file(original)) readout = original;
        model /= "grid_memory.npz";
    }
    return {std::move(model), std::move(readout)};
}

Path assetPath(const Arguments& args, const Path& executable) {
#ifdef _WIN32
    static const auto running = [] {
        std::array<wchar_t, 32768> full{};
        const auto count = GetModuleFileNameW(nullptr, full.data(), static_cast<DWORD>(full.size()));
        if (!count || count == full.size()) return Path{};
        return Path(full.data()).parent_path();
    }();
#else
    const Path running;
#endif
    return args.one("assets", running.empty() ? std::filesystem::absolute(executable).parent_path() : running);
}

void newPath(const Path& path, const Path& suffix) {
    if (path.extension() != suffix || std::filesystem::exists(path))
        throw std::invalid_argument("Choose a new " + suffix.string() + " output path.");
}

Grid grid(const Arguments& args) {
    Grid result;
    result.laps = args.count("laps", 3, 1, 10);
    result.rate = args.count("rate", 2, 1, 2);
    if (const auto seed = args.one("seed"); !seed.empty())
        result.order = lineup(integer(seed, 0, std::numeric_limits<unsigned>::max()));
    if (const auto delay = args.one("observation-ms"); !delay.empty())
        result.delay = integer(delay, 100, 100) * 120 / 1000;
    if (const auto variation = args.one("variation"); !variation.empty())
        result.variation = integer(variation, 0, std::numeric_limits<unsigned>::max());
    return result;
}

FitDevice fitDevice(const Path& value) {
    if (value == "auto") return FitDevice::automatic;
    if (value == "cpu") return FitDevice::cpu;
    if (value == "cuda") return FitDevice::cuda;
    throw std::invalid_argument("Expected --device auto, cpu or cuda.");
}

int mainCommand(std::span<const Path> args) {
    if (args.size() <= 1 || (args.size() == 2 && args[1] == "--help")) {
        usage();
        return 0;
    }
    if (args.size() < 3 || args[2].string().starts_with("--")) throw std::invalid_argument("Specify an output path or run folder.");
    const auto verb = args[1].string();
    const auto& path = args[2];
    const Arguments options(args.subspan(3));

    if (verb == "fit") {
        options.check({"practice", "teacher", "readout", "epochs", "individual-epochs", "batch", "workers", "seed", "blend", "steps", "device"});
        FitOptions fitOptions;
        fitOptions.folder = path;
        fitOptions.practice = options.all("practice");
        const auto teacher = source(options.one("teacher"), options.one("readout"));
        fitOptions.teacher = teacher.model;
        fitOptions.reinforced = teacher.readout;
        fitOptions.epochs = options.count("epochs", fitOptions.epochs, 1, 10000);
        fitOptions.individualEpochs = options.count("individual-epochs", fitOptions.individualEpochs, 1, 10000);
        fitOptions.batch = options.count("batch", fitOptions.batch, 1, 1024);
        fitOptions.workers = options.count("workers", fitOptions.workers, 1, 32);
        fitOptions.seed = options.count("seed", fitOptions.seed, 0, std::numeric_limits<unsigned>::max());
        fitOptions.blend = real(options.one("blend", "0.15"));
        fitOptions.device = fitDevice(options.one("device", "auto"));
        if (!options.one("steps").empty()) fitOptions.steps = options.count("steps", 0, 0, 270000);
        fit(fitOptions);
        return 0;
    }
    if (verb == "export") {
        options.check({"model", "readout"});
        const auto original = source(options.one("model"), options.one("readout"));
        if (original.model.empty()) throw std::invalid_argument("An export requires --model.");
        newPath(path, ".dfai");
        Weights::load(original.model, original.readout).save(path);
        return 0;
    }
    const auto assets = assetPath(options, args.front());
    if (verb == "collect") {
        options.check({"assets", "grid-models", "teacher", "readout", "seed", "laps", "rate", "observation-ms", "variation"});
        newPath(path, ".npz");
        const auto original = source(options.one("teacher"), options.one("readout"));
        std::optional<Weights> teacher;
        if (!original.model.empty()) teacher = Weights::load(original.model, original.readout);
        else if (!original.readout.empty()) throw std::invalid_argument("A readout requires a teacher model.");
        const auto practice = collect(Course::load(assets, options.one("grid-models")), grid(options), teacher ? &*teacher : nullptr);
        practice.save(path);
        std::cout << std::accumulate(practice.lengths.begin(), practice.lengths.end(), std::size_t{0})
                  << " recorded DF-89 decisions across " << practice.lengths.size() << " drivers.\n";
        return 0;
    }
    if (verb == "rollout") {
        options.check({"assets", "grid-models", "model", "readout", "laps", "seed", "rate", "observation-ms", "variation", "base"});
        newPath(path, ".json");
        const auto original = source(options.one("model", assets / "Adelaide.dfai"), options.one("readout"));
        const auto weights = Weights::load(original.model, original.readout);
        const auto result = run(Course::load(assets, options.one("grid-models")), grid(options), weights.playable(nullptr, !options.count("base", 0, 0, 1)));
        df::write_json_atomic(path, result.json());
        std::cout << std::count_if(result.drivers.begin(), result.drivers.end(), [&](const auto& driver) {
            return driver.laps == result.grid.laps;
        }) << " finishers, " << result.invalid << " invalid laps, mean return " << result.meanReward() << ".\n";
        return 0;
    }
    if (verb == "reinforce" || verb == "evaluate" || verb == "report") {
        const auto original = source(options.one("model", assets / "Adelaide.dfai"), {});
        const auto weights = Weights::load(original.model);
        const auto course = Course::load(assets, options.one("grid-models"));
        if (verb == "reinforce") {
            options.check({"assets", "grid-models", "model", "seed", "pairs", "laps", "rate", "workers"});
            ReinforceOptions schedules;
            schedules.folder = path;
            schedules.seed = options.count("seed", schedules.seed, 0, std::numeric_limits<unsigned>::max());
            schedules.pairs = options.count("pairs", schedules.pairs, 1, 100);
            schedules.laps = options.count("laps", schedules.laps, 1, 10);
            schedules.workers = options.count("workers", schedules.workers, 1, 32);
            if (const auto rates = options.all("rate"); !rates.empty()) {
                schedules.rates.clear();
                for (const auto& value : rates) schedules.rates.push_back(integer(value, 1, 2));
            }
            reinforce(course, weights, schedules);
        } else if (verb == "evaluate") {
            options.check({"assets", "grid-models", "model", "split", "workers", "reduce"}, true);
            std::vector<int> reduced;
            for (const auto& value : options.all("reduce")) reduced.push_back(static_cast<int>(integer(value, 7, 32)));
            evaluate(course, weights, path, options.select, options.one("split").string(), reduced,
                     options.count("workers", 5, 1, 32));
        } else {
            options.check({"assets", "grid-models", "model", "out", "export"});
            const auto output = options.one("out");
            if (output.empty()) throw std::invalid_argument("Set --out to the report folder.");
            report(course, weights, path, output, options.one("export"));
        }
        return 0;
    }
    throw std::invalid_argument("Unknown academy command. Run --help.");
}

} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
        const std::vector<Path> args(argv, argv + argc);
        return mainCommand(args);
    } catch (const std::exception& problem) {
        std::cerr << "DF-89 academy: " << problem.what() << '\n';
        return 1;
    }
}
