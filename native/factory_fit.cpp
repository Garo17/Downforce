#include "factory_internal.hpp"
#include "equipment.hpp"
#include "live.hpp"
#include "office.hpp"
#include "federation.hpp"
#include "race.hpp"

namespace df::factory {
namespace detail {
namespace {

AxleSuspension readAxle(const Json& row) {
    fields(row,{"spring","bump","rebound","bar","height"},"Invalid axle setup.");
    const AxleSuspension axle{integer(row,"spring"),integer(row,"bump"),integer(row,"rebound"),
                              integer(row,"bar"),integer(row,"height")};
    stepped(axle.spring,20,160,5);
    stepped(axle.bump,500,5000,100);
    stepped(axle.rebound,500,7000,100);
    stepped(axle.bar,0,100,5);
    stepped(axle.height,12,100,2);
    return axle;
}

WheelGeometry readGeometry(const Json& row) {
    fields(row,{"front_camber","rear_camber","caster","front_toe","rear_toe"},"Invalid wheel alignment.");
    const WheelGeometry geometry{integer(row,"front_camber"),integer(row,"rear_camber"),integer(row,"caster"),
                                 integer(row,"front_toe"),integer(row,"rear_toe")};
    stepped(geometry.frontCamber,-500,200,10);
    stepped(geometry.rearCamber,-500,200,10);
    stepped(geometry.caster,0,1200,25);
    stepped(geometry.frontToe,-100,100,5);
    stepped(geometry.rearToe,-100,100,5);
    return geometry;
}

WheelSuspension readSuspension(const Json& row,int year) {
    require(row.is_object() && (row.size()==2 || (row.size()==3 && row.contains("geometry"))),"Invalid suspension setup.");
    WheelSuspension suspension;
    suspension.front=readAxle(row["front"]);
    suspension.rear=readAxle(row["rear"]);
    if (row.contains("geometry")) suspension.geometry=readGeometry(row["geometry"]);
    require(year!=1981 || std::min(suspension.front.height,suspension.rear.height)>=60,
            "In 1981 both axles must clear 60 mm at rest.");
    return suspension;
}

WheelBrakeSetup readBrakes(const Json& row) {
    fields(row,{"bias","pressure","front","rear"},"Invalid brake setup.");
    WheelBrakeSetup result;
    result.bias=integer(row,"bias");
    result.pressure=integer(row,"pressure");
    result.frontDuct=integer(row,"front");
    result.rearDuct=integer(row,"rear");
    stepped(result.bias,48,72,1);
    stepped(result.pressure,70,120,5);
    stepped(result.frontDuct,1,5,1);
    stepped(result.rearDuct,1,5,1);
    return result;
}

GearSetup readGears(const Json& row,int year) {
    const auto trim=row.contains("mode") || row.contains("bite");
    if (trim) fields(row,{"ratios","final","power","coast","preload","paddles","mode","bite"},"Invalid gearbox setup.");
    else fields(row,{"ratios","final","power","coast","preload","paddles"},"Invalid gearbox setup.");
    GearSetup setup;
    setup.ratios={};
    setup.count=count(row["ratios"]);
    require(in(setup.count,4,year<1977?5:6),"This gearbox is unavailable for the selected year.");
    for (int i=0;i<setup.count;++i) setup.ratios.at(static_cast<std::size_t>(i))=item(row["ratios"],i).get<int>();
    setup.finalDrive=integer(row,"final");
    setup.power=integer(row,"power");
    setup.coast=integer(row,"coast");
    setup.preload=integer(row,"preload");
    setup.paddles=flag(row,"paddles");
    setup.mode=row.value("mode",1);
    setup.bite=row.value("bite",50);
    require(!setup.paddles || year>=1989,"Paddle shift is unavailable for the selected year.");
    (void)setup.speeds();
    return setup;
}

const Json& garageRow(const Json& setup,std::string_view key,std::size_t seat) {
    return rowOrNull(optional(setup,key),seat);
}

void setGarage(career::Career& book,std::string_view key,Json pair) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        auto& sheet=season(data);
        if (pair.is_null()) sheet.as_object().erase(std::string(key));
        else sheet[key]=std::move(pair);
        validateGarage(sheet,era(data));
    });
}

