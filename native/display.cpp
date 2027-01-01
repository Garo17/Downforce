#include "gl.hpp"
#include "display.hpp"
#include "front.hpp"
#include "render.hpp"
#include "png.hpp"
#include "window.hpp"
#include <algorithm>
#include <cstdlib>
#include <fstream>

namespace df::ui {
namespace {
std::string readChoice(const std::filesystem::path& path) {
    char bytes[80]{};
    std::ifstream input(path,std::ios::binary);
    if (!input) return {};
    input.read(bytes,sizeof bytes);
    std::string token(bytes,std::size_t(input.gcount()));
    const auto start=token.find_first_not_of(" \n\r\t");
    if (start==std::string::npos) return {};
    return token.substr(start,token.find_last_not_of(" \n\r\t")-start+1);
}
struct Display {
    bool loaded=false,images=false;
    int quality=1,crew=0;
    std::array<std::vector<unsigned char>,4> faces;
    void load(const std::filesystem::path& home) {
        auto preset=readChoice(home/"graphics.txt");
        for (int i=0;i<int(presets.size());++i) if (preset==presets[i].name) quality=i;
        auto team=readChoice(home/"pit_crew.txt");
        if (std::ranges::find(pitOutfits,team)==pitOutfits.end()) {
            char name[64]{};const DWORD n=GetEnvironmentVariableA("DOWNFORCE_PIT_CREW",name,DWORD(sizeof name));
            team=n>0 && n<sizeof name ? name:"";
        }
        for (int i=0;i<int(pitOutfits.size());++i) if (team==pitOutfits[i]) crew=i;
        loaded=true;
    }
    void portraits(const std::filesystem::path& root) {
        if (images) return;
        const auto sheet=loadPng(root/"data"/"pit_crews.png");
        if (sheet.columns!=312 || sheet.rows!=368) throw std::runtime_error("Unexpected pit crew portrait sheet.");
        for(int i=0;i<4;++i) {
            auto& face=faces[i];
            face.resize(78*92*4);
            for (int y=0;y<92;++y) {
                auto src=sheet.rgba.begin()+4*(y*sheet.columns+78*i);
                std::copy_n(src,78*4,face.begin()+y*78*4);
            }
        }
        images=true;
    }
};
Display& current(Front& f) {
    auto& display=f.state<Display>("display");
    if (!display.loaded) display.load(f.home);
    return display;
}
void selectSetting(Front& f,int item) {
    auto& display=current(f);
    std::string value;
    if (item<3) {
        display.quality=item;
        value=presets[item].name;
    } else {
        display.crew=item-3;
        value=pitOutfits[item-3];
    }
    applyDisplay(f);
    try {write_file_atomic(f.home/(item<3?"graphics.txt":"pit_crew.txt"),value+"\n");}
    catch (const std::exception&) {f.notify("Could not save display settings. This choice will last for this session.");}
}
} // namespace

int selectedQuality(Front& f) {return current(f).quality;}

void applyDisplay(Front& f) {
    if (auto* renderer=f.state<Renderer*>("renderer")) {
        const auto& p=current(f);
        renderer->graphicsSettings(p.quality,p.crew);
    }
}
void switchToSoftware(Front& f,desktop::Window& window,std::string reason) {
    window.useSoftware(std::move(reason));
    f.b.useSoftware();
    f.state<Renderer*>("renderer")=nullptr;
    f.notify("3D graphics interrupted. Continuing in the software view.");
}

void displaySettings(Front& f) {
    auto& settings=current(f);
    settings.portraits(f.root);
    f.garage();
    auto& b=f.b;
    b.links.clear();f.actions.clear();
    b.rect({0,0,1280,768},dark,.7f);
    b.rect({167,88,946,592},paper);b.border({175,96,930,576});
    b.title(201,117,f.b.software()?"SOFTWARE VIEW":"3D GRAPHICS",50,ink,600);
    b.label(1078,135,"TEAM GARAGE    /    F10",14,red,Face::mono,356,Align::right,1);
    for (float y:{174.f,424.f,592.f}) b.rect({202,y,876,1},line);
    constexpr float positions[]{288,476,650,818,992};
    constexpr std::array headings{"QUALITY","SCALE","FULL VIEW","MSAA","FILTERING"};
    for (int k=0;k<5;++k) b.label(positions[k],190,headings[k],13,teal,Face::mono,172,Align::centre,1);
    for (int i=0;i<3;++i) {
        const auto& option=presets[i];
        bool selected=i==settings.quality;
        const float y=218.f+58*i;
        if (selected) b.rect({194,y-4,884,54},teal);
        const auto id="quality"+std::to_string(i);
        const bool hover=!f.b.software() && b.link(id,{194,y-4,884,54},'1'+i);
        if (!f.b.software()) f.actions[id]=[&f,i]{selectSetting(f,i);};
        const Box button{202,y,172,46};
        b.rect(button,hover?tint:paper);b.border(button);
        b.label(226,y+16,std::to_string(i+1),14,ink);
        b.label(268,y+16,upper(option.name),14,ink,Face::mono);
        const std::array values{std::to_string(option.percentage)+"%",
            std::to_string(1280*option.percentage/100)+" × "+std::to_string(768*option.percentage/100),
            std::to_string(option.samples)+"×",std::to_string(option.filter)+"×"};
        for (int j=0;j<4;++j) b.label(positions[j+1],y+17,values[j],15,selected?white:ink,Face::mono,172,Align::centre);
    }
    b.label(202,397,f.b.software()?"3D graphics settings apply when OpenGL is active.":"MSAA and filtering depend on GPU support.",13,teal);
    b.title(202,439,"PIT CREW",31,ink,530);
    b.label(1078,448,"YOUR TEAM    /    ALL ERAS",13,red,Face::mono,475,Align::right,1);
    for (int i=0;i<4;++i) {
        const auto id="pit-outfit"+std::to_string(i);
        const bool selected=settings.crew==i;
        const Box tile{202.f+i*222,482,210,94};
        const bool hover=b.link(id,tile,'4'+i);
        f.actions[id]=[&f,i]{selectSetting(f,3+i);};
        b.rect(tile,selected?teal:hover?tint:paper);
        b.border(tile,selected?teal:line);
        b.picture({tile.x+1,tile.y+1,78,92},78,92,settings.faces[i]);
        const Colour colour=selected?white:ink;
        b.border({tile.x+90,501,23,22},colour);
        b.label(tile.x+101,506,std::to_string(i+4),12,colour,Face::mono,16,Align::centre);
        b.label(tile.x+90,539,upper(pitOutfits[i]),14,colour,Face::mono,115);
        if (selected) {
            b.rule({tile.x+168,512},{tile.x+175,518},white,2);
            b.rule({tile.x+175,518},{tile.x+189,504},white,2);
        }
    }
    b.label(202,617,f.b.software()?"Select a pit crew with 4–7.":"Click a choice or press 1–7.",18,ink,Face::bold);
    f.button({"garage","BACK   ESC",VK_ESCAPE},{905,606,173,42});
    b.link("garage",{},VK_F10);
}
} // namespace df::ui
