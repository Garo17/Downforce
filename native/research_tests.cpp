#include "research.hpp"
#include "research_rng.hpp"
#include "research_senses.hpp"
#include "research_recovery.hpp"

#include <iostream>

namespace {
using namespace df;
using namespace df::research;
namespace fs = std::filesystem;

void check(bool ok, const char* message)
{
    if (!ok) throw std::runtime_error(message);
}

template<class F> void rejects(F&& action)
{
    try { action(); }
    catch (const std::exception&) { return; }
    throw std::runtime_error("Invalid research data was accepted.");
}

void streams()
{
    EvolutionStream startingGrid(570380);
    check(startingGrid.next64() == 4694059446569024338ull && startingGrid.next64() == 17370119065359862930ull,
          "PCG64 seed or draw changed.");
    EvolutionStream ease(94503);
    float draw = 0.f;
    for (int i = 0; i < 58814; ++i) draw = ease.normal<float>();
    check(draw == .46899784f && ease.normal<float>() == .6260876f,
          "Research float draws must preserve the ziggurat boundary on G375.");
    const auto race = schedule(380);
    check(race.seed == 570380 && race.grid.front() == 16 && race.grid.back() == 19 && race.callLap[0] == 1,
          "G380 starting conditions changed.");
    check(Case::from(Json::parse(race.json().dump())).json() == race.json(),"Research race case round trip failed.");
}

RaceResult raceFixture(const Case& conditions, bool finishes)
{
    RaceResult race;
    race.raceCase = conditions;
    race.ticks = race.collisionChecks = 120;
    for (int slot = 0; slot < driversCount; ++slot) {
        const int index = conditions.grid[slot]-7;
        auto& d = race.drivers[index];
        d.number = index+7;
        d.slot = slot+1;
        d.delay = 17;
        if (finishes) {
            d.finish = 600.+index;
            d.laps = {125.,119.,119.,119.,118.+index};
            d.distance = courseMetres*lapCount;
            d.pit.attempts = d.pit.entered = d.pit.stops = d.pit.rejoined = 1;
            d.pit.detail["visits"] = Json::array({Json::object({{"completed",true},{"start",300.},{"end",307.},
                {"service_ticks",840},{"wear_after",0.},{"along",.3},{"across",.2},{"heading",.01}})});
        }
    }
    race.classify();
    return race;
}

void scoring()
{
    auto first = raceFixture(schedule(380),true);
    auto second = first;
    for (auto& d : second.drivers) *d.finish -= 1.5;
    first.verify();
    second.verify();
    auto choice = select(first,second);
    check(choice.winner == 5 && choice.rule == "pace" && choice.matched == 26 && choice.gain == .30,
          "The matched pace decision changed.");
    second.contacts = 1;
    choice = select(first,second);
    check(choice.rule == "classification","A faster field with extra contacts cannot be selected by pace.");
    second = first;
    second.drivers.back().pit.rejoined = 0;
    second.classify();
    check(select(first,second).winner == 0 && second.drivers.back().classifiedPosition == 0,
          "A finish without a completed pit rejoin classified.");
    auto document = first.json("fixture","test");
    check(RaceResult::from(document).drivers.front().classifiedPosition == 1,"Research race result round trip failed.");
    document["collision_checks"] = 0;
    rejects([&] { RaceResult::from(document); });
}

void threeLapScoring()
{
    raceRules = threeLapRules;
    auto race = raceFixture(shuffledPair(551,1).conditions,true);
    for (auto& driver : race.drivers) {
        driver.laps = {105.,100.,100.+driver.number};
        driver.finish = 305.+driver.number;
        driver.distance = 3.*courseMetres;
        if (driver.number != 8) driver.pit = {};
    }
    race.classify();
    race.verify();
    const auto scenario = race.raceCase.json();
    check(!scenario.at("required").as_bool() && savedRules(scenario).laps == 3 &&
          race.drivers[0].classifiedPosition == 1 && race.drivers[1].classifiedPosition == 2,
          "Optional stops must allow both a no-stop winner and a driver who pitted.");
    const auto scoring = TrainingScoring::distanceAndPosition;
    auto partial = race.drivers[0];
    partial.finish.reset(); partial.classifiedPosition = 0; partial.distance = courseMetres*1.5;
    check(trainingScore(race.drivers[0],scoring) == 200. && trainingScore(partial,scoring) == 50.,
          "Three-lap distance or placing points changed.");
    raceRules = fiveLapRules;
    rejects([&] { Case::from(scenario); });
}

void distanceAndPositionScoring()
{
    constexpr auto scoring = TrainingScoring::distanceAndPosition;
    constexpr double raceDistance = courseMetres*lapCount;
    const auto conditions = schedule(413);
    const auto finishers = raceFixture(conditions,true);
    check(trainingScore(finishers.drivers.front(),scoring) == 200. &&
          trainingScore(finishers.drivers[1],scoring) == 196. &&
          trainingScore(finishers.drivers.back(),scoring) == 100. &&
          totals(finishers,scoring).at("average_merit").as_number() == 150.,
          "The classified field must score distance and position on a 0–100 scale each.");

    const auto incumbent = raceFixture(conditions,false);
    auto challenger = incumbent;
    auto& partial = challenger.drivers.front();
    partial.distance = .6*raceDistance;
    partial.cost = 75.;
    partial.bonus = 5.;
    partial.crash = true;
    const auto choice = select(incumbent,challenger,scoring);
    check(trainingScore(partial,scoring) == 60. && choice.drivers.front() == 5 && !choice.winner,
          "Only distance can score for an unclassified driver, including one who crashes.");
    partial.distance = -1.;
    check(trainingScore(partial,scoring) == 0., "Reverse progress must score at least zero.");
    partial.distance = raceDistance+1.;
    check(trainingScore(partial,scoring) == 100., "Distance points must stop at the scheduled race distance.");

    auto faster = finishers;
    for (auto& d : faster.drivers) *d.finish -= 2.;
    const auto tiedDrivers = select(finishers,faster,scoring);
    check(!tiedDrivers.winner && std::ranges::all_of(tiedDrivers.drivers,[](int arm) { return arm == 0; }),
          "Each incumbent net must keep a tied score regardless of elapsed time.");
}

void judge()
{
    const auto conditions = schedule(380);
    const std::vector<Node> nodes(courseMetres);
    drivers::Road road(nodes,nullptr);
    Actor::Grid field{};
    Actor::PitBoard pits{};
    Actor::Order order{};
    for (int slot = 0; slot < driversCount; ++slot) {
        const int index = order[slot] = conditions.grid[slot]-7;
        field[index].progress = -slot * 9.;
        field[index].motion.x = field[index].progress;
        field[index].motion.speed = 20.;
    }
    Judge score(conditions,road);
    const int leader = order[0], follower = order[1], a = order[12], b = order[13];
    for (unsigned tick = 0; tick < 700; ++tick) {
        if (tick == 4) {
            field[follower].progress = field[leader].progress + 5.;
            field[follower].motion.x = field[follower].progress;
            std::swap(order[0],order[1]);
        }
        score.observe(tick,field,pits,order);
        if (tick == 20) check(score.contact(tick+1,a,b),"First physical contact was omitted.");
        if (tick == 21) check(!score.contact(tick+1,a,b),"Continuous physical contact was counted twice.");
        if (tick == 25) score.incident(tick+1,a,"wall",5.);
    }
    auto result = raceFixture(conditions,true);
    score.apply(result);
    check(result.contacts == 1 && result.drivers[a].contacts == 1 && result.drivers[b].contacts == 1 &&
          result.drivers[a].cost == 7. && result.drivers[b].cost == 2.,"Research contact and wall ranking costs changed.");
    check(result.drivers[follower].bonus == 2. && result.detail.at("passes").get<unsigned>() == 1,
          "A clean first-lap pass requires one sustained award.");
}

void trafficInputs()
{
    drivers::Road road(std::vector<Node>(courseMetres),nullptr);
    for (int i = 0; i < courseMetres; ++i) road.points[i] = {double(i),0.,1.,0.,7.,7.};
    const sensing::Course course(road,[](double,double,double) { return false; });
    sensing::Frame frame;
    for (auto& car : frame.cars) {
        car.removed = true;
        car.progress = 900.;
    }
    auto put = [&](int i,double position,double heading,double forward,double sideways) -> Observation& {
        auto& car = frame.cars[i];
        car.removed = false;
        car.progress = car.motion.x = position;
        car.motion.heading = heading;
        car.motion.vx = car.motion.speed = forward;
        car.motion.vy = sideways;
        return car;
    };
    put(0,200.,0.,30.,0.);
    put(1,220.,std::numbers::pi/2.,12.,0.).damaged = true;
    auto& rear = put(2,190.,0.,0.,4.);
    auto& wreck = put(3,240.,-std::numbers::pi/2.,0.,0.);
    wreck.engineOff = wreck.crashed = true;
    frame.cars[4].engineOff = true;
    frame.cars[4].motion.x = 201.; // A removed car is not an obstacle.
    frame.sort();

    MemoryTraffic memory{};
    RacecraftTraffic craft{};
    sensing::Context memoryContext, craftContext;
    sensing::memoryFeatures(course,frame,memoryContext,0,0,17,0.,0.,0.,&memory);
    sensing::racecraftFeatures(course,frame,craftContext,0,0,0,.1,6,&craft);
    check(memory[1] == 1.f && memory[5] == 1.f && std::abs(memory[6]) < .0001f &&
          craft[1] == 1.f && craft[5] == 1.f && std::abs(craft[6]) < .0001f,
          "Both nets need the monitored front car's damage and heading relative to the ego car.");
    check(memory[7] == 1.f && memory[10] == 0.f,
          "A car moving sideways must not be reported as stationary.");
    check(memory[30] == 1.f && memory[31] == 1.f && memory[32] == 1.f &&
          craft[30] == 1.f && craft[31] == 1.f && craft[32] == 1.f,
          "The second car ahead needs independent engine-off, stationary and crash signals.");
    const auto distanceMatches = [](float value) { return std::abs(value-.84f) < .0001f; };
    check(distanceMatches(memory[memory.size()-2]) && distanceMatches(memory.back()) &&
          distanceMatches(craft[craft.size()-2]) && distanceMatches(craft.back()),
          "Both nets need range and forward distance to the nearest car that remains an obstacle.");

    rear.motion.vy = 0.;
    wreck.removed = true;
    frame.sort();
    sensing::memoryFeatures(course,frame,memoryContext,0,4,17,0.,0.,0.,&memory);
    check(memory[9] == 0.f && memory[10] == 1.f && memory[memory.size()-2] == 0.f && memory.back() == 0.f,
          "A normal stopped car should be stationary without counting as a disabled car.");

    // Clear the entire queue, keeping its last positions in the snapshots.
    for (int i=1;i<driversCount;++i) frame.cars[i].removed=true;
    frame.sort();
    check(frame.ahead[0]==0 && frame.behind[0]==0,"A lone runner has no physical neighbours.");
    auto rows=sensing::racecraftFeatures(course,frame,craftContext,0,8,0,.1,6,&craft);
    check(rows[24]==0.f && rows[9]==1.f,"A cleared road must have no stationary or front obstacle.");
    sensing::memoryFeatures(course,frame,memoryContext,0,8,17,0.,0.,0.,&memory);
    check(std::ranges::all_of(memory,[](float f){return f==0.f;}),"Removed bodies leaked into memory.");
    auto& ego=put(0,200.,0.,0.,0.);
    put(3,214.,0.,0.,0.);
    frame.sort();
    check(frame.ahead[0]==3 && frame.behind[0]==3,"A stopped physical wreck must remain visible.");
    sensing::Recovery recovery;
    double checkPedal=1.,target=0.;
    recovery.manoeuvre(course,frame,0,{},checkPedal,target);
    check(target>2. && checkPedal<.2,"A slow car needs steering and forward motion into an open lane.");
    ego.progress=215.;
    ego.motion.x=215.;
    ego.motion.y=3.;
    target=0.;
    recovery.manoeuvre(course,frame,0,{},checkPedal,target);
    check(target>2.,"Keep the passing line while the rear of the car is alongside the obstacle.");
    ego.progress=200.;
    ego.motion.x=200.;
    ego.motion.y=0.;
    ego.motion.speed=ego.motion.vx=16.;
    target=0.;
    recovery.manoeuvre(course,frame,0,{},checkPedal,target);
    check(target>1.,"Begin turning while there is still room to pass.");
    ego.motion.speed=ego.motion.vx=0.;
    put(4,214.,0.,0.,0.).motion.y=3.;
    put(5,214.,0.,0.,0.).motion.y=-3.;
    target=0.;checkPedal=1.;
    recovery.manoeuvre(course,frame,0,{},checkPedal,target);
    check(target==0. && checkPedal==1.,"Never release following pressure into a blocked road.");
    Input control;
    ego.lastWallTick=180;
    put(1,193.,0.,0.,0.);
    check(!recovery.wall(180,course,frame,0,0,1,control),"Do not back into traffic.");
    frame.cars[1].removed=true;
    check(recovery.wall(180,course,frame,0,0,1,control) && control.requestedGear==-1 && !control.gas,
          "Wall recovery must select reverse before applying power.");
    check(recovery.wall(205,course,frame,0,0,-1,control) && control.gas>0.,"Reverse needs drive torque.");
    ego.motion.x-=2.;
    check(recovery.wall(260,course,frame,0,0,-1,control) && control.requestedGear==1 && !control.gas,
          "Wall recovery must end in first gear at rest.");
    check(!recovery.wall(280,course,frame,0,0,1,control),"Prevent repeated reverse requests.");

    sensing::Recovery adaptive;
    std::array<float,128> recurrent{};
    auto weights=initialReverse;
    auto decide=[&](int t,int gear) {
        return adaptive.reverse(t,course,frame,0,0,gear,recurrent,weights,control);
    };
    ego.lastWallTick=-1;
    ego.motion.x=200.;
    check(!decide(200,1),"Never reverse on an empty stretch.");
    put(3,206.,0.,0.,0.);
    weights[0]=-10.f;
    check(!decide(204,1),"A network must be able to decline reverse.");
    weights=initialReverse;
    frame.cars[1].removed=false;
    check(!decide(208,1),"Rear traffic must veto neural reverse.");
    frame.cars[1].removed=true;
    ego.motion.vx=3.;
    check(!decide(212,1),"Never request reverse at speed.");
    ego.motion.vx=0.;
    check(decide(216,1) && control.requestedGear==-1 && !control.gas,"Select reverse for a blocked nose.");
    recurrent[0]=1.f;
    weights[2*reverseWidth+8]=.42f;
    check(decide(220,-1) && control.gas>.2 && control.steer>.4,"Use reverse throttle and recurrent steering.");
    frame.cars[1].removed=false;
    ego.motion.vx=-1.;
    check(decide(224,-1) && !control.gas && control.brake && !control.requestedGear,"Brake for new rear traffic.");
    ego.motion.vx=0.;
    check(decide(228,-1) && control.requestedGear==1,"Select first after stopping.");
    check(!decide(232,1),"Observe the reverse cooldown.");
    frame.cars[1].removed=true;
    check(decide(1500,1) && control.requestedGear==-1,"A persistent obstruction allows a later retry.");
    frame.cars[3].removed=true;
    check(decide(1504,-1) && control.requestedGear==1 && !control.gas,"A cleared road must end reverse.");
    put(3,205.,0.,0.,0.);
    frame.cars[4].removed=frame.cars[5].removed=true;
    ego.motion.y=2.7;
    adaptive.side=1;
    adaptive.obstacle=3;
    checkPedal=1.;
    adaptive.manoeuvre(course,frame,0,{},checkPedal,target);
    check(checkPedal<.2,"A repositioned driver should be able to pull alongside a cleared nose.");
    ego.motion.y=0.;
    adaptive.trackMotion(0,200.,0.);
    adaptive.trackMotion(1190,200.2,0.);
    check(adaptive.stranded(1200,0),"Jitter cannot extend a stopped car's timeout.");
    adaptive.trackMotion(1192,198.,0.);
    check(!adaptive.stranded(1200,0) && adaptive.stranded(1672,0),"Actual recovery earns a bounded grace period.");
    adaptive.trackMotion(2390,200.,0.);
    check(adaptive.stranded(2400,0) && !adaptive.stranded(2400,2100),"Oscillation cannot reset the hard cap.");
}

void archives(const fs::path& seedDirectory,const fs::path& series)
{
    auto seed = Checkpoint::load(seedDirectory/"GRID");
    auto mixed = Checkpoint::load(seedDirectory/"Mixed");
    check(seed.hash() == "8897c60b603c3fb79124df1839bf29409935adf7b64bc5926a1e10cedf457967" &&
          seed.hash() == mixed.hash(),"G373 founder digest changed.");
    {
        auto invalid = seed.model->archive();
        invalid.at("wi").shape.back() = 124;
        rejects([&] { Model incompatible(std::move(invalid)); });
    }
    for (unsigned g = 374; g <= 380; ++g) {
        const auto path = series/("Gen"+std::to_string(g));
        const auto selection = read_json(path/"selection.json");
        const auto conditions = schedule(g);
        check(conditions.json() == Case::from(selection.at("case")).json(),"Recorded starting conditions differ.");
        const auto a = Checkpoint::load(path/"P0"), b = Checkpoint::load(path/"P5");
        const auto resultFile = std::to_string(conditions.seed)+".json";
        const auto first = RaceResult::from(read_json(path/"P0"/resultFile));
        const auto second = RaceResult::from(read_json(path/"P5"/resultFile));
        const auto actual = select(first,second);
        check(actual.winner == selection.at("winner").get<int>() &&
              actual.comparison() == selection.at("comparison"),"Recorded field selection differs.");
        std::array<int,driversCount> choices{};
        for (int i = 0; i < driversCount; ++i) {
            check(actual.drivers[i] == selection.at("driver_choices").at(i).get<int>(),"Recorded driver selection differs.");
            choices[i] = actual.drivers[i] == 5;
        }
        const auto mutated = challenger(*mixed.model,g);
        // Driver hashes include every stored tensor and all shared parameters.
        check(mutated->identities() == b.model->identities(),"Recorded challenger weights differ.");
        mixed = Checkpoint::load(path/"Mixed");
        check(mix(*a.model,*b.model,choices)->identities() == mixed.model->identities(),"Recorded driver mix differs.");
        const auto grid = Checkpoint::load(path/"GRID");
        check(grid.hash() == selection.at("grid").as_string(),"Recorded selected grid digest differs.");
        std::cout << "G" << g << " matched archived case, challengers and selection\n";
    }
}

void resume(const fs::path& seed,const fs::path& sandbox)
{
    check(!fs::exists(sandbox) || fs::is_empty(sandbox),"Provide an empty research test directory.");
    TrainingOptions options{sandbox,seed,381,1,"isolated-checkpoint-fixture",false,{}};
    const auto empty=df::research::status(sandbox,seed);
    check(!empty.at("configured").as_bool() && empty.at("generation").as_integer()==380,
          "Unconfigured directory reported the wrong seed generation.");
    const auto original = withTrafficInputs(Checkpoint::load(seed/"GRID").model)->identities();
    std::vector<std::pair<unsigned,int>> completedRaces;
    const auto scoredRace = [&](const std::shared_ptr<const Model>& weights, const Case& race) {
        const bool isChallenger = weights->identities() != original;
        completedRaces.emplace_back(race.seed,isChallenger ? 5 : 0);
        auto result = raceFixture(race,false);
        const bool firstRound = race.seed == shuffledPair(381,1).conditions.seed;
        result.drivers.front().distance = courseMetres*(firstRound ? (isChallenger ? 0. : 4.5)
                                                                   : (isChallenger ? 1.5 : 1.));
        return result;
    };
    int calls = 0;
    rejects([&] {
        train(options,[&](auto weights,const auto& race) {
            if (++calls == 2) throw std::runtime_error("Interrupted after the first race was saved.");
            return scoredRace(weights,race);
        });
    });
    check(calls == 2 && df::research::status(sandbox).at("completed_races").as_integer() == 1,
          "Interrupted research run did not preserve its completed race.");
    options.seed=seed.parent_path()/"Gen379";
    rejects([&]{df::research::status(sandbox,options.seed);});
    rejects([&]{train(options,[&](auto,const auto& race){++calls;return raceFixture(race,false);});});
    check(calls==2,"An unrelated seed started another evaluation.");
    options.seed.clear();
    const auto report = train(options,[&](auto weights,const auto& race) {
        ++calls;
        return scoredRace(weights,race);
    });
    check(calls == 2*trainingRounds+1 && report.at("generation").as_integer() == 381,
          "Research resume did not reuse the completed race.");
    std::vector<std::pair<unsigned,int>> expectedRaces;
    for (int round = 1; round <= trainingRounds; ++round) {
        const auto pair = shuffledPair(381,round);
        for (auto arm : pair.order) expectedRaces.emplace_back(pair.conditions.seed,arm);
    }
    check(completedRaces == expectedRaces,"The three shared starts and seed-drawn race orders must survive resume.");
    const auto& selection = report.at("latest_selection");
    const auto generation = sandbox/"Series"/"Gen381";
    const auto grid = verifiedMixedGrid(generation,selection);
    const auto incumbent = Checkpoint::load(generation/"P0");
    const auto challenger = Checkpoint::load(generation/"P5");
    for (const auto* key : {"wi_traffic","rc_w1_traffic"}) {
        const auto nonzero = [](float value) { return value != 0.f; };
        check(!std::ranges::any_of(incumbent.model->floats(key),nonzero) &&
              std::ranges::any_of(challenger.model->floats(key),nonzero) &&
              std::ranges::any_of(grid.model->floats(key,0),nonzero),
              "New traffic weights must start neutral and evolve with the selected driver.");
    }
    const auto& models = grid.lineage.at("models");
    check(selection.at("driver_choices").at(0) == Json(5) && selection.at("driver_choices").at(1) == Json(0) &&
          models.at(0) == challenger.lineage.at("models").at(0) && models.at(1) == incumbent.lineage.at("models").at(1),
          "Winning two rounds must take precedence over the sum of the three race scores.");
    const auto final = train(options,[&](auto,const auto&) -> RaceResult {
        throw std::runtime_error("A completed generation should not simulate again.");
    });
    check(final.at("generation").as_integer() == 381 && fs::exists(sandbox/"Generations.csv") &&
          fs::exists(sandbox/"Driver statistics.csv"),"Research result reports were not regenerated.");
    options.through = 382;
    train(options,[&](auto,const auto& race) { return raceFixture(race,false); });
    check(Checkpoint::load(sandbox/"Series"/"Gen382"/"P0").hash() == grid.hash(),
          "The mixed grid must be the next generation's incumbent.");
}

} // namespace

int main(int argc,char** argv) try {
    if (argc != 1 && argc != 3 && argc != 4) throw std::invalid_argument("research-tests [G373-directory continuation-Series [empty-resume-test-directory]]");
    streams();
    scoring();
    distanceAndPositionScoring();
    threeLapScoring();
    judge();
    trafficInputs();
    if (argc >= 3) archives(argv[1],argv[2]);
    if (argc == 4) resume(fs::path(argv[2])/"Gen380",argv[3]);
    std::cout << "Five-lap research checks passed.\n";
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