void rideHeight(VehicleSetup& car) {
    if (car.floor.active) car.wheels.suspension.front.height=car.wheels.suspension.rear.height=car.floor.height();
    else if (car.floor.year==1981) car.wheels.suspension.front.height=car.wheels.suspension.rear.height=60;
}

std::size_t stableSeat(const career::SessionSpec& session,std::size_t entry) {
    if (entry==5 && present(session.setup,"works_chassis"))
        return static_cast<std::size_t>(integer(session.setup,"works_chassis"));
    return entry;
}

const Json& hardwareRow(const career::SessionSpec& session,std::size_t seat) {
    return rowOrNull(optional(optional(session.setup,"factory"),"cars"),seat);
}

std::string_view roleName(SessionRole role) {
    switch (role) {
        case SessionRole::practice:return "practice";
        case SessionRole::qualifying:return "qualifying";
        case SessionRole::race:return "race";
    }
    throw std::invalid_argument("Unknown weekend engine role.");
}

bool serviceMatches(const Repairs& jobs,int family,const Wings& wing) {
    const auto has=[&](Work work) {return jobs[static_cast<unsigned>(work)];};
    switch (family) {
        case 0:return has(Work::gearbox);
        case 1:return has(Work::front) || has(Work::rear);
        case 2:return has(Work::brakes);
        case 3:return hasWing(wing) && (!wing.front || has(Work::frontWing)) && (!wing.rear || has(Work::rearWing));
    }
    return false;
}

} // namespace

void applyGarage(VehicleSetup& car,const Json& setup,std::size_t seat) {
    const auto year=car.spec.year;
    if (const auto& row=garageRow(setup,"suspension",seat);!row.is_null()) car.wheels.suspension=readSuspension(row,year);
    if (const auto& row=garageRow(setup,"brake_setup",seat);!row.is_null()) {
        const auto material=car.wheels.brakes.material;
        car.wheels.brakes=readBrakes(row);
        car.wheels.brakes.material=material;
    }
    if (const auto& row=garageRow(setup,"gear_setup",seat);!row.is_null()) car.engine.gearbox=readGears(row,year);
    equipment::apply(car,setup,seat);
}

void validateGarage(const Json& setup,int year) {
    equipment::validate(setup,year);
    for (const auto key:{"suspension","brake_setup","gear_setup"}) {
        const auto& pair=optional(setup,key);
        if (pair.is_null()) continue;
        size(pair,2,"Expected a garage setup for each works car.");
        require(!item(pair,0).is_null() || !item(pair,1).is_null(),"An empty setup must use the factory settings.");
        if (std::string_view(key)!="suspension") require(!item(pair,0).is_null() && !item(pair,1).is_null(),
                            "Both works cars require explicit brake or gearbox settings.");
    }
    auto test=VehicleSetup::grandPrix(year,0,year==1986,false);
    for (std::size_t seat=0;seat<2;++seat) applyGarage(test,setup,seat);
}

