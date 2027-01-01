#include "career_internal.hpp"
#include <sstream>

namespace df::career::detail {
namespace {

std::vector<std::string> words(const char* values) {
    std::istringstream input(values);
    std::vector<std::string> result;
    for (std::string word;input>>word;) result.push_back(std::move(word));
    return result;
}

const std::string& choose(RandomStream& rng,const std::vector<std::string>& values) {
    return values.at(rng.below(static_cast<unsigned>(values.size())));
}

void recruit(Json& market,RandomStream& rng,bool trainee,bool contender,const Json& world={}) {
    std::set<std::string> active,used;
    auto& drivers=market["drivers"];
    for (const auto& driver:drivers.as_array()) {
        auto name=str(driver,"name");
        if (!flag(driver,"retired")) active.insert(surname(name));
        used.insert(std::move(name));
    }
    if (!world.is_null()) {
        for (auto key:{"past","academy"})
            for (const auto& person:array(world[key],"people")) used.insert(str(person,"name"));
        const auto& academy=world["academy"];
        for (const auto& club:array(academy,"clubs")) for (const auto& uid:array(club,"members"))
            active.insert(surname(str(item(academy["people"],uid.get<int>()),"name")));
        const auto& races=academy["races"].as_array();
        if (!races.empty() && !races.back()["titles"].empty())
            active.insert(surname(races.back()["titles"].at(0).as_string()));
    }
    std::vector<std::string> available;
    for (const auto& name:lastNames()) if (!active.contains(surname(name))) available.push_back(name);
    const auto last=choose(rng,available);
    available.clear();
    for (const auto& first:firstNames()) {
        auto name=first+" "+last;
        if (!used.contains(name)) available.push_back(std::move(name));
    }
    const auto name=choose(rng,available);
    const auto age=trainee ? integer(rng,18,22) : integer(rng,23,36);
    const auto pace=trainee ? rng.uniform(.934,.956) : contender ? rng.uniform(.973,.987) : rng.uniform(.946,.971);
    const auto ask=trainee ? 20 : roundEven(22+(pace-.93)*680)+integer(rng,-3,5);
    const auto scatter=rng.uniform(.009,.024);
    const auto attack=rng.uniform(.33,.89);
    drivers.push_back(newDriver(count(drivers),name,age,ask,pace,scatter,attack));
}

int reserve(const Json& deal) {
    return deal.is_null() ? 0 : integer(deal,"salary")+seasonRounds*integer(deal,"bonus");
}

int exitFee(const Json& deal) {
    return deal.is_null() ? 0 : (integer(deal,"salary")*integer(deal,"years")+1)/2;
}

int factoryOverhead(const Json& data) {
    const auto& factory=optional(data,"factory");
    if (factory.is_null()) return 0;
    int total=0;
    for (const auto& team:array(factory,"teams")) {
        const auto staff=toFixed<int,3>(team["staff"]);
        total+=staff[0]+2*staff[1]+3*staff[2];
    }
    for (const auto& n:array(factory,"levels")) total+=n.get<int>();
    return std::max(0,total-15);
}

void news(Json& market,std::string line,bool newest=false) {
    auto& list=market["news"].as_array();
    if (newest) list.insert(list.begin(),std::move(line));
    else list.emplace_back(std::move(line));
    if (list.size()>24) list.resize(24);
}

std::string number(int seat) { return (seat<3 ? "0" : "")+std::to_string(7+seat); }

void reviewDriver(Json& driver,RandomStream& rng,bool campaign) {
    add(driver,"age",1);
    const auto age=integer(driver,"age");
    const auto seated=present(driver,"last_seat");
    const auto gain=age<=27 ? (seated ? .005 : .002) : 0.;
    const auto decline=std::max(0,age-33)*.0015;
    const auto pace=std::clamp(driver["_pace"].as_number()+gain-decline+rng.uniform(-.002,.002),.927,.991);
    driver["_pace"]=pace;
    if (seated) driver["_scatter"]=std::max(.008,driver["_scatter"].as_number()*.96);
    const auto premium=std::min(10,4*integer(driver,"titles")+integer(driver,"wins")/2);
    driver["ask"]=campaign ? asking(driver) : std::clamp(roundEven(22+(pace-.93)*680)+premium,20,70);
}

} // namespace

const std::vector<std::string>& firstNames() {
    static const auto names=words(
        "Aldo Arno Axel Basil Bruno Carlo Dale Denis Dino Edgar Eli Emil Erik Evan Felix Finn "
        "Franz Gene Gino Grant Gus Henri Hugo Ian Ivo Jack Jan Jules Kai Kurt Lars Leo Leon "
        "Louis Luc Marco Mario Nico Oscar Paul Peter Piet Raul Remy Rex Rolf Roy Sam Theo Tom "
        "Tony Ugo Vic Walt Will Yves Zeno Alba Ana Bea Cleo Eva Jo June Lina Mara Nell Rosa");
    return names;
}

const std::vector<std::string>& lastNames() {
    static const auto names=words(
        "Aalto Abbot Adler Ames Anders Arlen Aubert Bain Ballard Bauer Beck Bevan Blake Boon "
        "Bowen Brand Braun Brook Calder Campos Carey Carr Casal Chan Cole Costa Crane Cross "
        "Dane Dante Darby Dean Dell Derby Diaz Drake Dubois Ebert Emery Evans Fabre Faria "
        "Ferro Finch Fleming Ford Fox Frost Gallo Garcia Garnier Girard Goto Grant Gray Hardy "
        "Hart Hayes Hill Holm Honda Hurst Ito Kane Keller Kent Klein Laird Lane Laurent Lahti "
        "Leone Lind Lloyd Long Lopez Lowe Mann March Marin Mason Meyer Miles Moore Mori Muir "
        "Navarro Nilsson Nori Novak Oakes Olsen Otto Owen Page Park Piper Price Quinn Reed "
        "Reese Reyes Ritter Roche Rossi Roy Russo Sand Serra Shaw Silva Sloan Soto Stahl "
        "Stein Strand Swift Tani Torres Trent Turner Vale Varga Vogel West Wilde Wood Zeller");
    return names;
}

std::string surname(std::string_view name) {
    const auto space=name.find_last_of(' ');
    auto out=std::string(name.substr(space==std::string_view::npos ? 0 : space+1));
    for (auto& c:out) if (c>='a' && c<='z') c=static_cast<char>(c-'a'+'A');
    return out;
}

Json newDriver(int id,std::string name,int age,int ask,double pace,double scatter,double attack) {
    return Json::object({{"id",id},{"name",std::move(name)},{"age",age},{"ask",ask},
        {"_pace",pace},{"_scatter",scatter},{"_attack",attack},{"last_seat",nullptr},
        {"starts",0},{"wins",0},{"podiums",0},{"poles",0},{"fastest",0},{"retirements",0},
        {"points",0},{"titles",0},{"retired",false}});
}

Json newDeal(int driver,int salary,int bonus,int years) {
    return Json::object({{"driver",driver},{"salary",salary},{"bonus",bonus},{"years",years}});
}

void recruitTrainee(Json& market,RandomStream& rng,const Json& world) {
    recruit(market,rng,true,false,world);
}

Json newMarket(std::uint32_t seed) {
    auto data=Json::object({{"seed",seed},{"year",firstYear},{"locked",false},{"finished",false},
        {"leader",-1},{"drivers",Json::array()},{"seats",Json::array(Json::Array(gridSize))},{"news",Json::array()}});
    RandomStream rng(seed);
    for (int i=0;i<12;++i) recruit(data,rng,i<2,i==2 || i==5 || i==8 || i==10);
    constexpr std::array terms{2,1,3,1};
    for (int i=2;i<6;++i) item(data["seats"],i)=newDeal(i+6,integer(item(data["drivers"],i+6),"ask"),
                                                       integer(rng,0,1),terms[static_cast<std::size_t>(i-2)]);
    return data;
}

int existingSeat(const Json& market,int driver) {
    auto i=0;
    for (const auto& deal:array(market,"seats")) {
        if (!deal.is_null() && integer(deal,"driver")==driver) return i;
        ++i;
    }
    return -1;
}

int asking(const Json& driver) {
    const int starts=integer(driver,"starts");
    if (!starts) return 20;
    const int wins=integer(driver,"wins"), podiums=integer(driver,"podiums"), poles=integer(driver,"poles");
    const auto form=roundEven((18.*wins+16.*podiums+5.*poles)/std::max(6,starts));
    return std::min(70,25+std::min(10,starts/2)+std::min(10,4*integer(driver,"titles")+wins/2)+form);
}

int reserves(const Json& data) {
    if (!data.contains("market")) return 0;
    const auto& seats=data["market"]["seats"];
    int value=factoryOverhead(data);
    for (int i=0;i<2;++i) {
        const auto& deal=item(seats,i);
        value+=deal.is_null() ? 20 : reserve(deal);
    }
    return value;
}

int payroll(const Json& data) {
    if (!data.contains("market")) return 0;
    const auto& s=season(data);
    const bool registered=present(s,"register") && !s["register"]["drivers"].empty();
    const auto& m=data["market"];
    const auto table=standings(s,false,count(s["records"]),{},{});
    int value=factoryOverhead(data);
    for (int i=0;i<2;++i) {
        const auto& deal=item(m["seats"],i);
        if (deal.is_null()) continue;
        const auto match=std::ranges::find_if(table,[&](const auto& row) {
            return registered ? item(s["register"]["drivers"],row.index).template get<int>()==integer(deal,"driver") : row.index==i;
        });
        value+=integer(deal,"salary")+(match==table.end() ? 0 : match->wins*integer(deal,"bonus"));
    }
    return value;
}

Quote makeQuote(const Json& data,int seat,int driver,int salary,int bonus,int years) {
    require(data.contains("market") && !flag(data["market"],"locked"),"Contracts are fixed for the season.");
    require(in(seat,0,1) && in(salary,0,84) && in(bonus,0,3) && in(years,1,3),"Invalid contract terms.");
    const auto& m=data["market"];
    require(in(driver,0,count(m["drivers"])-1),"Unknown driver.");
    const auto& person=item(m["drivers"],driver);
    require(!flag(person,"retired"),"That driver has retired.");
    const auto& seats=m["seats"];
    const auto& old=item(seats,seat);
    const auto& peer=item(seats,1-seat);
    const auto source=existingSeat(m,driver);
    const auto reserveNow=reserve(old)+reserve(peer);
    Quote quote;
    quote.reserve=reserveNow;
    quote.counter=integer(person,"ask");
    if (source==1-seat) {
        quote.message="Already signed for your other car.";
        return quote;
    }
    if (source==seat && years<integer(old,"years")) {
        quote.counter=integer(old,"salary");
        quote.message="Keep at least "+std::to_string(integer(old,"years"))+" years.";
        return quote;
    }
    const int credit=std::clamp(roundEven(12.*integer(person,"wins")/std::max(1,integer(person,"starts"))),1,4);
    int target=integer(person,"ask")+(years-1)*(integer(person,"age")<=25 ? 2 : -2);
    if (source==seat) {
        int guaranteed=integer(old,"salary")+integer(old,"bonus")*credit;
        target=years==integer(old,"years") ? guaranteed : std::max(target,guaranteed);
    } else {
        if (source>=2) {
            const auto& incoming=item(seats,source);
            quote.buyout=exitFee(incoming);
            target=std::max(target,integer(incoming,"salary")+integer(incoming,"bonus")*credit);
        }
        quote.severance=exitFee(old);
    }
    quote.reserve=reserve(peer)+salary+seasonRounds*bonus;
    quote.counter=std::max(12,target-credit*bonus);
    quote.accepted=salary>=quote.counter;
    if (quote.counter>84) quote.message="Keep the existing win bonus.";
    else if (!quote.accepted) quote.message="Agent wants £"+std::to_string(quote.counter)+"k per year.";
    else quote.message="Terms accepted.";
    if (data.contains("campaign")) {
        for (const auto& bid:array(data["campaign"]["contracts"],"bids")) {
            if (integer(bid,"year")==year(data) && integer(bid,"driver")==driver && str(bid,"state")=="Accepted") {
                quote.accepted=false;
                quote.message="The transfer is binding this winter.";
            }
        }
    }
    return quote;
}

void fillRivals(Json& market,RandomStream& rng,const std::set<int>& priority) {
    auto& seats=market["seats"];
    const auto& drivers=market["drivers"];
    std::vector<int> vacancies;
    for (int i=2;i<6;++i) if (item(seats,i).is_null()) vacancies.push_back(i);
    rng.shuffle(vacancies);
    for (int i:vacancies) {
        std::vector<int> pool;
        for (const auto& driver:drivers.as_array()) {
            int uid=integer(driver,"id");
            if (!flag(driver,"retired") && existingSeat(market,uid)<0) pool.push_back(uid);
        }
        auto cheap=pool;
        std::ranges::stable_sort(cheap,{},[&](int uid) { return integer(item(drivers,uid),"ask"); });
        const auto openings=static_cast<unsigned>(item(seats,0).is_null())+static_cast<unsigned>(item(seats,1).is_null());
        cheap.resize(std::min<std::size_t>(openings,cheap.size()));
        std::erase_if(pool,[&](int uid) { return std::ranges::find(cheap,uid)!=cheap.end(); });
        require(!pool.empty(),"No driver available for a rival seat.");
        double best=-1;
        bool preferred=false;
        int uid=-1;
        for (int candidate:pool) {
            const auto& driver=item(drivers,candidate);
            const double interest=driver["_pace"].as_number()+std::min(integer(driver,"wins"),5)*.002-
                driver["_scatter"].as_number()+rng.uniform(-.009,.009);
            const bool lead=priority.contains(candidate);
            if (std::pair{lead,interest}>std::pair{preferred,best}) {
                uid=candidate;
                best=interest;
                preferred=lead;
            }
        }
        const auto& driver=item(drivers,uid);
        const auto bonus=integer(rng,0,1), years=integer(rng,1,3);
        item(seats,i)=newDeal(uid,integer(driver,"ask"),bonus,years);
        const auto name=str(driver,"name");
        if (preferred) news(market,"Rivals approach "+name+" after a breakdown in team relations.");
        const auto& previous=driver["last_seat"];
        const auto action=previous.is_null() ? " signs for #" : previous.get<int>()==i ? " renews for #" :
            " moves from #"+number(previous.get<int>())+" to #";
        news(market,name+action+number(i)+".",true);
    }
}

void bankStandings(Json& data) {
    auto& m=data["market"];
    auto& drivers=m["drivers"];
    if (flag(m,"finished")) return;
    for (auto& driver:drivers.as_array()) if (!flag(driver,"retired")) driver["last_seat"]=nullptr;
    const auto& active=season(data);
    const auto& reg=optional(active,"register");
    const auto table=standings(active,false,count(active["records"]),{},{});
    bool champion=true;
    for (const auto& row:table) {
        const auto uid=reg.is_null() ? integer(item(m["seats"],row.index),"driver") : item(reg["drivers"],row.index).get<int>();
        auto& driver=item(drivers,uid);
        driver["last_seat"]=row.index<6 ? Json(row.index) : Json();
        add(driver,"starts",row.starts);
        add(driver,"titles",champion ? 1 : 0);
        add(driver,"wins",row.wins);
        add(driver,"podiums",row.podiums);
        add(driver,"poles",row.poles);
        add(driver,"fastest",row.fastest);
        add(driver,"retirements",row.retirements);
        add(driver,"points",row.points);
        champion=false;
    }
}

void advanceMarket(Json& data) {
    auto& m=data["market"];
    auto& drivers=m["drivers"];
    auto& seats=m["seats"];
    const auto& world=optional(data,"campaign");
    bankStandings(data);
    m["news"]=Json::array();
    add(m,"year",1);
    m["locked"]=false;
    m["leader"]=-1;
    std::set<int> priority;
    std::vector<std::pair<int,double>> dissatisfied;
    if (const auto* setup=season(data).find("politics")) {
        if (setup->contains("satisfaction")) for (int i=0;i<2;++i) {
            const double value=item((*setup)["satisfaction"],i).as_number();
            const int uid=integer(item(seats,i),"driver");
            if (value<=.35 && !flag(item(drivers,uid),"retired")) dissatisfied.emplace_back(uid,value);
        }
    }
    for (int i=0;i<6;++i) {
        auto& deal=item(seats,i);
        const auto& driver=item(drivers,integer(deal,"driver"));
        if (flag(driver,"retired")) deal=nullptr;
        else if (integer(deal,"years")>1) add(deal,"years",-1);
        else {
            if (i<2) news(m,str(driver,"name")+" is out of contract.");
            deal=nullptr;
        }
    }
    RandomStream rng((m["seed"].as_unsigned()<<16)+m["year"].as_unsigned()+32768);
    for (auto& driver:drivers.as_array()) if (!flag(driver,"retired")) reviewDriver(driver,rng,!world.is_null());
    for (const auto& [uid,value]:dissatisfied) {
        auto& driver=item(drivers,uid);
        const bool severe=value<=.18;
        const auto premium=severe ? 10 : 6;
        add(driver,"ask",premium);
        news(m,str(driver,"name")+" wants £"+std::to_string(premium)+"k more to renew after disputes over team orders.");
        if (severe && existingSeat(m,uid)<0) priority.insert(uid);
    }
    std::vector<int> bench,leaving;
    int active=0;
    for (const auto& driver:drivers.as_array()) {
        if (flag(driver,"retired")) continue;
        ++active;
        const int uid=integer(driver,"id");
        if (existingSeat(m,uid)>=0) continue;
        if (integer(driver,"age")>=40) leaving.push_back(uid);
        else if (!present(driver,"last_seat")) bench.push_back(uid);
    }
    std::ranges::stable_sort(bench,[&](int a,int b) { return integer(item(drivers,a),"age")>integer(item(drivers,b),"age"); });
    for (int uid:bench) {
        if (leaving.size()>=2) break;
        leaving.push_back(uid);
    }
    for (int uid:leaving) {
        auto& old=item(drivers,uid);
        old["retired"]=true;
        --active;
        const auto starts=integer(old,"starts");
        if (starts) news(m,str(old,"name")+(integer(old,"age")>=40 ? " retires" : " leaves GP1")+
                        " after "+std::to_string(starts)+" starts.");
    }
    const int target=world.is_null() ? 12 : 11+optional(world,"safety").value("reinforcements",0);
    for (;active<target;++active) recruit(m,rng,true,false,world);
    fillRivals(m,rng,priority);
}

} // namespace df::career::detail
