#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

namespace df {
class Race;
namespace ui { class Board; }

namespace tv {

enum class Channel { pit, booth, control, press };
enum class Status { racing, yellow, safety, red, finish };
enum class Speaker { reporter, engineer, max, eva, producer, mixer, moderator, driver };

inline constexpr std::string_view title(Channel channel)
{
    constexpr std::string_view names[]{"PIT LANE", "COMMENTARY", "TV CONTROL", "PRESS CONFERENCE"};
    return names[static_cast<unsigned>(channel)];
}

inline constexpr std::string_view title(Status status)
{
    constexpr std::string_view labels[]{"RACE", "YELLOW", "SAFETY CAR", "RED FLAG", "FINISH"};
    return labels[static_cast<unsigned>(status)];
}

struct Leader {
    int number=0, position=0, lap=0;
    double speed=0, distance=0, lastLap=0, finishTime=0;
};

struct Caption {
    Speaker speaker=Speaker::reporter;
    std::string name;
    std::string line;
    int number=0;
};

struct Frame {
    Channel channel=Channel::pit;
    Status status=Status::racing;
    double time=0, raceTime=0, cueAge=0;
    int number=7, shot=0, count=0, source=0;
    float mouth=0;
    bool japan=false;
    std::array<Leader,3> leaders{};
    Caption caption;
};

// Original scripted TV dialogue, in the audio mixer's native sample rate.
// One immutable recording per playback. Identity distinguishes successive cues.
struct Speech {
    std::vector<float> samples;
};

class Programme {
public:
    explicit Programme(bool speechEnabled=true);
    ~Programme();
    Programme(const Programme&)=delete;
    Programme& operator=(const Programme&)=delete;
    void reset();
    // Samples the live field or the frozen classification. False returns the
    // finished press programme to results without advancing the simulation.
    bool update(Channel channel,const Race& race,int focus,double time);
    void cut();
    const Frame& frame() const {return frame_;}
    std::shared_ptr<const Speech> speech() const {return speech_;}
    double speechAge() const {return speech_?frame_.time-playback_:0.;}

private:
    struct Voice;
    std::unique_ptr<Voice> voice_;
    Frame frame_;
    std::shared_ptr<const Speech> speech_;
    bool enabled_,active_=false;
    std::int64_t cue_=-1;
    std::uint64_t sequence_=0;
    double begin_=0,playback_=0,until_=-1;
    int override_=0;
};

// The scene owns a small set of GL objects and is initialized on the first
// draw. Use and destroy it with the window's GL context current.
class Stage {
public:
    Stage();
    ~Stage();
    Stage(const Stage&)=delete;
    Stage& operator=(const Stage&)=delete;
    void draw(const Frame& frame,ui::Board& board,int width,int height,bool muted);
private:
    struct Graphics;
    std::unique_ptr<Graphics> graphics_;
};

} // namespace tv
} // namespace df
