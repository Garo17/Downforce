#include "arrays.hpp"
#include "circuits_1989.hpp"
#include "circuit_period.hpp"
#include "journal.hpp"
#include "rescue.hpp"
#include "suzuka_pit.hpp"

#include <algorithm>
#include <cmath>
#include <iostream>

namespace {
using namespace df;
using namespace df::career;
namespace fs=std::filesystem;

void check(bool condition,std::string_view problem) {
    if (!condition) throw std::runtime_error(std::string(problem));
}

void rejects(const auto& action,std::string_view reason) {
    try { action(); }
    catch (const std::runtime_error& error) {
        check(std::string_view(error.what()).find(reason)!=std::string_view::npos,error.what());
        return;
    }
    throw std::runtime_error("Expected rejection: "+std::string(reason));
}

void registerTeam(Career& book) {
    for (int seat=0;seat<2;++seat) {
        const auto roster=book.roster();
        if (std::ranges::any_of(roster,[&](const Driver& person){ return person.seat==seat; })) continue;
        const auto driver=std::ranges::find_if(roster,[](const Driver& person){ return !person.seat; });
        check(driver!=roster.end(),"No available driver for the fixture.");
        const auto terms=book.quote(seat,driver->id,driver->asking,0,1);
        check(book.sign(seat,driver->id,terms.counter,0,1).accepted,"The fixture could not register a driver.");
    }
    book.registerSeason();
}

void classify(Career& book,bool inquiry=false) {
    const auto spec=*book.nextSession();
    Classification result;
    result.laps.fill(spec.laps);
    result.clocks=6600;
    result.qualified=spec.qualifyingRequired;
    for (std::size_t i=0;i<gridSize;++i) {
        result.finish[i]=50.+double(i);
        if (result.qualified) result.qualifying[i]=48.+double(i);
    }
    if (inquiry) {
        check(spec.track=="Goldstone","Expected the Goldstone season opener.");
        result.archive=Json::parse(R"({"trackLengthM":1050,"safetyInquiry":true,"raceControl":{
            "reports":[{"car":5,"when":2.0,"speed":42.0,"severity":1.0,"site":"front",
                        "medical":3,"recovery":55}],"minutes":8,"disputes":0,"conceded":0,
            "boycotts":[],"withdrawn":[],"protection":1,"facilities":0,"interventions":[]}})");
        result.finish[5].reset();
        result.reasons[5]="Medical stop";
        result.laps[5]=0;
    }
    book.submit(spec,result);
}

Career seasonEnd(Config config) {
    auto settings=defaultsFor(Mode::GP1);
    settings.seed=23198;
    settings.laps=1;
    settings.weather="dry";
    settings.reliability="off";
    auto book=Career::create(settings,config);
    while (!book.founded()) classify(book);
    registerTeam(book);
    classify(book,true);
    while (!book.complete()) classify(book);
    return book;
}

const Json& promoter(const Career& book,std::string_view stem="Goldstone") {
    return book.campaign()["venues"]["operators"][stem];
}

void conditions(Career& book,int mandate,int cash,int installed=0,bool pledged=false) {
    book.mutate([&](Json& data){
        auto& venue=data["campaign"]["venues"]["operators"]["Goldstone"];
        venue["cash"]=cash;
        venue["mandate"]=mandate;
        venue["facilities"]=0;
        venue["works"]=installed;
        if (installed) data["season"]["register"]["layouts"]["Goldstone"]=installed;
        if (pledged) {
            venue["pledged"]="Chicane";
            venue["contribution"]=18;
        }
    });
}

