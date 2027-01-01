#pragma once
#include "five_race.hpp"
#include <filesystem>
#include <string>
#include <vector>

namespace df::film {
namespace fs=std::filesystem;
using Path=fs::path;
using research::Simulation;
constexpr int width=2560,height=1440,fps=60,samplesPerPicture=800;
enum class Mode { verify, proof, preview, movie };
struct Options {
    Path assets,generation,out,ffmpeg,ffprobe;
    Path video,audio,images,logs,text;
    Mode mode=Mode::verify;
    bool resimulate=false;
};
struct Shot {
    int start=0,end=0,number=0;
    std::string mode;
};
struct Source {
    research::Checkpoint grid;
    research::Case schedule;
    Json saved;
    std::string arm, simulator;
};
struct Timeline {
    Source source;
    Json timing;
    std::vector<Shot> shots;
    bool exact=false;
    research::Physics physics=research::currentPhysics;
    int frames() const {return shots.back().end;}
};
void require(bool condition,std::string_view message);
Source readSelection(const Path& folder);
std::vector<Shot> plan(const Json& timing,bool preview);
Json shotList(const std::vector<Shot>& shots);
Json score(Simulation&,const Timeline&,const DriverModel&);
Timeline replay(const Options&,const DriverModel&);
void render(const Options&,const Timeline&,const DriverModel&);
void sound(const Options&,const Timeline&,const DriverModel&);
class Encoder {
public:
    Encoder(const Options&,int frames);
    ~Encoder();
    Encoder(const Encoder&)=delete;
    Encoder& operator=(const Encoder&)=delete;
    void send(const std::vector<unsigned char>& bgra);
    void finish(const Timeline&);
private:
    struct Impl;
    std::unique_ptr<Impl> data;
};
} // namespace df::film
