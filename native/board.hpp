#pragma once
#include <cstdint>
#include <initializer_list>
#include <memory>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace df::ui {

using Colour=std::uint32_t; // 0xRRGGBB
inline constexpr Colour paper=0xf4efdd, card=0xfffae3, ink=0x173136, dim=0x495e5b,
    line=0x979885, red=0xaf361d, teal=0x0f544c, gold=0xf4b33f, dark=0x0f2427,
    white=0xffffff, field=0xe2e9de, tint=0xd1d8c6, black=0x090e10;
Colour mix(Colour a,Colour b,float t);
Colour contrast(Colour background);
std::string upper(std::string_view src);
std::string fixed(double n,int precision=1);
std::string digits(int n,int count=2);
std::string clockText(double seconds);
std::string money(int thousands);
std::string readable(std::string text);

struct Point {
    float x=0,y=0;
    Point operator+(Point a) const {return {x+a.x,y+a.y};}
    Point operator-(Point a) const {return {x-a.x,y-a.y};}
    Point operator*(float k) const {return {x*k,y*k};}
};
struct Box {
    float x=0,y=0,w=0,h=0;
    bool contains(Point a) const {return a.x>=x && a.y>=y && a.x<x+w && a.y<y+h;}
    float right() const {return x+w;}
    float bottom() const {return y+h;}
    float cx() const {return x+.5f*w;}
    float cy() const {return y+.5f*h;}
    Box inset(float d) const {return {x+d,y+d,w-2*d,h-2*d};}
    Box column(int i,int count,float gap=8) const;
    Box row(int i,int count,float gap=8) const;
};
enum class Face { mono, title, bold, body };
enum class Align { left, centre, right };
enum class Style { normal, selected, hot, accept, soft, inactive, plain };
struct Link {
    std::string id;
    Box bounds;
    int key=0;
    std::string help;
};

// All controls share one 1280 × 768 drafting surface. The same transform drives
// letterboxing, hit tests and rendering, at any window size or display scale.
class Board {
    struct Impl;
    std::unique_ptr<Impl> p;
public:
    static constexpr int canvasWidth=1280,canvasHeight=768;
    explicit Board(bool software=false);
    ~Board();
    Board(const Board&)=delete;
    Board& operator=(const Board&)=delete;
    Point cursor{-1,-1};
    std::vector<Link> links;
    std::string focus;
    static Box viewport(int width,int height);
    static Point virtualPoint(int width,int height,int x,int y);
    bool software() const;
    void useSoftware();
    std::span<const Colour> pixels() const;
    void begin(int width,int height,bool opaque=true);
    void end();
    void picture(Box area,int width,int height,std::span<const unsigned char> rgba);
    void mirror(Box area,unsigned texture,bool rightEye);
    void scene(Box area,unsigned texture);
    // Changes the clip for subsequent primitives, in the same virtual space as hit tests.
    void clip(Box area);
    void unclip();
    void rect(Box box,Colour colour,float alpha=1);
    void border(Box box,Colour colour=ink,float width=1);
    void panel(Box box,Colour colour=card);
    void rule(Point a,Point b,Colour colour=ink,float width=1,float alpha=1);
    void triangle(Point a,Point b,Point c,Colour colour,float alpha=1);
    void polygon(std::span<const Point> points,Colour colour,float alpha=1);
    void polygon(std::initializer_list<Point> points,Colour colour,float alpha=1) {polygon(std::span(points),colour,alpha);}
    void ellipse(Point center,float rx,float ry,Colour colour,float alpha=1,int segments=32);
    void cross(Point centre,float radius=10);
    void lattice(Box box,float pitch=20,Colour colour=ink,float opacity=.08f);
    float measure(std::string_view text,int size=12,Face face=Face::mono,float spacing=0);
    float label(float x,float y,std::string_view text,int size=12,Colour colour=ink,
                Face face=Face::mono,float maxWidth=0,Align align=Align::left,float spacing=0);
    float title(float x,float y,std::string_view text,int size,Colour colour=ink,float maxWidth=0,
                Align align=Align::left,float spacing=0);
    float body(Box box,std::string_view text,int size=13,Colour colour=ink,Face face=Face::body,float lineStep=0);
    void meter(Box box,double value,Colour colour=teal,Colour empty=tint);
    bool link(std::string id,Box box,int key=0,std::string help={});
    void button(std::string id,Box box,std::string_view text,int key=0,Style style=Style::normal,
                std::string help={},int size=12);
    void primary(std::string id,Box box,std::string_view text,int key=13,std::string_view prompt="ENTER");
    void header(std::string_view section,int year,std::string_view edition,bool footer=true);
    std::string keyAction(int key) const;
    std::string action(Point pos) const;
    void tab(bool reverse);
    void tip();
};

} // namespace df::ui
