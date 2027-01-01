#include "staff_ui.hpp"
#include "staff_ui_internal.hpp"
#include "career_internal.hpp"

namespace df::ui::personnel {

void Sheet::header(std::string_view section) {
    const auto edition="SEASON "+digits(c.year()-1966)+(c.year()<=1999?" / 33":" / OPEN");
    b.header(section,c.year(),edition);
}
void Sheet::text(float x,float y,std::string_view caption,int size,Colour col,Face face,float width,Align align,float spacing) {
    const auto cap=static_cast<int>(std::lround(size*(face==Face::title?.81f:.73f)));
    b.label(x,y-cap*.5f,caption,cap,col,face,width,align,spacing);
}
void Sheet::title(float x,float y,std::string_view caption,int size,Colour col,float width,Align align) {
    text(x,y,caption,size,col,Face::title,width,align);
}
void Sheet::lineAt(float y,float x,float end,Colour col) {b.rect({x,y,end-x,1},col);}
void Sheet::darkBox(Box box) {b.rect(box,dark);b.rect({box.x,box.y,box.w,4},gold);}
void Sheet::row(std::string_view name,Box box,Action action,int key) {
    std::string id(name);
    if (b.link(id,box,key)) b.border(box,gold,2);
    f.actions[std::move(id)]=std::move(action);
}
void Sheet::hotkey(std::string id,int key,Action action) {
    f.actions[id]=std::move(action);
    b.link(std::move(id),{},key);
}
void Sheet::button(std::string id,Box box,std::string caption,int key,Action action,Style style) {
    b.button(id,box,caption,key,style,{},11);
    if (action && style!=Style::inactive) f.actions[std::move(id)]=std::move(action);
}
void Sheet::nav(std::string page,Box box,std::string caption,int key,Style style) {
    button(std::move(page),box,std::move(caption),key,{},style);
}
void Sheet::back(std::string page,std::string caption) {nav(std::move(page),{51,687,168,43},"ESC  "+caption,VK_ESCAPE);}
void Sheet::primary(std::string id,std::string caption,Action action) {
    f.primary(std::move(id),{847,680,374,56},std::move(caption),std::move(action));
}
void Sheet::hint(std::string_view caption,float width) {text(236,709,caption,14,dim,Face::mono,width);}
void Sheet::available(float y) {text(1220,y,money(c.available())+" AVAILABLE",17,ink,Face::mono,228,Align::right);}
void Sheet::metric(Box box,std::string_view caption,std::string_view value) {
    b.rect(box,dark);
    text(box.x+16,box.y+22,upper(caption),14,mint,Face::mono,box.w-32,Align::left,1);
    title(box.x+16,box.y+55,value,27,card,box.w-32);
}
void Sheet::field(float x,float y,float w,std::string_view caption,std::string_view value,Colour col) {
    text(x,y,caption,16,col,Face::bold,w*.47f);
    text(x+w,y,value,16,col==card?mint:teal,Face::mono,w*.51f,Align::right);
    lineAt(y+15,x,x+w,col==card?steel:line);
}
void Sheet::cycle(std::string id,Box box,std::string label,int& value,int count,bool keys,Action changed) {
    const auto step=[&value,count,changed=std::move(changed)](int delta){
        value=wrap(value+delta,count);
        if (changed) changed();
    };
    f.arrows(std::move(id),box,std::move(label),[step]{step(-1);},[step]{step(1);},keys?VK_LEFT:0,keys?VK_RIGHT:0);
}
void Sheet::literature(std::string_view group,std::string_view heading,std::string_view reference,
                       std::initializer_list<std::pair<std::string_view,std::string_view>> tabs,
                       std::string destination) {
    b.header(upper(c.teams().front())+"   /   "+upper(group),c.year(),"PADDOCK   /   F4");
    const std::array<std::pair<std::string_view,std::string_view>,7> departments{{
        {"paddock","CONSTRUCTOR"},{"staff-cash","COMMERCIAL"},{"design-briefs","ENGINEERING"},
        {"paddock-clubs","FEDERATION"},{"staff-profile","PERSONNEL"},{"staff-press","MEDIA"},{"paddock-archives","ARCHIVES"}}};
    int i=0;
    for (auto [page,label]:departments) {
        nav(std::string(page),{51.f+168.f*i,98,160,45},std::to_string(i+1)+"  "+std::string(label),'1'+i,
            upper(group)==label?Style::selected:Style::soft);
        ++i;
    }
    i=0;
    for (auto [page,label]:tabs)
        nav(std::string(page),{51.f,171.f+51.f*i++,223,44},upper(label),0,f.page==page?Style::selected:Style::soft);
    b.rect({295,167,1,480},line);
    metric({51,545,223,82},"Free budget",money(c.available()));
    text(51,646,(c.winter()?std::string("Winter"):c.complete()?std::string("Classified"):"Round "+digits(c.rounds()+1))+
        "    /    "+std::to_string(c.year()),15,ink,Face::mono,225);
    title(317,191,upper(heading),36,ink,560);
    text(1221,191,upper(reference),15,teal,Face::mono,329,Align::right,1);
    lineAt(221,317,1221,ink);
    auto& archivedFrom=f.state<std::string>("paddock-archived-from");
    if (!archivedFrom.empty()) destination=archivedFrom;
    else if (destination=="paddock") destination=c.retired()?"retrospective":"office";
    button("department-back",{51,687,223,43},"BACK   ESC",VK_ESCAPE,[&f=f,&archivedFrom,dest=std::move(destination)]{
        archivedFrom.clear();f.go(dest);
    });
    text(317,709,"1–7   Department      ↑ ↓   Page      ← →   Selection",15,teal,Face::mono,904);
    hotkey("paddock-exit",VK_F4,[&f=f]{f.issue("department-back");});
    hotkey("paddock-files",VK_F12,[&f=f]{f.issue("files");});
}

int wrap(int value,int count) {return (value%count+count)%count;}
std::string driverName(const Book& book,int uid) {
    return uid<0 ? "Vacant":book.document()["market"]["drivers"].at(static_cast<std::size_t>(uid))["name"].as_string();
}
std::string seatName(const Book& book,int seat) {
    return driverName(book,book.document()["market"]["seats"].at(static_cast<std::size_t>(seat)).value("driver",-1));
}
std::string rating(double value) {return std::to_string(static_cast<int>(std::lround(value*100)))+"%";}
bool locked(const Book& book) {return career::detail::lockActive(book.document());}
std::string recruitmentIssue(const Book& book,int fee) {
    if (book.retired()) return "This career is archived.";
    if (locked(book)) return "Finish the current weekend first.";
    if (!book.winter()) return "Recruitment reopens in winter.";
    if (book.available()<fee) return "Insufficient funds after contract reserves.";
    return {};
}

void careerTabs(Sheet& ui,std::string_view current) {
    struct Tab {std::string_view page,caption;int key;float width;};
    constexpr std::array tabs{
        Tab{"office","OFFICE O",'O',94},Tab{"market","DRIVERS T",'T',100},Tab{"staff","PERSONNEL P",'P',123},
        Tab{"works","DEVELOPMENT D",'D',150},Tab{"supply","ENGINES F8",VK_F8,109},Tab{"lab","DYNO F9",VK_F9,80},
        Tab{"wings","WINGS W",'W',82},Tab{"accounts","LEDGER B",'B',96},Tab{"archive","HISTORY H",'H',99}};
    float x=51;
    for (const auto& tab:tabs) {
        ui.nav(std::string(tab.page),{x,98,tab.width,45},std::string(tab.caption),tab.key,
            tab.page==current?Style::selected:Style::soft);
        x+=tab.width+6;
    }
    ui.text(1048,121,"AVAILABLE",15,dim);
    ui.title(1218,121,money(ui.c.available()),29,teal,103,Align::right);
    ui.lineAt(157,51,1220,ink);
    ui.hotkey("staff-files",VK_F12,[&f=ui.f]{f.issue("files");});
    if (ui.gp) ui.hotkey("staff-paddock",VK_F4,[&f=ui.f]{f.go("paddock");});
}

} // namespace df::ui::personnel

