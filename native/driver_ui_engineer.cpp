#include "driver_ui_internal.hpp"
#include "factory.hpp"
#include <algorithm>
#include <cmath>

namespace df::ui::driver_desk {
namespace {
constexpr std::array ratings{"technical","communication","strategy","composure","understanding","experience"};
constexpr std::array corners{"FL","FR","RL","RR"};
constexpr std::array paceNames{"SAVE","NORMAL","PUSH"};

double skill(const Json& person,std::string_view rating) {
    return (.56*person.value(rating,0)+.14*person.value("experience",0)+
        .1*person.value("communication",0)+20*person.value("chemistry",0.))/100.;
}
std::string pressures(const Pressure& p) {
    std::string text;
    for (auto psi:p) {
        if (!text.empty()) text+="   ";
        text+=fixed(psi);
    }
    return text;
}
std::optional<Pressure> debrief(const Weekend& w,int i,const Json& person) {
    if (!w.started() || w.report().run==Run::race) return {};
    const auto& wheels=w.race().vehicle(i).wheels;
    if (wheels.state.tyreAge<.5 || std::ranges::any_of(wheels.state.tyres,[](const auto& tyre) {
        return tyre.leak>0 || tyre.punctured || tyre.pressure<=0;
    })) return {};
    const auto correction=skill(person,"technical")>=.70?1.:.65;
    Pressure guess{};
    for (std::size_t n=0;n<guess.size();++n) {
        const auto& tyre=wheels.state.tyres[n];
        guess[n]=std::clamp(std::nearbyint(2*(tyre.cold+correction*(tyre.targetPressure-tyre.pressure)))*.5,13.,24.);
    }
    return guess;
}
double temperature(const WheelSystem& wheels) {
    double total=0;
    for (const auto& tyre:wheels.state.tyres) total+=tyre.carcass;
    return total/4;
}
double wear(const WheelSystem& wheels) {
    StoredSet sample;
    sample.tyres=wheels.state.tyres;
    return std::clamp(1-sample.life(),0.,1.);
}
std::string adviceToDriver(const Weekend& w,int i,const Json& person) {
    const auto& state=w.team();
    const auto& driver=state.mind(i);
    const auto reply=state.reply(i);
    if (state.verdict(i)=="broken") return "We gave our word. I'll have to rebuild that trust.";
    if (reply=="queue") return "Waiting for the other car cost us track time.";
    if (reply=="challenger" || reply=="demoted" || reply=="spec" || reply=="passed" || reply=="late")
        return "My driver deserves the same support as the other car.";
    if (state.verdict(i)=="kept") return "Keeping that promise made my job easier.";
    auto mood=driver.mood();
    if (driver.strain>.35 || driver.shock>.2) {
        if (mood=="Shaken") return "Encourage the driver to rebuild confidence.";
        if (mood=="Frustrated") return "Ask for focus or give the driver space.";
        return "Calm the driver before asking for more.";
    }
    const double chemistry=person.value("chemistry",0.);
    if (chemistry<.45) return "We're still learning how to read each other.";
    if (chemistry>=.75) return "We're in sync. I'll talk them through the next stint.";
    return "Give the driver space or ask for a measured attack.";
}
std::string diagnosis(const Weekend& w,int i,bool precise) {
    const auto& race=w.race();
    const auto& car=race.vehicle(i);
    const auto& health=race.live()->entries.at(i).health;
    const auto worst=std::ranges::max_element(health.damage)-health.damage.begin();
    if (health.puncture>=0 || std::ranges::any_of(car.wheels.state.tyres,[](const auto& tyre) {return tyre.punctured;}))
        return "Puncture. Box for fresh tyres.";
    if (health.urgent()) return std::string(workNames.at(worst))+" damage. Check repairs.";
    if (car.engine.state.oil.warning || car.engine.state.cooling.protectedMode || car.wheels.state.brakeFailed)
        return "Oil pressure, cooling or brake alert. Check the car.";
    if (const auto& fault=health.fault;fault && fault->stress>=fault->threshold*(precise?.65:.88)) {
        auto part=fault->component;
        if (!precise) part=part==Work::engine?Work::clutch:part==Work::front?Work::rear:Work::engine;
        return "Possible "+readable(std::string(workNames.at(unsigned(part))))+" fault. Check before pushing.";
    }
    if (health.damage[worst]>(precise?.12:.28)) return "Watch the "+readable(std::string(workNames.at(worst)))+". Check wear.";
    return {};
}
struct Call {
    std::string observation,reason,note,action;
    int pace=-1;
};
Call raceCall(Front& f,int i,const Json& person) {
    const auto& w=run(f);const auto& r=w.race();
    const auto& car=r.cars[i];
    const auto& vehicle=r.vehicle(i);
    const auto& tyres=vehicle.wheels;
    if (car.finished || car.retired) return {
        car.finished?"Finished":"Retired","Last tyres at "+fixed(temperature(tyres),0)+"°C. Wear "+percent(wear(tyres))+".",
        "Review the pit report after the flag."};
    if (r.visiting(i)) return {"In the pits","The crew is servicing the car.","Wait until pit exit for the next call."};
    const auto outlook=w.advice(i);
    if (!outlook || !r.live()) return {"Race data","Waiting for the next reading.",adviceToDriver(w,i,person)};
    const auto compound=tyres.setup.tyres.compound;
    const auto end=vehicle.engine.spec.rules.refuelling?w.pits().target(i,w.spec().laps):w.spec().laps;
    const auto need=std::max(0.,double(end)-std::max(0.,r.progress(i))/r.length());
    const auto water=r.environment()->waterAt(car.x,car.y);
    const auto view=skill(person,"strategy");
    const auto margin=.15+(1-view)*.9;
    const auto life=w.countdown()?tyres.life():outlook->life;
    const auto fuel=outlook->fuel;
    int pace=1;
    auto reason=diagnosis(w,i,skill(person,"technical")>=.67);
    if (!reason.empty()) pace=0;
    else if (water>.4 && compound!=TyreCompound::wet) {pace=0;reason="Water on slicks. Plan a stop for wets.";}
    else if (life+.2<need) {pace=0;reason="Tyres may fall short. Bring the stop forward.";}
    else if (fuel<need+margin) {pace=0;reason="Fuel margin is tight. Lift before braking.";}
    else if (w.team().mind(i).strain>.56 || w.condition(i).impairment>.5) reason="Give the driver a steady lap to recover.";
    else if (water<.15 && life>need+margin && fuel>need+margin+.25) {pace=2;reason="We have the fuel and tyres for an attack.";}
    else reason="Stay on plan and protect the tyres.";
    auto observation=view>=.67?"Fuel "+fixed(fuel)+" laps   /   Tyres "+fixed(life)+"   /   Required "+fixed(need):
        "About "+fixed(fuel,0)+" laps of fuel and "+fixed(life,0)+" on the tyres.";
    const auto requested=w.requestedOrder(i).pace;
    const bool change=onTrack(f,i)&&pace!=requested;
    auto action=change?"CALL "+std::string(paceNames[pace])+" PACE":std::string(paceNames[requested])+" PACE SELECTED";
    return {std::move(observation),std::move(reason),adviceToDriver(w,i,person),std::move(action),change?pace:-1};
}
Forecast draftForecast(const Front& f,const Weekend& w) {
    auto it=std::ranges::find(weatherNames,w.spec().weather);
    auto sky=it==weatherNames.end()?Sky::dry:Sky(it-weatherNames.begin());
    return Forecast(f.plan.sky.value_or(sky),w.spec().seed,w.spec().laps,w.venue().nominal);
}
void acceptPressure(Front& f,int i,Pressure proposed) {
    if (f.plan.run==Run::race) {
        const auto& w=run(f);
        auto& stops=f.plan.strategy.plans[i];
        if (stops.empty()) stops=suggestion(w.spec().laps,draftForecast(f,w),i,factory::fit(w.fitted(),i).spec);
        stops.front().pressure=proposed;
    } else f.plan.pressure[i]=proposed;
    f.commitEvent(false);
}
void numbers(Board& b,float x,const Json& person) {
    constexpr std::array labels{"Technical","Communication","Strategy","Composure","Understanding","Experience"};
    for (int n=0;n<6;++n) {
        const float left=x+18+278*(n/3),y=286.f+30*(n%3);
        const int value=person.value(ratings[n],0);
        b.label(left,y,labels[n],13,ink,Face::bold,138);
        b.meter({left+146,y+6,72,6},value/100.,teal,line);
        b.label(left+259,y,std::to_string(value),13,teal,Face::mono,37,Align::right);
    }
    b.rect({x+1,381,576,42},shade);
    for (int n=0;n<2;++n) {
        const auto key=n?"loyalty":"morale";
        const auto value=person.value(key,0);
        small(b,x+18+278*n,397,upper(key),dim,206);
        b.label(x+277+278*n,395,std::to_string(value),13,value<40?red:ink,Face::mono,36,Align::right);
    }
}
void engineerCard(Front& f,const Json& person,int i) {
    auto& b=f.b;const auto& w=run(f);const auto& d=w.spec().grid[i];
    const float x=i?654.f:48.f,l=x+18,r=x+558;
    b.rect({x,161,578,522},paper);
    b.border({x,161,578,522},ink);
    b.rect({x,161,578,110},dark);
    b.rect({x,161,66,110},teal);
    b.title(x+33,201,digits(d.carNumber),29,card,58,Align::centre);
    small(b,x+85,185,upper(d.name),mint,311);
    b.title(x+84,211,upper(person.value("name","Race engineer")),29,card,329);
    small(b,r,185,"CHEMISTRY",mint,137,Align::right);
    b.title(r,211,percent(person.value("chemistry",0.)),30,gold,136,Align::right);
    numbers(b,x,person);
    auto id="engineers-use-"+std::to_string(i);
    b.rule({l,551},{r,551},line);
    if (preRace(f) && desk(f).from!="result") {
        const bool grid=f.plan.run==Run::race;
        const bool rain=grid?draftForecast(f,w).wetStart:f.timedRain;
        const auto observation=w.started() && w.choice().sky== (rain?Sky::rain:Sky::dry)?debrief(w,i,person):std::nullopt;
        const Pressure baseline=skill(person,"technical")<.54?Pressure{18.5,18.5,17,17}:standardTyrePressure;
        const auto proposed=observation.value_or(baseline);
        const auto& stops=f.plan.strategy.plans[i];
        const auto current=grid?(stops.empty()?standardTyrePressure:stops.front().pressure):f.plan.pressure[i];
        small(b,l,449,"COLD PSI",red);
        b.label(l,483,"Current",14,ink,Face::body,126);
        b.label(l,516,"Suggested",16,teal,Face::bold,133);
        for (int n=0;n<4;++n) {
            float at=x+215+102*n;
            small(b,at,449,corners[n],dim,91,Align::centre);
            b.label(at,483,fixed(current[n]),15,ink,Face::mono,91,Align::centre);
            b.label(at,516,fixed(proposed[n]),16,teal,Face::mono,91,Align::centre);
        }
        b.label(l,574,observation?"I've corrected for the pressure gain on our last run.":
            "Start with a baseline. I'll check it after a run.",15,ink,Face::body,539);
        control(f,id,{l,621,541,43},current!=proposed?"USE PRESSURES":"PRESSURES MATCH",
            [&f,i,proposed]{acceptPressure(f,i,proposed);},current!=proposed,current!=proposed);
    } else if (w.report().run==Run::race) {
        const auto call=raceCall(f,i,person);
        small(b,l,449,"PACE CALL",red);
        b.label(l,482,call.observation,14,ink,Face::mono,540);
        b.label(l,515,call.reason,17,teal,Face::bold,540);
        b.label(l,574,call.note,14,ink,Face::body,540);
        control(f,id,{l,621,541,43},call.action.empty()?"OBSERVING":call.action,[&f,i,pace=call.pace] {
            order(f,Command::order,i,journal::orderChange(OrderField::pace,pace));
        },call.pace>=0,call.pace>=0);
    } else {
        const auto& tyres=w.race().vehicle(i).wheels;
        const auto observed=debrief(w,i,person);
        small(b,l,449,"TYRE REPORT    /    FL   FR   RL   RR",red);
        b.label(l,482,"Tyres "+fixed(temperature(tyres),0)+"°C    /    Wear "+percent(wear(tyres))+
            "    /    "+fixed(tyres.state.tyreAge)+" laps",14,ink,Face::mono,540);
        b.label(l,515,observed?"Next cold PSI    "+pressures(*observed):"Waiting for a clean pressure reading.",17,teal,Face::bold,540);
        b.label(l,574,adviceToDriver(w,i,person),14,ink,Face::body,540);
        control(f,id,{l,621,541,43},"OBSERVING",{},false);
    }
}
}

Json demonstrationEngineers() {
    constexpr std::array<std::array<int,8>,2> values{{
        {94,89,81,93,85,92,82,78},{46,54,61,40,47,24,52,58}}};
    auto rows=Json::array();
    for (std::size_t i=0;i<values.size();++i) {
        auto person=Json::object({{"uid",i},{"morale",values[i][6]},{"loyalty",values[i][7]}});
        for (std::size_t n=0;n<ratings.size();++n) person[ratings[n]]=values[i][n];
        office::pairRaceEngineer(person,i?.32:.91);
        rows.push_back(std::move(person));
    }
    return rows;
}
void engineers(Front& f) {
    const auto& w=run(f);
    heading(f,Panel::engineers,"ENGINEERING BRIEF    /    CARS 07 & 08");
    const auto* office=w.fitted().setup.find("office");
    const auto* staff=office?office->find("engineers"):nullptr;
    if (!staff || !staff->is_array() || staff->size()!=2) {
        f.b.label(48,179,"No engineers assigned to this session.",17,dim,Face::body);
        footer(f);
        return;
    }
    engineerCard(f,staff->at(0),0);engineerCard(f,staff->at(1),1);
    if (lab(w,Panel::engineers)&&!w.started()) {
        control(f,"engineers-swap",{48,701,231,37},"SWAP ENGINEERS",[&f]{order(f,Command::engineerSwap,0);});
        f.b.label(299,710,"Esc then R to try the pairing.",14,ink,Face::bold,351);
        footer(f,{},{Panel::mind,Panel::politics});
    } else footer(f,liveRace(f)?"Calls change pace only. You control the stops.":
        preRace(f)?(f.plan.run==Run::race?"Apply cold pressures to the first race stint only.":"Apply cold pressures for this session only."):
        "Review the readings with both engineers.",{Panel::mind,Panel::politics});
}
} // namespace df::ui::driver_desk
