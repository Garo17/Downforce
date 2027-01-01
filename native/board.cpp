#include "gl.hpp"
#include "board.hpp"
#include "software_canvas.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <map>
#include <numbers>

namespace df::ui {

Colour mix(Colour a,Colour b,float t)
{
    auto channel=[&](int shift) {
        return Colour(std::round(std::lerp(float((a>>shift)&255),float((b>>shift)&255),std::clamp(t,0.f,1.f))))<<shift;
    };
    return channel(16)|channel(8)|channel(0);
}
Colour contrast(Colour c) {return (c>>16)*3+((c>>8)&255)*6+(c&255)>1430 ? ink:card;}
std::string upper(std::string_view src)
{
    std::string s(src);
    for (char& c:s) if (c>='a' && c<='z') c-=32;
    return s;
}
std::string fixed(double n,int precision) {
    char data[64]{};
    auto result=std::to_chars(data,data+sizeof(data),n,std::chars_format::fixed,precision);
    return result.ec==std::errc{} ? std::string(data,result.ptr):"-";
}
std::string digits(int n,int count) {
    auto s=std::to_string(n);
    return std::string(std::max(0,count-int(s.size())),'0')+s;
}
std::string money(int n) { return (n<0 ? "-£":"£")+std::to_string(std::abs(n))+"k"; }
std::string readable(std::string s) { std::ranges::replace(s,'_',' '); return s; }
std::string clockText(double seconds) {
    if (!std::isfinite(seconds) || seconds<=0 || seconds>2e6) return "--:--.---";
    const int ms=int(std::round(seconds*1000));
    return digits(ms/60000)+":"+digits(ms/1000%60)+"."+digits(ms%1000,3);
}
Box Box::column(int i,int count,float gap) const {
    float pitch=(w+gap)/float(count);
    return {std::round(x+i*pitch),y,std::round(x+(i+1)*pitch-gap)-std::round(x+i*pitch),h};
}
Box Box::row(int i,int count,float gap) const {
    float pitch=(h+gap)/float(count);
    return {x,std::round(y+i*pitch),w,std::round(y+(i+1)*pitch-gap)-std::round(y+i*pitch)};
}

namespace {
constexpr char vertex[]=R"GLSL(#version 330 core
layout(location=0) in vec2 xy;
layout(location=1) in vec2 uv;
layout(location=2) in vec4 rgba;
out vec2 at;
out vec4 pigment;
void main(){
    gl_Position=vec4(xy*vec2(1./640.,-1./384.)+vec2(-1.,1.),0.,1.);
    at=uv;
    pigment=rgba;
}
)GLSL";
constexpr char fragment[]=R"GLSL(#version 330 core
uniform sampler2D atlas;
uniform int source;
in vec2 at;
in vec4 pigment;
out vec4 pixel;
void main(){
    pixel=pigment;
    if(source>0) {
        if(source==1) {pixel=texture(atlas,at);return;}
        vec2 q=2.*at-1.;
        float r2=dot(q,q);
        if(r2>1.) discard;
        vec2 eye=at;
        eye.x=1.-(.572*at.x+(source==3?.428:0.));
        vec3 colour=texture(atlas,eye).rgb;
        pixel=vec4(colour*vec3(.93,.97,1.)+.028*(1.-at.y),1.-smoothstep(.965,1.,r2));
        return;
    }
    if(at.x>=0.) pixel.a*=texture(atlas,at).r;
    else if(at.x < -1.5) {
        vec3 p=fract(gl_FragCoord.xyx*.1031);
        p+=dot(p,p.yzx+33.33);
        pixel.rgb+=(fract((p.x+p.y)*p.z)-.5)*.032;
    }
}
)GLSL";
constexpr int side=4096, tile=512;
struct Vertex { Point xy,uv; std::array<unsigned char,4> rgba; };
struct Glyph {
    Box uv;
    float left=0,top=0,advance=0;
    int width=0,height=0;
    std::vector<unsigned char> coverage;
};
struct Font { HFONT handle=nullptr; int cap=0,samples=1; std::map<wchar_t,Glyph> glyphs; };
std::wstring widen(std::string_view src)
{
    if (src.empty()) return {};
    int count=MultiByteToWideChar(CP_UTF8,0,src.data(),int(src.size()),nullptr,0);
    std::wstring result(count,L' ');
    MultiByteToWideChar(CP_UTF8,0,src.data(),int(src.size()),result.data(),count);
    return result;
}
std::array<unsigned char,4> rgba(Colour c,float a)
{
    return {static_cast<unsigned char>(c>>16),static_cast<unsigned char>(c>>8),
        static_cast<unsigned char>(c),static_cast<unsigned char>(std::clamp(a,0.f,1.f)*255.f+.5f)};
}
}