bool df::ui::staffPage(Front& f) {
    using namespace personnel;
    const auto& page=f.page;
    const bool department=page=="staff" || page=="crew" || page=="strategist" || page=="technical" ||
        page=="staff-engineer-review" || page=="staff-engineer-swap" || page=="staff-crew-review" ||
        page=="staff-strategist-review" || page=="staff-technical-review";
    const bool driver=page=="staff-offer" || page=="staff-profile" || page=="staff-timesheets" || page=="staff-ties" ||
        page=="staff-duty" || page=="staff-bids" || page=="staff-disputes" || page=="staff-academy" || page=="staff-junior-results";
    const bool commercial=page=="staff-cash" || page=="staff-equity" || page=="staff-acquisition" ||
        page=="staff-sponsors" || page=="staff-power" || page=="staff-customers" || page=="staff-press" ||
        page=="staff-interviews" || page=="staff-press-archive" || page=="staff-tyres";
    if (!department && !driver && !commercial && page!="market" && page!="accounts") return false;
    if (!f.book || !f.book->founded() || f.book->mode()==Mode::Championship) return false;
    const auto& book=*f.book;
    auto& state=f.state<Desks>("staff-ui");
    const auto identity=book.document()["seed"].dump()+"/"+book.teams().front()+"/"+std::to_string(book.year())+
        "/"+std::to_string(int(book.mode()));
    if (identity!=state.identity) {
        state={};
        state.identity=identity;
        state.juniorClub=std::max(0,book.campaign().contains("academy")?book.campaign()["academy"].value("patron",-1):-1);
    }
    if (page=="crew" && state.previous!="crew" && state.previous!="staff-crew-review") {
        state.crewReturn=f.backPage=="staff"?"staff":"office";
        if (f.backPage=="staff") f.backPage.clear();
        state.crewMark=-1;
        state.crewRow=0;
    }
    state.previous=page;
    Sheet ui{f,state,book,f.b,book.mode()==Mode::GP1};
    if (department) departmentsPage(ui);
    else if (page=="market") marketPage(ui);
    else if (driver) driverPage(ui);
    else if (page=="accounts") accountsPage(ui);
    else if (ui.gp) commercialPage(ui);
    else {ui.header("TEAM LEDGER");ui.back("accounts");}
    return true;
}