career::SessionSpec worksSession(const career::Career& book) {
    const auto& data=book.document();
    if (const auto session=book.nextSession();session && session->kind==career::SessionKind::Championship) return *session;
    requireOpen(data);
    career::SessionSpec session;
    session.year=year(data);
    session.round=rounds(data);
    session.track=book.currentTrack();
    session.weather="dry";
    session.reliability="off";
    session.rules=book.rules();
    session.seed=(season(data)["seed"].get<std::uint32_t>()+1009u*static_cast<unsigned>(rounds(data)));
    session.setup=Json::object({{"formula",Json::object({{"year",era(data)},{"turbo",flag(data,"turbo")}})},
                                {"wings",data["aero"]["wings"]}});
    for (const auto key:{"suppliers","ground"}) if (present(data,key)) session.setup[key]=data[key];
    for (const auto key:{"suspension","brake_setup","gear_setup"}) if (present(season(data),key))
        session.setup[key]=season(data)[key];
    if (present(data,"campaign")) {
        const auto& world=data["campaign"];
        session.setup["components"]=world["config"]["components"];
        session.setup["engines"]=world["config"]["engines"];
    }
    const auto& ground=optional(data,"ground");
    for (std::size_t seat=0;seat<session.grid.size();++seat) {
        auto& car=session.grid[seat];
        car.carNumber=static_cast<int>(seat)+7;
        car.modelSlot=static_cast<int>(seat);
        car.team=static_cast<int>(seat/2);
        car.name="Works test driver";
        car.design=data["designs"].at(seat/2);
        car.turbo=seat<2?flag(data,"turbo"):seat<4?session.rules.turboAllowed:in(era(data),1982,1986);
        car.tunnels=seat<2?ground.value("tunnels",false):seat<4?session.rules.tunnelsAllowed:in(era(data),1979,1982);
        if (seat<2 && car.tunnels) car.ride=ground["ride"].at(seat).get<int>();
    }
    session.setup["factory"]=sessionHardware(data,session);
    return session;
}

void validateTrial(const Trial& result,bool fullTrace) {
    for (const auto lap:{&result.reference,&result.candidate}) {
        numeric(lap->seconds,.001,240,"Finish both validation laps.");
        if (!fullTrace) continue;
        require(lap->cornerSpeed>0 && lap->cornerSpeed<=lap->topSpeed && lap->topSpeed<700,"Invalid trial speeds.");
        double sum=0;
        for (const auto sector:lap->sectors) {
            require(sector>0 && sector<240,"Invalid trial sector.");
            sum+=sector;
        }
        require(std::abs(sum-lap->seconds)<1e-6,"Trial sectors differ from lap time.");
        for (const auto speed:lap->speeds) numeric(speed,.001,lap->topSpeed+1e-6,"Invalid trial speed trace.");
    }
}

} // namespace detail

using namespace detail;

void setSuspension(career::Career& book,Json pair) {setGarage(book,"suspension",std::move(pair));}
void setBrakes(career::Career& book,Json pair) {setGarage(book,"brake_setup",std::move(pair));}
void setGearbox(career::Career& book,Json pair) {setGarage(book,"gear_setup",std::move(pair));}

void applyWeekendSetup(Json& season,const Json& changes,int year) {
    for (const auto& [key,pair]:changes.as_object()) {
        require(key=="suspension" || key=="brake_setup" || key=="gear_setup","Unknown weekend setup.");
        if (pair.is_null()) season.as_object().erase(key);
        else season[key]=pair;
    }
    validateGarage(season,year);
}

