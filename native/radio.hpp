#pragma once

#include "audio.hpp"

#include <map>
#include <optional>
#include <string>

namespace df {

enum class RadioRole { engineer, driver, crew };
struct RadioVoice {
    unsigned uid = 0;
    int communication = 50, composure = 50;
};
struct RadioCall {
    RadioRole role = RadioRole::engineer;
    int number = 0;
    std::string text;
    int priority = 1;
    std::uint64_t serial = 0;
    std::string delivery;
    std::optional<RadioVoice> voice;
};

struct RadioTransmission {
    RadioCall call;
    double duration = 0;
    std::vector<float> recording;
};

class RadioBank {
public:
    static constexpr int sampleRate = 12000;
    static constexpr double keyIn = .128, keyOut = .192;
    static std::shared_ptr<const RadioBank> load(const std::filesystem::path& path);
    std::shared_ptr<const RadioTransmission> prepare(RadioCall call) const;
    std::size_t clipCount() const { return clips_.size(); }

private:
    std::map<std::string, std::pair<std::size_t, std::size_t>, std::less<>> clips_;
    std::vector<std::int16_t> samples_;
};

class TeamRadio {
public:
    int channel() const { return channel_; }
    std::string_view label() const;
    void setChannel(int channel);
    void cycleChannel();
    void clear();
    const RadioCall* active() const { return air_ ? &air_->call : nullptr; }
    std::shared_ptr<const RadioTransmission> transmission() const { return air_; }
    std::size_t queued() const { return queue_.size(); }
    void cancel(int number, std::string_view topic);
    void cancelCar(int number);
    void say(std::string_view topic, RadioCall call, std::optional<RadioCall> reply = {},
             double ttl = 4, double cooldown = 0);
    void address(int number, std::string_view topic, std::string_view text, int priority = 1,
                 bool acknowledge = false, std::string delivery = {}, RadioRole role = RadioRole::engineer,
                 std::optional<RadioVoice> voice = {}, double ttl = 4, double cooldown = 0);
    void update(double seconds, const std::shared_ptr<const RadioBank>& bank);

private:
    using Topic = std::pair<int, std::string>;
    struct Message {
        Topic topic;
        RadioCall call;
        double expiry;
        std::optional<RadioCall> reply;
    };
    int channel_ = 0;
    std::uint64_t serial_ = 0;
    double clock_ = 0, remaining_ = 0;
    Topic topic_;
    std::map<Topic, double> last_;
    std::vector<Message> queue_;
    std::shared_ptr<const RadioTransmission> air_;
    std::optional<RadioCall> reply_;
};

class RadioReceiver {
public:
    void render(const std::shared_ptr<const RadioTransmission>& air, Microphone mic,
                const AudioPreferences& preferences, std::span<float> output, std::span<float> receiver);
    void silence();

private:
    std::shared_ptr<const RadioTransmission> active_;
    std::size_t offset_ = 0, noiseIndex_ = 0;
    std::uint32_t random_ = 4900;
    std::array<float, 52> noise_{};
    float shortSum_ = 0, longSum_ = 0, duck_ = 1;
    float voiceGain_ = 1, staticGain_ = 1;

    float hiss();
};

} // namespace df
