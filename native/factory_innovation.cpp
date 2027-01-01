#include "factory_internal.hpp"
#include "office_internal.hpp"

namespace df::factory {
namespace detail {
namespace {

constexpr std::array<std::string_view,3> targets{"Power","Corners","Endurance"};
constexpr std::array charges{9,17,28};
constexpr std::array transfers{4,29,9,12,17,24};
constexpr std::array leads{26,66,44,57,76,96};
constexpr std::array risks{0,0,0,14,41,67};
constexpr std::string_view invalid="Invalid engineering research register.";

Json& innovation(Json& data) {return data["campaign"]["innovation"];}
const Json& innovation(const Json& data) {return optional(optional(data,"campaign"),"innovation");}
Json& lab(Json& data,int team) {return item(innovation(data)["labs"],team);}
const Json& lab(const Json& data,int team) {return item(innovation(data)["labs"],team);}
int date(const Json& data) {return (year(data)-career::firstYear)*totalRounds+rounds(data);}
Json& company(Json& data,int team) {return item(data["campaign"]["treasury"]["companies"],team-1);}

bool disabled(const Json& data,std::string_view name) {
    const auto& list=data["campaign"]["federation"]["disabled"];
    return career::detail::has(list,name);
}

const Json& idea(const Json& data,std::string_view name) {
    for (const auto& row:array(innovation(data),"concepts")) if (row["name"].as_string()==name) return row;
    throw std::invalid_argument("Unknown research concept.");
}

const Json& patent(const Json& data,int index) {return item(innovation(data)["patents"],index);}

int leader(const Json& data,int team) {return integer(lab(data,team),"fitted");}

std::array<int,3> faculty(const Json& data,int team) {
    const auto& leaders=item(season(data)["technical"],team);
    const auto& designer=leaders["designer"];
    int total=0;
    for (const auto& rating:array(designer,"ratings")) total+=rating.get<int>();
    const auto intellect=(total+2*planning(leaders))/6;
    RandomStream rng(std::to_string(seed(data))+"/"+designer["name"].as_string()+"/creative");
    const auto creativity=20+integer(rng,0,74);
    const auto experience=std::min(100,integer(designer,"experience")+integer(designer,"projects")/3);
    return {intellect,creativity,experience};
}

void news(Json& data,std::string message) {
    auto entry=std::to_string(year(data))+" "+period(rounds(data))+"   "+message;
    innovation(data)["bulletins"].push_back(entry);
    note(data,std::move(entry));
}

bool known(const Json& data,const Json& roster,std::string_view name) {
    for (const auto& record:roster.as_array()) if (patent(data,record.get<int>())["part"].as_string()==name) return true;
    return false;
}

bool isFirst(const Json& data,std::string_view name) {
    return std::ranges::none_of(array(innovation(data),"patents"),[&](const Json& row) {return row["part"].as_string()==name;});
}

void suggest(Json& data,int team) {
    auto& desk=lab(data,team);
    const auto [intelligence,creativity,experience]=faculty(data,team);
    const auto target=integer(desk,"target"),funding=integer(desk,"funding");
    const auto& name=desk["constructor"].as_string();
    RandomStream rng(edition(data)+"/"+name+"/"+std::to_string(target)+"/"+std::to_string(funding));
    const auto& active=optional(desk["job"],"part");
    std::vector<std::pair<double,std::string>> proposals;
    for (const auto& drawing:array(innovation(data),"concepts")) {
        const auto& current=drawing["name"].as_string();
        if (disabled(data,current) || known(data,desk["roster"],current) ||
            career::detail::has(desk["discarded"],current) || active==drawing["name"]) continue;
        const auto novel=isFirst(data,current);
        auto score=rng.uniform(0,50);
        score+=32*(indexOf(targets,drawing["target"].as_string())==target);
        score+=(creativity*.25+funding*6)*int(novel);
        score+=.35*experience*int(!novel);
        score+=intelligence*(integer(drawing,"hp")-integer(drawing,"kg")+integer(drawing,"grip")-integer(drawing,"wear"))/85.;
        proposals.emplace_back(score,current);
    }
    std::ranges::sort(proposals,std::greater<>());
    const auto n=1+int(creativity+experience+intelligence+funding*25>=140)+int(funding==2 && creativity>=49);
    auto suggestions=Json::array();
    for (int i=0;i<n && i<static_cast<int>(proposals.size());++i)
        suggestions.push_back(proposals.at(static_cast<std::size_t>(i)).second);
    desk["drafts"]=std::move(suggestions);
}

std::vector<int> proven(const Json& data,int team) {
    std::vector<int> choices;
    const auto& roster=lab(data,team)["roster"].as_array();
    for (auto it=roster.rbegin();it!=roster.rend();++it) {
        const auto index=it->get<int>();
        const auto& drawing=patent(data,index);
        if (integer(drawing,"starts")>0 && !disabled(data,drawing["part"].as_string())) choices.push_back(index);
    }
    return choices;
}

Json quote(const Json& data,int team,std::string_view name,std::optional<int> route,int donor) {
    const auto& spec=idea(data,name);
    const auto charge=charges.at(static_cast<std::size_t>(integer(lab(data,team),"funding")));
    const auto cost=route?transfers.at(static_cast<std::size_t>(*route))+charge/2:charge;
    const auto target=std::min(405,206+std::abs(integer(spec,"hp"))+std::abs(integer(spec,"grip"))+
                              std::abs(integer(spec,"wear"))+3*std::abs(integer(spec,"kg")));
    auto advantage=route?leads.at(static_cast<std::size_t>(*route)):0;
    const auto customer=integer(data["campaign"]["motors"],"customer");
    if (route==2 && (customer==donor || (donor==0 && team==customer))) advantage+=14;
    const auto& designer=item(season(data)["technical"],team)["designer"];
    return Json::object({{"part",name},{"author",designer["name"]},{"source",route?knowledgeRoutes.at(static_cast<std::size_t>(*route)):"Original"},
        {"supplier",donor<0?Json(""):item(data["teams"],donor)},{"cost",cost},{"target",target},{"started",date(data)},
        {"progress",static_cast<int>(target*.009*advantage)},{"lead",advantage}});
}

void transfer(Json& data,int team,int donor,std::string_view name,int route) {
    const auto index=static_cast<std::size_t>(route);
    const auto buyer=item(data["teams"],team).as_string(),seller=item(data["teams"],donor).as_string();
    const auto n=rounds(data);
    RandomStream rng("plans/"+edition(data)+"/"+std::to_string(n)+"/"+std::string(name)+"/"+
                     std::to_string(route)+"/"+std::to_string(team));
    const auto exposed=integer(rng,0,99)<risks.at(index);
    innovation(data)["operations"].push_back(Json::object({{"year",year(data)},{"round",n},{"buyer",buyer},
        {"seller",seller},{"part",name},{"route",route},{"exposed",exposed}}));
    if (!team || exposed || route<3) news(data,buyer+" studies "+seller+"'s "+std::string(name)+".");
    if (exposed) {
        const auto proof=std::min(100,std::array{0,0,0,42,60,78}.at(index)+integer(rng,0,29));
        const auto reason=route==3?"An informant supplied a confidential notebook.":
            route==4?"The inspector's accounts show an undeclared payment.":
                     "The recovered drawings carry another constructor's stamp.";
        data["campaign"]["tribunal"]["cases"].push_back(Json::object({{"year",year(data)},{"round",std::max(1,n)},
            {"plaintiff","UBV inspectors"},{"team",team},{"grounds","Copied drawings"},{"evidence",proof},{"note",reason},
            {"stage",int(n>0)},{"ruling",""},{"initial",""},{"appeal",""},{"amount",0},{"device",name}}));
        note(data,"UBV inquiry   "+buyer+"   /   "+reason);
    }
}

void start(Json& data,int team,std::string_view name,std::optional<int> route,int donor) {
    auto& desk=lab(data,team);
    require(!present(desk,"job") && !disabled(data,name),"The bench is occupied or the device is prohibited.");
    if (route) {
        bounds(*route,0,5,"Choose a research knowledge route.");
        bounds(donor,0,2,"Choose a donor team.");
        require(donor!=team,"Choose another constructor.");
        const auto published=proven(data,donor);
        require(std::ranges::any_of(published,[&](int i) {return patent(data,i)["part"].as_string()==name;}),
                "Wait for the rival to race that invention.");
        require(!known(data,desk["roster"],name),"This design is already on file.");
        if (*route==1) {
            require(team==0 && rounds(data)==0 && innovation(data).value("hire_year",0)!=year(data),
                    "Recruit a rival chief once before the first Grand Prix.");
            for (auto part:designs) require(!jobFor(data,part),"A signed factory upgrade requires the current technical team.");
        }
    } else {
        require(donor==-1 && career::detail::has(desk["drafts"],name),"Request a current proposal.");
    }
    auto project=quote(data,team,name,route,donor);
    const auto cost=integer(project,"cost");
    if (team==0) {
        df::office::detail::draw(data,cost,std::string(name)+"   "+project["source"].as_string());
        add(innovation(data),"costs",cost);
    } else add(company(data,team),"capital",-cost);
    if (route==1) {
        auto& seats=season(data)["technical"];
        auto& a=item(seats,0);
        auto& b=item(seats,donor);
        std::swap(a["designer"],b["designer"]);
        for (auto* leaders:{&a,&b}) (*leaders)["cohesion"]=std::max(0,integer(*leaders,"cohesion")-12);
        project["author"]=a["designer"]["name"];
        innovation(data)["hire_year"]=year(data);
        news(data,project["author"].as_string()+" leaves "+item(data["teams"],donor).as_string()+
                  " to join "+item(data["teams"],0).as_string()+".");
    }
    if (route) transfer(data,team,donor,name,*route);
    desk["job"]=std::move(project);
    suggest(data,team);
}

double effective(const Json& item) {
    const auto& shape=item["actual"];
    return 1.15*integer(shape,"hp")+.78*integer(shape,"grip")-.84*integer(shape,"kg")-.6*integer(shape,"wear");
}

void work(Json& data,int team,bool extra) {
    auto& desk=lab(data,team);
    if (!present(desk,"job")) return;
    auto& project=desk["job"];
    const auto [intelligence,creativity,experience]=faculty(data,team);
    const auto funding=integer(desk,"funding");
    const auto department=std::array{2,1,4}.at(static_cast<std::size_t>(integer(desk,"target")));
    const int resource=team?100:output(data,department);
    const auto pace=16+(intelligence+experience)/5+16*funding+floorDivide(resource-100,6);
    add(project,"progress",extra?55:std::max(21,pace));
    if (integer(project,"progress")<integer(project,"target")) return;
    const auto part=project["part"].as_string(),author=project["author"].as_string(),developer=desk["constructor"].as_string();
    RandomStream rng("prototype/"+std::to_string(seed(data))+"/"+project["started"].dump()+"/"+author+"/"+part+"/"+developer);
    const auto strength=std::clamp(roundEven(13+.36*intelligence+.33*creativity+.31*experience+9*funding+
                                   .17*integer(project,"lead")+integer(rng,-41,31)),0,130);
    auto spec=idea(data,part);
    const auto improvement=std::max(-.32,(strength-37)/68.);
    for (const auto key:{"hp","kg","grip","wear"}) {
        const auto n=integer(spec,key);
        const auto benefit=std::string_view(key)=="hp" || std::string_view(key)=="grip"?n>0:n<0;
        spec[key]=std::clamp(benefit?roundEven(n*improvement):n,-35,35);
    }
    if (strength<57) spec["wear"]=std::min(35,integer(spec,"wear")+integer(rng,4,9));
    const auto first=isFirst(data,part);
    auto& patents=innovation(data)["patents"];
    const auto id=count(patents);
    auto product=Json::object({{"part",part},{"developer",developer},{"author",author},{"origin",project["source"]},
        {"parent",project["supplier"]},{"year",year(data)},{"round",rounds(data)},{"first",first},{"quality",strength},
        {"actual",std::move(spec)},{"starts",0},{"wins",0}});
    const auto merit=effective(product);
    const auto onCar=integer(desk,"fitted");
    patents.push_back(std::move(product));
    desk["roster"].push_back(id);
    desk["job"]=nullptr;
    if (first) news(data,author+" at "+developer+" develops the first "+part+".");
    else if (team==0) news(data,author+" releases the "+part+" for manufacture.");
    if (team && merit<=0) news(data,developer+" shelves the "+part+" after poor results.");
    else if (team && (onCar<0 || effective(patent(data,onCar))<merit)) desk["fitted"]=id;
    completeOffice(item(season(data)["technical"],team));
    suggest(data,team);
}

void autoProject(Json& data,int team) {
    const auto& desk=lab(data,team);
    const auto cash=integer(company(data,team),"capital");
    if (present(desk,"job") || cash<15) return;
    RandomStream rng("ideas/"+std::to_string(seed(data))+"/"+std::to_string(date(data))+"/"+desk["constructor"].as_string());
    const auto originality=faculty(data,team)[1];
    auto best=std::pair(-1,-1);
    for (int other=0;other<3;++other) {
        if (other==team) continue;
        for (const auto index:proven(data,other)) {
            const auto& drawing=patent(data,index);
            if (known(data,desk["roster"],drawing["part"].as_string())) continue;
            const auto grade=std::pair(integer(drawing,"wins"),effective(drawing));
            if (best.second<0 || grade>std::pair(integer(patent(data,best.second),"wins"),effective(patent(data,best.second))))
                best={other,index};
        }
    }
    if (best.second>=0 && (desk["drafts"].empty() || integer(rng,0,124)>originality)) {
        const auto draw=rng.unit()*15.;
        const auto route=draw<6?0:draw<11?2:draw<13?3:draw<14?4:5;
        const auto name=patent(data,best.second)["part"].as_string();
        if (integer(quote(data,team,name,route,best.first),"cost")<=cash) {
            start(data,team,name,route,best.first);
            return;
        }
    }
    if (!desk["drafts"].empty()) {
        const auto name=item(desk["drafts"],0).as_string();
        if (integer(quote(data,team,name,{},-1),"cost")<=cash) start(data,team,name,{},-1);
    }
}

Json makeLab(std::string_view constructor,int target) {
    return Json::object({{"constructor",constructor},{"target",target},{"funding",1},{"fitted",-1},{"testing",0},
        {"drafts",Json::array()},{"discarded",Json::array()},{"job",nullptr},{"roster",Json::array()}});
}

void inheritedBrief(Json& data,int team) {
    const auto& world=data["campaign"];
    const auto& ranking=optional(world,"native_founding_clubs");
    if (!ranking.is_array() || ranking.size()<2) return;
    const auto& series=world["past"];
    const auto& clubs=series["clubs"];
    const auto& first=item(clubs,item(ranking,team-1).get<int>());
    const auto& second=item(clubs,item(ranking,2-team).get<int>());
    const auto name=first["name"].as_string(),rival=second["name"].as_string();
    RandomStream style("Speciality "+first["engineer"].as_string());
    int focus=0;
    double merit=-100;
    for (std::size_t i=0;i<designs.size();++i) {
        const auto gap=integer(second,designs[i])-integer(first,designs[i])+style.unit();
        if (gap>merit) {merit=gap;focus=static_cast<int>(i);}
    }
    std::map<int,int> margins;
    for (const auto& race:array(series,"races")) {
        const auto names=toFixed<std::string,3>(race["teams"]);
        const auto a=indexOf(names,name),b=indexOf(names,rival);
        if (a<0 || b<0) continue;
        const auto scores=toFixed<int,6>(race["scores"]);
        const auto points=[&](int i) {return scores.at(static_cast<std::size_t>(2*i))+scores.at(static_cast<std::size_t>(2*i+1));};
        margins[integer(race,"year")]+=points(a)-points(b);
    }
    int close=0,ahead=0,behind=0;
    for (const auto& [season,margin]:margins) {
        (void)season;
        close+=std::abs(margin)<=5;
        ahead+=margin>0;
        behind+=margin<0;
    }
    auto& desk=lab(data,team);
    desk["target"]=focus;
    if (close>=2) desk["funding"]=std::min(2,integer(desk,"funding")+1);
    news(data,item(data["teams"],team).as_string()+" targets "+std::string(targets.at(static_cast<std::size_t>(focus)))+
         " against "+item(data["teams"],3-team).as_string()+". "+first["engineer"].as_string()+
         "'s workshop finished "+std::to_string(ahead)+"–"+std::to_string(behind)+" in "+std::to_string(margins.size())+" seasons.");
}

std::vector<std::pair<int,int>> officialPatentCounts(const Json& data) {
    const auto& store=innovation(data);
    std::vector<std::pair<int,int>> totals(store["patents"].size());
    const auto& deployments=store["deployments"];
    std::size_t round=0;
    const auto run=[&](const Json& season) {
        for (const auto& event:array(season,"records")) {
            const auto winner=item(event["order"],0).get<int>();
            const auto finished=!item(event["finish"],winner).is_null();
            const auto& grid=deployments.at(round++);
            for (int seat=0;seat<6;++seat) {
                const auto id=item(grid,seat).get<int>();
                if (id<0) continue;
                auto& totalsForDesign=totals.at(static_cast<std::size_t>(id));
                ++totalsForDesign.first;
                if (seat==winner && finished) ++totalsForDesign.second;
            }
        }
    };
    for (const auto& year:array(data,"history")) run(year["season"]);
    run(season(data));
    return totals;
}

void withdrawBanned(Json& data) {
    for (int team=0;team<count(innovation(data)["labs"]);++team) {
        auto& desk=lab(data,team);
        const auto fitted=integer(desk,"fitted");
        const auto name=desk["constructor"].as_string();
        if (fitted>=0 && disabled(data,patent(data,fitted)["part"].as_string())) {
            const auto part=patent(data,fitted)["part"].as_string();
            desk["fitted"]=-1;
            news(data,name+" withdraws the "+part+" under the new formula.");
        }
        if (present(desk,"job") && disabled(data,desk["job"]["part"].as_string())) {
            const auto part=desk["job"]["part"].as_string();
            desk["job"]=nullptr;
            news(data,name+" cancels the "+part+" project.");
        }
    }
}

void requireLabs(const Json& data) {
    requireOpen(data);
    require(data.contains("campaign") && count(innovation(data)["labs"])==3,"Found the constructor before starting an invention.");
}

} // namespace

void classifyInnovation(Json& data,const career::SessionSpec& spec,const career::Classification& result) {
    if (!data.contains("campaign")) return;
    auto& store=innovation(data);
    if (store["labs"].empty()) return;
    auto deployed=Json::array();
    const auto& builds=optional(optional(spec.setup,"factory"),"cars");
    const auto winner=result.order.front();
    for (std::size_t i=0;i<career::gridSize;++i) {
        const auto id=rowOrNull(builds,i).value("invention_id",-1);
        deployed.push_back(id);
        if (id>=0) {
            auto& patent=item(store["patents"],id);
            add(patent,"starts",1);
            if (static_cast<std::size_t>(winner)==i && result.finish[i]) add(patent,"wins",1);
        }
    }
    store["deployments"].push_back(std::move(deployed));
    std::array order{0,1,2};
    RandomStream rng("development/"+std::to_string(seed(data))+"/"+std::to_string(date(data)));
    rng.shuffle(order);
    for (const auto team:order) work(data,team,false);
    if (rounds(data)<totalRounds) for (const auto team:{1,2}) autoProject(data,team);
}

void validateInnovation(const Json& data) {
    const auto& store=innovation(data);
    if (store.is_null()) return;
    const auto& concepts=array(store,"concepts");
    const auto& patents=array(store,"patents");
    const auto& labs=array(store,"labs");
    const auto& deployments=array(store,"deployments");
    require(labs.empty() || labs.size()==3,invalid);
    if (labs.empty()) return;
    std::set<std::string> names;
    for (const auto& row:concepts) {
        require(names.insert(row["name"].as_string()).second && indexOf(targets,row["target"].as_string())>=0,invalid);
        for (const auto key:{"hp","kg","grip","wear"}) bounds(integer(row,key),-35,35,invalid);
    }
    const auto& initial=data["campaign"]["config"]["technology"].as_array();
    require(concepts.size()>=initial.size() && std::equal(initial.begin(),initial.end(),concepts.begin()),invalid);
    const auto validateName=[&](const Json& v) {require(names.contains(v.as_string()),invalid);};
    std::set<std::string> released;
    for (const auto& row:patents) {
        validateName(row["part"]);
        require(flag(row,"first")==released.insert(row["part"].as_string()).second && row["part"]==row["actual"]["name"],invalid);
        bounds(integer(row,"year"),career::firstYear,year(data),invalid);
        bounds(integer(row,"round"),0,totalRounds,invalid);
        bounds(integer(row,"quality"),0,130,invalid);
        bounds(integer(row,"wins"),0,integer(row,"starts"),invalid);
        require(indexOf(targets,row["actual"]["target"].as_string())>=0,invalid);
        for (const auto key:{"hp","kg","grip","wear"}) bounds(integer(row["actual"],key),-35,35,invalid);
        const auto source=row["origin"].as_string();
        require(source=="Original" || indexOf(knowledgeRoutes,source)>=0,invalid);
    }
    for (std::size_t i=0;i<labs.size();++i) {
        const auto& desk=labs[i];
        require(desk["constructor"]==data["teams"].at(i),invalid);
        bounds(integer(desk,"target"),0,2,invalid);
        bounds(integer(desk,"funding"),0,2,invalid);
        bounds(integer(desk,"testing"),0,26,invalid);
        const auto fitted=integer(desk,"fitted");
        require(fitted==-1 || career::detail::has(desk["roster"],fitted),invalid);
        std::set<int> seen;
        for (const auto& entry:array(desk,"roster")) {
            const auto index=entry.get<int>();
            bounds(index,0,count(store["patents"])-1,invalid);
            require(seen.insert(index).second,invalid);
        }
        require(desk["drafts"].size()<=3,invalid);
        for (const auto tag:{"drafts","discarded"}) {
            std::set<std::string> ideas;
            for (const auto& entry:array(desk,tag)) {
                validateName(entry);
                require(ideas.insert(entry.as_string()).second,invalid);
            }
        }
        if (present(desk,"job")) {
            const auto& job=desk["job"];
            validateName(job["part"]);
            bounds(integer(job,"cost"),0,90,invalid);
            bounds(integer(job,"target"),120,440,invalid);
            bounds(integer(job,"started"),0,date(data),invalid);
            bounds(integer(job,"progress"),0,integer(job,"target")-1,invalid);
            bounds(integer(job,"lead"),0,100,invalid);
        }
    }
    for (const auto& operation:array(store,"operations")) {
        validateName(operation["part"]);
        bounds(integer(operation,"route"),0,5,invalid);
        bounds(integer(operation,"year"),career::firstYear,year(data),invalid);
        bounds(integer(operation,"round"),0,totalRounds,invalid);
        (void)flag(operation,"exposed");
    }
    for (const auto& team:array(store,"wing_pioneers")) bounds(team.get<int>(),1,2,invalid);
    require(deployments.size()==static_cast<std::size_t>(date(data)),invalid);
    for (const auto& grid:deployments)
        for (const auto item:toFixed<int,career::gridSize>(grid)) bounds(item,-1,count(store["patents"])-1,invalid);
    const auto totals=officialPatentCounts(data);
    for (std::size_t i=0;i<patents.size();++i)
        require(integer(patents[i],"starts")==totals[i].first && integer(patents[i],"wins")==totals[i].second,
                "Patent results differ from the classified grid.");
}

} // namespace detail

using namespace detail;

void openInnovation(Json& data) {
    if (!data.contains("campaign") || !flag(data["campaign"],"founded")) return;
    auto& store=innovation(data);
    if (store["concepts"].empty()) store["concepts"]=data["campaign"]["config"]["technology"];
    if (store["labs"].empty() && date(data)>0) {
        store["deployments"]=Json::array(Json::Array(static_cast<std::size_t>(date(data)),Json::array(Json::Array(6,-1))));
    }
    RandomStream rng(seed(data)^static_cast<unsigned>(year(data)*881));
    for (int team=0;team<3;++team) {
        const auto& name=item(data["teams"],team).as_string();
        if (team==count(store["labs"])) store["labs"].push_back(makeLab(name,team?integer(rng,0,2):1));
        else if (lab(data,team)["constructor"].as_string()!=name) {
            auto prior=lab(data,team)["roster"].as_array();
            if (prior.size()>2) prior.erase(prior.begin(),prior.end()-2);
            lab(data,team)=makeLab(name,integer(rng,0,2));
            lab(data,team)["roster"]=Json::array(std::move(prior));
        }
        auto& desk=lab(data,team);
        desk["testing"]=0;
        desk["discarded"]=Json::array();
        if (team) {
            desk["funding"]=integer(company(data,team),"capital")>63?2:integer(rng,0,1);
            desk["target"]=integer(rng,0,2);
            if (year(data)==1967) inheritedBrief(data,team);
        }
        suggest(data,team);
        if (team && year(data)==1967) {
            const auto [intellect,creativity,experience]=faculty(data,team);
            const auto chance=(intellect+creativity+experience)/4+5*integer(desk,"funding");
            if (integer(rng,0,99)<chance && !career::detail::has(store["wing_pioneers"],team))
                store["wing_pioneers"].push_back(team);
        }
    }
    withdrawBanned(data);
    for (const auto team:{1,2}) autoProject(data,team);
}

void amendInnovation(Json& data) {
    if (!data.contains("campaign") || innovation(data)["labs"].empty()) return;
    withdrawBanned(data);
    auto& store=innovation(data);
    if (store["deployments"].size()!=static_cast<std::size_t>(date(data))) return;
    const auto totals=officialPatentCounts(data);
    auto& patents=store["patents"];
    for (std::size_t i=0;i<patents.size();++i) {
        patents.at(i)["starts"]=totals[i].first;
        patents.at(i)["wins"]=totals[i].second;
    }
}

void innovationBrief(career::Career& book,int target,int funding) {
    book.mutate([&](Json& data) {
        requireLabs(data);
        bounds(target,0,2,"Choose an engineering objective.");
        bounds(funding,0,2,"Choose a research budget.");
        auto& office=lab(data,0);
        require(!present(office,"job"),"The research bench is occupied.");
        office["target"]=target;
        office["funding"]=funding;
        suggest(data,0);
    });
}

void discardConcept(career::Career& book,std::string_view name) {
    book.mutate([&](Json& data) {
        requireLabs(data);
        auto& office=lab(data,0);
        require(!present(office,"job") && career::detail::has(office["drafts"],name),"Choose a current proposal.");
        office["discarded"].push_back(name);
        suggest(data,0);
    });
}

Json innovationQuote(const career::Career& book,std::string_view name,std::optional<int> route,int donor) {
    const auto& data=book.document();
    requireLabs(data);
    if (route) {
        bounds(*route,0,5,"Choose a transfer route.");
        bounds(donor,1,2,"Choose a donor team.");
    } else require(donor==-1,"Choose a transfer route for a donor team.");
    return quote(data,0,name,route,donor);
}

void startInnovation(career::Career& book,std::string_view name,std::optional<int> route,int donor) {
    book.mutate([&](Json& data) {
        requireLabs(data);
        start(data,0,name,route,donor);
    });
}

void testInnovation(career::Career& book) {
    const auto limit=book.rules().testingLimit;
    book.mutate([&](Json& data) {
        requireLabs(data);
        auto& office=lab(data,0);
        require(present(office,"job") && integer(office,"testing")<limit,"Start a project with testing allocations remaining.");
        df::office::detail::draw(data,6,"Bench evaluation");
        add(innovation(data),"costs",6);
        add(office,"testing",1);
        work(data,0,true);
    });
}

void installPatent(career::Career& book,int id) {
    book.mutate([&](Json& data) {
        requireLabs(data);
        auto& office=lab(data,0);
        require((id==-1 || career::detail::has(office["roster"],id)) && integer(office,"fitted")!=id,
                "Choose an unused, released drawing.");
        if (id>=0) {
            const auto& name=patent(data,id)["part"].as_string();
            require(!disabled(data,name),"The federation prohibited this design.");
            df::office::detail::draw(data,12,"Manufacture   "+name);
            add(innovation(data),"costs",12);
        }
        office["fitted"]=id;
    });
}

} // namespace df::factory