struct Board::Impl {
    GLuint program=0,vao=0,vbo=0,texture=0;
    struct Picture {size_t index;GLuint image;int mode;Box bounds{};};
    std::vector<Picture> images;
    std::vector<GLuint> portraits;
    size_t used=0;
    HDC dc=nullptr;
    HBITMAP bitmap=nullptr;
    HGDIOBJ prevBitmap=nullptr,prevFont=nullptr;
    unsigned char* pixels=nullptr;
    std::map<std::pair<Face,int>,Font> fonts;
    int penX=2,penY=2,rowHeight=0;
    std::vector<Vertex> vertices;
    Box screen;
    std::unique_ptr<SoftwareCanvas> software;
    void createGraphics() {
        program=gl::program(vertex,fragment);
        gl::GenVertexArrays(1,&vao);
        gl::GenBuffers(1,&vbo);
        gl::BindVertexArray(vao);
        gl::BindBuffer(gl::arrayBuffer,vbo);
        gl::attribute(0,2,5,0);
        gl::attribute(1,2,5,2);
        static_assert(sizeof(Vertex)==20);
        gl::EnableVertexAttribArray(2);
        gl::VertexAttribPointer(2,4,GL_UNSIGNED_BYTE,GL_TRUE,sizeof(Vertex),reinterpret_cast<void*>(16));
        gl::ActiveTexture(gl::texture0);
        glGenTextures(1,&texture);
        glBindTexture(GL_TEXTURE_2D,texture);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,gl::clampEdge);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,gl::clampEdge);
        glTexImage2D(GL_TEXTURE_2D,0,0x8229,side,side,0,GL_RED,GL_UNSIGNED_BYTE,nullptr);
        gl::check("Garage renderer");
    }
    explicit Impl(bool useSoftware) {
        if (useSoftware) software=std::make_unique<SoftwareCanvas>();
        // Both backends share the same supersampled GDI font raster.
        dc=CreateCompatibleDC(nullptr);
        BITMAPINFO info{};
        info.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
        info.bmiHeader.biWidth=tile;
        info.bmiHeader.biHeight=-tile;
        info.bmiHeader.biPlanes=1;
        info.bmiHeader.biBitCount=32;
        bitmap=CreateDIBSection(dc,&info,DIB_RGB_COLORS,reinterpret_cast<void**>(&pixels),nullptr,0);
        if (!dc || !bitmap || !pixels) throw std::runtime_error("Cannot create the garage lettering surface.");
        prevBitmap=SelectObject(dc,bitmap);
        prevFont=GetCurrentObject(dc,OBJ_FONT);
        SetTextColor(dc,RGB(255,255,255));
        SetBkColor(dc,RGB(0,0,0));
        SetTextAlign(dc,TA_BASELINE|TA_LEFT|TA_NOUPDATECP);
    }
    ~Impl() {
        SelectObject(dc,prevFont);
        SelectObject(dc,prevBitmap);
        for (auto& item:fonts) DeleteObject(item.second.handle);
        DeleteObject(bitmap);
        DeleteDC(dc);
        if (wglGetCurrentContext()) {
            if (texture) glDeleteTextures(1,&texture);
            if (!portraits.empty()) glDeleteTextures(GLsizei(portraits.size()),portraits.data());
            if (vbo) gl::DeleteBuffers(1,&vbo);
            if (vao) gl::DeleteVertexArrays(1,&vao);
            if (program) gl::DeleteProgram(program);
        }
    }
    Font& font(Face face,int size)
    {
        auto& out=fonts[{face,size}];
        if (out.handle) return out;
        const wchar_t* family=face==Face::title ? L"Impact":face==Face::mono ? L"Consolas":L"Segoe UI";
        int weight=face==Face::title || face==Face::body ? FW_NORMAL:FW_BOLD;
        out.samples=size>72 ? 2:size>42 ? 3:4;
        size*=out.samples;
        int em=int(std::round(size*(face==Face::mono ? 1.55:face==Face::title ? 1.25:1.4)));
        // Match the requested capital height, even if Windows substitutes a font.
        for (int i=0;i<3;++i) {
            out.handle=CreateFontW(-em,0,0,0,weight,FALSE,FALSE,FALSE,DEFAULT_CHARSET,OUT_TT_PRECIS,
                CLIP_DEFAULT_PRECIS,ANTIALIASED_QUALITY,DEFAULT_PITCH,family);
            if (!out.handle) throw std::runtime_error("Cannot load a garage typeface.");
            SelectObject(dc,out.handle);
            GLYPHMETRICS gm{};
            MAT2 transform{{0,1},{0,0},{0,0},{0,1}};
            if (GetGlyphOutlineW(dc,'H',GGO_METRICS,&gm,0,nullptr,&transform)==GDI_ERROR) {out.cap=size; break;}
            out.cap=std::max(1,int(gm.gmptGlyphOrigin.y));
            if (i==2 || std::abs(out.cap-size)<=(size>24?1:0)) break;
            em=std::max(6,int(std::round(double(em)*size/out.cap)));
            SelectObject(dc,prevFont);
            DeleteObject(out.handle);
        }
        return out;
    }
    const Glyph& glyph(Font& font,wchar_t c)
    {
        auto [it,fresh]=font.glyphs.try_emplace(c);
        auto& g=it->second;
        if (!fresh) return g;
        SelectObject(dc,font.handle);
        SIZE m{};
        GetTextExtentPoint32W(dc,&c,1,&m);
        const int k=font.samples;
        g.advance=float(m.cx)/k;
        if (c==L' ' || !m.cx) return g;
        int pad=std::max(6,font.cap/5);
        int w=std::min(tile,int(m.cx)+2*pad),h=std::min(tile,int(m.cy)+2*pad);
        RECT clip{0,0,w,h};
        ExtTextOutW(dc,pad,pad+font.cap,ETO_OPAQUE|ETO_CLIPPED,&clip,&c,1,nullptr);
        GdiFlush();
        int x0=w,x1=0,y0=h,y1=0;
        for (int y=0;y<h;++y) for (int x=0;x<w;++x) if (pixels[(y*tile+x)*4+1]) {
            x0=std::min(x0,x); x1=std::max(x1,x+1);
            y0=std::min(y0,y); y1=std::max(y1,y+1);
        }
        if (x1<=x0 || y1<=y0) return g;
        x0-=((x0-pad)%k+k)%k;
        y0-=((y0-pad)%k+k)%k;
        w=(x1-x0+k-1)/k+4; h=(y1-y0+k-1)/k+4;
        std::vector<unsigned char> bitmapData(size_t(w)*h);
        for (int y=y0;y<y1;y+=k) for (int x=x0;x<x1;x+=k) {
            int sum=0;
            for (int j=std::max(0,y);j<std::min(y1,y+k);++j) for (int i=std::max(0,x);i<std::min(x1,x+k);++i)
                sum+=pixels[(j*tile+i)*4+1];
            bitmapData[((y-y0)/k+2)*w+(x-x0)/k+2]=static_cast<unsigned char>((sum+k*k/2)/(k*k));
        }
        g.left=float(x0-pad)/k-1; g.top=float(y0-pad)/k-1;
        g.width=w-2;g.height=h-2;
        if (software) {
            g.coverage.resize(std::size_t(g.width)*g.height);
            for (int y=0;y<g.height;++y)
                std::copy_n(bitmapData.begin()+(y+1)*w+1,g.width,g.coverage.begin()+y*g.width);
            return g;
        }
        if (penX+w>=side) {penX=2; penY+=rowHeight; rowHeight=0;}
        if (penY+h>=side) throw std::runtime_error("Garage font atlas exhausted.");
        gl::ActiveTexture(gl::texture0);
        glBindTexture(GL_TEXTURE_2D,texture);
        glPixelStorei(GL_UNPACK_ALIGNMENT,1);
        glTexSubImage2D(GL_TEXTURE_2D,0,penX,penY,w,h,GL_RED,GL_UNSIGNED_BYTE,bitmapData.data());
        glPixelStorei(GL_UNPACK_ALIGNMENT,4);
        g.uv={float(penX+1)/side,float(penY+1)/side,float(w-2)/side,float(h-2)/side};
        rowHeight=std::max(rowHeight,h);
        penX+=w;
        return g;
    }
    void quad(Box b,Colour c,float a=1,Box uv={-1,0,0,0})
    {
        auto dye=rgba(c,a);
        Vertex tl{{b.x,b.y},{uv.x,uv.y},dye},tr{{b.right(),b.y},{uv.right(),uv.y},dye},
               bl{{b.x,b.bottom()},{uv.x,uv.bottom()},dye},br{{b.right(),b.bottom()},{uv.right(),uv.bottom()},dye};
        vertices.insert(vertices.end(),{tl,tr,bl,bl,tr,br});
    }
};

