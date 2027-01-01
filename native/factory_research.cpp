#include "factory_internal.hpp"

namespace df::factory {
namespace detail {
namespace {

struct Brief {
    int year;
    std::string_view title,aim;
};
constexpr std::array<std::array<Brief,5>,5> briefs{{
    {{{1967,"Tapered tail","Save weight with a shorter engine cover."},{1968,"Ducted nose","Clean up airflow past the front wheels."},
      {1977,"Waisted sidepods","Guide cooling air around the rear tyres."},{1983,"Coke-bottle tail","Narrow the body ahead of the rear axle."},
      {1990,"Raised nose","Feed cleaner air beneath the nose."}}},
    {{{1967,"Bonded bulkheads","Stiffen the cockpit with bonded joints."},{1974,"Honeycomb tub","Stiffen the cockpit with a lighter core."},
      {1981,"Carbon shell","Lay fibres along the main load paths."},{1990,"One-piece tub","Remove joints from the composite shell."},{}}},
    {{{1967,"Short-skirt pistons","Cut friction by reducing piston contact."},{1977,"Forged crowns","Run higher loads on a reinforced piston."},
      {1989,"Pneumatic valves","Keep the valves stable at high revs."},{1994,"Lightweight rods","Reduce inertia at the top of the rev range."},{}}},
    {{{1967,"Rising-rate springs","Add support as the suspension compresses."},{1977,"Inboard rockers","Move the dampers away from the wheels."},
      {1983,"Pushrod linkage","Control wheel travel through a bell crank."},{1990,"Third spring","Control pitch independently of roll."},{}}},
    {{{1967,"Scavenge pump","Keep oil flowing through long corners."},{1977,"Twin oil pickups","Draw from both sides of the sump."},
      {1989,"Oil separator","Remove air from the oil return line."},{1994,"Compact dry sump","Shorten the lines and steady oil pressure."},{}}}
}};
constexpr std::array<std::array<Modification,2>,5> targets{{
    {{{0,1,9,1},{0,2,17,3}}}, {{{0,-6,0,2},{0,-12,0,5}}}, {{{10,0,0,4},{20,0,0,8}}},
    {{{0,0,7,0},{0,0,13,2}}}, {{{0,2,0,-12},{0,4,0,-21}}}
}};
constexpr std::array<Modification,2> tail{{{0,-5,0,1},{0,-10,0,3}}};
constexpr std::array evolution{"Evolution","Radical"};
constexpr std::array outcomes{"Setback","On target","Breakthrough"};

const Brief& brief(int year,int department) {
    const auto& choices=briefs.at(static_cast<std::size_t>(department));
    for (auto it=choices.rbegin();it!=choices.rend();++it) if (it->year && it->year<=year) return *it;
    throw std::invalid_argument("This research area is unavailable.");
}

ResearchPlan proposal(int year,int department,int method,int skill) {
    bounds(department,0,4,"Choose a research department.");
    bounds(method,0,1,"Choose an evolution or radical study.");
    bounds(skill,0,100,"Invalid inherited research skill.");
    const auto& choice=brief(year,department);
    const auto& scope=department==0 && year==1967?tail:targets.at(static_cast<std::size_t>(department));
    const auto cost=std::array{19,24,26,18,16}.at(static_cast<std::size_t>(department))+method*14;
    return {choice.title,choice.aim,department,method,skill,cost,1+method,24+method*22-skill/5,
            5+method*8+skill/4,scope.at(static_cast<std::size_t>(method))};
}

ResearchPlan proposal(const Json& data,int department,int method) {
    bounds(department,0,4,"Choose a research department.");
    const auto specialty=std::array{3,1,0,1,2}.at(static_cast<std::size_t>(department));
    const auto staff=(2*designSkill(office(data),specialty)+planning(office(data)))/3;
    const auto skill=staff+floorDivide(output(data,department)-100,10)+integer(crew(data,department),"knowledge")/4;
    return proposal(year(data),department,method,std::clamp(skill,0,100));
}

ResearchPlan savedProposal(const Json& data,const Json& study) {
    const auto& plan=study["plan"];
    fields(plan,{"department","method","skill"},"Invalid research proposal.");
    return proposal(year(data),integer(plan,"department"),integer(plan,"method"),integer(plan,"skill"));
}

int outcome(const Json& data,const ResearchPlan& plan) {
    RandomStream rng(edition(data)+"/"+std::to_string(plan.department)+"/"+std::to_string(plan.method));
    const auto roll=integer(rng,0,99);
    return roll<plan.risk?0:roll>=100-plan.upside?2:1;
}

Json modJson(const Modification& mod) {
    return Json::object({{"hp",mod.hp},{"kg",mod.kg},{"grip",mod.grip},{"wear",mod.wear}});
}

struct Material {
    std::string_view name;
    int debut,mass,stiffness,transfer,life,fee,cost,repair;
};
constexpr std::array<Material,4> materials{{
    {"Riveted alloy",1967,62,104,99,980,2,11,3}, {"Honeycomb",1967,56,113,96,900,4,18,6},
    {"Glass fibre",1974,51,109,89,1140,5,25,9}, {"Carbon fibre",1981,44,130,87,1320,7,38,14}
}};
constexpr std::array layups{"Light","Balanced","Reinforced"};
constexpr int tubLimit=300;

const Material& material(int index) {return materials.at(static_cast<std::size_t>(index));}

int recipe(int material,int layup) {
    bounds(material,0,3,"Choose a material.");
    bounds(layup,0,2,"Choose a layup.");
    return 3*material+layup;
}

bool availableMaterial(const Json& data,int i) {
    return year(data)>=material(i).debut && (i!=3 || level(data,3)>0);
}

int quality(const Json& data) {
    const auto& study=item(data["research"]["studies"],1);
    const auto known=integer(crew(data,1),"knowledge")+integer(crew(data,4),"knowledge");
    return std::min(100,52+designSkill(office(data),1)/4+known/10+4*level(data,2)+6*level(data,3)+
                    (study.value("proven",0)>0?8:0));
}

Sample readSample(const Json& row) {
    fields(row,{"material","layup","quality"},"Invalid material sample.");
    return {integer(row,"material"),integer(row,"layup"),integer(row,"quality")};
}

const Json& sampleRecord(const Json& data,int index) {return item(data["materials"]["samples"],index);}

std::string sampleName(const Sample& sample) {
    return std::string(material(sample.material).name)+" / "+layups.at(static_cast<std::size_t>(sample.layup));
}

Json newTub(int index) {
    return Json::object({{"recipe",index},{"condition",1000},{"km",0},{"repaired",false},{"peak",0.},{"zone",0},{"residual",0.}});
}

double weekendDistance(const Json& hardware,std::size_t seat) {
    double distance=0;
    for (const auto role:{"practice","qualifying","race"}) if (present(hardware,role)) {
        size(hardware[role],career::gridSize,"Expected six hardware reports.");
        const auto mileage=hardware[role].at(seat)["km"].as_number();
        numeric(mileage,0,1e4,"Invalid hardware distance.");
        distance+=mileage;
    }
    return distance;
}

constexpr std::array fees{6,4,3,2,1};
constexpr std::array tunnelResolution{25,10,5,2,1};

bool sameRun(const Json& first,const Json& second) {
    for (const auto key:{"year","round_no","track","car","reference","candidate","level","ride"})
        if (first[key]!=second[key]) return false;
    return true;
}

int slotCount(const Json& data) {
    int remaining=1+level(data,4);
    for (const auto& row:array(data,"tunnel"))
        if (integer(row,"year")==year(data) && integer(row,"round_no")==rounds(data)+1) --remaining;
    return remaining;
}

void validateRun(const Json& run) {
    fields(run,{"year","round_no","track","car","reference","candidate","level","ride","laps"},"Invalid wind tunnel log.");
    const auto y=integer(run,"year"),r=integer(run,"round_no");
    bounds(y,1968,9999,"Invalid tunnel year.");
    bounds(r,1,totalRounds,"Invalid tunnel round.");
    bounds(integer(run,"car"),0,1,"Invalid tunnel car.");
    bounds(integer(run,"level"),0,4,"Invalid tunnel facility.");
    require(career::detail::circuitStem(run["track"].as_string()),"Invalid tunnel course.");
    const auto a=readWing(run["reference"]),b=readWing(run["candidate"]);
    require(a.stage>0 && a.stage==b.stage && a.quality==b.quality &&
            (a.front!=b.front || a.rear!=b.rear) && (a.stage==3)==career::periodRules(y,r-1).lowWingMounts,
            "Invalid wind tunnel comparison.");
    if (present(run,"ride")) Floor{std::min(1999,y),true,integer(run,"ride")}.validate();
    if (present(run,"laps")) {
        size(run["laps"],2,"Expected two validation laps.");
        for (const auto& lap:array(run,"laps")) numeric(lap.as_number(),.001,240,"Invalid validation lap.");
    }
}

bool currentRun(const Json& data,const Json& run) {
    if (integer(run,"year")!=year(data) || integer(run,"round_no")!=rounds(data)+1 || !open(data)) return false;
    const auto calendar=career::detail::calendar(season(data));
    if (std::ranges::find(calendar,run["track"].as_string())==calendar.end()) return false;
    const auto seat=integer(run,"car");
    const auto wing=readWing(item(data["aero"]["wings"],seat));
    const auto reference=readWing(run["reference"]);
    const auto& ground=optional(data,"ground");
    const auto ride=ground.value("tunnels",false)?item(ground["ride"],seat):Json();
    return wing.stage==reference.stage && wing.quality==reference.quality && ride==run["ride"];
}

} // namespace

Json newResearch() {
    return Json::object({{"fitted",Json::array({nullptr,nullptr})},{"studies",Json::array(Json::Array(5))}});
}

void deliverResearch(Json& data,int department) {
    auto& study=item(data["research"]["studies"],department);
    study["ready"]=rounds(data)+1;
    completeOffice(office(data));
    const auto plan=savedProposal(data,study);
    note(data,roundLabel(data)+"   "+std::string(plan.name)+"   "+outcomes.at(static_cast<std::size_t>(outcome(data,plan))));
}

Json prototypeModification(const Json& data,int department) {
    const auto& study=item(data["research"]["studies"],department);
    require(integer(study,"ready")!=0,"Wait for the prototype.");
    const auto plan=savedProposal(data,study);
    const auto result=static_cast<std::size_t>(outcome(data,plan));
    const auto scale=std::array{.5,1.,1.3}.at(result);
    const auto target=plan.target;
    const auto extra=(integer(study,"proven")?0:3)+(present(study,"test")?0:4)+std::array{5,0,-2}.at(result);
    return modJson({roundEven(target.hp*scale),target.kg<0?roundEven(target.kg*scale):target.kg,
                    roundEven(target.grip*scale),extra+(target.wear<0?roundEven(target.wear*scale):target.wear)});
}

void finishResearch(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    for (std::size_t seat=0;seat<2;++seat) {
        if (session.grid[seat].team!=0 || !result.finish[seat]) continue;
        const auto& fit=data["research"]["fitted"].at(seat);
        if (fit.is_null()) continue;
        auto& study=item(data["research"]["studies"],fit.get<int>());
        if (integer(study,"proven")) continue;
        study["proven"]=rounds(data);
        study["tester"]=seat;
        note(data,period(rounds(data))+"   "+std::string(brief(year(data),fit.get<int>()).title)+
             " proven   Second build released");
    }
}

void validateResearch(const Json& data) {
    constexpr std::string_view invalid="Invalid research records.";
    const auto& research=data["research"];
    fields(research,{"fitted","studies"},invalid);
    size(research["fitted"],2,invalid);
    size(research["studies"],5,invalid);
    const auto n=rounds(data);
    for (int i=0;i<5;++i) {
        const auto& study=item(research["studies"],i);
        const auto* job=jobFor(data,studies.at(static_cast<std::size_t>(i)));
        if (study.is_null()) {
            require(!job,invalid);
            continue;
        }
        fields(study,{"plan","ready","test","proven","tester"},invalid);
        const auto plan=savedProposal(data,study);
        const auto ready=integer(study,"ready"),proven=integer(study,"proven");
        bounds(ready,0,std::min(n+1,totalRounds),invalid);
        bounds(proven,0,n,invalid);
        require(plan.department==i && (ready>0)==(job==nullptr),invalid);
        if (job) require(integer(*job,"work")==plan.rounds*units,invalid);
        if (present(study,"test")) {
            require(ready>0,invalid);
            const auto& test=study["test"];
            fields(test,{"circuit","reference_ms","candidate_ms"},invalid);
            bounds(integer(test,"circuit"),ready-1,std::min(n,totalRounds-1),invalid);
            for (const auto key:{"reference_ms","candidate_ms"}) bounds(integer(test,key),1,240000,invalid);
        }
        if (proven) {
            const auto seat=integer(study,"tester");
            bounds(seat,0,1,invalid);
            require(ready>0 && ready<=proven && !item(item(season(data)["records"],proven-1)["finish"],seat).is_null(),invalid);
        } else require(study["tester"].is_null(),invalid);
    }
    for (const auto& fit:array(research,"fitted")) if (!fit.is_null()) {
        const auto idx=fit.get<int>();
        bounds(idx,0,4,invalid);
        const auto& study=item(research["studies"],idx);
        require(!study.is_null() && integer(study,"ready")>0,invalid);
        if (item(research["fitted"],0)==item(research["fitted"],1)) require(integer(study,"proven")>0,invalid);
    }
}

Json newMaterials() {
    return Json::object({{"samples",Json::array(Json::Array(12))},{"fitted",Json::array({nullptr,nullptr})},{"order",nullptr}});
}

Json buildModification(const Json& data,std::size_t seat,bool prototype) {
    const auto& research=data["research"]["fitted"].at(seat);
    auto build=prototype && !research.is_null()?prototypeModification(data,research.get<int>()):Json();
    const auto& tub=data["materials"]["fitted"].at(seat);
    if (tub.is_null()) return build;
    if (build.is_null()) build=modJson({});
    const auto idx=integer(tub,"recipe"),condition=integer(tub,"condition");
    const auto sample=readSample(sampleRecord(data,idx));
    const auto loss=(1000-condition)/50;
    add(build,"kg",sample.mass()-64);
    add(build,"grip",roundEven((sample.stiffness()-100)/2.)-loss);
    build["transfer"]=sample.transfer()+loss;
    build["recipe"]=idx;
    build["condition"]=condition;
    return build;
}

void fitModification(VehicleSetup& car,const Json& mod) {
    if (mod.is_null()) return;
    const auto kg=integer(mod,"kg");
    car.spec.inertia*=1+kg/car.spec.massKg;
    car.spec.massKg+=kg;
    car.spec.powerWatts+=745.7*integer(mod,"hp");
    car.grip+=.001*integer(mod,"grip");
    car.wearFactor+=.01*integer(mod,"wear");
    if (present(mod,"recipe")) car.shell=Shell::fromBuild(integer(mod,"recipe"),integer(mod,"transfer"),integer(mod,"condition"));
}

void deliverTub(Json& data) {
    const auto order=data["materials"]["order"];
    const auto seat=integer(order,"seat"),idx=integer(order,"recipe");
    item(data["materials"]["fitted"],seat)=newTub(idx);
    data["materials"]["order"]=nullptr;
    note(data,roundLabel(data)+"   Car "+std::string(cars.at(static_cast<std::size_t>(seat)))+"   "+
         sampleName(readSample(sampleRecord(data,idx)))+" fitted");
}

void finishMaterials(Json& data,const Json& grid,const Json& hardware) {
    for (std::size_t seat=0;seat<2;++seat) {
        if (!grid["cars"].at(seat).value("active_work",false)) continue;
        auto& tub=data["materials"]["fitted"].at(seat);
        if (tub.is_null()) continue;
        const auto& report=hardware["race"].at(seat);
        const auto sample=readSample(sampleRecord(data,integer(tub,"recipe")));
        const double km=weekendDistance(hardware,seat);
        auto loss=roundEven(1000*km/sample.life());
        const auto peak=report["peak"].as_number(),shock=report["shock"].as_number(),structural=report["loss"].as_number();
        numeric(peak,0,5.0000001,"Invalid maximum shell twist.");
        numeric(shock,0,1000,"Invalid impact wear.");
        numeric(structural,0,1000,"Invalid shell wear.");
        const auto zone=integer(report,"zone");
        bounds(zone,0,2,"Invalid section load.");
        tub["peak"]=roundEven(peak*1000)*.001;
        tub["zone"]=zone;
        const auto total=tub.value("residual",0.)+structural;
        const auto whole=static_cast<int>(total);
        loss+=whole;
        tub["residual"]=total-whole;
        if (!shock && flag(report,"impact")) {
            const auto damage=toFixed<double,Health::components>(report["damage"]);
            const auto residual=std::max(damage[static_cast<unsigned>(Work::front)],damage[static_cast<unsigned>(Work::rear)]);
            int fixes=0;
            const auto mask=(1u<<static_cast<unsigned>(Work::front))|(1u<<static_cast<unsigned>(Work::rear));
            for (const auto& row:array(report,"repairs")) if ((item(row,1).as_unsigned()&mask)!=0) ++fixes;
            loss+=roundEven((.4+4*residual+1.5*fixes)*sample.transfer());
        }
        add(tub,"km",roundEven(km));
        add(tub,"condition",-loss);
        if (integer(tub,"condition")<tubLimit) {
            tub=Json();
            note(data,period(rounds(data))+"   Car "+std::string(cars[seat])+"   Tub withdrawn, standard chassis fitted");
        } else if (loss) note(data,period(rounds(data))+"   Car "+std::string(cars[seat])+"   "+
            sampleName(sample)+"   "+std::to_string(integer(tub,"condition"))+" / 1000 life");
    }
}

void validateMaterials(const Json& data) {
    constexpr std::string_view invalid="Invalid materials records.";
    const auto& lab=data["materials"];
    fields(lab,{"samples","fitted","order"},invalid);
    size(lab["samples"],12,invalid);
    size(lab["fitted"],2,invalid);
    for (int i=0;i<12;++i) if (const auto& row=sampleRecord(data,i);!row.is_null()) {
        const auto sample=readSample(row);
        require(recipe(sample.material,sample.layup)==i && availableMaterial(data,sample.material),invalid);
        bounds(sample.quality,52,100,invalid);
    }
    for (const auto& tub:array(lab,"fitted")) if (!tub.is_null()) {
        if (tub.size()==4) fields(tub,{"recipe","condition","km","repaired"},invalid);
        else fields(tub,{"recipe","condition","km","repaired","peak","zone","residual"},invalid);
        const auto idx=integer(tub,"recipe");
        bounds(idx,0,11,invalid);
        bounds(integer(tub,"condition"),300,1000,invalid);
        bounds(integer(tub,"km"),0,1000000,invalid);
        bounds(tub.value("zone",0),0,2,invalid);
        numeric(tub.value("peak",0.),0,5,invalid);
        const auto balance=tub.value("residual",0.);
        require(balance>=0 && balance<1.,invalid);
        require(!sampleRecord(data,idx).is_null(),invalid);
        if (!rounds(data)) require(integer(tub,"condition")==1000 && !integer(tub,"km") && !flag(tub,"repaired"),invalid);
    }
    const auto* job=jobFor(data,tubJob);
    require((job!=nullptr)==present(lab,"order"),invalid);
    if (job) {
        const auto& order=lab["order"];
        bounds(integer(order,"seat"),0,1,invalid);
        const auto idx=integer(order,"recipe");
        bounds(idx,0,11,invalid);
        const auto sample=readSample(sampleRecord(data,idx));
        require(sample.rounds()*units==integer(*job,"work"),invalid);
    }
}

void validateTunnel(const Json& data) {
    const auto& runs=array(data,"tunnel");
    require(runs.size()<=24,"Too many wind tunnel logs.");
    int priorYear=0,priorRound=0,priorLevel=0,uses=0;
    for (std::size_t i=0;i<runs.size();++i) {
        const auto& run=runs[i];
        validateRun(run);
        const auto y=integer(run,"year"),r=integer(run,"round_no"),l=integer(run,"level");
        require(std::pair(y,r)<=std::pair(year(data),rounds(data)+1) &&
                std::pair(y,r)>=std::pair(priorYear,priorRound) && in(l,priorLevel,level(data,4)),
                "Inconsistent wind tunnel history.");
        if (y!=priorYear || r!=priorRound) uses=0;
        require(++uses<=l+1,"Tunnel quota exceeded.");
        for (std::size_t j=0;j<i;++j) require(!sameRun(run,runs[j]),"Duplicate wind tunnel booking.");
        priorYear=y;
        priorRound=r;
        priorLevel=l;
    }
}

} // namespace detail

using namespace detail;

ResearchPlan researchPlan(const career::Career& book,int department,int method) {return proposal(book.document(),department,method);}

void fundResearch(career::Career& book,const ResearchPlan& plan) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        require(plan==proposal(data,plan.department,plan.method),"Review the revised research proposal.");
        auto& study=item(data["research"]["studies"],plan.department);
        require(study.is_null(),"One design per department each year.");
        const auto project=studies.at(static_cast<std::size_t>(plan.department));
        const auto issue=projectIssue(data,project,units*plan.rounds);
        require(issue.empty(),issue);
        charge(data,plan.cost);
        study=Json::object({{"plan",Json::object({{"department",plan.department},{"method",plan.method},{"skill",plan.skill}})},
                            {"ready",0},{"test",nullptr},{"proven",0},{"tester",nullptr}});
        note(data,std::string(plan.name)+"   "+evolution.at(static_cast<std::size_t>(plan.method))+" research"+bill(plan.cost));
        if (preseason(data)) {
            deliverResearch(data,plan.department);
            completeJob(data,project);
        } else schedule(data,project,units*plan.rounds);
    });
}

