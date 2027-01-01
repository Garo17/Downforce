#include "gl.hpp"
#include "front.hpp"
#include "circuits_1989.hpp"
#include "drive_ui.hpp"
#include "creator_ui.hpp"
#include "png.hpp"
#include <algorithm>

namespace df::ui {
void Front::loadTrack(size_t index) {
    const auto& path=circuits.at(index);
    Circuit replacement=Circuit::load(path,path==root/"circuits"/"Adelaide_1995.json");
    creatorApplyEdits(*this,replacement);
    if (replacement.route.empty() && !circuit.route.empty()) {
        creatorImport(*this,path);
        return;
    }
    recordId=replacement.recordKey();
    circuitIndex=index;
    circuit=std::move(replacement);
}
void Front::changeTrack(int delta) {
    int count=int(circuits.size());
    loadTrack(size_t((int(circuitIndex)+delta+count)%count));
    if (circuit.route.empty()) creatorEnter(*this,"edit");
}
void Front::garage() {
    constexpr std::string_view edition="DF-01    /    OPENGL";
    auto& logo=state<std::optional<PngImage>>("garosoft-logo");
    if (!logo) {
        logo.emplace();
        const auto path=root/"data"/"garosoft-menu.png";
        if (fs::is_regular_file(path)) *logo=loadPng(path,320);
    }
    const bool branded=!logo->rgba.empty();
    b.header("TEAM GARAGE",1967,branded ? "" : edition,false);
    if (branded) {
        constexpr float width=154;
        const float height=width*logo->rows/logo->columns;
        b.picture({1138-width*.5f,40-height*.5f,width,height},logo->columns,logo->rows,logo->rgba);
        b.label(1138,61,edition,10,dim,Face::mono,206,Align::centre,1);
    }
    b.rect({752,78,1,620},ink);
    b.rect({22,698,1236,1},ink);
    b.title(52,112,"DOWNFORCE",107,ink,666);
    b.rect({54,242,668,1},ink);
    b.label(55,261,"WREN RACING   /   YOUR TEAM",12,red,Face::mono,403,Align::left,3);
    const auto& fitted=soundLab.fitted();
    auto motor=fitted ? std::string(fitted->code)+(soundLab.fittedTurbo()==SoundLabTurbo::off?"":" TURBO"):"V12";
    b.label(720,261,motor+"   /   SINGLE-SEATER",12,dim,Face::mono,248,Align::right,1.5f);
    for (int i=0;i<2;++i) {
        float y=365.f+154*i;
        b.rect({216,y,497,1},line);
        for (float x:{224.f,706.f}) b.cross({x,y},12);
        for (float x:{346.f,543.f}) b.rect({x,y-70,1,141},line);
        b.title(58,y-37,digits(7+i),50,teal);
        b.label(60,y+30,i?"LUCA BELLINI":"KIT ARDEN",12,ink,Face::mono,193,Align::left,1.5f);
        carPlan(b,{494,y},81,{7+i});
    }
    for (float y:{442.f,602.f}) b.rect({56,y,663,1},line);
    for (float x:{236.f,444.f}) b.rect({x,621,1,59},line);
    auto stat=[&](float x,std::string caption,std::string val) {
        b.label(x,627,caption,10,dim,Face::mono,244,Align::left,1);
        b.label(x,653,val,18,ink,Face::bold,251);
    };
    stat(57,"OUTPUT","440 hp");stat(272,"MASS","600 kg");stat(475,"TRANSMISSION","5-speed manual");

    button({"suspension","SUSP.  S",'S'},{458,31,91,37});
    button({"geometry","GEOMETRY L",'L'},{555,31,113,37});
    button({"brakes","BRAKES F2",VK_F2},{674,31,107,37});
    button({"gears","GEARS F3",VK_F3},{787,31,102,37});
    button({"guide","CIRCUIT GUIDE  A",'A'},{785,99,189,40});
    button({"era","TURBO ERA  Y",'Y'},{982,99,135,40});
    auto prev=[this]{changeTrack(-1);};auto onward=[this]{changeTrack(1);};
    button({"previous","",VK_LEFT,Style::normal,"Previous circuit"},{1125,99,43,40},prev);
    button({"next","",VK_RIGHT,Style::normal,"Next circuit"},{1177,99,43,40},onward);
    for (float d:{-1.f,1.f}) for (float s:{-1.f,1.f})
        b.rule({1172.5f+d*30,119},{1172.5f+d*21,119+9*s},ink,2);
    const bool original=circuit.adelaide && !circuit.reverse && !circuit.route.empty() &&
                        !circuit.baseRoute().empty() && circuit.route.front()==circuit.baseRoute().front();
    const bool japan=circuit.originalSuzuka();
    if (original || japan) {
        b.title(785,146,upper(circuit.name),28,ink,430);
        bar({785,181,435,30},{{"v10","V10  5",'5'},{"attack","'89 ATTACK 6",'6'},
            {"pair",japan?"'89 DUEL 0":"'89 DUEL 7",japan?'0':'7'},{"watch","'89 GRID 8",'8'}},6);
    } else b.title(785,154,upper(circuit.name),41,ink,circuit.reverse ? 321.f:432.f);
    if (circuit.reverse) b.label(1217,166,"REVERSED",11,red,Face::mono,102,Align::right);
    b.rect({785,215,435,1},line);
    trackPlan(b,circuit,{789,228,426,123});
    b.rect({785,365,435,1},line);
    auto info=[&](float x,std::string_view caption,std::string value) {
        b.label(x,381,caption,10,dim,Face::mono,164,Align::left,1);
        b.label(x,405,value,16,ink,Face::mono,158);
    };
    info(785,"DISTANCE",fixed(circuit.length/1000,3)+" km");
    info(948,"GATES",std::to_string(std::max(0,int(circuit.gates.size())-1)));
    auto best=records.best(driveRecordKey(*this));
    info(1053,"PERSONAL BEST",clockText(best.value_or(0)));
    Box demo{785,440,435,45};
    bool hot=b.link("demo",demo,'D',"Free camera   /   WASD move   Q/E down/up   Mouse look   Shift fast   R find leader   Esc exit");
    b.rect(demo,hot?mix(teal,white,.12f):teal);
    b.title(803,452,"DEMO",21,card);
    b.label(877,456,japan?"SUZUKA '89 / 26 CARS / 5 LAPS / 1 STOP":"ADELAIDE '89 / 26 CARS / 5 LAPS / 1 STOP",11,card,Face::mono,288);
    b.border({1177,450,26,25},gold);
    b.label(1190,456,"D",12,gold,Face::mono,20,Align::centre);
    button({"edit","SET START  T",'T'},{785,493,99,35});
    button({"import","IMPORT I",'I'},{891,493,83,35});
    button({"drive","SOLO TEST",VK_SPACE},{981,493,93,35});
    button({"duel","HEAD TO HEAD",'H'},{1081,493,139,35});
    button({"dry","DRY 3D  3",'3'},{785,536,105,35});
    button({"wet","WET 3D  4",'4'},{897,536,105,35});
    button({"championship","CHAMPIONSHIP  C",'C'},{1010,536,210,35});
    button({"wings","WINGS  W",'W'},{785,579,111,35});
    button({"ground","GROUND EFFECT  F",'F'},{904,579,188,35});
    button({"career","CAREER  K",'K'},{1100,579,120,35});
    primary("grand-prix",{785,622,435,60},"3D RACE WEEKEND");
    button({"graphics","GRAPHICS  F10",VK_F10},{47,706,152,33});
    button({"sprint",original?"DRIVE '89   0":japan?"DRIVE '89   7":"ADELAIDE '89   7",original?'0':'7',Style::selected,
            "Drive a 26-car DF-89 sprint or switch to a time trial with Tab"},{205,706,163,33});
    button({"steering","STEER  HOME",VK_HOME},{374,706,94,33});
    button({"fitness","DRIVER END",VK_END},{474,706,92,33});
    button({"mind","MIND INS",VK_INSERT},{572,706,76,33});
    button({"team","TEAM PGUP",VK_PRIOR},{654,706,79,33});
    button({"politics","POL. PGDN",VK_NEXT},{739,706,74,33});
    button({"crew","CREW U",'U'},{819,706,61,33});
    button({"strategy","PITS P",'P'},{886,706,57,33});
    button({"inspect","VIEW J",'J'},{949,706,56,33});
    button({"sound","SOUND B",'B'},{1011,706,68,33});
    button({"mute",muted ? "M MUTED":"M ON",'M'},{1085,706,71,33});
    button({"quit","QUIT",VK_ESCAPE},{1162,706,58,33});
    if (!original && !japan) { b.link("watch",{},'8'); b.link("trial89",{},'6'); }
    b.link("engineers",{},'9');
}
void Front::guide() {
    std::array<size_t,circuits1989.size()> rounds{};
    bool complete=true;
    for (size_t i=0;i<rounds.size();++i) {
        const fs::path file=std::string(circuits1989[i])+".json";
        const auto it=std::ranges::find(circuits,file,&fs::path::filename);
        if (it==circuits.end()) {complete=false;break;}
        rounds[i]=size_t(it-circuits.begin());
    }
    auto& season=state<bool>("guide-1989");
    if (!complete || std::ranges::find(rounds,circuitIndex)==rounds.end()) season=false;
    const int selected=season ? int(std::ranges::find(rounds,circuitIndex)-rounds.begin()) : int(circuitIndex);
    const int count=season ? int(rounds.size()) : int(circuits.size());
    b.header("CIRCUIT GUIDE",season ? 1989:1967,"GP1    /    ATLAS");
    b.title(51,104,upper(circuit.name),34,ink,548);
    if (complete) button({"season-1989",season?"ALL CIRCUITS   1":"1989 SEASON   1",'1',Style::soft},{615,103,209,40},[this,rounds]{
        auto& active=state<bool>("guide-1989");
        if (!active && std::ranges::find(rounds,circuitIndex)==rounds.end()) loadTrack(rounds.front());
        active=!active;
    });
    b.label(1225,119,digits(selected+1)+"    /    "+digits(count)+(season?" ROUNDS":" CIRCUITS"),12,teal,Face::mono,360,Align::right,2);
    b.panel({50,158,774,442});
    b.lattice({50,158,774,442});
    trackPlan(b,circuit,{64,171,744,416},false);
    b.label(52,630,fixed(circuit.length/1000,3)+" KM     /     "+std::to_string(std::max(0,int(circuit.gates.size())-1))+" GATES     /     "+(circuit.reverse ? "REVERSED":"STANDARD DIRECTION"),12,dim,Face::mono,491);
    const int rows=season ? int(rounds.size()):12;
    const int start=(selected/rows)*rows;
    const float step=season ? 31.f:41.f;
    for (int row=start;row<std::min(start+rows,count);++row) {
        const size_t i=season ? rounds[row]:size_t(row);
        auto stem=circuits[i].stem().u8string();
        auto name=upper(readable(std::string(stem.begin(),stem.end())));
        if (season && name.ends_with(" 1989")) name.resize(name.size()-5);
        select("track"+std::to_string(i),{849,158.f+step*(row-start),375,step-(season?3:5)},digits(row+1)+"   "+name,0,
            i==circuitIndex,[this,i]{loadTrack(i);});
    }
    auto move=[this,season,rounds,selected,count](int delta){
        if (season) loadTrack(rounds[(selected+delta+count)%count]);
        else changeTrack(delta);
    };
    back("garage","GARAGE");
    button({"previous","<    PREVIOUS",VK_LEFT},{238,688,173,43},[move]{move(-1);});
    button({"next","NEXT    >",VK_RIGHT},{422,688,173,43},[move]{move(1);});
    button({"import","IMPORT CIRCUIT    I",'I'},{607,688,222,43});
    button({"dry","RACE THIS CIRCUIT   3",'3',Style::soft},{564,613,260,42});
    primary("garage",{850,680,375,55},"USE CIRCUIT");
}
} // namespace df::ui
