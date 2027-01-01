#pragma once

#include "track_probe.hpp"

namespace df {

enum class Sky { dry,showers,rain,random };
inline constexpr std::array<std::string_view,4> weatherNames{"dry","showers","rain","random"};

struct WeatherSettings {
    Sky sky=Sky::dry;
    int hour=15;
    double lapSeconds=0;
    int laps=0;
    std::optional<Json> surface;
};

struct Forecast {
    struct Band { double start; std::optional<double> end; double strength; };
    struct Event { double time; bool raining; };
    Sky mode;
    int laps;
    double lapSeconds,bearing,span,rate;
    bool wetStart=false;
    std::vector<Band> bands;
    std::vector<Event> events;
    std::vector<double> times,levels;
    Forecast(Sky mode,unsigned seed,int laps,double lapSeconds);
    double intensity(double seconds) const;
    std::string outlook(std::optional<double> elapsed={}) const;
    double expectedWater(double seconds) const;
};

struct SurfacePatch {
    float rubber=0,marbles=0,marks=0;
    double grip(double water,double pickup=0) const;
};

class Environment {
public:
    Environment(std::shared_ptr<const Circuit> circuit,Forecast forecast,int startHour=15);
    const Forecast& forecast() const { return sky_; }
    int startHour() const { return startHour_; }
    double solarRate() const { return solarRate_; }
    bool enabled() const { return !sky_.bands.empty(); }
    bool wet=false;
    double elapsed=0,rain=0,water=0,peak=0,ambient=20,road=30,hour=15,brightness=1;
    std::array<double,3> sector{},sun{};
    std::array<double,2> wind{};
    std::size_t thermalCells() const { return climate_.size(); }
    double rainAt(double x,double y) const;
    double waterAt(double x,double y) const;
    double temperatureAt(double x,double y) const;
    std::array<double,4> wheelTemperatures(const Car& car) const;
    double lightAt(double x,double y) const;
    SurfacePatch surfaceAt(double x,double y) const;
    SurfacePatch lineSurfaceAt(std::size_t station) const;
    double gripAt(double x,double y,double pickup=0) const;
    void sample(WheelRoad& point,double x,double y,double pickup) const;
    void update(double seconds);
    void updateClimate(double seconds,bool initial=false);
    void displace(const Car& car,double forward);
    void pass(const Car& car,double speed,TyreCompound compound,const WheelForces& contacts,
              std::array<double,4>& pickup,double dt=4*tickSeconds);
    double lineRubber() const;
    std::vector<std::uint8_t> pixels() const;
    int surfaceColumns() const { return width_; }
    int surfaceRows() const { return height_; }
    double surfaceScale() const { return surfaceScale_; }
    std::span<const float> waterLine() const { return line_; }
    std::array<int,2> waterSize() const { return {nx_,ny_}; }
    std::span<const float> waterMap() const { return depth_; }
    std::span<const float> lightMap() const { return light_; }
    double scale() const { return scale_; }
    Json saveSurface() const;
    void loadSurface(const Json& data);
    Json save() const;
    static Environment load(std::shared_ptr<const Circuit> circuit,Forecast forecast,const Json& data,
                            int fallbackHour=15);
    static const std::array<std::uint8_t,65536>& noise();
private:
    struct ThermalCell {
        int index;
        double x,y,z,lag;
        float drain,shade=1,evaporation=1;
    };
    std::shared_ptr<const Circuit> circuit_;
    Forecast sky_;
    int startHour_=15,bearing_=-1,bias_=0;
    double clock_=0,solarRate_=1,mid_=0,sweep_=1,scale_=1,surfaceScale_=1;
    int nx_=0,ny_=0,width_=0,height_=0;
    std::vector<ThermalCell> climate_;
    std::vector<float> depth_,temperatures_,light_,line_;
    std::vector<int> indices_;
    std::vector<SurfacePatch> patches_;
    std::vector<bool> road_;
    std::vector<std::pair<int,double>> wash_;
    int surfaceIndex(double x,double y) const;
    int climateIndex(double x,double y) const;
    double terrainHeight(double x,double y) const;
    double lag(double x,double y) const;
    void prepare();
    void shade();
    void sky(double seconds);
    void publish();
    void wash(double seconds);
    void stamp(double x,double y,double rubber,double marbles,double marks);
};

} // namespace df
