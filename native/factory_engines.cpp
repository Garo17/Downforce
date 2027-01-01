#include "factory_internal.hpp"

namespace df::factory {
namespace detail {
namespace {

constexpr std::array gaps{14,7,14,14,7,14,7,14,14,7,14,0};
constexpr std::array<std::string_view,3> roles{"Practice","Qualifying","Race"};
constexpr std::array<std::string_view,3> sessions{"practice","qualifying","race"};
constexpr std::array<std::string_view,5> ignitionJobs{"Cold plugs","Standard plugs","Hot plugs","Plugs","Electrics"};
constexpr std::array ignitionCosts{300,300,300,300,900};
constexpr std::array ignitionMinutes{10,10,10,10,20};
constexpr std::array<std::string_view,6> engineParts{"Pistons","Rings","Rods","Crankshaft","Valves","Head gasket"};
constexpr std::array<std::string_view,6> failures{"Piston seizure","Broken piston ring","Thrown rod","Crankshaft fracture",
    "Dropped valve","Blown head gasket"};
constexpr std::array<std::string_view,18> causes{"","Mileage","Bore scuffing","Piston heat","Knock","Oil film loss",
    "Blow-by","Over-rev","High revs","Boost load","Journal wear","Torque fatigue","Valve float","Exhaust heat",
    "Coolant heat","Supplier","Pre-ignition","Detonation"};
constexpr int budget=24000,minutes=360;
constexpr std::string_view invalid="Invalid season engine register.";

Json tuneJson(const EngineTune& t) {
    for (const auto v:{t.cam,t.compression,t.friction,t.mixture,t.ignition}) bounds(v,-2,2,"Invalid engine tune.");
    auto row=Json::object({{"cam",t.cam},{"compression",t.compression},{"friction",t.friction}});
    if (t.mixture || t.ignition) {
        row["mixture"]=t.mixture;
        row["ignition"]=t.ignition;
    }
    return row;
}

EngineTune readTune(const Json& row) {
    if (row.is_null()) return {};
    if (row.contains("mixture") || row.contains("ignition"))
        fields(row,{"cam","compression","friction","mixture","ignition"},"Invalid engine tune.");
    else fields(row,{"cam","compression","friction"},"Invalid engine tune.");
    const EngineTune t{integer(row,"cam"),integer(row,"compression"),integer(row,"friction"),row.value("mixture",0),row.value("ignition",0)};
    (void)tuneJson(t);
    return t;
}

void appendHistory(Json& unit,std::string text) {
    auto& history=unit["history"].as_array();
    if (text.size()>52) {
        text.resize(52);
        while (!text.empty() && (static_cast<unsigned char>(text.back())&0xc0)==0x80) text.pop_back();
        if (!text.empty() && static_cast<unsigned char>(text.back())>=0xc0) text.pop_back();
    }
    history.emplace_back(std::move(text));
    if (history.size()>32) history.erase(history.begin());
}

std::string unitNumber(int car,int sequence) {return serial("",car)+"-"+std::to_string(sequence);}

Json newUnit(std::string_view serial,std::string_view role) {
    auto row=engineTelemetry({});
    row["serial"]=serial;
    row["role"]=role;
    row["history"]=Json::array();
    return row;
}

Json& stock(Json& data) {return season(data)["engine_stock"];}
const Json& stock(const Json& data) {return season(data)["engine_stock"];}
Json& engineAt(Json& bank,int seat,int slot) {return item(item(bank["units"],seat),slot);}
const Json& engineAt(const Json& bank,int seat,int slot) {return item(item(bank["units"],seat),slot);}
int fitted(const Json& bank,int seat) {return item(bank["fitted"],seat).get<int>();}

bool pending(const Json& register_,std::string_view unit) {
    return std::ranges::any_of(array(register_,"jobs"),[&](const Json& job) {return job["serial"].as_string()==unit;});
}

bool away(const Json& bank,const Json& unit) {
    return present(bank,"away") && career::detail::has(bank["away"],unit["serial"]);
}

std::pair<int,int> terms(std::string_view kind,const std::optional<Supplier>& offer) {
    if (kind=="Rebuild") return offer && offer->works?std::pair(5,7):std::pair(7,10);
    require(kind=="Replace","Choose a rebuild or a replacement engine.");
    return offer?std::pair(offer->price,offer->days):std::pair(15,14);
}

bool orderDate(int day) {
    for (int i=0;i<totalRounds;++i) if (dayAt(i)==day) return true;
    return false;
}

void serviceEngine(Json& unit,std::string_view work) {
    if (work=="Engine") {
        auto fresh=engineTelemetry({});
        for (const auto key:{"block","bearings","pump","internals"}) unit[key]=fresh[key];
        unit.as_object().erase("ignition");
    } else if (work=="Bearings") unit["bearings"]=0.;
    else if (work=="Pump") unit["pump"]=0.;
    else {
        const auto i=indexOf(engineParts,work);
        require(i>=0,"Unknown engine workshop operation.");
        unit["internals"]["wear"][work]=0.;
        unit["internals"]["cause"][work]="";
        if (work=="Pistons" && present(unit,"ignition")) {
            for (auto& plug:unit["ignition"]["plugs"].as_array()) plug["damage"]=0.;
        }
        auto& internals=unit["internals"];
        internals["failure"]="";
        double worst=0;
        for (std::size_t j=0;j<engineParts.size();++j) {
            const auto part=internals["wear"][engineParts[j]].as_number();
            if (part>worst) {
                worst=part;
                internals["failure"]=worst>=1?failures[j]:"";
            }
        }
    }
}

void sendUnit(Json& register_,Json& unit,std::string_view kind,int cost,int days) {
    const auto d=integer(register_,"day");
    register_["jobs"].push_back(Json::object({{"serial",unit["serial"]},{"kind",kind},{"cost",cost},{"due",d+days}}));
    auto& bank=register_["pool"];
    if (kind=="Rebuild") {
        if (!bank.contains("away")) bank["away"]=Json::array();
        bank["away"].push_back(unit["serial"]);
        std::ranges::sort(bank["away"].as_array(),{},[](const Json& id) {return id.as_string();});
    }
    appendHistory(unit,"Day "+std::to_string(d)+"  /  "+std::string(kind)+"  £"+std::to_string(cost)+"k  /  Due day "+
                  std::to_string(d+days));
}

void selectSlot(Json& bank,int seat,int slot) {item(bank["fitted"],seat)=slot;}

int chosenSlot(const Json& bank,int seat,SessionRole role) {
    const auto current=fitted(bank,seat);
    const auto& installed=engineAt(bank,seat,current);
    const auto& pins=optional(bank,"ignition_pins");
    if (seat<2 && !pins.is_null() && pins.at(seat).as_bool() && !away(bank,installed) && engineFailure(installed).empty())
        return current;
    if ((seat<2 && bank.value("manual",false)) ||
        (!away(bank,installed) && engineFailure(installed).empty() &&
         (item(bank["funds"],seat/2).get<int>()<1200 || item(bank["minutes"],seat/2).get<int>()<30))) return current;
    const auto desired=static_cast<int>(role);
    std::array<int,3> order{desired,(desired+1)%3,(desired+2)%3};
    std::sort(order.begin()+1,order.end());
    int selected=-1;
    double best=2.;
    for (const auto slot:order) {
        const auto& unit=engineAt(bank,seat,slot);
        if (away(bank,unit) || !engineFailure(unit).empty()) continue;
        const auto wear=readUnit(unit).severity();
        if (role!=SessionRole::race && wear<.65) return slot;
        if (selected<0 || (role==SessionRole::race && wear<best)) {
            selected=slot;
            best=wear;
        }
    }
    return selected<0?fitted(bank,seat):selected;
}

void captureEngine(Json& unit,const Json& telemetry,const Json& report,int round,SessionRole role) {
    const auto previous=readUnit(unit),current=readUnit(telemetry);
    require(current.life.kilometres+1e-7>=previous.life.kilometres && current.life.seconds+1e-7>=previous.life.seconds &&
            current.life.overrevs>=previous.life.overrevs,"Engine mileage regressed.");
    for (const auto key:{"km","seconds","overrevs","over_limit","block","bearings","pump","internals","ignition"})
        if (present(telemetry,key)) unit[key]=telemetry[key];
    const auto reason=report.value("reason","");
    if (reason=="Engine failure" || reason=="Overheating" || reason=="Oil failure") unit["block"]=1.;
    const auto action=std::string(roles.at(static_cast<std::size_t>(role)));
    appendHistory(unit,period(round)+"   "+action+"   "+std::to_string(roundEven(current.life.kilometres))+" km");
    if (!engineFailure(unit).empty()) appendHistory(unit,"Out  /  "+(reason.empty()?engineFailure(unit):reason));
}

void acceptAllocation(Json& data,Json& bank,const Json& initial,const Json& completed) {
    size(completed["units"],6,invalid);
    require(optional(initial,"away")==optional(completed,"away"),"A workshop cannot change factory deliveries.");
    for (int i=0;i<6;++i) {
        size(item(completed["units"],i),3,invalid);
        bounds(fitted(completed,i),0,2,invalid);
        require(!away(completed,engineAt(completed,i,fitted(completed,i))),"A fitted engine is away for factory rebuild.");
        for (int j=0;j<3;++j) {
            const auto& a=engineAt(initial,i,j);
            const auto& b=engineAt(completed,i,j);
            for (const auto field:{"serial","role","revision","tune"})
                require(optional(a,field)==optional(b,field),"Weekend engine identity differs from the season register.");
            const auto first=readUnit(a),last=readUnit(b);
            require(first.life.kilometres<=last.life.kilometres && first.life.seconds<=last.life.seconds &&
                    first.life.overrevs<=last.life.overrevs,"Engine odometer or running time regressed.");
            if (away(completed,b)) require(a==b,"An away engine accumulated workshop work.");
        }
    }
    for (int team=0;team<3;++team) {
        const auto available=item(initial["funds"],team).get<int>();
        const auto funds=item(completed["funds"],team).get<int>();
        bounds(funds,0,available,"Workshop funds exceeded the original allocation.");
        bounds(item(completed["minutes"],team).get<int>(),0,item(initial["minutes"],team).get<int>(),
               "Workshop preparation time exceeded the original allocation.");
        if (!team && contracted(data,0)) {
            const auto spent=available-funds;
            const auto credit=integer(data,"workshop_credit");
            const auto payment=(spent-credit+999)/1000;
            charge(data,payment);
            data["workshop_credit"]=credit+1000*payment-spent;
            if (payment) note(data,period(rounds(data))+"   Engine work"+bill(payment)+"   £"+
                              std::to_string(integer(data,"workshop_credit"))+" credit");
        }
    }
    bank=completed;
    bank.as_object().erase("manual");
    bank.as_object().erase("ignition_pins");
}

void deliver(Json& register_) {
    auto& bank=register_["pool"];
    auto& jobs=register_["jobs"];
    Json wait=Json::array();
    for (const auto& job:jobs.as_array()) {
        const auto d=integer(job,"due");
        if (d>integer(register_,"day")) {
            wait.push_back(job);
            continue;
        }
        const auto& serial=job["serial"].as_string();
        int seat=-1,slot=-1;
        for (int i=0;i<6;++i) for (int j=0;j<3;++j)
            if (engineAt(bank,i,j)["serial"].as_string()==serial) {seat=i;slot=j;}
        require(seat>=0 && slot>=0,"The engine in a completed order is missing.");
        auto& unit=engineAt(bank,seat,slot);
        const auto notice="Day "+std::to_string(d)+"  /  ";
        if (job["kind"].as_string()=="Rebuild") {
            serviceEngine(unit,"Engine");
            auto& gone=bank["away"].as_array();
            std::erase(gone,job["serial"]);
            appendHistory(unit,notice+"Factory rebuild complete");
        } else {
            if (!bank.contains("away")) bank["away"]=Json::array();
            const auto prefix=unitNumber(7+seat,0).substr(0,3);
            int number=1;
            for (const auto& row:array(bank,"units")) for (const auto& candidate:row.as_array())
                number+=candidate["serial"].as_string().starts_with(prefix);
            for (const auto& retired:array(register_,"retired")) number+=retired["serial"].as_string().starts_with(prefix);
            const auto fresh=unitNumber(7+seat,number);
            appendHistory(unit,notice+"Retired for "+fresh);
            register_["retired"].push_back(unit);
            auto replacement=newUnit(fresh,roles.at(static_cast<std::size_t>(slot)));
            if (present(unit,"revision")) {
                replacement["revision"]=unit["revision"];
                replacement["tune"]=unit["tune"];
            }
            appendHistory(replacement,notice+"New engine for "+serial);
            unit=std::move(replacement);
        }
    }
    jobs=std::move(wait);
}

void maintainRival(Json& data,int seat) {
    auto& register_=stock(data);
    auto& bank=register_["pool"];
    auto worst=-1;
    auto severity=0.;
    for (int slot=0;slot<3;++slot) {
        const auto& candidate=engineAt(bank,seat,slot);
        if (pending(register_,candidate["serial"].as_string())) continue;
        const auto score=readUnit(candidate).severity();
        if (score>severity) {severity=score;worst=slot;}
    }
    const auto supplier=contracted(data,seat/2);
    if (worst<0 || severity<(supplier && supplier->works?.38:.54)) return;
    const auto kind=severity>=.85?"Replace":"Rebuild";
    const auto [cost,days]=terms(kind,supplier);
    if (integer(register_,"day")+days>dayAt(totalRounds)) return;
    if (severity<.85 && fitted(bank,seat)==worst) {
        int best=-1;
        double score=2.;
        for (int slot=0;slot<3;++slot) {
            const auto& candidate=engineAt(bank,seat,slot);
            if (slot==worst || away(bank,candidate) || !engineFailure(candidate).empty()) continue;
            const auto wear=readUnit(candidate).severity();
            if (wear<score) {score=wear;best=slot;}
        }
        if (best<0) return;
        selectSlot(bank,seat,best);
    }
    sendUnit(register_,engineAt(bank,seat,worst),kind,cost,days);
}

Json testRecord(const Json& data,const EngineTune& tune,int mode) {
    bounds(mode,0,3,"Choose a dyno engine mode.");
    return Json::object({{"engine",design(data)["engine"]},{"reliability",design(data)["reliability"]},
        {"tune",tuneJson(tune)},{"mode",mode},{"round",rounds(data)+1},{"turbo",data["turbo"]},
        {"supplier",rowOrNull(optional(data,"suppliers"),0)}});
}

DynoReport pull(int year,const Json& test) {
    const auto hp=440.+8*integer(test,"engine");
    const auto wear=1-.07*integer(test,"reliability");
    auto spec=powertrain(year,0,hp,flag(test,"turbo"),test["supplier"]);
    return runDyno(spec,readTune(test["tune"]),integer(test,"mode"),wear*spec.supplierWear);
}

Json lab() {return Json::object({{"tests",Json::array()},{"proofs",Json::array()}});}

void deliverRevision(Json& data) {
    const auto& lab=optional(data,"engine_lab");
    if (!present(lab,"build") || integer(lab["build"],"due")!=rounds(data)) return;
    auto& active=data["engine_lab"];
    const auto test=active["build"]["test"];
    active["proofs"].push_back(test);
    active.as_object().erase("build");
    note(data,"Spec "+std::string(1,static_cast<char>('A'+active["proofs"].size()))+" ready for installation");
}

void signedTest(const Json& data,const Json& test) {
    fields(test,{"engine","reliability","tune","mode","round","turbo","supplier"},"Invalid dyno test record.");
    bounds(integer(test,"engine"),0,integer(design(data),"engine"),"Invalid tested engine rank.");
    bounds(integer(test,"reliability"),0,integer(design(data),"reliability"),"Invalid tested reliability.");
    bounds(integer(test,"mode"),0,3,"Invalid tested engine mode.");
    bounds(integer(test,"round"),1,std::min(totalRounds,rounds(data)+1),"Invalid tested round.");
    const auto rule=career::periodRules(year(data));
    const auto turbo=flag(test,"turbo");
    require(turbo?rule.turboAllowed:!rule.turboRequired,"Invalid dyno induction.");
    if (present(test,"supplier")) {
        require(test["supplier"]==rowOrNull(optional(data,"suppliers"),0) &&
                supplier(era(data),test["supplier"].as_string()).turbo==turbo,"Dyno supplier differs from the contract.");
    }
    (void)readTune(test["tune"]);
}

Json specTune(const Json& lab,int revision) {return revision==0?tuneJson({}):item(lab["proofs"],revision-1)["tune"];}

void validateRevision(const Json& lab,const Json& unit) {
    const auto revision=unit.value("revision",0);
    if (revision) {
        bounds(revision,1,count(lab["proofs"]),"Unknown works engine revision.");
        require(tuneJson(readTune(unit["tune"]))==specTune(lab,revision),"Fitted tune differs from the signed drawing.");
    }
}

void rivalRevision(Json& data,int team,int n) {
    if (!contracted(data,0)) return;
    const auto revision=n/4;
    const auto tune=team==1?EngineTune{revision,1,0}:EngineTune{-1,0,-revision};
    const auto& design=item(data["designs"],team);
    const auto turbo=team==1?career::periodRules(year(data)).turboAllowed:in(era(data),1982,1986);
    auto spec=powertrain(era(data),team,440+8*integer(design,"engine"),turbo,item(data["suppliers"],team));
    const auto report=runDyno(spec,tune,1,(1-.07*integer(design,"reliability"))*spec.supplierWear);
    if (report.warning!=DynoWarning::none) return;
    auto& register_=stock(data);
    bool built=false;
    for (int i=2*team;i<2*team+2;++i) for (int j=0;j<3;++j) {
        auto& unit=engineAt(register_["pool"],i,j);
        if (pending(register_,unit["serial"].as_string()) || !engineFailure(unit).empty()) continue;
        unit["revision"]=revision;
        unit["tune"]=tuneJson(tune);
        appendHistory(unit,roundLabel(data)+"   Factory spec "+std::string(1,static_cast<char>('A'+revision)));
        built=true;
    }
    if (built) note(data,roundLabel(data)+"   "+item(data["teams"],team).as_string()+"   Spec "+
                    std::string(1,static_cast<char>('A'+revision))+"   "+std::to_string(roundEven(report.peakPower().horsepower))+" hp");
}

} // namespace

Json engineTelemetry(const EngineUnitState& unit) {
    Json wear=Json::object(),cause=Json::object();
    std::string_view failed;
    for (std::size_t i=0;i<engineParts.size();++i) {
        wear[engineParts[i]]=std::clamp(unit.life.wear[i],0.,1.);
        cause[engineParts[i]]=causes.at(static_cast<std::size_t>(unit.life.cause[i]));
        if (failed.empty() && unit.life.wear[i]>=1.) failed=failures[i];
    }
    auto result=Json::object({{"internals",Json::object({{"wear",std::move(wear)},{"cause",std::move(cause)},{"failure",failed}})},
        {"km",unit.life.kilometres},{"seconds",unit.life.seconds},{"overrevs",unit.life.overrevs},{"over_limit",unit.life.overLimit},
        {"block",std::clamp(unit.life.block,0.,1.)},{"bearings",std::clamp(unit.bearings,0.,1.)},{"pump",std::clamp(unit.pump,0.,1.)}});
    if (unit.cylinders) {
        auto plugs=Json::array();
        for (int i=0;i<unit.cylinders;++i) {
            const auto& plug=unit.ignition.plugs.at(static_cast<std::size_t>(i));
            plugs.push_back(Json::object({{"temp",plug.temperature},{"wear",plug.wear},{"fouling",plug.fouling},
                {"damage",plug.damage},{"knock",plug.knock},{"preignition",plug.preignition},{"misses",plug.misses}}));
        }
        result["ignition"]=Json::object({{"grade",unit.plugGrade},{"tick",unit.ignition.tick},{"coil",unit.ignition.coil},
            {"distributor",unit.ignition.distributor},{"wiring",unit.ignition.wiring},{"miss_mask",unit.ignition.cutMask},
            {"warning",unit.ignition.warning},{"plugs",std::move(plugs)}});
    }
    return result;
}

EngineUnitState readUnit(const Json& row) {
    EngineUnitState unit;
    auto& life=unit.life;
    life.kilometres=row["km"].as_number();
    life.seconds=row["seconds"].as_number();
    life.overrevs=row["overrevs"].get<unsigned>();
    life.overLimit=flag(row,"over_limit");
    life.block=row["block"].as_number();
    unit.bearings=row["bearings"].as_number();
    unit.pump=row["pump"].as_number();
    unit.tune=readTune(optional(row,"tune"));
    numeric(life.kilometres,0,1e9,invalid);
    numeric(life.seconds,0,1e9,invalid);
    for (const auto gauge:{life.block,unit.bearings,unit.pump}) numeric(gauge,0,1,invalid);
    const auto& internals=row["internals"];
    fields(internals,{"wear","cause","failure"},invalid);
    require(internals["wear"].size()==engineParts.size() && internals["cause"].size()==engineParts.size(),invalid);
    std::string_view failure;
    for (std::size_t i=0;i<engineParts.size();++i) {
        life.wear[i]=internals["wear"][engineParts[i]].as_number();
        numeric(life.wear[i],0,1,invalid);
        const auto cause=internals["cause"][engineParts[i]].as_string();
        require(cause.size()<=32,invalid);
        life.cause[i]=static_cast<WearCause>(std::max(0,indexOf(causes,cause)));
        if (failure.empty() && life.wear[i]>=1) failure=failures[i];
    }
    require(failure==internals["failure"].as_string(),invalid);
    if (present(row,"ignition")) {
        const auto& spark=row["ignition"];
        fields(spark,{"grade","tick","coil","distributor","wiring","miss_mask","warning","plugs"},invalid);
        unit.cylinders=count(spark["plugs"]);
        require(in(unit.cylinders,4,16) && unit.cylinders%2==0 && unit.cylinders!=14,invalid);
        unit.plugGrade=integer(spark,"grade");
        bounds(unit.plugGrade,0,2,invalid);
        auto& ignition=unit.ignition;
        ignition.tick=spark["tick"].get<unsigned>();
        ignition.cutMask=spark["miss_mask"].get<unsigned>();
        ignition.warning=integer(spark,"warning");
        require(ignition.cutMask<(1u<<unit.cylinders),invalid);
        bounds(ignition.warning,0,3,invalid);
        ignition.coil=spark["coil"].as_number();
        ignition.distributor=spark["distributor"].as_number();
        ignition.wiring=spark["wiring"].as_number();
        for (const auto value:{ignition.coil,ignition.distributor,ignition.wiring}) numeric(value,0,1,invalid);
        for (int i=0;i<unit.cylinders;++i) {
            const auto& q=item(spark["plugs"],i);
            fields(q,{"temp","wear","fouling","damage","knock","preignition","misses"},invalid);
            auto& plug=ignition.plugs.at(static_cast<std::size_t>(i));
            plug={q["temp"].as_number(),q["wear"].as_number(),q["fouling"].as_number(),q["damage"].as_number(),
                  q["knock"].as_number(),q["preignition"].as_number(),q["misses"].get<unsigned>()};
            numeric(plug.temperature,0,3000,invalid);
            for (const auto value:{plug.wear,plug.fouling,plug.damage,plug.knock,plug.preignition}) numeric(value,0,1,invalid);
        }
    }
    return unit;
}

std::string engineFailure(const Json& row) {
    const auto state=readUnit(row);
    const auto fault=state.failure();
    return fault==PowertrainFault::none?"":std::string(faultName(fault));
}

void resetEngines(Json& data) {
    auto lineup=Json::array();
    for (int i=0;i<6;++i) {
        auto row=Json::array();
        for (int j=0;j<3;++j) row.push_back(newUnit(unitNumber(7+i,j+1),roles.at(static_cast<std::size_t>(j))));
        lineup.push_back(std::move(row));
    }
    auto pool=Json::object({{"units",std::move(lineup)},{"fitted",Json::array(Json::Array(6,0))},
        {"modes",Json::array(Json::Array(6,1))},{"funds",Json::array(Json::Array(3,budget))},
        {"minutes",Json::array(Json::Array(3,minutes))}});
    season(data)["engine_stock"]=Json::object({{"day",dayAt(rounds(data))},{"pool",std::move(pool)},
        {"jobs",Json::array()},{"retired",Json::array()}});
}

Json engineAllocation(const Json& data,const career::SessionSpec&) {
    auto result=stock(data)["pool"];
    if (contracted(data,0))
        item(result["funds"],0)=std::min(budget,available(data)*1000+data.value("workshop_credit",0));
    return result;
}

Json pickUnit(const Json& allocation,std::size_t entry,SessionRole role) {
    if (allocation.is_null()) return {};
    const auto seat=static_cast<int>(entry);
    auto unit=engineAt(allocation,seat,chosenSlot(allocation,seat,role));
    if (!engineFailure(unit).empty()) serviceEngine(unit,"Engine");
    return unit;
}

int runningMode(const Json& allocation,std::size_t entry,SessionRole role) {
    if (allocation.is_null()) return 1;
    if (entry<2 && allocation.value("manual",false)) return allocation["modes"].at(entry).get<int>();
    const auto severity=readUnit(pickUnit(allocation,entry,role)).severity();
    if (role==SessionRole::practice || severity>=.65) return 0;
    if (role==SessionRole::qualifying) return severity>=.30?2:3;
    return 1;
}

void captureEngineRun(Json& allocation,const Json& report,int round,SessionRole role) {
    size(report,career::gridSize,"Expected six engine telemetry records.");
    auto draft=allocation;
    for (std::size_t i=0;i<report.size();++i) {
        const auto seat=static_cast<int>(i);
        const auto slot=chosenSlot(allocation,seat,role);
        auto& unit=engineAt(draft,seat,slot);
        require(!away(draft,unit),"Cannot use an engine away for rebuild.");
        auto& funds=item(draft["funds"],seat/2);
        auto& workshopTime=item(draft["minutes"],seat/2);
        if (slot!=fitted(allocation,seat) && funds.get<int>()>=1200 && workshopTime.get<int>()>=30) {
            funds=funds.get<int>()-1200;
            workshopTime=workshopTime.get<int>()-30;
        }
        const auto& telemetry=report.at(i)["engine"];
        captureEngine(unit,telemetry,report.at(i),round,role);
        selectSlot(draft,seat,slot);
    }
    allocation=std::move(draft);
}

void finishEngines(Json& data,const career::SessionSpec& session,const Json& hardware) {
    auto& register_=stock(data);
    auto& bank=register_["pool"];
    const auto n=rounds(data),start=dayAt(n-1);
    require(integer(register_,"day")==start,"The engine register is on another round.");
    const auto& allocation=optional(optional(session.setup,"factory"),"engines");
    if (present(hardware,"engine_pool")) acceptAllocation(data,bank,allocation,hardware["engine_pool"]);
    else for (std::size_t role=0;role<sessions.size();++role) {
        const auto& report=optional(hardware,sessions[role]);
        if (report.is_null()) continue;
        size(report,career::gridSize,"Expected six engine telemetry records.");
        for (std::size_t i=0;i<report.size();++i) {
            const auto seat=static_cast<int>(i);
            const auto selected=chosenSlot(allocation,seat,static_cast<SessionRole>(role));
            auto& unit=engineAt(bank,seat,selected);
            require(!away(bank,unit),"Cannot use an engine away for rebuild.");
            const auto& telemetry=report.at(i)["engine"];
            captureEngine(unit,telemetry,report.at(i),n,static_cast<SessionRole>(role));
            selectSlot(bank,seat,selected);
        }
    }
    if (gaps.at(static_cast<std::size_t>(n-1))) for (int seat=2;seat<6;++seat) maintainRival(data,seat);
    register_["day"]=dayAt(n);
    deliver(register_);
    bank["funds"]=Json::array(Json::Array(3,budget));
    bank["minutes"]=Json::array(Json::Array(3,minutes));
    bank["modes"]=Json::array(Json::Array(6,1));
    bank.as_object().erase("trims");
    deliverRevision(data);
    if (n==4 || n==8) for (int team=1;team<3;++team) rivalRevision(data,team,n);
}

void validateEngines(const Json& data) {
    const auto& register_=stock(data);
    fields(register_,{"day","pool","jobs","retired"},invalid);
    require(integer(register_,"day")==dayAt(rounds(data)),invalid);
    const auto& bank=register_["pool"];
    size(bank["units"],6,invalid);
    for (const auto slot:toFixed<int,6>(bank["fitted"])) bounds(slot,0,2,invalid);
    for (const auto mode:toFixed<int,6>(bank["modes"])) bounds(mode,0,3,invalid);
    for (const auto cost:toFixed<int,3>(bank["funds"])) bounds(cost,0,budget,invalid);
    for (const auto time:toFixed<int,3>(bank["minutes"])) bounds(time,0,minutes,invalid);
    if (present(bank,"trims")) {
        size(bank["trims"],6,invalid);
        for (const auto& trim:array(bank,"trims")) for (const auto v:toFixed<int,2>(trim)) bounds(v,-2,2,invalid);
    }
    std::set<std::string> active,built;
    std::array<std::set<int>,6> sequences;
    const auto& lab=optional(data,"engine_lab");
    const auto serialCheck=[&](const Json& unit,int seat,int slot) {
        const auto name=unit["serial"].as_string();
        const auto purpose=unit["role"].as_string();
        require(indexOf(roles,purpose)>=0 && (slot<0 || purpose==roles.at(static_cast<std::size_t>(slot))),invalid);
        require(name.size()>=4 && name.size()<=5 && name[2]=='-' && name[3]!='0',invalid);
        const int number=(name[0]-'0')*10+name[1]-'0';
        bounds(number,7,12,invalid);
        require(unitNumber(number,1).substr(0,3)==name.substr(0,3),invalid);
        int sequence=0;
        for (const auto digit:std::string_view(name).substr(3)) {
            require(digit>='0' && digit<='9',invalid);
            sequence=10*sequence+(digit-'0');
        }
        bounds(sequence,1,3*(rounds(data)+1),invalid);
        require(seat<0 || (seat/2==(number-7)/2 && active.insert(name).second),invalid);
        require(built.insert(name).second,invalid);
        sequences.at(static_cast<std::size_t>(number-7)).insert(sequence);
        const auto& history=array(unit,"history");
        require(history.size()<=32,invalid);
        for (const auto& line:history) require(!line.as_string().empty() && line.as_string().size()<=56,invalid);
        (void)readUnit(unit);
        require(unit.contains("revision")==unit.contains("tune"),invalid);
        if (present(unit,"revision")) {
            bounds(integer(unit,"revision"),1,5,invalid);
            require(unit["tune"]!=tuneJson({}),invalid);
        }
        if (number<9) validateRevision(lab,unit);
    };
    for (int i=0;i<6;++i) {
        size(item(bank["units"],i),3,invalid);
        for (int j=0;j<3;++j) serialCheck(engineAt(bank,i,j),i,j);
        require(!away(bank,engineAt(bank,i,fitted(bank,i))),invalid);
    }
    for (const auto& old:array(register_,"retired")) serialCheck(old,-1,-1);
    for (const auto& seq:sequences)
        require(seq.size()>=3 && *seq.rbegin()==static_cast<int>(seq.size()),invalid);
    std::set<std::string> ordered,rebuilding;
    for (const auto& job:array(register_,"jobs")) {
        fields(job,{"serial","kind","due","cost"},invalid);
        const auto name=job["serial"].as_string();
        require(active.contains(name) && ordered.insert(name).second,invalid);
        const auto team=((name[0]-'0')*10+name[1]-'0'-7)/2;
        const auto [cost,days]=terms(job["kind"].as_string(),contracted(data,team));
        const auto due=integer(job,"due"),day=integer(register_,"day");
        require(due>day && due<=dayAt(totalRounds) && integer(job,"cost")==cost && orderDate(due-days) && due-days<=day,invalid);
        if (job["kind"].as_string()=="Rebuild") rebuilding.insert(name);
    }
    std::set<std::string> left;
    if (present(bank,"away")) for (const auto& name:array(bank,"away")) require(left.insert(name.as_string()).second,invalid);
    require(left==rebuilding,invalid);
    if (present(data,"suppliers")) {
        size(data["suppliers"],3,invalid);
        require(contracted(data,0).has_value(),invalid);
        bounds(integer(data,"workshop_credit"),0,999,invalid);
        const auto law=career::periodRules(year(data));
        const std::array induction{flag(data,"turbo"),law.turboAllowed,in(era(data),1982,1986)};
        for (int i=0;i<3;++i) if (const auto deal=contracted(data,i))
            require(deal->turbo==induction.at(static_cast<std::size_t>(i)),invalid);
    }
    if (lab.is_null()) return;
    require(lab.contains("tests") && lab.contains("proofs") && lab.size()==(lab.contains("build")?3u:2u),
            "Invalid engine development record.");
    require(!lab["tests"].empty() && lab["tests"].size()<=16 && lab["proofs"].size()<6,"Invalid engine development record.");
    for (const auto& test:array(lab,"tests")) signedTest(data,test);
    std::vector<Json> approved{tuneJson({})};
    const auto approve=[&](const Json& test) {
        signedTest(data,test);
        require(flag(test,"turbo")==flag(data,"turbo") && test["supplier"]==rowOrNull(optional(data,"suppliers"),0) &&
                integer(test,"mode")>0,"Engine approval has a different formula.");
        const auto tune=tuneJson(readTune(test["tune"]));
        require(std::ranges::find(approved,tune)==approved.end(),"Duplicate approved engine tune.");
        approved.push_back(tune);
    };
    for (const auto& test:array(lab,"proofs")) approve(test);
    if (present(lab,"build")) {
        const auto& build=lab["build"];
        fields(build,{"test","due"},"Invalid engine production order.");
        require(!preseason(data) && integer(build,"due")>rounds(data) && integer(build,"due")<totalRounds,
                "Invalid engine production date.");
        approve(build["test"]);
    }
    require(approved.size()<=6,"Engine drawing limit exceeded.");
}

} // namespace detail

using namespace detail;

int dayAt(int rounds) {
    bounds(rounds,0,totalRounds,"Invalid factory calendar round.");
    int day=0;
    for (int i=0;i<rounds;++i) day+=gaps.at(static_cast<std::size_t>(i));
    return day;
}

void orderEngine(career::Career& book,int seat,int slot,std::string_view kind) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        bounds(seat,0,1,"Choose a works car.");
        bounds(slot,0,2,"Choose an engine slot.");
        const auto offer=contracted(data,0);
        require(offer || rounds(data)>0,"Choose a supplier or run round one first.");
        auto& register_=stock(data);
        auto& bank=register_["pool"];
        auto& unit=engineAt(bank,seat,slot);
        const auto serial=unit["serial"].as_string();
        require(!pending(register_,serial),"Factory order pending.");
        const auto [price,days]=terms(kind,offer);
        require(integer(register_,"day")+days<=dayAt(totalRounds),"Delivery would miss the last Grand Prix.");
        if (kind=="Rebuild") require(fitted(bank,seat)!=slot && readUnit(unit).severity()>0,"Send a worn spare for rebuild.");
        charge(data,price);
        sendUnit(register_,unit,kind,price,days);
        note(data,serial+"   "+std::string(kind)+"   Day "+std::to_string(integer(register_,"day")+days)+bill(price));
    });
}

