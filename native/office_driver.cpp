#include "office_driver.hpp"
#include "office_internal.hpp"
#include "live.hpp"
#include "weather.hpp"

namespace df::office {
namespace {
using namespace detail;
using drivers::Tactic;

constexpr std::array<std::string_view,7> meetings{"","reassure","standards","warn","title","free","upgrade"};
constexpr std::array meetingBoost{0.,.15,.02,-.10,.10,.06,.04};

bool onTrack(const Race& race,std::size_t car) {
    return !race.cars[car].retired && !race.cars[car].finished && !race.waiting(car) &&
        !race.visiting(car) && (!race.live() || !race.live()->inLane(race,car));
}

bool urgent(const Race& race,std::size_t car) {
    const auto& engine=race.vehicle(car).engine.state;
    return (race.live() && race.live()->entries.at(car).health.urgent()) || engine.cooling.protectedMode || engine.oil.warning;
}

void speak(Race& race,std::size_t car,std::string text) {
    if (auto* live=race.live()) live->event(race,car,LiveEvent::Kind::radio,std::move(text));
}

} // namespace

DriverSession::DriverSession(const career::SessionSpec& session,bool timed,bool qualifying) : timed_(timed),qualifying_(qualifying),round_(session.round+1) {
    const auto& setup=optional(session.setup,"office");
    enabled_=std::ranges::all_of(session.grid,[](const career::GridDriver& driver) { return !driver.name.empty(); });
    if (!enabled_) return;
    battle_.fill(-1);
    traffic_.fill(-1);
    for (std::size_t i=0;i<cars;++i) {
        const auto& entry=session.grid[i];
        owners_[i]=entry.team;
        minds_[i].traits=DriverMind::Traits::from(entry.name,entry.attack);
        minds_[i].assess();
    }
    managed_=setup.is_object() && present(setup,"profiles");
    if (!managed_) return;
    profiled_=setup.value("gp1",false);
    leader_=integer(setup,"leader");
    pay_=toFixed<int,2>(setup["pay"]);
    const auto& politics=setup["politics"];
    satisfaction_=toFixed<double,2>(politics["satisfaction"]);
    target_=toFixed<int,2>(politics["target"]);
    due_=toFixed<int,2>(politics["due"]);
    reply_=toFixed<std::string,2>(politics["reply"]);
    const auto& profile=setup["profiles"];
    for (std::size_t i=0;i<cars;++i) {
        const auto& person=profile["people"].at(i);
        ambition_[i]=integer(person,"ambition");
        fear_[i]=integer(person,"fear");
        points_[i]=integer(person,"points");
        if (!profile["trust"].at(i).is_null()) trust_[i]=profile["trust"].at(i).as_number();
        auto& driver=minds_[i];
        driver.confidence=profile["form"].at(i).at(0).as_number();
        driver.morale=profile["form"].at(i).at(1).as_number();
        driver.stakes=profile["stakes"].at(i).as_number();
        driver.pressure=.1+.25*driver.stakes;
        driver.assess();
        if (i<2) {
            const auto& engineer=setup["engineers"].at(i);
            support_[i]=engineer["support"].as_number();
            relief_[i]=engineer["relief"].as_number();
        }
    }
    for (std::size_t i=0;i<bonds_.size();++i) bonds_[i]=DriverBond::load(profile["pairs"].at(i));
    if (const auto* initial=session.setup.find("driver_lab_minds");initial && !initial->is_null()) carryFrom(*initial);
}

std::size_t DriverSession::pairIndex(std::size_t first,std::size_t second) {
    require(first<cars && second<cars && first!=second,"Choose two different drivers.");
    if (first>second) std::swap(first,second);
    return first*(2*cars-first-1)/2+second-first-1;
}

DriverBond& DriverSession::pair(std::size_t first,std::size_t second) { return bonds_.at(pairIndex(first,second)); }
const DriverBond& DriverSession::bond(std::size_t first,std::size_t second) const { return bonds_.at(pairIndex(first,second)); }

int DriverSession::priority() const {
    if (std::ranges::find(verdict_,std::string_view("broken"))==verdict_.end()) {
        if (std::ranges::find(meeting_,Meeting::free)!=meeting_.end()) return -1;
        const auto title=std::ranges::find(meeting_,Meeting::title);
        if (title!=meeting_.end()) return static_cast<int>(title-meeting_.begin());
    }
    return leader_;
}

void DriverSession::change(std::size_t seat,double amount,std::string_view reply,double trust) {
    satisfaction_.at(seat)=unit(satisfaction_.at(seat)+amount);
    reply_.at(seat)=reply;
    trust_.at(seat)=unit(trust_.at(seat)+trust);
    auto& driver=minds_.at(seat);
    driver.morale=unit(driver.morale+amount*.30);
    driver.assess();
}

void DriverSession::applyMeeting(Race& race,std::size_t i) {
    const auto mate=1-i;
    auto& driver=minds_[i];
    switch (meeting_[i]) {
    case Meeting::reassure:
        driver.frustration*=.60;
        driver.morale=unit(driver.morale+.06);
        trust_[i]=unit(trust_[i]+.06);
        break;
    case Meeting::standards: driver.frustration*=.35; break;
    case Meeting::warn:
        trust_[i]=unit(trust_[i]-.08);
        driver.morale=unit(driver.morale-.05);
        break;
    case Meeting::free:
        for (std::size_t car=0;car<2;++car) race.pack()->driver(car).team.tactic=Tactic::race;
        break;
    case Meeting::title:
        if (race.pack()->driver(i).team.tactic==Tactic::hold) race.pack()->driver(i).team.tactic=Tactic::race;
        if (points_[mate]>points_[i]) change(mate,-.10,"challenger",-.03);
        else if (leader_==static_cast<int>(mate)) change(mate,-.10,"demoted",-.03);
        else if (minds_[mate].stakes) change(mate,-.10,"contender",-.03);
        break;
    default: break;
    }
    driver.assess();
}

void DriverSession::grid(Race& race,std::array<int,2> revisions) {
    for (std::size_t i=0;i<2;++i) {
        const auto mate=1-i;
        applyMeeting(race,i);
        if (pay_[mate]-pay_[i]>=15) {
            satisfaction_[i]=unit(satisfaction_[i]-.03);
            reply_[i]="paid";
        }
        if (priority()==static_cast<int>(mate) && points_[i]>points_[mate]) change(i,-.07,"challenger",-.02);
        if (revisions[mate]>revisions[i]) change(i,leader_==static_cast<int>(mate) ? -.05 : -.10,"spec",-.04);
        if (target_[i] && (revisions[i]>=target_[i] || round_>=due_[i])) {
            const auto delivered=revisions[i]>=target_[i];
            target_[i]=due_[i]=0;
            change(i,delivered ? .16 : -.27,delivered ? "delivered" : "late",delivered ? .10 : -.22);
            speak(race,i,delivered ? "Upgrade delivered" : "Upgrade overdue. Trust lost.");
        }
        minds_[i].assess();
    }
}

void DriverSession::before(Race& race,std::array<int,2> revisions,bool managePace) {
    if (!enabled_ || !race.pack() || race.cars.size()!=cars) return;
    if (!initialized_) {
        for (std::size_t i=0;i<cars;++i) {
            basePace_[i]=race.pack()->driver(i).team.pace;
            lastLap_[i]=race.cars[i].lap;
            invalid_[i]=race.cars[i].invalidLaps;
        }
        if (!timed_) grid(race,revisions);
        initialized_=true;
    }
    for (std::size_t i=0;i<cars;++i) {
        if (!onTrack(race,i)) continue;
        auto& assignment=race.pack()->driver(i).team;
        if (managePace) assignment.pace=basePace_[i]*minds_[i].paceFactor;
        auto style=minds_[i].style;
        if (battle_[i]>=0) {
            const auto& relationship=bond(i,static_cast<std::size_t>(battle_[i]));
            if (relationship.rivalry>=.60) style=std::min(2,style+1);
            else if (relationship.respect>=.72 && relationship.rivalry<.36) style=std::max(0,style-1);
        }
        if (!timed_ && i<2) {
            if (meeting_[i]==Meeting::standards || (priority()==1-static_cast<int>(i) && satisfaction_[i]>=.45)) style=std::max(0,style-1);
            if (satisfaction_[i]<.35) style=std::min(2,style+1);
        }
        assignment.style=style;
    }
}

Input DriverSession::controls(const Race& race,std::size_t seat,Input input) const {
    if (!initialized_ || seat>=cars || !race.pack() || !onTrack(race,seat)) return input;
    return minds_[seat].controls(input,race.ticks(),race.pack()->driver(seat).fatigue);
}

Json DriverSession::carryForward() const {
    if (!enabled_) return {};
    auto rows=Json::array();
    for (const auto& driver:minds_) {
        const auto retained=.50-.28*driver.traits.resilience;
        rows.push_back(Json::array({driver.confidence,driver.morale,.08+driver.pressure*retained,driver.frustration*retained,
            driver.shock*retained,driver.stakes}));
    }
    return rows;
}

void DriverSession::carryFrom(const Json& previous) {
    if (!enabled_ || previous.is_null()) return;
    require(!initialized_ && previous.is_array() && previous.size()==cars,"Driver form must be loaded before the grid opens.");
    for (std::size_t i=0;i<cars;++i) {
        const auto row=toFixed<double,6>(previous.at(i));
        for (const auto value:row) require(value>=0. && value<=1.,"Invalid driver form at session handover.");
        auto& driver=minds_[i];
        driver.confidence=row[0];
        driver.morale=row[1];
        driver.pressure=row[2];
        driver.frustration=row[3];
        driver.shock=row[4];
        require(driver.stakes==row[5],"Driver form was carried from a different championship round.");
        driver.assess();
    }
}

void DriverSession::carryMeetings(const DriverSession& previous,bool grid) {
    require(!initialized_,"Driver meetings must be carried before the grid opens.");
    const auto signedLeader=leader_;
    leader_=previous.leader_;
    meeting_=previous.meeting_;
    satisfaction_=previous.satisfaction_;
    target_=previous.target_;
    due_=previous.due_;
    reply_=previous.reply_;
    if (grid && signedLeader!=leader_ && (pay_[0] || pay_[1])) {
        for (int i=0;i<2;++i) if (leader_==1-i || signedLeader==i) change(i,-.12,"demoted",-.07);
    }
}

void DriverSession::radio(std::size_t seat,RadioCall call) {
    require(enabled_ && seat<2 && (call==RadioCall::quiet || !minds_.at(seat).cooldown),"Wait before sending another radio instruction.");
    minds_[seat].speak(call,trust_[seat]);
}

void DriverSession::talk(std::size_t seat) {
    require(enabled_ && !timed_ && seat<2 && !talked_.at(seat),"Each driver can clear the air once per race.");
    talked_[seat]=true;
    trust_[seat]=unit(trust_[seat]+.18);
    auto& teammates=pair(0,1);
    teammates.rivalry=unit(teammates.rivalry-.10);
    teammates.respect=unit(teammates.respect+.08);
    minds_[seat].frustration*=.65;
    minds_[seat].assess();
    signal_[seat]="talk";
}

bool DriverSession::canMeet(std::size_t seat,Meeting meeting,int revision,bool beforeRace,const Race* race) const {
    if (!enabled_ || (timed_ && !beforeRace) || seat>=2 || meeting==Meeting::none || meeting_[seat]!=Meeting::none)
        return false;
    if (meeting==Meeting::upgrade && (target_[seat] || !in(round_,1,9) || !in(revision,0,4))) return false;
    const bool sporting=meeting==Meeting::title || meeting==Meeting::free;
    if (sporting && (meeting_[1-seat]==Meeting::title || meeting_[1-seat]==Meeting::free)) return false;
    if (!race) return !initialized_ || beforeRace || meeting==Meeting::upgrade;
    if (race->cars[seat].retired || race->cars[seat].finished) return false;
    if (sporting && (race->cars[1-seat].retired || race->cars[1-seat].finished || loan_>=0 || owed_>=0)) return false;
    return !sporting || (race->pack() && race->pack()->driver(0).team.tactic!=Tactic::yield &&
        race->pack()->driver(1).team.tactic!=Tactic::yield);
}

void DriverSession::meet(std::size_t seat,Meeting meeting,int revision,bool beforeRace,Race* race) {
    require(canMeet(seat,meeting,revision,beforeRace,race),"This driver's private meeting is unavailable.");
    if (meeting==Meeting::upgrade) {
        require(!target_[seat] && in(round_,1,9) && in(revision,0,4),"Choose an available upgrade with time to deliver it.");
        target_[seat]=revision+1;
        due_[seat]=round_+3;
    }
    meeting_[seat]=meeting;
    const auto index=static_cast<std::size_t>(meeting);
    satisfaction_[seat]=unit(satisfaction_[seat]+meetingBoost.at(index));
    reply_[seat]=meetings.at(index);
    if (initialized_ && race) {
        applyMeeting(*race,seat);
        speak(*race,seat,"Private meeting: "+std::string(meetings.at(index)));
    }
}

void DriverSession::setLeader(int seat) {
    require(enabled_ && in(seat,-1,1),"Choose a valid driver hierarchy.");
    leader_=seat;
}

void DriverSession::pitQueue(std::size_t seat) {
    if (!enabled_ || timed_ || seat>=2 || queued_[seat]) return;
    queued_[seat]=true;
    change(seat,priority()==static_cast<int>(seat) ? -.10 : -.04,"queue",-.03);
}

bool DriverSession::willing(std::size_t seat,Tactic tactic,bool loan) const {
    if ((tactic!=Tactic::hold && tactic!=Tactic::yield && !loan) || owed_==static_cast<int>(seat)) return true;
    const auto& mind=minds_[seat];
    const auto& teammates=bond(0,1);
    auto backing=trust_[seat]+.15*mind.traits.discipline+.12*teammates.respect+support_[seat];
    const auto resistance=.25+.28*teammates.rivalry+.15*mind.stakes+.08*mind.frustration;
    backing+=loan ? .16 : tactic==Tactic::hold ? .06 : 0.;
    if (profiled_) {
        const auto goal=ambition_[seat];
        const auto cost=loan ? .54 : tactic==Tactic::yield ? 1. : .74;
        const auto stake=std::max(mind.stakes,unit((points_[seat]-points_[1-seat])/15.));
        backing+=(goal==1 ? .10 : goal==2 ? .025 : -.08)*cost;
        if (goal==0) backing-=.20*stake*cost;
        if (fear_[seat]==3) backing-=(loan ? .045 : .12)*(1.25-trust_[seat]);
    }
    const auto lead=priority();
    const auto role=lead<0 ? 0. : lead==static_cast<int>(seat) ? -.15 : .15;
    const auto authority=meeting_[seat]==Meeting::warn ? .27 : meeting_[seat]==Meeting::standards ? .12 : 0.;
    return backing+role+authority+(satisfaction_[seat]-.65)*.90>=resistance;
}

bool DriverSession::order(Race& race,std::size_t seat,Tactic tactic,bool loan) {
    require(enabled_ && !timed_ && seat<2 && race.pack() && (!loan || tactic==Tactic::yield),"Choose a valid race order for a works car.");
    require(onTrack(race,seat),"That driver is no longer running on track.");
    auto& assignment=race.pack()->driver(seat).team.tactic;
    auto& mate=race.pack()->driver(1-seat).team.tactic;
    if ((tactic==Tactic::yield || tactic==Tactic::hold) && !onTrack(race,1-seat)) return false;
    if (tactic==Tactic::yield && race.cars[seat].position>race.cars[1-seat].position) {
        speak(race,seat,"Already behind teammate");
        return false;
    }
    if ((loan && (owed_>=0 || loanSettled_)) || (tactic==Tactic::yield && assignment==Tactic::yield)) return false;
    if (!willing(seat,tactic,loan)) {
        signal_[seat]=tactic==Tactic::hold ? "refuse_hold" : "refuse_yield";
        speak(race,seat,tactic==Tactic::hold ? "Driver refused to hold position" : "Driver refused to give up the place");
        return false;
    }
    if (loan_>=0 && (tactic==Tactic::hold || tactic==Tactic::yield || loan_==static_cast<int>(seat))) {
        signal_[static_cast<std::size_t>(loan_)]="cancelled";
        loan_=-1;
    }
    if (tactic==Tactic::yield) {
        engaged_=-1;
        if (loan) {
            loan_=static_cast<int>(seat);
            signal_[seat]="loan";
        } else if (owed_==static_cast<int>(seat)) signal_[seat]="return";
    } else if (engaged_==static_cast<int>(seat) || tactic==Tactic::hold) engaged_=-1;
    if (signal_[seat].starts_with("refuse_") || (tactic!=Tactic::yield && signal_[seat]=="return")) signal_[seat].clear();
    if (tactic==Tactic::yield || (tactic==Tactic::hold && mate==Tactic::yield)) mate=Tactic::race;
    assignment=tactic;
    if (tactic==Tactic::hold) sacrifice(seat,false);
    return true;
}

void DriverSession::sacrifice(std::size_t seat,bool passed) {
    if (passed) {
        const auto lead=priority();
        change(seat,lead==1-static_cast<int>(seat) ? -.045 : lead==static_cast<int>(seat) ? -.16 : -.12,"passed");
    }
    for (std::size_t i=0;i<2;++i) if (verdict_[i].empty() && (meeting_[i]==Meeting::free || (meeting_[i]==Meeting::title && i==seat))) {
        verdict_[i]="broken";
        change(i,-.25,"broken",-.16);
    }
}

void DriverSession::resolve(bool kept) {
    if (owed_<0) return;
    const auto borrower=static_cast<std::size_t>(owed_), lender=1-borrower;
    owed_=-1;
    loanSettled_=true;
    auto& teammates=pair(0,1);
    signal_[borrower]=kept ? "returned" : "missed";
    signal_[lender]=kept ? "kept" : "broken";
    ++agreementSerials_[lender];
    change(lender,kept ? .09 : -.24,kept ? "loan" : "abandoned");
    if (kept) {
        teammates.cooperate();
        trust_[borrower]=unit(trust_[borrower]+.05);
        trust_[lender]=unit(trust_[lender]+.16);
    } else {
        teammates.respect=unit(teammates.respect-.26);
        teammates.rivalry=unit(teammates.rivalry+.38);
        trust_[lender]=unit(trust_[lender]-.36);
        minds_[lender].morale=unit(minds_[lender].morale-.15);
        minds_[lender].assess();
        sacrifice(lender,false);
    }
}

void DriverSession::swaps(Race& race) {
    if (race.cars[0].retired || race.cars[1].retired) {
        if (owed_>=0) {
            signal_[static_cast<std::size_t>(owed_)]=signal_[static_cast<std::size_t>(1-owed_)]="cancelled";
            loanSettled_=true;
        }
        if (loan_>=0) signal_[static_cast<std::size_t>(loan_)]="cancelled";
        owed_=loan_=engaged_=-1;
        return;
    }
    if (!onTrack(race,0) || !onTrack(race,1)) { engaged_=-1; return; }
    for (std::size_t i=0;i<2;++i) {
        auto& tactic=race.pack()->driver(i).team.tactic;
        if (tactic!=Tactic::yield) continue;
        const auto mate=1-i;
        const auto gap=race.progress(i)-race.progress(mate);
        if (gap>=-5. && gap<60.) engaged_=static_cast<int>(i);
        if (gap>=-5.) continue;
        const auto engaged=engaged_==static_cast<int>(i);
        engaged_=-1;
        tactic=Tactic::hold;
        if (!engaged) {
            if (loan_==static_cast<int>(i)) signal_[i]="cancelled";
            loan_=-1;
            continue;
        }
        if (owed_==static_cast<int>(i)) {
            resolve(true);
        } else {
            if (++given_[i]==1) pair(0,1).cooperate();
            if (loan_==static_cast<int>(i)) {
                owed_=static_cast<int>(mate);
                speak(race,mate,"Return the borrowed place before the flag");
            } else {
                trust_[i]=unit(trust_[i]-(given_[i]==1 ? .06 : .14));
                signal_[i]="help";
                sacrifice(i,true);
            }
        }
        loan_=-1;
    }
}

void DriverSession::sampleBonds(const Race& race) {
    battle_.fill(-1);
    if (timed_ || race.elapsed<4.) return;
    std::array<double,cars> nearest;
    nearest.fill(24.);
    for (std::size_t i=0;i<cars;++i) for (std::size_t j=i+1;j<cars;++j) {
        const auto gap=std::abs(race.progress(i)-race.progress(j));
        const auto close=onTrack(race,i) && onTrack(race,j) && race.cars[i].speed>5. && race.cars[j].speed>5. && gap<22.;
        if (close && gap<nearest[i]) {
            nearest[i]=gap;
            battle_[i]=static_cast<int>(j);
        }
        if (close && gap<nearest[j]) {
            nearest[j]=gap;
            battle_[j]=static_cast<int>(i);
        }
        const auto index=pairIndex(i,j);
        auto& samples=close_[index];
        if (samples<0) {
            ++samples;
            continue;
        }
        const auto first=race.pack()->driver(i).team.tactic, second=race.pack()->driver(j).team.tactic;
        const auto active=close && first!=Tactic::yield && second!=Tactic::yield &&
            !(i==0 && j==1 && (first==Tactic::hold || second==Tactic::hold));
        samples=active ? samples+1 : 0;
        if (samples>=12) {
            auto& relationship=bonds_[index];
            relationship.clean(owners_[i]==owners_[j]);
            samples=-36;
            if (relationship.rivalry>=.68) for (auto car:{i,j}) if (car<2 && signal_[car]!="rival") signal_[car]="rival";
        }
    }
}

void DriverSession::sampleMinds(const Race& race) {
    for (std::size_t i=0;i<cars;++i) {
        auto& mind=minds_[i];
        const auto& actor=race.pack()->driver(i);
        const auto& car=race.cars[i];
        if (car.finished || car.retired) continue;
        if (!onTrack(race,i)) {
            traffic_[i]=-1;
            trapped_[i]=0.;
            mind.sample(.03,false);
            continue;
        }
        const auto rain=race.environment() ? race.environment()->rainAt(car.x,car.y) : 0.;
        const auto trouble=urgent(race,i);
        auto load=.09+.065*actor.runPace+.34*mind.stakes+.30*rain+.34*actor.fatigue;
        if (const auto& flex=race.vehicle(i).flex; flex && flex->distress()>0.) {
            load+=.48*flex->distress();
            mind.confidence=unit(mind.confidence-.001*flex->distress());
        }
        if (!timed_) {
            if (race.elapsed<4.) load+=.16;
            else {
                std::array<double,cars> gap;
                gap.fill(std::numeric_limits<double>::infinity());
                auto nearest=18.;
                int rival=-1;
                for (std::size_t j=0;j<cars;++j) if (j!=i && onTrack(race,j)) {
                    gap[j]=race.progress(j)-race.progress(i);
                    if (gap[j]>0 && gap[j]<nearest) {
                        nearest=gap[j];
                        rival=static_cast<int>(j);
                    }
                }
                auto traffic=0.;
                if (traffic_[i]!=rival) {
                    if (traffic_[i]>=0 && trapped_[i]>=2.) {
                        const auto prior=gap[static_cast<std::size_t>(traffic_[i])];
                        if (prior>-30. && prior<0.) {
                            mind.confidence=unit(mind.confidence+.08);
                            mind.frustration*=.35;
                            traffic=.04;
                        } else if (std::isfinite(prior) && prior>=18. && actor.team.tactic==Tactic::race) {
                            mind.frustration=unit(mind.frustration+.24*(1.-mind.traits.patience));
                            traffic=.28;
                        }
                    }
                    traffic_[i]=rival;
                    trapped_[i]=0.;
                }
                if (rival>=0 && !(actor.team.tactic==Tactic::hold && rival==static_cast<int>(i^1))) {
                    trapped_[i]=std::min(60.,trapped_[i]+.5);
                    if (trapped_[i]>=4.) traffic=.24;
                } else trapped_[i]=0.;
                for (std::size_t j=0;j<cars;++j) if (gap[j]>-35. && gap[j]<=0. && !(actor.team.tactic==Tactic::yield && j==(i^1))) {
                    const auto closing=unit((race.cars[j].speed-car.speed)/6.);
                    traffic=std::max(traffic,unit(1.+gap[j]/35.)*(.55+.24*closing+.10*(j==(i^1))));
                }
                if (actor.risk>.92 && actor.along>15. && car.brake>.6) mind.incident(.34);
                load+=traffic;
            }
            if (battle_[i]>=0) {
                const auto& rival=bond(i,static_cast<std::size_t>(battle_[i]));
                load+=.22*rival.rivalry+.16*(.5-rival.respect);
            }
            if (i<2 && satisfaction_[i]<.5) load+=(.5-satisfaction_[i])*.55;
            if (car.lap==race.lapCount()) load+=.13;
            if (trouble) load+=.43;
        } else if (qualifying_) load+=car.lap==3 ? .36 : .19;
        if (profiled_) {
            load+=.10*mind.stakes*(ambition_[i]==0);
            if (fear_[i]==0) load+=.22*rain;
            if (fear_[i]==1) load+=.22*trouble;
            if (fear_[i]==2) load+=.14*(battle_[i]>=0);
            if (fear_[i]==3 && i<2) load+=.27*std::max(0.,.65-trust_[i])+.09*(actor.team.tactic==Tactic::yield);
        }
        if (i<2) {
            load-=relief_[i]*std::min(1.,load*1.6);
            mind.confidence=unit(mind.confidence+.002*support_[i]);
        }
        mind.sample(load,trapped_[i]>=4.);
    }
}

void DriverSession::after(Race& race) {
    if (!initialized_) return;
    const auto tick=race.ticks();
    for (auto [i,j]:race.contactsThisTick()) if (i<cars && j<cars && i!=j) {
        const auto slot=pairIndex(i,j);
        const auto previous=lastContact_[slot];
        lastContact_[slot]=tick;
        if (previous && tick-previous<=180) continue;
        if (!timed_) {
            bonds_[slot].contact();
            close_[slot]=-24;
            signal_[i]=signal_[j]="clash";
            if (i<2 && j<2) for (std::size_t car=0;car<2;++car) change(car,-.07,"clash");
        }
        for (const auto car:{i,j}) minds_[car].incident(1.);
    }
    for (std::size_t i=0;i<cars;++i) {
        const auto& car=race.cars[i];
        if (car.wallContact) {
            const auto previous=lastWall_[i];
            lastWall_[i]=tick;
            if (!previous || tick-previous>180) minds_[i].incident(1.);
        }
        if (car.invalidLaps>invalid_[i]) minds_[i].lap(false,false);
        else if (car.lap>lastLap_[i] && car.last>0.) minds_[i].lap(true,car.best!=best_[i]);
        invalid_[i]=car.invalidLaps;
        lastLap_[i]=car.lap;
        best_[i]=car.best;
    }
    if (!timed_) swaps(race);
    if (tick%60==0) {
        sampleBonds(race);
        sampleMinds(race);
    }
}

void DriverSession::finish(const Race& race,career::Classification& result) {
    if (!enabled_ || !managed_ || timed_ || captured_) return;
    captured_=true;
    if (owed_>=0 && result.finish[0] && result.finish[1]) resolve(rank(result,1-owed_)<rank(result,owed_));
    for (std::size_t i=0;i<2;++i) if ((meeting_[i]==Meeting::free || meeting_[i]==Meeting::title) && verdict_[i].empty()) {
        verdict_[i]="kept";
        change(i,.12,"kept",.08);
    }
    auto forms=Json::array(), laps=Json::array(), pairs=Json::array();
    constexpr std::array outcomes{.16,.09,.05,0.,-.04,-.07};
    for (std::size_t i=0;i<cars;++i) {
        const auto slot=rank(result,static_cast<int>(i));
        auto outcome=result.finish[i] ? outcomes.at(static_cast<std::size_t>(slot)) : -.15;
        if (result.finish[i]) outcome+=.018*(static_cast<int>(std::ranges::find(result.grid,static_cast<int>(i))-result.grid.begin())-slot);
        const auto& m=minds_[i];
        forms.push_back(Json::array({unit(.6+.68*(m.confidence-.6)+outcome-.08*m.shock),unit(.6+.80*(m.morale-.6)+outcome-.055*m.frustration)}));
        const auto lap=race.cars.at(i).best;
        laps.push_back(lap>0. ? Json(lap) : Json());
        for (std::size_t j=i+1;j<cars;++j) {
            auto row=bond(i,j);
            row.rivalry*=.94;
            if (result.finish[i] && result.finish[j]) {
                if (std::max(slot,rank(result,static_cast<int>(j)))<3) row.rivalry=unit(row.rivalry+.10);
                if (result.laps[i]==result.laps[j] && std::abs(*result.finish[i]-*result.finish[j])<1.5) row.rivalry=unit(row.rivalry+.08);
            }
            pairs.push_back(row.save());
        }
    }
    result.archive["driver_form"]=std::move(forms);
    result.archive["best_laps"]=std::move(laps);
    result.archive["relationships"]=Json::object({{"pairs",std::move(pairs)},{"trust",toArray(trust_)},{"signal",toArray(signal_)}});
    result.archive["politics"]=Json::object({{"satisfaction",toArray(satisfaction_)},{"target",toArray(target_)},{"due",toArray(due_)},
        {"reply",toArray(reply_)},{"verdict",toArray(verdict_)},{"queued",toArray(queued_)}});
}

} // namespace df::office