Json sessionHardware(const Json& data,const career::SessionSpec& session) {
    if (!data.contains("market")) return {};
    auto rows=Json::array();
    const auto& world=optional(data,"campaign");
    const auto& motors=optional(world,"motors");
    const auto mode=motors.value("mode","Standard");
    int motorHp=0, motorWear=100;
    if (!motors.is_null()) {
        const auto& config=world["config"]["engines"];
        const auto development=motors.value("development",0);
        if (mode=="In-house") {
            const auto& country=item(world["config"]["countries"],world.value("base",0));
            motorHp=2*integer(country,"industry")+4*development;
            motorWear=std::min(135,integer(config,"wear_percent")+6-development);
        } else if (mode=="Works") {
            motorHp=integer(config,"works_hp");
            motorWear=integer(config,"wear_percent");
        } else if (mode=="Lease") {
            motorHp=-3;
            motorWear=94;
        }
    }
    const auto drawing=activeDrawing(data);
    const auto& invention=optional(world,"innovation");
    const auto& sources=optional(session.setup,"engine_sources");
    const auto& condition=optional(session.setup,"condition");
    for (std::size_t i=0;i<session.grid.size();++i) {
        auto row=Json::object();
        const auto& driver=session.grid[i];
        const auto seat=stableSeat(session,i);
        const auto team=std::clamp(driver.team,0,2);
        const bool purchased=i==5 && present(session.setup,"customer");
        const auto source=rowOrNull(sources,i).is_null()?team:sources.at(i).get<int>();
        row["source"]=source;
        row["condition"]=rowOrNull(condition,i).is_null()?100:condition.at(i).get<int>();
        row["active_work"]=seat<2 && driver.team==0;
        if (seat<2 && driver.team==0) {
            row["modification"]=buildModification(data,seat);
            row["parts"]=partLineup(data,seat);
        }
        if (!drawing.is_null() && i==static_cast<std::size_t>(integer(drawing,"seat")) && driver.team==0)
            row["drawing"]=drawing;
        if (source==0 && !purchased) {
            row["motor_hp"]=motorHp;
            row["motor_wear"]=motorWear;
            row["motor_name"]=mode=="In-house"?item(data["teams"],0).as_string()+" S"+std::to_string(motors.value("development",0)+1):"";
        }
        const auto& labs=optional(invention,"labs");
        int device=-1;
        if (purchased && present(world,"chassis")) {
            const auto& delivered=world["chassis"]["delivered"];
            if (present(delivered,driver.teamName)) {
                const auto& frame=item(world["chassis"]["frames"],integer(delivered,driver.teamName));
                device=frame.value("invention",-1);
            }
        } else if (driver.team>=0 && !rowOrNull(labs,static_cast<std::size_t>(driver.team)).is_null())
            device=labs.at(static_cast<std::size_t>(driver.team)).value("fitted",-1);
        if (device>=0) {
            const auto& patent=item(invention["patents"],device);
            const auto& disabled=optional(optional(world,"federation"),"disabled");
            if (disabled.is_null() || !career::detail::has(disabled,patent["part"])) {
                row["invention"]=patent["actual"];
                row["invention_id"]=device;
            }
        }
        rows.push_back(std::move(row));
    }
    const auto batch=optional(session.setup,"components").value("batch_risk",0);
    return Json::object({{"cars",std::move(rows)},{"engines",engineAllocation(data,session)},
        {"batch_id",(seed(data)*1000u+static_cast<unsigned>(session.year*12+rounds(data)/3))&0xffffffffu},
        {"batch_risk",batch}});
}

