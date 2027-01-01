#pragma once

#include "race.hpp"
#include <filesystem>
#include <memory>
#include <string>

namespace df {
class Weekend;
struct Team;
namespace adelaide {struct WallView; class Press;}
enum class Lens { chase, cockpit, aerial, rear, broadcast, overhead, trackside, helicopter, inspection, nose, onboard, portrait,
                  control, incident, freeCamera };
enum class Phase { grid, lights, running, paused, flag };

struct FreeCamera {
    double x=0,y=0,z=0,yaw=0,pitch=0;
};

struct View {
    Phase phase = Phase::grid;
    Lens lens = Lens::chase;
    int focus = 0, laps = 3, lights = 0;
    bool automatic = false, hud = true, muted = false, stats = false;
    double fps = 0;
    float zoom=1,orbit=0,elevation=.34f;
    int left=0,bottom=0;
    bool wide=false;
    bool helmet=false;
    int pedals=0;
    double gridTime=-1;
    bool startDelay=false;
    bool gridClean=false;
    FreeCamera freeCamera;
};

// A draw never owns the race. Only telemetry and the race clock cross
// this boundary, including for the second camera in the mirrors.
struct Frame {
    const std::vector<Car>& cars;
    double elapsed;
    const Race* simulation=nullptr;
    const Weekend* meeting=nullptr;
    const std::array<std::string,3>* sponsors=nullptr;
    const research::Exhibition* researchRace=nullptr;
    const adelaide::WallView* wall=nullptr;
};

// One renderer per GL context. All GL names live for the context lifetime.
// Switching sessions never unloads the circuit or re-uploads the field.
class Renderer {
public:
    explicit Renderer(const std::filesystem::path& pack);
    ~Renderer();
    const std::vector<Node>& route() const;
    const std::vector<Node>& photoRoute() const;
    const Team& entry(int number) const;
    std::string_view cameraTitle() const;
    std::array<float,4> microphone() const;
    adelaide::Press& press();
    // Apply the broadcast aircraft only to the next draw, including its mirrors.
    void prepareAircraft(double raceClock,bool alongside);
    std::optional<std::array<float,3>> aircraftPosition(const Race& race) const;
    void draw(Frame race, const View& view, int width, int height);
    void graphicsSettings(int quality,int crew);
    std::array<int,4> rasterSettings() const;
    // Normalised display coordinates and signed clip W from the most recent main lens.
    std::array<float,3> project(int car,float lift=0) const;
    std::array<float,3> projectWorld(float x,float y,float z) const;
    unsigned rearImage() const;
    unsigned adelaideGroundImage() const;

private:
    struct Data;
    std::unique_ptr<Data> data;
};
} // namespace df
