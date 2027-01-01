#include "gl.hpp"
#include "window.hpp"
#include "capture.hpp"
#include "front.hpp"
#include "creator_ui.hpp"
#include "circuits_1989.hpp"
#include "creator_ui_internal.hpp"
#include "drive_ui_internal.hpp"
#include "render.hpp"

#include <algorithm>
#include <chrono>
#include <fstream>
#include <iostream>

using namespace df;
using namespace df::ui;
using namespace df::desktop;

namespace {
void require(bool okay,std::string detail) {
    if (!okay) throw std::runtime_error(std::move(detail));
}

struct Review {
    Front& f;
    Window& window;
    fs::path output;
    bool captures;

    void frame(std::string_view name={}) {
        f.render(width,height);
        gl::check("creator desktop frame");
        if (captures && !name.empty()) capturePng(output/(std::string(name)+".png"),width,height);
        window.flip();
    }
    void key(int input,bool okay=true) {
        f.key(input);f.held[input]=false;
        require(f.error.empty()==okay,"Unexpected keyboard result on "+f.page+": "+f.error);
        frame();
    }
    Box control(std::string_view id) const {
        const auto link=std::ranges::find(f.b.links,id,&Link::id);
        require(link!=f.b.links.end(),"Missing "+std::string(id)+" on "+f.page+": "+f.error);
        return link->bounds;
    }
    void click(float x,float y,bool okay=true) {
        f.click(width,height,int(x),int(y));
        require(f.error.empty()==okay,"Unexpected pointer result on "+f.page+": "+f.error);
        frame();
    }
    void press(std::string_view id,bool okay=true) {
        const auto box=control(id);
        require(f.b.action({box.cx(),box.cy()})==id,"Control is covered: "+std::string(id));
        click(box.cx(),box.cy(),okay);
    }
    void path(const fs::path& filename,bool okay=true) {
        press("creator-filename");
        f.held[VK_CONTROL]=true;f.key('A');f.held[VK_CONTROL]=false;
        for (const auto c:filename.wstring()) f.character(c);
        key(VK_RETURN,okay);
    }
    Point pixels(Box area,float x,float y) const { return {area.x+area.w*x/768,area.y+area.h*y/480}; }
    void stamp(Box area,float x,float y,bool okay=true) {
        const auto p=pixels(area,x,y);
        click(p.x,p.y,okay);
    }
    void paint(std::initializer_list<Point> points) {
        const auto area=control("creator-brush");
        bool first=true;
        for (const auto p:points) {
            const auto q=pixels(area,p.x,p.y);
            if (first) {f.click(width,height,int(q.x),int(q.y));first=false;}
            else f.drag(width,height,int(q.x),int(q.y));
        }
        f.dragging={};
        require(f.error.empty(),f.error);
        frame();
    }
};
}