VehicleSetup fit(const career::SessionSpec& session,std::size_t i,SessionRole role) {
    const auto& driver=session.grid.at(i);
    const auto& row=hardwareRow(session,i);
    const auto seat=stableSeat(session,i);
    const auto team=std::clamp(driver.team,0,2);
    const bool purchased=i==5 && present(session.setup,"customer");
    const auto& customer=optional(session.setup,"customer_engine");
    const auto source=row.value("source",team);
    const auto physicalYear=session.rules.year;
    bool turbo=driver.turbo;
    if (purchased) turbo=customer.value("turbo",turbo);
    else if (source!=team) turbo=source==0?optional(session.setup,"formula").value("turbo",false):
                                         source==1?session.rules.turboAllowed:in(physicalYear,1982,1986);
    turbo=session.rules.turboRequired || (turbo && session.rules.turboAllowed);
    const auto& supply=purchased?optional(customer,"supplier"):rowOrNull(optional(session.setup,"suppliers"),static_cast<std::size_t>(source));
    const auto& design=driver.design;
    const auto& modification=optional(row,"modification");
    const auto chassis=design.value("chassis",0),reliability=design.value("reliability",0);
    const auto upgrade=modification.value("hp",0);
    auto hp=440.+8*design.value("engine",0)+upgrade;
    auto fitted=VehicleSetup::grandPrix(physicalYear,source,turbo,driver.tunnels);
    auto mass=600.-4*chassis;
    auto grip=1+.006*chassis;
    auto wear=1-.07*reliability;
    if (!purchased && source!=team && source==0)
        hp=440.+8*session.grid[0].design.value("engine",0)+optional(hardwareRow(session,0),"modification").value("hp",0);
    fitted.spec=powertrain(purchased?customer.value("year",physicalYear):physicalYear,source,hp,turbo,supply);
    if (purchased) {
        const auto inherited=toFixed<int,4>(session.setup["customer"]);
        fitted.spec.year=physicalYear;
        fitted.spec.rules=engineRules(physicalYear);
        if (fitted.spec.turbo && fitted.spec.rules.boostCap)
            fitted.spec.turbo->boost=std::min(fitted.spec.turbo->boost,*fitted.spec.rules.boostCap);
        fitted.spec.powerWatts=inherited[0]*745.7;
        fitted.spec.supplierWear=customer.value("wear",1.0);
        mass=inherited[1];
        grip=inherited[2]*.001;
        wear=inherited[3]*.01;
        fitted.wing=readWing(optional(session.setup,"customer_wing"));
        const auto& floor=optional(session.setup,"customer_floor");
        fitted.floor={physicalYear,floor.value("active",false),floor.value("ride",1)};
    } else {
        fitted.spec.powerWatts-=upgrade*745.7;
        fitted.spec.supplierWear*=row.value("motor_wear",100)*.01;
        fitted.spec.powerWatts+=row.value("motor_hp",0)*745.7;
        fitted.wing=readWing(rowOrNull(optional(session.setup,"wings"),seat));
        fitted.floor.ride=driver.tunnels?session.grid.at(seat).ride:1;
    }
    fitted.spec.massKg=mass;
    fitted.spec.inertia=760*mass/600;
    fitted.grip=grip;
    fitted.wearFactor=wear;
    fitted.spec.carNumber=driver.carNumber;
    fitted.spec.rules.refuelling=session.rules.refuelling;
    fitted.spec.rules.fuelLitres=session.rules.fuelLitres.value_or(0);
    if (session.rules.manifoldBar) fitted.spec.rules.boostCap=*session.rules.manifoldBar-1;
    fitted.engine.failures=session.reliability!="off";
    fitted.engine.raceLaps=role==SessionRole::race?session.laps:0;
    fitted.wheels.brakes.material=brakeMaterialFor(physicalYear,reliability);
    rideHeight(fitted);
    if (seat<2 && !purchased) applyGarage(fitted,session.setup,seat);
    fitModification(fitted,modification);
    applyDrawing(fitted,optional(optional(row,"drawing"),"drawing"));
    fitParts(fitted,optional(row,"parts"),std::nullopt);
    const auto& component=optional(session.setup,"components");
    const auto& patent=optional(row,"invention");
    auto ballast=[&](int kg){
        fitted.spec.inertia*=1+kg/fitted.spec.massKg;
        fitted.spec.massKg+=kg;
    };
    ballast(patent.value("kg",0));
    fitted.spec.powerWatts=(fitted.spec.powerWatts+patent.value("hp",0)*745.7)*driver.powerScale;
    fitted.grip+=.001*patent.value("grip",0);
    const auto condition=row.value("condition",100);
    fitted.grip*=1-(100-condition)*.0002;
    const auto& adapted=optional(optional(session.setup,"safety"),"adapted");
    if (!adapted.is_null() && adapted.at(i).as_bool()) {
        fitted.spec.massKg+=federation::adaptedMassKg;
        fitted.spec.inertia+=federation::adaptedMassKg*fitted.spec.inertia/fitted.spec.massKg;
    }
    ballast(component.value("mass_kg",0));
    fitted.grip+=.001*component.value("grip_per_mille",0);
    fitted.wearFactor*=(1+(100-condition)*.002)*(1+patent.value("wear",0)*.01);
    const auto tyre=df::office::tyreSupply(session,i);
    auto& tyres=fitted.wheels.tyres;
    tyres.dryGrip=tyre.dryGrip;
    tyres.wetGrip=tyre.wetGrip;
    tyres.dryWear=tyre.dryWear;
    tyres.wetWear=tyre.wetWear;
    tyres.evacuation=tyre.evacuation;
    if (const auto unit=startingEngine(session,i,role)) fitted.engine.tune=unit->tune;
    fitted.engine.engineMode=runningMode(optional(optional(session.setup,"factory"),"engines"),i,role);
    fitted.validate();
    return fitted;
}