void exchangeEngines(career::Career& book,int seat,int slot,int otherSlot) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        bounds(seat,0,1,"Choose a works car.");
        bounds(slot,0,2,"Choose an engine slot.");
        bounds(otherSlot,0,2,"Choose a sister car engine slot.");
        require(contracted(data,0) || rounds(data)>0,"Choose a supplier or run round one first.");
        auto& register_=stock(data);
        auto& bank=register_["pool"];
        auto& a=engineAt(bank,seat,slot);
        auto& b=engineAt(bank,1-seat,otherSlot);
        require(!pending(register_,a["serial"].as_string()) && !pending(register_,b["serial"].as_string()),"Factory order pending.");
        require((fitted(bank,seat)!=slot || engineFailure(b).empty()) &&
                (fitted(bank,1-seat)!=otherSlot || engineFailure(a).empty()),"Cannot fit a failed engine.");
        std::swap(a,b);
        a["role"]=roles.at(static_cast<std::size_t>(slot));
        b["role"]=roles.at(static_cast<std::size_t>(otherSlot));
        if (!bank.contains("away")) bank["away"]=Json::array();
        appendHistory(a,"Day "+std::to_string(integer(register_,"day"))+"  /  To car "+serial("",7+seat));
        appendHistory(b,"Day "+std::to_string(integer(register_,"day"))+"  /  To car "+serial("",8-seat));
        note(data,"Exchange   "+a["serial"].as_string()+" to "+serial("",7+seat)+"   "+b["serial"].as_string()+" to "+serial("",8-seat));
    });
}

