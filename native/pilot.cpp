#include "pilot.hpp"

#include <atomic>
#include <chrono>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#endif

namespace df::pilot {
namespace {

drivers::Dense decode(const npz::Archive& archive) {
    return drivers::Dense::from(archive, "p", 0, 6, 40, 32, 3);
}

std::string fingerprint(const npz::Archive& archive) {
#ifdef _WIN32
    struct Hash {
        BCRYPT_ALG_HANDLE provider{};
        BCRYPT_HASH_HANDLE handle{};
        ~Hash() {
            if (handle) BCryptDestroyHash(handle);
            if (provider) BCryptCloseAlgorithmProvider(provider, 0);
        }
    } hash;
    auto check = [](NTSTATUS status) {
        if (status < 0) throw std::runtime_error("Cannot compute the GP1 policy fingerprint.");
    };
    check(BCryptOpenAlgorithmProvider(&hash.provider, BCRYPT_SHA256_ALGORITHM, nullptr, 0));
    check(BCryptCreateHash(hash.provider, &hash.handle, nullptr, 0, nullptr, 0, 0));
    for (int part = 0; part != 6; ++part) {
        const auto& bytes = archive.at("p" + std::to_string(part)).bytes;
        check(BCryptHashData(hash.handle, const_cast<PUCHAR>(bytes.data()), static_cast<ULONG>(bytes.size()), 0));
    }
    std::array<unsigned char, 32> bytes{};
    check(BCryptFinishHash(hash.handle, bytes.data(), static_cast<ULONG>(bytes.size()), 0));
    constexpr std::string_view hex = "0123456789abcdef";
    std::string result;
    result.reserve(64);
    for (auto byte : bytes) {
        result.push_back(hex[byte >> 4]);
        result.push_back(hex[byte & 15]);
    }
    return result;
#else
    (void)archive;
    throw std::runtime_error("GP1 policy profiles require Windows CNG.");
#endif
}

Race setupRace(const Course& course, DriverModel model, const std::shared_ptr<drivers::PackSettings>& pack,
               unsigned laps, bool demonstration) {
    RaceSettings settings;
    settings.pack = pack;
    settings.track = course.physics;
    auto car = VehicleSetup::club();
    car.engine.clutch = !demonstration;
    settings.entries.assign(pack->assignments.size(), car);
    return Race(course.nodes, static_cast<int>(pack->assignments.size()), static_cast<int>(laps), std::move(model), settings);
}

void measure(const Race& race, std::span<LapReport> reports, std::span<bool> touching) {
    for (std::size_t i = 0; i != reports.size(); ++i) {
        auto& report = reports[i];
        const auto& car = race.cars[i];
        const auto& driver = race.pack()->driver(i);
        if (car.finished && report.laps == static_cast<unsigned>(car.lap)) continue;
        report.laps = static_cast<unsigned>(car.lap - (car.finished ? 0 : 1));
        report.decisions = driver.decisions;
        report.recoveries = driver.recoveries;
        report.invalid = car.invalidLaps;
        report.best = car.best;
        report.last = car.last;
        report.contacts += car.touching && !touching[i];
        touching[i] = car.touching;
        report.offroad += !race.settings().track->circuit->racingSurfaceAt(car.x, car.y, car.z);
    }
}

} // namespace

Policy Policy::load(const Path& path) {
    const auto archive = npz::read(path, 1u << 20);
    return {decode(archive), pilot::fingerprint(archive)};
}

DriverModel Policy::apply(DriverModel base) const {
    if (!base || !base->controls) throw std::invalid_argument("Load the original driver assets before applying a GP1 policy.");
    auto model = std::make_shared<brain::Model>(*base);
    auto networks = std::make_shared<drivers::Networks>(*base->controls);
    networks->teacher.steer = network;
    model->controls = std::move(networks);
    return model;
}

Path Policy::profile(const Path& home) const {
    return std::filesystem::absolute(home) / "trained-drivers" / fingerprint;
}

Course Layout::load() const {
    auto circuit = Circuit::load(path);
    if (circuit.route.empty()) throw std::invalid_argument("The training circuit needs a complete route.");
    if (start && !(std::isfinite(start->x) && std::isfinite(start->y)))
        throw std::invalid_argument("The starting coordinates must be finite metres.");
    if (start || reverse) {
        const auto point = start.value_or(circuit.route.front());
        circuit.setStart(point.x, point.y, reverse);
    }
    return Course::from(std::move(circuit));
}

std::array<double, 3> labels(const drivers::Vision& observation) {
    const auto [bearing, speed, delta, gear, load, risk] = observation;
    const double v = (speed + 1) * 25;
    const double lock = std::min(.50, .052 + std::atan(2.45 * 17 / (v * v + 50)));
    const double curvature = bearing / std::max(11., .70 * v);
    const double steer = std::clamp((2.45 + .00415 * v * v) * curvature / lock, -.96, .96);
    const double effort = delta * 16.5;
    if (!std::isfinite(gear)) throw std::invalid_argument("Invalid gear observation.");
    // Negative indices are reachable at the end of a recovery in the legacy table.
    const int column = static_cast<int>(std::clamp(gear + 1, -3., 2.));
    const auto gearIndex = static_cast<std::size_t>((column + 3) % 3);
    const double limit = std::array{.425, .56, .68}[gearIndex] * std::max(.4, 1 - .53 * load);
    const double gas = std::clamp(.14 + effort * .065, 0., limit) * std::max(0., 1 - 2 * risk);
    const double brake = std::max(std::clamp((-effort - 2.1) / 16.2, 0., .36), .65 * risk);
    return {steer, gas / .6, brake / .5};
}

Demonstration demonstrate(const Course& course, double pace) {
    if (!course.physics || !course.physics->circuit) throw std::invalid_argument("Demonstrations require a mapped circuit.");
    Demonstration report;
    auto pack = std::make_shared<drivers::PackSettings>();
    pack->launch = false;
    pack->paceIncludesTyres = true;
    pack->assignments.push_back({pace});
    pack->feedback = [&](const drivers::Vision& x) {
        report.observations.push_back(drivers::floats(x));
        const auto [steer, gas, brake] = labels(x);
        return Input{gas * .6, brake * .5, steer, 0, false};
    };
    auto race = setupRace(course, {}, pack, 1, true);
    const double seconds = std::clamp(30 + race.length() / 12, 180., 900.);
    std::array<bool, 1> touching{};
    while (!race.finished() && race.elapsed < seconds) {
        race.step({}, true);
        measure(race, std::span(&report.lap, 1), touching);
    }
    if (!race.finished()) report.observations.clear();
    return report;
}

std::vector<LapReport> verify(const Course& course, DriverModel model, unsigned cars, unsigned laps) {
    if (!course.physics || !course.physics->circuit || !model || !model->controls || cars < 1 || cars > 6 || laps < 1 || laps > 10)
        throw std::invalid_argument("Verification requires a loaded GP1 policy, a circuit, 1–6 cars and 1–10 laps.");
    auto pack = std::make_shared<drivers::PackSettings>();
    for (unsigned i = 0; i < cars; ++i) pack->assignments.push_back({1. - .018 * i});
    auto race = setupRace(course, std::move(model), pack, laps, false);
    std::vector<LapReport> reports(cars);
    std::array<bool, 6> touching{};
    const double seconds = std::clamp((30 + race.length() / 12) * laps, 180., 900. * laps);
    while (race.elapsed < seconds && std::ranges::any_of(race.cars, [](const Car& car) { return !car.finished; })) {
        race.step({}, true);
        measure(race, reports, touching);
    }
    return reports;
}

void saveNewPolicy(const Path& path, const drivers::Dense& network) {
    if (path.extension() != ".npz" || std::filesystem::exists(path))
        throw std::invalid_argument("Choose a new driver policy output ending in .npz.");
    npz::Archive archive{
        {"p0", npz::Array::make<float>({6, 40}, network.w)}, {"p1", npz::Array::make<float>({40}, network.b)},
        {"p2", npz::Array::make<float>({40, 32}, network.v)}, {"p3", npz::Array::make<float>({32}, network.c)},
        {"p4", npz::Array::make<float>({32, 3}, network.u)}, {"p5", npz::Array::make<float>({3}, network.d)}
    };
    (void)decode(archive);
    if (path.has_parent_path()) std::filesystem::create_directories(path.parent_path());
    static std::atomic<unsigned> serial{};
    auto pending = path;
    pending += ".pending-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count())
               + "-" + std::to_string(++serial);
    if (!std::filesystem::create_directory(pending)) throw std::runtime_error("Cannot reserve an output staging folder.");
    const auto staged = pending / "driver.npz";
    try {
        npz::write(staged, archive);
#ifdef _WIN32
        if (!MoveFileExW(staged.c_str(), path.c_str(), MOVEFILE_WRITE_THROUGH))
            throw std::system_error(GetLastError(), std::system_category(), "Cannot install new driver policy");
#else
        std::filesystem::create_hard_link(staged, path);
#endif
    } catch (...) {
        std::error_code error;
        std::filesystem::remove(staged, error);
        std::filesystem::remove(pending, error);
        throw;
    }
    std::error_code error;
    std::filesystem::remove(staged, error);
    std::filesystem::remove(pending, error);
}

} // namespace df::pilot