void verifyPhysicalWorks(const Course& course,const Circuit& baseline) {
    const auto& track=*course.physics->circuit;
    check(track.worksLevel==3 && track.worksMarkers.size()==1 && track.length>baseline.length+6,
          "The registered works did not physically divert the course.");
    check(track.gates.front().center==baseline.gates.front().center && track.gates.front().forward==baseline.gates.front().forward,
          "Works displaced the start gate.");
    check(drivers::startingGrid(course.nodes,course.physics.get(),gridSize,track.length).size()==gridSize,
          "The registered works damaged the six-car grid.");
    check(std::ranges::all_of(track.route,[&](CircuitPoint p){ return track.racingSurfaceAt(p.x,p.y); }),
          "The revised driving route leaves the road.");
    const auto apex=track.worksMarkers.front();
    check(track.racingSurfaceAt(apex.x,apex.y) && !baseline.racingSurfaceAt(apex.x,apex.y),
          "The apex was not repainted as racing surface.");
    const auto distance=[&](CircuitPoint p){ return (p-apex).length(); };
    const auto gate=std::ranges::min_element(track.gates,{},[&](const CircuitGate& g){ return distance(g.center); });
    const auto old=std::ranges::min_element(baseline.route,{},[&](CircuitPoint p){ return (p-gate->center).length(); });
    const auto station=static_cast<std::size_t>(old-baseline.route.begin()), count=baseline.route.size();
    check(distance(gate->center)<1 && !gate->crossing(baseline.route[(station+count-6)%count],baseline.route[(station+6)%count]),
          "The old straight can still pass the chicane checkpoint.");
    CircuitLapTimer timer(track);
    const auto& route=track.route;
    for (std::size_t i=route.size()-7;i<=2*route.size()+7;++i)
        timer.step(route[(i-1)%route.size()],route[i%route.size()],.04);
    check(timer.laps==1 && !timer.invalid,"The revised route failed to count a complete lap.");
    const auto sample=std::ranges::find(track.apron,1);
    check(sample!=track.apron.end(),"The runoff project did not produce an apron.");
    const auto cell=sample-track.apron.begin();
    const auto x=(double(cell%track.columns)+.5)/Circuit::cellsPerMetre;
    const auto y=(double(cell/track.columns)+.5)/Circuit::cellsPerMetre;
    const auto wheel=course.physics->contact(x,y,0);
    check(wheel.surface==DrivingSurface::runoff && std::abs(wheel.surfaceGrip-1.45)<1e-6 && !track.racingSurfaceAt(x,y),
          "The paved apron did not grip as untimed runoff in the physics probe.");
}

