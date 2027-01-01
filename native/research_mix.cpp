#include "research_film.hpp"
#include "audio_scene.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>

namespace df::film {
namespace {
AudioFrame listen(const Shot& shot,const Simulation& session,RaceAudio& mix,
                  const std::shared_ptr<const RadioBank>& channels,double seconds)
{
    const auto& race=session.race();
    const auto i=shot.number-7;
    const auto& car=race.cars.at(i);
    const auto& pit=session.pit(i);
    RaceListener listener{car.x,car.y,car.z+.55,car.heading,Microphone::chase,std::size_t(i)};
    if (shot.mode=="onboard") listener.microphone=Microphone::cockpit;
    else if (shot.mode=="air" || shot.mode=="grid") {
        listener.microphone=Microphone::helicopter;
        listener.z+=shot.mode=="air"?28.:13.;
    } else if (shot.mode=="pitfront" || shot.mode=="side") {
        listener.microphone=Microphone::trackside;
        const double d=shot.mode=="side"?14.:4.;
        listener.x-=std::sin(car.heading)*d;
        listener.y+=std::cos(car.heading)*d;
        listener.z+=1.8;
    }
    auto frame=mix.sample(race,listener,false,nullptr,channels,seconds);
    require(frame.count==research::driversCount,"Missing engines in the five-lap mix.");
    if (pit.phase==research::PitPhase::service) {
        // Each corner follows its own gunner's job clock, including retries.
        const auto& work=session.service(i);
        for (int k=0;k<4;++k) {
            const double t=work.cornerPhase(k,pit.timer);
            if ((t>=.15 && t<.235) || (t>=.75 && t<.855)) frame.ambience.wheelGun+=.23;
        }
        frame.ambience.service=.5;
    }
    if (pit.phase!=research::PitPhase::race && pit.phase!=research::PitPhase::approach)
        frame.ambience.lane=.9;
    return frame;
}
} // namespace

void sound(const Options& opt,const Timeline& film,const DriverModel& street)
{
    static_assert(audioSampleRate==fps*samplesPerPicture);
    const auto count=film.frames()*samplesPerPicture;
    auto race=std::make_unique<Simulation>(film.source.grid.model,film.source.schedule,street,film.physics);
    auto bank=RadioBank::load(opt.assets/"data"/"radio_clips.npz");
    RaceAudio mix;
    AudioRenderer renderer;
    std::ofstream out;
    out.exceptions(std::ios::failbit|std::ios::badbit);
    out.open(opt.audio/"audio.s32",std::ios::binary);
    std::size_t cut=0;
    double energy=0,peak=0;
    bool hasLowBits=false;
    for (int sample=0;sample<count;sample+=audioBlockFrames) {
        while (sample>=film.shots[cut].end*samplesPerPicture) ++cut;
        const auto tick=std::uint64_t(sample)*120/audioSampleRate;
        while (race->race().ticks()<tick && !race->done()) race->step();
        auto scene=listen(film.shots[cut],*race,mix,bank,sample?.01:0.);
        const auto block=renderer.record(scene);
        const int size=2*std::min(audioBlockFrames,count-sample);
        for (int i=0;i<size;++i) {
            const double v=double(block[i])/2147483648.;
            energy+=v*v;
            peak=std::max(peak,std::abs(v));
            hasLowBits|=(block[i]&0xff00)!=0;
        }
        out.write(reinterpret_cast<const char*>(block.data()),std::streamsize(size*sizeof(block[0])));
        if (sample%(audioSampleRate*60)==0) std::cout<<"Mix "<<sample/audioSampleRate<<" s"<<std::endl;
    }
    out.close();
    require(energy>0. && peak<=1. && hasLowBits,"Unexpected empty or low resolution master recording.");
    if (opt.mode==Mode::movie) {
        while (!race->done()) race->step();
        require(score(*race,film,street)==film.timing,"Audio pass did not reproduce the recorded result.");
    }
    write_json_atomic(opt.out/"audio.json",Json::object({{"rate",audioSampleRate},{"channels",2},{"bits",24},
        {"samples_per_channel",count},{"duration",double(count)/audioSampleRate},{"peak",peak},
        {"rms",std::sqrt(energy/(2.*count))}}));
}
} // namespace df::film
