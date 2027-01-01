#include "factory_internal.hpp"
#include "office_internal.hpp"

namespace df::factory {
namespace detail {
namespace {

struct CatalogueEntry {
    int first,last;
    std::string_view key,name,layout;
    EngineFamily family;
    bool turbo;
    int fee;
    double power,wear;
    int price,days;
};
constexpr std::array<CatalogueEntry,7> catalogue{{
    {1967,1999,"hartwell","Hartwell","V8",EngineFamily::v8,false,16,.985,.76,12,14},
    {1967,1995,"bellini","Bellini","V12",EngineFamily::v12,false,49,1.055,1.15,21,16},
    {1967,1982,"adler","Adler","F12",EngineFamily::flat12,false,34,1.025,.94,17,14},
    {1967,1969,"westbrook","Westbrook","H16",EngineFamily::h16,false,25,1.040,1.32,18,18},
    {1977,1988,"durand","Durand","V6",EngineFamily::v6,true,44,1.010,.93,19,14},
    {1982,1988,"kessler","Kessler","I4",EngineFamily::i4,true,51,1.060,1.24,22,17},
    {1989,1999,"lenoir","Lenoir","V10",EngineFamily::v10,false,46,1.045,.98,20,15}
}};
constexpr std::array<std::string_view,5> modes{"Standard","Buy","Lease","Works","In-house"};

Json rivalKeys(int year,std::uint32_t seed,std::string_view worksKey) {
    auto keys=Json::array({worksKey});
    RandomStream rng(seed ^ static_cast<std::uint32_t>(year*100003));
    for (int rival=0;rival<2;++rival) {
        int budget=rival==0?integer(rng,55,85):integer(rng,32,62);
        const bool turbo=rival==0?career::periodRules(year).turboAllowed:in(year,1982,1986);
        const auto offers=suppliers(year,turbo);
        require(!offers.empty(),"The rival constructor has no legal engine bids.");
        budget=std::max(budget,std::ranges::min(offers,{},&Supplier::fee).fee);
        const double wearWeight=rival==0?3:12;
        std::string selection;
        double merit=-100.;
        for (const auto& offer:offers) {
            if (offer.fee>budget) continue;
            const double score=100*offer.power-wearWeight*offer.wear+rng.uniform(-3,3);
            if (score>merit) {
                merit=score;
                selection=offer.key;
            }
        }
        keys.push_back(std::move(selection));
    }
    return keys;
}

std::string customerKey(std::string_view key) {
    if (key.ends_with("-w")) key.remove_suffix(2);
    return std::string(key);
}

bool sponsorTail(const Json& data) {
    const auto& sponsors=optional(data["campaign"],"sponsors");
    if (const auto& active=optional(sponsors,"active");active.is_array())
        return std::ranges::any_of(active.as_array(),[](const Json& sponsor) {return sponsor.value("panel",-1)==2;});
    return false;
}

int price(const Json& data,std::string_view mode,std::string_view key,bool rights) {
    require(data.contains("campaign") && indexOf(modes,mode)>0,"Choose a GP1 power-unit programme.");
    const auto& world=data["campaign"];
    const auto& cfg=world["config"];
    const auto& countries=cfg["countries"];
    const auto& base=item(countries,integer(world,"base"));
    const auto industry=integer(base,"industry");
    const auto& engine=cfg["engines"];
    if (mode=="In-house") return std::max(8,integer(engine,"factory_cost")-3*industry-10*(integer(data,"origin")==2));
    const auto offer=supplier(era(data),customerKey(key));
    unsigned letters=0;
    for (const auto c:offer.key) letters+=static_cast<unsigned char>(c);
    const auto nation=letters%countries.size();
    const auto& origin=countries.at(nation);
    const auto ally=base["bloc"]==origin["bloc"];
    const auto rebate=2*int(ally)+integer(origin,"industry")-1;
    if (mode=="Lease") return std::max(1,integer(engine,"lease_cost")+offer.fee/8-rebate);
    if (mode=="Works") return std::max(4,offer.fee+30-rebate-12*int(rights));
    return std::max(3,offer.fee-rebate);
}

void sign(Json& data,const Supplier& deal,std::string_view mode,int cost,bool rights) {
    const auto& lab=optional(data,"engine_lab");
    requireOpen(data);
    require(rounds(data)==0 && !contracted(data,0),"Both cars must be free before round one.");
    require(!present(lab,"build") && (!present(lab,"proofs") || lab["proofs"].empty()),
            "The dyno programme has locked this year's engine.");
    charge(data,cost);
    data["suppliers"]=rivalKeys(era(data),season(data)["seed"].get<std::uint32_t>(),deal.key);
    data["turbo"]=deal.turbo;
    data["workshop_credit"]=0;
    if (data.contains("campaign")) {
        auto& motors=data["campaign"]["motors"];
        require(str(motors,"mode")=="Standard","A power-unit programme is already signed.");
        motors["mode"]=mode;
        motors["contribution"]=cost;
        motors["sponsor_rights"]=rights;
        motors["contracts"].push_back(std::to_string(year(data))+"   "+std::string(mode)+"   "+
                                      std::string(deal.name)+" "+std::string(deal.layout)+"   £"+std::to_string(cost)+"k");
    }
    for (int team=0;team<3;++team) {
        const auto contract=contracted(data,team);
        if (!contract) continue;
        note(data,item(data["teams"],team).as_string()+"   "+std::string(contract->name)+" "+std::string(contract->layout)+
             "   "+(contract->works?"works":"customer")+"   "+std::to_string(year(data))+(team==0?bill(cost):""));
    }
}

} // namespace

std::optional<Supplier> contracted(const Json& data,int team) {
    const auto& key=rowOrNull(optional(data,"suppliers"),static_cast<std::size_t>(team));
    if (key.is_null()) return {};
    return supplier(era(data),key.as_string());
}

PowertrainSpec powertrain(int year,int team,double hp,bool turbo,const Json& supply) {
    if (!supply.is_null()) {
        const auto offer=supplier(year,supply.as_string());
        require(offer.turbo==turbo,"Supplier does not match the selected induction.");
        return historicalPowertrain(year,offer.family,hp*745.7,turbo,offer.power,offer.wear);
    }
    auto spec=historicalPowertrainFor(year,team,turbo,hp*745.7);
    if (spec.turbo.has_value()!=turbo) {
        const std::array natural{EngineFamily::v12,EngineFamily::v8,EngineFamily::i6};
        const std::array larger{EngineFamily::v8,EngineFamily::v10,EngineFamily::v8};
        const auto family=turbo?(team==2?EngineFamily::i4:EngineFamily::v6):
            (spec.rules.naturalLitres==3.5?larger:natural).at(static_cast<std::size_t>(team));
        spec=historicalPowertrain(year,family,hp*745.7,turbo);
    }
    return spec;
}

void motorWinter(Json& data) {
    if (!data.contains("campaign")) return;
    auto& motors=data["campaign"]["motors"];
    motors["mode"]="Standard";
    motors["customer"]=-1;
    motors["contribution"]=0;
    motors["sponsor_rights"]=false;
}

void motorRound(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    if (!data.contains("campaign")) return;
    const auto& motors=data["campaign"]["motors"];
    const auto mode=str(motors,"mode");
    if (mode=="Lease") {
        const auto offer=contracted(data,0);
        require(offer.has_value(),"Missing engine lease agreement.");
        df::office::detail::draw(data,2+(offer->fee-30*int(offer->works))/20,"Engine lease payment",true);
    }
    if (mode=="Works" && flag(motors,"sponsor_rights")) {
        int score=0;
        for (std::size_t index=0;index<result.order.size();++index) {
            const auto car=static_cast<std::size_t>(result.order[index]);
            if (result.finish[car] && session.grid[car].team==0 && session.grid[car].nominated)
                score+=session.rules.points[index];
        }
        if (score>=6) df::office::detail::credit(data,2,"Works publicity bonus");
    }
}

} // namespace detail

using namespace detail;

std::vector<Supplier> suppliers(int year,bool turbo) {
    const auto era=career::periodRules(year);
    if ((turbo && !era.turboAllowed) || (!turbo && era.turboRequired)) return {};
    std::vector<Supplier> choices;
    for (const auto& row:catalogue) {
        if (!in(era.year,row.first,row.last) || row.turbo!=turbo) continue;
        choices.push_back({std::string(row.key),row.name,row.layout,row.family,row.turbo,false,row.fee,row.power,row.wear,row.price,row.days});
        choices.push_back({std::string(row.key)+"-w",row.name,row.layout,row.family,row.turbo,true,row.fee+30,
                           roundEven((row.power+.035)*1000)*.001,roundEven((row.wear+.08)*100)*.01,row.price-4,row.days-7});
    }
    return choices;
}

Supplier supplier(int year,std::string_view key) {
    for (const auto induction:{false,true})
        for (auto& offer:suppliers(year,induction)) if (offer.key==key) return std::move(offer);
    throw std::invalid_argument("No such engine contract is available this year.");
}

void signSupplier(career::Career& book,std::string_view key) {
    book.mutate([&](Json& data) {
        const auto deal=supplier(era(data),key);
        sign(data,deal,deal.works?"Works":"Buy",deal.fee,false);
    });
}

int motorPrice(const career::Career& book,std::string_view mode,std::string_view key,bool rights) {
    return price(book.document(),mode,key,rights);
}

void commissionMotor(career::Career& book,std::string_view mode,std::string_view key,bool rights) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        require(data.contains("campaign") && flag(data["campaign"],"founded"),"Complete the historical series first.");
        auto& motors=data["campaign"]["motors"];
        require(rounds(data)==0 && str(motors,"mode")=="Standard" && !contracted(data,0),"Both cars must be free before round one.");
        require(!present(data,"engine_lab"),"The dyno programme has locked this year's engine.");
        const auto cost=price(data,mode,key,rights);
        if (mode=="In-house") {
            df::office::detail::draw(data,cost,"Engine division");
            motors["mode"]=mode;
            motors["contracts"].push_back(std::to_string(year(data))+"   "+item(data["teams"],0).as_string()+
                                          " enters its own engine, series "+std::to_string(integer(motors,"development")+1)+".");
            return;
        }
        const auto works=mode=="Works";
        if (works) {
            require(integer(data["campaign"]["treasury"],"goodwill")>=(rights?30:47),
                    "The works team requests branding rights or better results.");
            require(!rights || !sponsorTail(data),"The tail is already let to another sponsor.");
        }
        const auto deal=supplier(era(data),customerKey(key)+(works?"-w":""));
        sign(data,deal,mode,cost,rights && works);
    });
}

