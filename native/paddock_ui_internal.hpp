#pragma once
#include "front.hpp"
#include "career_internal.hpp"

namespace df::ui::paddock {

using career::detail::array;
using career::detail::count;
using career::detail::integer;
using career::detail::item;
using career::detail::optional;
using career::detail::str;

struct Tab {std::string_view route,label;};
inline constexpr std::array constructor{
    Tab{"paddock","Home & freight"},Tab{"paddock-entries","Race entries"},Tab{"staff-academy","Junior team"},
    Tab{"staff-junior-results","Junior results"},Tab{"staff-tyres","Tyre suppliers"}};
inline constexpr std::array federation{
    Tab{"paddock-clubs","National clubs"},Tab{"paddock-regulations","Regulations"},Tab{"paddock-protests","Protests"},
    Tab{"paddock-hearings","Hearings"},Tab{"paddock-safety","Race safety"},Tab{"paddock-hosts","Hosting rights"},
    Tab{"paddock-works","Circuit works"}};
inline constexpr std::array archives{
    Tab{"paddock-archives","GP1 results"},Tab{"paddock-chassis","Chassis register"},Tab{"paddock-photos","Photographs"},
    Tab{"paddock-personnel","Personnel"},Tab{"paddock-constructors","Constructors"},Tab{"paddock-contracts","Contracts"},
    Tab{"paddock-prehistory","Pre-1967"}};
inline constexpr std::array targetDefaults{1,1,1,5,30,10,3};

struct Visit {
    std::string identity,origin="office",historyOrigin="archive";
    std::map<std::string,int,std::less<>> choices;
    std::map<std::string,bool,std::less<>> surveys;
    int historyPage=0,year=0,round=-1,archiveView=0,frame=0,photoSeat=-1,goal=-1,target=1;
    int decision=0; // Review, retire, continue.
    std::string team,person;
};

struct Sheet {
    Front& f;
    const Book& c;
    Board& b;
    Visit& v;
    bool period=false;
    std::vector<std::pair<Box,int>> documents;

    void header(std::string_view section,std::string_view edition);
    void chrome(std::string_view group,std::span<const Tab> tabs,int department);
    void title(std::string_view caption,std::string_view stamp={});
    void text(float x,float y,std::string_view caption,int size=14,Colour dye=ink,
              Face face=Face::mono,float width=0,Align align=Align::left,float spacing=0);
    void row(float x,float y,float w,std::string_view label,std::string_view value);
    void metric(Box box,std::string_view label,std::string_view value);
    void lineAt(float y,float x=317,float end=1221,Colour dye=line);
    void action(std::string id,Box box,std::string caption,Action click={},int key=0,Style style=Style::soft);
    void navigate(std::string_view route,Box box,std::string caption,int key=0,Style style=Style::soft);
    void key(std::string id,int key,Action click);
    void link(std::string id,Box box,Action click);
    int selection(std::string_view id,int n,int initial=0) const;
    void cycle(std::string id,Box box,std::string caption,int n,bool keys=false,int initial=0,Action change={});
    void cycle(std::string id,Box box,std::string caption,int& slot,int n,bool keys,Action change={});
    void files();
    void back(std::string route,std::string caption);
    void sheet(Box area,int historicalYear);
    void paperTitle(Box area,std::string_view title,std::string_view stamp);
    Colour tone(Colour source,Point point={}) const;
};

int wrap(int value,int n);
std::string time(const std::optional<double>& elapsed);
std::string serial(const Json& frame);
std::string serial(const Book& book,int frame);
std::vector<int> eligible(const Book& book,bool local=false);
bool locked(const Book& book);
void constructorPage(Sheet& s);
void federationPage(Sheet& s);
void archivePage(Sheet& s);
void archivePeople(Sheet& s);
void archiveConstructors(Sheet& s);
void archiveContracts(Sheet& s);
void historyPage(Sheet& s);
void retrospective(Sheet& s);

struct Meeting {
    int year,round;
    career::detail::RaceRecord race;
    std::vector<std::string> names,teams;
    std::array<int,career::gridSize> frames;
    const Json* file=nullptr;
    std::string driver(int car) const;
    std::string entrant(int car) const;
    std::string result(int car) const;
};
Meeting meeting(const Book& c,int year,int round);
int archiveYear(Sheet& s);
void yearPicker(Sheet& s,int year);
void openMeeting(Front& f,Visit& v,int year,int round,std::string route="paddock-archives",int car=-1);
void openFrame(Front& f,Visit& v,int frame);
void openPress(Front& f,int year,int round);
void paintPhoto(Sheet& s,Box frame,const Meeting& m,int car);

}
