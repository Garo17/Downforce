#include "audio.hpp"

#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include <algorithm>
#include <atomic>
#include <charconv>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <stdexcept>
#include <system_error>

namespace df {
namespace {

constexpr std::array<std::string_view, static_cast<std::size_t>(AudioLayer::count)> names{
    "exhaust", "intake", "mechanics", "gearbox", "clutch", "differential", "tyres", "brakes", "suspension",
    "wind", "aero", "buffeting", "cockpit", "impact", "crumple", "scrape", "debris", "rain", "visor",
    "spray", "splash", "lane", "wheels", "service", "garage", "crowd", "cheers", "claps", "trackside",
    "engineer", "driver", "crew", "static", "spool", "boost", "wastegate", "flutter", "direct", "walls",
    "structures", "echoes", "electrics", "starter", "firing", "rundown", "internals", "leaks", "running gear",
    "breakdown", "air loss", "carcass", "rim", "blowout", "rotor"
};

float bounded(float f) {
    return std::isfinite(f) ? std::clamp(f, 0.f, 2.f) : 1.f;
}

bool channelValid(int channel) {
    return channel == 0 || channel == 7 || channel == 8 || channel == -1;
}

} // namespace

std::string_view audioLayerName(AudioLayer layer) {
    const auto index = static_cast<std::size_t>(layer);
    return index < names.size() ? names[index] : std::string_view{};
}

float AudioPreferences::level(AudioLayer layer) const {
    const auto index = static_cast<std::size_t>(layer);
    return index < levels.size() ? bounded(levels[index]) : 0.f;
}

void AudioPreferences::set(AudioLayer layer, float value) {
    const auto index = static_cast<std::size_t>(layer);
    if (index < levels.size()) levels[index] = bounded(value);
}

AudioPreferences AudioPreferences::load(const std::filesystem::path& path) {
    AudioPreferences result;
    if (!std::filesystem::exists(path)) return result;
    std::ifstream file(path);
    std::string line;
    if (!std::getline(file, line) || line != "Downforce audio 1") return result;
    while (std::getline(file, line)) {
        const auto divider = line.find('=');
        if (divider == std::string::npos) continue;
        const std::string_view key(line.data(), divider);
        const auto value = line.data() + divider + 1;
        if (key == "channel" || key == "muted") {
            int setting;
            const auto [end, error] = std::from_chars(value, line.data() + line.size(), setting);
            if (error != std::errc{} || end != line.data() + line.size()) continue;
            if (key == "channel" && channelValid(setting)) result.channel = setting;
            if (key == "muted" && (setting == 0 || setting == 1)) result.muted = setting != 0;
            continue;
        }
        float setting;
        const auto [end, error] = std::from_chars(value, line.data() + line.size(), setting);
        if (error != std::errc{} || end != line.data() + line.size() || !std::isfinite(setting)) continue;
        if (key == "master") {
            result.master = bounded(setting);
        } else if (const auto found = std::ranges::find(names, key); found != names.end()) {
            result.set(static_cast<AudioLayer>(found - names.begin()), setting);
        }
    }
    return result;
}

void AudioPreferences::save(const std::filesystem::path& path) const {
    if (path.has_parent_path()) std::filesystem::create_directories(path.parent_path());
    static std::atomic_uint suffix{0};
    auto temporary = path;
    temporary += L"." + std::to_wstring(GetCurrentProcessId()) + L"."
        + std::to_wstring(suffix.fetch_add(1, std::memory_order_relaxed)) + L".tmp";
    try {
        std::ofstream file(temporary);
        file.exceptions(std::ios::failbit | std::ios::badbit);
        file.imbue(std::locale::classic());
        file << "Downforce audio 1\n" << std::setprecision(9)
             << "master=" << bounded(master) << "\nmuted=" << muted << "\nchannel=" << (channelValid(channel) ? channel : 0) << '\n';
        for (std::size_t i = 0; i < names.size(); ++i) file << names[i] << '=' << bounded(levels[i]) << '\n';
        file.close();
        if (!MoveFileExW(temporary.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
            throw std::system_error(static_cast<int>(GetLastError()), std::system_category(), "Saving audio preferences");
        }
    } catch (...) {
        std::error_code error;
        std::filesystem::remove(temporary, error);
        throw;
    }
}

} // namespace df