void automaticWorks(const fs::path& circuits,const fs::path& home,TrainingGround& training) {
    auto config=Config().document();
    config["venues"].as_object().erase("High_Tor");
    auto winter=seasonEnd(Config(config));
    check(promoter(winter)["mandate"].get<int>()==89 && promoter(winter)["incidents"].get<int>()==1,
          "The safety commission did not order promoter works.");
    auto mild=winter;
    conditions(mild,54,120);
    mild.advance(circuits,{});
    check(promoter(mild)["works"].get<int>()==1 && promoter(mild)["mandate"].get<int>()==20,
          "A lower mandate should fund runoff before facilities.");
    auto priority=winter;
    conditions(priority,55,120);
    priority.advance(circuits,{});
    check(promoter(priority)["works"].get<int>()==2 && promoter(priority)["mandate"].get<int>()==0,
          "A mandate of 55 did not prioritize the surveyed chicane.");
    auto dry=winter;
    conditions(dry,55,5);
    dry.advance(circuits,{});
    check(promoter(dry)["works"].get<int>()==0 && promoter(dry)["mandate"].get<int>()==55,
          "The operator commissioned work without enough cash remaining.");

    conditions(winter,89,120,1);
    const auto initialExpenses=promoter(winter)["expenses"].get<int>();
    auto repeat=Career::load(winter.document());
    winter.advance(circuits,{});
    repeat.advance(circuits,{});
    check(winter.document()==repeat.document(),"Identical winters diverged after reloading a completed season.");
    check(promoter(winter)["works"].get<int>()==3 && promoter(winter)["mandate"].get<int>()==27 &&
          promoter(winter)["expenses"].get<int>()==initialExpenses+16+55+promoter(winter)["fee"].get<int>(),
          "The mandate did not make the promoter fund a chicane at the correct price.");
    check(winter.season(1967)["register"]["layouts"]["Goldstone"].get<int>()==1 &&
          winter.season()["register"]["layouts"]["Goldstone"].get<int>()==3,"Winter rewrote the past or lost the season revision.");
    registerTeam(winter);
    const auto spec=*winter.nextSession(circuits);
    check(spec.track=="Goldstone" && spec.layout==3 && spec.setup["safety"]["facilities"].get<int>()==2,
          "The next Grand Prix did not inherit the register or safety rating.");
    const auto sourceRevision=fs::last_write_time(spec.path);
    const auto venue=training.survey(spec);
    const auto baseline=Circuit::load(spec.path);
    verifyPhysicalWorks(venue->course,baseline);
    const auto& track=*venue->course.physics->circuit;
    // Measured from the legacy Goldstone fixture with both projects installed.
    check(npz::crc32(track.cells)==762620247u && std::ranges::count(track.apron,1)==31272 &&
          track.gates.size()==17 && track.kerbs.size()==356 && std::abs(track.length-1047.291899426471)<1e-10,
          "Goldstone's automatically revised surface, apron, gates or kerbs differ from the legacy course.");
    const auto apex=track.worksMarkers.front();
    const auto station=venue->plan->road.nearest(apex.x,apex.y,-1);
    check(venue->plan->limits.at(station)<18,"The simulated driver did not slow for the new chicane.");
    check(venue->course.physics->key!=baseline.learningKey() && training.survey(spec)==venue &&
          fs::last_write_time(spec.path)==sourceRevision,"The survey lost the revised course or overwrote the asset.");

    journal::Recording recording(spec,venue,training.drivers());
    SessionChoice qualifying;
    qualifying.run=Run::qualifying;
    recording.start(qualifying);
    for (int tick=0;tick<120;++tick) recording.step();
    recording.checkpoint(winter);
    winter.save(home/"venue-career.json");
    const auto reloaded=Career::open(home/"venue-career.json");
    const auto saved=*reloaded.nextSession(circuits);
    TrainingGround fresh(training.drivers());
    auto same=journal::Recording::resume(saved,fresh.survey(saved),fresh.drivers());
    check(same.snapshot()==recording.snapshot(),"The revised course changed the saved session on resume.");
    auto bypass=spec;
    bypass.layout=1;
    rejects([&]{ journal::Recording::resume(saved,training.survey(bypass),training.drivers()); },
            "Circuit or survey changed since the weekend was saved.");
    same.delegate();
    check(same.weekend().complete() && same.weekend().result().finish[same.weekend().result().order.front()].has_value(),
          "The finished weekend did not classify a finisher on the revised road.");
    std::cout<<"Goldstone layout 3, "<<track.length<<" m, "
             <<same.weekend().clocks()<<" simulated ticks\n";
}

