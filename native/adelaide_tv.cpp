#include "adelaide_tv.hpp"

#include "adelaide_tv_voice.hpp"
#include "audio.hpp"
#include "live.hpp"

#include <algorithm>
#include <cmath>

namespace df::tv {
namespace {

std::string numberText(int number)
{
    return (number>=0 && number<10?"0":"")+std::to_string(number);
}

Status status(const Race& race)
{
    if (std::ranges::any_of(race.cars,[](const Car& car){return car.finished && !car.retired;}))
        return Status::finish;
    if (const auto* live=race.live()) {
        const auto& director=live->director;
        if (director.stopped()) return Status::red;
        if (director.escort()) return Status::safety;
        if (director.phase==Flag::yellow || director.phase==Flag::doubleYellow) return Status::yellow;
    }
    return Status::racing;
}

void order(Frame& frame,const Race& race,bool finished)
{
    std::array<std::size_t,3> row{};
    frame.count=0;
    frame.leaders={};
    for (std::size_t index=0;index<race.cars.size();++index) {
        const auto& car=race.cars[index];
        if (car.retired || (finished && !car.finished)) continue;
        int at=frame.count;
        while (at>0 && race.cars[row[at-1]].position>car.position) --at;
        if (at==int(row.size())) continue;
        frame.count=std::min(frame.count+1,int(row.size()));
        for (int j=frame.count-1;j>at;--j) row[j]=row[j-1];
        row[at]=index;
    }
    for (int i=0;i<frame.count;++i) {
        const auto index=row[i];
        const auto& car=race.cars[index];
        frame.leaders[i]={car.number,car.position,car.lap,car.speed,car.trackDistance,car.last,race.finishTime(index)};
    }
}

struct Turn {
    std::int64_t period;
    int answer;
    double age,slot;
};

Turn timing(Channel channel,double time)
{
    const double length=channel==Channel::pit?8.4:channel==Channel::press?6.:8.;
    const double second=channel==Channel::pit?3.15:channel==Channel::press?2.:4.;
    const auto period=static_cast<std::int64_t>(time/length);
    const double age=time-double(period)*length;
    const int answer=age>=second?1:0;
    return {period,answer,age,answer?length-second:second};
}

int camera(const Frame& frame,Turn cue)
{
    switch (frame.channel) {
    case Channel::pit: return cue.age<2.85?0:cue.age<6.78?1:2;
    case Channel::booth: {
        constexpr int shots[]{0,2,1,0};
        return shots[(cue.period*2+cue.answer)%4];
    }
    case Channel::control: return int((cue.period*2+cue.answer)%3);
    case Channel::press: return cue.answer?1+int(cue.period):cue.period?4:0;
    }
    return 0;
}

std::string carNumber(int number)
{
    constexpr std::string_view small[]{"zero","one","two","three","four","five","six","seven","eight","nine",
        "ten","eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen","eighteen","nineteen"};
    constexpr std::string_view tens[]{"","","twenty","thirty","forty","fifty","sixty","seventy","eighty","ninety"};
    if (number<0 || number>99) return "Car "+std::to_string(number);
    if (number<20) return "Car "+std::string(small[number]);
    return "Car "+std::string(tens[number/10])+(number%10?" "+std::string(small[number%10]):"");
}

using Exchange=std::array<std::string_view,2>;

Exchange interview(const Frame& frame,std::int64_t period)
{
    if (frame.status==Status::red) return {"Red flag. What now?","We wait for the green flag."};
    if (frame.status==Status::safety) return {"What now?","Stay behind the safety car. Hold position."};
    constexpr Exchange entries[]{
        {"How are the tyres?","We have the crew ready with fresh slicks."},
        {"Where is the time?","The last corner. A good exit onto the straight."},
        {"What do you watch?","The brakes. They get hot behind another car."},
    };
    return entries[period%3];
}

std::string commentary(const Frame& frame,Turn cue)
{
    const bool reply=cue.answer!=0;
    const auto leader=frame.count?carNumber(frame.leaders[0].number):std::string{};
    switch (frame.status) {
    case Status::finish: return reply?"What a finish!":leader+" wins!";
    case Status::red: return reply?"Watch for the green flag.":"Red flag. The race is stopped.";
    case Status::safety: return reply?"Hold position. No room for a move.":"The safety car is out.";
    case Status::yellow: return reply?"The drivers have to leave room.":"Yellow flags on the circuit.";
    case Status::racing: break;
    }
    if (leader.empty()) return reply?"Watch the clock.":"Back to the pits.";
    switch (cue.period%3) {
    case 0: return reply?(frame.count>1?carNumber(frame.leaders[1].number)+" is next.":"Watch the clock."):
                          leader+" leads the field.";
    case 1: return reply?"Watch the inside line at the next corner.":"Full noise on the pit straight!";
    default: return reply?"Keep an eye on the tyres.":leader+" is in front.";
    }
}

Caption dialogue(const Frame& frame,Turn cue)
{
    const bool reply=cue.answer!=0;
    switch (frame.channel) {
    case Channel::pit:
        return {reply?Speaker::engineer:Speaker::reporter,reply?"RACE ENGINEER":"PIT REPORTER",
                std::string(interview(frame,cue.period)[cue.answer]),frame.number};
    case Channel::booth:
        return {reply?Speaker::eva:Speaker::max,reply?"EVA KENT":"MAX ROWE",commentary(frame,cue)};
    case Channel::control: {
        constexpr std::string_view names[]{"one","two","three"};
        const auto source=std::string(names[frame.source]);
        return {reply?Speaker::mixer:Speaker::producer,reply?"VISION MIXER":"PRODUCER",
                reply?"Camera "+source+" on. Sound is good.":"Take "+source+". Hold the wide shot."};
    }
    case Channel::press: {
        constexpr Exchange prompts[]{
            {"How does it feel?","A great win. I want to thank the entire team."},
            {"A tough race?","I had to watch the tyres on the last lap."},
            {"What was the key?","A good run out of the last corner."},
        };
        const int number=frame.leaders[cue.period].number;
        return {reply?Speaker::driver:Speaker::moderator,reply?"DRIVER  /  #"+numberText(number):"PRESS OFFICE",
                std::string(prompts[cue.period][cue.answer]),reply?number:0};
    }
    }
    return {};
}

float mouth(const Speech& speech,double at)
{
    // A short symmetric energy window follows the actual local recording.
    const auto pos=std::size_t(std::max(0.,at)*audioSampleRate);
    constexpr std::size_t radius=384;
    if (pos>=speech.samples.size()) return 0;
    const auto begin=pos>radius?pos-radius:0;
    const auto end=std::min(pos+radius,speech.samples.size());
    float energy=0;
    for (std::size_t i=begin;i<end;++i) energy+=speech.samples[i]*speech.samples[i];
    return std::clamp(std::sqrt(energy/float(end-begin)) * 6.f,0.f,1.f);
}

float rehearsal(std::string_view text,double age)
{
    // Keep articulating while the audio device or speech service is absent.
    const double letter=std::max(0.,(age-.060)*17);
    const auto i=std::size_t(letter);
    if (age<.060 || i>=text.size()) return 0;
    const auto ch=text[i];
    if (ch==' ' || ch=='.' || ch=='!' || ch=='?' || ch=='b' || ch=='p' || ch=='m') return 0;
    const bool open=std::string_view("aeiouAEIOU").find(ch)!=std::string_view::npos;
    return (open?.80f:.32f)*float(std::sin((letter-double(i))*3.14159265358979));
}

} // namespace

Programme::Programme(bool speechEnabled):enabled_(speechEnabled) {}
Programme::~Programme()=default;

void Programme::reset()
{
    active_=false;
    cue_=-1;
    until_=-1;
    speech_.reset();
    frame_={};
}

bool Programme::update(Channel channel,const Race& race,int focus,double time)
{
    time=std::isfinite(time)?std::clamp(time,0.,1e9):0.;
    if (frame_.channel!=channel || frame_.time>time) reset();
    const bool press=channel==Channel::press;
    frame_.channel=channel;
    frame_.japan=race.settings().track && race.settings().track->circuit &&
        race.settings().track->circuit->originalSuzuka();
    frame_.time=time;
    frame_.raceTime=race.elapsed;
    frame_.number=focus>=0 && std::size_t(focus)<race.cars.size()?race.cars[focus].number:7;
    frame_.status=status(race);
    if (!press || !active_) order(frame_,race,press);
    if (press && time>=6.*frame_.count) {
        speech_.reset();
        return false;
    }
    active_=true;
    const auto turn=timing(channel,time);
    frame_.source=int((turn.period*2+turn.answer)%std::max(1,frame_.count));
    frame_.shot=time<until_?override_:camera(frame_,turn);
    const auto cue=turn.period*2+turn.answer;
    if (cue!=cue_) {
        cue_=cue;
        begin_=time;
        frame_.caption=dialogue(frame_,turn);
        ++sequence_;
        speech_.reset();
        if (enabled_) {
            if (!voice_) voice_=std::make_unique<Voice>();
            voice_->request({sequence_,frame_.caption,turn.slot});
        }
    }
    if (!speech_ && voice_) {
        speech_=voice_->ready(sequence_);
        if (speech_) playback_=time;
    }
    frame_.cueAge=time-begin_;
    frame_.mouth=speech_?mouth(*speech_,time-playback_):rehearsal(frame_.caption.line,frame_.cueAge);
    return true;
}

void Programme::cut()
{
    if (!active_) return;
    const bool press=frame_.channel==Channel::press;
    int shot=(frame_.shot+1)%(press?5:3);
    if (press && shot>frame_.count && shot<4) shot=4;
    frame_.shot=override_=shot;
    until_=frame_.time+4.;
}

} // namespace df::tv