void workshopOrder(Json& allocation,int seat,int slot,std::string_view work) {
    bounds(seat,0,5,"Choose an engine allocation.");
    bounds(slot,0,2,"Choose an engine slot.");
    const auto& unit=engineAt(allocation,seat,slot);
    require(!away(allocation,unit),"Away for a factory rebuild.");
    constexpr std::array<std::string_view,10> jobs{"Fit","Pistons","Rings","Rods","Crankshaft","Valves","Head gasket","Bearings","Pump","Engine"};
    constexpr std::array costs{1200,3500,1600,4000,5500,2000,1200,2100,1500,9000};
    constexpr std::array times{30,55,35,65,75,25,30,40,15,120};
    const auto position=indexOf(jobs,work);
    require(position>=0,"Unknown workshop order.");
    const auto index=static_cast<std::size_t>(position);
    const auto cost=costs[index],time=times[index];
    const auto funds=item(allocation["funds"],seat/2).get<int>(),left=item(allocation["minutes"],seat/2).get<int>();
    require(funds>=cost && left>=time,"Workshop budget or service time exhausted.");
    if (work=="Fit") require(fitted(allocation,seat)!=slot && engineFailure(unit).empty(),"Select a healthy spare engine.");
    else {
        auto wear=readUnit(unit).severity();
        if (work=="Bearings") wear=unit["bearings"].as_number();
        else if (work=="Pump") wear=unit["pump"].as_number();
        else if (work!="Engine") wear=unit["internals"]["wear"][work].as_number();
        require(wear>0,"No wear to repair.");
    }
    auto draft=allocation;
    auto& selected=engineAt(draft,seat,slot);
    if (work=="Fit") selectSlot(draft,seat,slot);
    else serviceEngine(selected,work);
    item(draft["funds"],seat/2)=funds-cost;
    item(draft["minutes"],seat/2)=left-time;
    appendHistory(selected,std::string(work)+"  /  £"+std::to_string(cost)+"  "+std::to_string(time)+"m");
    draft["manual"]=true;
    allocation=std::move(draft);
}

