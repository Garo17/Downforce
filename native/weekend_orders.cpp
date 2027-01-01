#include "weekend.hpp"
#include <algorithm>
#include <cmath>

namespace df {
using drivers::Tactic;
career::Positions Weekend::timingPositions() const {
    if (!paperTiming()) return report_.order;
    auto order=report_.grid;
    const auto& r=*race_;
    std::stable_sort(order.begin(),order.end(),[&](int a,int b) {
        const auto laps=[&](int i){return r.lapTimer(i)->laps;};
        const auto key=[&](int i){return std::tuple(r.cars[i].retired,-int(laps(i)),
            r.lapStamp(i,laps(i)).value_or(std::numeric_limits<double>::infinity()));};
        return key(a)<key(b);
    });
    return order;
}
void Weekend::readBoards(const std::array<bool,2>& previouslyTimed) {
    auto& r=*race_;
    std::array<std::optional<double>,2> crossings;
    for (std::size_t i=0;i<crossings.size();++i) if (boardOrders_[i]) {
        if (r.cars[i].retired || r.cars[i].finished) boardOrders_[i].reset();
        else if (active(i) && !lane_.visits[i]) {
            if (choice_.forwardBoardCrossings) crossings[i]=r.forwardLine(i);
            else {
                // Older journals use their original active/lap-count trigger.
                const auto& timer=*r.lapTimer(i);
                if (timer.active && (!previouslyTimed[i] || timer.laps>completed_[i])) crossings[i]=r.elapsed;
            }
        }
    }
    std::array<std::size_t,2> order{0,1};
    if (crossings[0] && crossings[1] && *crossings[1]<*crossings[0]) std::swap(order[0],order[1]);
    for (auto i:order) if (crossings[i]) {
        const auto queued=*boardOrders_[i];
        boardOrders_[i].reset();
        auto change=queued.appliedTo(report_.orders[i]);
        if (applyOrder(i,change,queued.loan)) r.live()->event(r,i,LiveEvent::Kind::pit,"Pit board read");
        else if (choice_.forwardBoardCrossings || queued.fields!=BoardOrder::all) {
            // A refused team order must not discard the other instructions on the board.
            change.tactic=report_.orders[i].tactic;
            applyOrder(i,change,false);
            r.live()->event(r,i,LiveEvent::Kind::pit,"Pit board read");
        }
    }
}
void Weekend::orders() {
    const bool main=report_.run==Run::race;
    auto& r=*race_;
    auto& live=*r.live();
    auto& weather=*r.environment();
    for (int i=0;i<6;++i) if (active(i) && !r.visiting(i)) {
        auto& plan=report_.orders[i];auto& v=r.vehicle(i);auto& e=v.engine;
        auto& entry=spec_.grid[i];
        auto& wheels=v.wheels.state;auto& pilot=r.pack_->driver(i);
        auto& body=bodies_[i];auto& health=live.entries[i].health;
        auto& cooling=e.state.cooling;auto& oil=e.state.oil;
        bool critical=*std::ranges::max_element(e.state.life.wear)>=.65;
        if (main && lane_.automated(i)) {
            int pos=r.cars[i].position-1;
            double ahead=pos ? r.progress(r.order_[pos-1])-r.progress(i) : 1e6;
            double behind=pos<5 ? r.progress(i)-r.progress(r.order_[pos+1]) : 1e6;
            auto attackGap=20+entry.attack*30+8*(mind_->mind(i).commitment-.5);
            bool attack=(ahead>0 && ahead<attackGap) || r.cars[r.order_[0]].lap==spec_.laps;
            plan.tactic=behind>0 && behind<18 && ahead>18 ? Tactic::defend : Tactic::race;
            plan.saveOil=oil.warning || oil.protectedMode || critical;
            bool hot=cooling.coolant>104 || cooling.oil>=125 || (!plan.pace && (cooling.coolant>87 || cooling.oil>115));
            plan.pace=hot ? 0 : attack && r.elapsed>4 ? 2 : 1;
            bool low=lane_.fuelShort(r,i);
            bool spent=false;
            for (auto& tyre:wheels.tyres) for (auto& tread:tyre.tread)
                spent|=tread.wear>.97 || tread.grain>=.35;
            if (low || plan.saveOil || spent || health.urgent() || body.impairment>.42 || wheels.brakeCoast>.3 ||
                tyreWarning(v,live.settings.reliability!=Reliability::off)) plan.pace=0;
            plan.mixture=low ? 0 : 1;
        }
        auto tune=e.setup();
        if (tune.fuelMap!=plan.mixture || tune.oilSave!=plan.saveOil) {
            tune.fuelMap=plan.mixture;tune.oilSave=plan.saveOil;
            e.configure(tune);
        }
        int mode=plan.pace;
        if (cooling.protectedMode || oil.protectedMode || (main ? plan.saveOil : critical)) mode=0;
        if (!main && report_.run==Run::qualifying && report_.timing[i].state==ClockState::out && weather.road>=35)
            mode=std::min(1,mode);
        auto factor=main ? std::array{.885,1.,1.053}[mode] : std::array{.895,1.,1.034}[mode];
        auto tactic=plan.tactic;
        if (main && i<2 && (tactic==Tactic::yield || tactic==Tactic::hold)) {
            auto mate=1-i;auto diff=r.progress(i)-r.progress(mate);
            if (!active(mate)) plan.tactic=tactic=Tactic::race;
            else if (tactic==Tactic::yield && lane_.visits[mate]) tactic=Tactic::race;
            else if (tactic==Tactic::yield) {
                if (diff<-5) {
                    plan.tactic=tactic=Tactic::hold;
                    live.event(r,i,LiveEvent::Kind::radio,"Swap complete, holding");
                } else if (diff<60) factor=std::min(factor,.79);
                else tactic=Tactic::race;
            }
            if (tactic==Tactic::hold && diff>-28 && diff<-1)
                factor=std::min(factor,std::array{.84,.97,1.}[report_.orders[mate].pace]);
        }
        auto learned=learned_[i]+(report_.run==Run::practice ? int(r.timers_[i].laps) : 0);
        double target=(entry.pace+scatter_[i])*factor*(1+.003*std::clamp(learned,0,3));
        if (main) target=std::min(1.04,target);
        const double grip=v.stintPace();
        pilot.team.pace=venue_->scale*(1-.11*wheels.brakeCoast)*mind_->mind(i).paceFactor*
            (1-.065*body.impairment)*std::min(1.045,target*grip);
        pilot.team.tactic=tactic;
        pilot.runPace=mode;pilot.fatigue=body.impairment;pilot.experience=body.profile.experience;
        pilot.armFatigue=body.arms;
    }
}
double Weekend::drink(std::size_t i) {
    if (i>=2 || !started() || done() || !active(i)) return 0;
    return bodies_[i].drink();
}
void Weekend::configureBottle(std::size_t i,int size,bool automatic) {
    if (i>=2 || size<0 || size>2 || complete()) throw std::invalid_argument("Invalid driver or bottle.");
    auto& body=bodies_[i];
    if (started() && !done() && size!=body.size) throw std::invalid_argument("The drinks bottle is already fitted.");
    body.size=size;body.automatic=automatic;
}
} // namespace df
