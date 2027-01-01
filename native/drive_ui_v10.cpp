#include "drive_ui_internal.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace df::ui::driving {
HotLap::HotLap(const adelaide::CornerPlan& data,DriverModel model,const Course& route,
               std::optional<std::uint64_t> seed,Tune tune)
    :model_(std::move(model)),road_(route.nodes,route.physics.get()),tune_(tune),seed_(seed) {
    constexpr auto& turns=adelaide::cornerTurns;
    const double maxSpeed=tune_==Tune::v10?78.:86.;
    if (!model_ || !model_->controls) throw std::invalid_argument("Missing shared steering network for Adelaide.");
    if (!route.physics || !route.physics->circuit || !adelaide::originalAdelaide(*route.physics->circuit) ||
        int(road_.limits.size())<=turns.back()) throw std::invalid_argument("Adelaide needs the original clockwise route.");
    adelaide::validateCornerPlan(data);
    std::vector<std::pair<double,double>> knots;
    std::array<double,turns.size()> boundaries{},widths{};
    const auto n=int(route.nodes.size());
    for (std::size_t j=0;j<turns.size();++j) {
        const int next=j+1<turns.size()?turns[j+1]:turns[0]+n;
        boundaries[j]=(turns[j]+next)*.5;
        widths[j]=std::min(60.,.4*(next-turns[j]));
    }
    for (std::size_t j=0;j<turns.size();++j) {
        const auto row=std::span(data).subspan(5*j,5);
        knots.emplace_back(turns[j]-widths[(j+turns.size()-1)%turns.size()],row[2]);
        knots.emplace_back(turns[j],row[3]);
        knots.emplace_back(turns[j]+widths[j],row[4]);
    }
    knots.insert(knots.begin(),{knots.back().first-n,knots.back().second});
    knots.emplace_back(knots[1].first+n,knots[1].second);

    targets_.resize(n);offsets_.resize(n);
    std::vector<double> gradient(n);
    auto tangent=[&](int i) {
        const auto& p=road_.road.points[road_.wrap(i)];
        return std::atan2(p.dy,p.dx);
    };
    std::size_t lane=1;
    for (int i=0;i<n;++i) {
        const auto zone=std::size_t(std::ranges::lower_bound(boundaries,double(i))-boundaries.begin())%turns.size();
        const auto row=std::span(data).subspan(5*zone,5);
        const double curve=std::abs(std::remainder(tangent(i+7)-tangent(i-7),2*std::numbers::pi))/14;
        const auto& a=road_.road.points[i];
        const auto& b=road_.road.points[road_.wrap(i+1)];
        targets_[i]=row[0]/std::max(curve,row[0]/(maxSpeed*maxSpeed));
        gradient[i]=2*row[1]*std::hypot(b.x-a.x,b.y-a.y);
        while (knots[lane].first<i) ++lane;
        const auto [begin,offset]=knots[lane-1];
        const auto [end,following]=knots[lane];
        offsets_[i]=std::lerp(offset,following,(i-begin)/(end-begin));
    }
    for (int pass=0;pass<2;++pass)
        for (int i=n-1;i>=0;--i) targets_[i]=std::min(targets_[i],targets_[road_.wrap(i+1)]+gradient[i]);
    for (auto& speed:targets_) speed=std::sqrt(speed);
}

void HotLap::reset(const Car& car) {
    ticks_=0;index_=-1;lane_=vx_=vy_=yaw_=0;
    bumper_={-1,-1};side_=0;follow_=false;check_=0;
    sensors_={};actuators_={};command_={};control_={};
    position_={car.x,car.y};heading_=car.heading;
}

void HotLap::moved(const Car& car) {
    vx_=(car.x-position_.x)/tickSeconds;vy_=(car.y-position_.y)/tickSeconds;
    yaw_=std::remainder(car.heading-heading_,2*std::numbers::pi)/tickSeconds;
    position_={car.x,car.y};heading_=car.heading;
}

void HotLap::planDuel(const Car& car,const Car* other) {
    follow_=false;check_=0;
    if (!other || other->finished) {side_=0;return;}
    auto position=[&](const Car& c,int slot) {
        int& at=bumper_[slot];
        at=road_.road.nearest(c.x,c.y,at);
        const auto& p=road_.road.points[at];
        return at+p.dx*(c.x-p.x)+p.dy*(c.y-p.y);
    };
    const double n=double(road_.road.points.size()),a=position(car,0);
    const double gap=std::remainder(position(*other,1)-a,n);
    const double middle=std::fmod(n+a+.5*gap,n);
    if (side_) {
        if (std::abs(gap)>30 || (middle>2740 && std::abs(gap)>6)) side_=0;
    } else if (std::abs(gap)<25 && middle>=1850 && middle<2530) side_=gap>0?1:-1;
    if (gap>0 && gap<35 && !side_) {
        follow_=a<1100;
        const double margin=gap-8.4-.065*car.speed;
        check_=std::clamp((car.speed-other->speed-1.5*margin)*.16,0.,1.);
    }
}

