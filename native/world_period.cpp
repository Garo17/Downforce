#include "period_scene.hpp"

#include <algorithm>
#include <cmath>

namespace df::graphics::grounds {
namespace {
constexpr Paint white=0xf4f2e9, wire=0x525957, tar=0x373a3b;
constexpr Paint turf[]={0x819752,0x70904c,0x897b70,0x93904e,0x8e8781,0x678d47,0xa49961,0x74924c,
                        0x658547,0xa39452,0x5a8343,0x72894a,0x9d914f,0xbb9e6c,0x818c49};
constexpr Paint stones[]={0xc6aa85,0xb59978,0xb8aba1,0xad936c,0xab9682,0x9b937a,0xdfc79e,0xb69b7a,
                          0xb39f8b,0xc0a06e,0x998a7a,0xbdab93,0xd6b385,0xd1ac7f,0xc19f83};
unsigned noise(int x,int y) {
    unsigned h=unsigned(x)*374761393u+unsigned(y)*668265263u;
    h=(h^(h>>13))*1274126177u;
    return h^(h>>16);
}
}

// The permanent road atlas follows the survey at 50 cm per texel. It
// carries tint, repairs and rubber. Fine cracks, paint and ironwork are
// drawn separately so that the tyre and water masks stay unaltered.
void paintPeriod(const Circuit& c,std::vector<std::uint8_t>& rgb) {
    const int round=c.period?c.period->round:15;
    const auto& cells=c.groundCells;
    const int w=c.columns,h=c.rows;
    const auto path=c.baseRoute();
    const int n=int(path.size());
    const bool city=round==3 || round==5;
    auto set=[&](int k,Paint colour,int shade) {
        for (int l=0;l<3;++l)
            rgb[std::size_t(k)*3+l]=std::uint8_t(std::clamp(int((colour>>(16-8*l))&255)+shade,0,255));
    };
    for (int y=0,k=0;y<h;++y) for (int x=0;x<w;++x,++k) {
        const int grit=int(noise(x,y)%11)-5;
        if (cells[k]==1) {
            if (round!=15 || c.cells[k]==1) set(k,city?0x6f6a66:0x656464,grit/2);
        } else if (!c.apron.empty() && c.apron[k])
            set(k,stones[round-1],grit*2+((x/3+y/2)%4==0?-5:0));
        else {
            if (round==15 && rgb[k*3]==rgb[k*3+1]+2) continue;
            const int swathe=city ? ((x%17==0 || y%26==0)?-11:0):((x+y/3)/31%2)*6;
            set(k,turf[round-1],grit+swathe);
        }
    }
    std::vector<unsigned char> treated(c.cells.size());
    for (int s=0;s<n;++s) {
        const auto a=path[s],d=path[(s+1)%n]-a;
        const auto f=normalise(d);
        const auto ahead=path[(s+44)%n]-path[(s+25)%n];
        const auto behind=path[(s+n-25)%n]-path[(s+n-44)%n];
        double bend=c.period?c.period->bends[s]:normalise(behind).cross(normalise(ahead));
        const double half=c.period?c.period->road[s].halfWidth:5.5;
        const double line=(half-1.7)*std::clamp(3.2*bend-1.9*normalise(behind).cross(f)-
                            1.9*f.cross(normalise(ahead)),-.88,.88);
        const auto colour=city?0x716e69:round==7?0x706f6b:round==11?0x62635f:0x686764;
        const int patch=int(noise(s/106,round)%9)-4;
        for (int y=std::max(0,int(a.y*2)-22);y<std::min(h,int(a.y*2)+23);++y)
            for (int x=std::max(0,int(a.x*2)-22);x<std::min(w,int(a.x*2)+23);++x) {
                const int k=y*w+x;
                if (treated[k]) continue;
                const auto p=Pt{.5*x+.25,.5*y+.25}-a;
                const double along=p.dot(f);
                if (along<-.08 || along>1.08) continue;
                const double across=f.cross(p),r=std::abs(across);
                if (r>half+2.) continue;
                treated[k]=1;
                if (cells[k]!=1) {
                    if (r<half+.62 || city) set(k,city?0x938b80:0x998351,int(noise(k,s)%15)-7);
                    continue;
                }
                const double wear=std::abs(across-line);
                const double rubber=std::max(0.,1-std::abs(wear-.73)/1.38);
                const int shade=int(noise(k,round)%7)-3+patch+(across>0?2:0);
                const int strip=(city && s%77<9 && across<-half+.9)?-18:0;
                const int dark=int(rubber*(7+std::min(10.,std::abs(bend)*47)))+
                              int(std::max(0.,1-std::abs(wear-.74)*2.8)*4.);
                set(k,colour,shade+strip-dark);
            }
    }
    if (c.period) {
        const auto& pit=*c.period;
        for (int j=-241;j<=241;++j) {
            const double s=pit.centreBox+j*.5;
            auto origin=pit.point(s),f=pit.axis(s);
            for (int m=-14;m<=58;++m) {
                const auto q=origin+f.right()*(m*.5*pit.side);
                const int x=int(q.x*2),y=int(q.y*2);
                if (x<0 || x>=w || y<0 || y>=h) continue;
                for (int i=0;i<4;++i) {
                    const auto k=(y+i/2)*w+x+i%2;
                    if (k>=w*h || cells[k]!=0) continue;
                    set(k,m>35?0x827f77:0xa8a399,int(noise(x,y)%9)-4+(j%14==0?-10:0));
                }
            }
        }
    }
}

bool PeriodScene::clear(const Site& s,float width,float depth,float margin) const {
    const float w=.5f*width+margin,d=.5f*depth+margin;
    const int nx=std::max(1,int(std::ceil(w*.78f))),ny=std::max(1,int(std::ceil(d*.78f)));
    for (int i=-nx;i<=nx;++i) for (int j=-ny;j<=ny;++j) {
        if (g.cell(s.xy(i*w/nx,j*d/ny))==1) return false;
    }
    return true;
}

void PeriodScene::beam(Vec a,Vec b,float radius,Paint colour,int sides) {
    const auto along=unit(b-a);
    auto f=unit(cross(along,std::abs(along.z)<.9f?Vec{0,0,1}:Vec{1,0,0}));
    auto r=cross(along,f);
    auto dir=[&](int i){return (f*std::cos(tau*i/sides)+r*std::sin(tau*i/sides))*radius;};
    for (int i=0;i<sides;++i) {
        auto u=dir(i),v=dir(i+1);
        g.quad(a+u,a+v,b+v,b+u,colour,.19f);
    }
}

void PeriodScene::bridge(int k,std::string_view text,Paint colour,float height) {
    Site a(g,at(k),heading(k)*-1);
    // Keep both piers behind the protection, including the outside
    // of a gravel trap. Check parallel pit lanes before accepting a span.
    const float limit=std::max(rail(k,-1),rail(k,1))+1.17f;
    float span=limit;
    for (int j=0;j<28;++j) {
        if (g.cell(a.xy(-span))!=1 && g.cell(a.xy(span))!=1) break;
        span+=.86f;
    }
    if (span>43 || g.cell(a.xy(-span))==1 || g.cell(a.xy(span))==1) return;
    for (float x:{span,-span}) {
        const float base=g.alt(a.xy(x))-a.base;
        a.box(x,0,base-.28f,.68f,1.75f,.93f,0xbfbcb2);
        for (float y:{-.61f,.61f}) a.box(x,y,base+.65f,.22f,.23f,height-base+1.12f,0x777d77,.23f);
        for (float z=.75f;z<height;z+=.6f) a.box(x,0,z,.13f,1.26f,.09f,steel);
        if (g.cell(a.xy(x,0))==1) continue;
        reserve(a.xy(x),2.);
    }
    a.box(0,0,height,2*span+1,1.9f,.18f,wire);
    for (float x=-span;x<span;x+=1.55f) {
        a.box(x,0,height+.16f,.115f,1.81f,1.45f,steel,.15f);
        beam(a.p(x,-.77f,height+.12f),a.p(x+1.55f,-.77f,height+1.54f),.06f,steel,4);
    }
    panel(a,text,colour,span*2+1,1.78f,height+.14f,1);
    a.face=a.face*-1;
    panel(a,text,colour,span*2+1,1.78f,height+.14f,1);
}
void PeriodScene::banners(int k,int side,int count,std::string_view label,Paint colour) {
    for (int i=0;i<count;i++) {
        const int u=k+i*10;
        const auto r=rail(u,side);
        auto b=inward(u,side*(r+1.45));
        if (!clear(b,10,.8f,.35f)) continue;
        const float z=c.wallGap?1.34f:.93f;
        for(float x:{-4.35f,4.35f}) b.box(x,0,-.75f,.10f,.10f,z+2,wire);
        panel(b,label,colour,9.82f,1.28f,z,.12f);
        reserve(b.at,3.4);
    }
}

void PeriodScene::roadDetails() {
    // The timing line and its distance boards follow the survey, even on
    // short urban approaches. Keep a clear driver's sightline along the fork.
    const bool town=round==5 || round==3;
    if (c.period) for (auto k:c.period->turnIn) {
        const int side=c.period->bends[wrap(k+12)]<0?1:-1;
        for (int d:{150,100,50}) {
            const int u=k-d;
            if (d!=50 && (std::abs(c.period->bends[wrap(u)])>.14 ||
                std::ranges::any_of(c.period->turnIn,[&](int t){return (k-t+n)%n<d+58 && k!=t;}))) continue;
            const float r=town?rail(u,side)+.32f:std::min(rail(u,side)-1.85f,edge(u)+2.04f);
            Site b(g,at(u,side*r),heading(u)*-1);
            if (!clear(b,2.3f,.46f,.22f)) continue;
            const float z=town?2.02f:.45f;
            for (float x:{-.79f,.79f}) b.box(x,0,-.32f,.064f,.073f,z+1.32f,0x52534c);
            b.box(0,.12f,z-.04f,2.38f,.095f,1.16f,0x1f2528);
            panel(b,std::to_string(d),white,2.28f,1.08f,z,.21f);
            reserve(b.at,2);
        }
        // Scuff the loaded tyre first. Short, isolated lock-ups are easier
        // to read at eye height than identical long stripes at every turn.
        const unsigned seed=noise(k,round);
        if (seed%7==1) continue;
        const int length=7+int((seed>>4)%17);
        const int end=k-int((seed>>10)%19);
        const double centre=side*(edge(k)*(.18+.033*(seed%9)));
        for (int wheel:{-1,1}) {
            if (wheel!=side && seed%3) continue;
            const int first=end-length+(wheel==side?0:length/3);
            auto mark=[&](int u,int lip) {
                const double f=double(u-first)/(end-first);
                const double dx=.018+.09*std::sin(3.14*f);
                const double shift=centre+side*(.27-.7*f*f)+.04*std::sin(8*f);
                return at(u,wheel*.79+shift+dx*lip);
            };
            for (int u=first;u<end;++u) {
                if (noise(u,seed)%17==0) continue;
                const bool faint=wheel!=side || u+3>end || u<first+2;
                g.ground(mark(u,-1),mark(u+1,-1),mark(u+1,1),mark(u,1),
                         faint?0x64625e:seed%2?0x595856:0x565553,.011f);
            }
        }
    }
    for (int k=0;k<n;k+=2) {
        // Repaired joints, sealed cracks, short faded lane dashes and
        // stepped drains. Tuck below the road wherever a bridge passes.
        if (round==15 && std::abs(k-4773)<100) continue;
        const float w=edge(k);
        auto stripe=[&](float x,float width,Paint paint,float z=.017f) {
            g.ground(at(k,x),at(k+2,x),at(k+2,x+width),at(k,x+width),paint,z);
        };
        if (town) {
            for (int side:{-1,1}) {
                if (g.cell(at(k,(w+.65)*side))!=1) {
                    stripe((w+.26f)*side,.26f*side,0x8d8374);
                    stripe((w+.52f)*side,.07f*side,0x473f35);
                }
                if (k%58==0) {
                    Site cover(g,at(k,(w-.32)*side),heading(k));
                    if (g.cell(cover.at)!=1) continue;
                    cover.box(0,0,-.013f,.43f,.69f,.026f,tar);
                    for (int j=-3;j<=3;++j) cover.box(0,j*.083f,.013f,.40f,.021f,.007f,0x8f8779);
                }
            }
            if (round==5 && k%12<4 && std::abs(c.period->bends[k])<.04) {
                for (int side:{-1,1}) stripe(2.94f*side,.10f,0xbbaf8d);
                stripe(-.15f,.091f,0xc7a754);stripe(.06f,.091f,0xc7a754);
            }
            if (round==3 && k%14<6 && (k<240 || (k>370 && k<680) || (k>1530 && k<2130)))
                stripe(-.06f,.12f,0xbfb9a4);
        }
        if (k%(town?24:94)==0) {
            const double span=1+g.rand()*w;
            const double off=(2*g.rand()-1)*(w-span*.5-.26);
            double a=k;
            auto base=at(k),f=heading(k),right=f.right();
            for (int t=0;t<8;++t) {
                const double b=a+g.rand()*.49-.22;
                auto p=base+right*(off+span*(t/8.-.5))+f*(a-k);
                auto q=base+right*(off+span*((t+1)/8.-.5))+f*(b-k);
                g.ground(p,q,q+f*.048,p+f*.048,0x3f3e39,.012f);
                a=b;
            }
        }
        // Add security mesh and cranked uprights to the active spectator
        // areas. Urban walls carry a lighter net full lap.
        for (int side:{-1,1}) {
            if (round==15 && (std::abs(k-4773)<120 || k<245 || k>5520)) continue;
            const float r=rail(k,side);
            if (!town && !(k<240 || k>n-280 || r>19 || round==6)) continue;
            auto a=at(k,side*(r+.39)),b=at(k+2,side*(rail(k+2,side)+.39));
            if (g.cell(a)==1 || g.cell(b)==1 || (b-a).length()>3.2) continue;
            auto x=g.road(a),y=g.road(b);
            auto top=v3(heading(k).right()*(-.39*side),2.99f);
            const Vec zero{0,0,.83f},up{0,0,2.6f};
            if (k%4==0) {
                beam(x-Vec{0,0,.12f},x+up,.042f,wire,4);
                beam(x+up,x+top,.035f,wire,4);
            }
            for (float z:{1.15f,1.83f,2.56f,2.98f}) {
                const auto d=z>2.8f?top:Vec{0,0,z};
                g.quad(x+d,y+d,y+d+Vec{0,0,.021f},x+d+Vec{0,0,.021f},0x4c5655,.22f);
            }
            if (k%4==0 && (town || round==6 || k<200 || k>n-200)) {
                auto d=(y-x)*2.f;
                g.quad(x+zero,x+d+up,x+d+up+Vec{0,0,.014f},x+zero+Vec{0,0,.014f},0x767d77);
            }
        }
    }
}

void Park::periodScenery() {
    PeriodScene scene(*this);
    scene.landscape();
    if (c.period) scene.pitBuildings();
    scene.roadDetails();
    scene.locations();
}
} // namespace df::graphics::grounds