void developMotor(career::Career& book) {
    book.mutate([](Json& data) {
        requireOpen(data);
        auto& motors=data["campaign"]["motors"];
        require(str(motors,"mode")=="In-house","Establish an engine division first.");
        const auto development=integer(motors,"development");
        require(development<8,"The engine family is fully developed.");
        df::office::detail::draw(data,18+3*development,"Combustion chamber development");
        add(motors,"development",1);
    });
}

void supplyMotor(career::Career& book,int team) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        bounds(team,1,2,"Choose a customer team.");
        auto& world=data["campaign"];
        auto& motor=world["motors"];
        require(str(motor,"mode")=="In-house" && integer(motor,"customer")==-1 && rounds(data)==0,
                "The engine division can supply one customer before round one.");
        const auto turbo=team==1?career::periodRules(year(data)).turboAllowed:in(era(data),1982,1986);
        require(turbo==flag(data,"turbo"),"The customer uses another induction formula.");
        auto& company=item(world["treasury"]["companies"],team-1);
        const auto fee=integer(world["config"]["engines"],"customer_fee")+integer(motor,"development");
        require(integer(company,"capital")>=fee-15,"The customer cannot fund this contract.");
        motor["customer"]=team;
        add(company,"capital",-fee);
        const auto name=item(data["teams"],team).as_string();
        df::office::detail::credit(data,fee,name+"   Engine supply");
        add(motor,"royalties",fee);
        motor["contracts"].push_back(std::to_string(year(data))+"   "+name+" signs for "+
                                     item(data["teams"],0).as_string()+" engines at £"+std::to_string(fee)+"k.");
    });
}

} // namespace df::factory