Input HotLap::next(const Race& race,std::size_t seat,const HotLap* reference) {
    const auto& car=race.cars.at(seat);
    const auto& engine=race.vehicle(seat).engine;
    const bool attack=tune_==Tune::attack;
    control_.automatic=false;
    control_.shift=0;
    if (ticks_%4==0) {
        const double v=std::max(0.,car.speed);
        const int g=car.gear;
        if (g>=1 && g<engine.gearCount() && v>engine.gearSpeed(g)*(attack?.977:.96)) control_.shift=1;
        else if (g>1 && v<engine.gearSpeed(g-1)*(attack?.882:.82)) control_.shift=-1;
        if (reference) planDuel(car,&race.cars.at(1-seat));
        const auto& guide=follow_ && reference?*reference:*this;
        index_=road_.road.nearest(car.x,car.y,index_);
        const auto& a=road_.road.points[index_];
        const auto& b=road_.road.points[road_.wrap(index_+1)];
        const auto dx=b.x-a.x,dy=b.y-a.y;
        const double t=index_+(dx*(car.x-a.x)+dy*(car.y-a.y))/std::max(.01,dx*dx+dy*dy);
        const double look=t+std::max(11.,.7*v);
        const int j=road_.wrap(int(std::floor(look)));
        const double f=look-std::floor(look);
        const double line=guide.offsets_[j];
        const auto wanted=side_<0?std::min(-2.65,line):side_>0?std::max(1.85,line):line;
        lane_+=std::clamp(wanted-lane_,-.28,.28);
        const auto& c=road_.road.points[j];
        const auto& d=road_.road.points[road_.wrap(j+1)];
        const auto aim=std::atan2(std::lerp(c.y,d.y,f)+lane_*c.dx-car.y,std::lerp(c.x,d.x,f)-lane_*c.dy-car.x);
        const auto heading=v>5?std::atan2(vy_,vx_):car.heading;
        const auto error=std::remainder(aim-heading,2*std::numbers::pi);
        const int k=int(std::floor(t+6));
        auto base=std::lerp(road_.limits[road_.wrap(k)],road_.limits[road_.wrap(k+1)],t+6-k);
        if (std::abs(error)>.55 || !race.settings().track->circuit->racingSurfaceAt(car.x,car.y,car.z)) base=std::min(base,8.);
        drivers::Vision inputs{2*std::sin(std::clamp(error,-1.45,1.45)),std::clamp(v/25-1,-1.,1.2),
            std::clamp((base-v)/10,-1.,1.),double(std::min(g,3)-2),std::min(1.6,std::abs(yaw_*v/9.81)),0};
        if (seed_) sensors_.apply(ticks_,*seed_,drivers::Channel::wheel,inputs,{3});
        const auto raw=model_->controls->teacher.steer.evaluate(drivers::floats(inputs));
        const int sample=road_.wrap(index_+(attack?6:7));
        double target=guide.targets_[sample];
        if (side_==1 && sample>=2500 && sample<2710) target=std::min(target,targets_[sample+2]);
        const double diff=target-v;
        constexpr double throttle[][8]{{0,.62,.80,1,1,1,1,1},{0,.52,.75,.96,1,1,1,1},{0,.624,.90,1,1,1,1,1}};
        const double limit=throttle[int(tune_)][std::clamp(g,0,7)];
        const double cut=attack?.25:tune_==Tune::classic?.38:.45;
        std::array request{std::clamp(.13+(attack?.17:.15)*diff,0.,limit)*std::max(.32,1-cut*inputs[4]),
                           std::clamp(-(attack?.16:.125)*diff,0.,attack?1.:tune_==Tune::classic?.88:.65),double(raw[0])};
        if (seed_) actuators_.apply(ticks_,*seed_,drivers::Channel::controls,request);
        command_.gas=std::clamp(request[0],0.,1.);command_.brake=std::clamp(request[1],0.,1.);
        command_.steer=std::clamp(request[2],-1.,1.);
    }
    ++ticks_;
    control_.gas+=(attack?.20:.10)*(command_.gas-control_.gas);
    control_.brake+=(attack?.25:.14)*(command_.brake-control_.brake);
    control_.steer+=.09*(command_.steer-control_.steer);
    auto output=control_;
    output.gas*=std::max(0.,1.-check_*3);
    output.brake=std::max(output.brake,check_);
    return output;
}
}