void localSurveys(const fs::path& circuits,const fs::path& home) {
    auto config=Config().document();
    config["venues"]["Absent Reserve"]=0;
    config["venues"]["Broken Reserve"]=0;
    auto book=seasonEnd(Config(config));
    const auto missing=promoter(book,"Absent Reserve"), broken=promoter(book,"Broken Reserve");
    fs::create_directories(home/"circuits");
    write_json_atomic(home/"circuits"/"Broken Reserve.json",Json::parse(R"({"corners":[]})"));
    fs::copy_file(circuits/"Mario_Raceway.png",home/"circuits"/"Goldstone.png",fs::copy_options::overwrite_existing);
    const auto path=circuitPath(circuits,"Goldstone",home);
    check(path==fs::canonical(home/"circuits"/"Goldstone.png") && !Circuit::load(path).canBuildChicane(),
          "The renamed authored road no longer protects its collision plan.");
    check(Course::load(path,false,2).physics->circuit->worksLevel==2,
          "A previously registered native chicane cannot be reopened.");
    auto rejected=book;
    conditions(rejected,89,120,0,true);
    rejected.advance(circuits,home);
    const auto& promoterAfter=promoter(rejected);
    check(promoterAfter["works"].get<int>()==1 && promoterAfter["mandate"].get<int>()==55 &&
          promoterAfter["pledged"].as_string().empty() && promoterAfter["contribution"].get<int>()==0 &&
          std::ranges::any_of(rejected.document()["journal"].as_array(),[](const Json& entry){
              return entry.as_string().find("Goldstone works deposit refunded")!=std::string::npos;
          }),"An unsuitable local course did not refund its chicane deposit and fall back to runoff.");
    check(promoter(rejected,"Absent Reserve")==missing && promoter(rejected,"Broken Reserve")==broken,
          "A missing or invalid reserve was allowed to bid.");

    conditions(book,89,5);
    const auto prior=book.document();
    rejects([&]{ book.advance({},home); },"The host register needs twelve circuit licences.");
    check(book.document()==prior,"A failed host selection did not roll back winter.");
    book.advance(circuits,home);
    check(book.calendar().front()=="High_Tor" && promoter(book,"High_Tor")["contract"].get<int>()==1968 &&
          promoter(book)["contract"].get<int>()==1967,"The reserve did not replace an underfunded incumbent in its original round.");
}