std::optional<IgnitionWorkshop> inspectIgnitionWorkshop(const career::SessionSpec& session,std::size_t seat,const Race* previous) {
    const auto& bank=optional(optional(session.setup,"factory"),"engines");
    if (seat>=2 || session.kind!=career::SessionKind::Championship) return {};
    const auto i=static_cast<int>(seat);
    const auto& local=optional(session.setup,"ignition_stock");
    IgnitionWorkshop result;
    if (!bank.is_null()) {
        const auto& unit=engineAt(bank,i,fitted(bank,i));
        result={unit["serial"].as_string(),readUnit(unit),bank["funds"].at(0).get<int>(),bank["minutes"].at(0).get<int>()};
        if (away(bank,unit)) return result;
    } else {
        result.serial=unitNumber(i+7,1);
        result.funds=local.value("funds",budget);result.minutes=local.value("minutes",minutes);
        if (!local.is_null()) result.engine=readUnit(local["units"].at(seat));
        else if (previous) result.engine=previous->vehicle(seat).engine.captureEngine();
    }
    const auto& spark=result.engine.ignition;
    const bool worn=std::ranges::any_of(spark.plugs,[](const auto& plug) {return plug.wear>0. || plug.fouling>0.;});
    const bool wornElectrics=std::max({spark.coil,spark.distributor,spark.wiring})>0.;
    for (std::size_t j=0;j<result.allowed.size();++j) {
        const bool useful=j<3 ? int(j)!=result.engine.plugGrade : j==3 ? worn : wornElectrics;
        result.allowed[j]=useful && result.funds>=ignitionCosts[j] && result.minutes>=ignitionMinutes[j];
    }
    return result;
}

