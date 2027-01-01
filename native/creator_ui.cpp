#include "gl.hpp"
#include "creator_ui.hpp"
#include "creator_ui_internal.hpp"

#include <commdlg.h>

#include <algorithm>
#include <array>
#include <cmath>

namespace df::ui {
namespace creator {
namespace {
constexpr Box mapSpace{46,108,815,554};
constexpr Box rail{912,108,316,554};
constexpr std::array<Colour,3> colours{0xb1b792,0xf9f4de,ink};
constexpr std::array tools{"ROAD", "RUNOFF", "BARRIER"};
constexpr std::array<std::uint8_t,3> pigments{1,0,2};

enum class FileMode { circuit, layout, design, pack, packFolder };

struct Stroke {
    std::vector<std::pair<std::size_t,std::uint8_t>> cells;
};

struct Sheet {
    Input input;
    std::optional<Circuit> draft, venue;
    std::vector<CircuitPoint> points;
    bool manual=false, canChicane=false;
    std::string editBack="garage", workshopBack="garage";
    std::vector<std::uint8_t> canvas;
    int columns=0, rows=0, brush=20, tool=0;
    std::vector<Stroke> undo;
    std::optional<Point> last;
    std::vector<unsigned char> image;
    int imageWidth=0, imageHeight=0;
    bool redraw=true;

