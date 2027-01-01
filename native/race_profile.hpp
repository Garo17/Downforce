#pragma once
#include "window.hpp"
#include "render.hpp"
#include "audio_scene.hpp"
#include "radio.hpp"
#include "live.hpp"
#include "json.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <numeric>
#include <vector>

namespace df::desktop {
namespace profile {

struct Sample {
    unsigned tick;
    double simulation,audio,graphics,frame;
};

inline Json distribution(std::vector<double> values) {
    std::ranges::sort(values);
    const auto quantile=[&](double q){
        return values.at(static_cast<std::size_t>(std::ceil(q*values.size()))-1);
    };
    return Json::object({{"mean",std::accumulate(values.begin(),values.end(),0.)/values.size()},
        {"median",quantile(.5)},{"p95",quantile(.95)},{"p99",quantile(.99)},{"max",values.back()}});
}

inline Json classification(const Race& race) {
    Json rows=Json::array();
    for (std::size_t i=0;i<race.cars.size();++i) {
        const auto& c=race.cars.at(i);
        rows.push_back(Json::object({{"number",c.number},{"position",c.position},{"retired",c.retired},
            {"finished",c.finished},{"finish_s",c.finished ? Json(race.finishTime(i)) : Json{}},
            {"laps",c.lap-1},{"last_s",c.last},{"best_s",c.best},{"recoveries",race.recoveries(i)}}));
    }
    return rows;
}

} // namespace profile

// Use the interactive Game and renderer throughout. Mix real PCM on the
// calling thread here so a fast GPU cannot outrun the sound device and skip
// work. The separate simulation replay checks for any rendering side effects.
template<class GameType>
void raceProfile(Window& window,Renderer& renderer,GameType& game,
                 const std::filesystem::path& root,const std::filesystem::path& output,bool muted)
{
    using Clock=std::chrono::steady_clock;
    const auto ms=[](auto duration){return std::chrono::duration<double,std::milli>(duration).count();};
    auto& r=game.race;
    auto& v=game.view;
    if (r.cars.size()!=26 || !r.live() || v.laps!=3) throw std::runtime_error("The 26-car live race profile needs the full Adelaide grid.");
    constexpr double dt=2*tickSeconds;
    v.phase=Phase::running;
    v.automatic=true;v.hud=true;v.lens=Lens::cockpit;v.muted=muted;
    renderer.graphicsSettings(0,0);
    auto draw=[&]{
        renderer.draw(game.frame(),v,width,height);
        window.flip();
    };
    const auto bank=muted?nullptr:RadioBank::load(root/"data"/"radio_clips.npz");
    AudioRenderer mixer;
    const AudioPreferences levels;
    std::vector<profile::Sample> trace;
    trace.reserve(30000);
    std::size_t blocks=0,spoken=0;
    double energy=0;
    if (bank) (void)game.acousticFrame(0,bank);
    for (int i=0;i<30;++i) draw();
    glFinish();
    const auto [w,h,samples,filter]=renderer.rasterSettings();
    if (w!=width || h!=height || samples<4) throw std::runtime_error("The requested cockpit target is unavailable.");
    const auto start=Clock::now();
    auto previous=start;
    constexpr unsigned limit=120*1200;
    while (v.phase==Phase::running && r.ticks()<limit) {
        game.update(dt);
        const auto simulated=Clock::now();
        if (!muted) {
            // Mix the elapsed racing interval even on the update that opens
            // the silent results screen. No post-race time is charged here.
            const auto frame=game.acousticFrame(dt,bank,true);
            if (frame.count!=r.cars.size() || frame.microphone!=Microphone::cockpit)
                throw std::runtime_error("Missing motor or listener in the cockpit mix at tick "+
                                         std::to_string(r.ticks())+" ("+std::to_string(frame.count)+" sources).");
            // One output block spans 10 ms. Carry the fractional tick with
            // integer arithmetic to keep the waveform clock independent of FPS.
            while ((blocks+1)*audioBlockFrames*120<=std::uint64_t(r.ticks())*audioSampleRate) {
                const auto block=mixer.render(frame,levels);
                for (auto x:block) energy+=double(x)*x;
                ++blocks;
                if (frame.radio) ++spoken;
            }
        }
        const auto mixed=Clock::now();
        draw();
        if (v.phase==Phase::flag) glFinish();
        const auto shown=Clock::now();
        trace.push_back({r.ticks(),ms(simulated-previous),ms(mixed-simulated),ms(shown-mixed),ms(shown-previous)});
        previous=shown;
    }
    const double seconds=ms(previous-start)/1000.;
    const auto count=trace.size();
    if (!count || v.phase!=Phase::flag || !std::ranges::all_of(r.cars,[](const Car& c){return c.finished || c.retired;}))
        throw std::runtime_error("Not all starters were classified.");
    if (!muted && (!blocks || energy<=0 || !bank || !bank->clipCount())) throw std::runtime_error("Incomplete stereo output.");
    gl::check("Full-race profile");
    const auto classified=profile::classification(r);
    auto replay=std::make_unique<GameType>(renderer.route(),game.model);
    replay->view.automatic=true;replay->view.phase=Phase::running;
    const auto cpu=Clock::now();
    while (replay->view.phase==Phase::running && replay->race.ticks()<limit) replay->update(dt);
    const auto cpuSeconds=ms(Clock::now()-cpu)/1000.;
    if (r.ticks()!=replay->race.ticks() || r.decisions()!=replay->race.decisions() ||
        r.live()->contacts!=replay->race.live()->contacts || r.live()->passes!=replay->race.live()->passes ||
        classified!=profile::classification(replay->race))
        throw std::runtime_error("Headless and rendered classifications differ.");
    auto times=[&](double profile::Sample::* metric){
        std::vector<double> values;
        for (const auto& sample:trace) values.push_back(sample.*metric);
        return profile::distribution(std::move(values));
    };
    auto slow=std::ranges::count_if(trace,[](const auto& sample){return sample.frame>1000./60;});
    const auto finished=std::ranges::count_if(r.cars,[](const auto& c){return c.finished;});
    const auto report=Json::object({
        {"scene","Adelaide DF-89 3 laps, 26 cars, cockpit, both mirrors, HUD, live rules"},
        {"renderer",reinterpret_cast<const char*>(glGetString(GL_RENDERER))},
        {"opengl",reinterpret_cast<const char*>(glGetString(GL_VERSION))},
        {"width",w},{"height",h},{"msaa",samples},{"anisotropy",filter},{"quality","Standard"},
        {"swap_interval",window.swapInterval},{"target_hz",60},{"simulation_hz",120},{"decision_hz",30},
        {"ticks",r.ticks()},{"decisions",r.decisions()},{"simulation_s",r.elapsed},
        {"headless_s",cpuSeconds},{"headless_realtime",r.elapsed/cpuSeconds},
        {"headless_ticks_per_s",r.ticks()/cpuSeconds},{"headless_match",true},
        {"mix",muted?"muted":"48 kHz stereo, offline device, synchronous in frame cost"},
        {"pcm_blocks",blocks},{"radio_blocks",spoken},{"radio_clips",bank?bank->clipCount():0},
        {"pcm_rms",blocks?std::sqrt(energy/(blocks*audioBlockFrames*2))/32768.:0.},
        {"frames",count},{"wall_s",seconds},{"fps",count/seconds},
        {"frames_over_16_67_ms",slow},{"percent_within_budget",100.*(count-slow)/count},
        {"frame_ms",times(&profile::Sample::frame)},{"simulation_ms",times(&profile::Sample::simulation)},
        {"audio_ms",times(&profile::Sample::audio)},{"draw_and_present_ms",times(&profile::Sample::graphics)},
        {"finished",finished},{"retired",r.cars.size()-finished},{"passes",r.live()->passes},
        {"contacts",r.live()->contacts},{"cars",classified}});
    std::ofstream csv(output/"race-frames.csv");
    csv<<"tick,simulation_ms,audio_ms,draw_present_ms,frame_ms\n";
    for (const auto& row:trace) csv<<row.tick<<','<<row.simulation<<','<<row.audio<<','<<row.graphics<<','<<row.frame<<'\n';
    std::ofstream json(output/"race-profile.json"),summary(output/"benchmark.txt");
    json<<report.dump(2)<<'\n';
    summary<<glGetString(GL_RENDERER)<<" / "<<w<<'x'<<h<<" MSAA "<<samples<<" swap interval "<<window.swapInterval<<'\n'
           <<report["scene"].as_string()<<'\n'<<report["mix"].as_string()<<'\n'
           <<"frames="<<count<<" fps="<<count/seconds<<" seconds="<<seconds<<" over_budget="<<slow<<'\n'
           <<"frame_ms="<<report["frame_ms"].dump()<<'\n'<<"finishers="<<finished<<" passes="<<r.live()->passes
           <<" contacts="<<r.live()->contacts<<" ticks="<<r.ticks()<<" decisions="<<r.decisions()<<'\n'
           <<"headless="<<cpuSeconds<<" s, "<<r.elapsed/cpuSeconds<<"x realtime, exact classification match\n";
    csv.close();json.close();summary.close();
    if (!csv || !json || !summary) throw std::runtime_error("Could not write the race profile.");
}
} // namespace df::desktop