Board::Board(bool software):p(std::make_unique<Impl>(software)) {}
Board::~Board()=default;
bool Board::software() const {return bool(p->software);}
void Board::useSoftware() {
    if (software()) return;
    p->software=std::make_unique<SoftwareCanvas>();
    for (auto& [key,font]:p->fonts) font.glyphs.clear();
}
std::span<const Colour> Board::pixels() const {
    return p->software?p->software->pixels():std::span<const Colour>{};
}
Box Board::viewport(int width,int height) {
    float k=std::min(float(width)/1280,float(height)/768);
    float w=std::max(1.f,std::round(k*1280)),h=std::max(1.f,std::round(k*768));
    return {std::floor((width-w)*.5f),std::floor((height-h)*.5f),w,h};
}
Point Board::virtualPoint(int width,int height,int x,int y) {
    auto b=viewport(width,height);
    return {(x-b.x)*1280/b.w,(y-b.y)*768/b.h};
}
void Board::begin(int width,int height,bool opaque) {
    p->screen=viewport(width,height);
    p->vertices.clear(); links.clear();
    p->images.clear();p->used=0;
    if (software()) {
        p->software->unclip();
        if (opaque) {
            p->software->clear(paper);
            lattice({0,0,canvasWidth,canvasHeight});
        }
        return;
    }
    if (!p->program) p->createGraphics();
    gl::BindFramebuffer(gl::framebuffer,0);
    glDisable(GL_SCISSOR_TEST);
    if (opaque) {
        glClearColor(.055f,.12f,.13f,1);
        glClear(GL_COLOR_BUFFER_BIT);
        p->quad({0,0,1280,768},paper,1,{-2,0,0,0});
        lattice({0,0,1280,768});
    }
}
void Board::end() {
    if (software()) return;
    auto b=p->screen;
    glViewport(int(b.x),int(b.y),int(b.w),int(b.h));
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_CULL_FACE);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
    gl::UseProgram(p->program);
    gl::ActiveTexture(gl::texture0);
    glBindTexture(GL_TEXTURE_2D,p->texture);
    gl::Uniform1i(gl::GetUniformLocation(p->program,"atlas"),0);
    gl::BindVertexArray(p->vao);
    gl::BindBuffer(gl::arrayBuffer,p->vbo);
    gl::BufferData(gl::arrayBuffer,ptrdiff_t(p->vertices.size()*sizeof(Vertex)),p->vertices.data(),gl::streamDraw);
    const auto source=gl::GetUniformLocation(p->program,"source");
    gl::Uniform1i(source,0);
    size_t start=0;
    for (auto& image:p->images) {
        if (image.index>start) glDrawArrays(GL_TRIANGLES,GLint(start),GLsizei(image.index-start));
        if (image.mode<=0) {
            start=image.index;
            if (image.mode==0) glDisable(GL_SCISSOR_TEST);
            else {
                const auto x=[b](float at){return int(std::lround(b.x+b.w*at/1280));};
                const auto y=[b](float at){return int(std::lround(b.y+b.h*(768-at)/768));};
                auto area=image.bounds;
                glEnable(GL_SCISSOR_TEST);
                glScissor(x(area.x),y(area.bottom()),std::max(0,x(area.right())-x(area.x)),
                          std::max(0,y(area.y)-y(area.bottom())));
            }
            continue;
        }
        glBindTexture(GL_TEXTURE_2D,image.image);
        gl::Uniform1i(source,image.mode);
        glDrawArrays(GL_TRIANGLES,GLint(image.index),6);
        start=image.index+6;
        glBindTexture(GL_TEXTURE_2D,p->texture);
        gl::Uniform1i(source,0);
    }
    if (start<p->vertices.size()) glDrawArrays(GL_TRIANGLES,GLint(start),GLsizei(p->vertices.size()-start));
    glDisable(GL_SCISSOR_TEST);
    glDisable(GL_BLEND);
    gl::BindVertexArray(0);
    gl::UseProgram(0);
    gl::check("Timing desk");
}
void Board::clip(Box area) {
    if (software()) p->software->clip(area);
    else p->images.push_back({p->vertices.size(),0,-1,area});
}
void Board::unclip() {
    if (software()) p->software->unclip();
    else p->images.push_back({p->vertices.size(),0,0});
}
void Board::picture(Box area,int width,int height,std::span<const unsigned char> data) {
    if (width<1 || height<1 || width>8192 || height>8192 || data.size()!=4*size_t(width)*height)
        throw std::invalid_argument("Invalid RGBA picture.");
    if (software()) {p->software->picture(area,width,height,data);return;}
    if (p->used>=p->portraits.size()) {
        GLuint image=0;glGenTextures(1,&image);p->portraits.push_back(image);
    }
    auto texture=p->portraits[p->used++];
    gl::ActiveTexture(gl::texture0);glBindTexture(GL_TEXTURE_2D,texture);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,gl::clampEdge);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,gl::clampEdge);
    glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,width,height,0,GL_RGBA,GL_UNSIGNED_BYTE,data.data());
    p->images.push_back({p->vertices.size(),texture,1});
    p->quad(area,white,1,{0,0,1,1});
}
void Board::scene(Box area,unsigned texture) {
    if (software()) return;
    p->images.push_back({p->vertices.size(),texture,1});
    p->quad(area,white,1,{0,1,1,-1});
}
void Board::mirror(Box area,unsigned texture,bool rightEye) {
    if (software()) return;
    p->images.push_back({p->vertices.size(),texture,rightEye?3:2});
    p->quad(area,white,1,{0,0,1,1});
}
void Board::rect(Box box,Colour c,float alpha) {
    if (box.w<=0 || box.h<=0) return;
    if (software()) p->software->rect(box,c,rgba(c,alpha)[3]);
    else p->quad(box,c,alpha);
}
void Board::border(Box b,Colour c,float s) {
    rect({b.x,b.y,b.w,s},c);
    rect({b.x,b.bottom()-s,b.w,s},c);
    rect({b.x,b.y+s,s,b.h-s*2},c);
    rect({b.right()-s,b.y+s,s,b.h-s*2},c);
}
void Board::panel(Box b,Colour c) {
    rect({b.x+3,b.y+3,b.w,b.h},line);
    rect(b,c); border(b,line);
}
void Board::triangle(Point a,Point b,Point c,Colour dye,float alpha) {
    auto colour=rgba(dye,alpha);
    if (software()) {p->software->triangle(a,b,c,dye,colour[3]);return;}
    p->vertices.insert(p->vertices.end(),{{a,{-1,0},colour},{b,{-1,0},colour},{c,{-1,0},colour}});
}
void Board::polygon(std::span<const Point> points,Colour c,float a) {
    for (size_t i=2;i<points.size();++i) triangle(points[0],points[i-1],points[i],c,a);
}
void Board::rule(Point a,Point b,Colour c,float width,float alpha) {
    Point d=b-a;
    float r=std::hypot(d.x,d.y);
    if (r<.0001f) return;
    Point off=Point{-d.y,d.x}*(width*.5f/r);
    polygon({a-off,b-off,b+off,a+off},c,alpha);
}
void Board::ellipse(Point centre,float rx,float ry,Colour c,float a,int segments) {
    if (software()) {p->software->ellipse(centre,rx,ry,c,rgba(c,a)[3]);return;}
    Point first{centre.x+rx,centre.y};
    for (int i=1;i<=segments;++i) {
        auto angle=2*std::numbers::pi_v<float>*i/segments;
        Point next{centre.x+rx*std::cos(angle),centre.y+ry*std::sin(angle)};
        triangle(centre,first,next,c,a);
        first=next;
    }
}
void Board::cross(Point q,float r) {
    ellipse(q,r*.52f,r*.52f,dim,1,18); ellipse(q,r*.52f-1,r*.52f-1,paper,1,18);
    rule({q.x-r,q.y},{q.x+r,q.y},dim);
    rule({q.x,q.y-r},{q.x,q.y+r},dim);
}
void Board::lattice(Box b,float pitch,Colour c,float opacity) {
    for (float x=b.x+pitch;x<b.right();x+=pitch) rect({x,b.y,1,b.h},c,opacity);
    for (float y=b.y+pitch;y<b.bottom();y+=pitch) rect({b.x,y,b.w,1},c,opacity);
}
float Board::measure(std::string_view text,int size,Face face,float spacing) {
    auto& font=p->font(face,size);
    float length=0;
    for (wchar_t c:widen(text)) length+=p->glyph(font,c).advance+spacing;
    return text.empty() ? 0:length-spacing;
}
float Board::label(float x,float y,std::string_view text,int size,Colour c,Face face,float maxWidth,Align align,float spacing) {
    if (text.empty()) return 0;
    auto& font=p->font(face,size);
    float width=measure(text,size,face,spacing);
    float scale=(maxWidth>0 && width>maxWidth) ? maxWidth/width:1.f;
    if (align==Align::centre) x-=width*scale*.5f;
    if (align==Align::right) x-=width*scale;
    x=std::round(x); y=std::round(y);
    for (wchar_t ch:widen(text)) {
        auto& g=p->glyph(font,ch);
        if (!g.coverage.empty()) p->software->glyph({std::round(x)+g.left*scale,y+g.top,g.width*scale,float(g.height)},
            g.width,g.height,g.coverage,c);
        if (g.uv.w>0) p->quad({std::round(x)+g.left*scale,y+g.top,g.uv.w*side*scale,g.uv.h*side},c,1,g.uv);
        x+=(g.advance+spacing)*scale;
    }
    return width*scale;
}
float Board::title(float x,float y,std::string_view text,int size,Colour c,float w,Align align,float spacing) {
    return label(x,y,text,size,c,Face::title,w,align,spacing);
}
float Board::body(Box b,std::string_view text,int size,Colour c,Face face,float leading) {
    if (leading<=0) leading=std::round(size*1.68f);
    float y=b.y;
    while (!text.empty() && y+size<=b.bottom()) {
        size_t end=0;
        while (end<text.size() && text[end]!='\n') {
            size_t next=text.find_first_of(" \n",end+(end!=0));
            if (next==std::string_view::npos) next=text.size();
            if (end && measure(text.substr(0,next),size,face)>b.w) break;
            end=next;
            if (!end) break;
        }
        if (end) {label(b.x,y,text.substr(0,end),size,c,face,b.w); y+=leading;}
        else if (text.front()=='\n') y+=leading;
        text.remove_prefix(std::min(end+1,text.size()));
        while (text.starts_with(' ')) text.remove_prefix(1);
    }
    return y;
}
void Board::meter(Box b,double value,Colour c,Colour background) {
    rect(b,background); b.w*=float(std::clamp(value,0.,1.)); rect(b,c);
}
bool Board::link(std::string id,Box box,int key,std::string help) {
    bool hot=box.contains(cursor) || (!focus.empty() && focus==id);
    links.push_back({std::move(id),box,key,std::move(help)});
    return hot;
}
void Board::button(std::string id,Box b,std::string_view text,int key,Style style,std::string help,int size) {
    bool enabled=style!=Style::inactive;
    bool hot=enabled && link(std::move(id),b,key,std::move(help));
    auto background=style==Style::selected ? teal:style==Style::hot ? red:style==Style::accept ? gold:
        style==Style::soft ? card:style==Style::inactive ? tint:paper;
    if (hot) background=style==Style::selected || style==Style::hot ? mix(background,white,.12f):mix(gold,card,.35f);
    if (style!=Style::plain || hot) rect(b,background);
    if (hot) border(b,ink,2);
    else if (style==Style::normal || style==Style::soft) border(b,style==Style::soft ? line:ink);
    Colour letter=enabled ? contrast(background):dim;
    label(b.cx(),b.cy()-.5f*size,text,size,letter,Face::mono,b.w-10,Align::centre);
}
void Board::primary(std::string id,Box b,std::string_view text,int key,std::string_view prompt) {
    bool hot=link(std::move(id),b,key);
    rect(b,hot ? 0xc94526:red);
    title(b.x+20,b.cy()-12,text,24,card,b.w-142,Align::left,1);
    label(b.right()-70,b.cy()-5,prompt,10,card,Face::mono,63,Align::right);
    Point q{b.right()-21,b.cy()};
    rule({q.x-30,q.y},q,card,3); rule({q.x-11,q.y-11},q,card,3); rule({q.x-11,q.y+11},q,card,3);
}
void Board::header(std::string_view section,int year,std::string_view edition,bool footer) {
    border({22,20,1236,728});
    rect({22,78,1236,1},ink);
    if (footer) rect({22,668,1236,1},ink);
    for (float x:{290.f,907.f,1018.f}) rect({x,20,1,59},ink);
    for (int i=0;i<15;i+=2) rect({44.f+(i%5)*6.f,40.f+(i/5)*6.f,6,6},red);
    label(88,43,"GRAND PRIX ONE",12,ink,Face::mono,185,Align::left,2);
    label(316,43,section,12,red,Face::mono,section=="TEAM GARAGE"?134.f:565.f,Align::left,3);
    title(963,40,std::to_string(year),18,ink,94,Align::centre);
    label(1138,43,edition,11,dim,Face::mono,206,Align::centre,1);
}
std::string Board::keyAction(int key) const {
    if (key==VK_RETURN && !focus.empty())
        for (auto& entry:links) if (entry.id==focus) return entry.id;
    if (key) for (auto& entry:links) if (entry.key==key) return entry.id;
    return {};
}
std::string Board::action(Point q) const {
    for (auto it=links.rbegin();it!=links.rend();++it) if (it->bounds.contains(q)) return it->id;
    return {};
}
void Board::tab(bool reverse) {
    if (links.empty()) return;
    int n=int(links.size()),i=0;
    while (i<n && links[i].id!=focus) ++i;
    focus=links[i==n ? (reverse ? n-1:0):(i+n+(reverse ? -1:1))%n].id;
    cursor={-1,-1};
}
void Board::tip() {
    for (auto it=links.rbegin();it!=links.rend();++it) {
        if (!it->bounds.contains(cursor) && it->id!=focus) continue;
        if (it->help.empty()) return;
        float w=std::min(840.f,measure(it->help,11)+26.f);
        Box box{std::clamp(it->bounds.cx()-w/2,15.f,1265.f-w),
            it->bounds.y<56 ? it->bounds.bottom()+6:it->bounds.y-40,w,34};
        rect(box,ink); label(box.x+13,box.y+11,it->help,11,card,Face::mono,w-26);
        return;
    }
}

} // namespace df::ui
