#include "world_detail.hpp"

namespace df::graphics::grounds {
void Park::forest() {
    if (std::min(c.width,c.height)<16) return;
    const auto& v=venue;
    const bool period=c.period || c.suzuka();
    std::vector<Pt> sites=std::move(planting);
    int shift=c.wallGap?12:6;
    if (!period) {
    for (int x=8;x<c.width-8;x+=shift) for (double y:{8.,c.height-8}) sites.push_back({double(x),y});
    for (int y=8;y<c.height-8;y+=shift) for (double x:{8.,c.width-8}) sites.push_back({x,double(y)});
    if (c.wallGap) {
        for (size_t i=0,n=c.route.size();i<n;i+=15) {
            auto f=normalise(c.route[(i+1)%n]-c.route[(i+n-1)%n]);
            for (int side:{-1,1}) sites.push_back(c.route[i]+f.right()*(side*(29+22*rand())));
        }
    } else for (int i=0;i<680;i++) sites.push_back({7+(c.width-14)*rand(),7+(c.height-14)*rand()});
    if (c.suzuka() || v.banner=="SPA" || v.banner=="MONZA" || v.banner=="HOCKENHEIM") {
        const auto path=c.baseRoute();
        for (int i=1;i+1<int(path.size());i+=6) {
            if (c.suzuka() && (i<325 || i>5475)) continue;
            const auto normal=normalise(path[i+1]-path[i-1]).right();
            for (int side:{-1,1}) {
                sites.push_back(path[i]+normal*(side*(34+17*rand())));
                if (rand()<.68f) sites.push_back(path[i]+normal*(side*(49+18*rand())));
            }
        }
    }
    }
    auto branch=[&](Vec a,Vec b,float r,float w,Paint bark,int sides=5) {
        auto along=unit(b-a),e=unit(cross(along,{.1f,1,0})),f=unit(cross(along,e));
        auto offset=[&](int k){return e*std::cos(k*tau/sides)+f*std::sin(k*tau/sides);};
        for (int j=0;j<sides;j++) {
            auto u=offset(j),s=offset(j+1);
            quad(a+u*r,a+s*r,b+s*w,b+u*w,bark,5.f/1024);
        }
    };
    auto spray=[&](Vec a,Vec b,Vec d,Vec e,Paint col,int layer) {
        auto normal=components(unit(cross(b-a,d-a)));
        Vec pos[]={a,b,d,e};
        constexpr int mask[]={1,2,4,3};
        for (int j:{0,1,2,0,2,3})
            mesh.push_back({components(pos[j]),normal,rgb(col),(6.f+(4*layer+mask[j])/64.f)/1024});
    };
    std::vector<unsigned char> occupied(c.cells.size());
    const std::size_t foreground=sites.size();
    sites.insert(sites.end(),groves.begin(),groves.end());
    for (std::size_t index=0;index<sites.size();++index) {
        const auto p=sites[index];
        const bool distant=index>=foreground;
        if (!period && (p.x<6 || p.x>c.width-6 || p.y<6 || p.y>c.height-6)) continue;
        float r=2.8f+rand()*2.9f;
        int i=int(p.x*2),j=int(p.y*2),k=j*c.columns+i,m=int(std::ceil((r+(period?2:21))*2));
        const bool onMap=i>=9 && j>=9 && i<c.columns-9 && j<c.rows-9;
        if (onMap && (occupied[k] || c.cells[k])) continue;
        bool clear=true;
        for (auto& [point,radius]:reserved) if (std::abs(point.x-p.x)<radius+r && std::abs(point.y-p.y)<radius+r &&
            (point-p).dot(point-p)<(radius+r)*(radius+r)) {clear=false;break;}
        for (int y=std::max(0,j-m);onMap && clear && y<std::min(c.rows,j+m);y++) {
            auto start=c.cells.begin()+y*c.columns;
            auto end=start+std::min(c.columns,i+m);
            clear=std::find(start+std::max(0,i-m),end,1)==end;
        }
        if (!clear) continue;
        if (onMap) for (int y=j-8;y<j+8;y++) std::fill_n(occupied.begin()+y*c.columns+i-8,16,std::uint8_t{1});
        auto root=road(p);
        Vec up{0,0,1};
        if(period){
            for(auto& bank:bankside)root.z=bank.seat(p,root.z);
            // Root the trunk below the sampled surface to keep it embedded
            // when the two triangles meet at a crest.
            root.z-=.16f;
        }
        if(distant) {
            // A pair of intersecting groups of branches keeps the colour
            // and transparency of the close trees. Dense groves no longer
            // require the full set of bark and twig faces in every mirror.
            bool conifer=rand()<v.pines;
            const float wide=(conifer?3.41f:4.1f)+rand()*3.32f;
            const float high=(conifer?13.4f:9.41f)+rand()*6.1f;
            const auto trunk=root+up*(high*.39f);
            const Paint foliage=v.autumn && rand()<.26f?0xb35b2e:conifer?
                (rand()<.6f?0x2b5139:0x416947):(rand()<.5f?0x4e743e:0x647e3c);
            float angle=tau*rand();
            Vec l{.16f,.1f,0};
            quad(root-l,root+l,trunk+l*.48f,trunk-l*.48f,0x584333,5.f/1024);
            quad(root-Vec{0,.17f,0},root+Vec{0,.17f,0},trunk+Vec{0,.08f,0},trunk-Vec{0,.08f,0},0x624b37,5.f/1024);
            for(int part=0;part<3;++part) {
                float a=angle+part*tau/3.f;
                Vec f{std::cos(a),std::sin(a),0},s{-f.y,f.x,0};
                auto low=root+f*(.28f*wide)+up*(high*(conifer?.055f:.163f));
                auto top=root-f*(wide*(conifer?.02f:.22f))+up*high;
                float peak=wide*(conifer?.22f:.78f);
                auto wing=s*wide,head=s*peak;
                spray(low-wing,low+wing,top+head+up*.34f,top-head,foliage,rng()%4);
            }
            continue;
        }
        if (v.palms && rand()<.70f) {
            Vec tip=root+Vec{rand()*2-1,rand()*2-1,8.4f+rand()*3};
            branch(root,tip,.27f,.16f,0x8f7150,7);
            for (int l=0;l<14;l++) {
                float a=l*2.4f,sine=std::sin(a),u=std::cos(a),lift=.8f+rand()*3.f;
                Vec dir{u,sine,0},side{-sine,u,0};
                auto start=tip;
                for (int j0=1;j0<=6;j0++) {
                    float f=j0/6.f;
                    auto finish=tip+dir*(f*r)+up*(lift*(2*f-2.65f*f*f));
                    float b=.62f*std::sin(f*2.85f);
                    for (int sign:{-1,1}) {
                        auto spread=side*(sign*b)-up*.25f;
                        quad(start,start+spread,finish+spread,finish,l%2?0x538343:0x6f974d,(1+f)/1024);
                    }
                    start=finish;
                }
            }
            continue;
        }
        branch(root,root+up*4.5f,.27f,.1485f,0x65513b);
        float height=period?.89f+rand()*.66f:1.05f+rand()*.41f;
        if (!period) r=std::min(r,.57f*float(std::min({p.x,c.width-p.x,p.y,c.height-p.y})));
        if (rand()<v.pines) {
            constexpr Paint colour[]={0x233e32,0x315442,0x325643,0x3c6449,0x345b45,0x416e52,0x335f48,0x527d55};
            constexpr float profile[][2]={{.09f,1.2f},{.9f,1.3f},{.43f,3.5f},{.74f,3.6f},{.3f,5.5f},{.62f,5.65f},{.22f,7.7f},{.38f,7.8f},{.01f,10.45f}};
            Vec prev[7]{};
            for (int tier=0;tier<=8;tier++) {
                Vec ring[7];
                for (int b=0;b<7;b++) {
                    float s=profile[tier][0]*r*.56f*(.83f+rand()*.33f),a=b*tau/7;
                    ring[b]=root+Vec{std::cos(a)*s,std::sin(a)*s,height*profile[tier][1]-.12f+rand()*.24f};
                }
                if (tier) for (int b=0;b<7;b++) {
                    int a=(b+6)%7;
                    quad(prev[b],ring[b],ring[a],prev[a],colour[tier-1],(1+tier/8.f)/1024);
                }
                std::copy_n(ring,7,prev);
            }
            constexpr float reach[]={1,.82f,.63f,.43f};
            for (int level=0;level<4;level++) for (int b=0;b<7;b++) {
                float a=b*tau/7+level*2.4f-.15f+.3f*rand();
                Vec f{std::cos(a),std::sin(a),0},s{-f.y,f.x,0};
                float cone=r*reach[level],span=cone*(.94f+.3f*rand()),w=cone*(.45f+.17f*rand());
                auto low=root+up*((1.02f+2.02f*level-.38f+.76f*rand())*height);
                auto high=low+up*(height*(2.86f+.76f*rand()));
                spray(low+f*span+s*w,low+f*span-s*w,high-s*(w*.56f),high+s*(w*.56f),colour[2*level+1],4+b%4);
            }
        } else {
            constexpr Paint hues[][4]={{0x384927,0x476334,0x628444,0x79924b},{0x2f4c36,0x456843,0x567c4d,0x658d54},
                {0x455428,0x586d35,0x7b8f40,0x8c9a51},{0x7e3024,0xaa4123,0xca5830,0xe5903e},{0x896203,0xbd7a15,0xd89b23,0xf3bc62}};
            auto& palette=hues[v.autumn?3+rng()%2:rng()%3];
            auto crown=[&](Vec origin,float radius,float h,int sides) {
                float phase=rand()*tau;
                for (int b=0;b<sides;b++) {
                    float level=float(b)/(sides-1),a=phase+2.4f*b-.28f+.56f*rand();
                    Vec f{std::cos(a),std::sin(a),0},s{-f.y,f.x,0};
                    auto mid=origin+f*(radius*(.22f+.27f*rand())*(1.15f-level));
                    float incline=radius*(.39f+.3f*rand())*(b%3==1?-.75f:1.f),w=radius*(.81f+.28f*rand());
                    float head=w*(.76f+.22f*rand()),roll=h*(-.95f+1.9f*rand());
                    auto low=mid+f*incline+up*(h*(1.14f+.9f*rand()+2.2f*level));
                    auto high=mid-f*incline+up*(h*(6.18f+1.38f*rand()+2.2f*level));
                    auto col=palette[std::min(3,int(2.65f*level+rand()))];
                    spray(low-s*w-up*roll,low+s*w+up*roll,high+s*head+up*roll,high-s*head-up*roll,col,rng()%4);
                }
            };
            crown(root,r,height,7);
            for (int arm=0;arm<(c.wallGap?1:3);arm++) {
                float a=arm*tau/3-.6f+rand()*1.2f;
                auto tip=root+Vec{std::cos(a)*r*.58f,std::sin(a)*r*.58f,.3f+rand()*3.4f};
                branch(root+up*2.52f,tip+up*(2.63f*height),.145f,.045f,0x725a43,3);
                crown(tip,r*.59f,height*.63f,5);
            }
        }
    }
}
} // namespace df::graphics::grounds
