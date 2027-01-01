#include "audio_scene.hpp"

#include "weekend.hpp"

#include <algorithm>
#include <cmath>

namespace df {
namespace {

using Pair = std::pair<std::string_view, std::string_view>;
constexpr Pair strategies[] = {
    {"EXTEND", "SUGGEST STAY OUT."}, {"STAY OUT", "SUGGEST STAY OUT."}, {"OVERCUT", "SUGGEST OVERCUT."},
    {"UNDERCUT", "SUGGEST UNDERCUT."}, {"COVER", "SUGGEST BOX THIS LAP."}, {"BOX EARLY", "SUGGEST BOX EARLY."},
    {"WET TYRES", "SUGGEST WET TYRES."}, {"SLICKS", "SUGGEST SLICKS."},
    {"SAVE FUEL", "SUGGEST SAVE FUEL."}, {"BOX NOW", "SUGGEST BOX THIS LAP."}, {"MORE FUEL", "CHECK FUEL LOAD."},
};
constexpr Pair moods[] = {
    {"Settled", "BACK IN A RHYTHM."}, {"Confident", "I CAN HOLD THIS PACE."},
    {"Under pressure", "WORKING HARD HERE."}, {"Frustrated", "CANNOT FIND A RHYTHM."},
    {"Shaken", "THAT WAS CLOSE."}, {"Overwhelmed", "GIVE ME A MOMENT."}, {"Hesitant", "TAKING IT CAREFULLY."},
};
constexpr Pair fitness[] = {
    {"Heat stress", "TOO HOT IN HERE."}, {"Dehydration", "NEED A DRINK."}, {"Heavy arms", "ARMS FEEL HEAVY."},
    {"Heavy legs", "LEGS FEEL HEAVY."}, {"Neck strain", "NECK HURTS."}, {"Fatigue", "GETTING TIRED."},
    {"", "FEELING BETTER."},
};
constexpr Pair agreements[]={{"kept","I GOT THE PLACE BACK. THANK YOU."},{"broken","WE HAD A DEAL."}};
constexpr std::array<std::string_view, 3> pace{"SAVE FUEL.", "NORMAL PACE.", "PUSH NOW."};
constexpr std::array<std::string_view, 3> mixture{"LEAN MIX.", "NORMAL MIX.", "RICH MIX."};
constexpr std::array<std::string_view, 5> timed{"", "OUT LAP.", "FLYING LAP.", "SESSION COMPLETE.", "STOP THE CAR."};

std::string_view words(std::span<const Pair> lines, std::string_view key) {
    const auto match = std::ranges::find(lines, key, &Pair::first);
    return match == lines.end() ? std::string_view{} : match->second;
}

std::optional<RadioVoice> voice(const Weekend* weekend, std::size_t driver, bool strategist = false) {
    if (!weekend) return {};
    const auto& setup = weekend->spec().setup;
    if (!setup.is_object() || !setup.contains("office")) return {};
    const auto& office = setup["office"];
    if (strategist) {
        if (!office.contains("strategist")) return {};
        const auto& person = office["strategist"];
        unsigned uid = 40;
        for (unsigned char c : person.value("name", "")) uid += c;
        return RadioVoice{uid, person.value("tactics", 50), person.value("composure", 50)};
    }
    if (!office.contains("engineers") || office["engineers"].size() <= driver) return {};
    const auto& person = office["engineers"].at(driver);
    return RadioVoice{static_cast<unsigned>(person.value("uid", 0)), person.value("communication", 50),
                      person.value("composure", 50)};
}

std::string_view driverName(int number) { return number == 7 ? "SEVEN" : "EIGHT"; }
std::string teammateOrder(int number, bool returnPlace) {
    std::string line = returnPlace ? "GIVE " : "LET ";
    line += driverName(15 - number);
    line += returnPlace ? " THE PLACE BACK." : " THROUGH.";
    return line;
}

} // namespace

bool RaceAudio::finishAgreement(const Weekend& weekend,const std::array<unsigned,2>& before,
                                const std::shared_ptr<const RadioBank>& bank) {
    if (!weekend.complete() || !weekend.teamRadio() || radio_.channel()<0) return false;
    const auto& team=weekend.team();
    for (std::size_t i=0;i<before.size();++i) {
        if (team.agreementSerials()[i]==before[i]) continue;
        const int number=weekend.race().cars[i].number;
        if (radio_.channel()!=0 && radio_.channel()!=number) continue;
        const auto line=words(agreements,team.signal(i));
        if (line.empty()) continue;
        radio_.clear();
        radio_.address(number,"relationship",line,3,false,std::string(team.mind(i).mood()),RadioRole::driver);
        radio_.update(0,bank);
        return radio_.active()!=nullptr;
    }
    return false;
}

void RaceAudio::positionReport(const Race& race, std::size_t focus, const Weekend* weekend) {
    if (race.cars.empty() || radio_.channel() < 0) return;
    const int channel = radio_.channel();
    std::size_t index = std::min(focus, race.cars.size() - 1);
    const auto activeTeam = [&](const Car& car) {
        return (car.number == 7 || car.number == 8) && !car.finished && !car.retired;
    };
    if (channel != 0) {
        const auto found = std::ranges::find(race.cars, channel, &Car::number);
        if (found == race.cars.end() || !activeTeam(*found)) return;
        index = static_cast<std::size_t>(found - race.cars.begin());
    } else if (!activeTeam(race.cars[index])) {
        const auto found = std::ranges::find_if(race.cars, activeTeam);
        if (found == race.cars.end()) return;
        index = static_cast<std::size_t>(found - race.cars.begin());
    }
    const auto& car = race.cars[index];
    constexpr std::array<std::string_view, 6> positions{
        "POSITION ONE.", "POSITION TWO.", "POSITION THREE.", "POSITION FOUR.", "POSITION FIVE.", "POSITION SIX."
    };
    std::string_view message;
    if (weekend && weekend->report().run != Run::race && index < weekend->report().timing.size()
        && !weekend->report().timing[index].best) {
        const auto status = weekend->report().timing[index].state;
        message = car.invalidLaps ? "LAP INVALID." : status == ClockState::out ? "OUT LAP." : "FLYING LAP.";
    } else if (car.position > 0 && car.position <= static_cast<int>(positions.size())) {
        message = positions[static_cast<std::size_t>(car.position - 1)];
    }
    if (!message.empty()) {
        radio_.cancel(0, "check");
        radio_.address(car.number, "report", message, 3, false, {},
                        RadioRole::engineer, voice(weekend, index), 2.8);
    }
}

void RaceAudio::observeRadio(const Race& race, const Weekend* weekend, const LiveEvent& event) {
    using Kind = LiveEvent::Kind;
    const auto& car = race.cars[event.driver];
    const int number = car.number;
    if (event.kind == Kind::flag && event.text.starts_with("Green")) {
        radio_.address(0, "green", "GREEN FLAG.", 3, false, {}, RadioRole::engineer, {}, 1.4);
        return;
    }
    if (number != 7 && number != 8) return;
    const auto assigned = voice(weekend, event.driver);
    const auto say = [&](std::string_view topic, std::string_view line, int priority, double cooldown = 0.) {
        radio_.address(number, topic, line, priority, false, {}, RadioRole::engineer, assigned, 4, cooldown);
    };
    if (event.kind == Kind::impact && event.value > 4) {
        const std::string mood = weekend && weekend->team().enabled()
            ? std::string(weekend->team().mind(event.driver).mood()) : std::string{};
        radio_.address(number, "contact", "CONTACT.", 3, false, mood, RadioRole::driver, {}, 4, 12);
    } else if (event.kind == Kind::puncture) {
        say("tyres", "TYRES GONE.", 4);
    } else if (event.kind == Kind::warning && event.text.starts_with("Wrong tyres")) {
        say("box", "BOX THIS LAP.", 4);
    } else if (event.kind == Kind::penalty && event.text.starts_with("Black flag")) {
        say("box", "BOX THIS LAP.", 5);
    } else if (event.kind == Kind::radio) {
        if (event.text == "Fastest lap") say("lap", "FASTEST LAP.", 1, 15);
        if (event.text == "Return the borrowed place before the flag") say("order", teammateOrder(number, true), 4);
        if (event.text == "Swap complete, holding") say("order", "HOLD POSITION.", 3);
        if (event.text.starts_with("Suggest ") || event.text.starts_with("Strategy   ")) {
            const auto call = std::string_view(event.text).substr(event.text.find(' ') + 1);
            const auto name = call.substr(call.find_first_not_of(' ') == std::string_view::npos ? 0 : call.find_first_not_of(' '));
            if (const auto line = words(strategies, name); !line.empty()) {
                radio_.address(number, "strategy", line, 3, false, "Strategy", RadioRole::engineer,
                               voice(weekend, event.driver, true), 4, 12);
            }
        }
    }
}

void RaceAudio::observe(const Race& race, const Weekend* weekend, double seconds) {
    const bool timedRun = weekend && weekend->report().run != Run::race;
    const bool started = !timedRun && (weekend ? weekend->countdown() == 0 : race.elapsed > .01);
    const bool raining = race.environment() && race.environment()->rain >= .065;
    const bool wet = race.environment() && race.environment()->wet;
    if (seeded_) {
        if (started && !running_) {
            radio_.address(0, "green", "GREEN FLAG.", 3, false, {}, RadioRole::engineer, {}, 1.4);
            cheers_ = .93;
        }
        if (raining != raining_) {
            radio_.address(0, "rain", raining ? "RAIN COMING." : "RAIN EASING.", 2,
                           false, {}, RadioRole::engineer, {}, 4, 10);
        }
        if (wet != wet_) radio_.address(0, "weather", wet ? "WET TYRES." : "SLICKS.", 3);
    }
    running_ = started;
    raining_ = raining;
    wet_ = wet;
    for (std::size_t i = 0; i < std::min(race.cars.size(), entries_.size()); ++i) {
        const auto& car = race.cars[i];
        const auto& vehicle = race.vehicle(i);
        const auto& power = vehicle.engine.state;
        const int number = car.number;
        if (number != 7 && number != 8) continue;
        const auto assigned = voice(weekend, i);
        const auto say = [&](std::string_view topic, std::string_view line, int priority = 1,
                             bool reply = false, double ttl = 4, double cooldown = 0) {
            radio_.address(number, topic, line, priority, reply, {}, RadioRole::engineer, assigned, ttl, cooldown);
        };
        const auto driver = [&](std::string_view topic, std::string_view line, int priority,
                                std::string_view mood, double cooldown) {
            radio_.address(number, topic, line, priority, false, std::string(mood), RadioRole::driver, {}, 4, cooldown);
        };
        auto& last = entries_[i];
        const bool newlyDone = seeded_ && ((car.retired && !last.retired) || (car.finished && !last.finished));
        const auto* live = race.live();
        if (newlyDone && !timedRun) {
            radio_.cancelCar(number);
            const bool won = weekend ? weekend->report().winner == static_cast<int>(i) : car.position == 1;
            say("finish", car.retired ? "STOP THE CAR." : won ? "WE WIN." : "CHEQUERED FLAG.",
                car.retired ? 5 : 4);
            cheers_ = std::max(cheers_, won ? .96 : .65);
        }
        last.finished = car.finished;
        last.retired = car.retired;
        const bool hot = power.cooling.warning || power.cooling.protectedMode || power.oil.protectedMode;
        const bool injured = live && live->entries[i].health.urgent();
        const bool sliding = vehicle.wheels.state.aquaplaning;
        if (seeded_ && !car.finished && !car.retired) {
            if (hot != last.hot) say("temperature", hot ? "ENGINE HOT. EASE OFF." : "ENGINE COOL.", hot ? 4 : 2);
            if (injured && !last.injured) driver("damage", "CAR DAMAGED.", 4, {}, 8);
            if (sliding && !last.sliding) driver("water", "WATER ON TRACK.", 2, {}, 18);
            if (!timedRun && car.invalidLaps > last.invalid) say("lap", "LAP INVALID.", 1, false, 4, 10);
            if (!timedRun && car.lap != last.lap && race.lapCount() > 1 && car.lap == race.lapCount()) {
                say("lap", "FINAL LAP.", 2);
            }
        }
        last.hot = hot;
        last.injured = injured;
        last.sliding = sliding;
        last.invalid = car.invalidLaps;
        last.lap = car.lap;
        if (!weekend) continue;
        const auto& report = weekend->report();
        const auto& order = report.orders[i];
        const auto& timing = report.timing[i];
        const auto& mind = weekend->team().mind(i);
        const auto priorTactic = last.tactic;
        const auto tactic = static_cast<int>(order.tactic);
        const std::string_view signal = weekend->team().signal(i);
        const auto request = static_cast<int>(mind.call);
        const bool racing = !race.waiting(i) && !car.finished && !car.retired;
        const auto& pit = weekend->pits();
        const auto& visit = pit.visits[i];
        if (seeded_ && (racing || timedRun)) {
            if (order.pace != last.pace && (timedRun || !hot)) say("pace", pace.at(order.pace), 3, true);
            if (order.mixture != last.mixture && !timedRun) say("mixture", mixture.at(order.mixture), 3, true);
            if (tactic != priorTactic && signal != "loan" && signal != "return") {
                switch (order.tactic) {
                case drivers::Tactic::race: say("order", "FREE TO RACE.", 3, true); break;
                case drivers::Tactic::defend: say("order", "DEFEND POSITION.", 3, true); break;
                case drivers::Tactic::hold: say("order", "HOLD POSITION.", 3, true); break;
                case drivers::Tactic::yield: say("order", teammateOrder(number, false), 3, true); break;
                }
            }
            if (signal != last.sentiment && !signal.empty()) {
                constexpr Pair reports[] = {{"help", "I LET THEM THROUGH."}, {"talk", "WE CAN WORK TOGETHER."}, {"rival", "IT IS THEM AGAIN."},
                    {"clash", "CONTACT. TOO CLOSE."}};
                struct Reply { std::string_view signal, line, delivery; };
                constexpr Reply replies[] = {{"refuse_hold", "NO. I AM RACING.", "Frustrated"},
                    {"refuse_yield", "I AM STAYING AHEAD.", "Frustrated"},
                    {"loan", "COPY. I WILL MAKE ROOM.", "Hesitant"}, {"return", "I WILL GIVE IT BACK.", "Confident"}};
                if (const auto r = words(reports, signal); !r.empty()) driver("relationship", r, 2, mind.mood(), 10);
                if (const auto r = words(agreements, signal); !r.empty()) driver("relationship", r, 2, mind.mood(), 10);
                for (const auto& reply : replies) {
                    if (reply.signal != signal) continue;
                    std::string line = signal == "refuse_hold" ? "HOLD POSITION." : teammateOrder(number, signal == "return");
                    if (signal == "loan") line += " WE WILL SWAP BACK.";
                    const auto role = RadioRole::driver;
                    RadioCall acknowledgment{role, number, std::string(reply.line),
                                              2, 0, std::string(reply.delivery), {}};
                    radio_.say("order", {RadioRole::engineer, number, std::string(driverName(number)) + ", " + line,
                                         3, 0, {}, assigned}, std::move(acknowledgment));
                }
            }
            if (racing && request > 0 && request != last.request) {
                constexpr Pair advice[] = {{"YOU CAN DO THIS.", "Encouraging"}, {"BREATHE. TAKE YOUR TIME.", "Reassuring"},
                    {"PICK UP THE PACE.", "Firm"}, {"STAY FOCUSED.", "Firm"}, {"BRING IT HOME.", "Reassuring"}};
                const auto& [line, delivery] = advice[static_cast<std::size_t>(request - 1)];
                const auto words = mind.reluctant ? "UH. I WILL TRY." : "UNDERSTOOD.";
                radio_.say("advice", {RadioRole::engineer, number, std::string(driverName(number)) + ", " + std::string(line),
                                       3, 0, std::string(delivery), assigned},
                           RadioCall{RadioRole::driver, number, words, 2, 0, std::string(mind.mood()), {}});
            }
        }
        last.pace = order.pace;
        last.mixture = order.mixture;
        last.tactic = tactic;
        last.sentiment = signal;
        last.request = request;
        if (timedRun) {
            if (seeded_ && static_cast<int>(timing.state) != last.timed) {
                const auto line = timed.at(static_cast<int>(timing.state));
                if (!line.empty()) say("session", line, 2);
            } else if (seeded_ && timing.state == ClockState::fly && timing.laps.size() > last.timedLaps) {
                say("lap", timing.laps.back() ? "GOOD LAP." : "LAP INVALID.");
            }
            last.timed = static_cast<int>(timing.state);
            last.timedLaps = timing.laps.size();
        } else if (racing) {
            using Phase = PitVisit::Phase;
            const int phase = visit ? static_cast<int>(visit->phase) : -1;
            if (seeded_ && phase != last.pit) {
                radio_.cancel(number, "crew");
                if (visit) radio_.cancel(number, "box");
                const auto crew = [&](std::string_view line, int priority, double ttl = 4) {
                    radio_.address(number, "crew", line, priority, false, {}, RadioRole::crew, {}, ttl);
                };
                if (phase == static_cast<int>(Phase::approach)) crew("PIT CREW READY.", 4);
                if (phase == static_cast<int>(Phase::queue) || phase == static_cast<int>(Phase::merge)) crew("HOLD.", 5);
                if (phase == static_cast<int>(Phase::leave)) crew("GO, GO, GO.", 5, 1.1);
                if (phase == -1 && last.pit >= 0) crew("PIT EXIT CLEAR.", 4, 1.5);
            }
            last.pit = phase;
            const bool box = started && race.elapsed >= 1.25 && !visit && !pit.plans[i].empty()
                && pit.plans[i].front().lap <= car.lap;
            if (box && !last.box) {
                radio_.say("box", {RadioRole::engineer, number, std::string(driverName(number)) + ", BOX THIS LAP.",
                                   4, 0, {}, assigned},
                           RadioCall{RadioRole::driver, number, "COPY. BOX THIS LAP.", 3, 0, {}, {}});
            } else if (!box && last.box) radio_.cancel(number, "box");
            last.box = box;
            const int tyreNotice = (live && live->entries[i].health.puncture >= 0) ? 2
                : tyreWarning(vehicle, live && live->settings.reliability != Reliability::off) ? 1 : 0;
            const int fuelNotice = power.fuel < .30 ? 2 : power.fuel < .70 ? 1 : 0;
            if (tyreNotice && tyreNotice != last.warnedTyres) say("tyres", tyreNotice == 2 ? "TYRES GONE." : "TYRES FADING.", 3);
            if (fuelNotice && fuelNotice != last.warnedFuel) say("fuel", fuelNotice == 2 ? "FUEL CRITICAL." : "SAVE FUEL.", 4);
            last.warnedTyres = tyreNotice;
            last.warnedFuel = fuelNotice;
        }
        if (racing && !visit) {
            const auto physical = weekend->condition(i).fault();
            if (physical != last.condition) {
                const auto line = words(fitness, physical);
                if (seeded_ && !line.empty()) driver("condition", line, 2, mind.mood(), 16);
                last.condition = physical;
            }
            const auto mood = mind.mood();
            if (last.moodCandidate != mood) {
                last.moodCandidate = mood;
                last.moodAge = 0;
            }
            last.moodAge += seconds;
            if (last.moodAge >= 2.5 && last.mood != mood) {
                const auto line = words(moods, mood);
                if (!last.mood.empty() && !line.empty()) driver("mood", line, 1, mood, 18);
                last.mood = mood;
            }
        }
    }
    seeded_ = true;
}

} // namespace df