void designedCourses(const fs::path& circuits,const fs::path& home) {
    auto bridge=Circuit::load(circuits/"Sussy_Circuit_II.json");
    check(!bridge.decks.empty() && !bridge.canBuildChicane(),"A bridge circuit allowed a chicane.");
    const auto deckRoad=bridge.cells;
    const auto groundRoad=bridge.groundCells;
    bridge.prepareVenue(1);
    check(bridge.cells==deckRoad && bridge.groundCells==groundRoad && std::ranges::find(bridge.apron,1)!=bridge.apron.end(),
          "The runoff apron repainted a bridge road or failed to resurface the ground.");
    for (std::size_t i=0;i<deckRoad.size();++i)
        check(!bridge.apron[i] || deckRoad[i]==static_cast<unsigned>(DrivingSurface::runoff),
              "The runoff apron covered the bridge deck.");

    auto splitDesign=read_json(circuits/"Sussy_Circuit_II.json");
    splitDesign["bridges"][0]["under_depth_m"]=3;
    splitDesign["bridges"][0]["max_grade"]=.10;
    const auto splitPath=home/"circuits"/"Lowered Underpass.json";
    saveCircuitDesign(splitPath,splitDesign);
    const auto lowered=Circuit::load(splitPath);
    const auto& deck=lowered.decks.front();
    const auto upper=lowered.wheelRoad(deck.center.x,deck.center.y,deck.height);
    const auto lower=lowered.wheelRoad(deck.center.x,deck.center.y,-3);
    check(upper.surface==DrivingSurface::road && lower.surface==DrivingSurface::road && lower.height==-3 &&
          std::abs(upper.height-deck.depth-lower.height-5)<1e-9 &&
          *std::ranges::min_element(lowered.surveyHeight())==-3,
          "The lowered underpass lost its surveyed surface, deck contact or original clearance.");
    const auto splitExport=exportCircuitDesign(splitDesign,true,false);
    const auto& splitSamples=splitExport.geometry["centerline"].as_array();
    const auto sampleHeight=[](const Json& sample){ return sample[3].as_number(); };
    check(sampleHeight(*std::ranges::min_element(splitSamples,{},sampleHeight))==-3 &&
          sampleHeight(*std::ranges::max_element(splitSamples,{},sampleHeight))==2.7,
          "The geometry export lost the raised and sunken bridge levels.");

    const auto custom=home/"circuits"/"Custom Venue.json";
    const auto design=Json::parse(R"({"corners":[{"x":0,"y":0},{"x":350,"y":0},{"x":350,"y":230},{"x":0,"y":230}],"start_leg":0})");
    write_json_atomic(custom,design);
    const auto plan=Course::load(custom,false,2);
    const auto& track=*plan.physics->circuit;
    check(track.worksMarkers.size()==1 && track.route.size()==track.routeElevations.size() && read_json(custom)==design &&
          drivers::startingGrid(plan.nodes,plan.physics.get(),gridSize,track.length).size()==gridSize,
          "Chicane construction broke the custom design, its elevations or its grid.");

    auto withPit=design;
    withPit["pit_lane"]=Json::parse(R"({"width_m":8,"points":[
        {"x":65,"y":0},{"x":115,"y":-44},{"x":225,"y":-44},{"x":275,"y":0}
    ]})");
    const auto exported=exportCircuitDesign(withPit,true,true);
    const auto& pit=exported.geometry["pit_lane"]["centerline"].as_array();
    check(pit.size()>20 && pit.front()[1].as_number()==65 && pit.back()[1].as_number()==275 &&
          exported.svg.find("id=\"pit-lane\"")!=std::string::npos,
          "The Track Designer exports lost the open pit lane.");
    const auto baseline=Circuit::load(custom);
    saveCircuitDesign(custom,withPit);
    const auto customPit=Circuit::load(custom);
    check(customPit.rows>baseline.rows && customPit.route==baseline.route && customPit.length==baseline.length &&
          std::ranges::equal(customPit.gates,baseline.gates,{},&CircuitGate::center,&CircuitGate::center),
          "Adding a pit lane changed the lap route or failed to extend its raster.");
    const auto start=customPit.gates.front().center;
    for (const auto& sample:pit) {
        const auto x=start.x+sample[1].as_number()-175;
        const auto y=start.y-sample[2].as_number();
        check(customPit.wheelRoad(x,y,0).surface==DrivingSurface::road,"The pit lane has a gap in wheel contact.");
    }
    check(!customPit.racingSurfaceAt(start.x,start.y+44,0) && customPit.racingSurfaceAt(start.x,start.y,0),
          "The pit lane asphalt was treated as part of the racing line.");
    auto profile=withPit;
    profile["elevation_m"]=Json::parse("[[0,1],[300,20],[660,-5],[865,0]]");
    saveCircuitDesign(custom,profile);
    const auto hills=Circuit::load(custom);
    check(hills.route==customPit.route && std::abs(hills.routeElevations.front()-1)<.001 &&
          std::abs(hills.routeElevations[300]-20)<.01 && std::abs(hills.routeElevations[660]+5)<.01,
          "Elevation points did not follow the timing line or changed the plan view.");
    profile["elevation_m"][1][0]=0.1;
    rejects([&]{ exportCircuitDesign(profile,false,false); },"at least 1 m apart");
    profile["elevation_m"][1][0]=15;
    rejects([&]{ exportCircuitDesign(profile,false,false); },"grade");
    splitDesign["elevation_m"]=Json::parse("[[0,1],[30,1],[100,1]]");
    rejects([&]{ exportCircuitDesign(splitDesign,false,false); },"Bridge layouts");
    withPit["pit_lane"]["points"][0]["y"]=-20;
    rejects([&]{ exportCircuitDesign(withPit,false,false); },"Pit lane entry must join");
}

