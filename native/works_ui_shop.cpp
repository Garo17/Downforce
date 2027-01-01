#include "gl.hpp"
#include "works_ui_internal.hpp"

namespace df::ui::works {
namespace {

constexpr std::array<std::string_view,3> development{"engine","chassis","reliability"};
constexpr std::array<std::string_view,3> developmentNames{"POWERTRAIN","CHASSIS","RELIABILITY"};
constexpr std::array<std::string_view,3> methods{"standard","fast","twin"};
constexpr std::array<std::string_view,3> methodNames{"STANDARD","FAST TRACK","TWIN STEP"};
constexpr std::array<std::string_view,4> materials{"Riveted alloy","Honeycomb","Glass fibre","Carbon fibre"};
constexpr std::array<std::string_view,3> layups{"Light","Balanced","Reinforced"};

void departmentLinks(Front& f,Box box) {
    const std::array<std::string_view,6> pages{"works","factory","parts","materials","research","wings"};
    const std::array<std::string_view,6> titles{"DEVELOPMENT","FACTORY V","PARTS F7","MATERIALS F6","RESEARCH R","WINGS W"};
    const std::array<int,6> keys{0,'V',VK_F7,VK_F6,'R','W'};
    for (int i=0;i<int(pages.size());++i) {
        auto id=std::string(pages[i]);
        if (f.page==id) f.button({id,std::string(titles[i]),0,Style::selected},box.column(i,6));
        else section(f,id,box.column(i,6),std::string(titles[i]),keys[i]);
    }
}
void worksBoard(Front& f) {
    auto& c=*career(f);
    auto& part=f.state<int>("works development part");
    auto& method=f.state<int>("works development method");
    const auto& d=c.document();
    const auto& design=d["designs"][0];
    bool proposal=f.page=="proposal";
    base(f,proposal?"DEVELOPMENT PROPOSAL":"CAR DEVELOPMENT","DESIGN OFFICE");
    departmentLinks(f,{51,99,1177,40});
    if (!proposal) {
        for (int i=0;i<3;++i) {
            const Box box=Box{51,156,1177,301}.column(i,3,14);
            const auto name=development[i];
            cardTitle(f.b,box,"WORKS DESIGN  /  BOTH CARS",developmentNames[i]);
            const auto rank=design[name].get<int>();
            const int due=factory::readyRound(c,name);
            const std::array value{std::to_string(440+8*rank)+" hp",std::to_string(600-4*rank)+" kg",percent(100-7*rank)};
            stat(f.b,box.x+18,box.y+97,std::array{"ENGINE OUTPUT","DRY MASS","STANDARD WEAR"}[i],value[i],212);
            stat(f.b,box.x+232,box.y+97,"LEVEL",std::to_string(rank)+" / 8",115);
            f.b.meter({box.x+18,box.y+151,box.w-36,7},rank/8.);
            const auto plan=factory::developmentPlan(c,name,methods[0]);
            note(f.b,due?"Scheduled for round "+digits(due)+".":plan.issue.empty()?plan.forecast+"    /    "+money(plan.cost):plan.issue,
                 {box.x+18,box.y+180,box.w-36,57});
            action(f,"development-"+std::to_string(i),{box.x+17,box.bottom()-57,box.w-34,40},"REVIEW DEVELOPMENT",
                   [&f,&part,&method,i]{part=i;method=0;f.go("proposal");},'1'+i);
        }
        const auto& jobs=d["factory"]["jobs"];
        panel(f.b,{51,471,1177,117},"FACTORY SCHEDULE");
        if (jobs.empty()) note(f.b,"No open work orders.",{67,516,1032,34});
        else {
            float x=65;
            for (const auto& job:jobs.as_array()) {
                const auto name=job["part"].as_string();
                stat(f.b,x,518,upper(readable(name)),"R"+digits(factory::readyRound(c,name)),211);
                x+=228;
                if (x>1020) break;
            }
        }
        if (c.mode()==Mode::GP1) {
            section(f,"design-briefs",{51,610,237,39},"DRAWING OFFICE");
            section(f,"inventions",{301,610,237,39},"CONCEPT RESEARCH");
        }
        leave(f);
        return;
    }
    const auto partName=development.at(size_t(part)), methodName=methods.at(size_t(method));
    const auto plan=factory::developmentPlan(c,partName,methodName);
    cardTitle(f.b,{51,157,704,434},"BOTH WORKS CARS",developmentNames[part]);
    const auto level=design[partName].get<int>();
    const int step=method==2?2:1;
    const auto before=std::array{std::to_string(440+8*level)+" hp",std::to_string(600-4*level)+" kg",percent(100-7*level)};
    const auto after=std::array{std::to_string(440+8*(level+step))+" hp",std::to_string(600-4*(level+step))+" kg",percent(100-7*(level+step))};
    tabs(f,{68,247,667,43},"upgrade-method",methodNames,method,'1');
    stat(f.b,68,323,"CURRENT",before[part],196);
    stat(f.b,269,323,"TARGET",after[part],196);
    stat(f.b,469,323,"COST",money(plan.cost),196);
    stat(f.b,68,395,"DELIVERY",plan.forecast,279);
    stat(f.b,370,395,"ENGINEERING PAYROLL",money(plan.annual)+" / yr",282);
    note(f.b,plan.issue.empty()?"Approval charges the team and opens the factory work order.":plan.issue,{69,502,653,60},plan.issue.empty()?dim:red);
    cardTitle(f.b,{774,157,453,434},"WORKS ENGINEERING","RELEASE PLAN");
    note(f.b,"Standard prioritises cost. Fast track buys an earlier delivery when the workforce can meet the deadline. Twin step develops two levels in one project.",
         {792,245,408,119});
    for (int i=0;i<2;++i) {
        const Box box{792,336.f+113*i,413,100};
        f.b.panel(box,field);f.b.lattice(box,15,teal,.15f);
        Plate plate{7+i,liveries.at(d["paint"].get<size_t>())};
        plate.yaw=0;
        carPlan(f.b,{box.cx(),box.cy()},38,plate);
    }
    leave(f,"works");
    if (plan.issue.empty())
        f.primary("develop-approve",{708,685,316,51},"APPROVE "+money(plan.cost),[&f,partName,methodName]{
            f.edit([partName,methodName](Book& book){factory::develop(book,partName,methodName);},"Development order approved.");
            f.go("works");
        });
}

struct FactoryDesk {
    bool facilities=false;
    int department=0,facility=0,grade=0,target=1,operation=0;
};
void factoryBoard(Front& f) {
    auto& c=*career(f);
    auto& a=f.state<FactoryDesk>("works factory");
    const auto& d=c.document()["factory"];
    base(f,"FACTORY","PRODUCTION");
    departmentLinks(f,{51,99,1177,40});
    f.select("workers",{51,157,284,41},"DEPARTMENTS",0,!a.facilities,[&a]{a.facilities=false;});
    f.select("facilities",{345,157,284,41},"FACILITIES   N",'N',a.facilities,[&a]{a.facilities=true;});
    shortcut(f,"change-factory-tab",'D',[&a]{a.facilities=!a.facilities;});
    const int count=a.facilities?7:5;
    auto& selected=a.facilities?a.facility:a.department;
    keyList(f,"factory-item",selected,count);
    panel(f.b,{51,211,578,418},a.facilities?"FACILITY REGISTER":"STAFF REGISTER");
    for (int i=0;i<count;++i) {
        const float y=255.f+48*i;
        const auto name=a.facilities ? factory::facilities[i]:factory::departments[i];
        auto summary=a.facilities?"LEVEL "+d["levels"][i].dump():
            std::to_string(factory::rate(c,i))+" WORK / ROUND";
        f.select("factory-list"+std::to_string(i),{64,y,549,42},upper(name)+"    /    "+summary,'1'+i,selected==i,
                 [&selected,i]{selected=i;});
    }
    const auto kind=a.facilities?factory::Workforce::upgrade:std::array{factory::Workforce::hire,factory::Workforce::dismiss,factory::Workforce::move}[a.operation];
    const auto plan=factory::workforcePlan(c,kind,selected,a.grade,a.target);
    cardTitle(f.b,{650,157,578,472},a.facilities?"FACTORY EQUIPMENT":"WORKFORCE PLANNING",
              a.facilities?factory::facilities[selected]:factory::departments[selected]);
    if (!a.facilities) {
        const auto& office=d["teams"][selected];
        const auto assigned=office["staff"];
        stat(f.b,668,249,"JUNIOR / ENGINEER / SENIOR",
             assigned[0].dump()+"  /  "+assigned[1].dump()+"  /  "+assigned[2].dump(),243);
        stat(f.b,935,249,"MORALE",percent(office["morale"].as_number()),102);
        stat(f.b,1069,249,"FATIGUE",percent(office["fatigue"].as_number()),102);
        constexpr std::array<std::string_view,3> grade{"JUNIOR","ENGINEER","SENIOR"};
        constexpr std::array<std::string_view,3> operation{"HIRE","DISMISS","TRANSFER"};
        tabs(f,{668,306,541,39},"grade",grade,a.grade);
        shortcut(f,"grade-prev",VK_LEFT,[&a]{a.grade=choice(a.grade,-1,3);});
        shortcut(f,"grade-next",VK_RIGHT,[&a]{a.grade=choice(a.grade,1,3);});
        tabs(f,{668,355,541,39},"operation",operation,a.operation);
        for (int i=0;i<3;++i) shortcut(f,"factory-operation"+std::to_string(i),std::array{'H','X','M'}[i],[&a,i]{a.operation=i;});
        if (a.operation==2) f.arrows("transfer-department",{668,407,542,37},std::string(factory::departments[a.target]),
            [&a]{a.target=choice(a.target,-1,5);},[&a]{a.target=choice(a.target,1,5);},VK_OEM_4,VK_OEM_6);
    } else {
        stat(f.b,668,249,"CURRENT LEVEL",d["levels"][selected].dump());
        if (selected==4) stat(f.b,873,249,"TUNNEL SLOTS LEFT",std::to_string(factory::tunnelSlots(c)),206);
        note(f.b,"Factory facilities improve output, machining tolerances and testing capacity. Expansion changes the season's payroll reserves.",
             {668,317,505,98});
    }
    stat(f.b,668,468,"QUOTE",money(plan.cost));
    stat(f.b,859,468,"ANNUAL COST",money(plan.annual)+" / yr",235);
    note(f.b,plan.issue.empty()?plan.detail:plan.issue,{669,534,529,42},plan.issue.empty()?dim:red);
    if (!plan.forecast.empty()) note(f.b,plan.forecast,{669,581,529,42});
    leave(f);
    if (plan.issue.empty()) f.primary("review-workforce",{744,683,283,53},"REVIEW ORDER",
        [&f,plan,kind,selected,grade=a.grade,target=a.target]{
        save(f,plan.title+" / "+plan.detail+" for "+money(plan.cost)+"? Annual cost "+money(plan.annual)+
             (plan.forecast.empty()?".":". Revised deliveries "+plan.forecast+"."),
             "APPROVE",[kind,selected,grade,target](Book& book){factory::manage(book,kind,selected,grade,target);},
             "Factory register updated.");
    });
}

struct StoresDesk {
    int family=0,selected=0,method=0;
    bool order=false,rework=false;
};
std::string partCode(int family,int number) {
    return std::string(std::array{"GB","SU","BR","WG"}[family])+"-"+digits(number);
}
void partsBoard(Front& f) {
    auto& c=*career(f);
    auto& a=f.state<StoresDesk>("works parts");
    if (visit(f).last.empty()) a.order=false;
    const auto& stock=c.document()["parts"]["rows"][a.family];
    std::vector<Json> units;
    for (const auto& p:stock.as_array()) if (p["location"].as_string()!="Scrap") units.push_back(p);
    if (a.selected>=int(units.size())) a.selected=std::max(0,int(units.size())-1);
    const auto& p=units.empty()?empty:units[size_t(a.selected)];
    const int number=p.value("number",0);
    const auto id=number?partCode(a.family,number):"NO INVENTORY";
    const auto destination=p.value("location","");
    const bool spare=destination=="Stores", packed=destination=="Box 07" || destination=="Box 08";
    const bool workshop=destination=="Workshop";
    const bool inspected=p.value("inspected",false);
    const int condition=p.value("condition",0), tolerance=p.value("deviation",0);
    const bool usable=!workshop && (spare || packed) && condition>=25 && (!inspected || tolerance<=40);
    const int due=factory::readyRound(c,factory::detail::production[a.family]);
    base(f,a.order?"MACHINING ORDER":"PARTS STORE","COMPONENT REGISTER");
    departmentLinks(f,{51,99,1177,40});
    for (int i=0;i<4;++i) f.select("part-family"+std::to_string(i),Box{51,155,1177,39}.column(i,4),
        upper(factory::families[i]),'1'+i,a.family==i,[&a,i]{a.family=i;a.selected=0;a.order=false;});
    panel(f.b,{51,211,620,415},"STOCK    /    CONDITION    /    LOCATION");
    keyList(f,"part-row",a.selected,int(units.size()));
    if (units.empty()) note(f.b,"No parts in this register. Release the wing package to open wing assembly production.",{69,262,579,64});
    const int first=std::max(0,a.selected-7);
    for (int i=first;i<std::min(first+8,int(units.size()));++i) {
        const auto& unit=units[i];
        const auto caption=partCode(a.family,unit["number"].get<int>())+"    S"+unit["spec"].dump()+"    "+
            unit["condition"].dump()+"%    "+upper(unit["location"].as_string());
        f.select("part-unit"+std::to_string(i),{64,252.f+(i-first)*41,594,37},caption,0,i==a.selected,[&a,i]{a.selected=i;});
    }
    note(f.b,due?"Manufacturing underway   /   delivery R"+digits(due):"New production is inspected before fitment.",{68,588,574,35});
    if (a.order) {
        const int family=a.family;
        const auto order=factory::productionOrder(c,family,a.rework?3:a.method,a.rework?number:0);
        cardTitle(f.b,{688,211,540,415},"FACTORY WORK ORDER",a.rework?"REWORK "+id:upper(factory::families[family]));
        if (!a.rework) {
            tabs(f,{706,302,500,37},"production-method",std::span(factory::methods).first<3>(),a.method);
            shortcut(f,"production-method-prev",VK_LEFT,[&a]{a.method=choice(a.method,-1,3);});
            shortcut(f,"production-method-next",VK_RIGHT,[&a]{a.method=choice(a.method,1,3);});
        }
        stat(f.b,706,363,"PRICE",money(order.cost()),136);
        stat(f.b,860,363,"WORK",std::to_string(order.work())+" units",138);
        stat(f.b,1034,363,"SPECIFICATION","S"+std::to_string(order.spec),166);
        const auto [minimum,maximum]=order.tolerance();
        stat(f.b,706,433,"EXPECTED TOLERANCE",std::to_string(minimum)+" – "+std::to_string(maximum)+" µm",218);
        stat(f.b,972,433,"REJECTION RISK",percent(order.rejectRate()),177);
        note(f.b,c.winter()?"Winter manufacture delivers before the first Grand Prix.":"The department's available work determines the delivery round.",
             {707,511,480,61});
        action(f,"cancel-order",{51,687,173,43},"ESC   CANCEL",[&a]{a.order=false;},VK_ESCAPE);
        if (!locked(f) && !due && c.available()>=order.cost())
            f.primary("place-order",{759,681,276,54},"PLACE ORDER",[&f,&a,order]{
                f.edit([order](Book& book){factory::manufacture(book,order);},"Manufacturing order placed.");
                a.order=false;
            });
        return;
    }
    cardTitle(f.b,{688,211,540,415},upper(factory::families[a.family]),id);
    if (number) {
        stat(f.b,706,305,"DISTANCE",fixed(p["km"].as_number(),1)+" km");
        stat(f.b,873,305,"INSPECTION",inspected?std::to_string(tolerance)+" µm":"PENDING");
        stat(f.b,1042,305,"REWORKS",p["rebuilds"].dump()+" / 2");
        f.b.meter({706,356,501,8},condition/100.,condition<25?red:teal,tint);
        f.b.label(707,375,inspected?(tolerance>40?"REJECTED":"CERTIFIED"):"QUALITY CHECK REQUIRED",11,tolerance>40&&inspected?red:teal);
        const auto move=[&f,family=a.family,number](std::string target){
            f.edit([family,number,target](Book& book){factory::storePart(book,family,number,target);},"Parts register updated.");
        };
        const auto add=[&f,move](std::string id,Box box,std::string caption,int key,std::string target,bool enable) {
            action(f,std::move(id),box,std::move(caption),[move,target=std::move(target)]{move(target);},key,enable && !locked(f));
        };
        add("inspect-part",{706,410,240,37},"INSPECT    I    "+money(2),'I',"Inspect",!inspected&&!workshop);
        add("unpack-part",{960,410,246,37},"UNPACK    U",'U',"Stores",packed);
        for (int i=0;i<2;++i) {
            const auto car=carNumber(i);
            add("fit-component-"+car,Box{706,455,500,39}.column(i,2),"FIT CAR "+car,'7'+i,car,usable);
            add("pack-component-"+car,Box{706,500,500,39}.column(i,2),"PACK BOX "+car,i?VK_OEM_6:VK_OEM_4,"Box "+car,usable);
        }
        action(f,"scrap-part",{706,549,240,38},"SCRAP   X",[&f,move,id]{
            f.confirm("Scrap "+id+" permanently?","SCRAP",[move]{move("Scrap");});
        },'X',spare&&!locked(f));
        action(f,"rework-part",{960,549,246,38},"REWORK   K",[&a]{a.order=true;a.rework=true;},'K',
               spare && !due && (condition<90 || (inspected && tolerance>40)) && p.value("rebuilds",0)<2 && !locked(f));
    }
    leave(f);
    action(f,"new-part",{751,684,279,51},"NEW PART   N",[&a]{a.order=true;a.rework=false;a.method=0;},'N',
           !stock.empty()&&!due&&!locked(f));
}

struct MaterialsDesk {int material=0,layup=1,torque=2000,cycles=100;bool trace=false;};
std::string construction(int recipe) {
    return std::string(materials.at(size_t(recipe/3)))+" / "+std::string(layups.at(size_t(recipe%3)));
}
void torsionBoard(Front& f,MaterialsDesk& a) {
    auto& c=*career(f);
    const int car=visit(f).car;
    const auto tub=c.document()["materials"]["fitted"][car];
    const int recipe=tub.value("recipe",0);
    const auto coupon=factory::previewSample(c,recipe/3,recipe%3);
    const auto shell=tub.is_null()?Shell{}:Shell::fromBuild(recipe,coupon.transfer(),tub["condition"].get<int>());
    const auto test=shell.bench(a.torque,a.cycles);
    base(f,"TORSION RIG","MATERIALS LAB");
    cars(f,{608,100,620,41});
    f.b.panel({51,159,530,464},dark);f.b.lattice({51,159,530,464},19,tint,.15f);
    label(f.b,70,181,"MONOCOQUE    /    TWIST MAGNIFIED",484,white);
    const float twist=std::clamp(float(test.twist)*25,-60.f,60.f);
    const Point rearL{134,501},rearR{499,501},noseL{191,287-twist},noseR{437,287+twist};
    f.b.polygon({rearL,noseL,noseR,rearR},teal);
    for (int i=0;i<=8;++i) {
        const float t=i/8.f;
        f.b.rule(rearL+(noseL-rearL)*t,rearR+(noseR-rearR)*t,line,1.4f);
        f.b.rule(rearL+(rearR-rearL)*t,noseL+(noseR-noseL)*t,line,1.4f);
    }
    f.b.rule(rearL,rearR,white,3);f.b.rule(noseL,noseR,gold,4);
    f.b.label(315,543,signedValue(test.twist,2)+"°",27,white,Face::bold,240,Align::centre);
    cardTitle(f.b,{608,159,620,464},"CAR "+carNumber(car),tub.is_null()?"STANDARD TUB":construction(recipe));
    f.arrows("torsion-torque",{627,249,580,42},signedValue(a.torque,0)+" Nm",
        [&a]{a.torque=std::max(-6000,a.torque-500);},[&a]{a.torque=std::min(6000,a.torque+500);},VK_LEFT,VK_RIGHT);
    const std::array<std::string_view,3> cycles{"100 CYCLES","1000 CYCLES","10000 CYCLES"};
    for (int i=0;i<3;++i) {
        const auto count=std::array{100,1000,10000}[i];
        f.select("torsion-cycles"+std::to_string(i),Box{627,306,580,42}.column(i,3),std::string(cycles[i]),'1'+i,
                 a.cycles==count,[&a,count]{a.cycles=count;});
        const float y=382.f+45*i;
        label(f.b,627,y,std::array{"FRONT BULKHEAD","COCKPIT","REAR BULKHEAD"}[i],177);
        f.b.meter({816,y+3,267,8},test.stress[i],test.stress[i]>1?red:teal,tint);
        f.b.label(1205,y,percent(test.stress[i]*100),11,ink,Face::mono,108,Align::right);
    }
    stat(f.b,628,541,"STIFFNESS",fixed(shell.stiffness(),0)+" Nm/°",243);
    stat(f.b,926,541,"PROJECTED CONDITION",percent(test.projected*.1),239,test.projected<250?red:teal);
    leave(f,"materials");
}

void materialsBoard(Front& f) {
    auto& c=*career(f);
    auto& a=f.state<MaterialsDesk>("works materials");
    if (f.page=="torsion") {torsionBoard(f,a);return;}
    const int car=visit(f).car;
    const auto& lab=c.document()["materials"];
    const auto coupon=factory::previewSample(c,a.material,a.layup);
    const auto& signedCoupon=lab["samples"][3*a.material+a.layup];
    const auto current=lab["fitted"][car];
    const int material=a.material,layup=a.layup;
    const auto couponFee=std::array{3,6,9,14}[material];
    const bool era=c.year()>=std::array{1967,1967,1974,1981}[material];
    const bool available=era && (material!=3 || c.document()["factory"]["levels"][3].get<int>()>0);
    const auto due=factory::readyRound(c,"monocoque");
    base(f,"MATERIALS LAB","CHASSIS");
    departmentLinks(f,{51,99,1177,40});
    tabs(f,{51,156,1177,39},"material",materials,a.material,'1');
    cardTitle(f.b,{51,210,530,411},"STRUCTURAL COUPON",materials[material]);
    tabs(f,{68,301,495,38},"layup",layups,a.layup);
    shortcut(f,"layup-previous",VK_LEFT,[&a]{a.layup=choice(a.layup,-1,3);});
    shortcut(f,"layup-next",VK_RIGHT,[&a]{a.layup=choice(a.layup,1,3);});
    stat(f.b,69,361,"TUB MASS",std::to_string(coupon.mass())+" kg",139);
    stat(f.b,234,361,"STIFFNESS INDEX",std::to_string(coupon.stiffness()),145);
    stat(f.b,400,361,"LOAD TRANSFER",percent(coupon.transfer()),148);
    stat(f.b,69,435,"LIFE FORECAST",std::to_string(coupon.life())+" km",151);
    stat(f.b,234,435,"PEAK PROOF LOAD",fixed(coupon.peakLoad(),2)+" kN",169);
    stat(f.b,400,435,"QUALITY",percent(coupon.quality),148);
    note(f.b,!available?(era?"Upgrade the materials laboratory to test carbon fibre.":"This construction opens in a later season."):
        signedCoupon.is_null()?"Test this coupon before commissioning a monocoque.":"Coupon signed off for chassis manufacture.",
        {69,507,480,53},available?dim:red);
    panel(f.b,{602,210,625,411},"WORKS MONOCOQUES");
    cars(f,{619,253,591,39});
    if (a.trace) {
        std::array<double,46> trace{};
        for (int j=0;j<int(trace.size());++j) trace[j]=coupon.bendLoad(j*.2);
        chart(f.b,{619,304,591,245},"BEND TEST   /   FORCE IN KN",trace,{},2.5,"0 TO 9 MM DEFLECTION");
    } else {
        for (int i=0;i<2;++i) {
            const auto tub=lab["fitted"][i];
            const float y=311.f+119*i;
            f.b.panel({618,y,592,102},i==car?field:paper);
            stat(f.b,631,y+12,"CAR "+carNumber(i),tub.is_null()?"STANDARD TUB":construction(tub["recipe"].get<int>()),334);
            stat(f.b,985,y+12,"CONDITION",percent(tub.value("condition",1000)*.1),158);
            f.b.meter({632,y+69,560,8},tub.value("condition",1000)*.001);
        }
    }
    action(f,"bend-test",{619,568,258,36},a.trace?"SHOW CARS   T":"BEND TRACE   T",[&a]{a.trace=!a.trace;},'T');
    section(f,"torsion",{890,568,321,36},"TORSION RIG   V",'V');
    leave(f);
    if (!current.is_null()) action(f,"repair-tub",{233,688,174,43},"REPAIR TUB   K",[&f,car]{
        save(f,"Repair car "+carNumber(car)+"'s current monocoque? Each tub can be repaired once.","REPAIR",
             [car](Book& book){factory::repairTub(book,car);},"Monocoque repaired.");
    },'K',!current.value("repaired",true)&&current.value("condition",1000)<1000&&!locked(f));
    if (available && !locked(f)) {
        if (signedCoupon.is_null() && c.available()>=couponFee)
            f.primary("test-coupon",{725,682,315,52},"TEST COUPON",[&f,&a,couponFee,material,layup]{
                f.confirm("Test this sample for "+money(couponFee)+"?","TEST",[&f,&a,material,layup]{
                    f.edit([material,layup](Book& book){factory::testSample(book,material,layup);},"Coupon passed.");
                    a.trace=true;
                });
            });
        else if (!signedCoupon.is_null() && !due && c.available()>=coupon.cost())
            f.primary("build-tub",{725,682,315,52},"BUILD TUB   "+money(coupon.cost()),[&f,car,material,layup,coupon]{
                save(f,"Build "+construction(material*3+layup)+" for car "+carNumber(car)+"? Cost "+money(coupon.cost())+".",
                     "BUILD",[car,material,layup](Book& book){factory::buildTub(book,car,material,layup);},"Monocoque order placed.");
            });
    }
}

struct ResearchDesk {int topic=0,method=0,reportTopic=-1;std::optional<factory::Trial> report;};
void researchBoard(Front& f) {
    auto& c=*career(f);
    auto& a=f.state<ResearchDesk>("works research");
    const int topic=a.topic;
    const auto& lab=c.document()["research"];
    const auto& study=lab["studies"][topic];
    const int method=study.is_null()?a.method:study["plan"]["method"].get<int>();
    const auto quote=factory::researchPlan(c,topic,method);
    const bool delivered=study.value("ready",0)>0;
    base(f,"RESEARCH LAB","EXPERIMENTAL DESIGN");
    departmentLinks(f,{51,99,1177,40});
    panel(f.b,{51,155,421,449},"DEPARTMENT REGISTER");
    keyList(f,"research-topic",a.topic,5);
    for (int i=0;i<5;++i) {
        const auto other=factory::researchPlan(c,i,0);
        const auto& entry=lab["studies"][i];
        f.select("project-topic"+std::to_string(i),{67,199.f+72*i,388,36},upper(factory::departments[i]),'1'+i,topic==i,
                 [&a,i]{a.topic=i;});
        note(f.b,std::string(other.name)+(entry.is_null()?"":entry.value("ready",0)>0?"   /   DELIVERED":"   /   IN BUILD"),
             {69,242.f+72*i,383,24});
    }
    cardTitle(f.b,{488,155,739,449},upper(factory::departments[topic]),quote.name);
    note(f.b,quote.aim,{506,244,692,44});
    if (study.is_null()) {
        const std::array<std::string_view,2> approaches{"EVOLUTION","RADICAL"};
        tabs(f,{507,293,701,41},"research-method",approaches,a.method);
        shortcut(f,"research-method-prev",VK_LEFT,[&a]{a.method=choice(a.method,-1,2);});
        shortcut(f,"research-method-next",VK_RIGHT,[&a]{a.method=choice(a.method,1,2);});
        stat(f.b,507,359,"FUNDING",money(quote.cost),154);
        stat(f.b,680,359,"LEAD",c.winter()?"WINTER":std::to_string(quote.rounds)+" rounds",179);
        stat(f.b,872,359,"SETBACK RISK",percent(quote.risk),149);
        stat(f.b,1050,359,"BREAKTHROUGH",percent(quote.upside),150);
        const auto mod=quote.target;
        stat(f.b,507,442,"POWER",signedValue(mod.hp,0)+" hp",154);
        stat(f.b,680,442,"MASS",signedValue(mod.kg,0)+" kg",171);
        stat(f.b,872,442,"GRIP",signedValue(mod.grip*.1)+"%",172);
        stat(f.b,1050,442,"WEAR",signedValue(mod.wear,0)+"%",150);
        if (!locked(f) && c.available()>=quote.cost)
            f.primary("fund-research",{730,682,316,52},"REVIEW PROPOSAL",[&f,quote]{
                save(f,"Fund "+std::string(quote.name)+" for "+money(quote.cost)+"?","FUND",
                     [quote](Book& book){factory::fundResearch(book,quote);},"Research order entered.");
            });
    } else if (!delivered) {
        stat(f.b,506,298,"EXPECTED RELEASE","ROUND "+digits(factory::readyRound(c,factory::detail::studies[topic])),300);
        note(f.b,"The prototype is in development.",{506,379,696,62});
    } else {
        const auto modification=factory::detail::prototypeModification(c.document(),topic);
        stat(f.b,506,290,"POWER",signedValue(modification["hp"].as_number(),0)+" hp");
        stat(f.b,676,290,"MASS",signedValue(modification["kg"].as_number(),0)+" kg");
        stat(f.b,850,290,"GRIP",signedValue(modification["grip"].as_number()*.1)+"%");
        stat(f.b,1025,290,"WEAR",signedValue(modification["wear"].as_number(),0)+"%");
        const auto test=study["test"];
        if (a.report && a.reportTopic==topic) trialReport(f.b,{506,352,703,167},*a.report);
        else if (!test.is_null()) {
            stat(f.b,507,369,"REFERENCE LAP",clockText(test["reference_ms"].as_number()*.001),188);
            stat(f.b,713,369,"PROTOTYPE LAP",clockText(test["candidate_ms"].as_number()*.001),180);
        } else note(f.b,"Run the prototype against the standard car on the next circuit.",{507,376,667,51});
        for (int i=0;i<2;++i) {
            const auto current=lab["fitted"][i];
            const bool fitted=current==Json(topic);
            action(f,"fit-study"+std::to_string(i),Box{508,542,699,43}.column(i,2),
                   (fitted?"REMOVE FROM CAR ":"FIT TO CAR ")+carNumber(i),[&f,topic,i,fitted]{
                f.edit([topic,i,fitted](Book& book){factory::fitResearch(book,i,fitted?std::nullopt:std::optional(topic));},
                       "Prototype allocation updated.");
            },'7'+i,!locked(f));
        }
        if (test.is_null() && !locked(f) && c.available()>=4) action(f,"test-prototype",{736,681,301,53},"TRACK TEST   T   "+money(4),
            [&f,&a,topic] {trial(f,"Prototype track validation",[topic](Book& book,const factory::Stopwatch& drive) {
                return factory::testResearch(book,topic,drive);
            },[&a,topic](factory::Trial report){a.report=report;a.reportTopic=topic;});},'T');
    }
    leave(f);
}
}

bool shopPage(Front& f) {
    if (f.page=="works" || f.page=="proposal") worksBoard(f);
    else if (f.page=="factory") factoryBoard(f);
    else if (f.page=="parts") partsBoard(f);
    else if (f.page=="materials" || f.page=="torsion") materialsBoard(f);
    else if (f.page=="research") researchBoard(f);
    else return false;
    return true;
}
}
