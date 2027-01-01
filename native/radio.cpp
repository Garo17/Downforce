#include "radio.hpp"

#include "arrays.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <sstream>

namespace df {
namespace {

constexpr float tau = 2 * std::numbers::pi_v<float>;

std::string clipKey(std::string_view role, std::string_view phrase) {
    std::string result(role);
    result.push_back('\n');
    result.append(phrase);
    return result;
}

std::string roleName(const RadioCall& call) {
    switch (call.role) {
    case RadioRole::driver: return call.number < 10 ? "driver-0" + std::to_string(call.number)
                                                  : "driver-" + std::to_string(call.number);
    case RadioRole::crew: return "crew";
    case RadioRole::engineer: return call.delivery == "Strategy" ? "strategist" : "engineer";
    }
    return {};
}

double voiceScale(const RadioCall& call) {
    constexpr std::pair<std::string_view, double> delivery[] = {
        {"Confident", .90}, {"Under pressure", .90}, {"Frustrated", .88}, {"Shaken", 1.15},
        {"Overwhelmed", .94}, {"Hesitant", 1.18}, {"Encouraging", .94}, {"Reassuring", 1.08},
        {"Firm", .88},
    };
    double scale = 1;
    for (const auto& [name, value] : delivery) {
        if (name == call.delivery) scale = value;
    }
    if (const auto& voice = call.voice) {
        const double communication = std::clamp(voice->communication, 0, 100) / 100.;
        const double composure = std::clamp(voice->composure, 0, 100) / 100.;
        scale *= .94 + .018 * (5 * (voice->uid % 9) % 9) + .11 * (communication - .5);
        if (call.priority >= 4) scale *= 1 - .12 * (1 - composure);
    }
    return scale;
}

float average(float value, std::array<float, 33>& line, float& sum, std::size_t width, std::size_t i) {
    const auto index = i % width;
    sum += value - line[index];
    line[index] = value;
    return sum / static_cast<float>(width);
}

double fallbackDuration(std::string_view phrase) {
    const std::string copy(phrase);
    std::istringstream words(copy);
    std::size_t count = 0;
    for (std::string word; words >> word;) ++count;
    return std::max(1.2, .32 * static_cast<double>(count) + RadioBank::keyIn + RadioBank::keyOut);
}

} // namespace

std::shared_ptr<const RadioBank> RadioBank::load(const std::filesystem::path& path) {
    const auto archive = npz::read(path, 32u << 20);
    const auto& keys = archive.at("keys");
    const auto& bounds = archive.at("bounds");
    const auto& pcm = archive.at("pcm");
    if (keys.shape.size() != 2 || keys.shape[1] != 2 || pcm.shape.size() != 1
        || bounds.shape != npz::Shape{keys.shape[0], 2} || keys.shape[0] == 0) {
        throw std::runtime_error("Invalid radio recording archive");
    }
    auto bank = std::make_shared<RadioBank>();
    bank->samples_ = pcm.values<std::int16_t>();
    auto offsets = bounds.dtype == "<i8" ? bounds.values<std::int64_t>() : std::vector<std::int64_t>{};
    if (bounds.dtype == "<i4") {
        const auto indices = bounds.values<std::int32_t>();
        offsets.assign(indices.begin(), indices.end());
    }
    if (offsets.size() != keys.count()) throw std::runtime_error("Invalid radio recording index");
    for (std::size_t i = 0; i < keys.shape[0]; ++i) {
        const auto role = keys.text(i * 2);
        const auto phrase = keys.text(i * 2 + 1);
        const auto first = offsets[i * 2], last = offsets[i * 2 + 1];
        if (role.empty() || phrase.empty() || first < 0 || last <= first
            || static_cast<std::uint64_t>(last) > bank->samples_.size() || last - first > sampleRate * 30) {
            throw std::runtime_error("Invalid radio recording bounds");
        }
        if (!bank->clips_.emplace(clipKey(role, phrase), std::pair{first, last}).second) {
            throw std::runtime_error("Duplicate radio recording");
        }
    }
    return bank;
}

std::shared_ptr<const RadioTransmission> RadioBank::prepare(RadioCall call) const {
    auto tx = std::make_shared<RadioTransmission>();
    tx->call = std::move(call);
    const auto found = clips_.find(clipKey(roleName(tx->call), tx->call.text));
    if (found == clips_.end()) {
        tx->duration = fallbackDuration(tx->call.text);
        return tx;
    }
    const auto [start, end] = found->second;
    const auto size = static_cast<std::size_t>(std::lround(static_cast<double>(end - start) * voiceScale(tx->call)));
    tx->duration = keyIn + static_cast<double>(size) / sampleRate + keyOut;
    tx->recording.resize(size);
    const bool driver = tx->call.role == RadioRole::driver;
    std::array<float, 33> input{}, compressed{}, filtered{};
    float inputSum = 0, compressedSum = 0, filteredSum = 0;
    const double step = size <= 1 ? 0 : static_cast<double>(end - start - 1) / static_cast<double>(size - 1);
    for (std::size_t i = 0; i < size; ++i) {
        const double position = static_cast<double>(i) * step;
        const auto at = std::min(static_cast<std::size_t>(position), end - start - 1);
        const auto next = std::min(start + at + 1, end - 1);
        const float dry = std::lerp(static_cast<float>(samples_[start + at]), static_cast<float>(samples_[next]),
                                    static_cast<float>(position - static_cast<double>(at))) / 4096;
        const float high = dry - average(dry, input, inputSum, driver ? 22 : 31, i);
        const float limited = std::tanh(high * (driver ? 1.30f : 1.08f));
        const float colored = .22f * limited
            + .78f * average(limited, compressed, compressedSum, driver ? 3 : 2, i);
        tx->recording[i] = colored - .74f * average(colored, filtered, filteredSum, 33, i);
    }
    return tx;
}

std::string_view TeamRadio::label() const {
    if (channel_ == 7) return "07";
    if (channel_ == 8) return "08";
    if (channel_ == -1) return "OFF";
    return "TEAM";
}

void TeamRadio::setChannel(int channel) {
    if (channel == -1 || channel == 0 || channel == 7 || channel == 8) {
        if (channel_ != channel) {
            channel_ = channel;
            clear();
        }
    }
}

void TeamRadio::cycleChannel() {
    setChannel(channel_ == 0 ? 7 : channel_ == 7 ? 8 : channel_ == 8 ? -1 : 0);
}

void TeamRadio::clear() {
    queue_.clear();
    air_.reset();
    reply_.reset();
    topic_ = {};
    remaining_ = 0;
    last_.clear();
}

void TeamRadio::cancel(int number, std::string_view topic) {
    std::erase_if(queue_, [&](const Message& m) { return m.topic.first == number && m.topic.second == topic; });
    if (air_ && topic_.first == number && topic_.second == topic) {
        air_.reset();
        reply_.reset();
        remaining_ = 0;
    }
}

void TeamRadio::cancelCar(int number) {
    std::erase_if(queue_, [&](const Message& m) { return m.topic.first == number; });
    if (air_ && topic_.first == number) {
        air_.reset();
        reply_.reset();
        remaining_ = 0;
    }
}

void TeamRadio::say(std::string_view topic, RadioCall call, std::optional<RadioCall> reply,
                    double ttl, double cooldown) {
    if (channel_ == -1 || (channel_ != 0 && call.number != 0 && channel_ != call.number)) return;
    Topic key{call.number, topic};
    if (const auto i = last_.find(key); i != last_.end() && clock_ - i->second < cooldown) return;
    if (air_ && topic_ == key && air_->call.text == call.text) {
        reply_ = std::move(reply);
        return;
    }
    cancel(call.number, topic);
    queue_.push_back({std::move(key), std::move(call), clock_ + ttl, std::move(reply)});
}

void TeamRadio::address(int number, std::string_view topic, std::string_view text, int priority,
                        bool acknowledge, std::string delivery, RadioRole role,
                        std::optional<RadioVoice> voice, double ttl, double cooldown) {
    if (number != 0 && number != 7 && number != 8) return;
    const std::string name = number == 7 ? "SEVEN" : "EIGHT";
    std::string phrase(text);
    if (number != 0 && text != "GO, GO, GO.") phrase = name + ", " + phrase;
    std::optional<RadioCall> reply;
    if (number && acknowledge) reply = RadioCall{RadioRole::driver, number, name + ". COPY.", 2, 0, {}, {}};
    say(topic, {role, number, std::move(phrase), priority, 0, std::move(delivery), voice},
        std::move(reply), ttl, cooldown);
}

void TeamRadio::update(double seconds, const std::shared_ptr<const RadioBank>& bank) {
    if (!std::isfinite(seconds) || seconds < 0) return;
    clock_ += seconds;
    remaining_ -= seconds;
    if (air_ && remaining_ <= 0) {
        if (reply_) queue_.push_back({topic_, std::move(*reply_), clock_ + 1.5, {}});
        reply_.reset();
        air_.reset();
        remaining_ = .17;
    }
    std::erase_if(queue_, [&](const Message& m) { return m.expiry <= clock_; });
    if (queue_.empty()) return;
    const auto next = std::ranges::max_element(queue_, {}, [](const Message& m) { return m.call.priority; });
    if (remaining_ > 0 && next->call.priority <= std::max(3, air_ ? air_->call.priority : 0)) return;
    next->call.serial = ++serial_;
    if (bank) {
        air_ = bank->prepare(std::move(next->call));
    } else {
        auto message = std::make_shared<RadioTransmission>();
        message->duration = fallbackDuration(next->call.text);
        message->call = std::move(next->call);
        air_ = std::move(message);
    }
    remaining_ = air_->duration;
    topic_ = std::move(next->topic);
    reply_ = std::move(next->reply);
    last_[topic_] = clock_;
    queue_.erase(next);
}

float RadioReceiver::hiss() {
    random_ ^= random_ << 13;
    random_ ^= random_ >> 17;
    random_ ^= random_ << 5;
    const float white = static_cast<float>(random_ >> 8) * (2.f / 16777216) - 1;
    const auto oldShort = (noiseIndex_ + noise_.size() - 7) % noise_.size();
    shortSum_ += white - noise_[oldShort];
    longSum_ += white - noise_[noiseIndex_];
    noise_[noiseIndex_] = white;
    noiseIndex_ = (noiseIndex_ + 1) % noise_.size();
    return (shortSum_ / 7 - longSum_ / static_cast<float>(noise_.size())) * 4.58f;
}

void RadioReceiver::silence() {
    *this = RadioReceiver{};
}

void RadioReceiver::render(const std::shared_ptr<const RadioTransmission>& air, Microphone mic,
                           const AudioPreferences& preferences, std::span<float> output, std::span<float> receiver) {
    if (air != active_) {
        const float oldDuck = duck_;
        silence();
        duck_ = oldDuck;
        active_ = air;
        if (air) random_ = static_cast<std::uint32_t>(4900 + air->call.number + 13 * air->call.serial);
    }
    if ((!air || air->recording.empty()) && duck_ == 1) return;
    const AudioLayer layer = !air || air->call.role == RadioRole::engineer ? AudioLayer::engineer
        : air->call.role == RadioRole::crew ? AudioLayer::crew : AudioLayer::driver;
    const bool driver = air && air->call.role == RadioRole::driver;
    const float targetVoice = preferences.level(layer), targetStatic = preferences.level(AudioLayer::radioStatic);
    if (offset_ == 0) {
        voiceGain_ = targetVoice;
        staticGain_ = targetStatic;
    }
    const float position = mic == Microphone::cockpit ? 1.06f : mic == Microphone::trackside ? .94f : 1.f;
    const float pan = mic == Microphone::cockpit || !air ? 0.f
        : air->call.number == 7 ? -.13f : air->call.number == 8 ? .13f : 0.f;
    const float frames = static_cast<float>(output.size() / 2);
    const float initialDuck = duck_;
    float correction = 0;
    for (std::size_t i = 0; i < output.size(); i += 2) {
        const float f = static_cast<float>(i / 2) / std::max(1.f, frames - 1);
        const float voice = std::lerp(voiceGain_, targetVoice, f);
        const float noiseGain = std::lerp(staticGain_, targetStatic, f);
        const float t = static_cast<float>(offset_++) / audioSampleRate;
        float sample = 0, targetDuck = 1;
        if (air && !air->recording.empty() && t < air->duration) {
            const float closing = static_cast<float>(air->duration) - t;
            const float index = (t - static_cast<float>(RadioBank::keyIn)) * RadioBank::sampleRate;
            float speech = 0;
            if (index >= 0 && index <= static_cast<float>(air->recording.size() - 1)) {
                const auto first = static_cast<std::size_t>(index);
                const auto second = std::min(first + 1, air->recording.size() - 1);
                speech = std::lerp(air->recording[first], air->recording[second], index - static_cast<float>(first));
            }
            const float white = hiss();
            float carrier = white * ((driver ? .032f : .015f)
                + .103f * std::exp(-30 * std::abs(t - .032f))
                + .137f * std::exp(-29 * std::abs(closing - .098f)));
            if (driver) carrier += .014f * std::sin(tau * 94 * t + 1.4f * std::sin(36 * t));
            const auto click = [&](float age, float pitch) {
                return (.27f * std::sin(tau * pitch * age) + .19f * white) * std::exp(-171 * std::abs(age));
            };
            carrier += click(t - .009f, 834) + click(closing - .041f, 641);
            carrier *= std::clamp(std::min(t, closing) * 175, 0.f, 1.f);
            sample = position * (.73f * speech * voice + carrier * noiseGain);
            const float open = std::clamp(std::min(t / static_cast<float>(RadioBank::keyIn),
                                                 closing / static_cast<float>(RadioBank::keyOut)), 0.f, 1.f);
            targetDuck -= .73f * open * std::min(1.f, voice);
        }
        if (i == 0) correction = initialDuck - targetDuck;
        duck_ = targetDuck + correction * (1 - f);
        output[i] *= duck_;
        output[i + 1] *= duck_;
        // Keep the receiver's own limiter and level after the race bus.
        // This preserves the radio's stereo balance through a loud field.
        receiver[i] = std::tanh(.68f * sample * (1 - pan)) * (22100.f / 32767);
        receiver[i + 1] = std::tanh(.68f * sample * (1 + pan)) * (22100.f / 32767);
    }
    voiceGain_ = targetVoice;
    staticGain_ = targetStatic;
}

} // namespace df
