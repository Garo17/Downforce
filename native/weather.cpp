#include "weather.hpp"
#include "packed.hpp"
#include "random_stream.hpp"
#include "research_rng.hpp"

#include <algorithm>
#include <cmath>
#include <iomanip>
#include <numbers>
#include <numeric>
#include <sstream>

namespace df {
namespace {
constexpr double pi=std::numbers::pi;
double unit(double x) { return std::clamp(x,0.,1.); }
double smooth(double x) { return x*x*(3-2*x); }
void check(bool valid)
{
    if (!valid) throw std::invalid_argument("Invalid weather, surface or daylight state.");
}

template<class F> void wheelPaths(const Car& car,F fn)
{
    const auto c=std::cos(car.heading),s=std::sin(car.heading);
    for (int k=0;k<4;++k) fn(k,car.x+c*wheelLongitudinal[k]-s*wheelLateral[k],
                               car.y+s*wheelLongitudinal[k]+c*wheelLateral[k]);
}

double billow(double x,double y)
{
    const auto& noise=Environment::noise();
    const int ix=int(std::floor(x)),iy=int(std::floor(y));
    const double u=smooth(x-ix),v=smooth(y-iy);
    auto at=[&](int i,int j) { return noise[((iy+j)&255)*256+((ix+i)&255)]; };
    return ((1-v)*((1-u)*at(0,0)+u*at(1,0))+v*((1-u)*at(0,1)+u*at(1,1)))/255;
}

double cloud(double x,double y)
{
    const auto rotate=[&] {
        const double a=1.72*x-1.26*y;
        y=1.26*x+1.72*y;
        x=a;
    };
    double cover=.54*billow(x,y);
    rotate(); cover+=.29*billow(x+13,y+13);
    rotate(); cover+=.17*billow(x-9,y-9);
    return smooth(unit((cover-.43)/.23));
}

int ceiling(int n,int d) { return (n+d-1)/d; }
int scaledIndex(double x,double y,double scale,int width,int height)
{
    if (!(x>=0 && y>=0 && x*scale<width && y*scale<height)) return -1;
    return int(y*scale)*width+int(x*scale);
}
} // namespace

Forecast::Forecast(Sky preset,unsigned seed,int lapCount,double seconds)
    : mode(preset),laps(lapCount),lapSeconds(std::max(5.,seconds))
{
    check(unsigned(mode)<weatherNames.size() && laps>=1 && laps<=100000 && std::isfinite(seconds)
          && lapSeconds<=86400);
    const double duration=lapSeconds*laps;
    RandomStream rng(seed^0xdf1967u);
    bearing=rng.uniform(0,2*pi);
    span=std::min(43.,duration*.128);
    rate=std::max(1.,250/duration);
    wetStart=mode==Sky::rain;
    if (mode==Sky::showers) bands.push_back({.15,.58,.96});
    else if (mode==Sky::rain) bands.push_back({-1,{},.78});
    else if (mode==Sky::random) {
        const auto style=rng.below(6);
        if (style==1 || style==2) {
            const auto start=rng.uniform(.1,.42);
            bands.push_back({start,start+rng.uniform(.22,.47),rng.uniform(.6,1)});
        } else if (style==3) bands={{.08,.32,.75},{.62,{},1.}};
        else if (style==4) bands.push_back({-1,rng.uniform(.25,.69),.9});
        else if (style==5) bands.push_back({rng.uniform(.33,.7),{},rng.uniform(.65,1)});
        wetStart=style==4;
    }
    auto knot=[&](double t,double y) { times.push_back(t); levels.push_back(y); };
    knot(-2*duration,0);
    const double half=std::min(24.,duration*.057)*.5;
    for (const auto& [start,end,strength]:bands) {
        double t=start*duration;
        knot(t-half,0); knot(t+half,strength);
        if (start>0) events.push_back({t,true});
        if (end) {
            t=*end*duration;
            knot(t-half,strength); knot(t+half,0);
            events.push_back({t,false});
        }
    }
}

double Forecast::intensity(double seconds) const
{
    if (seconds<times.front()) return 0;
    if (seconds>=times.back()) return levels.back();
    const auto i=std::upper_bound(times.begin(),times.end(),seconds)-times.begin();
    return levels[i-1]+(levels[i]-levels[i-1])*(seconds-times[i-1])/(times[i]-times[i-1]);
}

std::string Forecast::outlook(std::optional<double> elapsed) const
{
    std::ostringstream out;
    if (elapsed) {
        for (const auto& e:events) if (e.time>*elapsed) {
            int seconds=int(std::ceil(e.time-*elapsed));
            out<<(e.raining ? "Rain" : "Easing")<<" in ~"<<seconds/60<<':'<<std::setfill('0')<<std::setw(2)<<seconds%60;
            return out.str();
        }
        return levels.back()>0 ? "Rain continuing" : bands.empty() ? "Staying dry" : "Clearing";
    }
    if (bands.empty()) return "Dry throughout";
    if (events.empty()) return "Wet start  /  steady rain";
    bool first=!wetStart;
    if (wetStart) out<<"Wet start";
    for (const auto& e:events) {
        if (!first) out<<"  /  ";
        first=false;
        out<<(e.raining ? "Rain" : "Easing")<<" ~L"<<std::min(laps,1+int(e.time/lapSeconds));
    }
    return out.str();
}

double Forecast::expectedWater(double seconds) const
{
    double level=0;
    for (const auto& [start,end,peak]:bands) {
        const double age=(seconds-start*lapSeconds*laps)*rate;
        if (age<0) continue;
        const double since=end ? std::max(0.,(seconds-*end*lapSeconds*laps)*rate) : 0.;
        level=std::max(level,peak*(1-std::exp(-.053*(age-since)))*std::exp(-.023*since));
    }
    return level;
}

const std::array<std::uint8_t,65536>& Environment::noise()
{
    static const auto field=[] {
        research::EvolutionStream random(1967);
        std::array<std::uint8_t,65536> bytes{};
        for (std::size_t i=0;i<bytes.size();i+=8) {
            auto raw=random.next64();
            for (unsigned j=0;j<8;++j) bytes[i+j]=std::uint8_t(raw>>(j*8));
        }
        return bytes;
    }();
    return field;
}

double SurfacePatch::grip(double water,double pickup) const
{
    return 1+rubber*(.048-.13*std::min(1.,water*2.5))-.105*marbles-.065*pickup;
}

Environment::Environment(std::shared_ptr<const Circuit> circuit,Forecast forecast,int startHour)
    : circuit_(std::move(circuit)),sky_(std::move(forecast)),startHour_(startHour)
{
    check(circuit_ && circuit_->cells.size()==std::size_t(circuit_->rows)*circuit_->columns
        && !circuit_->route.empty() && (startHour==9 || startHour==13 || startHour==15 || startHour==17));
    wet=sky_.wetStart;
    wind={std::cos(sky_.bearing),std::sin(sky_.bearing)};
    solarRate_=std::min(8.,3600/(sky_.lapSeconds*sky_.laps));
    unsigned bias=0;
    for (char32_t c:circuit_->path.stem().u32string()) bias+=unsigned(c);
    bias_=int(bias%9)-4;
    prepare();
    update(0);
    updateClimate(0,true);
}

int Environment::climateIndex(double x,double y) const { return scaledIndex(x,y,scale_,nx_,ny_); }
int Environment::surfaceIndex(double x,double y) const { return scaledIndex(x,y,surfaceScale_,width_,height_); }
double Environment::lag(double x,double y) const { return (x*wind[0]+y*wind[1]-mid_)*sweep_; }

double Environment::terrainHeight(double x,double y) const
{
    const auto it=circuit_->layers.find("height");
    if (it==circuit_->layers.end()) return 0;
    return it->second[std::clamp(int(y*2),0,circuit_->rows-1)*circuit_->columns+
                        std::clamp(int(x*2),0,circuit_->columns-1)];
}

void Environment::prepare()
{
    const int rows=circuit_->rows,cols=circuit_->columns;
    const int stride=std::max(3,ceiling(std::max(rows,cols),800));
    const int finer=std::max(2,ceiling(std::max(rows,cols),1024));
    nx_=ceiling(cols,stride); ny_=ceiling(rows,stride);
    width_=ceiling(cols,finer); height_=ceiling(rows,finer);
    scale_=2./stride; surfaceScale_=2./finer;
    depth_.resize(nx_*ny_); temperatures_.resize(depth_.size()); light_.resize(depth_.size());
    std::vector<bool> mask(depth_.size());
    road_.resize(width_*height_);
    patches_.resize(road_.size());
    auto sample=[&](int step,int width,std::vector<bool>& field) {
        for (int j=step/2;j<rows;j+=step) for (int i=step/2;i<cols;i+=step)
            field[(j/step)*width+(i/step)]=circuit_->cells[j*cols+i]==std::uint8_t(DrivingSurface::road);
    };
    sample(stride,nx_,mask); sample(finer,width_,road_);
    for (const auto& p:circuit_->route) {
        const int i=climateIndex(p.x,p.y);
        check(i>=0);
        mask[i]=true;
        indices_.push_back(i);
    }
    line_.resize(indices_.size());
    for (int axis=0;axis<2;++axis) {
        const auto previous=mask;
        for (int y=0;y<ny_;++y) for (int x=0;x<nx_;++x) {
            const int i=y*nx_+x;
            const int a=axis==0 ? ((y+ny_-1)%ny_)*nx_+x : y*nx_+(x+nx_-1)%nx_;
            const int b=axis==0 ? ((y+1)%ny_)*nx_+x : y*nx_+(x+1)%nx_;
            mask[i]=previous[i] || previous[a] || previous[b];
        }
    }
    double lo=std::numeric_limits<double>::infinity(),hi=-lo;
    const auto drain=circuit_->layers.find("drainage");
    for (int y=0;y<ny_;++y) for (int x=0;x<nx_;++x) {
        const int i=y*nx_+x;
        if (!mask[i]) continue;
        const double u=(x+.5)/scale_,v=(y+.5)/scale_,dist=u*wind[0]+v*wind[1];
        lo=std::min(lo,dist); hi=std::max(hi,dist);
        const double d=drain!=circuit_->layers.end()
             ? drain->second[std::min(rows-1,y*stride+stride/2)*cols+std::min(cols-1,x*stride+stride/2)]
             : .5+.15*std::sin(u*.076+v*.045)+.10*std::cos(v*.091-u*.035);
        climate_.push_back({i,u,v,terrainHeight(u,v),dist,float(.002+.020*d)});
        if (wet) depth_[i]=float(unit(.92-.34*d));
    }
    mid_=(hi+lo)*.5;
    sweep_=sky_.span/std::max(1.,hi-lo);
    for (auto& c:climate_) c.lag=(c.lag-mid_)*sweep_;
    if (enabled()) {
        for (int y=0;y<height_;++y) for (int x=0;x<width_;++x)
            if (road_[y*width_+x])
                wash_.emplace_back(y*width_+x,lag((x+.5)/surfaceScale_,(y+.5)/surfaceScale_));
    }
}

void Environment::shade()
{
    const double sx=sun[0],sy=sun[1];
    const int nx=circuit_->columns,ny=circuit_->rows;
    const bool relief=circuit_->layers.contains("height");
    for (auto& c:climate_) {
        float light=1;
        for (double h:{.45,.95,1.45}) {
            const int x=std::clamp(int((c.x+sx*h)*2),0,nx-1),y=std::clamp(int((c.y+sy*h)*2),0,ny-1);
            if (circuit_->cells[y*nx+x]==std::uint8_t(DrivingSurface::barrier)) light=.12f;
        }
        if (relief) {
            const auto dx=terrainHeight(c.x+1,c.y)-terrainHeight(c.x-1,c.y);
            const auto dy=terrainHeight(c.x,c.y+1)-terrainHeight(c.x,c.y-1);
            light*=float(std::clamp(1-(dx*sx+dy*sy)*.5,.15,1.25));
            for (double h:{2.,5.,10.,20.,40.})
                if (terrainHeight(c.x+sx*h,c.y+sy*h)>c.z+h) light=.08f;
        }
        c.shade=light;
    }
}

void Environment::sky(double seconds)
{
    clock_=seconds;
    hour=std::min(18.5,startHour_+seconds*solarRate_/3600);
    const int bearing=int(hour*30+1e-8);
    if (bearing!=bearing_) {
        const double angle=pi/12*(bearing/30.-13);
        sun={std::clamp(std::tan(angle),-1.8,1.8),-.55/std::max(.43,std::cos(angle)),1.};
        brightness=.35+.65*std::cos(angle);
        bearing_=bearing;
        shade();
    }
    const double norm=std::sqrt(1+sun[0]*sun[0]+sun[1]*sun[1]),up=1/norm;
    const double scale=.5*(up+std::sqrt(up*up+.054))*norm;
    double clouds=0,rainfall=0;
    for (const auto& c:climate_) {
        const double height=std::max(180.,520-c.z)/scale;
        const double x=(c.x-11*wind[0]*seconds+sun[0]*height)/395.;
        const double y=(c.y-11*wind[1]*seconds+sun[1]*height)/395.;
        const double cover=cloud(x,y);
        const auto drops=sky_.intensity(seconds-c.lag);
        clouds+=cover; rainfall+=drops;
        light_[c.index]=float(unit(brightness*c.shade*(1-.80*cover)*(1-.94*drops)));
    }
    const double size=double(climate_.size());
    ambient=19+bias_+6*std::cos(pi*(hour-14.5)/10)-4.6*rainfall/size-1.4*clouds/size;
}

void Environment::publish()
{
    double sum=0;
    for (auto i:indices_) sum+=temperatures_[i];
    road=float(sum/indices_.size());
    if (enabled()) for (auto& c:climate_)
        c.evaporation=std::clamp(.84f+.014f*(temperatures_[c.index]-24)+.34f*light_[c.index],.57f,1.55f);
}

void Environment::updateClimate(double seconds,bool initial)
{
    check(std::isfinite(seconds) && seconds>=0);
    const double dt=seconds-clock_;
    if (!initial && dt<=0) return;
    sky(seconds);
    for (const auto& c:climate_) {
        const auto film=depth_[c.index];
        const float target=float(ambient)+(2+21*light_[c.index])*(1-.96f*film)-3*film;
        float& heat=temperatures_[c.index];
        if (initial) heat=target;
        else heat+=(target-heat)*(1-std::exp(float(-dt)*(.024f+.070f*film)));
    }
    publish();
}

void Environment::update(double seconds)
{
    check(std::isfinite(seconds) && seconds>=elapsed);
    const auto interval=seconds-elapsed;
    elapsed=seconds;
    if (!enabled()) return;
    const auto dt=float(interval*sky_.rate);
    double mean=0;
    for (const auto& c:climate_) {
        const float r=float(sky_.intensity(seconds-c.lag));
        mean+=r;
        float& film=depth_[c.index];
        film=std::clamp(film+dt*(.045f*r*(1-.68f*film)-c.drain*film-.0036f*c.evaporation*(1-r)),0.f,1.f);
    }
    rain=float(mean/climate_.size());
    double total=0;
    std::size_t i=0;
    for (unsigned s=0;s<3;++s) {
        const auto count=indices_.size()/3+(s<indices_.size()%3);
        double sum=0;
        for (std::size_t j=0;j<count;++j,++i) {
            line_[i]=depth_[indices_[i]];
            sum+=line_[i];
        }
        sector[s]=float(sum/count);
        total+=sum;
    }
    water=float(total/indices_.size());
    peak=std::max(peak,water);
    wet=water>=(wet ? .22 : .32);
    wash(interval);
}

double Environment::rainAt(double x,double y) const
{
    return enabled() ? sky_.intensity(elapsed-lag(x,y)) : 0.;
}

double Environment::waterAt(double x,double y) const
{
    const auto i=climateIndex(x,y);
    return i<0 ? 0. : depth_[i];
}

double Environment::temperatureAt(double x,double y) const
{
    const auto i=climateIndex(x,y);
    return i>=0 && temperatures_[i] ? temperatures_[i] : ambient;
}

std::array<double,4> Environment::wheelTemperatures(const Car& car) const
{
    std::array<double,4> temperatures{};
    wheelPaths(car,[&](int k,double x,double y){temperatures[k]=temperatureAt(x,y);});
    return temperatures;
}

double Environment::lightAt(double x,double y) const
{
    const auto i=climateIndex(x,y);
    return i<0 ? 0. : light_[i];
}

SurfacePatch Environment::surfaceAt(double x,double y) const
{
    const auto i=surfaceIndex(x,y);
    return i<0 ? SurfacePatch{} : patches_[i];
}

SurfacePatch Environment::lineSurfaceAt(std::size_t station) const
{
    const auto& route=circuit_->route;
    const auto centre=route.at(station);
    const auto tangent=route[(station+1)%route.size()]-route[(station+route.size()-1)%route.size()];
    const auto side=tangent.right()*(1/std::max(.001,tangent.length()));
    SurfacePatch reading;
    for (int lane=-5;lane<=5;++lane) {
        const auto p=centre+side*lane;
        const auto patch=surfaceAt(p.x,p.y);
        if (std::abs(lane)<=3) reading.rubber=std::max(reading.rubber,patch.rubber);
        reading.marbles=std::max(reading.marbles,patch.marbles);
    }
    return reading;
}

double Environment::gripAt(double x,double y,double pickup) const
{
    return surfaceAt(x,y).grip(waterAt(x,y),pickup);
}

void Environment::sample(WheelRoad& point,double x,double y,double pickup) const
{
    const auto patch=surfaceAt(x,y);
    point.water=waterAt(x,y); point.rain=rainAt(x,y);
    point.roadTemperature=temperatureAt(x,y);
    point.rubber=patch.rubber; point.marbles=patch.marbles; point.pickup=pickup;
}

void Environment::displace(const Car& car,double forward)
{
    if (!enabled() || car.x<0 || car.y<0) return;
    const double removal=std::min(.15,.058*std::abs(forward)*scale_/120)*.25;
    wheelPaths(car,[&](int,double x,double y) {
        const int i=climateIndex(x,y);
        if (i>=0) depth_[i]=float(depth_[i]*(1-removal));
    });
}

void Environment::wash(double seconds)
{
    if (!enabled() || !rain || seconds<=0) return;
    const double dt=seconds*sky_.rate;
    for (auto [i,delay]:wash_) {
        auto& p=patches_[i];
        if (!p.rubber && !p.marbles && !p.marks) continue;
        const float exposure=float(sky_.intensity(elapsed-delay)*dt);
        p.rubber*=std::exp(-exposure*.012f);
        p.marbles*=std::exp(-exposure*.038f);
        p.marks*=std::exp(-exposure*.007f);
    }
}

void Environment::stamp(double x,double y,double rubber,double marbles,double marks)
{
    const double u=x*surfaceScale_-.5,v=y*surfaceScale_-.5;
    const int col=int(std::floor(u)),row=int(std::floor(v));
    const double a=u-col,b=v-row;
    for (int i=0;i<2;++i) for (int j=0;j<2;++j) {
        if (col+j<0 || col+j>=width_ || row+i<0 || row+i>=height_) continue;
        const auto k=(row+i)*width_+col+j;
        if (!road_[k]) continue;
        auto& p=patches_[k];
        const double factor=(i ? b : 1-b)*(j ? a : 1-a);
        const auto coat=[&](float& target,double amount) { target=float(target+factor*amount*(1.-target)); };
        if (marbles) coat(p.marbles,marbles);
        else {
            coat(p.rubber,rubber);
            if (marks) coat(p.marks,marks);
        }
    }
}

void Environment::pass(const Car& car,double speed,TyreCompound compound,const WheelForces& contacts,
                       std::array<double,4>& pickup,double dt)
{
    const double distance=std::min(3.,speed*dt);
    if (distance<.01) return;
    const double rate=distance*surfaceScale_*std::array{.75,1.,1.26,.60}[int(compound)];
    const auto c=std::cos(car.heading),s=std::sin(car.heading);
    wheelPaths(car,[&](int k,double x,double y) {
        if (circuit_->surfaceAt(x,y,car.z)!=DrivingSurface::road) return;
        const auto i=surfaceIndex(x,y);
        if (i<0) return;
        auto& loose=patches_[i].marbles;
        auto& tread=pickup[k];
        tread+=distance*(.083*loose*(1-tread)-.018*tread);
        if (loose) loose=float(loose*(1-.21*distance*surfaceScale_));
        const double amount=rate*std::max(0.,1-3*waterAt(x,y));
        if (!amount) return;
        const auto& patch=contacts.contacts[k];
        const double work=std::min(1.5,std::abs(patch.lateralDemand)+.55*std::abs(patch.longitudinalDemand));
        const double mark=std::min(.8,amount*contacts.brake*std::max(0.,-patch.longitudinalDemand-.32)*.75);
        stamp(x,y,amount*(.012+.013*work),0,mark);
        const double scatter=(k%2 ? 1 : -1)*(k<2 ? 2.25 : 3.30);
        stamp(x-s*scatter,y+c*scatter,0,amount*(.005+.022*work),0);
    });
}

double Environment::lineRubber() const
{
    double total=0;
    const auto& route=circuit_->route;
    for (std::size_t i=0;i<route.size();++i) {
        const auto tangent=route[(i+1)%route.size()]-route[(i+route.size()-1)%route.size()];
        const auto side=tangent.right()*(1/std::max(.001,tangent.length()));
        float best=0;
        for (int j=-3;j<=3;++j) {
            const auto p=route[i]+side*j;
            best=std::max(best,surfaceAt(p.x,p.y).rubber);
        }
        total+=best;
    }
    return total/route.size();
}

std::vector<std::uint8_t> Environment::pixels() const
{
    std::vector<std::uint8_t> result;
    result.reserve(patches_.size()*3);
    bool any=false;
    for (const auto& p:patches_) {
        for (float x:{p.rubber,p.marbles,p.marks}) {
            any|=x!=0;
            result.push_back(std::uint8_t(x*255+.5f));
        }
    }
    if (!any) result.clear();
    return result;
}

Json Environment::saveSurface() const
{
    std::vector<float> values;
    values.reserve(patches_.size()*3);
    for (auto& patch:patches_) {
        values.push_back(patch.rubber);
        values.push_back(patch.marbles);
        values.push_back(patch.marks);
    }
    return Json::Object{{"size",Json::array({width_,height_})},{"layers",packed::encode(values)}};
}

void Environment::loadSurface(const Json& data)
{
    check(data.is_object() && data.size()==2 && data["size"]==Json::array({width_,height_}));
    auto values=packed::decode(data["layers"].as_string(),patches_.size()*3);
    for (std::size_t i=0;i<patches_.size();++i) patches_[i]={values[3*i],values[3*i+1],values[3*i+2]};
}

Json Environment::save() const
{
    std::vector<float> heat;
    heat.reserve(climate_.size());
    for (const auto& cell:climate_) heat.push_back(temperatures_[cell.index]/64);
    const auto conditions=Json::object({{"elapsed",elapsed},{"rain",rain},{"water",water},{"peak",peak},
                         {"sectors",Json::array({sector[0],sector[1],sector[2]})},{"wet",wet}});
    const auto climate=Json::object({{"start",startHour_},{"elapsed",clock_},{"heat",packed::encode(heat)}});
    Json::Object data{{"climate",climate},{"weather",conditions},{"surface",saveSurface()}};
    if (enabled()) {
        data["water"]=packed::encode(depth_);
        data["line"]=packed::encode(line_);
    }
    return data;
}

Environment Environment::load(std::shared_ptr<const Circuit> circuit,Forecast forecast,const Json& data,
                              int fallbackHour)
{
    const auto* climate=data.find("climate");
    Environment state(circuit,std::move(forecast),climate ? climate->at("start").get<int>() : fallbackHour);
    if (auto surface=data.find("surface")) state.loadSurface(*surface);
    const auto& conditions=data["weather"];
    auto level=[](const Json& j) {
        const auto x=j.as_number();
        check(x>=0 && x<=1);
        return x;
    };
    state.elapsed=conditions["elapsed"].as_number();
    check(state.elapsed>=0 && state.elapsed<=86400);
    state.wet=conditions["wet"].as_bool();
    state.rain=level(conditions["rain"]);
    state.water=level(conditions["water"]);
    state.peak=level(conditions["peak"]);
    check(state.water<=state.peak && conditions["sectors"].as_array().size()==3);
    for (unsigned i=0;i<3;++i) state.sector[i]=level(conditions["sectors"].at(i));
    if (state.enabled()) {
        state.depth_=packed::decode(data["water"].as_string(),state.depth_.size());
        state.line_=packed::decode(data["line"].as_string(),state.line_.size());
    } else check(!state.wet && !state.rain && !state.water && !state.peak);
    if (climate) {
        const double time=climate->at("elapsed").as_number();
        check(time>=0 && time<=86400 && climate->as_object().size()==3);
        state.sky(time);
        const auto heat=packed::decode(climate->at("heat").as_string(),state.climate_.size());
        for (std::size_t i=0;i<heat.size();++i) {
            const float temperature=heat[i]*64;
            check(temperature>=1 && temperature<=60);
            state.temperatures_[state.climate_[i].index]=temperature;
        }
        state.publish();
    } else state.updateClimate(state.elapsed,true);
    return state;
}

} // namespace df