void seasonCourses(const fs::path& circuits) {
    // Japan and Australia have their own regression coverage.
    constexpr int metres[]={5031,5040,3328,4421,3798,4390,3813,4778,6797,3968,6940,5800,4350,4218};
    for (size_t i=0;i<std::size(metres);++i) {
        const std::string key(circuits1989[i]);
        const auto path=circuits/(key+".json");
        const auto course=Course::load(path);
        const auto& c=*course.physics->circuit;
        check(std::abs(c.length-metres[i])<.1 && c.route.size()==c.routeElevations.size() &&
              drivers::startingGrid(course.nodes,course.physics.get(),gridSize,c.length).size()==gridSize,
              key+" failed its distance, height or grid check.");
        CircuitLapTimer timer(c);
        auto prev=c.route.back();
        for (size_t j=0;j<c.route.size()+2;++j) {
            const auto k=j%c.route.size();
            const auto p=c.route[k];
            const double z=c.routeElevations[k];
            const auto wheel=c.wheelRoad(p.x,p.y,z);
            if (!c.racingSurfaceAt(p.x,p.y,z) || std::abs(wheel.height-z)>.12 ||
                wheel.surface!=DrivingSurface::road || (p-prev).length()>1.1)
                throw std::runtime_error(key+" has a break in the road at sample "+std::to_string(k));
            timer.step(prev,p,.03,z);
            prev=p;
        }
        check(timer.laps==1 && timer.best && !timer.invalid,key+" failed to record a timed lap.");

        // Map the designer's coordinates into the game frame at the start line.
        const auto plan=exportCircuitDesign(read_json(path),true,false);
        const auto& road=plan.geometry["centerline"].as_array();
        const double s=plan.geometry["start_station_m"].as_number();
        auto after=std::ranges::upper_bound(road,s,{},[](const Json& pt){return pt[0].as_number();});
        const auto& a=*std::prev(after);
        const auto& b=*after;
        const auto xy=[](const Json& pt){return CircuitPoint{pt[1].as_number(),-pt[2].as_number()};};
        const auto t=(s-a[0].as_number())/(b[0].as_number()-a[0].as_number());
        const auto offset=c.route.front()-xy(a)-(xy(b)-xy(a))*t;
        const auto& lane=plan.geometry["pit_lane"]["centerline"].as_array();
        bool separated=false;
        for (const auto& sample:lane) {
            const auto pt=xy(sample)+offset;
            const auto z=sample[3].as_number();
            const auto wheel=c.wheelRoad(pt.x,pt.y,z);
            if (wheel.surface!=DrivingSurface::road || std::abs(wheel.height-z)>.12)
                throw std::runtime_error(key+" has a break in its pit lane at "+std::to_string(sample[0].as_number()));
            separated|=!c.racingSurfaceAt(pt.x,pt.y,z);
        }
        check(separated,key+" lost its separate pit lane.");
        check(c.originalPeriod() && c.period->round==int(i+1) && !c.kerbs.empty() &&
              c.layers.contains("surface") && c.layers.contains("drainage"),key+" lacks the period road survey.");
        const auto& pit=*c.period;
        check((pit.side<0)==(i==4 || i==5 || i==13),key+" is serviced on the wrong side.");
        for (int team=0;team<3;++team) {
            const auto u=pit.box(team);
            const auto stall=pit.point(u,pit.stall());
            check(c.surfaceAt(stall.x,stall.y)==DrivingSurface::road && !c.racingSurfaceAt(stall.x,stall.y),
                  key+" has a stall outside the pit road.");
        }
        // Cross the stripe in the lane, then on the road. Run both edges
        // of the car through the fork to catch a short checkpoint.
        const int n=int(c.route.size());
        for (double lateral:{-1.,0.,1.}) {
            CircuitLapTimer watch(c);
            auto from=c.route.back();
            auto drive=[&](CircuitPoint to) {
                watch.step(from,to,.03);
                from=to;
            };
            for (int k=0;k<n+pit.entry;++k) drive(c.route[k]);
            for (double u=0;u<pit.length;u+=.5) {
                const auto q=pit.point(u,lateral);
                check(c.surfaceAt(q.x,q.y)==DrivingSurface::road,key+" has a blocked pit route.");
                drive(q);
            }
            for (int k=int(pit.exit)+1;k<=n+1;++k) drive(c.route[k%n]);
            check(watch.laps==2 && watch.best && !watch.invalid,key+" missed a pit or rejoin checkpoint.");
        }
    }
}