void fitResearch(career::Career& book,int seat,std::optional<int> department) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        bounds(seat,0,1,"Choose car 07 or 08.");
        auto& fitted=data["research"]["fitted"];
        auto message=std::string("Standard car");
        if (department) {
            bounds(*department,0,4,"Choose a research department.");
            const auto& study=item(data["research"]["studies"],*department);
            require(study.value("ready",0)>0,"Wait for the prototype.");
            require(item(fitted,1-seat)!=Json(*department) || integer(study,"proven"),
                    "Finish a Grand Prix with this design before fitting both cars.");
            message=brief(year(data),*department).title;
        }
        item(fitted,seat)=department?Json(*department):Json();
        note(data,roundLabel(data)+"   Car "+std::string(cars.at(static_cast<std::size_t>(seat)))+"   "+message);
    });
}

Trial testResearch(career::Career& book,int department,const Stopwatch& drive) {
    const auto snapshot=book.document();
    requireOpen(snapshot);
    bounds(department,0,4,"Choose a research department.");
    const auto& study=item(snapshot["research"]["studies"],department);
    require(study.value("ready",0)>0 && !present(study,"test"),"An untested delivered prototype is required.");
    require(available(snapshot)>=4,"Insufficient funds after reserves.");
    auto spec=worksSession(book);
    auto& hardware=spec.setup["factory"]["cars"].at(0);
    const auto control=buildModification(snapshot,0,false);
    hardware["modification"]=control;
    hardware.as_object().erase("drawing");
    auto base=fit(spec,0,SessionRole::practice);
    auto candidate=base;
    fitModification(candidate,prototypeModification(snapshot,department));
    const auto report=drive(spec,0,base,candidate);
    validateTrial(report);
    book.mutate([&](Json& data) {
        require(data==snapshot,"The car changed while the trial was running.");
        charge(data,4);
        item(data["research"]["studies"],department)["test"]=Json::object({
            {"circuit",rounds(data)},{"reference_ms",roundEven(report.reference.seconds*1000)},
            {"candidate_ms",roundEven(report.candidate.seconds*1000)}});
        learn(data,department,2);
        note(data,std::string(brief(year(data),department).title)+"   Track test recorded"+bill(4));
    });
    return report;
}