int wmain(int argc,wchar_t** argv) try {
    const bool captures=argc==5 && std::wstring_view(argv[4])==L"--captures";
    require(argc==4 || captures,"Usage: creator-ui-tests.exe ASSETS ADELAIDE_PACK WORKING_DIR [--captures]");
    const auto root=fs::canonical(argv[1]),packed=fs::canonical(argv[2]);
    const auto output=fs::absolute(argv[3])/("creator-ui-review-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    const auto home=output/"home";
    require(_wputenv_s(L"DOWNFORCE_HOME",home.c_str())==0,"Could not isolate the creator test data directory.");
    fs::create_directories(output);
    const auto incoming=output/"incoming";
    fs::create_directories(incoming);
    const auto modelFile=fs::is_regular_file(root/"Adelaide.dfai")?root/"Adelaide.dfai":root/"assets"/"Adelaide.dfai";
    const auto data=fs::is_directory(root/"data")?root/"data":root/"downforce"/"data";
    auto model=drivers::loadModel(modelFile,data);
    Window window(GetModuleHandleW(nullptr),true);
    Renderer renderer(packed);
    Front f(root,home,model,true,true);
    f.state<Renderer*>("renderer")=&renderer;
    Review r{f,window,output,captures};
    r.frame("Garage");r.key('A');r.frame("Circuit Guide");
    const auto originalTrack=f.circuitIndex;
    r.key('1');
    require(f.circuit.path.stem()==fs::path(circuits1989.front()),"The 1989 guide did not open on the first round.");
    r.key(VK_LEFT);
    require(f.circuit.adelaide,"The 1989 guide did not wrap to Adelaide.");
    r.key(VK_RIGHT);
    r.frame("1989 Season");
    for (size_t i=0;i<circuits1989.size();++i) {
        const auto file=std::string(circuits1989[i])+".json";
        const auto it=std::ranges::find(f.circuits,fs::path(file),&fs::path::filename);
        require(it!=f.circuits.end(),"Missing season venue "+file);
        const std::string id="track"+std::to_string(it-f.circuits.begin());
        const auto box=r.control(id);
        require(f.b.action({box.cx(),box.cy()})==id,"Covered season row for "+file);
        if (i==2 || captures) {
            r.press(id);
            require(f.circuit.path.filename()==file,"Selected the wrong season venue for "+file);
            r.frame("Guide "+std::string(circuits1989[i]));
        }
    }
    r.press("season-1989");
    require(!f.state<bool>("guide-1989"),"Failed to return to the full circuit list.");
    f.loadTrack(originalTrack);r.frame();
    r.key('I');require(f.page=="creator-import","Circuit guide I did not enter the workshop.");
    r.key(VK_ESCAPE);require(f.page=="guide","Workshop did not return to the circuit guide.");
    r.key(VK_ESCAPE);r.key('T');
    require(f.page=="creator-edit","Garage T did not enter Set Start.");
    r.frame("Goldstone Start");
    const auto oldKey=f.recordId;
    r.key('D');r.frame("Goldstone Reversed");r.key(VK_ESCAPE);
    require(!f.circuit.reverse && f.recordId==oldKey,"Cancel changed the selected circuit.");
    r.key('T');r.key('D');r.key(VK_RETURN);
    require(f.circuit.reverse && f.recordId!=oldKey,"Reversed route did not update the record key.");
    f.loadTrack(f.circuitIndex);
    require(f.circuit.reverse,"Session edit was lost after selecting the circuit again.");

    r.key('I');r.frame("Workshop");r.key('N');
    r.paint({{130,107},{634,107},{668,119},{690,156},{690,325},{668,362},{634,374},
             {130,374},{96,362},{74,325},{74,156},{96,119},{130,107}});
    r.key('3');r.paint({{270,107},{330,107}});r.key(VK_BACK);r.key('1');
    r.frame("Paint Road");r.key(VK_RETURN);
    require(f.page=="creator-edit" && r.control("creator-use").w>0,"Closed painted road did not auto-trace.");
    r.stamp(r.control("creator-map"),500,107);
    r.key('D');r.key(VK_RETURN);
    const auto painted=home/"circuits"/"Copper Vale.png";
    r.path(painted);
    require(f.page=="garage" && f.circuit.path==painted && f.circuit.reverse,"Paint did not save and activate.");
    require(fs::is_regular_file(creator::sibling(painted,".route.json")),"Paint did not export an adjacent route file.");
    const auto fresh=Circuit::load(painted);
    require(fresh.edits()==f.circuit.edits() && fresh.recordKey()==f.recordId,"Fresh load lost the painted start or direction.");
    require(std::abs(fresh.route.front().x-250)<2,"The clicked start position did not reach the saved circuit.");
    r.frame("Custom Circuit Garage");
    r.key(VK_SPACE);
    auto& solo=driving::session(f);
    require(solo.race && driving::course(solo).recordKey()==fresh.recordKey(),"Solo Test did not consume the exported circuit.");
    f.held[VK_UP]=true;
    for (int i=0;i<240;++i) f.tick(1./120);
    f.held[VK_UP]=false;
    require(solo.race->ticks()>=225 && solo.race->lapTimer(0)->active,"Custom circuit could not start a timed lap.");
    r.frame("Custom Solo");r.key(VK_ESCAPE);r.key('G');
    require(f.page=="garage","Could not return from the custom track.");

    const auto manual=incoming/"Manual Loop.png";
    std::vector<std::uint8_t> cells(768*480);
    for (int y=75;y<409;++y) std::fill_n(cells.begin()+y*768+78,610,std::uint8_t{1});
    savePaintedCircuit(manual,768,480,cells);
    savePaintedCircuit(creator::sibling(manual,".height.png"),768,480,cells);
    const auto original=fs::file_size(manual);
    require(Circuit::load(manual).route.empty(),"Manual fixture unexpectedly auto-traced.");
    f.circuits.push_back(manual);
    f.go("guide");f.loadTrack(f.circuits.size()-1);r.frame();
    require(f.page=="creator-edit" && r.control("creator-close-loop").w>0,"The guide did not reopen an untraced PNG.");
    r.key(VK_ESCAPE);require(f.page=="guide","Cancelling a guide import lost the originating page.");
    r.key(VK_ESCAPE);
    r.key('I');r.key('O');r.path(creator::sibling(manual,".height.png"),false);
    require(f.error.find("base circuit PNG")!=std::string::npos,"Import accepted a layer as a circuit.");
    r.key(VK_RETURN);r.path(manual);
    const auto area=r.control("creator-map");
    r.stamp(area,10,10,false);r.key(VK_RETURN);
    r.key(VK_RETURN,false);r.key(VK_RETURN);
    r.stamp(area,160,133);r.stamp(area,618,133);r.stamp(area,618,360);r.stamp(area,160,360);
    r.key(VK_BACK);r.stamp(area,160,360);
    f.hover(width,height,-1,-1);r.frame("Manual Trace");
    r.key(VK_RETURN);r.key('D');r.key('X');
    const auto traced=home/"circuits"/"Pine Survey.png";
    r.path(traced);
    const auto again=Circuit::load(traced);
    require(again.reverse && again.edits()["manual"].size()==4 && again.layers.contains("height"),
            "Manual route or height layer failed to reload.");
    require(fs::file_size(manual)==original && !fs::exists(creator::sibling(manual,".route.json")),"Export modified the source.");
    r.key('X');r.path(traced,false);r.key(VK_RETURN);r.key(VK_ESCAPE);r.key(VK_ESCAPE);

    const auto spec=Json::parse(R"({"name":"West Dock","width_m":12,"radius_m":35,"corners":[{"x":0,"y":0},{"x":280,"y":0},{"x":280,"y":180},{"x":0,"y":180}]})");
    const auto designed=incoming/"West Dock.json";
    saveCircuitDesign(designed,spec);
    creatorImport(f,designed);r.frame("Designed Start");
    r.key('R');r.path(output/"West Dock.svg");
    require(fs::is_regular_file(output/"West Dock.geometry.json") && read_json(output/"West Dock.report.json").is_object(),
            "Design views did not export a report and geometry.");
    r.key('W');r.key('2');r.frame("Venue Runoff");r.key(VK_RETURN);
    require(f.circuit.worksLevel==1 && !f.circuit.apron.empty(),"Paved venue preview did not reach the garage circuit.");
    r.key('T');r.key('W');r.key('4');r.frame("Venue Chicane");r.key(VK_RETURN);
    require(f.circuit.worksLevel==3 && !f.circuit.apron.empty() && !f.circuit.worksMarkers.empty(),
            "The combined runoff and chicane did not alter the standalone test venue.");
    r.key('T');r.key('W');r.key('1');r.key(VK_RETURN);
    require(f.circuit.worksLevel==0,"Reopening the venue test could not restore the base circuit.");

    const auto local=std::ranges::find(f.circuits,painted);
    require(local!=f.circuits.end(),"Saved circuit did not enter the circuit guide.");
    f.loadTrack(std::size_t(local-f.circuits.begin()));r.frame();
    r.key('I');r.key('P');r.key('O');
    const auto partial=incoming/"custom.json";
    fs::create_directories(incoming/"portraits");
    fs::copy_file(manual,incoming/"portraits"/"Kit Arden.png");
    write_json_atomic(partial,Json::object({{"rules",Json::object({{"points",Json::array({10,6,4,3,2,1})}})},
        {"portraits",Json::object({{"Kit Arden","Kit Arden.png"}})}}));
    r.path(partial);r.key(VK_RIGHT);r.press("creator-set-round");r.key('V');r.frame("Custom GP1 Pack");
    r.key('X');r.path(output/"portable-pack");
    require(fs::is_regular_file(output/"portable-pack"/"circuits"/"Copper Vale.route.json"),"Portable pack did not include custom route.");
    r.key(VK_RETURN);r.press("proceed");
    auto config=career::Config::load(home);
    require(config.document()["calendar"][0].as_string()=="Copper Vale" && config.host("Copper Vale")==1 &&
            config.document()["rules"]["points"][0].get<int>()==10,"Installed settings did not reach the new career.");
    auto options=career::defaultsFor(career::Mode::GP1);
    const auto campaign=career::Career::create(options,config);
    require(campaign.campaign()["config"]["calendar"][0].as_string()=="Copper Vale","Signed career ignored installed calendar.");
    r.key(VK_ESCAPE);r.key(VK_ESCAPE);r.key('K');r.key(VK_F4);r.frame("GP1 Charter");
    require(f.page=="charter" && f.config.document()==config.document(),"Normal GP1 charter did not load the installed custom pack.");
    const auto importedHome=output/"portable-home";
    const auto portable=creator::readPack(output/"portable-pack"/"gp1.json");
    creator::installPack(portable,root/"circuits",importedHome);
    const auto imported=career::circuitPath(root/"circuits","Copper Vale",importedHome);
    require(Circuit::load(imported).edits()==fresh.edits(),"Installing portable pack lost the circuit route.");
    require(fs::is_regular_file(importedHome/"portraits"/"Kit Arden.png"),"Portable pack omitted its custom portrait.");
    const auto current=read_json(importedHome/"gp1.json");
    auto missing=portable.settings.document();
    missing["venues"]["Missing Test Circuit"]=0;
    try {
        creator::installPack({career::Config(std::move(missing)),portable.source},root/"circuits",importedHome);
        throw std::logic_error("Missing venue was accepted.");
    } catch (const std::runtime_error& e) {
        require(std::string(e.what()).find("Missing circuit Missing Test Circuit")!=std::string::npos,e.what());
    }
    require(read_json(importedHome/"gp1.json")==current,"Invalid pack replaced the active settings.");
    const auto conflictHome=output/"conflicting-home";
    const auto portrait=conflictHome/"portraits"/"Kit Arden.png";
    write_file_atomic(portrait,"existing player portrait");
    write_json_atomic(conflictHome/"gp1.json",Json::object());
    try {
        creator::installPack(portable,root/"circuits",conflictHome);
        throw std::logic_error("Conflicting portrait was overwritten.");
    } catch (const std::runtime_error& e) {
        require(std::string(e.what()).find("A different file already exists")!=std::string::npos,e.what());
    }
    require(!fs::exists(conflictHome/"circuits"/"Copper Vale.png") && read_json(conflictHome/"gp1.json").empty(),
            "The failed portable install kept files from its interrupted copy.");

    f.go("garage");r.frame();r.key('3');
    const auto until=std::chrono::steady_clock::now()+std::chrono::seconds(80);
    while (f.busy() && std::chrono::steady_clock::now()<until) {
        std::this_thread::sleep_for(std::chrono::milliseconds(10));f.tick(0);
    }
    require(!f.busy() && f.error.empty(),"Custom circuit race preparation failed: "+f.error);
    require(f.page=="live" && f.recording && f.recording->weekend().race().cars.size()==6,
            "Custom layout did not start the six-car preview race.");
    r.frame("Custom Grid");
    auto& weekend=f.recording->weekend();
    const int startTicks=weekend.countdown()+300;
    for (int i=0;i<startTicks;++i) f.tick(1./120);
    require(f.error.empty() && weekend.race().ticks()>=299,"Custom race did not advance after the grid countdown: "+f.error);
    for (int slice=0;slice<1800 && !weekend.done() && f.error.empty();++slice) f.tick(.2);
    require(f.error.empty() && weekend.complete(),"Custom race did not finish its simulated three-lap preview: "+f.error);
    const auto classified=std::ranges::count_if(weekend.result().finish,[](const auto& time){return time.has_value();});
    require(classified>0,"No driver finished the painted circuit race.");
    r.frame("Custom Race Results");
    std::cout<<"PASS creator controls, route validation, fresh loads, solo timing, venue runoff, GP1 pack and three-lap custom race\n"
             <<"Custom race finishers: "<<classified<<"/6\n"
             <<"Evidence: "<<creator::pathText(output)<<'\n';
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';return 1;
}
