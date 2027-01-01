#pragma once

#include "front.hpp"
#include "gl.hpp"
#include "office.hpp"
#include <algorithm>

namespace df::ui::personnel {

inline constexpr Colour mint=0x90ebc0, brass=0xffd278, steel=0x405653;
struct Desks {
    std::string identity,previous, crewReturn="office";
    int marketPage=0,logPage=0,marketRow=-1;
    int engineerSeat=0,engineerRow=0,engineerYears=2;
    int technicalRole=0,technicalRow=0,strategistRow=0,crewRow=0,crewMark=-1,drill=0;
    int driver=-1,salary=20,bonus=0,term=1,dutySeat=0;
    office::Clauses clauses;
    int dossier=-1,relationship=0,meeting=0,profileGroup=0,profileIndex=0,outing=0;
    int juniorClub=0,juniorResult=-1,bid=0,claim=0;
    int sponsor=0,panel=0,sponsorBonus=0,investor=-1,rival=0,powerMode=0,powerOffer=0,buyer=0;
    int pressReporter=0,pressYear=-1,pressIssue=-1;
    bool exclusive=false,alternative=false,powerRights=false,entryPapers=false;
};

struct Sheet {
    Front& f;
    Desks& s;
    const Book& c;
    Board& b;
    bool gp;

    void header(std::string_view section);
    void text(float x,float y,std::string_view caption,int size=16,Colour col=ink,
              Face face=Face::mono,float maxWidth=0,Align align=Align::left,float spacing=0);
    void title(float x,float y,std::string_view caption,int size=32,Colour col=ink,
               float maxWidth=0,Align align=Align::left);
    void lineAt(float y,float x=51,float end=1221,Colour col=line);
    void darkBox(Box box);
    void row(std::string_view id,Box box,Action action,int key=0);
    void hotkey(std::string id,int key,Action action);
    void button(std::string id,Box box,std::string caption,int key=0,Action action={},Style style=Style::soft);
    void nav(std::string page,Box box,std::string caption,int key=0,Style style=Style::soft);
    void back(std::string page,std::string caption="BACK");
    void primary(std::string id,std::string caption,Action action);
    void hint(std::string_view caption,float maxWidth=594);
    void available(float y=142);
    void metric(Box box,std::string_view caption,std::string_view value);
    void field(float x,float y,float w,std::string_view caption,std::string_view value,Colour col=ink);
    void cycle(std::string id,Box box,std::string label,int& value,int count,bool keys=false,
               Action changed={});
    void literature(std::string_view group,std::string_view heading,std::string_view reference,
                    std::initializer_list<std::pair<std::string_view,std::string_view>> tabs,
                    std::string destination);
};

int wrap(int value,int count);
std::string seatName(const Book& book,int seat);
std::string driverName(const Book& book,int uid);
std::string rating(double value);
bool locked(const Book& book);
std::string recruitmentIssue(const Book& book,int fee);
void careerTabs(Sheet& ui,std::string_view current);
void marketPage(Sheet& ui);
void driverPage(Sheet& ui);
void profilePage(Sheet& ui);
void departmentsPage(Sheet& ui);
void accountsPage(Sheet& ui);
void commercialPage(Sheet& ui);
void mediaPage(Sheet& ui);
void constructorPage(Sheet& ui);

} // namespace df::ui::personnel
