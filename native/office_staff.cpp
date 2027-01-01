#include "office_internal.hpp"
#include "office_driver.hpp"
#include <numeric>

namespace df::office {
namespace {
using namespace detail;

constexpr std::array<std::string_view,32> engineerNames{
    "Nora Vale","Theo Lane","Elio Rota","Franz Keller","Celeste Vidal","Tom Price","Martin Wirth","Lou Morel",
    "Ren Ito","Mick Cole","Ruth Pearce","Oscar Reyes","Anna Weiss","Leo Galli","Jean Clerc","Simon Holt",
    "Ken Tanaka","Roy Clarke","Isla Webb","Remy Blin","Vic Sutton","Paul Beard","Marco Poli","Noel Reed",
    "Sam Mercer","Clara Haas","Evan Hughes","Arne Vogel","Andre Serra","Luc Meier","Frank Wells","Robin Stone"
};
constexpr std::array<std::string_view,6> engineerSkills{"technical","communication","strategy","composure","understanding","experience"};
constexpr std::array<std::string_view,7> strategistSkills{"tactics","weather","tyres","risk","composure","experience","adaptability"};
constexpr std::array<std::string_view,12> houseStrategists{
    "Edith Marsh","Hugo Renn","Marcelle Blanc","Lewis Orr","Sofia Bellini","Walter Ross",
    "Daniel Nadeau","Marta Vogt","Felix Costa","Emil Moser","Anne Roussel","Tomas Berg"
};
constexpr std::array<std::string_view,18> freeStrategists{
    "Rita Grant","Gabriel Sanz","Yvonne Caron","Jan Riedel","Peter Dunne","Frida Suter",
    "Ivo Varga","Lucia Bruno","Anders Lind","Ana Duarte","Eric Novak","Aline Roche",
    "Sara Beck","Hideo Arai","Gordon Mills","Mara Voss","Gianni Perri","Jules Perrin"
};
constexpr std::array<std::string_view,4> strategySpecialties{"Race tactics","Weather calls","Tyre management","Decisions under pressure"};
constexpr std::array<std::string_view,12> directors{
    "Sandro Mori","Sylvia Watts","Bert Keane","Bruno Graf","Morgan Nash","David Turner",
    "Tessa Wells","Rene Marchal","Ruth Stein","Luciano Riva","Martin Sloan","Willem Krol"
};
constexpr std::array<std::string_view,12> designers{
    "Otto Berg","Lucie Vidal","Duncan Carr","Giorgio Serra","Jo Carter","Elsa Conti",
    "Frans Bosch","Marcus Hill","Yves Lacroix","Rita Bruno","Claus Meyer","Anna Reid"
};

std::string engineerName(int uid) { return std::string(engineerNames.at(static_cast<std::size_t>(uid))); }
std::string engineerName(const Json& person) { return engineerName(integer(person,"uid")); }

template<class Document> auto& engineer(Document& data,int seat) {
    auto& roster=staff(data);
    return item(roster["people"],item(roster["seats"],seat).template get<int>());
}

int assignedDriver(const Json& data,const career::SessionSpec& session,int seat) {
    return data.contains("market") ? integer(deal(data,seat),"driver") : session.grid.at(static_cast<std::size_t>(seat)).uid;
}

int skillSum(const Json& person,const auto& skills) {
    return std::accumulate(skills.begin(),skills.end(),0,[&](int sum,std::string_view key) { return sum+integer(person,key); });
}

Json newEngineer(std::uint64_t seed,int uid) {
    RandomStream rng(seed^static_cast<unsigned>(20317*(uid+1)));
    auto person=Json::object({{"uid",uid},{"morale",68},{"loyalty",56},{"salary",0},{"years",1},{"bonds",Json::array()}});
    for (auto key:engineerSkills) person[key]=integer(rng,44,83);
    const auto top=engineerSkills.at(static_cast<std::size_t>(uid%5));
    person[top]=integer(rng,86,96);
    if (uid<2) {
        for (auto key:engineerSkills) person[key]=integer(rng,43,67);
        person[top]=75;
        person["experience"]=26;
    } else {
        person["years"]=0;
        person["salary"]=9+divFloor(skillSum(person,engineerSkills)-310,13);
    }
    return person;
}

bool away(const Json& staff,int uid) {
    return std::ranges::any_of(array(staff,"away"),[&](const Json& pair) { return pair.at(0)==Json(uid); });
}

std::vector<int> candidates(const Json& roster,bool excludeShortlist) {
    std::vector<int> result;
    for (int uid=0;uid<count(roster["people"]);++uid)
        if (!has(roster["seats"],uid) && (!excludeShortlist || !has(roster["shortlist"],uid)) && !away(roster,uid)) result.push_back(uid);
    return result;
}

void shortlist(Json& roster,std::uint64_t seed) {
    const auto free=candidates(roster,false);
    RandomStream rng(seed^104729u);
    // random.sample uses the set selection path for this 30-person pool.
    // A small pool after multiple releases uses its shrinking pool path.
    std::vector<int> drawn;
    if (free.size()<=21) {
        auto pool=free;
        for (int i=0;i<4;++i) {
            const auto selected=rng.below(static_cast<unsigned>(pool.size()-static_cast<std::size_t>(i)));
            drawn.push_back(pool[selected]);
            pool[selected]=pool[pool.size()-1-static_cast<std::size_t>(i)];
        }
    } else {
        while (drawn.size()<4) {
            const auto uid=free.at(rng.below(static_cast<unsigned>(free.size())));
            if (std::ranges::find(drawn,uid)==drawn.end()) drawn.push_back(uid);
        }
    }
    roster["shortlist"]=toArray(drawn);
}

double chemistry(const Json& person,int driver) {
    if (driver<0) return .5;
    for (const auto& pair:array(person,"bonds")) if (pair.at(0)==Json(driver)) return pair.at(1).as_number()/100.;
    return (23+integer(person,"understanding")/3+(integer(person,"uid")*7+driver*11)%13)/100.;
}

void setChemistry(Json& person,int driver,int chemistryPercent) {
    auto& rows=person["bonds"].as_array();
    const auto position=std::ranges::lower_bound(rows,driver,{},[](const Json& pair) { return pair.at(0).get<int>(); });
    const auto record=Json::array({driver,std::clamp(chemistryPercent,0,100)});
    if (position!=rows.end() && position->at(0)==Json(driver)) *position=record;
    else rows.insert(position,record);
}

StaffOffer engineerOffer(const Json& data,int seat,int uid,int years) {
    if (!data.contains("market") || flag(market(data),"locked")) return {0,0,"Recruitment reopens in winter."};
    if (!in(seat,0,1) || !in(uid,0,static_cast<int>(engineerNames.size())-1) || !in(years,1,3))
        return {0,0,"Choose an engineer and a one to three year term."};
    if (lockActive(data)) return {0,0,"Finish the current weekend first."};
    if (!data.contains("campaign") && year(data)+years>2000) return {0,0,"Contracts must end by 1999."};
    const auto& roster=staff(data);
    const auto& old=engineer(data,seat);
    const auto& person=item(roster["people"],uid);
    const auto former=integer(old,"uid"), term=integer(old,"years"), salary=integer(old,"salary");
    StaffOffer offer;
    if (uid==former) {
        if (years<=term) return {0,0,"Choose a longer term to extend this deal."};
        offer.salary=std::min(40,std::max(salary,9+skillSum(person,engineerSkills)/52)+3*(integer(person,"loyalty")<35));
        offer.cost=offer.salary-(term ? salary : 0);
    } else {
        if (!has(roster["shortlist"],uid)) return {0,0,"Choose an available engineer."};
        offer.salary=integer(person,"salary");
        offer.cost=offer.salary+std::max(0,term-1)*salary;
    }
    if (offer.cost>available(data)) offer.issue="Insufficient funds after driver reserves.";
    return offer;
}

void release(Json& roster,Json& person,int seasons) {
    auto& rows=roster["away"].as_array();
    rows.push_back(Json::array({person["uid"],seasons}));
    if (rows.size()>engineerNames.size()-9) rows.erase(rows.begin());
    person["years"]=0;
    person["salary"]=std::max(10,integer(person,"salary"));
    person["loyalty"]=48;
}

void promote(Json& data,int seat) {
    auto& roster=staff(data);
    const auto free=candidates(roster,true);
    require(!free.empty(),"The engineer pool cannot fill a vacant race seat.");
    item(roster["seats"],seat)=free.front();
    auto& person=engineer(data,seat);
    person["years"]=1;
    person["salary"]=0;
    person["morale"]=65;
    person["loyalty"]=55;
}

std::vector<Recruit> technicalAt(const Json& data,std::string_view role) {
    require(role=="director" || role=="designer","Choose a technical office role.");
    const auto& office=season(data)["technical"];
    const auto& incumbent=item(office,0)[role]["name"];
    const auto& pool=role=="director" ? directors : designers;
    const auto index=role=="director" ? 1u : 2u;
    const auto seed=data["seed"].as_unsigned();
    RandomStream draw(seed^static_cast<unsigned>(year(data)*7919)^index);
    std::vector<Recruit> result;
    for (std::size_t specialty=0;specialty<4;++specialty) {
        std::vector<std::size_t> names;
        for (auto i=specialty;i<pool.size();i+=4) if (incumbent!=Json(pool[i])) names.push_back(i);
        const auto chosen=names.at(draw.below(static_cast<unsigned>(names.size())));
        const auto name=pool.at(chosen);
        if (item(office,1)[role]["name"]==Json(name) || item(office,2)[role]["name"]==Json(name)) continue;
        RandomStream profile(seed^(index*19391u)^(chosen*513u));
        std::array<int,4> ratings{};
        for (auto& value:ratings) value=integer(profile,46,75);
        ratings.at(specialty)=integer(profile,85,96);
        const auto experience=integer(profile,46,82);
        const auto fee=20+divFloor(std::accumulate(ratings.begin(),ratings.end(),experience)-260,5);
        constexpr std::array<std::string_view,4> leadership{"Planning","Budgeting","Integration","Leadership"};
        constexpr std::array<std::string_view,4> design{"Engine","Chassis","Reliability","Aerodynamics"};
        result.push_back({Json::object({{"name",name},{"role",role},{"ratings",toArray(ratings)},{"experience",experience},{"projects",0}}),
            std::string((role=="director" ? leadership : design).at(specialty)),fee});
    }
    return result;
}

std::vector<Recruit> strategistsAt(const Json& data) {
    const auto& incumbent=season(data)["strategist"]["name"];
    const auto seed=data["seed"].as_unsigned();
    RandomStream draw(seed^static_cast<unsigned>(year(data)*16333));
    std::vector<Recruit> result;
    constexpr std::array primary{0,1,2,3}, secondary{6,5,6,4};
    for (std::size_t i=0;i<strategySpecialties.size();++i) {
        const auto n=i+strategySpecialties.size()*draw.below(static_cast<unsigned>((freeStrategists.size()+3-i)/4));
        const auto name=freeStrategists.at(n);
        if (incumbent==Json(name)) continue;
        RandomStream skills(seed^(21839u*(n+1)));
        auto person=Json::object({{"name",name}});
        for (auto key:strategistSkills) person[key]=integer(skills,42,72);
        person[strategistSkills.at(static_cast<std::size_t>(primary[i]))]=integer(skills,85,95);
        person[strategistSkills.at(static_cast<std::size_t>(secondary[i]))]=integer(skills,72,85);
        const auto fee=24+divFloor(skillSum(person,strategistSkills)-350,8);
        result.push_back({std::move(person),std::string(strategySpecialties.at(i)),fee});
    }
    return result;
}

const Recruit& selected(const std::vector<Recruit>& offers,std::string_view name) {
    const auto found=std::ranges::find_if(offers,[&](const Recruit& offer) { return offer.person["name"]==Json(name); });
    require(found!=offers.end(),"Choose a current candidate for this post.");
    return *found;
}

void chargeStaff(Json& data,int amount,std::string text) {
    require(available(data)>=amount,"Insufficient funds after contract reserves.");
    add(data,"funds",-amount);
    note(data,std::move(text));
}

} // namespace

std::string raceEngineerName(const Json& person) {
    // Persistent staff rows identify an engineer by UID. The named chief
    // designer stands in for a seat in older founding documents.
    return person.contains("uid") ? engineerName(person) : person["name"].as_string();
}
void pairRaceEngineer(Json& person,double chemistry) {
    using detail::integer;
    person["name"]=raceEngineerName(person);
    person["chemistry"]=chemistry;
    const auto support=(chemistry-.5)*.16+
        (integer(person,"communication")+integer(person,"understanding")+integer(person,"morale")-180)*.00045;
    person["support"]=support;
    person["relief"]=(integer(person,"composure")+integer(person,"experience")-110)*.0007+support*.45;
}
StaffOffer engineerQuote(const career::Career& book,int seat,int uid,int years) { return engineerOffer(book.document(),seat,uid,years); }

void hireEngineer(career::Career& book,int seat,int uid,int years) {
    book.mutate([&](Json& data) {
        const auto offer=engineerOffer(data,seat,uid,years);
        require(offer.issue.empty(),offer.issue);
        auto& roster=staff(data);
        auto& old=engineer(data,seat);
        auto& person=item(roster["people"],uid);
        if (&person!=&old) {
            release(roster,old,1);
            item(roster["seats"],seat)=uid;
            std::erase(roster["shortlist"].as_array(),Json(uid));
            const auto free=candidates(roster,true);
            RandomStream pick(data["seed"].as_unsigned()+static_cast<unsigned>(year(data)+uid));
            roster["shortlist"].push_back(free.at(pick.below(static_cast<unsigned>(free.size()))));
        }
        person["years"]=years;
        person["salary"]=offer.salary;
        rating(person,"loyalty",6);
        chargeStaff(data,offer.cost,engineerName(uid)+"   0"+std::to_string(7+seat)+"   £"+std::to_string(offer.salary)+"k / yr   "+
            std::to_string(years)+" yr   Paid £"+std::to_string(offer.cost)+"k");
    });
}

void swapEngineers(career::Career& book) {
    book.mutate([&](Json& data) {
        editable(data);
        auto& seats=staff(data)["seats"].as_array();
        std::ranges::reverse(seats);
        note(data,"Assignments   07 "+engineerName(engineer(data,0))+"   /   08 "+engineerName(engineer(data,1)));
    });
}

std::vector<Recruit> technicalMarket(const career::Career& book,std::string_view role) {
    require(book.mode()!=career::Mode::Championship,"Recruitment belongs to a constructor career.");
    return technicalAt(book.document(),role);
}

void hireTechnical(career::Career& book,std::string_view role,std::string_view name) {
    book.mutate([&](Json& data) {
        editable(data);
        require(!flag(market(data),"locked"),"Recruitment reopens in winter.");
        const auto offers=technicalAt(data,role);
        const auto& hire=selected(offers,name);
        auto& office=item(season(data)["technical"],0);
        office[role]=hire.person;
        rating(office,"cohesion",-12);
        chargeStaff(data,hire.fee,std::string(role=="director" ? "Technical director" : "Chief designer")+
            "   "+std::string(name)+"   -£"+std::to_string(hire.fee)+"k");
    });
}

std::vector<Recruit> strategistMarket(const career::Career& book) {
    require(book.mode()!=career::Mode::Championship,"Recruitment belongs to a constructor career.");
    return strategistsAt(book.document());
}

void hireStrategist(career::Career& book,std::string_view name) {
    book.mutate([&](Json& data) {
        editable(data);
        require(!flag(market(data),"locked"),"Recruitment reopens in winter.");
        const auto offers=strategistsAt(data);
        const auto& hire=selected(offers,name);
        season(data)["strategist"]=hire.person;
        chargeStaff(data,hire.fee,std::string(name)+"   Race strategist   Recruitment -£"+std::to_string(hire.fee)+"k");
    });
}

namespace detail {

Json initialStrategist(std::uint64_t seed,int team) {
    require(in(team,0,2),"Invalid strategist's constructor.");
    RandomStream names(seed^67391u), skills(seed^(90703u*static_cast<unsigned>(team+1)));
    const auto name=(names.below(static_cast<unsigned>(houseStrategists.size()))+static_cast<unsigned>(team))%houseStrategists.size();
    auto result=Json::object({{"name",houseStrategists.at(name)}});
    for (auto key:strategistSkills) result[key]=integer(skills,44,70);
    result["experience"]=integer(skills,22,41);
    return result;
}

void initializeStaff(Json& data) {
    const auto seed=data["seed"].as_unsigned();
    auto& s=season(data);
    if (!s.contains("staff")) {
        auto staff=Json::object({{"people",Json::array()},{"seats",Json::array({0,1})},{"shortlist",Json::array()},{"away",Json::array()}});
        for (int i=0;i<static_cast<int>(engineerNames.size());++i) staff["people"].push_back(newEngineer(seed,i));
        shortlist(staff,seed+static_cast<unsigned>(year(data)-career::firstYear));
        s["staff"]=std::move(staff);
    }
    if (!s.contains("strategist")) {
        auto strategist=initialStrategist(seed);
        rating(strategist,"experience",(year(data)-career::firstYear)*seasonRounds+rounds(data));
        s["strategist"]=std::move(strategist);
    }
}

void validateStaff(const Json& data) {
    const auto& roster=staff(data);
    require(roster["people"].size()==engineerNames.size(),"Invalid race engineer pool.");
    std::set<int> ids;
    const auto validUid=[&](int uid) { return in(uid,0,static_cast<int>(engineerNames.size())-1) && ids.insert(uid).second; };
    for (auto uid:toFixed<int,2>(roster["seats"])) require(validUid(uid),"Invalid race engineer assignments.");
    for (auto uid:toFixed<int,4>(roster["shortlist"])) require(validUid(uid),"Invalid race engineer shortlist.");
    for (const auto& pair:array(roster,"away")) {
        const auto row=toFixed<int,2>(pair);
        require(validUid(row[0]) && in(row[1],1,2),"Invalid race engineer absence.");
    }
    require(ids.size()<=engineerNames.size()-3,"Race engineer pool has no available replacements.");
    const auto drivers=data.contains("market") ? count(market(data)["drivers"]) : static_cast<int>(career::gridSize);
    for (int uid=0;uid<static_cast<int>(engineerNames.size());++uid) {
        const auto& person=item(roster["people"],uid);
        require(person["uid"]==Json(uid),"Invalid race engineer identity.");
        for (auto key:engineerSkills) require(in(integer(person,key),0,100),"Invalid race engineer skill.");
        for (auto key:{"morale","loyalty"}) require(in(integer(person,key),0,100),"Invalid race engineer ratings.");
        require(in(integer(person,"salary"),0,40) && in(integer(person,"years"),0,3),"Invalid race engineer pay or term.");
        if (!has(roster["seats"],uid)) require(!integer(person,"years") && integer(person,"salary")>0,"Free engineer has an active contract.");
        else if (!integer(person,"salary")) require(integer(person,"years")==1,"A house race engineer must have a standing assignment.");
        int previous=-1;
        for (const auto& pair:array(person,"bonds")) {
            const auto row=toFixed<int,2>(pair);
            require(in(row[0],previous+1,drivers-1) && in(row[1],0,100),"Invalid engineer and driver chemistry.");
            previous=row[0];
        }
    }
    const auto& strategist=season(data)["strategist"];
    require(label(str(strategist,"name"),32),"Invalid race strategist name.");
    for (auto key:strategistSkills) require(in(integer(strategist,key),0,100),"Invalid race strategist skill.");
}

void winterStaff(Json& data) {
    if (year(data)==career::firstYear) return;
    auto& roster=staff(data);
    const auto& former=data["history"].as_array().back();
    auto& absent=roster["away"].as_array();
    std::erase_if(absent,[](const Json& pair) { return pair.at(1)==Json(1); });
    for (auto& pair:absent) pair.at(1)=1;
    for (int seat=0;seat<2;++seat) {
        auto& person=engineer(data,seat);
        const auto uid=integer(item(former["contracts"],seat),"driver");
        const auto rival=existingSeat(market(data),uid);
        const auto salary=integer(person,"salary");
        if (salary && integer(person,"years")>0) {
            add(person,"years",-1);
            if (integer(person,"years")) {
                const auto bill=engineerName(person)+"   Annual salary";
                if (available(data)>=salary) chargeStaff(data,salary,bill+"   -£"+std::to_string(salary)+"k");
                else draw(data,salary,bill,true);
                continue;
            }
        }
        const bool follows=rival>=2 && chemistry(person,uid)>=.72;
        const bool approached=integer(person,"loyalty")<35 || (integer(person,"morale")<42 && integer(person,"experience")>=50);
        const auto name=engineerName(person);
        if (follows || approached) {
            note(data,follows ? name+" followed "+item(former["names"],seat).as_string()+" to "+item(data["teams"],rival/2).as_string()+"." :
                name+" left the garage for a rival offer.");
            release(roster,person,2);
            promote(data,seat);
            note(data,engineerName(engineer(data,seat))+" promoted to car 0"+std::to_string(7+seat)+".");
        } else if (!integer(person,"years")) note(data,name+" out of contract. Renew before registration to retain.");
    }
    shortlist(roster,data["seed"].as_unsigned()+static_cast<unsigned>(year(data)));
}

void registerStaff(Json& data) {
    initializeStaff(data);
    for (int seat=0;seat<2;++seat) {
        auto& person=engineer(data,seat);
        if (integer(person,"years")) continue;
        const auto name=engineerName(person);
        release(staff(data),person,1);
        promote(data,seat);
        note(data,name+" released. "+engineerName(engineer(data,seat))+" promoted to car 0"+std::to_string(7+seat)+".");
    }
}

void prepareStaff(const Json& data,career::SessionSpec& session) {
    auto rows=Json::array();
    for (int seat=0;seat<2;++seat) {
        auto person=engineer(data,seat);
        const auto bond=chemistry(person,assignedDriver(data,session,seat));
        pairRaceEngineer(person,bond);
        rows.push_back(std::move(person));
    }
    session.setup["office"]["engineers"]=std::move(rows);
    session.setup["office"]["strategist"]=season(data)["strategist"];
}

void classifyStaff(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    const auto& politics=optional(result.archive,"politics");
    for (int seat=0;seat<2;++seat) {
        auto& person=engineer(data,seat);
        const auto i=static_cast<std::size_t>(seat);
        const auto uid=assignedDriver(data,session,seat);
        const auto& verdicts=optional(politics,"verdict");
        const auto& replies=optional(politics,"reply");
        const auto& queue=optional(politics,"queued");
        const auto verdict=verdicts.is_array() ? verdicts.at(i).as_string() : "";
        const auto reply=replies.is_array() ? replies.at(i).as_string() : "";
        const bool queued=queue.is_array() && queue.at(i).as_bool();
        const bool bad=verdict=="broken" || reply=="late" || reply=="abandoned";
        const bool backed=verdict=="kept" || reply=="kept" || reply=="delivered" || reply=="loan";
        const bool neglected=queued || reply=="demoted" || reply=="spec" || reply=="challenger" || reply=="passed";
        const auto outcome=!result.finish[i] ? -3 : rank(result,seat)<2 ? 3 : 1;
        setChemistry(person,uid,roundEven(100*chemistry(person,uid))+2+(outcome>1)+2*backed-4*bad-2*neglected);
        rating(person,"morale",outcome+4*backed-14*bad-5*neglected);
        rating(person,"loyalty",1+3*backed-11*bad-4*neglected);
        rating(person,"experience",1);
        if (integer(person,"experience")<100) {
            const auto skill=static_cast<std::size_t>((integer(person,"experience")+integer(person,"uid"))%5);
            rating(person,engineerSkills.at(skill),1);
        }
    }
    rating(season(data)["strategist"],"experience",1);
}

} // namespace detail
} // namespace df::office