int Sample::cost() const {return detail::material(material).cost+std::array{0,2,6}.at(static_cast<std::size_t>(layup));}
int Sample::rounds() const {return material>=2 || layup==2?2:1;}
int Sample::mass() const {return detail::material(material).mass+std::array{-6,0,7}.at(static_cast<std::size_t>(layup));}
int Sample::stiffness() const {
    const auto skin=(material<2?std::array{-10,0,7}:std::array{-7,0,9}).at(static_cast<std::size_t>(layup));
    return detail::material(material).stiffness+skin+floorDivide(quality-75,4);
}
int Sample::transfer() const {
    return detail::material(material).transfer+std::array{14,0,-11}.at(static_cast<std::size_t>(layup))-floorDivide(quality-75,5);
}
int Sample::life() const {
    return roundEven(detail::material(material).life*std::array{.68,1.,1.32}.at(static_cast<std::size_t>(layup))*(.6+quality/200.));
}
double Sample::peakLoad() const {return roundEven(200*std::pow(100./transfer(),1.5))*.01;}
double Sample::bendLoad(double mm) const {
    const auto rate=stiffness()/200.;
    const auto peak=peakLoad(),limit=peak/rate;
    const auto drop=std::array{.08,.23,.45,.68}.at(static_cast<std::size_t>(material));
    return mm<=limit?rate*mm:peak*std::max(0.,1-drop*(mm-limit));
}