Health startingHealth(const career::SessionSpec& session,std::size_t entry,SessionRole role) {
    Health health;
    const auto& row=hardwareRow(session,entry);
    const auto& mod=optional(row,"modification");
    health.transfer=mod.value("transfer",100)*.01;
    auto unused=VehicleSetup{};
    fitParts(unused,optional(row,"parts"),&health);
    if (const auto engine=startingEngine(session,entry,role)) health[Work::engine]=engine->life.block;
    return health;
}

std::optional<EngineUnitState> startingEngine(const career::SessionSpec& session,std::size_t entry,SessionRole role) {
    const auto& allocation=optional(optional(session.setup,"factory"),"engines");
    const auto& local=optional(session.setup,"ignition_stock");
    if (entry<2 && allocation.is_null() && !local.is_null()) return readUnit(local["units"].at(entry));
    const auto unit=pickUnit(allocation,entry,role);
    if (unit.is_null()) return {};
    return readUnit(unit);
}

int revision(const career::SessionSpec& session,std::size_t entry,SessionRole role) {
    const auto& allocation=optional(optional(session.setup,"factory"),"engines");
    return pickUnit(allocation,entry,role).value("revision",0);
}

void applyService(const career::SessionSpec& session,std::size_t entry,Vehicle& vehicle,Health& health) {
    const auto& parts=optional(hardwareRow(session,entry),"parts");
    const auto& reserve=optional(parts,"spare");
    if (reserve.is_null() || health.repairs.empty()) return;
    const auto family=item(reserve,0).get<int>();
    if (!serviceMatches(health.repairs.back().second,family,vehicle.setup.wing)) return;
    if (std::ranges::any_of(health.repairs.begin(),health.repairs.end()-1,[&](const auto& service) {
        return serviceMatches(service.second,family,vehicle.setup.wing);
    })) return;
    auto base=VehicleSetup{};
    base.wing=readWing(rowOrNull(optional(session.setup,"wings"),stableSeat(session,entry)));
    applyDrawing(base,optional(optional(hardwareRow(session,entry),"drawing"),"drawing"));
    vehicle.setup.wing=base.wing;
    fitParts(vehicle.setup,parts,&health,family);
}

Json captureHardware(const Race& race,SessionRole role) {
    auto rows=Json::array();
    for (std::size_t i=0;i<race.cars.size();++i) {
        const auto& vehicle=race.vehicle(i);
        const auto& car=race.cars[i];
        const auto& live=race.live();
        const Health stock;
        const auto& health=live?live->entries.at(i).health:stock;
        auto repairs=Json::array();
        for (const auto& [lap,jobs]:health.repairs) repairs.push_back(Json::array({lap,jobs.to_ullong()}));
        auto row=Json::object({{"km",std::max(0.,race.progress(i))*.001},{"length",race.length()},
            {"damage",toArray(health.damage)},{"loss",vehicle.flex?vehicle.flex->loss():0.},
            {"shock",vehicle.flex?vehicle.flex->shock:0.},{"peak",vehicle.flex?vehicle.flex->peak:0.},
            {"zone",vehicle.flex?std::ranges::max_element(vehicle.flex->maxima)-vehicle.flex->maxima.begin():0},
            {"impact",health.lastImpact>=0},{"repairs",std::move(repairs)},{"engine",engineTelemetry(vehicle.engine.captureEngine())},
            {"reason",live?live->entries.at(i).reason:""},{"best",car.best>0?Json(car.best):Json()}});
        rows.push_back(std::move(row));
    }
    return Json::object({{std::string(roleName(role)),std::move(rows)}});
}

