#include "gl.hpp"
#include "works_ui_internal.hpp"

namespace df::ui::works {
namespace {
struct DrawingDesk {int issue=0,goal=0,plan=0,circuitA=0,circuitB=1;bool archived=false;};
struct InventionDesk {int target=1,funding=1,view=0,route=0,donor=1,selected=0;};

constexpr std::array<std::string_view,3> briefTargets{"FAST BENDS","GRIP OVER BUMPS","STRAIGHT-LINE SPEED"};
constexpr std::array<std::string_view,3> researchTargets{"POWER","CORNERING","ENDURANCE"};
constexpr std::array<std::string_view,3> researchBudgets{"LOW FUNDING","MEDIUM FUNDING","HIGH FUNDING"};

void briefTrial(Front& f,int issue,int seat,std::array<int,2> courses) {
    const auto start=*f.book;
    auto drivers=f.ground.drivers();
    auto root=f.root,home=f.home;
    f.run("Matched drawing office trials",[&f,start,drivers,root,home,issue,seat,courses](std::stop_token stop)->Action {
        auto draft=start;
        try {factory::compareDrawings(draft,issue,seat,courses,factory::trackTrials(root,home,drivers,stop));}
        catch (...) {if (stop.stop_requested()) return {};throw;}
        if (stop.stop_requested()) return {};
        return [&f,start,draft]{
            f.edit([&](Book& live){
                if (live.document()!=start.document()) throw std::runtime_error("The car changed during the drawing office test.");
                live=draft;
            },"Both circuits validated.");
        };
    });
}

void reportBrief(Board& b,const Json& report,Box left) {
    label(b,left.x,left.y,"LATEST MATCHED TEST   /   "+report["driver"].as_string(),left.w);
    int i=0;
    for (const auto& course:report["courses"].as_array()) {
        const auto region=left.column(i++,2,8);
        const auto lap=course["control"]["lap"].as_number();
        b.panel({region.x,region.y+20,region.w,region.h-20},field);
        stat(b,region.x+11,region.y+31,upper(readable(course["track"].as_string())),clockText(lap)+"     REFERENCE",region.w-22);
        float y=region.y+84;
        for (const auto& comparison:course["observations"].as_array()) {
            const auto time=comparison["timed"]["lap"].as_number();
            label(b,region.x+12,y,std::string(1,char('A'+comparison["proposal"].get<int>()))+
                  "    "+clockText(time)+"    "+signedValue(time-lap,3)+" s",region.w-22,time<lap?teal:red);
            y+=28;
        }
    }
}
void drawingBoard(Front& f) {
    auto& c=*career(f);
    if (c.mode()!=Mode::GP1) {
        base(f,"DRAWING OFFICE","ENGINEERING");
        leave(f,"works");
        note(f.b,"The drawing office opens in the Grand Prix One constructor career.",{51,164,802,62});
        return;
    }
    const auto& registry=c.campaign()["briefs"];
    const auto& files=registry["files"];
    auto& s=f.state<DrawingDesk>("works drawings");
    if (visit(f).last.empty() || s.issue>=int(files.size())) {s.issue=std::max(0,int(files.size())-1);s.archived=false;}
    auto& requested=f.state<std::optional<std::pair<int,int>>>("paddock drawing");
    if (requested) {
        const auto& revisions=files.as_array();
        const auto file=std::ranges::find(revisions,requested->first,[](const Json& row){return row["year"].get<int>();});
        if (file!=revisions.end()) {
            s.issue=int(file-revisions.begin());
            s.plan=requested->second;
            s.archived=true;
        }
        requested.reset();
    }
    const auto selected=row(files,s.issue);
    const int issue=selected.value("year",c.year());
    const bool hasCurrent=!files.empty() && files.at(files.size()-1)["year"].get<int>()==c.year();
    const bool available=!s.archived && c.founded() && c.season().contains("register") && !locked(f);
    const bool canFile=available && !hasCurrent;
    base(f,"DRAWING OFFICE",s.archived?"CHASSIS ARCHIVE":"ENGINEERING",s.archived?issue:0);
    if (!s.archived) {
        section(f,"works",{51,100,176,42},"CAR DEVELOPMENT");
        section(f,"inventions",{236,100,172,42},"CONCEPT LAB");
        cars(f,{718,100,510,42});
    }
    cardTitle(f.b,{51,155,492,477},"WORKS BRIEF",selected.is_null()?"ISSUE DESIGN BRIEF":"DF-"+digits(issue%100));
    if (!hasCurrent && !s.archived) {
        label(f.b,68,247,"THIS SEASON'S OBJECTIVE",451);
        tabs(f,{68,271,457,39},"brief-objective",briefTargets,s.goal,'1');
        action(f,"file-brief",{68,325,457,43},"FILE NEW BRIEF",[&f,&s]{
            const int target=s.goal;
            f.edit([target](Book& book){factory::fileBrief(book,target);},"Two drawings submitted.");
            s.issue=int(f.book->campaign()["briefs"]["files"].size())-1;
        },'F',canFile);
    }
    if (files.size()>1 && !s.archived) f.arrows("brief-years",{68,393,457,42},std::to_string(issue),
        [&s,count=int(files.size())]{s.issue=choice(s.issue,-1,count);},
        [&s,count=int(files.size())]{s.issue=choice(s.issue,1,count);},VK_UP,VK_DOWN);
    if (selected.is_null()) {
        note(f.b,canFile?"Choose a performance objective for the two assigned race engineers.":"Register the constructor to commission design work.",
             {67,461,451,89});
        leave(f,"works");return;
    }
    panel(f.b,{557,155,671,477},"PROPOSALS, TRACK TESTS & BATCH RELEASE");
    const auto& drawings=selected["proposals"];
    const auto& item=drawings[s.plan];
    const auto& design=item["drawing"];
    const auto status=item["decision"].as_string();
    const auto& tests=selected["tests"];
    const auto& batch=selected["batch"];
    const int seat=visit(f).car;
    for (int i=0;i<2;++i) f.select("design-sheet"+std::to_string(i),Box{574,200,637,42}.column(i,2),
        upper(drawings[i]["drawing"]["title"].as_string()),0,s.plan==i,[&s,i]{s.plan=i;});
    stat(f.b,574,258,"LEAD ENGINEER",design["author"].as_string(),271);
    stat(f.b,862,258,"MASS",design["mass"].dump()+" kg",115);
    stat(f.b,1019,258,"STATUS",status,185);
    if (status=="Awaiting decision") {
        action(f,"approve-drawing",{574,321,304,39},"APPROVE TEST ARTICLE   "+money(8),[&f,issue,plan=s.plan]{
            save(f,"Approve the test article for "+money(8)+"?","APPROVE",
                 [issue,plan](Book& book){factory::decideDrawing(book,issue,plan,true);},"Drawing approved.");
        },'A',available && c.available()>=8);
        action(f,"reject-drawing",{895,321,315,39},"DECLINE DRAWING",[&f,issue,plan=s.plan]{
            save(f,"Decline this drawing? This decision is recorded in the design file.","DECLINE",
                 [issue,plan](Book& book){factory::decideDrawing(book,issue,plan,false);},"Drawing declined.");
        },'X',available);
    }
    const auto calendar=c.calendar();
    const int count=int(calendar.size());
    if (count>1) {
        s.circuitA%=count;s.circuitB%=count;
        f.arrows("brief-circuit-a",{575,377,309,36},readable(calendar[size_t(s.circuitA)]),
            [&s,count]{s.circuitA=choice(s.circuitA,-1,count);},[&s,count]{s.circuitA=choice(s.circuitA,1,count);});
        f.arrows("brief-circuit-b",{901,377,308,36},readable(calendar[size_t(s.circuitB)]),
            [&s,count]{s.circuitB=choice(s.circuitB,-1,count);},[&s,count]{s.circuitB=choice(s.circuitB,1,count);});
    }
    if (!tests.empty()) reportBrief(f.b,tests.at(tests.size()-1),{575,432,633,170});
    else note(f.b,"Compare approved drawings on two separate circuits with the same car and driver.",
                {575,449,629,76});
    const auto decisions=std::array{drawings[0]["decision"].as_string(),drawings[1]["decision"].as_string()};
    const bool reviewed=decisions[0]!="Awaiting decision" && decisions[1]!="Awaiting decision";
    const bool approved=decisions[0]=="Approved" || decisions[1]=="Approved";
    if (batch.is_null()) {
        action(f,"run-drawing-trial",{244,688,205,43},"TRACK TRIALS   T",[&f,issue,seat,&s]{
            briefTrial(f,issue,seat,{s.circuitA,s.circuitB});
        },'T',available && s.circuitA!=s.circuitB && reviewed && approved);
        const auto cost=design["cost"].get<int>();
        if (available && !tests.empty() && status=="Approved")
            f.primary("release-drawing",{734,683,298,52},"RELEASE FOR "+money(cost),[&f,issue,plan=s.plan,cost]{
                save(f,"Order the first race article for "+money(cost)+"?","RELEASE",
                     [issue,plan](Book& book){factory::releaseDrawing(book,issue,plan);},"Drawing released to production.");
            });
    } else {
        const bool delivered=batch["stock"].get<int>()>0;
        stat(f.b,68,459,"BATCH STOCK",batch["stock"].dump(),189);
        stat(f.b,287,459,"RACE STARTS",std::to_string(batch["starts"].size()),204);
        const bool fitted=registry.value("assigned",0)==issue;
        note(f.b,fitted?"Fitted to car "+carNumber(registry["seat"].get<int>())+".":"Drawing is in the works register.",{69,540,450,53});
        if (delivered && available)
            f.primary("assign-drawing",{750,683,279,52},"FIT CAR "+carNumber(seat),[&f,issue,seat]{
                f.edit([issue,seat](Book& book){factory::assignDrawing(book,issue,seat);},"Race article allocated.");
            });
        action(f,"order-drawing-spare",{244,688,221,43},"ORDER SPARE",[&f,issue]{
            save(f,"Order a spare from the released drawing?","ORDER",
                 [issue](Book& book){factory::orderDrawingSpare(book,issue);},"Spare article ordered.");
        },'N',available && delivered && batch["spare_due"].get<int>()<0 && batch["stock"].get<int>()<2);
        if (fitted) action(f,"store-drawing",{478,688,202,43},"RETURN TO STORES",[&f,issue]{
            f.edit([issue](Book& book){factory::assignDrawing(book,issue,-1);},"Race article returned.");
        },'R',available);
    }
    leave(f,s.archived?"paddock-chassis":"works");
}
void inventionBoard(Front& f) {
    auto& c=*career(f);
    base(f,"CONCEPT RESEARCH","GP1 DESIGN OFFICE");
    section(f,"works",{51,100,202,42},"CAR DEVELOPMENT");
    section(f,"design-briefs",{265,100,182,42},"DRAWING OFFICE");
    leave(f,"works");
    if (c.mode()!=Mode::GP1 || !c.founded()) {
        note(f.b,"Concept projects open after founding a Grand Prix One constructor.",{51,169,718,65});
        return;
    }
    const auto& innovation=c.campaign()["innovation"];
    const auto& lab=row(innovation["labs"],0);
    if (lab.is_null()) {
        note(f.b,"Enter the first season to open this constructor's concept office.",{51,169,718,65});
        return;
    }
    auto& s=f.state<InventionDesk>("works invention");
    if (visit(f).last.empty()) {
        s.target=lab["target"].get<int>();
        s.funding=lab["funding"].get<int>();
    }
    const bool available=!locked(f);
    const auto& job=lab["job"];
    const auto& concepts=lab["drafts"];
    const auto& patents=innovation["patents"];
    const auto& roster=lab["roster"];
    const std::array<std::string_view,4> views{"ORIGINAL CONCEPTS","RIVAL DESIGNS","RELEASED DRAWINGS","BULLETINS"};
    tabs(f,{51,156,1177,39},"invention-desk",views,s.view);
    if (s.view==3) {
        panel(f.b,{51,210,1177,437},"DESIGN OFFICE BULLETINS");
        const auto& bulletins=innovation["bulletins"];
        for (int i=0;i<std::min(9,int(bulletins.size()));++i)
            note(f.b,bulletins.at(bulletins.size()-i-1).as_string(),{69,258.f+39*i,1134,33});
        return;
    }
    cardTitle(f.b,{51,211,572,431},"CONSTRUCTOR RESEARCH",job.is_null()?"ENGINEERING OBJECTIVE":job["part"].as_string());
    if (job.is_null()) {
        tabs(f,{68,306,537,42},"invention-target",researchTargets,s.target);
        tabs(f,{68,362,537,42},"invention-funding",researchBudgets,s.funding);
        action(f,"new-invention-brief",{68,437,537,44},"REQUEST PROPOSALS",[&f,&s]{
            const int target=s.target,funding=s.funding;
            f.edit([target,funding](Book& book){factory::innovationBrief(book,target,funding);},"Current concept proposals filed.");
        },'N',available);
        stat(f.b,69,523,"FITTED DESIGN",lab["fitted"].get<int>()<0?"STANDARD":patents[lab["fitted"].get<int>()]["part"].as_string(),503);
    } else {
        stat(f.b,68,307,"AUTHOR",job["author"].as_string(),249);
        stat(f.b,349,307,"SOURCE",job["source"].as_string(),249);
        stat(f.b,68,381,"WORK COMPLETED",job["progress"].dump()+" / "+job["target"].dump(),258);
        f.b.meter({68,439,534,9},job["progress"].as_number()/job["target"].as_number());
        const auto remaining=c.rules().testingLimit-lab["testing"].get<int>();
        action(f,"bench-concept",{68,482,536,44},"BENCH EVALUATION    T   "+money(6),[&f]{
            save(f,"Use a bench allocation and "+money(6)+" to evaluate the active project?","EVALUATE",
                 [](Book& book){factory::testInnovation(book);},"Bench allocation used.");
        },'T',available && remaining>0 && c.available()>=6);
        note(f.b,std::to_string(std::max(0,remaining))+" bench allocations left this season.",{69,552,510,57});
    }
    panel(f.b,{640,211,588,431},views[s.view]);
    if (s.view==2) {
        const int count=int(roster.size());
        s.selected=std::clamp(s.selected,0,std::max(0,count-1));
        if (!count) {note(f.b,"No released drawings.",{655,260,556,63});return;}
        keyList(f,"patent-select",s.selected,count);
        const int first=std::max(0,s.selected-4);
        for (int i=first;i<std::min(first+5,count);++i) {
            const int id=roster[i].get<int>();
            const auto& part=patents[id];
            f.select("patent-"+std::to_string(id),{654,255.f+43*(i-first),560,39},upper(part["part"].as_string()),
                     0,s.selected==i,[&s,i]{s.selected=i;});
        }
        const int id=roster[s.selected].get<int>();
        const auto& actual=patents[id]["actual"];
        stat(f.b,655,504,"POWER",signedValue(actual["hp"].as_number(),0)+" hp",128);
        stat(f.b,790,504,"WEIGHT",signedValue(actual["kg"].as_number(),0)+" kg",133);
        stat(f.b,931,504,"GRIP",signedValue(actual["grip"].as_number()*.1)+"%",125);
        stat(f.b,1056,504,"WEAR",signedValue(actual["wear"].as_number(),0)+"%",133);
        const auto current=lab["fitted"].get<int>();
        action(f,"remove-patent",{654,571,560,45},"REVERT TO STANDARD",[&f]{
            f.edit([](Book& book){factory::installPatent(book,-1);},"Standard car restored.");
        },'R',available && current>=0);
        if (id!=current && available && c.available()>=12)
            f.primary("fit-invention",{736,683,293,52},"MANUFACTURE "+money(12),[&f,id]{
                save(f,"Build and fit the released drawing for "+money(12)+"?","MANUFACTURE",
                     [id](Book& book){factory::installPatent(book,id);},"Drawing fitted to the constructor's cars.");
            });
        return;
    }

    std::vector<std::string> options;
    if (s.view==0) {
        for (const auto& idea:concepts.as_array()) options.push_back(idea.as_string());
    } else {
        const auto teams=c.teams();
        for (int i=1;i<3;++i) f.select("rival-donor-"+std::to_string(i),Box{654,254,559,38}.column(i-1,2),
            upper(teams[size_t(i)]),0,s.donor==i,[&s,i]{s.donor=i;s.selected=0;});
        const auto& donor=innovation["labs"][s.donor];
        for (const auto& id:donor["roster"].as_array()) {
            const auto& published=patents[id.get<int>()];
            if (published["starts"].get<int>()>0) options.push_back(published["part"].as_string());
        }
        f.arrows("transfer-route",{654,310,559,42},std::string(factory::knowledgeRoutes[s.route]),
            [&s]{s.route=choice(s.route,-1,6);},[&s]{s.route=choice(s.route,1,6);},VK_LEFT,VK_RIGHT);
    }
    if (options.empty()) {
        note(f.b,s.view==0?"Request a concept brief to see proposals.":"The selected constructor has no race-proven drawing.",
             {656,s.view==0?264.f:369.f,558,62});
        return;
    }
    s.selected=std::clamp(s.selected,0,int(options.size())-1);
    keyList(f,"concept-select",s.selected,int(options.size()));
    const int first=std::max(0,s.selected-2);
    for (int i=first;i<std::min(first+3,int(options.size()));++i)
        f.select("innovation-concept"+std::to_string(i),{654,(s.view==0?254.f:366.f)+41*(i-first),559,37},
                 upper(options[size_t(i)]),0,i==s.selected,[&s,i]{s.selected=i;});
    const auto name=options[size_t(s.selected)];
    const auto route=s.view==1?std::optional(s.route):std::nullopt;
    const int donor=s.view==1?s.donor:-1;
    const auto quote=factory::innovationQuote(c,name,route,donor);
    const int cost=quote["cost"].get<int>();
    stat(f.b,655,500,"STARTING COST",money(cost),211);
    stat(f.b,866,500,"WORK REMAINING",std::to_string(quote["target"].get<int>()-quote["progress"].get<int>()),301);
    if (job.is_null() && available) {
        if (s.view==0) action(f,"discard-concept",{654,580,559,43},"DISCARD CONCEPT",[&f,name]{
            f.edit([name](Book& book){factory::discardConcept(book,name);},"Proposal replaced.");
        },'X');
        if (c.available()>=cost) f.primary("start-invention",{746,683,283,52},"REVIEW CONCEPT",[&f,name,route,donor,cost]{
            save(f,"Start "+name+" for "+money(cost)+"?","START PROJECT",[name,route,donor](Book& book){
                factory::startInnovation(book,name,route,donor);
            },"Concept development started.");
        });
    }
}
}
bool projectPage(Front& f) {
    if (f.page=="design-briefs") drawingBoard(f);
    else if (f.page=="inventions") inventionBoard(f);
    else return false;
    return true;
}
}