Sample previewSample(const career::Career& book,int material,int layup) {
    const auto& data=book.document();
    const auto& signedSample=sampleRecord(data,recipe(material,layup));
    return signedSample.is_null()?Sample{material,layup,quality(data)}:readSample(signedSample);
}

Sample testSample(career::Career& book,int material,int layup) {
    Sample sample{};
    book.mutate([&](Json& data) {
        requireOpen(data);
        const auto idx=recipe(material,layup);
        require(availableMaterial(data,material),"This material requires a later season or a materials lab upgrade.");
        require(sampleRecord(data,idx).is_null(),"This sample has already passed.");
        RandomStream rng("coupon/"+edition(data)+"/"+std::to_string(material)+"/"+std::to_string(layup));
        sample={material,layup,std::clamp(quality(data)+integer(rng,-6,6),52,100)};
        const auto fee=detail::material(material).fee;
        charge(data,fee);
        item(data["materials"]["samples"],idx)=Json::object({{"material",material},{"layup",layup},{"quality",sample.quality}});
        note(data,sampleName(sample)+"   Coupon passed at "+std::to_string(sample.quality)+"% quality"+bill(fee));
    });
    return sample;
}

void buildTub(career::Career& book,int seat,int material,int layup) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        bounds(seat,0,1,"Choose car 07 or 08.");
        const auto idx=recipe(material,layup);
        const auto& signedSample=sampleRecord(data,idx);
        require(!signedSample.is_null(),"Test this construction first.");
        const auto& current=item(data["materials"]["fitted"],seat);
        require(current.value("recipe",-1)!=idx || integer(current,"condition")!=1000,"Already fitted at full strength.");
        const auto sample=readSample(signedSample);
        const auto issue=projectIssue(data,tubJob,units*sample.rounds());
        require(issue.empty(),issue);
        charge(data,sample.cost());
        data["materials"]["order"]=Json::object({{"seat",seat},{"recipe",idx}});
        note(data,"Car "+std::string(cars.at(static_cast<std::size_t>(seat)))+"   "+sampleName(sample)+"   New tub"+bill(sample.cost()));
        if (preseason(data)) {
            deliverTub(data);
            completeJob(data,tubJob);
        } else schedule(data,tubJob,units*sample.rounds());
    });
}

