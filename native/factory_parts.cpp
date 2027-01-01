#include "factory_internal.hpp"

namespace df::factory {
namespace detail {
namespace {

constexpr std::array<std::string_view,4> codes{"GB","SU","BR","WG"};
constexpr std::string_view rack="Stores", shop="Workshop", scrap="Scrap";
constexpr std::array workUnits{140,240,70,100}, prices{12,9,7,10}, lifeKm{190,220,150,245};
constexpr std::array groups{2,3,4,0};
constexpr int capacity=6,maxDeviation=40;
constexpr std::string_view invalid="Invalid parts register.";

Json part(int family,int number,std::string_view location=rack,int spec=1,int method=0,int deviation=20,bool inspected=true) {
    return Json::object({{"family",family},{"number",number},{"location",location},{"spec",spec},{"method",method},
                         {"deviation",deviation},{"inspected",inspected},{"km",0.},{"condition",100},{"rebuilds",0}});
}

std::string partName(const Json& part) {
    return serial(std::string(codes.at(static_cast<std::size_t>(integer(part,"family"))))+"-",integer(part,"number"));
}

bool rejected(const Json& part) {return flag(part,"inspected") && integer(part,"deviation")>maxDeviation;}

bool usable(const Json& part) {
    const auto& location=part["location"].as_string();
    return integer(part,"condition")>=25 && !rejected(part) && location!=shop && location!=scrap;
}

int currentSpec(const Json& data,int family) {
    const auto rank=family==3?wingStage(data):integer(design(data),designs.at(static_cast<std::size_t>(family)));
    const auto& research=item(data["research"]["studies"],std::array{2,3,4,0}.at(static_cast<std::size_t>(family)));
    return 1+rank+(research.value("proven",0)>0?1:0);
}

int liveUnits(const Json& row) {
    return static_cast<int>(std::ranges::count_if(row.as_array(),[](const Json& p) {
        return p["location"].as_string()!=scrap;
    }));
}

const Json* findLocation(const Json& row,std::string_view location) {
    const auto& items=row.as_array();
    const auto found=std::ranges::find_if(items,[&](const Json& p) {return p["location"].as_string()==location;});
    return found==items.end()?nullptr:&*found;
}

Json* findLocation(Json& row,std::string_view location) {
    auto& items=row.as_array();
    const auto found=std::ranges::find_if(items,[&](const Json& p) {return p["location"].as_string()==location;});
    return found==items.end()?nullptr:&*found;
}

Json* boxed(Json& data,std::size_t seat) {
    for (auto& row:data["parts"]["rows"].as_array()) if (auto* part=findLocation(row,boxes.at(seat))) return part;
    return nullptr;
}

Json signedOrder(const ProductionOrder& order) {
    return Json::object({{"family",order.family},{"method",order.method},{"number",order.number},
                         {"spec",order.spec},{"skill",order.skill}});
}

ProductionOrder decodeOrder(const Json& row) {
    fields(row,{"family","method","number","spec","skill"},invalid);
    const ProductionOrder order{integer(row,"family"),integer(row,"method"),integer(row,"number"),
                                integer(row,"spec"),integer(row,"skill")};
    bounds(order.family,0,3,invalid);
    bounds(order.method,0,3,invalid);
    bounds(order.number,1,1000,invalid);
    bounds(order.skill,0,100,invalid);
    return order;
}

ProductionOrder quote(const Json& data,int family,int method,int number) {
    bounds(family,0,3,"Choose a component family.");
    bounds(method,0,3,"Choose a manufacturing method.");
    const auto& stock=item(data["parts"]["rows"],family);
    const auto group=groups.at(static_cast<std::size_t>(family));
    const auto y=year(data);
    const int technology=y<1975?0:y<1985?5:y<1995?12:20;
    const int skill=std::min(100,output(data,group)/6+integer(crew(data,group),"knowledge")/3+
                             planning(office(data))/4+3*level(data,1)+technology);
    if (method==3) {
        bounds(number,1,count(stock),"Select a part to rework.");
        return {family,method,number,integer(item(stock,number-1),"spec"),skill};
    }
    return {family,method,count(stock)+1,currentSpec(data,family),skill};
}

void wearPart(Json& part,double km,double damage,int repairs) {
    part["km"]=std::nearbyint((part["km"].as_number()+km)*10000)*.0001;
    const auto family=static_cast<std::size_t>(integer(part,"family"));
    const auto fatigue=km*75/lifeKm.at(family)*(1+(80-partIndex(part))*.01);
    const auto loss=roundEven(fatigue+55*std::min(damage,1.)+10*repairs);
    const auto condition=std::max(0,integer(part,"condition")-std::max(int(km>0),loss));
    part["condition"]=condition;
    if (km>0 && integer(part,"deviation")>maxDeviation) part["inspected"]=true;
    if (!condition) part["location"]=scrap;
    else if (!usable(part)) part["location"]=rack;
}

void cover(Json& data) {
    auto& book=data["parts"]["rows"];
    for (std::size_t family=0;family<families.size();++family) {
        auto& row=book.at(family);
        if (row.empty()) continue;
        for (std::size_t seat=0;seat<cars.size();++seat) {
            if (findLocation(row,cars[seat])) continue;
            Json* best=nullptr;
            int score=-1;
            for (auto& p:row.as_array()) {
                const auto location=p["location"].as_string();
                if ((location!=rack && location!=boxes[seat]) || !flag(p,"inspected") || !usable(p)) continue;
                const auto priority=partIndex(p)+101*(location==boxes[seat]);
                if (priority>score) {
                    score=priority;
                    best=&p;
                }
            }
            const auto label=std::string(families[family]);
            if (best) {
                (*best)["location"]=cars[seat];
                note(data,label+"   "+partName(*best)+" covers car "+std::string(cars[seat]));
            } else {
                const auto notice="Loan "+label+"   Car "+std::string(cars[seat])+"   Reduced performance";
                if (!career::detail::has(data["journal"],notice)) note(data,notice);
            }
        }
    }
}

std::vector<int> serviceLaps(const Json& report,int family,const Wings& wing) {
    std::vector<int> done;
    for (const auto& repair:array(report,"repairs")) {
        size(repair,2,"Invalid pit service record.");
        const auto bits=item(repair,1).as_unsigned();
        require(bits<(std::uint64_t{1}<<static_cast<unsigned>(Work::count)),"Invalid pit service mask.");
        const Repairs jobs(bits);
        const auto has=[&](Work key) {return jobs[static_cast<unsigned>(key)];};
        const std::array serviced{has(Work::gearbox),has(Work::front)||has(Work::rear),has(Work::brakes),
            hasWing(wing) && (!wing.front || has(Work::frontWing)) && (!wing.rear || has(Work::rearWing))};
        const auto lap=item(repair,0).get<int>();
        bounds(lap,0,1000,"Invalid pit service lap.");
        if (serviced.at(static_cast<std::size_t>(family))) done.push_back(lap);
    }
    return done;
}

double residualDamage(const std::array<double,Health::components>& damage,int family) {
    const auto get=[&](Work key) {return damage[static_cast<unsigned>(key)];};
    return std::array{get(Work::gearbox),std::max(get(Work::front),get(Work::rear)),get(Work::brakes),
        .8*std::max(0.,std::max(get(Work::frontWing),get(Work::rearWing))-.12)}.at(static_cast<std::size_t>(family));
}

} // namespace

Json newParts(bool wings) {
    auto rows=Json::array();
    for (int i=0;i<4;++i) rows.push_back(i!=3 || wings?
        Json::array({part(i,1,cars[0]),part(i,2,cars[1]),part(i,3)}):Json::array());
    return Json::object({{"rows",std::move(rows)},{"orders",Json::array()}});
}

void issueWings(Json& data) {
    auto& wings=item(data["parts"]["rows"],3);
    if (wings.empty()) wings=Json::array({part(3,1,cars[0]),part(3,2,cars[1]),part(3,3)});
}

void deliverProduction(Json& data,int family) {
    auto& orders=data["parts"]["orders"].as_array();
    const auto match=std::ranges::find_if(orders,[&](const Json& row) {return integer(row,"family")==family;});
    require(match!=orders.end(),"Missing factory parts order.");
    const auto order=decodeOrder(*match);
    orders.erase(match);
    auto& stock=item(data["parts"]["rows"],family);
    const auto [low,high]=order.tolerance();
    RandomStream rng("works/"+edition(data)+"/"+std::to_string(family)+"/"+std::to_string(order.method)+"/"+std::to_string(order.number));
    const auto deviation=integer(rng,low,high);
    if (order.method==3) {
        auto& old=item(stock,order.number-1);
        require(old["location"].as_string()==shop,"The part is missing from the repair bench.");
        old["location"]=rack;
        add(old,"rebuilds",1);
        old["condition"]=std::max(integer(old,"condition"),98-5*integer(old,"rebuilds"));
        old["inspected"]=true;
        old["deviation"]=std::min(integer(old,"deviation"),deviation);
        note(data,roundLabel(data)+"   "+partName(old)+"   Reworked and certified");
    } else {
        auto made=part(family,order.number,rack,order.spec,order.method,deviation,false);
        note(data,roundLabel(data)+"   "+partName(made)+"   Delivered for inspection");
        stock.push_back(std::move(made));
    }
}

void validateParts(const Json& data) {
    const auto& stores=data["parts"];
    fields(stores,{"rows","orders"},invalid);
    size(stores["rows"],4,invalid);
    std::array<int,2> packed{};
    for (int family=0;family<4;++family) {
        const auto& stock=item(stores["rows"],family);
        require(stock.is_array() && stock.size()<=1000,invalid);
        require(family==3 && !wingStage(data)?stock.empty():stock.size()>=3,invalid);
        std::array<int,2> fitted{};
        int awaiting=0;
        for (std::size_t i=0;i<stock.size();++i) {
            const auto& p=stock.at(i);
            fields(p,{"family","number","location","spec","method","deviation","inspected","km","condition","rebuilds"},invalid);
            require(integer(p,"family")==family && p["number"].get<std::size_t>()==i+1,invalid);
            const auto& location=p["location"].as_string();
            const auto car=indexOf(cars,location), box=indexOf(boxes,location);
            require(car>=0 || box>=0 || location==rack || location==shop || location==scrap,invalid);
            bounds(integer(p,"spec"),1,currentSpec(data,family),invalid);
            bounds(integer(p,"method"),0,2,invalid);
            bounds(integer(p,"deviation"),0,78,invalid);
            bounds(integer(p,"condition"),location==scrap?0:1,100,invalid);
            bounds(integer(p,"rebuilds"),0,2,invalid);
            numeric(p["km"].as_number(),0,1e7,invalid);
            (void)flag(p,"inspected");
            if (car>=0) require(usable(p) && ++fitted[static_cast<std::size_t>(car)]==1,invalid);
            if (box>=0) require(usable(p) && ++packed[static_cast<std::size_t>(box)]==1,invalid);
            if (location==shop) require(++awaiting==1,invalid);
        }
        require(liveUnits(stock)<=capacity,invalid);
    }
    std::array<bool,4> waiting{},rework{};
    for (const auto& entry:array(stores,"orders")) {
        const auto order=decodeOrder(entry);
        const auto family=static_cast<std::size_t>(order.family);
        const auto& stock=stores["rows"].at(family);
        const auto* job=jobFor(data,production[family]);
        require(job && !waiting[family] && integer(*job,"work")==order.work() && !stock.empty(),invalid);
        waiting[family]=true;
        bounds(order.spec,1,currentSpec(data,order.family),invalid);
        if (order.method==3) {
            const auto* part=findLocation(stock,shop);
            require(part && integer(*part,"number")==order.number && integer(*part,"spec")==order.spec &&
                    integer(*part,"rebuilds")<2,invalid);
            rework[family]=true;
        } else require(order.number==count(stock)+1 && liveUnits(stock)<capacity,invalid);
    }
    for (std::size_t i=0;i<production.size();++i) {
        require(waiting[i]==(jobFor(data,production[i])!=nullptr),invalid);
        require(rework[i]==(findLocation(stores["rows"].at(i),shop)!=nullptr),invalid);
    }
}

Json partLineup(const Json& data,std::size_t seat) {
    const auto wing=readWing(data["aero"]["wings"].at(seat));
    auto loaded=Json::array();
    auto spare=Json();
    const auto& rows=data["parts"]["rows"];
    for (std::size_t family=0;family<families.size();++family) {
        const auto& stock=rows.at(family);
        if (stock.empty() || (family==3 && !hasWing(wing))) continue;
        if (const auto* old=findLocation(stock,cars.at(seat)))
            loaded.push_back(Json::array({family,(*old)["number"],partIndex(*old)}));
        else loaded.push_back(Json::array({family,0,33}));
        if (const auto* packed=findLocation(stock,boxes.at(seat)))
            spare=Json::array({family,(*packed)["number"],partIndex(*packed)});
    }
    return Json::object({{"fitted",std::move(loaded)},{"spare",std::move(spare)},{"wing",wingJson(wing)}});
}

void fitParts(VehicleSetup& car,const Json& parts,std::optional<Health*> health,std::optional<int> replacement) {
    if (parts.is_null()) return;
    std::array<int,4> scores{80,80,80,80};
    for (const auto& row:array(parts,"fitted")) scores.at(item(row,0).get<std::size_t>())=item(row,2).get<int>();
    if (replacement) scores.at(static_cast<std::size_t>(*replacement))=item(parts["spare"],2).get<int>();
    car.buildDrive=1+(scores[0]-80)*.00065;
    car.buildGrip=1+(scores[1]-80)*.00038;
    car.buildBraking=1+(scores[2]-80)*.001;
    if (health)
        for (std::size_t i=0;i<3;++i) (*health)->buildStress[i]=std::max(0,65-scores[i])/50.;
    if (hasWing(car.wing)) car.wing.quality=std::clamp(car.wing.quality+roundEven((scores[3]-80)/4.),75,125);
}

void finishParts(Json& data,const Json& grid,const Json& hardware) {
    auto& rows=data["parts"]["rows"];
    for (std::size_t seat=0;seat<cars.size();++seat) {
        const auto& setup=grid["cars"].at(seat);
        const auto& hardwareParts=optional(setup,"parts");
        if (hardwareParts.is_null()) continue;
        const auto& report=hardware["race"].at(seat);
        const auto damage=toFixed<double,Health::components>(report["damage"]);
        for (const auto gauge:damage) numeric(gauge,0,1,"Invalid component damage.");
        const auto wing=readWing(hardwareParts["wing"]);
        auto dist=report["km"].as_number();
        numeric(dist,0,1e4,"Invalid race distance.");
        const auto length=report["length"].as_number();
        numeric(length,1,1e6,"Invalid circuit length.");
        for (const auto key:{"practice","qualifying"}) if (present(hardware,key)) {
            size(hardware[key],career::gridSize,"Expected six hardware reports.");
            const auto& timed=hardware[key].at(seat);
            const auto mileage=timed["km"].as_number();
            numeric(mileage,0,1e4,"Invalid timed session distance.");
            dist+=mileage;
        }
        auto* spare=boxed(data,seat);
        for (int family=0;family<4;++family) {
            auto& stock=item(rows,family);
            if (stock.empty() || (family==3 && !hasWing(wing))) continue;
            auto* old=findLocation(stock,cars[seat]);
            const auto repairs=serviceLaps(report,family,wing);
            const auto repairCount=static_cast<int>(repairs.size());
            const auto residual=residualDamage(damage,family);
            if (repairCount && spare && integer(*spare,"family")==family) {
                const auto stint=std::min(dist,std::max(0.,report["km"].as_number()-repairs.front()*length*.001));
                if (old) {
                    (*old)["location"]=rack;
                    wearPart(*old,dist-stint,.28,0);
                }
                (*spare)["location"]=cars[seat];
                note(data,"Car "+std::string(cars[seat])+"   L"+std::to_string(repairs.front())+"   Fitted spare "+partName(*spare));
                wearPart(*spare,stint,residual,repairCount-1);
                if (!usable(*spare)) note(data,partName(*spare)+"   Withdrawn at "+std::to_string(integer(*spare,"condition"))+"%");
            } else if (old) wearPart(*old,dist,residual,repairCount);
            if (old && !usable(*old)) note(data,partName(*old)+"   Withdrawn at "+std::to_string(integer(*old,"condition"))+"%");
        }
    }
    cover(data);
}

} // namespace detail

using namespace detail;

int partIndex(const Json& p) {
    return std::max(5,std::min(100,100-integer(p,"deviation")+2*(integer(p,"spec")-1))-(100-integer(p,"condition"))/2);
}

int ProductionOrder::work() const {return workUnits.at(static_cast<std::size_t>(method));}
int ProductionOrder::cost() const {
    const auto base=prices.at(static_cast<std::size_t>(family));
    return std::array{base,base+7,base+4,(base+1)/2}.at(static_cast<std::size_t>(method));
}
std::pair<int,int> ProductionOrder::tolerance() const {
    const auto low=std::array{6,0,15,8}.at(static_cast<std::size_t>(method));
    const auto high=std::array{52,25,78,38}.at(static_cast<std::size_t>(method));
    return {low,std::max(low+1,high-skill/5)};
}
int ProductionOrder::rejectRate() const {
    const auto [low,high]=tolerance();
    return roundEven(100.*std::max(0,high-maxDeviation)/(high-low+1));
}

ProductionOrder productionOrder(const career::Career& book,int family,int method,int number) {
    return quote(book.document(),family,method,number);
}

void manufacture(career::Career& book,const ProductionOrder& order) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        require(order==quote(data,order.family,order.method,order.number),"Review the revised factory order.");
        const auto family=static_cast<std::size_t>(order.family);
        const auto method=static_cast<std::size_t>(order.method);
        auto& stock=data["parts"]["rows"].at(family);
        require(!stock.empty(),"Develop wings before ordering assemblies.");
        const auto part=production.at(family);
        const auto issue=projectIssue(data,part,order.work());
        require(issue.empty(),issue);
        if (order.method==3) {
            auto& p=item(stock,order.number-1);
            require(p["location"].as_string()==rack,"Return the part to stores first.");
            require(integer(p,"rebuilds")<2,"Rework limit reached.");
            require(integer(p,"condition")<90 || rejected(p),"Rework requires damage or a failed inspection.");
            p["location"]=shop;
        } else require(liveUnits(stock)<capacity && stock.size()<1000,"Stores full. Scrap an unused part.");
        charge(data,order.cost());
        data["parts"]["orders"].push_back(signedOrder(order));
        note(data,std::string(families.at(family))+"   "+std::string(methods.at(method))+bill(order.cost()));
        if (preseason(data)) {
            deliverProduction(data,order.family);
            completeJob(data,part);
        } else schedule(data,part,order.work());
    });
}

