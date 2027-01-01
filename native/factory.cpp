#include "factory_internal.hpp"

namespace df::factory {
namespace detail {
namespace {

constexpr std::array capacity{14,26,50,105,210};
constexpr std::array opens{1967,1967,1967,1978,1990};
constexpr std::array facilityPrice{32,24,18,19,32,28,18};
constexpr std::array salaries{1,2,3}, signing{3,6,10};
constexpr std::array<std::string_view,3> grades{"Junior","Engineer","Senior"};
constexpr std::array<std::string_view,3> developmentMethods{"standard","fast","twin"};
constexpr std::array<std::string_view,4> stageNames{"Wingless","High rear wing","Front winglets","Low wings"};

std::span<const int> groups(std::string_view part) {
    static constexpr int aero[]={0}, chassis[]={1,3}, engine[]={2}, reliability[]={4}, shell[]={1,4};
    static constexpr int groupIds[]={0,1,2,3,4};
    if (part=="aero" || part=="aero-rig") return aero;
    if (part=="chassis") return chassis;
    if (part=="engine") return engine;
    if (part=="reliability") return reliability;
    if (part==tubJob) return shell;
    if (const auto i=indexOf(studies,part);i>=0) return {groupIds+i,1};
    constexpr std::array centers{2,3,4,0};
    const auto i=indexOf(production,part);
    require(i>=0,"Unknown engineering project.");
    return {groupIds+centers[static_cast<std::size_t>(i)],1};
}

int countCrew(const Json& team) {
    const auto staff=toFixed<int,3>(team["staff"]);
    return staff[0]+staff[1]+staff[2];
}

int countStaff(const Json& data) {
    int count=0;
    for (const auto& team:array(data["factory"],"teams")) count+=countCrew(team);
    return count;
}

int slots(const Json& data) {return std::min(4,level(data,0)+1);}

int annual(const Json& data) {
    int wages=0;
    for (const auto& team:array(data["factory"],"teams"))
        for (int i=0;i<3;++i) wages+=item(team["staff"],i).get<int>()*salaries[static_cast<std::size_t>(i)];
    for (const auto& value:array(data["factory"],"levels")) wages+=value.get<int>();
    return wages;
}

int overhead(const Json& data) {return std::max(0,annual(data)-15);}

const Json* active(const Json& data,int group) {
    for (const auto& job:array(data["factory"],"jobs"))
        if (std::ranges::find(groups(job["part"].as_string()),group)!=groups(job["part"].as_string()).end()) return &job;
    return nullptr;
}

void fatigue(Json& team,bool busy) {
    const auto current=integer(team,"fatigue"), morale=integer(team,"morale");
    if (busy) {
        const auto next=std::min(100,current+std::max(5,16-2*countCrew(team)));
        team["fatigue"]=next;
        team["morale"]=std::max(0,morale-(next>55?4:1));
    } else {
        team["fatigue"]=std::max(0,current-16);
        if (morale<90) team["morale"]=std::min(morale+2,90);
    }
}

int speed(const Json& data,std::string_view part) {
    if (part==tubJob) return (output(data,1)+output(data,4))/2;
    if (part=="chassis") return (7*output(data,1)+3*output(data,3))/10;
    return output(data,groups(part).front());
}

Json developmentQuote(const Json& leaders,const Json& base,int seasonYear,std::string_view part,std::string_view method,
                      bool winter) {
    const auto i=indexOf(designs,part);
    require(i>=0 && indexOf(developmentMethods,method)>=0,"Unknown development order.");
    const auto level=integer(base,part);
    const auto steps=method=="twin"?2:1;
    auto cost=std::array{48,44,36}.at(static_cast<std::size_t>(i))+6*level;
    int conversion=0,difference=0;
    if (i==2) for (int rank=level;rank<std::min(8,level+steps);++rank) {
        const auto before=brakeMaterialFor(seasonYear,rank), after=brakeMaterialFor(seasonYear,rank+1);
        if (before!=after) conversion+=after==BrakeMaterial::carbon?32:12;
    }
    if (method=="fast") difference=5+roundEven((100-planning(leaders))*.30);
    else if (method=="twin") {
        const auto efficiency=.75*designSkill(leaders,i)+.25*item(leaders["director"]["ratings"],1).get<int>();
        difference=-roundEven((cost+6)*(.08+efficiency*.0038));
        cost+=cost+6;
    }
    return Json::object({{"part",part},{"method",method},{"levels",steps},{"rounds",winter?0:method=="fast"?1:2},
                         {"cost",cost+conversion+difference},{"difference",difference},{"conversion",conversion}});
}

void finishUpgrade(Json& data,const Json& quote) {
    const auto part=quote["part"].as_string();
    const auto increments=integer(quote,"levels");
    add(item(data["designs"],0),part,increments);
    completeOffice(office(data));
    note(data,roundLabel(data)+"   "+part+" +"+std::to_string(increments)+" fitted to both cars");
}

int wingTarget(const Json& data) {return lowWing(data)?3:std::min(2,wingStage(data)+1);}

void deliverWings(Json& data,std::string_view part) {
    const auto stage=wingTarget(data);
    auto& wings=data["aero"]["wings"];
    const auto old=readWing(item(wings,0));
    const auto refine=stage==old.stage;
    const auto rig=part=="aero-rig";
    RandomStream rng(season(data)["seed"].as_unsigned() ^ (static_cast<unsigned>(stage)<<16) ^
                     (static_cast<unsigned>(old.quality)<<8) ^ static_cast<unsigned>(rounds(data)));
    auto quality=refine ? std::min(125,old.quality+integer(rng,rig?11:4,rig?18:11))
                        : integer(rng,rig?101:78,rig?116:107);
    if (!refine && old.stage) quality=std::max(quality,old.quality-3);
    const auto bonus=std::min(125-quality,std::clamp(floorDivide(designSkill(office(data),3)-30,10),0,6));
    quality+=bonus;
    completeOffice(office(data));
    const auto tunnelBonus=std::min(level(data,4),125-quality);
    quality+=tunnelBonus;
    for (int i=0;i<2;++i) {
        auto wing=refine?readWing(item(wings,i)):Wings{stage,stage==1?0:2,2,quality};
        wing.quality=quality;
        item(wings,i)=wingJson(wing);
    }
    issueWings(data);
    auto message=std::string(stageNames.at(static_cast<std::size_t>(stage)))+
        "   Delivered to both cars   Staff +"+std::to_string(bonus)+" quality";
    if (tunnelBonus) message+="   Wind tunnel +"+std::to_string(tunnelBonus)+" quality";
    note(data,message+"   Test before racing");
}

void advanceJobs(Json& data) {
    auto& jobs=data["factory"]["jobs"];
    Json wait=Json::array(), complete=Json::array();
    for (const auto& job:jobs.as_array()) {
        const auto done=integer(job,"done")+speed(data,job["part"].as_string());
        if (done>=integer(job,"work")) complete.push_back(job);
        else {
            auto progress=job;
            progress["done"]=done;
            wait.push_back(std::move(progress));
        }
    }
    for (int i=0;i<5;++i) fatigue(crew(data,i),active(data,i)!=nullptr);
    jobs=std::move(wait);
    for (const auto& job:complete.as_array()) {
        const auto& part=job["part"].as_string();
        if (part=="aero" || part=="aero-rig") deliverWings(data,part);
        else if (part==tubJob) deliverTub(data);
        else if (const auto family=indexOf(production,part);family>=0) deliverProduction(data,family);
        else if (const auto department=indexOf(studies,part);department>=0) deliverResearch(data,department);
        else finishUpgrade(data,job["quote"]);
        completeJob(data,part);
    }
    synchronizeJobs(data);
}

void validateWorkforce(const Json& data) {
    const auto& factory=data["factory"];
    fields(factory,{"levels","teams","jobs"},"Invalid factory records.");
    const auto levels=toFixed<int,7>(factory["levels"]);
    for (const auto current:levels) {
        bounds(current,0,4,"Invalid facility level.");
        require(opens[static_cast<std::size_t>(current)]<=year(data),"Facility unavailable in this era.");
    }
    const auto limit=capacity[static_cast<std::size_t>(levels[0])];
    size(factory["teams"],5,"Expected five engineering departments.");
    for (const auto& team:array(factory,"teams")) {
        fields(team,{"staff","morale","knowledge","fatigue"},"Invalid factory department.");
        for (const auto n:toFixed<int,3>(team["staff"])) bounds(n,0,limit,"Invalid department headcount.");
        require(countCrew(team)>0,"Every department needs a staff member.");
        for (auto key:{"morale","fatigue","knowledge"}) bounds(integer(team,key),0,100,"Invalid department condition.");
    }
    require(countStaff(data)<=limit,"Design office capacity exceeded.");
    const auto& jobs=array(factory,"jobs");
    require(jobs.size()<=static_cast<std::size_t>(slots(data)) && (!preseason(data) || jobs.empty()),
            "Invalid factory workload.");
    std::array<bool,5> occupied{};
    for (const auto& job:jobs) {
        fields(job,{"part","work","done","quote","office"},"Invalid factory job.");
        const auto& part=job["part"].as_string();
        const auto work=integer(job,"work"),done=integer(job,"done");
        bounds(work,1,300,"Invalid factory job duration.");
        bounds(done,0,work-1,"Invalid factory job progress.");
        require(!done || rounds(data)>0,"This job cannot have previous rounds of progress.");
        for (const auto group:groups(part)) {
            auto& busy=occupied.at(static_cast<std::size_t>(group));
            require(!busy,"Two orders cannot occupy the same factory department.");
            busy=true;
        }
        if (indexOf(designs,part)>=0) {
            const auto& signedOffice=job["office"];
            for (const auto role:{"director","designer"}) {
                const auto& signedPerson=signedOffice[role];
                const auto& current=office(data)[role];
                require(signedPerson["name"]==current["name"] && signedPerson["ratings"]==current["ratings"] &&
                    in(integer(signedPerson,"experience"),0,integer(current,"experience")) &&
                    in(integer(signedPerson,"projects"),0,integer(current,"projects")),
                    "Development order does not match its technical leaders.");
            }
            bounds(integer(signedOffice,"cohesion"),0,100,"Invalid order cohesion.");
            const auto& quote=job["quote"];
            require(quote==developmentQuote(signedOffice,design(data),year(data),part,quote["method"].as_string(),false) &&
                    work==units*integer(quote,"rounds") && integer(design(data),part)+integer(quote,"levels")<=8,
                    "Invalid signed development quote.");
        } else {
            require(job["quote"].is_null() && job["office"].is_null(),"Unexpected technical quote on this job.");
            if (part=="aero" || part=="aero-rig") require(year(data)>=1968 && work==2*units,"Invalid aero order.");
        }
        require(rounds(data)+duration(data,part,work-done)<totalRounds,"Order misses the last Grand Prix.");
    }
}

std::pair<Json,Plan> workforceChange(const Json& data,Workforce kind,int index,int grade,int target) {
    const auto upgrade=kind==Workforce::upgrade;
    require(upgrade || kind==Workforce::hire || kind==Workforce::dismiss || kind==Workforce::move,
            "Unknown factory action.");
    bounds(index,0,upgrade?6:4,"Choose a factory department or facility.");
    bounds(grade,0,2,"Choose a staff grade.");
    bounds(target,0,4,"Choose a target department.");
    auto draft=data["factory"];
    Plan plan;
    if (upgrade) {
        const auto current=level(data,index);
        plan.title="Upgrade "+std::string(facilities.at(static_cast<std::size_t>(index)));
        if (current==4) plan.issue="Already at maximum level.";
        else if (const auto first=opens[static_cast<std::size_t>(current+1)];year(data)<first)
            plan.issue="This level opens in "+std::to_string(first)+".";
        else {
            plan.cost=facilityPrice.at(static_cast<std::size_t>(index))+12*current;
            item(draft["levels"],index)=current+1;
            plan.detail="Level "+std::to_string(current)+" to "+std::to_string(current+1);
        }
    } else {
        auto& source=item(draft["teams"],index);
        auto& count=item(source["staff"],grade);
        const auto name=grades.at(static_cast<std::size_t>(grade));
        plan.title=std::string(kind==Workforce::hire?"Hire ":kind==Workforce::dismiss?"Dismiss ":"Transfer ")+std::string(name);
        plan.detail=std::string(departments.at(static_cast<std::size_t>(index)));
        if (kind==Workforce::hire) {
            if (countStaff(data)>=capacity.at(static_cast<std::size_t>(level(data,0))))
                plan.issue="Upgrade the design office to hire more staff.";
            else {
                plan.cost=signing.at(static_cast<std::size_t>(grade));
                count=count.get<int>()+1;
            }
        } else if (count.get<int>()==0) plan.issue="No engineer of this grade is assigned here.";
        else if (countCrew(source)==1) plan.issue="Each department needs at least one engineer.";
        else if (kind==Workforce::move && target==index) plan.issue="Choose another department.";
        else {
            count=count.get<int>()-1;
            source["morale"]=std::max(0,integer(source,"morale")-(kind==Workforce::move?3:8));
            if (kind==Workforce::move) {
                auto& assigned=item(item(draft["teams"],target)["staff"],grade);
                assigned=assigned.get<int>()+1;
                plan.detail+=" to "+std::string(departments.at(static_cast<std::size_t>(target)));
            }
        }
    }
    const auto trial=Json::object({{"factory",draft}});
    plan.annual=annual(trial);
    if (!open(data)) plan.issue="Complete the weekend or open the next winter to change the factory.";
    else if (!preseason(data) && kind!=Workforce::move) plan.issue="Hiring, dismissals and upgrades reopen in winter.";
    else if (plan.issue.empty() && plan.cost+overhead(trial)-overhead(data)>available(data))
        plan.issue="Insufficient funds after contract and factory reserves.";
    else if (plan.issue.empty() && overhead(trial)>overhead(data) && (year(data)<career::lastHistoricalYear || data.contains("campaign"))) {
        int locked=0;
        for (int i=0;i<2;++i) {
            const auto& deal=item(data["market"]["seats"],i);
            locked+=!deal.is_null() && integer(deal,"years")>1 ? integer(deal,"salary")+integer(deal,"bonus") : 45;
        }
        if (locked+overhead(trial)>270) plan.issue="Annual cost exceeds next season's guaranteed budget.";
    }
    for (const auto& job:array(data["factory"],"jobs")) {
        const auto& part=job["part"].as_string();
        const auto work=integer(job,"work")-integer(job,"done");
        const auto due=rounds(data)+1+duration(data,part,work);
        const auto next=rounds(data)+1+duration(trial,part,work);
        if (next!=due) {
            if (!plan.forecast.empty()) plan.forecast+="   /   ";
            plan.forecast+=part+" "+period(due)+" > "+period(next);
        }
        if (plan.issue.empty() && next>totalRounds) plan.issue="Transfer would push an order beyond the last race.";
    }
    return {std::move(draft),std::move(plan)};
}

} // namespace

int planning(const Json& leaders) {
    const auto ratings=toFixed<int,4>(leaders["director"]["ratings"]);
    return roundEven(.48*ratings[0]+.25*ratings[1]+.15*integer(leaders["director"],"experience")+
                     .12*integer(leaders,"cohesion"));
}

int designSkill(const Json& leaders,int group) {
    return roundEven(.55*item(leaders["designer"]["ratings"],group).get<int>()+
                     .18*item(leaders["director"]["ratings"],2).get<int>()+
                     .12*integer(leaders["designer"],"experience")+.15*integer(leaders,"cohesion"));
}

void completeOffice(Json& leaders) {
    const auto command=item(leaders["director"]["ratings"],3).get<int>();
    leaders["cohesion"]=std::min(100,integer(leaders,"cohesion")+2+command/20);
    for (const auto role:{"director","designer"}) {
        auto& person=leaders[role];
        person["experience"]=std::min(100,integer(person,"experience")+1);
        add(person,"projects",1);
    }
}

int output(const Json& data,int group) {
    const auto& team=crew(data,group);
    const auto staff=toFixed<int,3>(team["staff"]);
    const auto equipment=std::array{25*level(data,4),15*level(data,1)+30*level(data,2),
        15*level(data,1)+25*level(data,5),30*level(data,6),30*level(data,3)};
    return std::clamp(40*staff[0]+65*staff[1]+110*staff[2]+floorDivide(integer(team,"morale")-75,4)
        -integer(team,"fatigue")/4+integer(team,"knowledge")/2+
        equipment.at(static_cast<std::size_t>(group))+5*level(data,0),25,300);
}

void learn(Json& data,int group,int gain) {
    auto& team=crew(data,group);
    team["knowledge"]=std::min(100,integer(team,"knowledge")+gain);
}

void completeJob(Json& data,std::string_view part) {
    for (const auto group:groups(part)) {
        auto& team=crew(data,group);
        learn(data,group,5);
        team["morale"]=std::min(100,integer(team,"morale")+4);
    }
}

const Json* jobFor(const Json& data,std::string_view part) {
    const auto& jobs=array(data["factory"],"jobs");
    const auto found=std::ranges::find_if(jobs,[&](const Json& job) {return job["part"].as_string()==part;});
    return found==jobs.end()?nullptr:&*found;
}

Json* jobFor(Json& data,std::string_view part) {
    auto& jobs=data["factory"]["jobs"].as_array();
    const auto found=std::ranges::find_if(jobs,[&](const Json& job) {return job["part"].as_string()==part;});
    return found==jobs.end()?nullptr:&*found;
}

int duration(const Json& data,std::string_view part,int work) {
    auto trial=Json::object({{"factory",data["factory"]}});
    int laps=0;
    while (work>0) {
        work-=speed(trial,part);
        for (const auto group:groups(part)) fatigue(crew(trial,group),true);
        ++laps;
    }
    return laps;
}

std::string projectIssue(const Json& data,std::string_view part,int work) {
    for (const auto group:groups(part)) if (active(data,group)) return "The workshop is occupied in this department.";
    if (count(data["factory"]["jobs"])>=slots(data)) return "The workshop is occupied. Expand the design office in winter.";
    if (rounds(data)+(preseason(data)?0:duration(data,part,work))>=totalRounds)
        return "No time left to build and race a new part.";
    return {};
}

void schedule(Json& data,std::string_view part,int work,Json quote,Json leaders) {
    const auto issue=projectIssue(data,part,work);
    require(issue.empty(),issue);
    data["factory"]["jobs"].push_back(Json::object({{"part",part},{"work",work},{"done",0},
                                                   {"quote",std::move(quote)},{"office",std::move(leaders)}}));
    synchronizeJobs(data);
}

void synchronizeJobs(Json& data) {
    const Json* first=nullptr;
    int due=totalRounds+1;
    for (const auto& job:array(data["factory"],"jobs")) {
        const auto days=rounds(data)+duration(data,job["part"].as_string(),integer(job,"work")-integer(job,"done"));
        if (days<due) {
            due=days;
            first=&job;
        }
    }
    data["pending"]=first?Json::array({(*first)["part"],due}):Json();
    data["build_quote"]=first?(*first)["quote"]:Json();
}

int wingStage(const Json& data) {return integer(item(data["aero"]["wings"],0),"stage");}
Wings readWing(const Json& value) {
    if (value.is_null()) return {};
    Wings wing{integer(value,"stage"),integer(value,"front"),integer(value,"rear"),integer(value,"quality")};
    wing.validate();
    return wing;
}
Json wingJson(const Wings& wing) {
    wing.validate();
    return Json::object({{"stage",wing.stage},{"front",wing.front},{"rear",wing.rear},{"quality",wing.quality}});
}
bool hasWing(const Wings& wing) {return wing.front!=0 || wing.rear!=0;}

} // namespace detail

using namespace detail;

void initialize(Json& data) {
    if (!data.contains("market")) return;
    if (!present(season(data),"technical")) season(data)["technical"]=career::detail::technicalOffices(
        data["seed"].get<std::uint32_t>());
    if (!data.contains("factory")) {
        const auto team=Json::object({{"staff",Json::array({1,1,0})},{"morale",75},{"fatigue",0},{"knowledge",0}});
        data["factory"]=Json::object({{"teams",Json::array(Json::Array(5,team))},{"levels",Json::array(Json::Array(7,0))},
                                      {"jobs",Json::array()}});
        const auto pending=optional(data,"pending");
        if (!pending.is_null()) {
            size(pending,2,"Invalid inherited factory delivery.");
            const auto part=item(pending,0).as_string();
            const auto due=item(pending,1).get<int>();
            require(!preseason(data) && in(due,rounds(data)+1,std::min(totalRounds-1,rounds(data)+2)),
                    "Invalid inherited factory delivery.");
            const auto upgrade=indexOf(designs,part)>=0;
            require(upgrade || (year(data)>=1968 && (part=="aero" || part=="aero-rig")),"Unknown inherited factory delivery.");
            const auto method=optional(data,"build_quote").value("method","standard");
            const auto quote=upgrade?developmentQuote(office(data),design(data),year(data),part,method,false):Json();
            const auto work=units*(upgrade?integer(quote,"rounds"):2);
            const auto done=work-(due-rounds(data))*units;
            require(done>=0,"Inherited factory delivery predates its order.");
            data["factory"]["jobs"].push_back(Json::object({{"part",part},{"work",work},{"done",done},{"quote",quote},
                {"office",upgrade?office(data):Json()}}));
        }
        synchronizeJobs(data);
    }
    if (!data.contains("research")) data["research"]=newResearch();
    if (!data.contains("parts")) data["parts"]=newParts(wingStage(data)!=0);
    if (!data.contains("materials")) data["materials"]=newMaterials();
    if (!data.contains("tunnel")) data["tunnel"]=Json::array();
    if (!season(data).contains("engine_stock")) resetEngines(data);
}

void validate(const Json& data) {
    if (!data.contains("market")) return;
    validateWorkforce(data);
    auto expected=Json::object({{"market",data["market"]},{"season",Json::object({{"records",season(data)["records"]}})},
                                {"factory",data["factory"]}});
    synchronizeJobs(expected);
    require(optional(data,"pending")==expected["pending"] && optional(data,"build_quote")==expected["build_quote"],
            "Factory delivery summary differs from its jobs.");
    validateParts(data);
    validateMaterials(data);
    validateResearch(data);
    validateTunnel(data);
    validateEngines(data);
    validateBriefs(data);
    validateInnovation(data);
    validateGarage(season(data),era(data));
}

void winter(Json& data) {
    for (auto& team:data["factory"]["teams"].as_array()) {
        team["fatigue"]=0;
        team["morale"]=std::min(100,integer(team,"morale")+12);
    }
    data["research"]=newResearch();
    data["parts"]=newParts(wingStage(data)!=0);
    data["materials"]=newMaterials();
    resetEngines(data);
    motorWinter(data);
    if (data.contains("campaign")) deliverBriefs(data);
    synchronizeJobs(data);
}

void classify(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    if (!data.contains("market") || session.kind!=career::SessionKind::Championship) return;
    const auto& grid=optional(session.setup,"factory");
    const auto& hardware=result.hardware;
    if (!hardware.is_null()) {
        require(hardware.is_object(),"Invalid weekend hardware report.");
        const auto& race=optional(hardware,"race");
        size(race,career::gridSize,"Expected a hardware report for each classified car.");
        finishParts(data,grid,hardware);
        finishMaterials(data,grid,hardware);
    }
    finishEngines(data,session,hardware);
    motorRound(data,session,result);
    finishResearch(data,session,result);
    classifyBrief(data,session,result,hardware);
    classifyInnovation(data,session,result);
    advanceJobs(data);
}

int rate(const career::Career& book,int department) {
    bounds(department,0,4,"Choose a department.");
    return output(book.document(),department);
}

int readyRound(const career::Career& book,std::string_view part) {
    const auto& data=book.document();
    const auto* job=jobFor(data,part);
    return job?rounds(data)+1+duration(data,part,integer(*job,"work")-integer(*job,"done")):0;
}

Plan workforcePlan(const career::Career& book,Workforce kind,int index,int grade,int target) {
    return workforceChange(book.document(),kind,index,grade,target).second;
}

void manage(career::Career& book,Workforce kind,int index,int grade,int target) {
    book.mutate([&](Json& data) {
        auto [factory,plan]=workforceChange(data,kind,index,grade,target);
        require(plan.issue.empty(),plan.issue);
        charge(data,plan.cost);
        data["factory"]=std::move(factory);
        synchronizeJobs(data);
        note(data,plan.title+"   "+plan.detail+(plan.cost?bill(plan.cost):""));
        if (!plan.forecast.empty()) note(data,"Revised delivery   "+plan.forecast);
    });
}

Plan developmentPlan(const career::Career& book,std::string_view part,std::string_view method) {
    const auto& data=book.document();
    const auto quote=developmentQuote(office(data),design(data),year(data),part,method,preseason(data));
    const auto work=units*integer(quote,"rounds");
    Plan plan;
    plan.title=std::string(part)+"   "+std::string(method);
    plan.cost=integer(quote,"cost");
    plan.annual=annual(data);
    plan.forecast=preseason(data)?"Winter fit":"Ready "+period(rounds(data)+1+duration(data,part,work));
    plan.issue=open(data)?projectIssue(data,part,work):"Complete the weekend or open the next winter.";
    if (!plan.issue.empty()) return plan;
    if (method=="fast" && preseason(data)) plan.issue="Winter builds already fit before the first race.";
    else if (method=="fast" && duration(data,part,2*units)==1) plan.issue="Standard delivery is just as quick with this workforce.";
    else if (integer(design(data),part)+integer(quote,"levels")>8) plan.issue="This order exceeds the design limit.";
    else if (plan.cost>available(data)) plan.issue="Insufficient funds after reserves.";
    return plan;
}

void develop(career::Career& book,std::string_view part,std::string_view method) {
    const auto plan=developmentPlan(book,part,method);
    require(plan.issue.empty(),plan.issue);
    book.mutate([&](Json& data) {
        const auto quote=developmentQuote(office(data),design(data),year(data),part,method,preseason(data));
        charge(data,plan.cost);
        note(data,plan.title+"   "+plan.forecast+bill(plan.cost));
        if (preseason(data)) {
            finishUpgrade(data,quote);
            completeJob(data,part);
        } else schedule(data,part,units*integer(quote,"rounds"),quote,office(data));
    });
}

void commissionWings(career::Career& book,bool rig) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        require(year(data)>=1968,"Wing research opens in the winter of 1968.");
        const auto issue=projectIssue(data,"aero",2*units);
        require(issue.empty(),issue);
        require(year(data)!=1969 || preseason(data) || rounds(data)>=2,"Wait for the new wing height rule in round three.");
        const auto target=wingTarget(data),stage=wingStage(data);
        require(target!=stage || integer(item(data["aero"]["wings"],0),"quality")<125,"The current design is fully refined.");
        const auto cost=(target==stage?32:std::array{0,42,34,56}.at(static_cast<std::size_t>(target)))+(rig?24:0);
        const auto part=rig?"aero-rig":"aero";
        charge(data,cost);
        note(data,std::string(stageNames.at(static_cast<std::size_t>(target)))+"   "+(rig?"Rig":"Workshop")+bill(cost));
        if (preseason(data)) {
            deliverWings(data,part);
            completeJob(data,part);
        } else schedule(data,part,2*units);
    });
}

void trimWings(career::Career& book,std::size_t seat,int front,int rear) {
    book.mutate([&](Json& data) {
        requireOpen(data);
        require(seat<2 && wingStage(data)!=0,"Choose a works car with released wings.");
        auto& row=data["aero"]["wings"].at(seat);
        auto wing=readWing(row);
        wing.front=front;
        wing.rear=rear;
        row=wingJson(wing);
    });
}

} // namespace df::factory