void repairTub(career::Career& book,int seat) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        bounds(seat,0,1,"Choose car 07 or 08.");
        auto& current=item(data["materials"]["fitted"],seat);
        require(!current.is_null() && integer(current,"condition")<1000 && !flag(current,"repaired"),
                "Only one repair per damaged tub.");
        require(data["materials"]["order"].value("seat",-1)!=seat,"A replacement is already on order.");
        const auto sample=readSample(sampleRecord(data,integer(current,"recipe")));
        const auto cost=material(sample.material).repair;
        charge(data,cost);
        current["condition"]=1000;
        current["repaired"]=true;
        current["residual"]=0.;
        if (!current.contains("peak")) {
            current["peak"]=0.;
            current["zone"]=0;
        }
        note(data,"Car "+std::string(cars.at(static_cast<std::size_t>(seat)))+"   Tub repaired"+bill(cost));
    });
}

std::optional<double> TunnelBalance::bias() const {return load()?std::optional(100.*front/load()):std::nullopt;}
std::optional<double> TunnelBalance::efficiency() const {return drag?std::optional(double(load())/drag):std::nullopt;}

TunnelBalance measure(const Wings& wings,int kmh,std::optional<Floor> floor,int resolution) {
    bounds(kmh,0,700,"Invalid wind tunnel speed.");
    bounds(resolution,1,100,"Invalid tunnel instrument resolution.");
    const auto speed=kmh/3.6;
    auto loads=wings.forces(speed);
    if (floor && floor->active) {
        const auto underbody=floor->sample(speed);
        loads.front+=underbody.load*(1.03/2.45);
        loads.rear+=underbody.load*(1-1.03/2.45);
        loads.drag+=underbody.drag;
    }
    const auto display=[&](double n) {return roundEven(n/resolution)*resolution;};
    return {display(loads.front),display(loads.rear),display(loads.drag)};
}