void japaneseGrandPrix(const fs::path& circuits) {
    const auto course=Course::load(circuits/"Suzuka_1989.json");
    const auto& c=*course.physics->circuit;
    check(c.originalSuzuka() && !c.adelaide && c.hasResponders() && c.route.size()==5859 &&
          c.decks.size()==1 && c.routeElevations.size()==c.route.size(),"Suzuka survey was not recognised.");
    const auto [low,high]=std::ranges::minmax(c.routeElevations);
    check(high-low>39 && high-low<42 && !c.apron.empty() && c.layers.contains("drainage"),
          "Suzuka lost its elevation range or surface layers.");
    const auto& deck=c.decks.front();
    const auto crossing=deck.center;
    const auto upper=c.drivingHeight(crossing.x,crossing.y,1);
    const auto lower=c.drivingHeight(crossing.x,crossing.y,-3.5);
    check(upper-lower>4.5 && rescue::station(c,crossing,upper)==4773 && rescue::station(c,crossing,lower)==2369,
          "The Japanese response crews cannot distinguish the two roads.");
    for (int side:{-1,1}) {
        bool protectedBelow=false;
        for (int j=1;j<70;++j) {
            const auto p=deck.point(side*.25*j,0);
            check(c.racingSurfaceAt(p.x,p.y,upper) && c.wallsNear(p.x,p.y,1.,upper).empty(),
                  "The lower guardrail reaches through the Suzuka bridge.");
            if (c.surfaceAt(p.x,p.y,lower)==DrivingSurface::barrier)
                protectedBelow|=!c.wallsNear(p.x,p.y,.7,lower).empty();
        }
        check(protectedBelow,"The lower guardrail breaks under the Suzuka bridge.");
    }
    for (double sign:{-1.,1.}) for (int i=-32;i<=32;++i) for (double y:{-3.5,0.,3.5}) {
        const auto p=deck.point(sign*deck.extent()+i*.05,y);
        check(c.racingSurfaceAt(p.x,p.y,1),"There is a gap at the end of the Suzuka bridge.");
    }
    const auto grid=drivers::startingGrid(course.nodes,course.physics.get(),26,c.length);
    check(grid.size()==26 && grid.front().station>grid.back().station+175,"The DF-89 field cannot line up at Suzuka.");
    const auto& line=c.gates.front();
    for (int i=-322;i<=211;++i) {
        const auto p=line.center+line.forward*double(i)+line.forward.right()*suzuka::pit::centre(i);
        check(c.wheelRoad(p.x,p.y,c.heightAt(p.x,p.y)).surface==DrivingSurface::road &&
              !c.racingSurfaceAt(p.x,p.y),"The Japanese pit road is missing or overlaps a timing gate.");
    }
    CircuitLapTimer timer(c);
    auto prev=c.route.back();
    for (std::size_t j=0;j<c.route.size()+2;++j) {
        const auto k=j%c.route.size();
        const auto p=c.route[k];
        check(c.racingSurfaceAt(p.x,p.y,c.routeElevations[k]),"Gap in Suzuka's racing surface.");
        timer.step(prev,p,.03,c.routeElevations[k]);
        prev=p;
    }
    check(timer.laps==1 && !timer.invalid && timer.best,"Suzuka crossing confused lap timing.");
}

