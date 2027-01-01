#include "office_driver.hpp"
#include "office_internal.hpp"

namespace df::office {
using detail::unit;

DriverMind::Traits DriverMind::Traits::from(std::string_view name,double attack) {
    RandomStream random("GP1 temperament "+std::string(name));
    return {random.uniform(.26,.94),attack,random.uniform(.22,.94),random.uniform(.22,.94),random.uniform(.22,.94),random.uniform(.22,.94)};
}

double DriverMind::uptake() const { return reluctant ? .38 : .65+.35*traits.discipline; }

std::string_view DriverMind::mood() const {
    if (shock>=.38) return "Shaken";
    if (pressure>=.87 || strain>=.71) return "Overwhelmed";
    if (frustration>=.54) return "Frustrated";
    if (pressure>=.56) return "Under pressure";
    if (confidence<.39 || morale<.32) return "Hesitant";
    return confidence>=.71 ? "Confident" : "Settled";
}

void DriverMind::assess() {
    const auto stress=pressure*(1.18-.47*traits.composure)+.38*frustration+.47*shock+.38*(.60-confidence)+.22*(.60-morale);
    strain=unit((stress-.48)*1.55);
    if (call==RadioCall::focus) strain*=1.-.58*uptake();
    const auto intent=.42*traits.aggression+.30*traits.bravery+.28*confidence+.30*frustration-.46*shock-.23*strain*(1-traits.bravery);
    const auto shift=call==RadioCall::press ? .36 : call==RadioCall::calm ? -.17 : call==RadioCall::focus ? -.06 : call==RadioCall::home ? -.58 : 0.;
    commitment=unit(intent+shift*uptake());
    style=commitment<.36 ? 0 : commitment>.76 ? 2 : 1;
    const auto caution=call==RadioCall::home ? .048*uptake() : 0.;
    paceFactor=1.-caution-.041*strain-.038*shock-.05*std::max(0.,.48-confidence);
}

void DriverMind::speak(RadioCall radio,double trust) {
    call=radio;
    if (radio==RadioCall::quiet) {
        remaining=0.;
        reluctant=false;
    } else {
        remaining=45.;
        cooldown=12.;
        const auto conflict=(radio==RadioCall::press && (pressure>.68 || shock>.3)) ||
            ((radio==RadioCall::home || radio==RadioCall::calm) && frustration>.55);
        const auto willingness=.60*traits.discipline+.40*morale+.55*(trust-.62);
        reluctant=willingness<(conflict ? .66 : .28);
        morale=unit(morale+(reluctant ? -.035 : .01));
    }
    assess();
}

void DriverMind::incident(double severity) {
    if (incidentWait && (severity<.7 || !nearMiss)) return;
    incidentWait=6.;
    nearMiss=severity<.7;
    shock=unit(shock+severity*(.92-.37*traits.resilience));
    confidence=unit(confidence-.23*severity);
    pressure=unit(pressure+.29*severity);
    assess();
}

void DriverMind::lap(bool valid,bool best) {
    if (!valid) {
        incident(.75);
        return;
    }
    confidence=unit(confidence+(best ? .046 : .018)*(1.-shock));
    frustration*=.8;
    shock*=.7;
    assess();
}

void DriverMind::sample(double load,bool blocked) {
    cooldown=std::max(0.,cooldown-.5);
    incidentWait=std::max(0.,incidentWait-.5);
    shock*=1.-(.009+.020*traits.resilience);
    frustration=unit(frustration+(blocked ? .028*(1.-traits.patience) : -.009));
    auto target=load+.19*frustration+.40*shock+.17*(.6-morale);
    if (remaining) {
        const auto strength=uptake();
        switch (call) {
        case RadioCall::calm:
            target-=.39*strength;
            frustration=std::max(0.,frustration-.018*strength);
            break;
        case RadioCall::focus: frustration=std::max(0.,frustration-.013*strength); break;
        case RadioCall::encourage:
            confidence+=std::max(0.,.76-confidence)*.018*strength;
            shock*=1.-.016*strength;
            break;
        case RadioCall::press: target+=.27*strength; break;
        case RadioCall::home: target-=.22*strength; break;
        case RadioCall::quiet: break;
        }
        remaining-=.5;
        if (remaining<=0.) speak(RadioCall::quiet,.62);
    }
    pressure+=(unit(target*(1.19-.31*traits.composure))-pressure)*.048;
    confidence+=(.42+.30*morale-confidence)*(.001+.002*traits.resilience);
    assess();
}

Input DriverMind::controls(Input input,unsigned ticks,double fatigue) const {
    const auto load=std::min(1.,strain*(1.+.65*fatigue));
    const auto wave=std::sin(ticks*.035+traits.bravery*6.);
    input.brake*=1.-load*.095*(.5+.5*wave);
    if (input.brake<.05 && input.gas>.05) input.gas=unit(input.gas+load*(commitment-.55)*(.12+.10*wave));
    input.steer=std::clamp(input.steer+load*.022*wave,-1.,1.);
    return input;
}

void DriverBond::clean(bool teammates) {
    ++battles;
    rivalry=unit(rivalry+(teammates ? .045 : .12));
    respect=unit(respect+(teammates ? .065 : .03));
}

void DriverBond::contact() {
    ++clashes;
    rivalry=unit(rivalry+.27);
    respect=unit(respect-.21);
}

void DriverBond::cooperate() {
    ++assists;
    respect=unit(respect+.09);
    rivalry=unit(rivalry-.10);
}

DriverBond DriverBond::load(const Json& data) {
    return {data["respect"].as_number(),data["rivalry"].as_number(),data["battles"].get<int>(),data["clashes"].get<int>(),data["assists"].get<int>()};
}

Json DriverBond::save() const {
    return Json::object({{"respect",respect},{"rivalry",rivalry},{"battles",battles},{"clashes",clashes},{"assists",assists}});
}

} // namespace df::office