int tunnelSlots(const career::Career& book) {return slotCount(book.document());}

std::size_t recordTunnel(career::Career& book,int seat,std::string_view track,int frontA,int rearA,int frontB,int rearB) {
    std::size_t index=0;
    book.mutate([&](Json& data) {
        requireOpen(data);
        bounds(seat,0,1,"Choose car 07 or 08.");
        const auto wing=readWing(item(data["aero"]["wings"],seat));
        require(wing.stage!=0,"Build wings before entering the tunnel.");
        const auto& ground=optional(data,"ground");
        const auto ride=ground.value("tunnels",false)?item(ground["ride"],seat):Json();
        const auto current=level(data,4);
        const auto run=Json::object({{"year",year(data)},{"round_no",rounds(data)+1},{"track",track},{"car",seat},
            {"reference",wingJson({wing.stage,frontA,rearA,wing.quality})},
            {"candidate",wingJson({wing.stage,frontB,rearB,wing.quality})},{"level",current},{"ride",ride},{"laps",nullptr}});
        validateRun(run);
        require(currentRun(data,run),"The car or circuit changed. Set up another test.");
        auto& runs=data["tunnel"].as_array();
        require(std::ranges::none_of(runs,[&](const Json& old) {return sameRun(old,run);}),"Already tested. Open the run log.");
        require(slotCount(data)>0,"No slots left. Race to open the next test window.");
        const auto cost=fees.at(static_cast<std::size_t>(current));
        charge(data,cost);
        learn(data,0,2);
        note(data,roundLabel(data)+"   Wind tunnel   Car "+std::string(cars.at(static_cast<std::size_t>(seat)))+bill(cost));
        runs.push_back(run);
        if (runs.size()>24) runs.erase(runs.begin());
        index=runs.size()-1;
    });
    return index;
}

Trial testTunnel(career::Career& book,std::size_t run,const Stopwatch& drive) {
    const auto snapshot=book.document();
    const auto& setup=snapshot["tunnel"].at(run);
    require(currentRun(snapshot,setup) && !present(setup,"laps"),"This tunnel run is outside its current test window.");
    const auto seat=setup["car"].get<std::size_t>();
    auto spec=worksSession(book);
    spec.track=setup["track"].as_string();
    spec.path.clear();
    auto baseline=fit(spec,seat,SessionRole::practice);
    baseline.wing=readWing(setup["reference"]);
    auto candidate=baseline;
    candidate.wing=readWing(setup["candidate"]);
    const auto report=drive(spec,seat,baseline,candidate);
    validateTrial(report);
    book.mutate([&](Json& data) {
        require(data==snapshot,"The car changed while the trial was running.");
        data["tunnel"].at(run)["laps"]=Json::array({report.reference.seconds,report.candidate.seconds});
    });
    return report;
}

} // namespace df::factory