void serviceIgnitionWorkshop(career::SessionSpec& session,std::size_t seat,IgnitionWork work,const Race* previous) {
    const auto offer=inspectIgnitionWorkshop(session,seat,previous);
    const auto job=static_cast<std::size_t>(work);
    require(offer && job<offer->allowed.size() && offer->allowed[job],"Ignition service is unavailable for this fitted engine.");
    const auto setup=fit(session,seat);
    Powertrain engine(setup.spec,setup.engine);
    engine.installEngine(offer->engine,false);
    if (job<3) {
        auto tune=engine.setup();
        tune.plugGrade=static_cast<int>(job);
        engine.configure(tune);
    }
    engine.service(work==IgnitionWork::electrics?PowertrainService::ignition:PowertrainService::plugs);
    const auto ignition=engineTelemetry(engine.captureEngine())["ignition"];
    const auto log=std::string(ignitionJobs[job])+"  /  £"+std::to_string(ignitionCosts[job])+"  "+std::to_string(ignitionMinutes[job])+"m";
    const int funds=offer->funds-ignitionCosts[job],time=offer->minutes-ignitionMinutes[job];
    if (optional(optional(session.setup,"factory"),"engines").is_null()) {
        auto local=optional(session.setup,"ignition_stock");
        if (local.is_null()) {
            auto stockUnits=Json::array();
            for (int i=0;i<2;++i) {
                auto unit=newUnit(unitNumber(7+i,1),"Practice");
                if (previous) unit["ignition"]=engineTelemetry(previous->vehicle(i).engine.captureEngine())["ignition"];
                stockUnits.push_back(std::move(unit));
            }
            local=Json::object({{"units",std::move(stockUnits)}});
        }
        auto& unit=local["units"].at(seat);
        unit["ignition"]=ignition;
        appendHistory(unit,log);
        local["funds"]=funds;local["minutes"]=time;
        session.setup["ignition_stock"]=std::move(local);
        return;
    }
    auto& allocation=session.setup["factory"]["engines"];
    auto draft=allocation;
    if (!draft.contains("ignition_pins")) draft["ignition_pins"]=Json::array({false,false});
    draft["ignition_pins"].at(seat)=true;
    const auto i=static_cast<int>(seat);
    auto& unit=engineAt(draft,i,fitted(draft,i));
    unit["ignition"]=ignition;
    draft["funds"].at(0)=funds;
    draft["minutes"].at(0)=time;
    appendHistory(unit,log);
    allocation=std::move(draft);
}