void adelaideWorks(const fs::path& circuits,TrainingGround& training) {
    const auto championship=Career::create(defaultsFor(Mode::Championship));
    auto spec=*championship.nextSession();
    spec.track="Adelaide_1995";
    spec.path=circuits/"Adelaide_1995.json";
    const auto base=training.survey(spec);
    check(base->course.physics->circuit->adelaide && base->course.physics->circuit->worksLevel==0 &&
          !base->course.physics->circuit->canBuildChicane(),"The unchanged Adelaide survey selected the wrong course.");
    spec.layout=1;
    const auto resurfaced=training.survey(spec);
    const auto& track=*resurfaced->course.physics->circuit;
    check(track.adelaide && track.worksLevel==1 && std::ranges::find(track.apron,1)!=track.apron.end() &&
          track.route==base->course.physics->circuit->route && resurfaced->course.physics->key!=base->course.physics->key,
          "The Adelaide GP1 shakedown ignored the registered apron.");
    for (const auto& course:{base,resurfaced}) {
        auto resume=spec;
        journal::Recording recording(spec,course,training.drivers());
        resume.checkpoint=recording.snapshot();
        const auto venue=training.survey(resume);
        check(venue==course,"Adelaide reopened a different course than the checkpoint used.");
        check(journal::Recording::resume(resume,venue,training.drivers()).snapshot()==resume.checkpoint,
              "The Adelaide checkpoint failed to restore.");
    }
}
void paperChart(const fs::path& circuits) {
    const auto course=Course::load(circuits/"Goldstone.png");
    RaceSettings settings;settings.track=course.physics;
    Race race(course.nodes,1,0,{},settings);
    const auto& track=*course.physics->circuit;
    auto cross=[&](const CircuitGate& gate,bool forward) {
        race.recover();
        auto& car=race.cars.front();
        const auto direction=gate.forward*(forward?1.:-1.);
        const auto before=gate.center-direction*.025;
        car.x=before.x;car.y=before.y;car.z=track.heightAt(before.x,before.y);
        car.heading=std::atan2(direction.y,direction.x);
        for (int tick=0;tick<120;++tick) {
            race.step({1.},false);
            const auto after=CircuitPoint{car.x,car.y}-gate.center;
            if (after.dot(direction)>=0) return race.forwardLine(0);
        }
        throw std::runtime_error("Test car did not cross the selected gate.");
    };
    const auto& line=track.gates.front();
    check(cross(line,true).has_value(),"The start did not record a forward crossing.");
    check(cross(line,true).has_value() && race.lapTimer(0)->laps==0 && !race.lapStamp(0,1),
          "A forward line crossing without the checkpoints should read a board without completing a lap.");
    std::optional<double> first;
    for (std::size_t lap=1;lap<=4;++lap) {
        for (std::size_t i=1;i<track.gates.size();++i) cross(track.gates[i],true);
        const auto crossing=cross(line,true);
        check(crossing && race.lapStamp(0,lap)==crossing,"The paper chart missed a completed lap.");
        if (lap==1) first=crossing;
    }
    const auto fourth=race.lapStamp(0,4);
    check(first && race.lapStamp(0,1)==first,"The paper chart lost the first lap as the computer timing buffer wrapped.");
    cross(line,true);
    check(fourth && race.lapStamp(0,4)==fourth,"An invalid lap rewrote the time of a valid lap.");
    check(!cross(line,false),"A backwards crossing delivered a pit board.");
}
} // namespace

int wmain(int argc,wchar_t** argv) try {
    check(argc==3,"Usage: venue-tests <game asset directory> <isolated scratch directory>");
    const auto assets=fs::absolute(argv[1]),home=fs::absolute(argv[2]);
    fs::create_directories(home);
    TrainingGround training(drivers::loadModel(assets/"Adelaide.dfai",assets/"data"));
    paperChart(assets/"circuits");
    automaticWorks(assets/"circuits",home,training);
    localSurveys(assets/"circuits",home);
    designedCourses(assets/"circuits",home);
    seasonCourses(assets/"circuits");
    japaneseGrandPrix(assets/"circuits");
    adelaideWorks(assets/"circuits",training);
    std::cout<<"GP1 venue works, contract surveys and layout resumes passed\n";
    return 0;
} catch (const std::exception& error) {
    std::cerr<<"GP1 venue regression failed: "<<error.what()<<'\n';
    return 1;
}
