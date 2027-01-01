#pragma once
namespace df::legacy {struct Anchor;}

#include "career.hpp"
#include "strategy.hpp"

namespace df::office {

struct StrategyAdvice {
    std::string call,reason,button;
    int lap=0,planned=0,early=0,latest=0,rejoin=0,confidence=0;
    double fuel=0,life=0,loss=0,queue=0,gap=0,gain=0;
    std::optional<TyreCompound> compound;
    bool actionable=false,insert=false;
    std::optional<PitStop> stop;
};

struct StrategyReview {
    double elapsed,water;
    std::size_t car;
    int lap;
    StrategyAdvice advice;
};

// A read samples the physical race and never reserves a tyre set or advances
// a random stream. Review applies orders for delegated cars once per approach.
class StrategistSession {
    friend struct df::legacy::Anchor;
public:
    using SaveFuel=std::function<void(std::size_t)>;
    explicit StrategistSession(const career::SessionSpec& session);
    bool enabled() const { return enabled_; }
    const auto& history() const {return history_;}
    const Json& staff(std::size_t car) const { return people_.at(car/2); }
    std::optional<StrategyAdvice> advice(const Race&,const PitLane&,const Allocation&,std::size_t car) const;
    bool accept(Race&,PitLane&,const Allocation&,std::size_t car,const SaveFuel& saveFuel);
    void review(Race&,PitLane&,const Allocation&,const SaveFuel& saveFuel);
private:
    bool enabled_=false;
    int level_=0;
    std::array<Json,3> people_;
    std::array<std::string,6> names_;
    std::array<int,6> acted_{};
    std::array<std::string,2> calls_;
    std::vector<StrategyReview> history_;
    void commit(Race&,PitLane&,const Allocation&,std::size_t,const StrategyAdvice&,const SaveFuel&);
};

} // namespace df::office