void storePart(career::Career& book,int family,int number,std::string_view target) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        bounds(family,0,3,"Choose a part family.");
        auto& stock=item(data["parts"]["rows"],family);
        bounds(number,1,count(stock),"Choose a part.");
        auto& p=item(stock,number-1);
        const auto old=p["location"].as_string();
        require(old!=shop && old!=scrap,"Select a serviceable part in stores.");
        const auto car=indexOf(cars,target),box=indexOf(boxes,target);
        std::string notice(target);
        if (target=="Inspect") {
            require(!flag(p,"inspected"),"Already inspected.");
            charge(data,2);
            p["inspected"]=true;
            if (rejected(p)) p["location"]=rack;
            notice=std::string(rejected(p)?"Reject":"Pass")+"   "+std::to_string(integer(p,"deviation"))+" µm"+bill(2);
        } else if (target==scrap) {
            require(old==rack,"Return the part to stores before scrapping.");
            p["location"]=scrap;
        } else if (target==rack) {
            require(indexOf(boxes,old)>=0,"Fit another part to remove this one.");
            p["location"]=rack;
        } else if (car>=0 || box>=0) {
            require(indexOf(cars,old)<0 && usable(p),"Select a usable spare.");
            if (box>=0) require(!boxed(data,static_cast<std::size_t>(box)),"Unpack the existing spare first.");
            if (car>=0) if (auto* fitted=findLocation(stock,target)) (*fitted)["location"]=rack;
            p["location"]=target;
        } else throw std::invalid_argument("Unknown stores operation.");
        note(data,partName(p)+"   "+notice);
        cover(data);
    });
}

} // namespace df::factory