DynoReport referenceDyno(const career::Career& book,int mode) {
    const auto& data=book.document();
    return pull(era(data),testRecord(data,{},mode));
}

std::pair<std::size_t,DynoReport> testEngine(career::Career& book,const EngineTune& tune,int mode) {
    DynoReport report;
    std::size_t index=0;
    book.mutate([&](Json& data) {
        requireOpen(data);
        const auto test=testRecord(data,tune,mode);
        report=pull(era(data),test);
        charge(data,1);
        if (!present(data,"engine_lab")) data["engine_lab"]=lab();
        auto& log=data["engine_lab"]["tests"].as_array();
        log.push_back(test);
        if (log.size()>16) log.erase(log.begin());
        index=log.size()-1;
        note(data,roundLabel(data)+"   Dyno   "+std::to_string(roundEven(report.peakPower().horsepower))+" hp   "+
             (report.warning==DynoWarning::none?"Pass":"Fail")+bill(1));
    });
    return {index,report};
}

void commissionEngine(career::Career& book,std::size_t index) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        auto& record=data["engine_lab"];
        const auto test=record["tests"].at(index);
        const auto tune=readTune(test["tune"]);
        const auto mode=integer(test,"mode");
        require(mode>0,"Test in Standard, Push or Qualifying before approval.");
        require(!present(record,"build") && record["proofs"].size()<5,"The engine drawing office is occupied.");
        auto now=testRecord(data,tune,mode);
        now["round"]=test["round"];
        require(now==test,"Test again on the current engine and reliability package.");
        require(test["tune"]!=tuneJson({}),"The standard engine is already available.");
        for (const auto& proof:array(record,"proofs")) require(proof["tune"]!=test["tune"],"This specification is already available.");
        require(pull(era(data),test).warning==DynoWarning::none,"The design failed its dyno test.");
        const auto offer=contracted(data,0);
        const auto works=offer && offer->works;
        const auto delay=preseason(data)?0:works?1:2;
        const auto due=rounds(data)+delay;
        require(due<totalRounds,"Production would finish after the final race.");
        const auto cost=16+4*(std::abs(tune.cam)+std::abs(tune.compression)+std::abs(tune.friction)+
                             std::abs(tune.mixture)+std::abs(tune.ignition))-(works?4:0);
        charge(data,cost);
        record["build"]=Json::object({{"test",test},{"due",due}});
        note(data,"Spec "+std::string(1,static_cast<char>('B'+record["proofs"].size()))+
             " production   Ready "+period(due+1)+bill(cost));
        deliverRevision(data);
    });
}

void fitRevision(career::Career& book,int seat,int slot,int revision) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        bounds(seat,0,1,"Choose a works car.");
        bounds(slot,0,2,"Choose an engine slot.");
        const auto& record=optional(data,"engine_lab");
        bounds(revision,0,count(optional(record,"proofs")),"Choose a released engine revision.");
        auto& register_=stock(data);
        auto& target=engineAt(register_["pool"],seat,slot);
        require(!pending(register_,target["serial"].as_string()) && engineFailure(target).empty(),"Wait for a serviceable unit.");
        require(target.value("revision",0)!=revision,"This engine already has that specification.");
        charge(data,2);
        if (revision) {
            target["revision"]=revision;
            target["tune"]=specTune(record,revision);
        } else {
            target.as_object().erase("revision");
            target.as_object().erase("tune");
        }
        const auto message=roundLabel(data)+"   "+target["serial"].as_string()+"   Fit spec "+
            std::string(1,static_cast<char>('A'+revision))+bill(2);
        appendHistory(target,message);
        note(data,message);
    });
}

} // namespace df::factory
