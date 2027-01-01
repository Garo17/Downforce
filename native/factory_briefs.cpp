#include "factory_internal.hpp"
#include "office_internal.hpp"
#include "track_probe.hpp"

namespace df::factory {
namespace detail {
namespace {

constexpr std::array<std::string_view,3> targets{"Quick through fast bends","Grip over bumps","Keep straight-line speed"};
constexpr std::array<std::string_view,2> drawings{"Rear aerofoil","Damper and spring kit"};
constexpr std::string_view awaiting="Awaiting decision", approved="Approved", rejected="Rejected";
constexpr double testSpeed=200/3.6;
constexpr std::string_view invalid="Invalid engineering brief.";

int clock(const Json& data) {return (year(data)-career::firstYear)*totalRounds+rounds(data);}

const Json& briefs(const Json& data) {return optional(optional(data,"campaign"),"briefs");}
Json& briefs(Json& data) {return data["campaign"]["briefs"];}

const Json* findBrief(const Json& data,int issue) {
    const auto& office=briefs(data);
    if (office.is_null()) return nullptr;
    for (const auto& file:array(office,"files")) if (integer(file,"year")==issue) return &file;
    return nullptr;
}

Json& brief(Json& data,int issue) {
    for (auto& file:briefs(data)["files"].as_array()) if (integer(file,"year")==issue) return file;
    throw std::invalid_argument("Choose a filed design brief.");
}

void between(const Json& data) {
    require(data.contains("campaign") && flag(data["campaign"],"founded") && present(season(data),"register"),
            "Found and register the constructor first.");
    require(!career::detail::lockActive(data),"Finish the current weekend before changing the drawing.");
}

const Json& drawing(const Json& file) {
    return item(file["proposals"],integer(file["batch"],"proposal"))["drawing"];
}

std::string sheet(int year,int proposal) {
    return serial("DF-",year%100)+"-"+std::string(1,static_cast<char>('A'+proposal));
}

std::string frameName(const Json& data,int seat) {
    const auto& chassis=data["campaign"]["chassis"];
    const auto& fleet=chassis["fleet"];
    if (fleet.size()!=career::gridSize) return "Works chassis "+serial("",seat+7);
    const auto& frame=item(chassis["frames"],item(fleet,seat).get<int>());
    const int number=integer(frame,"number");
    return serial("GP",integer(frame,"year")%100)+"-"+(number<10?"00":number<100?"0":"")+std::to_string(number);
}

const Json& engineer(const Json& data,int seat) {
    const auto& staff=optional(season(data),"staff");
    if (present(staff,"seats") && present(staff,"people")) {
        auto index=item(staff["seats"],seat).get<int>();
        if (in(index,0,count(staff["people"])-1)) return item(staff["people"],index);
    }
    return office(data)["designer"];
}

bool legal(const Json& data,const Json& spec) {
    return integer(spec,"stage")==0 || (year(data)>=1968 && lowWing(data)==(integer(spec,"stage")==3));
}

void validateDrawing(const Json& row,int index) {
    fields(row,{"title","author","mass","cost","lead","spare","stage","trim","quality","spring","bump","rebound","grip"},invalid);
    require(row["title"].as_string()==drawings.at(static_cast<std::size_t>(index)) &&
            career::detail::label(row["author"].as_string()),invalid);
    bounds(integer(row,"mass"),1,12,invalid);
    bounds(integer(row,"cost"),10,35,invalid);
    bounds(integer(row,"lead"),1,3,invalid);
    bounds(integer(row,"spare"),4,integer(row,"cost")-1,invalid);
    if (index==0) {
        require(integer(row,"stage")==1 || integer(row,"stage")==3,invalid);
        bounds(integer(row,"trim"),1,3,invalid);
        bounds(integer(row,"quality"),75,125,invalid);
        for (const auto key:{"spring","bump","rebound","grip"}) require(integer(row,key)==0,invalid);
    } else {
        require(integer(row,"stage")==0 && integer(row,"trim")==0 && integer(row,"quality")==100,invalid);
        stepped(integer(row,"spring"),-10,10,5);
        stepped(integer(row,"bump"),100,1000,100);
        stepped(integer(row,"rebound"),100,1500,100);
        bounds(integer(row,"grip"),5,32,invalid);
    }
}

Json lapJson(const TrialLap& lap) {
    return Json::object({{"lap",lap.seconds},{"top",lap.topSpeed},{"corner",lap.cornerSpeed},
                         {"sectors",toArray(lap.sectors)},{"trace",toArray(lap.speeds)}});
}

TrialLap readLap(const Json& row) {
    fields(row,{"lap","top","corner","sectors","trace"},invalid);
    return {row["lap"].as_number(),row["top"].as_number(),row["corner"].as_number(),
            toFixed<double,3>(row["sectors"]),toFixed<double,120>(row["trace"])};
}

void deliverBatch(Json& data,Json& batch) {
    const auto now=clock(data);
    if (!integer(batch,"stock") && integer(batch,"delivery")==now && batch["starts"].empty()) batch["stock"]=1;
    const auto spare=integer(batch,"spare_due");
    if (spare>=0 && spare<=now) {
        batch["spare_due"]=-1;
        add(batch,"stock",1);
    }
}

double turnAngle(const drivers::Plan& route,std::size_t station) {
    const auto n=static_cast<int>(station);
    const auto& a=route.road.points[static_cast<std::size_t>(route.wrap(n-7))];
    const auto& b=route.road.points[static_cast<std::size_t>(route.wrap(n+7))];
    return std::hypot(a.dx-b.dx,a.dy-b.dy);
}

TrialLap timedRun(const Course& course,const career::SessionSpec& spec,std::size_t seat,VehicleSetup fitted,
                  DriverModel model,std::stop_token cancel) {
    RaceSettings settings;
    settings.seed=spec.seed;
    settings.track=course.physics;
    settings.recoverStalled=false;
    auto pack=std::make_shared<drivers::PackSettings>();
    pack->launch=false;
    pack->assignments.push_back({spec.grid.at(seat).pace,1,drivers::Tactic::race,{}});
    pack->plan=std::make_shared<drivers::Plan>(course.nodes,course.physics.get());
    settings.pack=pack;
    fitted.engine.failures=false;
    fitted.engine.startingFuel=4.;
    fitted.engine.engineMode=1;
    fitted.engine.fuelMap=1;
    fitted.wheels.tyres.compound=TyreCompound::soft;
    fitted.wheels.tyres.coldPressure=standardTyrePressure;
    settings.entries.push_back(std::move(fitted));
    Race run(course.nodes,1,2,model,settings);
    auto& sample=run.vehicle(0);
    auto referenceTyres=sample.wheels.state.tyres;
    for (auto& tyre:referenceTyres) for (auto& tread:tyre.tread) tread.temperature=85.;
    auto timer=CircuitLapTimer(*course.physics->circuit);
    const auto& gates=course.physics->circuit->gates;
    const auto a=static_cast<std::size_t>(roundEven(static_cast<double>(gates.size())/3));
    const auto b=static_cast<std::size_t>(roundEven(2*static_cast<double>(gates.size())/3));
    TrialLap lap;
    std::array<double,2> splits{};
    double bends=0.,lastProgress=0.,lastSpeed=0.;
    std::size_t samples=0,turns=0;
    while (run.elapsed<240. && !run.cars[0].finished && !cancel.stop_requested()) {
        const auto& old=run.cars[0];
        const CircuitPoint from{old.x,old.y};
        const auto nextGate=timer.nextGate;
        const auto wasFlying=timer.laps==1;
        // Repeat the drawing office's standard fuel and tyre conditions at
        // each sample. Suspension, loads, steering and gearbox remain live.
        sample.engine.state.fuel=4.;
        sample.wheels.state.tyres=referenceTyres;
        sample.wheels.state.tyreAge=0.;
        run.step({},true);
        const auto& car=run.cars[0];
        const auto to=CircuitPoint{car.x,car.y};
        const auto event=timer.step(from,to,tickSeconds);
        require(!car.wallContact && !run.recoveries(0) && !timer.invalid && event!=CircuitLapTimer::Event::invalid,
                "The test driver interrupted the lap. Try another trim or circuit.");
        if (!wasFlying) continue;
        const auto speed=car.speed*3.6;
        lap.topSpeed=std::max(lap.topSpeed,speed);
        const auto& plan=run.pack()->plan();
        const auto station=static_cast<std::size_t>(run.pack()->driver(0).index);
        if (station<plan.road.points.size() && turnAngle(plan,station)>14./180) {
            bends+=speed;
            ++turns;
        }
        const auto progress=timer.laps==2?1.:std::clamp((run.progress(0)-run.length())/run.length(),0.,1.);
        if (samples==0) lap.speeds[samples++]=speed;
        while (samples<lap.speeds.size()) {
            const auto target=static_cast<double>(samples)/static_cast<double>(lap.speeds.size()-1);
            if (target>progress) break;
            const auto fraction=progress>lastProgress?std::clamp((target-lastProgress)/(progress-lastProgress),0.,1.):1.;
            lap.speeds[samples++]=lastSpeed+(speed-lastSpeed)*fraction;
        }
        lastProgress=progress;
        lastSpeed=speed;
        if (timer.nextGate!=nextGate && (nextGate==a || nextGate==b)) {
            const auto fraction=gates[nextGate].crossing(from,to);
            require(fraction.has_value() && fraction->forward,"The test driver missed a checkpoint.");
            splits[nextGate==a?0:1]=timer.elapsed-(1-fraction->fraction)*tickSeconds;
        }
        if (timer.laps==2 && timer.last) {
            require(turns>0 && samples==lap.speeds.size() && splits[0]>0 && splits[1]>splits[0],"Incomplete flying lap telemetry.");
            lap.seconds=*timer.last;
            lap.cornerSpeed=bends/static_cast<double>(turns);
            lap.sectors={splits[0],splits[1]-splits[0],lap.seconds-splits[1]};
            return lap;
        }
    }
    throw std::runtime_error(cancel.stop_requested()?"The track comparison was cancelled.":"The test driver did not finish a flying lap.");
}

} // namespace

Json activeDrawing(const Json& data) {
    const auto& office=briefs(data);
    if (!office.value("assigned",0)) return {};
    const auto* active=findBrief(data,integer(office,"assigned"));
    require(active && present(*active,"batch") && integer((*active)["batch"],"stock")>0,invalid);
    return Json::object({{"year",(*active)["year"]},{"seat",office["seat"]},{"drawing",drawing(*active)}});
}

void applyDrawing(VehicleSetup& car,const Json& draft) {
    if (draft.is_null()) return;
    const auto mass=integer(draft,"mass");
    car.spec.inertia*=1+mass/car.spec.massKg;
    car.spec.massKg+=mass;
    if (const auto stage=integer(draft,"stage");stage>0) {
        car.wing.stage=std::max(car.wing.stage,stage);
        car.wing.rear=integer(draft,"trim");
        car.wing.quality=integer(draft,"quality");
    } else {
        auto platform=car.wheels.suspension;
        for (auto end:{&platform.front,&platform.rear}) {
            end->spring=std::clamp(end->spring+integer(draft,"spring"),20,160);
            end->bump=std::min(end->bump+integer(draft,"bump"),5000);
            end->rebound=std::min(end->rebound+integer(draft,"rebound"),7000);
        }
        car.wheels.suspension=platform;
        car.grip+=integer(draft,"grip")*.001;
    }
}

void deliverBriefs(Json& data) {
    if (!data.contains("campaign") || !present(data["campaign"],"briefs")) return;
    auto& log=briefs(data);
    for (auto& file:log["files"].as_array()) if (present(file,"batch")) deliverBatch(data,file["batch"]);
    const auto issue=integer(log,"assigned");
    if (!issue) return;
    const auto& active=brief(data,issue);
    if (integer(active["batch"],"stock")==0 || !legal(data,drawing(active))) {
        if (integer(active["batch"],"stock")!=0) note(data,"Drawing office aerofoil withdrawn under the wing height rule.");
        log["assigned"]=0;
        log["seat"]=-1;
    }
}

void classifyBrief(Json& data,const career::SessionSpec& session,const career::Classification& result,const Json& hardware) {
    if (!data.contains("campaign")) return;
    const auto& grid=optional(optional(session.setup,"factory"),"cars");
    for (std::size_t i=0;i<2;++i) {
        const auto& entry=optional(rowOrNull(grid,i),"drawing");
        if (entry.is_null()) continue;
        auto& file=brief(data,integer(entry,"year"));
        auto& batch=file["batch"];
        const auto y=year(data),n=rounds(data);
        const auto wing=integer(drawing(file),"stage")>0;
        const auto& report=rowOrNull(optional(hardware,"race"),i);
        bool lost=false;
        if (!report.is_null()) {
            const auto damage=toFixed<double,Health::components>(report["damage"]);
            lost=damage[static_cast<unsigned>(Work::rear)]>=.65 || (!wing && damage[static_cast<unsigned>(Work::front)]>=.65);
        }
        const auto position=static_cast<int>(std::ranges::find(result.order,static_cast<int>(i))-result.order.begin())+1;
        batch["starts"].push_back(Json::object({{"year",y},{"round",n},{"seat",i},{"track",session.track},{"driver",session.grid[i].name},
            {"chassis",frameName(data,static_cast<int>(i))},{"position",result.finish[i]?position:0},{"fastest",optional(report,"best")},{"lost",lost}}));
        if (lost) {
            add(batch,"stock",-1);
            note(data,sheet(integer(file,"year"),integer(batch,"proposal"))+"   Damaged beyond reuse");
        }
        if (wing) {
            auto& debut=data["aero"]["first"];
            if (debut.is_null() || (item(debut,0).get<int>()==y && item(debut,1).get<int>()==n && item(debut,2).get<int>()!=0))
                debut=Json::array({y,n,0});
        }
    }
    deliverBriefs(data);
}

void validateBriefs(const Json& data) {
    const auto& log=briefs(data);
    if (log.is_null()) return;
    fields(log,{"files","assigned","seat"},invalid);
    int previous=career::firstYear-1;
    const auto now=clock(data);
    for (const auto& file:array(log,"files")) {
        fields(file,{"year","target","proposals","tests","batch"},invalid);
        const auto filed=integer(file,"year");
        bounds(filed,previous+1,year(data),invalid);
        previous=filed;
        bounds(integer(file,"target"),0,2,invalid);
        size(file["proposals"],2,invalid);
        std::vector<int> accepted;
        bool pending=false;
        for (int i=0;i<2;++i) {
            const auto& offer=item(file["proposals"],i);
            fields(offer,{"drawing","decision"},invalid);
            validateDrawing(offer["drawing"],i);
            const auto& decision=offer["decision"].as_string();
            require(decision==awaiting || decision==approved || decision==rejected,invalid);
            pending|=decision==awaiting;
            if (decision==approved) accepted.push_back(i);
        }
        for (const auto& test:array(file,"tests")) {
            fields(test,{"year","seat","driver","engineer","chassis","engine","courses"},invalid);
            require(!pending && !accepted.empty(),invalid);
            bounds(integer(test,"year"),filed,year(data),invalid);
            bounds(integer(test,"seat"),0,1,invalid);
            for (const auto key:{"driver","engineer","chassis","engine"}) require(career::detail::label(test[key].as_string(),72),invalid);
            size(test["courses"],2,invalid);
            require(item(test["courses"],0)["track"]!=item(test["courses"],1)["track"],invalid);
            for (const auto& course:array(test,"courses")) {
                fields(course,{"track","control","observations"},invalid);
                require(career::detail::circuitStem(course["track"].as_string()),invalid);
                size(course["observations"],accepted.size(),invalid);
                for (std::size_t i=0;i<accepted.size();++i) {
                    const auto& observation=course["observations"].at(i);
                    fields(observation,{"proposal","timed","drag","driver","engineer"},invalid);
                    require(integer(observation,"proposal")==accepted[i],invalid);
                    numeric(observation["drag"].as_number(),-12000,12000,invalid);
                    validateTrial({readLap(course["control"]),readLap(observation["timed"])},true);
                }
            }
        }
        const auto& batch=file["batch"];
        if (batch.is_null()) continue;
        fields(batch,{"proposal","delivery","stock","spare_due","starts"},invalid);
        const auto proposal=integer(batch,"proposal"),delivery=integer(batch,"delivery"),stock=integer(batch,"stock");
        require(!file["tests"].empty() && std::ranges::find(accepted,proposal)!=accepted.end(),invalid);
        require(delivery>=(filed-career::firstYear)*totalRounds && (delivery<=now || stock==0),invalid);
        bounds(stock,0,2,invalid);
        const auto spare=integer(batch,"spare_due");
        require(spare==-1 || (spare>now && stock<2 && spare>=delivery),invalid);
        int last=delivery-1;
        for (const auto& appearance:array(batch,"starts")) {
            fields(appearance,{"year","round","seat","track","driver","chassis","position","fastest","lost"},invalid);
            const auto y=integer(appearance,"year"),r=integer(appearance,"round"),seat=integer(appearance,"seat");
            bounds(y,filed,year(data),invalid);
            bounds(r,1,totalRounds,invalid);
            bounds(seat,0,1,invalid);
            bounds(integer(appearance,"position"),0,6,invalid);
            const auto& season=y==year(data)?detail::season(data):item(data["history"],y-career::firstYear)["season"];
            require(r<=count(season["records"]) && appearance["track"]==item(season["records"],r-1)["track"],invalid);
            const auto current=(y-career::firstYear)*totalRounds+(r-1);
            require(current>last && current<=now,invalid);
            last=current;
            if (present(appearance,"fastest")) numeric(appearance["fastest"].as_number(),.001,2400,invalid);
            (void)flag(appearance,"lost");
        }
    }
    const auto active=activeDrawing(data);
    if (active.is_null()) require(integer(log,"seat")==-1,invalid);
    else {
        bounds(integer(log,"seat"),0,1,invalid);
        require(legal(data,active["drawing"]),invalid);
    }
}

} // namespace detail

using namespace detail;

Stopwatch trackTrials(const std::filesystem::path& assets,const std::filesystem::path& home,DriverModel model,
                      std::stop_token cancel) {
    require(model && model->controls,"A GP1 driver model is required for a track trial.");
    return [assets,home,model=std::move(model),cancel](const career::SessionSpec& spec,std::size_t seat,
        const VehicleSetup& control,const VehicleSetup& candidate) {
        auto path=spec.path;
        if (path.empty()) path=resolveCircuit(std::filesystem::is_directory(assets/"circuits")?assets/"circuits":assets,spec.track,home);
        const auto course=Course::load(path,false,static_cast<unsigned>(spec.layout));
        Trial trial{timedRun(course,spec,seat,control,model,cancel),timedRun(course,spec,seat,candidate,model,cancel)};
        validateTrial(trial,true);
        return trial;
    };
}

void fileBrief(career::Career& book,int target) {
    book.mutate([&](Json& data) {
        between(data);
        bounds(target,0,2,"Choose an engineering brief objective.");
        require(!findBrief(data,year(data)),"The workshop already has a brief for this season.");
        const auto i=static_cast<std::size_t>(target);
        const auto& aero=engineer(data,0);
        const auto& suspension=engineer(data,1);
        const auto& leaders=office(data);
        RandomStream rng(seed(data) ^ static_cast<unsigned>(7919*year(data)+251*target));
        const auto aeroSkill=aero.value("technical",designSkill(leaders,3));
        const auto damperSkill=suspension.value("technical",designSkill(leaders,1));
        const auto quality=std::clamp(81+(designSkill(leaders,3)+aeroSkill)/6+integer(rng,-3,3),91,118);
        const auto grip=5+(designSkill(leaders,1)+damperSkill)/24+std::array{1,2,0}[i];
        auto w=Json::object({{"title",drawings[0]},{"author",df::office::raceEngineerName(aero)},{"mass",std::array{6,4,3}[i]},
            {"cost",19},{"lead",2},{"spare",11},{"stage",year(data)<1969?1:3},{"trim",std::array{2,2,1}[i]},
            {"quality",quality},{"spring",0},{"bump",0},{"rebound",0},{"grip",0}});
        auto s=Json::object({{"title",drawings[1]},{"author",df::office::raceEngineerName(suspension)},{"mass",4},{"cost",14},{"lead",1},{"spare",7},
            {"stage",0},{"trim",0},{"quality",100},{"spring",std::array{5,-10,0}[i]},{"bump",std::array{500,300,400}[i]},
            {"rebound",std::array{700,1000,600}[i]},{"grip",grip}});
        auto& log=briefs(data);
        log["files"].push_back(Json::object({{"year",year(data)},{"target",target},{"tests",Json::array()},{"batch",nullptr},
            {"proposals",Json::array({Json::object({{"drawing",std::move(w)},{"decision",awaiting}}),
                                      Json::object({{"drawing",std::move(s)},{"decision",awaiting}})})}}));
        note(data,serial("DF-",year(data)%100)+"   "+std::string(targets[i])+"   Two proposals submitted");
    });
}

void decideDrawing(career::Career& book,int issue,int drawingIndex,bool approve) {
    book.mutate([&](Json& data) {
        between(data);
        bounds(drawingIndex,0,1,"Choose a drawing.");
        auto& offer=item(brief(data,issue)["proposals"],drawingIndex);
        require(offer["decision"].as_string()==awaiting,"This drawing is already signed off.");
        if (approve) df::office::detail::draw(data,8,sheet(issue,drawingIndex)+"   Test article");
        else note(data,sheet(issue,drawingIndex)+"   Proposal declined");
        offer["decision"]=approve?approved:rejected;
    });
}

Json compareDrawings(career::Career& book,int issue,int seat,const std::array<int,2>& circuits,const Stopwatch& drive) {
    const auto snapshot=book.document();
    between(snapshot);
    bounds(seat,0,1,"Choose car 07 or 08.");
    const auto* file=findBrief(snapshot,issue);
    require(file && circuits[0]!=circuits[1],"Choose a design brief and two different circuits.");
    const auto calendar=book.calendar();
    for (const auto index:circuits) bounds(index,0,static_cast<int>(calendar.size())-1,"Choose a calendar circuit.");
    std::vector<int> selected;
    for (int i=0;i<2;++i) {
        const auto& proposal=item((*file)["proposals"],i);
        require(proposal["decision"].as_string()!=awaiting,"Sign off both designs before running the trials.");
        if (proposal["decision"].as_string()==approved) selected.push_back(i);
    }
    require(!selected.empty(),"Approve a drawing for the test.");
    auto spec=worksSession(book);
    const auto index=static_cast<std::size_t>(seat);
    spec.setup["factory"]["cars"].at(index).as_object().erase("drawing");
    const auto baseline=fit(spec,index,SessionRole::practice);
    auto courses=Json::array();
    for (const auto track:circuits) {
        spec.track=calendar.at(static_cast<std::size_t>(track));
        spec.layout=optional(season(snapshot)["register"],"layouts").value(spec.track,0);
        spec.path.clear();
        auto reference=Json();
        auto tested=Json::array();
        for (const auto i:selected) {
            auto candidate=baseline;
            applyDrawing(candidate,item((*file)["proposals"],i)["drawing"]);
            const auto lap=drive(spec,index,baseline,candidate);
            validateTrial(lap,true);
            const auto control=lapJson(lap.reference);
            require(reference.is_null() || reference==control,"The reference car changed during the matched trials.");
            reference=control;
            const auto drag=candidate.wing.forces(testSpeed).drag-baseline.wing.forces(testSpeed).drag;
            const auto feedback=i==0 && drag>20?
                (candidate.wing.forces(lap.candidate.cornerSpeed/3.6).rear/.58>
                 1.1*candidate.wing.forces(lap.candidate.cornerSpeed/3.6).front/.42?
                    "The nose feels light in the quick stuff.":"More support as the speed builds."):
                lap.candidate.cornerSpeed>lap.reference.cornerSpeed+.1?"I can lean on it earlier in the bend.":
                                                                     "I still have to wait for the front to settle.";
            const auto analysis=lap.candidate.seconds<lap.reference.seconds-.03?
                (lap.candidate.topSpeed<lap.reference.topSpeed-.1?"Faster overall despite a lower speed-trap reading.":"Gained time on a clean flying lap."):
                lap.candidate.seconds>lap.reference.seconds+.03?"The change gives away time over the full lap.":
                "Within three hundredths of the control lap.";
            tested.push_back(Json::object({{"proposal",i},{"timed",lapJson(lap.candidate)},{"drag",drag},
                                           {"driver",feedback},{"engineer",analysis}}));
        }
        courses.push_back(Json::object({{"track",spec.track},{"control",std::move(reference)},{"observations",std::move(tested)}}));
    }
    const auto report=Json::object({{"year",year(snapshot)},{"seat",seat},{"driver",spec.grid[index].name},
        {"engineer",df::office::raceEngineerName(engineer(snapshot,seat))},{"chassis",frameName(snapshot,seat)},{"engine",baseline.spec.engine.code},
        {"courses",std::move(courses)}});
    book.mutate([&](Json& data) {
        require(data==snapshot,"The car changed while the trial was running.");
        brief(data,issue)["tests"].push_back(report);
    });
    return report;
}

void releaseDrawing(career::Career& book,int issue,int drawingIndex) {
    book.mutate([&](Json& data) {
        between(data);
        bounds(drawingIndex,0,1,"Choose a drawing.");
        auto& file=brief(data,issue);
        const auto& proposal=item(file["proposals"],drawingIndex);
        require(proposal["decision"].as_string()==approved && !file["tests"].empty() && !present(file,"batch"),
                "Complete the matched tests on an approved drawing first.");
        const auto& drawing=proposal["drawing"];
        require(integer(drawing,"stage")!=1 || !lowWing(data),"This rear mount no longer meets the height rule.");
        const auto start=clock(data);
        const auto delivery=std::max(totalRounds,preseason(data) || rounds(data)==totalRounds?start:start+integer(drawing,"lead"));
        df::office::detail::draw(data,integer(drawing,"cost"),sheet(issue,drawingIndex)+"   First race article");
        file["batch"]=Json::object({{"proposal",drawingIndex},{"delivery",delivery},{"stock",0},{"spare_due",-1},{"starts",Json::array()}});
        deliverBatch(data,file["batch"]);
    });
}

void orderDrawingSpare(career::Career& book,int issue) {
    book.mutate([&](Json& data) {
        between(data);
        auto& file=brief(data,issue);
        auto& batch=file["batch"];
        const auto now=clock(data);
        require(!batch.is_null() && now>=integer(batch,"delivery"),"Wait for the first article to arrive.");
        require(integer(batch,"spare_due")==-1 && integer(batch,"stock")<2,"The spare rack is already provisioned.");
        df::office::detail::draw(data,integer(drawing(file),"spare"),sheet(issue,integer(batch,"proposal"))+"   Spare article");
        batch["spare_due"]=preseason(data)?now:now+1;
        deliverBatch(data,batch);
    });
}

void assignDrawing(career::Career& book,int issue,int seat) {
    book.mutate([&](Json& data) {
        between(data);
        bounds(seat,-1,1,"Choose car 07 or 08.");
        auto& log=briefs(data);
        if (seat<0) {
            log["assigned"]=0;
            log["seat"]=-1;
            note(data,"Drawing office prototype returned to stores.");
            return;
        }
        const auto& file=brief(data,issue);
        const auto& batch=file["batch"];
        require(!batch.is_null() && integer(batch,"stock")>0,"Wait for a serviceable prototype.");
        require(year(data)>=1968 && legal(data,drawing(file)),"This drawing cannot race under the current regulations.");
        log["assigned"]=issue;
        log["seat"]=seat;
        note(data,sheet(issue,integer(batch,"proposal"))+"   Allocated to number "+serial("",seat+7));
    });
}

} // namespace df::factory
