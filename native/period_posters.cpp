#include "period_scene.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>

namespace df::graphics::grounds {
namespace {
// Generate only the artwork used at this venue. Terrain, reflections and
// the normal view share the same mipmapped poster array and UV convention.
constexpr int w=768,h=104;
constexpr Paint white=0xf5f3e9,black=0x141819,blue=0x12356d,redInk=0xc92821,yellow=0xffc328;
constexpr COLORREF colour(Paint p){return RGB((p>>16)&255,(p>>8)&255,p&255);}

class Canvas {
    HDC dc=CreateCompatibleDC(nullptr);
    HBITMAP bmp=nullptr;
    HGDIOBJ old=nullptr;
    std::uint32_t* raw=nullptr;
public:
    Canvas() {
        BITMAPINFO info{};
        auto& header=info.bmiHeader;
        header.biSize=sizeof(BITMAPINFOHEADER);header.biWidth=w;
        header.biHeight=-h;header.biPlanes=1;header.biBitCount=32;
        void* memory=nullptr;
        bmp=CreateDIBSection(dc,&info,DIB_RGB_COLORS,&memory,nullptr,0);
        if(!dc || !bmp || !memory) {
            if(bmp)DeleteObject(bmp);
            if(dc)DeleteDC(dc);
            throw std::runtime_error("No space for trackside artwork.");
        }
        old=SelectObject(dc,bmp);
        raw=static_cast<std::uint32_t*>(memory);
        SetBkMode(dc,TRANSPARENT);
        SetGraphicsMode(dc,GM_ADVANCED);
        SelectObject(dc,GetStockObject(DC_BRUSH));
        SelectObject(dc,GetStockObject(NULL_PEN));
    }
    Canvas(const Canvas&)=delete;
    Canvas& operator=(const Canvas&)=delete;
    ~Canvas(){SelectObject(dc,old);DeleteObject(bmp);DeleteDC(dc);}
    void box(int x,int y,int width,int height,Paint c) {
        SetDCBrushColor(dc,colour(c));
        Rectangle(dc,x,y,x+width,y+height);
    }
    void disc(int x,int y,int a,int b,Paint c){
        SetDCBrushColor(dc,colour(c));
        Ellipse(dc,x-a,y-b,x+a,y+b);
    }
    void slant(int x,int y,int width,int height,int shift,Paint c){
        POINT p[]={{x,y},{x+width,y},{x+width-shift,y+height},{x-shift,y+height}};
        SetDCBrushColor(dc,colour(c));Polygon(dc,p,4);
    }
    void checkers(int x,int width,Paint fg,Paint bg){
        box(x,0,width*5,h,bg);
        for(int j=0;j<4;++j)for(int i=j%2;i<5;i+=2)box(x+i*width,j*h/4,width,h/4,fg);
    }
    void text(const std::string& title,int cx,int cy,int width,int high,Paint ink,
              const wchar_t* family=L"Arial Black",bool italic=false,int weight=900) {
        const int n=int(title.size());
        if(!n || width<1 || high<1)return;
        HFONT font=CreateFontW(-109,0,0,0,weight,italic,FALSE,FALSE,ANSI_CHARSET,OUT_TT_ONLY_PRECIS,
            CLIP_DEFAULT_PRECIS,ANTIALIASED_QUALITY,DEFAULT_PITCH|FF_SWISS,family);
        if(!font)throw std::runtime_error("Trackside lettering unavailable.");
        auto save=SelectObject(dc,font);
        SIZE ext{};
        GetTextExtentPoint32A(dc,title.c_str(),n,&ext);
        TEXTMETRICA metrics{};
        GetTextMetricsA(dc,&metrics);
        // Align caps by their actual black height rather than the line
        // spacing. Scale horizontally so that a short numeric board and
        // a full bridge use the available width at the same letter height.
        int cap=std::max(1,int(metrics.tmAscent-metrics.tmInternalLeading));
        float scaleX=float(width)/std::max(1,int(ext.cx)),scaleY=float(high)/cap;
        XFORM m{scaleX,0,0,scaleY,cx-width*.5f,cy-high*.5f-scaleY*metrics.tmInternalLeading};
        SetWorldTransform(dc,&m);
        SetTextColor(dc,colour(ink));TextOutA(dc,0,0,title.c_str(),n);
        ModifyWorldTransform(dc,nullptr,MWT_IDENTITY);
        SelectObject(dc,save);DeleteObject(font);
    }
    void draw(const Poster& board) {
        const auto& t=board.caption;
        const int ratio=board.ratio;
        const Paint bg=board.background;
        const int light=int((bg>>16)*3+((bg>>8)&255)*6+(bg&255));
        Paint ink=light>1540?black:white;
        box(0,0,w,h,bg);
        if(t.find_first_not_of("0123456789")==std::string::npos){
            const int width=std::min(663,int(t.size())*310);
            text(t,384,51,width,84,ink,L"Arial",false,800);
        }else if(t=="GOODYEAR" || t=="DUNLOP" || t=="LUCAS"){
            const Paint paper=t=="GOODYEAR"?blue:t=="LUCAS"?0x1a5038:yellow;
            const Paint face=t=="DUNLOP"?black:white;
            box(0,0,w,h,paper);
            for(int j=0;j<3;j++){
                slant(46+j*26,17,15,70,29,j==1?face:t=="LUCAS"?redInk:yellow);
                slant(713+j*23,17,15,70,29,j==1?face:t=="LUCAS"?redInk:yellow);
            }
            text(t,378,51,540,72,face,L"Arial Black",true);
        }else if(t=="AGIP" || t=="PIRELLI" || t=="CAMEL") {
            box(0,0,w,h,0xffce29);
            if(t=="AGIP"){
                for(int j:{129,641}) {
                    slant(j-43,24,68,63,-34,black);
                    slant(j-9,18,58,16,-9,redInk);
                }
                text(t,382,52,339,74,black);
            }else if(t=="PIRELLI"){
                text(t,382,59,553,62,redInk,L"Arial Black",true);
                slant(111,10,566,11,5,redInk);
            }else{
                text(t,380,54,500,78,0x192444,L"Times New Roman",false,900);
                box(29,48,78,7,blue);box(654,48,78,7,blue);
            }
        }else if(t=="MARTINI" || t=="REPSOL" || t=="GALP"){
            box(0,0,w,h,t=="REPSOL"?0xf7f3e7:0x152958);
            for(int j:{12,79})box(0,j,w,12,t=="MARTINI"?0x70bade:0xe8ad31);
            box(0,36,w,32,redInk);
            disc(383,52,288,51,white);
            disc(383,52,275,49,0x13244a);
            text(t,383,51,417,57,white,L"Arial Black",t!="MARTINI");
        }else if(t=="BOSCH" || t=="CANON" || t=="HONDA" || t=="SHELL"){
            box(0,0,w,h,white);
            if(t=="BOSCH"){
                disc(109,52,54,44,0x363c3d);
                disc(109,52,45,37,white);
                box(82,24,9,56,0x363c3d);box(127,24,9,56,0x363c3d);box(82,46,51,10,0x363c3d);
                text(t,447,53,500,77,redInk,L"Arial Black");
            }else{
                text(t,384,52,532,78,redInk,t=="CANON"?L"Georgia":L"Arial Black");
                if(t=="SHELL")for(int j:{55,711}) {
                    disc(j,50,44,41,redInk);disc(j,50,36,34,yellow);
                    box(j-33,75,67,9,redInk);
                }
            }
        }else if(t=="ELF" || t=="SACHS" || t=="AGFA" || t=="CASIO" || t=="FIAT"){
            box(0,0,w,h,0x15457a);
            int labelWidth=std::min(547,87*int(t.size()));
            text(t,382,52,labelWidth,77,white,L"Arial Black",t=="SACHS");
            for(int j:{0,1}) {
                int x=44+j*573;
                slant(x,17,59,69,20,white);slant(x+34,17,59,69,21,redInk);
            }
        }else if(t=="LOEWS" || t=="CASINO" || t=="LA RASCASSE" || t=="MONTE CARLO" ||
                 t=="TIO PEPE" || t=="MOLSON" || t=="CORONA" || t=="DAILY EXPRESS"){
            box(11,6,w-22,3,cream);box(11,94,w-22,3,cream);
            text(t,383,52,631,64,ink,L"Georgia",false,800);
        }else if(t=="TV" || ratio<=7){
            text(t,381,52,663,75,ink,L"Arial",false,900);
        }else{
            const bool wide=ratio>=12;
            int checks=wide?19:12;
            const Paint accent=bg==white || light>1340?redInk:yellow;
            for(int x:{2,w-5*checks-2}) {
                checkers(x,checks,white,black);
                box(x,0,checks*5,5,accent);
                box(x,h-5,checks*5,5,accent);
            }
            const int room=w-2*(checks*5+21);
            const int width=std::min(room,std::max(260,76*int(t.size())));
            if(ink==white)text(t,384,56,width,65,0x1f2631,L"Arial Black",true);
            text(t,381,51,width,65,ink,L"Arial Black",true);
            slant(w/2-width/2,91,width,4,3,accent);
        }
    }
    void write(std::uint8_t* pixel) {
        GdiFlush();
        // Small variations in the printed ink. Index by panel coordinates
        // so the pattern remains stable in motion and in the wet mirror.
        unsigned state=17359;
        for(int j=0;j<h;j++)for(int i=0;i<w;++i) {
            const unsigned value=raw[j*w+i];
            state=1664525*state+1013904223;
            const int fleck=int(state>>29)-4-(j>h-9?4:0);
            for(int k:{16,8,0})*pixel++=std::uint8_t(std::clamp(int((value>>k)&255)+fleck,0,255));
        }
    }
};
}

void Park::print(Picture& target) const {
    constexpr auto stride=w*h*3;
    std::vector<std::uint8_t> image(stride*posters.size());
    Canvas canvas;
    for(std::size_t i=0;i<posters.size();++i) {
        canvas.draw(posters[i]);
        canvas.write(image.data()+stride*i);
    }
    target.target=arrayTexture;
    target.create();
    glPixelStorei(GL_UNPACK_ALIGNMENT,1);
    TexImage3D(arrayTexture,0,GL_RGB8,w,h,GLsizei(posters.size()),0,GL_RGB,GL_UNSIGNED_BYTE,image.data());
    setFilter(arrayTexture,true,false,true);
    check("Period circuit sign atlas");
}

int Park::artwork(std::string_view caption,Paint colour,int ratio){
    for (int i=0;i<int(posters.size());++i) {
        const auto& p=posters[i];
        if(p.caption==caption && p.background==colour && p.ratio==ratio)return i;
    }
    posters.push_back({std::string(caption),colour,ratio});
    return int(posters.size())-1;
}

void PeriodScene::panel(Site& s,std::string_view caption,Paint colour,float width,float height,float z,float y){
    s.box(0,y,z,width,.105f,height,colour,.08f);
    s.box(0,y,z+height,width+.03f,.15f,.045f,white);
    const auto repeat=std::max(1,int(std::lround(width/(8.6f*height))));
    const int ratio=int(std::lround(2*width/(height*repeat)));
    const int i=g.artwork(caption,colour,ratio);
    auto vertex=[&](float u,float v){
        auto q=s.p((u-.5f)*width,y+.064f,z+(1-v)*height);
        g.mesh.push_back({components(q),components(v3(s.face)),{u*repeat,v,-1.f-float(i)},.073f});
    };
    vertex(0,1);vertex(0,0);vertex(1,0);vertex(0,1);vertex(1,0);vertex(1,1);
}
} // namespace df::graphics::grounds