    FileMode mode=FileMode::circuit;
    std::wstring filename;
    std::string fileBack="creator-import",packBack="creator-import";
    bool typing=false,replace=false;
    Pack pack;
    bool packLoaded=false;
    std::size_t round=0;
    int host=0;
    std::optional<std::size_t> custom;
};

Sheet& sheet(Front& f) { return f.state<Sheet>("circuit creator"); }

struct Map {
    Box box;
    float pixels;
    Map(int columns,int rows) : pixels(std::min(mapSpace.w/columns,mapSpace.h/rows)) {
        box={mapSpace.cx()-columns*pixels*.5f,mapSpace.cy()-rows*pixels*.5f,columns*pixels,rows*pixels};
    }
    Point cell(Point at) const { return {(at.x-box.x)/pixels,(at.y-box.y)/pixels}; }
    CircuitPoint world(Point at) const {
        const auto p=cell(at);
        return {p.x/Circuit::cellsPerMetre,p.y/Circuit::cellsPerMetre};
    }
    Point screen(CircuitPoint at) const {
        return {box.x+float(at.x)*pixels*Circuit::cellsPerMetre,box.y+float(at.y)*pixels*Circuit::cellsPerMetre};
    }
};

void row(Front& f,std::string id,std::string title,int key,float y,Action action,bool enabled=true) {
    f.button({std::move(id),std::move(title),key,enabled?Style::normal:Style::inactive},
             {rail.x,y,rail.w,43},enabled?std::move(action):Action{});
}

void back(Front& f,std::string label,Action action) {
    f.button({"creator-back","ESC  "+std::move(label),VK_ESCAPE,Style::soft},{47,706,151,33},std::move(action));
}

void frame(Front& f,std::string_view label) {
    f.b.header("CIRCUIT SETUP",1967,label,false);
    f.b.rect({885,78,1,616},ink);
    f.b.rect({22,694,1236,1},ink);
}

void legend(Board& b,std::string_view text="1 px = 0.5 m   /   White road   Green runoff   Black barriers") {
    b.label(220,718,text,13,dim,Face::mono,992);
}

void raster(Front& f,Sheet& s,const Map& map,std::span<const std::uint8_t> cells,int columns,int rows,
            std::span<const std::uint8_t> apron={}) {
    auto& b=f.b;
    if (s.redraw) {
        s.imageWidth=std::max(1,static_cast<int>(std::round(map.box.w)));
        s.imageHeight=std::max(1,static_cast<int>(std::round(map.box.h)));
        s.image.resize(std::size_t(s.imageWidth)*s.imageHeight*4);
        for (int y=0;y<s.imageHeight;++y) for (int x=0;x<s.imageWidth;++x) {
            const int cx=std::min(columns-1,int((x+.5f)*columns/s.imageWidth));
            const int cy=std::min(rows-1,int((y+.5f)*rows/s.imageHeight));
            const auto cell=std::size_t(cy)*columns+cx;
            const auto rgb=!apron.empty() && apron[cell]?0xb8b4a2:colours[cells[cell]];
            const auto ix=(std::size_t(y)*s.imageWidth+x)*4;
            s.image[ix]=static_cast<unsigned char>(rgb>>16);
            s.image[ix+1]=static_cast<unsigned char>(rgb>>8);
            s.image[ix+2]=static_cast<unsigned char>(rgb);
            s.image[ix+3]=255;
        }
        s.redraw=false;
    }
    b.picture(map.box,s.imageWidth,s.imageHeight,s.image);
    b.border(map.box,ink);
}

void arrow(Board& b,Point origin,CircuitPoint direction) {
    const double norm=direction.length();
    if (norm<.001) return;
    Point v{float(direction.x/norm),float(direction.y/norm)},n{-v.y,v.x};
    b.triangle(origin+v*10,origin-v*6+n*5,origin-v*6-n*5,red);
}

void routeDrawing(Board& b,const Map& map,const Circuit& course) {
    if (course.route.empty()) return;
    auto last=map.screen(course.route.back());
    for (const auto point:course.route) {
        const auto next=map.screen(point);
        if (std::hypot(next.x-last.x,next.y-last.y)<.85f) continue;
        b.rule(last,next,teal,2);
        last=next;
    }
    b.rule(last,map.screen(course.route.back()),teal,2);
    for (std::size_t i=1;i<course.gates.size();++i)
        b.rule(map.screen(course.gates[i].a),map.screen(course.gates[i].b),teal,2);
    const auto count=course.route.size();
    for (std::size_t third=0;third<3;++third) {
        const auto i=(third*count/3+std::min(std::size_t(20),count/8))%count;
        arrow(b,map.screen(course.route[i]),course.route[i]-course.route[(i+count-2)%count]);
    }
    const auto& start=course.gates.front();
    b.rule(map.screen(start.a),map.screen(start.b),red,5);
    const auto at=map.screen(start.center);
    b.rule(at,at+Point{0,-34},ink,2);
    for (int y=0;y<2;++y) for (int x=0;x<4;++x)
        b.rect({at.x+5.f*x,at.y-35.f+5*y,5,5},(x+y)%2?ink:card);
}

void mark(Front& f,Sheet& s,const Map& map) {
    auto& track=*s.draft;
    const auto p=map.world(f.b.cursor);
    if (track.surfaceAt(p.x,p.y)!=DrivingSurface::road) throw std::runtime_error("Click on the white road.");
    if (!s.manual) track.setStart(p.x,p.y,track.reverse);
    else if (s.points.empty() || (p-s.points.back()).length()>.25) s.points.push_back(p);
}

void beginDraft(Front& f,Circuit track,std::string backPage) {
    auto& s=sheet(f);
    s.input=Input{track.path};
    s.points.clear();
    s.manual=track.route.empty();
    s.editBack=std::move(backPage);
    s.venue.reset();
    s.draft=std::move(track);
    s.redraw=true;
    f.go("creator-edit");
}

std::size_t registerTrack(Front& f,const fs::path& source) {
    const auto path=fs::weakly_canonical(source);
    const auto it=std::ranges::find_if(f.circuits,[&](const fs::path& entry){return fs::weakly_canonical(entry)==path;});
    const auto index=static_cast<std::size_t>(it-f.circuits.begin());
    if (it==f.circuits.end()) f.circuits.push_back(path);
    return index;
}

void adopt(Front& f,Circuit track,bool remember) {
    f.circuitIndex=registerTrack(f,track.path);
    if (remember) f.state<Routes>("creator session routes").session[fs::weakly_canonical(track.path)]=track.edits();
    f.recordId=track.recordKey();
    f.circuit=std::move(track);
    f.go("garage");
}

std::wstring suggested(Front& f,const Input& input,std::string_view extension) {
    fs::path filename=input.source.empty()?fs::path("New Circuit"):input.source.stem();
    filename+=extension;
    return (f.home/"circuits"/filename).wstring();
}

void chooseFile(Front& f,FileMode mode,std::string backPage,std::wstring filename={}) {
    auto& s=sheet(f);
    s.mode=mode;
    s.fileBack=std::move(backPage);
    s.filename=std::move(filename);
    s.typing=false;
    s.replace=false;
    f.go("creator-file");
}

void editor(Front& f,Sheet& s) {
    auto& b=f.b;
    auto& track=*s.draft;
    frame(f,"TRACK EDITOR");
    const Map map(track.columns,track.rows);
    raster(f,s,map,track.cells,track.columns,track.rows,track.apron);
    if (s.manual) {
        for (std::size_t i=1;i<s.points.size();++i)
            b.rule(map.screen(s.points[i-1]),map.screen(s.points[i]),teal,2);
        if (!s.points.empty() && map.box.contains(b.cursor)) b.rule(map.screen(s.points.back()),b.cursor,teal);
        for (std::size_t i=0;i<s.points.size();++i)
            b.ellipse(map.screen(s.points[i]),4,4,i?ink:red,1,12);
    } else routeDrawing(b,map,track);
    b.link("creator-map",map.box);
    f.actions["creator-map"]=[&f,&s,map]{if (map.box.contains(f.b.cursor)) mark(f,s,map);};
    b.title(rail.x,118,upper(track.name),38,ink,rail.w);
    b.label(rail.x,192,s.manual?"TRACE ROUTE":"START LINE",17,red,Face::mono,rail.w,Align::left,2);
    b.body({rail.x,230,rail.w,122},s.manual ?
           "Click along the white road in driving order. Begin at the start, add points through every bend, then close the loop." :
           "Click the white road to place the start line. Arrows show the driving direction. Short marks are required gates.",15,ink,Face::body,24);
    b.label(rail.x,357,s.manual?std::to_string(s.points.size())+" points":
            fixed(track.length/1000,3)+" km   /   "+std::to_string(track.gates.size()-1)+" gates",16,teal);
    b.rect({rail.x,394,rail.w,1},line);
    if (s.manual) {
        row(f,"creator-undo-point","UNDO POINT   BACKSPACE",VK_BACK,408,[&s]{if (!s.points.empty()) s.points.pop_back();});
        row(f,"creator-clear-points","CLEAR POINTS",0,460,[&s]{s.points.clear();});
    } else {
        row(f,"creator-reverse","REVERSE DIRECTION   D",'D',408,[&track]{
            const auto p=track.route.front();track.setStart(p.x,p.y,!track.reverse);
        });
        if (!track.designHalfWidth) row(f,"creator-manual","TRACE MANUALLY",0,460,[&s]{s.manual=true;s.points.clear();});
        else row(f,"creator-design-report","EXPORT DESIGN MAP   R",'R',460,[&f]{
            chooseFile(f,FileMode::design,"creator-edit");
        });
    }
    if (!track.designHalfWidth) row(f,"creator-paint","PAINT SURFACES   P",'P',512,[&f]{creatorEnter(f,"creator-paint");});
    else if (!track.decks.empty()) b.label(rail.x,524,"OVERPASS ROUTE LOADED",12,teal,Face::mono,rail.w,Align::left,1);
    if (!s.manual && !track.route.empty()) {
        const Box extra{rail.x,556,rail.w,31};
        f.button({"creator-works","VENUE WORKS",'W',Style::soft},extra.column(0,2,8),[&f]{creatorEnter(f,"creator-works");});
        f.button({"creator-export","EXPORT LAYOUT",'X',Style::soft},extra.column(1,2,8),[&f,&s]{
            chooseFile(f,FileMode::layout,"creator-edit",suggested(f,s.input,s.draft->designHalfWidth?".json":".png"));
        });
    }
    f.primary(s.manual?"creator-close-loop":"creator-use",{rail.x,600,rail.w,60},
              s.manual?"CLOSE LOOP":s.input.paint.empty()?"USE CIRCUIT":"SAVE CIRCUIT",[&f,&s]{
        if (s.manual) {
            s.draft->setRoute(s.points);
            s.manual=false;
        } else if (!s.input.paint.empty()) {
            chooseFile(f,FileMode::layout,"creator-edit",suggested(f,s.input,".png"));
        } else adopt(f,*s.draft,true);
    });
    back(f,"BACK",[&f,&s]{f.go(s.editBack);});
    legend(b,track.layers.contains("height") ? "Height map loaded   /   1 px = 0.5 m   /   White road   Green runoff   Black barriers" :
           "1 px = 0.5 m   /   White road   Green runoff   Black barriers");
}

void stamp(Sheet& s,Point p) {
    const double radius=s.brush*.5;
    const int left=std::max(0,int(std::floor(p.x-radius))), top=std::max(0,int(std::floor(p.y-radius)));
    const int right=std::min(s.columns-1,int(std::ceil(p.x+radius))), bottom=std::min(s.rows-1,int(std::ceil(p.y+radius)));
    const auto value=pigments[std::size_t(s.tool)];
    auto& edits=s.undo.back().cells;
    for (int y=top;y<=bottom;++y) for (int x=left;x<=right;++x) {
        const double dx=x+.5-p.x,dy=y+.5-p.y;
        if (dx*dx+dy*dy>radius*radius) continue;
        const auto cell=std::size_t(y)*s.columns+x;
        if (s.canvas[cell]==value) continue;
        edits.emplace_back(cell,s.canvas[cell]);
        s.canvas[cell]=value;
        s.redraw=true;
    }
}

void brush(Front& f,Sheet& s,const Map& map) {
    if (!map.box.contains(f.b.cursor)) {s.last.reset();return;}
    const auto to=map.cell(f.b.cursor);
    const auto from=s.last.value_or(to);
    const auto delta=to-from;
    const int count=std::max(1,int(std::ceil(std::hypot(delta.x,delta.y)/std::max(1.f,s.brush*.2f))));
    for (int i=1;i<=count;++i) stamp(s,from+delta*(float(i)/count));
    s.last=to;
}

void beginPaint(Front& f,bool blank) {
    auto& s=sheet(f);
    s.columns=blank?768:s.draft->columns;
    s.rows=blank?480:s.draft->rows;
    if (blank) {
        s.input=Input{};
        s.editBack="creator-import";
        s.canvas.assign(std::size_t(s.columns)*s.rows,0);
        s.draft.reset();
    } else s.canvas=s.draft->cells;
    s.undo.clear();s.last.reset();s.redraw=true;s.tool=0;s.brush=20;
    f.go("creator-canvas");
}

void paintPage(Front& f,Sheet& s) {
    auto& b=f.b;
    frame(f,"PAINT CIRCUIT");
    const Map map(s.columns,s.rows);
    raster(f,s,map,s.canvas,s.columns,s.rows);
    if (map.box.contains(b.cursor)) {
        const float radius=s.brush*.5f*map.pixels;
        b.clip(map.box);
        b.ellipse(b.cursor,radius,radius,colours[pigments[std::size_t(s.tool)]],.56f);
        b.cross(b.cursor,4);
        b.unclip();
    }
    b.link("creator-brush",map.box);
    f.actions["creator-brush"]=[&f,&s,map]{
        if (!map.box.contains(f.b.cursor)) return;
        if (s.undo.size()==16) s.undo.erase(s.undo.begin());
        s.undo.emplace_back();s.last.reset();
        f.dragging=[&f,&s,map](float){brush(f,s,map);};
        brush(f,s,map);
    };
    b.title(rail.x,118,"PAINT CIRCUIT",35,ink,rail.w);
    b.body({rail.x,180,rail.w,97},"Drag to paint. Draw a closed road loop and leave room for the grid. Barriers and runoff can be painted over any surface.",15,ink,Face::body,23);
    for (int i=0;i<3;++i) f.select("creator-pigment"+std::to_string(i),{rail.x,278.f+43*i,rail.w,37},
        std::to_string(i+1)+"  "+tools[std::size_t(i)],'1'+i,s.tool==i,[&s,i]{s.tool=i;});
    b.label(rail.x,424,"BRUSH DIAMETER",11,teal,Face::mono,rail.w,Align::left,1);
    f.arrows("creator-width",{rail.x,448,rail.w,36},std::to_string(s.brush)+" px   /   "+fixed(s.brush*.5)+" m",
        [&s]{s.brush=std::max(2,s.brush-2);},[&s]{s.brush=std::min(100,s.brush+2);},VK_OEM_MINUS,VK_OEM_PLUS);
    row(f,"creator-undo-stroke","UNDO STROKE   BACKSPACE",VK_BACK,512,[&s]{
        for (const auto& [cell,value]:s.undo.back().cells) s.canvas[cell]=value;
        s.undo.pop_back();s.redraw=true;
    },!s.undo.empty());
    f.primary("creator-survey",{rail.x,600,rail.w,60},"FIND ROUTE",[&f,&s]{
        Input input{s.input.source,s.columns,s.rows,s.canvas};
        auto track=readPaint(input,f.home);
        if (s.draft) track.name=s.draft->name;
        s.input=std::move(input);
        s.draft=std::move(track);
        s.manual=s.draft->route.empty();s.points.clear();s.redraw=true;
        f.go("creator-edit");
    });
    back(f,"BACK",[&f,&s]{s.redraw=true;f.go(s.draft?"creator-edit":"creator-import");});
    legend(b);
}

void venuePage(Front& f,Sheet& s) {
    auto& b=f.b;
    auto& track=*s.venue;
    frame(f,"VENUE WORKS");
    const Map map(track.columns,track.rows);
    raster(f,s,map,track.cells,track.columns,track.rows,track.apron);
    routeDrawing(b,map,track);
    for (const auto point:track.worksMarkers) b.cross(map.screen(point),8);
    b.title(rail.x,118,"VENUE WORKS",34,ink,rail.w);
    b.body({rail.x,178,rail.w,108},"Preview the same runoff and chicane work available to a GP1 host. Use the test layout for a standalone track session.",15,ink,Face::body,24);
    b.label(rail.x,308,fixed(track.length/1000,3)+" km   /   "+std::to_string(track.gates.size()-1)+" gates",16,teal);
    constexpr std::array labels{"STANDARD CIRCUIT","PAVED RUNOFF","CHICANE","RUNOFF AND CHICANE"};
    for (unsigned i=0;i<labels.size();++i) {
        const Box box{rail.x,348.f+i*49,rail.w,42};
        if (i>=2 && !s.canChicane) f.button({"creator-venue-unavailable",labels[i],0,Style::inactive},box);
        else f.select("creator-venue"+std::to_string(i),box,labels[i],'1'+int(i),i==track.worksLevel,[&s,i]{
            auto changed=*s.draft;
            changed.prepareVenue(i);
            s.venue=std::move(changed);s.redraw=true;
        });
    }
    if (!s.input.paint.empty()) b.label(rail.x,553,"Save the circuit before testing.",12,dim);
    else if (!s.canChicane) b.label(rail.x,553,"No safe corridor for a chicane.",12,dim);
    f.button({"creator-test-venue","USE TEST LAYOUT  ENTER",VK_RETURN,s.input.paint.empty()?Style::accept:Style::inactive},
             {rail.x,600,rail.w,60},[&f,&s]{adopt(f,*s.venue,false);});
    back(f,"EDITOR",[&f,&s]{s.redraw=true;f.go("creator-edit");});
    legend(b);
}

void importPage(Front& f,Sheet& s) {
    auto& b=f.b;
    b.header("CIRCUIT SETUP",1967,"CREATOR");
    b.title(51,113,"CIRCUIT WORKSHOP",47,ink,1174);
    b.label(52,180,"Paint, import and prepare the next circuit.",17,dim,Face::body);
    const Box tiles{51,238,1174,358};
    constexpr std::array captions{"IMPORT CIRCUIT","PAINT CIRCUIT","GP1 DATA PACK"};
    constexpr std::array descriptions{
        "Open a painted PNG or Track Designer JSON. Drop the base file here or choose its location. Matching PNG layers load automatically.",
        "Paint the road, runoff and barriers at half a metre per pixel. Trace the route and place its timing gates before saving.",
        "Open a GP1 preset, choose the opening calendar, check its venue files and install it for a new career."};
    constexpr std::array ids{"creator-open-layout","creator-new-paint","creator-pack"};
    constexpr std::array buttons{"OPEN FILE   O","NEW CANVAS   N","DATA PACK   P"};
    constexpr std::array keys{'O','N','P'};
    for (int i=0;i<3;++i) {
        const auto tile=tiles.column(i,3,12);
        b.panel(tile);b.rect({tile.x,tile.y,tile.w,5},i==1?teal:red);
        b.title(tile.x+23,tile.y+38,captions[std::size_t(i)],27,ink,tile.w-46);
        b.body({tile.x+24,tile.y+102,tile.w-48,161},descriptions[std::size_t(i)],17,ink,Face::body,27);
        f.button({ids[std::size_t(i)],buttons[std::size_t(i)],keys[std::size_t(i)],Style::accept},
                 {tile.x+23,tile.bottom()-72,tile.w-46,47});
    }
    back(f,s.workshopBack=="guide"?"CIRCUIT GUIDE":"GARAGE",[&f,&s]{f.go(s.workshopBack);});
}

void loadPack(Front& f,Sheet& s,const fs::path& path) {
    auto loaded=readPack(path);
    s.pack=std::move(loaded);s.packLoaded=true;s.round=0;s.host=0;s.custom.reset();s.typing=false;
    f.go("creator-pack");
}

void fileSubmit(Front& f,Sheet& s) {
    if (s.filename.empty()) throw std::runtime_error("Enter a file or folder path.");
    auto text=s.filename;
    if (text.size()>1 && text.front()==L'"' && text.back()==L'"') text=text.substr(1,text.size()-2);
    const fs::path path(text);
    s.typing=false;s.replace=false;
    switch (s.mode) {
        case FileMode::circuit: creatorImport(f,path);break;
        case FileMode::layout: {
            const bool fromPaint=!s.input.paint.empty();
            auto exported=saveLayout(s.input,*s.draft,path);
            if (fromPaint) adopt(f,std::move(exported),true);
            else {registerTrack(f,exported.path);f.go(s.fileBack);}
            f.notify("Saved "+pathText(path.filename())+" and its route file.");
            break;
        }
        case FileMode::design:
            saveDesignViews(s.input.source,path);
            f.go(s.fileBack);f.notify("Saved design report, geometry and SVG map.");
            break;
        case FileMode::pack: loadPack(f,s,path);break;
        case FileMode::packFolder:
            exportPack(s.pack,f.root/"circuits",f.home,path);
            f.go(s.fileBack);f.notify("Exported GP1 settings and custom assets.");
            break;
    }
}

void browse(Front& f,Sheet& s) {
    std::array<wchar_t,32768> filename{};
    if (s.filename.size()<filename.size()) std::ranges::copy(s.filename,filename.begin());
    const bool open=s.mode==FileMode::circuit || s.mode==FileMode::pack;
    OPENFILENAMEW dialog{};
    dialog.lStructSize=sizeof(dialog);
    dialog.hwndOwner=GetActiveWindow();
    dialog.lpstrFile=filename.data();dialog.nMaxFile=DWORD(filename.size());
    dialog.Flags=OFN_EXPLORER|OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST|(open?OFN_FILEMUSTEXIST:0);
    if (s.mode==FileMode::circuit) dialog.lpstrFilter=L"Circuits (*.png;*.json)\0*.png;*.json\0";
    else if (s.mode==FileMode::design) {dialog.lpstrFilter=L"SVG map (*.svg)\0*.svg\0";dialog.lpstrDefExt=L"svg";}
    else if (s.mode==FileMode::layout && !s.draft->designHalfWidth) {
        dialog.lpstrFilter=L"Painted layout (*.png)\0*.png\0";dialog.lpstrDefExt=L"png";
    } else {dialog.lpstrFilter=L"JSON (*.json)\0*.json\0";dialog.lpstrDefExt=L"json";}
    if (open ? GetOpenFileNameW(&dialog) : GetSaveFileNameW(&dialog)) {
        s.filename=filename.data();
        fileSubmit(f,s);
    } else if (CommDlgExtendedError()) throw std::runtime_error("Could not open the Windows file picker. Enter the path directly.");
}

void filePage(Front& f,Sheet& s) {
    constexpr std::array headings{"IMPORT CIRCUIT","SAVE CIRCUIT","EXPORT DESIGN","OPEN DATA PACK","EXPORT DATA PACK"};
    constexpr std::array notes{
        "Select the base PNG or Track Designer JSON. Matching layers are read next to the base PNG.",
        "Choose a new layout filename. Keep its route file and any PNG layers alongside it.",
        "Choose an SVG filename. The map, geometry and validation report will be written together.",
        "Open a GP1 JSON preset. Custom circuits and portraits can sit in folders beside that file.",
        "Enter a new folder. The export includes gp1.json and the custom assets it uses."};
    const auto index=static_cast<std::size_t>(s.mode);
    auto& b=f.b;
    b.header("FILE WORKSHOP",1967,"CREATOR");
    b.title(51,113,headings[index],45,ink,1174);
    b.body({52,189,1169,108},notes[index],17,ink,Face::body,26);
    const Box fieldBox{52,320,1171,66};
    b.label(fieldBox.x,290,s.mode==FileMode::packFolder?"FOLDER PATH":"FILE PATH",13,teal,Face::mono,870,Align::left,2);
    b.rect(fieldBox,card);b.border(fieldBox,s.typing?red:ink,s.typing?2.f:1.f);
    b.link("creator-filename",fieldBox);
    f.actions["creator-filename"]=[&s]{s.typing=true;s.replace=false;};
    auto display=pathText(fs::path(s.filename));
    if (display.size()>143) display="…"+display.substr(display.size()-140);
    if (s.typing && int(f.seconds*2)%2==0) display+="_";
    b.label(fieldBox.x+16,fieldBox.y+23,display.empty()?"Click to type or paste a path":display,15,display.empty()?dim:ink,
            Face::mono,fieldBox.w-32);
    if (s.mode!=FileMode::packFolder)
        f.button({"creator-browse","BROWSE FILES   B",'B'},{52,412,225,49},[&f,&s]{s.typing=false;browse(f,s);});
    back(f,"BACK",[&f,&s]{s.typing=false;f.go(s.fileBack);});
    const auto text=s.mode==FileMode::circuit || s.mode==FileMode::pack ? "OPEN FILE" : "SAVE FILES";
    f.primary("creator-file-ok",{849,682,374,55},text,[&f,&s]{fileSubmit(f,s);});
}

std::string selectedStem(const Front& f) { return pathText(f.circuit.path.stem()); }

void changeVenue(Front& f,Sheet& s,bool calendar) {
    auto document=s.pack.settings.document();
    auto& venues=document["venues"];
    auto& rounds=document["calendar"].as_array();
    const auto stem=selectedStem(f);
    if (stem.empty()) throw std::runtime_error("Save a circuit before adding it to the pack.");
    // Use the available on-disk layout so a new charter and a standalone
    // session refer to the same course after the game restarts.
    const auto resolved=resolveCircuit(f.root/"circuits",stem,f.home);
    if (!fs::equivalent(resolved,f.circuit.path)) throw std::runtime_error("Save the selected circuit in the local circuits folder first.");
    venues[stem]=s.host;
    if (calendar) {
        const auto previous=std::ranges::find(rounds,Json(stem));
        if (previous==rounds.end()) rounds[s.round]=stem;
        else std::swap(*previous,rounds[s.round]);
    }
    s.pack.settings=career::Config(std::move(document));
    s.custom.reset();
}

void packPage(Front& f,Sheet& s) {
    auto& b=f.b;
    const auto& data=s.pack.settings.document();
    b.header("GP1 DATA PACK",1967,"CREATOR");
    b.title(51,107,"OPENING CALENDAR",40,ink,1174);
    b.label(52,165,s.pack.source.empty()?"BUNDLED SETTINGS":pathText(s.pack.source.filename()),13,teal,Face::mono,731);
    b.label(1225,165,std::to_string(data["venues"].size())+" venues   /   "+std::to_string(data["countries"].size())+" countries",13,teal,Face::mono,450,Align::right);
    for (std::size_t i=0;i<12;++i) {
        const auto& stem=data["calendar"][i].as_string();
        const auto host=s.pack.settings.host(stem);
        f.select("creator-round"+std::to_string(i),{52,199.f+float(i)*36,624,32},
            digits(int(i+1))+"   "+upper(readable(stem))+"   /   "+data["countries"][std::size_t(host)]["name"].as_string(),0,
            s.round==i,[&s,i]{s.round=i;});
    }
    b.panel({705,199,518,430});
    b.label(724,219,"SELECTED GARAGE CIRCUIT",11,teal,Face::mono,478,Align::left,1);
    b.title(724,244,upper(f.circuit.name),26,ink,477);
    const int countries=int(data["countries"].size());
    f.arrows("creator-host",{724,288,480,39},data["countries"][std::size_t(s.host)]["name"].as_string(),
             [&s,countries]{s.host=(s.host+countries-1)%countries;},[&s,countries]{s.host=(s.host+1)%countries;},VK_LEFT,VK_RIGHT);
    f.button({"creator-set-round","SET ROUND   "+digits(int(s.round+1)),0},{724,343,232,40},[&f,&s]{changeVenue(f,s,true);});
    f.button({"creator-reserve","ADD / UPDATE VENUE",0},{972,343,232,40},[&f,&s]{changeVenue(f,s,false);});
    b.rect({724,409,480,1},line);
    f.button({"creator-open-pack","OPEN PACK  O",'O'},{724,427,232,38},[&f]{chooseFile(f,FileMode::pack,"creator-pack");});
    f.button({"creator-default-pack","BUNDLED SETTINGS",0},{972,427,232,38},[&s]{s.pack=Pack{};s.host=0;s.round=0;s.custom.reset();});
    f.button({"creator-validate-pack","VALIDATE PACK  V",'V'},{724,476,232,38},[&f,&s]{
        s.custom=checkPack(s.pack,f.root/"circuits",f.home);
    });
    f.button({"creator-export-pack","EXPORT FOLDER  X",'X'},{972,476,232,38},[&f]{
        chooseFile(f,FileMode::packFolder,"creator-pack",(f.home/"My GP1 Pack").wstring());
    });
    if (s.custom) b.label(724,533,"Validated   /   "+std::to_string(*s.custom)+
                         (*s.custom==1?" custom circuit":" custom circuits"),13,teal,Face::bold,480);
    b.body({724,568,478,58},"A signed career keeps its settings. Install this pack before signing the next charter.",13,dim,Face::body,20);
    back(f,"BACK",[&f,&s]{f.go(s.packBack);});
    f.primary("creator-install-pack",{849,682,374,55},"INSTALL PACK",[&f,&s]{
        f.confirm("Install this GP1 data pack in the current data folder for future charters? This replaces the current gp1.json.",
                  "INSTALL",[&f,&s]{
            installPack(s.pack,f.root/"circuits",f.home);
            f.config=s.pack.settings;
            f.founder.base%=int(f.config.document()["countries"].size());
            for (const auto& path:listCircuits(f.root/"circuits",f.home/"circuits")) registerTrack(f,path);
            f.notify("GP1 data pack installed for the next charter.");
        });
    });
}

void paste(Sheet& s) {
    if (!OpenClipboard(nullptr)) return;
    if (const auto data=GetClipboardData(CF_UNICODETEXT)) {
        if (const auto value=static_cast<const wchar_t*>(GlobalLock(data))) {
            const std::wstring_view contents(value);
            const auto clipboardPath=contents.substr(0,contents.find_first_of(L"\r\n"));
            if (s.replace) s.filename.clear();
            s.replace=false;
            s.filename.append(clipboardPath.substr(0,32767-s.filename.size()));
            GlobalUnlock(data);
        }
    }
    CloseClipboard();
}
}
}

using namespace creator;

bool creatorEnter(Front& f,std::string_view action) {
    if (action=="edit") {
        if (f.circuit.worksLevel) {
            auto base=Circuit::load(f.circuit.path,f.circuit.adelaide);
            creatorApplyEdits(f,base);
            beginDraft(f,std::move(base),f.page);
        } else beginDraft(f,f.circuit,f.page);
    } else if (action=="import") {
        sheet(f).workshopBack=f.page;
        f.go("creator-import");
    }
    else if (action=="creator-open-layout") chooseFile(f,FileMode::circuit,"creator-import");
    else if (action=="creator-new-paint") beginPaint(f,true);
    else if (action=="creator-paint") beginPaint(f,false);
    else if (action=="creator-works") {
        auto& s=sheet(f);
        s.venue=*s.draft;s.venue->prepareVenue();s.canChicane=s.venue->canBuildChicane();s.redraw=true;
        f.go("creator-venue");
    } else if (action=="creator-pack") {
        auto& s=sheet(f);
        s.packBack=f.page;
        const auto installed=f.home/"gp1.json";
        if (!s.packLoaded && fs::is_regular_file(installed)) {
            try {s.pack=readPack(installed);}
            catch (const std::exception& error) {f.notify(error.what());}
        }
        s.packLoaded=true;
        f.go("creator-pack");
    } else return false;
    return true;
}

bool creatorPage(Front& f) {
    if (!f.page.starts_with("creator-")) return false;
    auto& s=sheet(f);
    if (f.page=="creator-edit") editor(f,s);
    else if (f.page=="creator-import") importPage(f,s);
    else if (f.page=="creator-canvas") paintPage(f,s);
    else if (f.page=="creator-venue") venuePage(f,s);
    else if (f.page=="creator-file") filePage(f,s);
    else if (f.page=="creator-pack") packPage(f,s);
    else return false;
    return true;
}

bool creatorKey(Front& f,int key,bool repeat) {
    if (f.page!="creator-file") return false;
    auto& s=sheet(f);
    if (!s.typing) return false;
    if (key==VK_RETURN && !repeat) f.issue("creator-file-ok");
    else if (key==VK_ESCAPE || key==VK_TAB) s.typing=false;
    else if (key==VK_BACK) {
        if (s.replace) {s.filename.clear();s.replace=false;}
        else if (!s.filename.empty()) s.filename.pop_back();
    } else if (key=='A' && f.held[VK_CONTROL]) s.replace=true;
    else if (key=='V' && f.held[VK_CONTROL] && !repeat) paste(s);
    return true;
}

bool creatorCharacter(Front& f,wchar_t symbol) {
    if (f.page!="creator-file") return false;
    auto& s=sheet(f);
    if (!s.typing) return false;
    if (symbol>=32 && symbol!=127 && s.filename.size()<32767) {
        if (s.replace) {s.filename.clear();s.replace=false;}
        s.filename+=symbol;
    }
    return true;
}

void creatorImport(Front& f,const fs::path& path) {
    const auto source=fs::canonical(path);
    if (f.page=="creator-pack" || (f.page=="creator-file" && sheet(f).mode==FileMode::pack)) {
        loadPack(f,sheet(f),source);
        return;
    }
    auto draft=Circuit::load(source,source==fs::weakly_canonical(f.root/"circuits"/"Adelaide_1995.json"));
    creatorApplyEdits(f,draft);
    const auto backPage=f.page=="guide"?"guide":f.page=="creator-file"?sheet(f).fileBack:"garage";
    beginDraft(f,std::move(draft),backPage);
}

void creatorApplyEdits(Front& f,Circuit& circuit) {
    auto& routes=f.state<Routes>("creator session routes").session;
    if (routes.empty()) return;
    const auto old=routes.find(fs::weakly_canonical(circuit.path));
    if (old!=routes.end()) circuit.applyEdits(old->second);
}
}
