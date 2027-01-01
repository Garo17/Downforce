#include "office_internal.hpp"

namespace df::office {
namespace {
using namespace detail;

constexpr std::array<std::string_view,8> agents{"Cora Trent","Bill Croft","Rene Kean","Jules Arlen","Celia Ruiz","Ada Shaw","Erik Linn","Guy Moss"};
constexpr std::array<std::string_view,4> causes{"Team status","Equipment priority","Guaranteed starts","Test laps"};
constexpr std::array prizes{0,5,8,12};
constexpr std::array guaranteedStarts{0,6,9,12};
constexpr std::array guaranteedTests{0,3,6,12};

template<class Document> auto* active(Document& data,int seat) {
    auto& rows=contracts(data)["agreements"].as_array();
    const auto found=std::find_if(rows.rbegin(),rows.rend(),[&](const Json& row) {
        return integer(row,"seat")==seat && str(row,"state")=="Signed";
    });
    return found==rows.rend() ? nullptr : &*found;
}

int agent(const Json& data,const Json& driver) {
    RandomStream rng("agent/"+data["seed"].dump()+"/"+str(driver,"name"));
    return static_cast<int>(rng.below(static_cast<unsigned>(agents.size())));
}

Json record(const Clauses& terms) {
    return Json::object({{"starts",terms.starts},{"status",terms.status},{"tests",terms.tests},{"first",terms.first},{"target",terms.target}});
}

void validTerms(const Clauses& terms) {
    require(std::ranges::find(guaranteedStarts,terms.starts)!=guaranteedStarts.end() &&
            std::ranges::find(guaranteedTests,terms.tests)!=guaranteedTests.end() && in(terms.status,0,3) && in(terms.target,0,3),
            "Invalid contract clauses.");
}

Clauses termsAt(const Json& row) {
    const auto& terms=row["terms"];
    Clauses value{integer(terms,"starts"),integer(terms,"status"),integer(terms,"tests"),flag(terms,"first"),integer(terms,"target")};
    validTerms(value);
    return value;
}

std::optional<int> role(const Clauses& terms,int seat) {
    if (!terms.status) return {};
    return terms.status==1 ? -1 : terms.status==2 ? seat : 1-seat;
}

int exitFee(const Json& seat) {
    return seat.is_null() ? 0 : (integer(seat,"salary")*integer(seat,"years")+1)/2;
}

int benefit(const Json& data,const Json& driver,const Clauses& terms) {
    constexpr std::array statusValue{0,1,3,-2};
    const std::array preferences{terms.starts/4,statusValue.at(static_cast<std::size_t>(terms.status)),terms.tests/4+2*terms.first,
        static_cast<int>(terms.target>0)+static_cast<int>(terms.target==1 && integer(driver,"podiums")>0)};
    const std::array personal{terms.status==2,terms.first,terms.starts==12,terms.status==1};
    const auto interest=static_cast<std::size_t>(agent(data,driver)%4);
    return std::min(11,preferences[0]+preferences[1]+preferences[2]+preferences[3]+std::min(2,preferences[interest])+
        2*personal.at(static_cast<std::size_t>(temperament(data,str(driver,"name")))));
}

career::Quote offerAt(const Json& data,int seat,int uid,int salary,int bonus,int years,const Clauses& terms) {
    gp1(data);
    validTerms(terms);
    auto offer=makeQuote(data,seat,uid,salary,bonus,years);
    const auto source=existingSeat(market(data),uid);
    const auto* old=active(data,seat);
    const auto same=old && integer(*old,"driver")==uid;
    if (source==1-seat || (same && years<integer(*old,"years")) || offer.message=="The transfer is binding this winter.") return offer;
    if (const auto* other=active(data,1-seat)) {
        const auto peer=termsAt(*other);
        const auto desired=role(terms,seat), assigned=role(peer,1-seat);
        if ((desired && assigned && desired!=assigned) || (terms.first && peer.first)) {
            offer.accepted=false;
            offer.message=terms.first && peer.first ? "The other driver has first choice of prototypes." : "Conflicts with the other driver's status.";
            return offer;
        }
    }
    const auto& person=driver(data,uid);
    if (!same || termsAt(*old)!=terms) offer.counter=std::max(12,offer.counter+(same ? benefit(data,person,termsAt(*old)) : 0)-benefit(data,person,terms));
    if (old && !same) {
        const auto previous=termsAt(*old);
        offer.severance+=previous.starts/2+previous.tests/3+3*previous.first;
    }
    offer.accepted=salary>=offer.counter;
    offer.message=offer.counter>84 ? "Improve the benefits or retain the win bonus." : offer.accepted ? "The agent accepts these terms." :
        std::string(agents.at(static_cast<std::size_t>(agent(data,person))))+" asks for £"+std::to_string(offer.counter)+"k a year.";
    return offer;
}

void cancelBids(Json& data,int uid) {
    for (auto& bid:contracts(data)["bids"].as_array()) if (integer(bid,"driver")==uid && str(bid,"state")=="Open") bid["state"]="Withdrawn";
}

void noteClaim(Json& data,Json& agreement,int kind,int amount) {
    auto& registry=contracts(data);
    const auto& rows=registry["agreements"].as_array();
    const auto index=static_cast<int>(&agreement-rows.data());
    const auto reason=causes.at(static_cast<std::size_t>(kind));
    for (const auto& claim:array(registry,"claims")) if (integer(claim,"agreement")==index && claim["reason"]==Json(reason)) return;
    registry["claims"].push_back(Json::object({{"agreement",index},{"round",rounds(data)},{"reason",reason},{"amount",amount},{"state","Pending"},{"paid",0}}));
    changeTrust(data,integer(agreement,"driver"),-.14);
    note(data,str(agreement,"agent")+" claims £"+std::to_string(amount)+"k for "+str(agreement,"name")+" over "+std::string(reason)+".");
}

void resolve(Json& data,std::size_t index,bool mediate) {
    unlocked(data);
    auto& registry=contracts(data);
    auto& claim=registry["claims"].at(index);
    require(str(claim,"state")=="Pending","No open claim. Resolve disputes between weekends.");
    const auto& agreement=item(registry["agreements"],integer(claim,"agreement"));
    require(integer(agreement,"year")==year(data),"That claim belongs to a closed season.");
    auto payment=integer(claim,"amount");
    std::string state="Settled";
    const auto name=str(agreement,"name"), reason=str(claim,"reason");
    if (mediate) {
        draw(data,3,"Independent contract mediation");
        RandomStream rng(data["seed"].dump()+"/"+std::to_string(year(data))+"/"+name+"/"+reason);
        if (static_cast<int>(rng.below(100))<45+integer(treasury(data),"goodwill")/5) {
            payment=(payment+1)/2;
            state="Mediated";
        } else {
            state="Awarded";
            goodwill(data,-2);
        }
    }
    draw(data,payment,name+"   "+reason,true);
    claim["paid"]=payment;
    claim["state"]=state;
    changeTrust(data,integer(agreement,"driver"),mediate ? -.02 : .09);
}

int testLaps(const Json& data,const Json& agreement) {
    auto total=integer(agreement,"laps");
    for (const auto& brief:array(world(data)["briefs"],"files")) {
        const auto& rows=optional(brief,"tests");
        if (!rows.is_array()) continue;
        for (const auto& trial:rows.as_array()) if (trial.value("year",0)==year(data) && trial.value("driver","")==str(agreement,"name"))
            for (const auto& course:array(trial,"courses")) total+=1+count(course["observations"]);
    }
    return total;
}

int firstPrototypeSeat(const Json& data) {
    const auto& engineering=world(data)["briefs"];
    const auto issue=integer(engineering,"assigned");
    if (!issue) return -1;
    for (const auto& file:array(engineering,"files")) if (integer(file,"year")==issue) {
        const auto& batch=optional(file,"batch");
        if (!batch.is_null() && integer(batch,"stock")>0 && batch["starts"].empty()) return integer(engineering,"seat");
    }
    return -1;
}

} // namespace

Clauses termsFor(const career::Career& book,int seat,int uid) {
    gp1(book.document());
    require(in(seat,0,1),"Choose one of the two seats.");
    const auto* old=active(book.document(),seat);
    return old && integer(*old,"driver")==uid ? termsAt(*old) : Clauses{};
}

career::Quote quote(const career::Career& book,int seat,int driver,int salary,int bonus,int years,const Clauses& terms) {
    return offerAt(book.document(),seat,driver,salary,bonus,years,terms);
}

career::Quote sign(career::Career& book,int seat,int uid,int salary,int bonus,int years,const Clauses& terms) {
    const auto offer=quote(book,seat,uid,salary,bonus,years,terms);
    require(offer.accepted,offer.message);
    book.mutate([&](Json& data) {
        unlocked(data);
        auto& seats=market(data)["seats"];
        const auto& peer=item(seats,1-seat);
        const auto peerReserve=peer.is_null() ? 0 : integer(peer,"salary")+seasonRounds*integer(peer,"bonus");
        const auto& current=item(seats,seat);
        const auto currentReserve=current.is_null() ? 20 : integer(current,"salary")+seasonRounds*integer(current,"bonus");
        const auto overhead=reserves(data)-currentReserve-(peer.is_null() ? 20 : peerReserve);
        require(years==1 || !overhead || overhead+offer.reserve-peerReserve+
            (!peer.is_null() && integer(peer,"years")>1 ? peerReserve : 45)<=270,"Shorten the deal to cover next year's payroll.");
        auto& registry=contracts(data);
        const auto fresh=newDeal(uid,salary,bonus,years);
        if (auto* old=active(data,seat)) {
            if (current==fresh && termsAt(*old)==terms) return;
            (*old)["state"]=integer(*old,"driver")==uid ? "Superseded" : "Released";
            cancelBids(data,integer(*old,"driver"));
            if (termsAt(*old).status && !terms.status) {
                const auto* other=active(data,1-seat);
                market(data)["leader"]=other ? role(termsAt(*other),1-seat).value_or(-1) : -1;
            }
        }
        const auto source=existingSeat(market(data),uid);
        if (source>=2) item(seats,source)=nullptr;
        item(seats,seat)=fresh;
        add(data,"funds",-offer.fee());
        require(available(data)>=0,"Insufficient funds after reserving wages and bonuses.");
        const auto& person=driver(data,uid);
        const auto name=str(person,"name");
        auto agreement=fresh;
        agreement["year"]=year(data);
        agreement["seat"]=seat;
        agreement["name"]=name;
        agreement["agent"]=agents.at(static_cast<std::size_t>(agent(data,person)));
        agreement["terms"]=record(terms);
        agreement["state"]="Signed";
        for (auto key:{"starts","excused","laps","award"}) agreement[key]=0;
        registry["agreements"].push_back(std::move(agreement));
        if (const auto assigned=role(terms,seat)) market(data)["leader"]=*assigned;
        auto& news=market(data)["news"].as_array();
        news.insert(news.begin(),name+(source==seat ? " renews for #0" : " signs for #0")+std::to_string(7+seat)+".");
        if (news.size()>24) news.resize(24);
        note(data,"0"+std::to_string(7+seat)+"   "+name+"   £"+std::to_string(salary)+"k / yr   £"+std::to_string(bonus)+
            "k / win   "+std::to_string(years)+" yr   Fees £"+std::to_string(offer.fee())+"k");
    });
    return offer;
}

void setStatus(career::Career& book,int leader) {
    book.mutate([&](Json& data) {
        unlocked(data);
        require(data.contains("market") && !flag(market(data),"locked") && in(leader,-1,1),"Choose team status before registering the season.");
        market(data)["leader"]=leader;
    });
}

void substitute(career::Career& book,int seat,int uid) {
    book.mutate([&](Json& data) {
        gp1(data);
        editable(data);
        require(flag(market(data),"locked") && in(seat,0,1),"File the race duties before the weekend opens.");
        const auto& invitation=world(data)["invitation"];
        auto& reserves=contracts(data)["substitutes"];
        require(uid==-1 || (in(uid,0,count(market(data)["drivers"])-1) && uid!=integer(invitation,"driver") && item(reserves,1-seat)!=Json(uid) &&
            existingSeat(market(data),uid)<0 && !flag(driver(data,uid),"retired") && medicallyFit(data,uid)),"That reserve is unavailable.");
        item(reserves,seat)=uid;
        const auto kind=std::ranges::find(entryKinds,str(invitation,"kind"));
        fileInvitation(data,{static_cast<career::EntryKind>(kind-entryKinds.begin()),integer(invitation,"driver"),integer(invitation,"omitted"),
            str(invitation,"privateer"),flag(invitation,"supported")});
    });
}

void answerBid(career::Career& book,std::size_t index,TransferReply reply) {
    book.mutate([&](Json& data) {
        gp1(data);
        unlocked(data);
        auto& bid=contracts(data)["bids"].at(index);
        require(!flag(market(data),"locked") && str(bid,"state")=="Open" && integer(bid,"year")==year(data),"This transfer offer has closed.");
        const auto seat=integer(bid,"seat"), uid=integer(bid,"driver"), destination=integer(bid,"destination");
        auto* agreement=active(data,seat);
        require(agreement && integer(*agreement,"driver")==uid,"That driver has changed teams.");
        auto& company=item(treasury(data)["companies"],destination/2-1);
        auto& outgoing=deal(data,destination);
        const auto release=exitFee(outgoing), fee=integer(bid,"fee");
        const auto name=str(*agreement,"name"), rival=item(data["teams"],destination/2).as_string();
        switch (reply) {
        case TransferReply::counter:
            require(!flag(bid,"countered"),"The rival has already considered a counteroffer.");
            bid["countered"]=true;
            if (integer(company,"capital")-release-fee>=10 || integer(driver(data,uid),"titles")) {
                add(bid,"fee",6);
                note(data,rival+" raises the offer for "+name+" to £"+std::to_string(fee+6)+"k.");
            } else {
                bid["state"]="Withdrawn";
                note(data,rival+" withdraws the bid for "+name+".");
            }
            break;
        case TransferReply::reject:
            bid["state"]="Rejected";
            note(data,rival+" turned down. "+name+" stays for another season.");
            if (integer(bid,"salary")>=integer(*agreement,"salary")+6) changeTrust(data,uid,-.06);
            break;
        case TransferReply::accept:
            bid["state"]="Accepted";
            (*agreement)["state"]="Transferred";
            if (!outgoing.is_null()) note(data,rival+" releases "+str(driver(data,integer(outgoing,"driver")),"name")+
                " for £"+std::to_string(release)+"k.");
            deal(data,seat)=nullptr;
            outgoing=newDeal(uid,integer(bid,"salary"),integer(*agreement,"bonus"),integer(bid,"years"));
            add(company,"capital",-fee-release);
            credit(data,fee,name+"   Transfer to "+rival,false);
            note(data,name+" joins "+rival+" for £"+std::to_string(fee)+"k. Sign a replacement for 0"+std::to_string(seat+7)+".");
            if (const auto* peer=active(data,1-seat); !peer || !termsAt(*peer).status) market(data)["leader"]=-1;
            break;
        default:
            throw std::runtime_error("Invalid reply to rival bid.");
        }
    });
}

void resolveClaim(career::Career& book,std::size_t index,bool mediate) {
    book.mutate([&](Json& data) { gp1(data); resolve(data,index,mediate); });
}

namespace detail {

void validateContracts(const Json& data) {
    const auto& registry=contracts(data);
    const auto y=year(data), n=rounds(data), people=count(market(data)["drivers"]);
    const auto duty=toFixed<int,2>(registry["substitutes"]);
    require(duty[0]<0 || duty[0]!=duty[1],"A reserve cannot drive both cars.");
    if (!isFounded(data)) {
        require(registry["agreements"].empty() && registry["claims"].empty() && registry["bids"].empty() && duty==std::array{-1,-1},
            "Contract records belong to a founded team.");
        return;
    }
    for (auto uid:duty) {
        require(in(uid,-1,people-1),"Invalid relief driver.");
        if (uid>=0) require(flag(market(data),"locked") && n<seasonRounds && uid!=integer(world(data)["invitation"],"driver") &&
            existingSeat(market(data),uid)<0 && !flag(driver(data,uid),"retired") && medicallyFit(data,uid),"Relief driver is unavailable.");
    }
    const auto& agreements=array(registry,"agreements");
    std::set<int> signedSeats;
    constexpr std::array<std::string_view,5> states{"Signed","Superseded","Released","Transferred","Closed"};
    const auto retired=flag(world(data)["legacy"],"retired");
    for (const auto& contract:agreements) {
        const auto seat=integer(contract,"seat"), uid=integer(contract,"driver"), seasonYear=integer(contract,"year");
        const auto state=str(contract,"state");
        const auto terms=termsAt(contract);
        const auto starts=integer(contract,"starts"), excused=integer(contract,"excused"), award=integer(contract,"award");
        require(in(seat,0,1) && in(uid,0,people-1) && in(seasonYear,career::firstYear,y) && contract["name"]==driver(data,uid)["name"] &&
            std::ranges::find(agents,str(contract,"agent"))!=agents.end() && in(integer(contract,"years"),1,3) &&
            in(integer(contract,"salary"),12,84) && in(integer(contract,"bonus"),0,3) && std::ranges::find(states,state)!=states.end() &&
            in(starts,0,seasonRounds) && in(excused,0,seasonRounds-starts) && integer(contract,"laps")>=0 &&
            (award==0 || award==prizes.at(static_cast<std::size_t>(terms.target))),"Invalid signed driver agreement.");
        if (state=="Signed" || (retired && state=="Closed" && seasonYear==y)) {
            require(seasonYear==y && signedSeats.insert(seat).second &&
                deal(data,seat)==newDeal(uid,integer(contract,"salary"),integer(contract,"bonus"),integer(contract,"years")),"Agreement differs from the active seat.");
        } else if (state!="Closed") require(!starts && !excused && !award && !integer(contract,"laps"),"An unsigned agreement cannot have raced.");
        if (state=="Signed" || state=="Closed") {
            require(state!="Closed" || seasonYear<y || retired,"A current agreement cannot close before the season ends.");
            const auto* archived=seasonYear==y ? nullptr : &item(data["history"],seasonYear-career::firstYear);
            if (archived) require(item((*archived)["contracts"],seat)["driver"]==Json(uid),"Agreement differs from the archived seat.");
            const auto& raceSeason=archived ? (*archived)["season"] : season(data);
            const auto& registerDrivers=raceSeason["register"]["drivers"];
            int counted=0, absent=0;
            for (const auto& row:array(raceSeason,"records")) {
                if (item(registerDrivers,item(row["entry"]["people"],seat).get<int>())!=Json(uid)) {
                    ++absent;
                    continue;
                }
                const auto& reason=item(row["reasons"],seat).as_string();
                counted+=!item(row["finish"],seat).is_null() || item(row["laps"],seat).get<int>() ||
                    (reason!="Boycott" && reason!="Withdrawn" && reason!="No start" && reason!="DNS");
            }
            require(starts==counted && excused<=absent,"Contract duties do not match the filed race entries.");
        }
    }
    for (int i=0;i<2;++i) require(signedSeats.contains(i)==!deal(data,i).is_null(),"Active race seat has no signed agreement.");
    std::set<std::pair<int,std::string>> claimed;
    for (const auto& claim:array(registry,"claims")) {
        const auto index=integer(claim,"agreement"), paid=integer(claim,"paid"), amount=integer(claim,"amount");
        const auto state=str(claim,"state"), reason=str(claim,"reason");
        const auto round=integer(claim,"round");
        require(in(index,0,static_cast<int>(agreements.size())-1) && in(round,0,seasonRounds) && in(amount,1,60) && in(paid,0,amount) &&
            std::ranges::find(causes,reason)!=causes.end() && claimed.emplace(index,reason).second && (state=="Pending")==!paid &&
            (state=="Pending" || state=="Settled" || state=="Mediated" || state=="Awarded"),"Invalid contract claim.");
        const auto& source=item(registry["agreements"],index);
        require((state!="Pending" || str(source,"state")=="Signed") && (integer(source,"year")!=y || round<=n),"Claim belongs to a closed or future agreement.");
    }
    std::set<std::pair<int,int>> approached;
    for (const auto& bid:array(registry,"bids")) {
        const auto seasonYear=integer(bid,"year"), uid=integer(bid,"driver"), seat=integer(bid,"seat");
        const auto state=str(bid,"state");
        require(in(seasonYear,career::firstYear+1,y) && in(uid,0,people-1) && in(seat,0,1) && in(integer(bid,"destination"),2,5) &&
            in(integer(bid,"salary"),12,84) && in(integer(bid,"years"),1,3) && integer(bid,"fee")>0 && approached.emplace(seasonYear,uid).second &&
            (state=="Open" || state=="Accepted" || state=="Rejected" || state=="Withdrawn" || state=="Expired"),"Invalid rival transfer bid.");
        flag(bid,"countered");
        if (state=="Open") require(seasonYear==y && !flag(market(data),"locked") && existingSeat(market(data),uid)==seat,"Invalid open transfer bid.");
    }
}

void winterContracts(Json& data) {
    const auto y=year(data);
    if (y==career::firstYear) return;
    const auto seed=data["seed"].as_unsigned();
    RandomStream rng(std::to_string(seed)+"/"+std::to_string(y)+"/approaches");
    for (int i=0;i<2;++i) {
        const auto& current=deal(data,i);
        if (current.is_null()) continue;
        const auto uid=integer(current,"driver");
        if (!medicallyFit(data,uid)) continue;
        const int team=1+static_cast<int>((seed+static_cast<unsigned>(y+i))%2);
        const auto first=2*team;
        const auto destination=exitFee(deal(data,first))<=exitFee(deal(data,first+1)) ? first : first+1;
        const auto& company=item(treasury(data)["companies"],team-1);
        const auto& person=driver(data,uid);
        const auto fee=exitFee(current)+integer(rng,4,10)+std::min(12,integer(person,"wins"));
        if (integer(company,"capital")+30<fee+exitFee(deal(data,destination))) continue;
        const auto salary=std::min(84,std::max(integer(person,"ask"),integer(current,"salary"))+integer(rng,1,7));
        contracts(data)["bids"].push_back(Json::object({{"year",y},{"driver",uid},{"seat",i},{"destination",destination},
            {"salary",salary},{"years",integer(rng,1,3)},{"fee",fee},{"state","Open"},{"countered",false}}));
        note(data,item(data["teams"],team).as_string()+" offers £"+std::to_string(fee)+"k to buy "+str(person,"name")+" out of the contract.");
    }
}

void registerContracts(Json& data) {
    for (auto& row:contracts(data)["bids"].as_array()) if (str(row,"state")=="Open") row["state"]="Expired";
    const auto leader=integer(market(data),"leader");
    for (int i=0;i<2;++i) {
        auto* agreement=active(data,i);
        require(agreement,"Sign both race drivers before registration.");
        const auto expected=role(termsAt(*agreement),i);
        if (expected && *expected!=leader) noteClaim(data,*agreement,0,12);
    }
}

void classifyContracts(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    const auto& tests=optional(result.archive,"test_laps");
    const auto prototype=firstPrototypeSeat(data);
    for (int i=0;i<2;++i) {
        auto* agreement=active(data,i);
        if (!agreement) continue;
        const auto index=static_cast<std::size_t>(i);
        const auto uid=integer(*agreement,"driver");
        const bool assigned=session.grid[index].uid==uid;
        const auto terms=termsAt(*agreement);
        if (!assigned) draw(data,3,"Relief driver   "+session.grid[index].name,true);
        if (assigned && !tests.is_null()) {
            const auto count=tests.at(index).get<int>();
            require(tests.size()==career::gridSize && in(count,0,100),"Invalid qualifying test laps.");
            add(*agreement,"laps",count);
        }
        if (terms.first && assigned && prototype>=0 && prototype!=i)
            noteClaim(data,*agreement,1,9);
        if (rounds(data)!=seasonRounds) continue;
        const auto missing=terms.starts-integer(*agreement,"starts")-integer(*agreement,"excused")-
            (assigned ? started(result,index) : !medicallyFit(data,uid));
        const auto untested=terms.tests-testLaps(data,*agreement);
        if (missing>0) noteClaim(data,*agreement,2,missing*4);
        if (untested>0 && !integer(*agreement,"excused") && (assigned || medicallyFit(data,uid)) && !flag(driver(data,uid),"retired"))
            noteClaim(data,*agreement,3,untested*2);
    }
}

void settleContracts(Json& data) {
    auto& registry=contracts(data);
    for (std::size_t i=0;i<registry["claims"].size();++i) if (str(registry["claims"].at(i),"state")=="Pending") resolve(data,i,false);
    const auto& s=season(data);
    const auto tables=standings(s,false,rounds(data),{},{});
    const auto& people=s["register"]["drivers"];
    for (int i=0;i<2;++i) {
        auto* agreement=active(data,i);
        if (!agreement || !integer(*agreement,"starts")) continue;
        const auto uid=integer(*agreement,"driver");
        const auto row=std::ranges::find_if(tables,[&](const auto& standing) { return item(people,standing.index)==Json(uid); });
        if (row==tables.end()) continue;
        const auto target=termsAt(*agreement).target;
        const std::array met{false,row->podiums>=2,row->wins>=2,row==tables.begin()};
        if (met.at(static_cast<std::size_t>(target))) {
            const auto award=prizes.at(static_cast<std::size_t>(target));
            (*agreement)["award"]=award;
            draw(data,award,str(*agreement,"name")+"   Performance bonus",true);
            changeTrust(data,uid,.06);
        }
        const auto index=static_cast<int>(agreement-registry["agreements"].as_array().data());
        if (std::ranges::none_of(array(registry,"claims"),[&](const Json& claim) { return integer(claim,"agreement")==index; })) changeTrust(data,uid,.035);
    }
}

} // namespace detail
} // namespace df::office