Json betweenRuns(career::SessionSpec& working,const Race& race,SessionRole completed) {
    auto fresh=captureHardware(race,completed);
    if (present(working.setup,"ignition_stock")) {
        auto& stockUnits=working.setup["ignition_stock"]["units"];
        for (std::size_t seat=0;seat<2;++seat)
            stockUnits.at(seat)["ignition"]=fresh[roleName(completed)].at(seat)["engine"]["ignition"];
    }
    if (!present(working.setup,"factory") || !present(working.setup["factory"],"engines")) return fresh;
    auto& factory=working.setup["factory"];
    auto engineBook=factory["engines"];
    const auto role=roleName(completed);
    const auto& report=fresh[role];
    captureEngineRun(engineBook,report,working.round+1,completed);
    auto accumulated=factory.value("timed",Json::object());
    const auto earlier=optional(accumulated,role);
    accumulated[role]=report;
    if (completed!=SessionRole::race && earlier.is_array()) {
        auto& total=accumulated[role];
        size(earlier,total.size(),"Invalid earlier factory telemetry.");
        for (std::size_t i=0;i<total.size();++i) total.at(i)["km"]=
            earlier.at(i)["km"].as_number()+total.at(i)["km"].as_number();
    }
    factory["engines"]=engineBook;
    factory["timed"]=accumulated;
    accumulated["engine_pool"]=std::move(engineBook);
    return accumulated;
}

Json buildArchive(const career::SessionSpec& session,const Race& race) {
    require(race.cars.size()==session.grid.size(),"The classified grid differs from the engineering entry.");
    auto sheets=Json::array(),damage=Json::array(),engines=Json::array(),inventions=Json::array();
    auto wings=Json::array(),floors=Json::array();
    auto original=session;
    if (original.setup.is_object()) {
        original.setup.as_object().erase("components");
        original.setup.as_object().erase("safety");
    }
    if (present(original.setup,"factory")) {
        for (auto& car:original.setup["factory"]["cars"].as_array()) {
            car["condition"]=100;
            car.as_object().erase("invention");
        }
    }
    for (std::size_t i=0;i<session.grid.size();++i) {
        original.grid[i].powerScale=1.;
        const auto fitted=fit(original,i);
        const auto& row=hardwareRow(session,i);
        inventions.push_back(row.value("invention_id",-1));
        const auto source=row.value("source",std::clamp(session.grid[i].team,0,2));
        const auto& prior=optional(session.setup,"customer_engine");
        const auto customer=i==5 && present(session.setup,"customer");
        const auto& contract=customer?optional(prior,"supplier"):rowOrNull(optional(session.setup,"suppliers"),static_cast<std::size_t>(source));
        const auto& health=race.live()?race.live()->entries.at(i).health:Health{};
        sheets.push_back(Json::array({roundEven(fitted.spec.powerWatts/745.7),roundEven(fitted.spec.massKg),
                                      roundEven(fitted.grip*1000),roundEven(fitted.wearFactor*100)}));
        wings.push_back(wingJson(fitted.wing));
        const auto floor=fitted.floor;
        floors.push_back(in(floor.year,1977,1983)?Json::object({{"year",floor.year},{"active",floor.active},{"ride",floor.ride}}):Json());
        double totalDamage=0.;
        for (const auto gauge:health.damage) totalDamage+=gauge;
        damage.push_back(totalDamage);
        auto title=row.value("motor_name","");
        if (title.empty()) {
            if (!contract.is_null()) title=supplier(customer?integer(prior,"year"):fitted.spec.year,contract.as_string()).name;
            else title=session.grid.at(static_cast<std::size_t>(source*2)).teamName+" "+std::string(fitted.spec.engine.code);
        }
        engines.push_back(customer?prior:Json::object({{"year",fitted.spec.year},{"source",source},
            {"turbo",fitted.spec.turbo.has_value()},{"supplier",contract},{"name",title},{"wear",fitted.spec.supplierWear}}));
    }
    return Json::object({{"buildSheets",std::move(sheets)},{"carDamage",std::move(damage)},
        {"engineSupplies",std::move(engines)},{"inventionIds",std::move(inventions)},
        {"buildWings",std::move(wings)},{"buildFloors",std::move(floors)}});
}

} // namespace df::factory
