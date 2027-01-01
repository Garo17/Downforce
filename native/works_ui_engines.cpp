#include "gl.hpp"
#include "works_ui_internal.hpp"

namespace df::ui::works {
namespace {

constexpr std::array<std::string_view,4> dynoModes{"SAVE","STANDARD","PUSH","QUALIFYING"};
constexpr std::array<std::string_view,3> slotNames{"PRACTICE","QUALIFYING","RACE"};
constexpr std::array<std::string_view,4> suppliersTabs{"CONTRACTS","FACTORY STOCK","UNIT LOG","GP1 PROGRAMME"};
constexpr std::array<std::string_view,3> labTabs{"DYNO BENCH","TEST LOG","SPECIFICATIONS"};
constexpr std::array<std::string_view,5> tuneNames{"CAM TIMING","COMPRESSION","FRICTION","MIXTURE","IGNITION"};
constexpr double dynoSeconds=6.;

struct SupplyDesk {
    int view=0,tier=0,bid=0,unit=0,log=0,offset=0,programme=0;
    bool rights=false;
};
struct DynoDesk {
    int tab=0,field=0,mode=1,unit=0,selected=-1,revision=0;
    bool calibration=false;
    EngineTune tune;
    double sweep=-1;
    DynoReport measured;
    std::shared_ptr<const EngineSound> voice;
    bool playing=false;
};

std::vector<factory::Supplier> offers(const Book& c,bool works) {
    std::vector<factory::Supplier> result;
    for (bool turbo:{false,true}) for (const auto& o:factory::suppliers(c.year(),turbo)) {
        if (o.works==works) result.push_back(o);
    }
    return result;
}
void engineTabs(Front& f,Box box,std::span<const std::string_view> tabsHere,int& tab) {
    tabs(f,box,"engine-panel",tabsHere,tab);
    if (f.page=="supply") section(f,"lab",{1034,101,193,41},"DYNO LAB  F9",VK_F9);
    else section(f,"supply",{1034,101,193,41},"SUPPLIERS  F8",VK_F8);
}

void supplyAgreement(Front& f,SupplyDesk& s) {
    auto& c=*career(f);
    const auto& docs=c.document();
    const auto supplier=factory::detail::contracted(docs,0);
    const auto choices=offers(c,s.tier!=0);
    const bool restricted=locked(f)||c.rounds()>0||supplier.has_value();
    if (choices.empty()) {
        note(f.b,"No offers match these regulations.",{51,187,642,62});
        return;
    }
    s.bid=std::clamp(s.bid,0,int(choices.size())-1);
    const auto o=choices[size_t(s.bid)];
    const auto hp=440+8*docs["designs"][0].value("engine",0);
    constexpr std::array<std::string_view,2> tiers{"CUSTOMER","WORKS"};
    tabs(f,{51,159,487,39},"supplier-tier",tiers,s.tier);
    shortcut(f,"customer-offers",VK_LEFT,[&s]{s.tier=0;});
    shortcut(f,"works-offers",VK_RIGHT,[&s]{s.tier=1;});
    keyList(f,"supplier-offer",s.bid,int(choices.size()));
    panel(f.b,{51,211,714,353},"SUPPLIER     /     FORMULA     /     WEAR     /     FEE");
    for (int i=0;i<int(choices.size());++i) {
        const auto& bid=choices[size_t(i)];
        f.select("bid"+std::to_string(i),{64,250.f+43*i,686,39},upper(bid.name)+"  "+std::string(bid.layout)+
            (bid.turbo?" TURBO":" N/A")+"     "+percent(bid.wear*100)+" WEAR    "+money(bid.fee),0,i==s.bid,[&s,i]{s.bid=i;});
    }
    const auto teams=c.teams();
    for (int i=0;i<3;++i) {
        const Box box=Box{51,578,714,74}.column(i,3,8);
        const auto contract=factory::detail::contracted(docs,i);
        f.b.panel(box);
        stat(f.b,box.x+10,box.y+12,teams[size_t(i)],contract?std::string(contract->name)+" / "+(contract->works?"WORKS":"CUSTOMER"):"STANDARD",box.w-20);
    }
    cardTitle(f.b,{784,159,444,493},o.works?"WORKS CONTRACT":"CUSTOMER CONTRACT",o.name);
    f.b.panel({799,233,413,111},dark);
    f.b.lattice({799,234,412,109},14,tint,.15f);
    const auto engine=engineGeometry(o.family);
    for (int cylinder=0;cylinder<engine.cylinders;++cylinder) {
        const int banks=engine.bankCount;
        const int bank=engine.banks[cylinder]%banks;
        const float x=823.f+390.f*(cylinder/banks)/std::max(1,(engine.cylinders-1)/banks+1);
        const float y=264.f+float(bank)*21;
        f.b.ellipse({x,y},9,7,teal);
        f.b.ellipse({x,y},5,4,line);
    }
    label(f.b,814,323,upper(o.layout)+(o.turbo?"    /    TURBO":"    /    ATMOSPHERIC"),381,white);
    stat(f.b,800,366,"PEAK POWER",fixed(hp*o.power,0)+" hp",196);
    stat(f.b,1009,366,"SEASON FEE",money(o.fee),191);
    stat(f.b,800,433,"ENGINE WEAR",percent(o.wear*100),196);
    stat(f.b,1009,433,"REPLACEMENT",money(o.price)+" / "+std::to_string(o.days)+" days",196);
    const auto& lab=child(docs,"engine_lab");
    const bool revised=lab.contains("build") || !child(lab,"proofs").empty();
    note(f.b,supplier?"Signed for this season with "+std::string(supplier->name)+".":
        c.rounds()?"Standard supply for this season. Contracts reopen in winter.":
        revised?"The approved dyno specification fixes the supplier until winter.":
        "The agreement covers both works cars for the whole season.",{799,519,402,87});
    if (!restricted && !revised && c.available()>=o.fee)
        f.primary("review-supplier",{757,682,269,52},"REVIEW DEAL",[&f,&s,o]{
            f.confirm("Sign both cars for a season with "+std::string(o.name)+" "+std::string(o.layout)+
                      " for "+money(o.fee)+"?","SIGN CONTRACT",[&f,&s,o]{
                f.edit([o](Book& book){factory::signSupplier(book,o.key);},"Engine contract signed.");
                s.view=1;
            });
        });
}

void engineStock(Front& f,SupplyDesk& s) {
    auto& c=*career(f);
    const auto& stock=c.season()["engine_stock"];
    const auto& pool=stock["pool"];
    const auto car=s.unit/3,slot=s.unit%3;
    const auto unit=pool["units"][car][slot];
    const auto serial=unit["serial"].as_string();
    const auto supplier=factory::detail::contracted(c.document(),0);
    const auto day=stock["day"].get<int>();
    const auto findOrder=[&](const std::string& candidate)->Json {
        for (const auto& job:stock["jobs"].as_array())
            if (job["serial"].as_string()==candidate) return job;
        return {};
    };
    const auto status=[&](const Json& chosen,int i,int j){
        if (const auto job=findOrder(chosen["serial"].as_string());!job.is_null())
            return upper(job["kind"].as_string())+" "+std::to_string(job["due"].get<int>());
        if (!factory::detail::engineFailure(chosen).empty()) return std::string("FAILED");
        return i!=pool["fitted"][j].get<int>() ? std::string("SPARE"):std::string("FITTED");
    };
    panel(f.b,{51,158,714,469},"SEASON INVENTORY    /    DAY "+digits(day,3));
    keyList(f,"inventory-unit",s.unit,6);
    for (int i=0;i<6;++i) {
        const auto& item=pool["units"][i/3][i%3];
        const auto condition=1.-factory::detail::readUnit(item).severity();
        f.select("inventory-unit"+std::to_string(i),{65,207.f+53*i,686,45},item["serial"].as_string()+
                 "     "+std::string(slotNames[i%3])+"     "+percent(condition*100)+"     "+status(item,i%3,i/3),
                 0,s.unit==i,[&s,i]{s.unit=i;});
    }
    note(f.b,"Both cars carry separate practice, qualifying and race engines. Use the log to inspect a unit's mileage and work history.",
         {67,561,673,51});
    cardTitle(f.b,{784,158,444,469},std::string(slotNames[slot])+"    /    CAR "+carNumber(car),serial);
    const auto state=factory::detail::readUnit(unit);
    stat(f.b,800,253,"CONDITION",percent((1-state.severity())*100),189);
    stat(f.b,1009,253,"DISTANCE",fixed(state.life.kilometres,1)+" km",187);
    stat(f.b,800,311,"SPECIFICATION",std::string(1,char('A'+unit.value("revision",0))),191);
    stat(f.b,1009,311,"STATUS",status(unit,slot,car),184);
    const bool available=!locked(f) && (supplier || c.rounds()>0) && findOrder(serial).is_null();
    for (int i=0;i<2;++i) {
        const auto kind=i?"Replace":"Rebuild";
        const int cost=i?(supplier?supplier->price:15):(supplier && supplier->works?5:7);
        const int days=i?(supplier?supplier->days:14):(supplier && supplier->works?7:10);
        action(f,"factory-engine-order"+std::to_string(i),{800,383.f+44*i,412,37},
               upper(kind)+"    /    "+money(cost)+"    /    "+std::to_string(days)+" DAYS",[&f,car,slot,kind,serial,cost,day,days]{
            save(f,std::string(kind)+" "+serial+" for "+money(cost)+"? Delivery on day "+std::to_string(day+days)+".","PLACE ORDER",
                 [car,slot,kind](Book& book){factory::orderEngine(book,car,slot,kind);},"Factory engine order placed.");
        },i?'N':'R',available && c.available()>=cost && day+days<=factory::dayAt(12) &&
            (i || (slot!=pool["fitted"][car].get<int>() && state.severity()>0)));
    }
    label(f.b,800,490,"EXCHANGE WITH CAR "+carNumber(1-car),393);
    for (int i=0;i<3;++i) {
        const auto& target=pool["units"][1-car][i];
        const auto dest=target["serial"].as_string();
        action(f,"engine-exchange"+std::to_string(i),Box{800,515,412,38}.column(i,3),dest,[&f,car,slot,i,serial,dest]{
            save(f,"Exchange "+serial+" with "+dest+"?","EXCHANGE",
                [car,slot,i](Book& book){factory::exchangeEngines(book,car,slot,i);},"Sister cars exchanged engines.");
        },'1'+i,available && findOrder(dest).is_null());
    }
    if (!available) note(f.b,"Factory work opens after signing a supplier or running round one.",{801,575,397,42});
    action(f,"open-unit-log",{233,689,222,42},"UNIT LOG   L",[&s]{s.view=2;s.log=s.unit;s.offset=0;},'L');
}

void stockLog(Front& f,SupplyDesk& s) {
    const auto& stock=career(f)->season()["engine_stock"];
    const auto& units=stock["pool"]["units"];
    std::vector<Json> log;
    for (int i=0;i<6;++i) log.push_back(units[i/3][i%3]);
    const auto& retired=stock["retired"].as_array();
    for (auto item=retired.rbegin();item!=retired.rend();++item)
        if (item->value("serial","").starts_with("07") || item->value("serial","").starts_with("08")) log.push_back(*item);
    s.log=std::clamp(s.log,0,int(log.size())-1);
    const auto& unit=log[size_t(s.log)];
    const auto& history=unit["history"];
    const auto serial=unit["serial"].as_string();
    f.arrows("engine-log-nav",{51,157,714,44},serial+(s.log>=6?"    /    RETIRED":"    /    ACTIVE UNIT"),
        [&s,count=int(log.size())]{s.log=choice(s.log,-1,count);s.offset=0;},
        [&s,count=int(log.size())]{s.log=choice(s.log,1,count);s.offset=0;},VK_LEFT,VK_RIGHT);
    panel(f.b,{51,214,714,423},"SERVICE & RACE HISTORY");
    if (history.empty()) note(f.b,"This engine has no recorded events.",{69,268,676,64});
    else {
        int first=std::max(0,int(history.size())-1-s.offset);
        for (int i=first;i>=0 && i>first-8;--i) {
            float y=261.f+43*(first-i);
            f.b.label(69,y,history[i].as_string(),13,ink,Face::mono,679);
            f.b.rect({69,y+22,678,1},line);
        }
        shortcut(f,"engine-log-older",VK_DOWN,[&s,last=std::max(0,int(history.size())-8)]{s.offset=std::min(last,s.offset+8);});
        shortcut(f,"engine-log-newer",VK_UP,[&s]{s.offset=std::max(0,s.offset-8);});
    }
    cardTitle(f.b,{784,157,444,480},"COMPONENT WEAR",serial);
    const auto& internals=unit["internals"]["wear"].as_object();
    int i=0;
    for (const auto& [part,level]:internals) {
        const float y=254.f+46*i++;
        label(f.b,801,y,upper(part),161);
        f.b.meter({963,y+2,174,8},level.as_number(),level.as_number()>.65?red:teal,tint);
        f.b.label(1210,y,percent(level.as_number()*100),11,ink,Face::mono,62,Align::right);
    }
    stat(f.b,800,561,"DISTANCE",fixed(unit["km"].as_number(),1)+" km");
}
void engineProgramme(Front& f,SupplyDesk& s) {
    auto& c=*career(f);
    const auto& programme=c.campaign()["motors"];
    const auto mode=programme["mode"].as_string();
    constexpr std::array<std::string_view,4> choices{"Buy","Lease","Works","In-house"};
    cardTitle(f.b,{51,155,689,486},"POWER UNIT PROGRAMME",mode);
    cardTitle(f.b,{758,155,470,486},"TEAM ENGINE CONTRACTS","CONTRACT LEDGER");
    const auto& log=programme["contracts"];
    for (int i=0;i<std::min(7,int(log.size()));++i)
        note(f.b,log[size_t(log.size()-i-1)].as_string(),{776,242.f+i*49,435,43});
    if (log.empty()) note(f.b,"No engine programmes signed.",{777,250,434,65});
    if (mode=="In-house") {
        const int level=programme["development"].get<int>(),cost=18+3*level;
        stat(f.b,69,242,"ENGINE SERIES",std::to_string(level+1));
        stat(f.b,282,242,"DEVELOPMENT",std::to_string(level)+" / 8",190);
        stat(f.b,496,242,"NEXT STEP",money(cost));
        action(f,"develop-own-engine",{69,318,640,45},"DEVELOP IN-HOUSE ENGINE",[&f,cost]{
            save(f,"Develop the next engine series for "+money(cost)+"?","DEVELOP",
                 [](Book& book){factory::developMotor(book);},"Engine division updated.");
        },'D',level<8 && c.available()>=cost && !locked(f));
        const auto teams=c.teams();
        for (int i=1;i<3;++i) action(f,"supply-rival"+std::to_string(i),Box{69,391,640,48}.column(i-1,2),
            "SUPPLY "+upper(teams[size_t(i)]),[&f,i]{
                save(f,"Supply a customer's cars with the works engine this year?","SUPPLY",
                     [i](Book& book){factory::supplyMotor(book,i);},"Customer engine supply signed.");
            },0,programme["customer"].get<int>()<0 && c.rounds()==0 && !locked(f));
        return;
    }
    if (mode!="Standard") {
        stat(f.b,70,244,"SIGNED PROGRAMME",mode);
        stat(f.b,282,244,"CONTRIBUTION",money(programme["contribution"].get<int>()),205);
        note(f.b,"The current engine programme runs to the end of the season.",{70,323,639,72});
        return;
    }
    const auto bids=offers(c,false);
    tabs(f,{67,243,656,41},"programme-type",choices,s.programme,'1');
    if (bids.empty() && s.programme!=3) return;
    const int selected=bids.empty()?0:std::min(s.bid,int(bids.size())-1);
    const auto available=s.programme==3?std::string():bids.at(size_t(selected)).key;
    const auto name=choices[s.programme];
    if (s.programme!=3) f.arrows("programme-supplier",{67,304,656,45},std::string(bids[size_t(selected)].name),
        [&s,selected,count=int(bids.size())]{s.bid=choice(selected,-1,count);},
        [&s,selected,count=int(bids.size())]{s.bid=choice(selected,1,count);},VK_LEFT,VK_RIGHT);
    if (s.programme==2)
        action(f,"motor-rights",{67,367,656,37},s.rights?"ENGINE BRANDING RIGHTS OFFERED":"OFFER ENGINE BRANDING RIGHTS",
               [&s]{s.rights=!s.rights;},'S');
    const bool rights=s.programme==2 && s.rights;
    const auto cost=factory::motorPrice(c,name,available,rights);
    stat(f.b,70,437,"PROGRAMME CONTRIBUTION",money(cost),285);
    note(f.b,"A leased unit reduces wear. A works deal can include advertising space. In-house development is funded by the constructor.",
         {70,518,631,83});
    if (!locked(f) && c.rounds()==0 && c.available()>=cost)
        f.primary("motor-approve",{741,682,287,52},"REVIEW PROGRAMME",[&f,name,available,rights,cost]{
            save(f,"Commission a "+std::string(name)+" power-unit programme for "+money(cost)+"?","APPROVE",
                 [name,available,rights](Book& book){factory::commissionMotor(book,name,available,rights);},"Power unit programme signed.");
        });
}

void supplyBoard(Front& f) {
    const auto& c=*career(f);
    auto& s=f.state<SupplyDesk>("works supply");
    if (visit(f).last.empty()) {
        s=SupplyDesk{};
        if (const auto supply=factory::detail::contracted(c.document(),0);supply || c.rounds()>0) s.view=1;
    }
    const int count=c.mode()==Mode::GP1?4:3;
    s.view=std::clamp(s.view,0,count-1);
    base(f,"ENGINE SUPPLY","POWERTRAIN");
    engineTabs(f,{51,101,970,41},std::span(suppliersTabs).first(size_t(count)),s.view);
    shortcut(f,"supply-tab",VK_F8,[&s,count]{s.view=choice(s.view,1,count);});
    if (s.view==0) supplyAgreement(f,s);
    else if (s.view==1) engineStock(f,s);
    else if (s.view==2) stockLog(f,s);
    else engineProgramme(f,s);
    leave(f);
}

EngineTune decodeTune(const Json& tune) {
    return {tune.value("cam",0),tune.value("compression",0),tune.value("friction",0),
            tune.value("mixture",0),tune.value("ignition",0)};
}
constexpr std::array tuneFields{&EngineTune::cam,&EngineTune::compression,&EngineTune::friction,&EngineTune::mixture,&EngineTune::ignition};

DynoReport pull(const Book& c,const Json& test) {
    const auto fitted=factory::detail::powertrain(c.rules().year,0,440.+8*test.value("engine",0),
                                                test.value("turbo",false),child(test,"supplier"));
    return runDyno(fitted,decodeTune(test["tune"]),test.value("mode",1),(1-.07*test.value("reliability",0))*fitted.supplierWear);
}
std::string revision(int id) {return "SPEC "+std::string(1,char('A'+id));}
std::string warning(DynoWarning value) {
    switch (value) {
    case DynoWarning::temperatureLimit:return "TEMPERATURE LIMIT";
    case DynoWarning::knockLimit:return "KNOCK LIMIT";
    case DynoWarning::torqueLimit:return "TORQUE LIMIT";
    default:return "PASSED";
    }
}
void dynoGraph(Board& b,Box box,const DynoReport& report,const DynoReport& reference,bool limited,int count=25) {
    std::array<double,25> hp{},standard{},rpm{};
    for (int i=0;i<int(hp.size());++i) {
        hp[i]=report.points[i].horsepower;standard[i]=reference.points[i].horsepower;
        rpm[i]=report.points[i].rpm;
    }
    chart(b,box,"DYNO PULL    /    HORSEPOWER AT RPM",standard,std::span(hp).first(size_t(count)),0,
          "STANDARD","CANDIDATE",rpm);
    if (limited) {
        const auto& now=report.points[size_t(count-1)];
        b.label(box.right()-16,box.y+14,digits(now.rpm,4)+" RPM",14,gold,Face::mono,145,Align::right);
    }
}
void testRecordList(Front& f,DynoDesk& s,const Json& tests) {
    panel(f.b,{51,159,428,471},"TEST REGISTER");
    if (tests.empty()) {note(f.b,"No dyno tests yet.",{65,207,400,42});return;}
    s.selected=std::clamp(s.selected,0,int(tests.size())-1);
    keyList(f,"test-log-record",s.selected,int(tests.size()));
    const int first=std::max(0,std::min(s.selected-7,int(tests.size())-9));
    for (int i=first;i<std::min(int(tests.size()),first+9);++i) {
        const auto& test=tests[size_t(i)];
        const float y=204.f+43*(i-first);
        f.select("test-log-"+std::to_string(i),{64,y,401,39},
                 digits(i+1)+"    R"+digits(test["round"].get<int>())+"    "+std::string(dynoModes[test["mode"].get<int>()]),
                 0,s.selected==i,[&s,i]{s.selected=i;});
    }
}
void engineSpecs(Front& f,DynoDesk& s,const Json& lab) {
    auto& c=*career(f);
    const auto& stock=c.season()["engine_stock"]["pool"];
    const auto& proofs=child(lab,"proofs");
    const int count=int(proofs.size())+1;
    s.revision=std::clamp(s.revision,0,count-1);
    panel(f.b,{51,159,548,476},"SEASON ENGINES");
    keyList(f,"dyno-slot",s.unit,6);
    for (int i=0;i<6;++i) {
        const auto& unit=stock["units"][i/3][i%3];
        f.select("spec-unit"+std::to_string(i),{65,206.f+49*i,518,41},unit["serial"].as_string()+"    "+
            std::string(slotNames[i%3])+"    "+revision(unit.value("revision",0)),0,s.unit==i,[&s,i]{s.unit=i;});
    }
    cardTitle(f.b,{618,159,610,476},"ENGINE DRAWINGS",revision(s.revision));
    for (int i=0;i<count;++i)
        f.select("engine-proof"+std::to_string(i),Box{634,249,577,41}.column(i,count,5),revision(i),'1'+i,
                 s.revision==i,[&s,i]{s.revision=i;});
    const auto fitted=s.revision?pull(c,proofs.at(size_t(s.revision-1))):factory::referenceDyno(c);
    dynoGraph(f.b,{635,312,575,253},fitted,factory::referenceDyno(c),false);
    const auto& order=child(lab,"build");
    if (!order.is_null()) note(f.b,"Production order due for round "+digits(order["due"].get<int>()+1)+".",{635,583,559,39});
    const auto& unit=stock["units"][s.unit/3][s.unit%3];
    if (!locked(f) && c.available()>=2 && unit.value("revision",0)!=s.revision)
        f.primary("fit-proof",{741,682,285,52},"FIT "+revision(s.revision),[&f,rev=s.revision,slot=s.unit,serial=unit["serial"].as_string()]{
            save(f,"Fit "+revision(rev)+" to "+serial+" for "+money(2)+"?","FIT",
                 [rev,slot](Book& book){factory::fitRevision(book,slot/3,slot%3,rev);},"Released engine specification fitted.");
        });
}
void laboratory(Front& f) {
    auto& c=*career(f);
    auto& s=f.state<DynoDesk>("works engine lab");
    const auto& lab=child(c.document(),"engine_lab");
    const auto& tests=child(lab,"tests");
    if (visit(f).last.empty()) {
        s=DynoDesk{};
        s.selected=int(tests.size())-1;
        s.revision=int(child(lab,"proofs").size());
    }
    const bool sweeping=s.sweep>=0 && f.seconds<s.sweep+dynoSeconds && s.selected>=0;
    base(f,"ENGINE DEVELOPMENT LAB","DYNO");
    engineTabs(f,{51,101,970,41},labTabs,s.tab);
    shortcut(f,"dyno-tabs",'L',[&s]{s.tab=choice(s.tab,1,3);});
    leave(f);
    if (s.tab==2) {engineSpecs(f,s,lab);return;}
    auto test=row(tests,s.selected);
    const auto savedTune=test.is_null()?EngineTune{}:decodeTune(test["tune"]);
    auto matches=[&] {
        if (test.is_null() || test["mode"].get<int>()!=s.mode) return false;
        for (auto member:tuneFields) if (savedTune.*member!=s.tune.*member) return false;
        return true;
    };
    const bool result=!test.is_null() && (s.tab==1 || matches());
    if (s.tab==1) testRecordList(f,s,tests);
    else {
        panel(f.b,{51,159,428,471},s.calibration?"COMBUSTION CALIBRATION":"PROTOTYPE HARDWARE");
        action(f,"dyno-calibration",{66,202,398,39},s.calibration?"HARDWARE   C":"CALIBRATION   C",
               [&s]{s.calibration=!s.calibration;s.field=s.calibration?3:0;},'C',!sweeping);
        const int first=s.calibration?3:0,count=s.calibration?2:3;
        if (s.field<first || s.field>=first+count) s.field=first;
        if (!sweeping) {
            shortcut(f,"dyno-field-prev",VK_UP,[&s,first,count]{s.field=first+choice(s.field-first,-1,count);});
            shortcut(f,"dyno-field-next",VK_DOWN,[&s,first,count]{s.field=first+choice(s.field-first,1,count);});
        }
        for (int i=first;i<first+count;++i) {
            const float y=264.f+(i-first)*68;
            const auto member=tuneFields[i];
            const int value=s.tune.*member;
            f.select("dyno-field-"+std::to_string(i),{66,y,180,40},std::string(tuneNames[i]),0,s.field==i,[&s,i]{s.field=i;});
            const auto update=[&s,member](int sign){s.tune.*member=std::clamp(s.tune.*member+sign,-2,2);};
            if (!sweeping) f.arrows("dyno-adjust-"+std::to_string(i),{258,y,206,40},signedValue(value,0),
                [update]{update(-1);},[update]{update(1);},i==s.field?VK_LEFT:0,i==s.field?VK_RIGHT:0);
        }
        if (!sweeping) tabs(f,{66,488,398,37},"dyno-mode",dynoModes,s.mode,'1');
        note(f.b,"Tune increments represent the works calibration steps. Compare a measured pull before ordering a revision.",
             {67,546,390,73});
    }
    const auto baseline=factory::referenceDyno(c,result?test["mode"].get<int>():s.mode);
    auto report=result?pull(c,test):baseline;
    const int count=sweeping?std::clamp(int((f.seconds-s.sweep)/dynoSeconds*25)+1,1,25):25;
    dynoGraph(f.b,{494,159,734,330},report,baseline,sweeping,count);
    const auto peak=sweeping?report.points[size_t(count-1)]:report.peakPower();
    f.b.panel({494,501,734,129});
    stat(f.b,511,518,sweeping?"CURRENT POWER":"PEAK POWER",fixed(peak.horsepower,1)+" hp",156);
    stat(f.b,682,518,"RPM",digits(peak.rpm,4),153);
    stat(f.b,838,518,"PEAK TORQUE",fixed(report.peakTorque().newtonMetres,0)+" Nm",163);
    stat(f.b,1032,518,"LIMIT",result?warning(report.warning):"REFERENCE",174,report.warning==DynoWarning::none?teal:red);
    if (result) note(f.b,"Change versus standard  "+signedValue(peak.horsepower-baseline.peakPower().horsepower,1)+" hp    /    Wear index  "+
                       fixed(report.wear,2),{512,583,691,37});
    if (sweeping) {
        action(f,"finish-sweep",{767,682,263,53},"FINISH PULL   SPACE",[&s]{s.sweep=-1;},VK_SPACE);
        return;
    }
    const bool change=s.tune.cam || s.tune.compression || s.tune.friction || s.tune.mixture || s.tune.ignition;
    if (s.tab==0 && !locked(f) && c.available()>=1)
        action(f,"dyno-test",{236,688,191,43},result?"REPEAT PULL   T":"RUN DYNO   T",[&f,&s,tune=s.tune,mode=s.mode]{
            f.confirm("Book a dyno pull in "+std::string(dynoModes[mode])+" for "+money(1)+"?","RUN DYNO",
                [&f,&s,tune,mode]{
                    std::size_t index=0;
                    f.edit([&](Book& book){
                        const auto measurement=factory::testEngine(book,tune,mode);
                        index=measurement.first;
                        s.measured=measurement.second;
                    });
                    const auto& document=f.book->document();
                    const auto spec=factory::detail::powertrain(f.book->rules().year,0,
                        440.+8*document["designs"][0].value("engine",0),document.value("turbo",false),
                        row(child(document,"suppliers"),0));
                    s.voice=makeEngineSound(spec.engine);
                    s.selected=int(index);s.sweep=f.seconds;
                });
        },result?'T':VK_RETURN);
    const bool release=result && test["mode"].get<int>()>0 && report.warning==DynoWarning::none;
    bool novel=false;
    for (auto member:tuneFields) novel=novel || savedTune.*member!=0;
    if (release && novel && !locked(f) && !lab.contains("build") && child(lab,"proofs").size()<5) {
        const auto contract=factory::detail::contracted(c.document(),0);
        const int fee=16+4*(std::abs(savedTune.cam)+std::abs(savedTune.compression)+std::abs(savedTune.friction)
                          +std::abs(savedTune.mixture)+std::abs(savedTune.ignition))-((contract&&contract->works)?4:0);
        if (c.available()>=fee) f.primary("release-engine",{726,681,307,54},"REVIEW PRODUCTION",[&f,&s,fee,index=s.selected]{
            f.confirm("Release this engine revision for "+money(fee)+"?","PRODUCE",[&f,&s,index]{
                f.edit([index](Book& book){factory::commissionEngine(book,size_t(index));},"Production order filed.");
                s.tab=2;s.revision=int(child(child(f.book->document(),"engine_lab"),"proofs").size());
            });
        });
    }
    if (s.tab==1 && result) action(f,"copy-dyno",{236,688,227,43},"EDIT CALIBRATION   E",
            [&s,savedTune,mode=test["mode"].get<int>()]{s.tune=savedTune;s.mode=mode;s.tab=0;},'E');
    if (s.tab==0 && change) action(f,"reset-dyno",{438,688,173,43},"RESET   R",[&s]{s.tune={};s.mode=1;},'R');
}
}

bool enginePage(Front& f) {
    if (f.page=="supply") supplyBoard(f);
    else if (f.page=="lab") laboratory(f);
    else return false;
    return true;
}

void dynoUpdate(Front& f) {
    auto found=f.states.find("works engine lab");
    if (found==f.states.end()) return;
    auto& s=std::any_cast<DynoDesk&>(found->second);
    const auto time=f.seconds-s.sweep;
    if (f.page!="lab" || f.busy() || !f.error.empty() || f.muted || !f.output ||
        s.sweep<0 || time>=dynoSeconds || !s.voice) {
        if (s.playing) f.silence();
        s.playing=false;
        return;
    }
    const int index=std::clamp(int(time/dynoSeconds*s.measured.points.size()),0,int(s.measured.points.size())-1);
    const auto& point=s.measured.points[size_t(index)];
    AudioFrame frame;
    frame.count=1;frame.paused=false;
    auto& motor=frame.motors[0];
    motor.rpm=point.rpm;motor.gas=.9;motor.gain=.45;motor.profile=s.voice;
    motor.boost=point.boost;motor.turbineRpm=point.boost*36000.;
    f.output->update(std::move(frame));
    s.playing=true;
}
}
