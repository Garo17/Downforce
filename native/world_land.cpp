#include "world.hpp"
#include "period_scene.hpp"
#include <numeric>

namespace df::graphics {
namespace {
using Bytes=std::vector<std::uint8_t>;
using Samples=std::vector<float>;

// The painted-edge mask and height survey both use the original clamped
// binomial kernel. The collision grid remains in track metres throughout.
void soften(Samples& a,int w,int h,int step,int passes) {
    Samples temp(a.size());
    auto line=[](const float* p,int stride,int i,int n,int d) {
        int l=std::min(i,d)*stride,r=std::min(n-1-i,d)*stride;
        int ll=std::min(i,2*d)*stride,rr=std::min(n-1-i,2*d)*stride;
        return ((p[-ll]+p[rr])+4*(p[-l]+p[r])+6*(*p))*.0625f;
    };
    for (int pass=0;pass<passes;++pass) {
        for (int y=0,k=0;y<h;y++) for (int x=0;x<w;x++,k++)
            temp[k]=line(a.data()+k,w,y,h,step);
        for (int y=0,k=0;y<h;y++) for (int x=0;x<w;x++,k++)
            a[k]=line(temp.data()+k,1,x,w,step);
    }
}
Bytes outline(const Circuit& c,const Bytes& cell) {
    const int w=c.columns,h=c.rows;
    Bytes mask(cell.size());
    if (c.wallGap && !c.period && c.designHalfWidth && !c.baseRoute().empty()) {
        // Use the closest authored normal on surveyed street straights.
        for (size_t i=0;i<cell.size();i++) mask[i]=cell[i]==1?255:0;
        auto path=c.baseRoute();
        Samples distance(cell.size(),1.e9f);
        for (int side:{-1,1}) {
            for (size_t i=0,n=path.size();i<n;i++) {
                auto axis=path[(i+1)%n]-path[(i+n-1)%n];
                auto normal=axis.right()*(side/std::max(.0001,axis.length()));
                auto edge=path[i]+normal*(*c.designHalfWidth);
                // Preserve the paved fork where a street pit lane meets the lap.
                const auto outside=edge+normal*.75;
                if (!c.adelaide && c.surfaceAt(outside.x,outside.y)==DrivingSurface::road &&
                    !c.racingSurfaceAt(outside.x,outside.y)) continue;
                for (int y=std::max(0,int(edge.y*2)-2);y<=std::min(h-1,int(edge.y*2)+2);y++)
                    for (int x=std::max(0,int(edge.x*2)-2);x<=std::min(w-1,int(edge.x*2)+2);x++) {
                        auto d=CircuitPoint{.5*x+.25,.5*y+.25}-edge;
                        int k=y*w+x;
                        float dt=float(std::abs(d.dot(axis)));
                        if (dt>distance[k]) continue;
                        mask[k]=std::uint8_t(255*std::clamp(.5-normal.dot(d),0.,1.));
                        distance[k]=dt;
                    }
            }
            std::fill(distance.begin(),distance.end(),1.e9f);
        }
        return mask;
    }
    constexpr int edge=256,halo=20;
    for (int y=0;y<h;y+=edge) for (int x=0;x<w;x+=edge) {
        int l=std::max(0,x-halo),t=std::max(0,y-halo);
        int a=std::min(w,x+edge+halo)-l,b=std::min(h,y+edge+halo)-t;
        Samples fine(a*b);int count=0;
        for (int j=0;j<b;j++) for (int i=0;i<a;i++) {
            if (cell[(j+t)*w+(i+l)]==1) {fine[j*a+i]=1;count++;}
        }
        if (!count) continue;
        soften(fine,a,b,1,4);
        auto wide=fine;
        soften(wide,a,b,2,3);
        for (int j=y;j<std::min(h,y+edge);j++) for (int i=x;i<std::min(w,x+edge);i++) {
            int k=(j-t)*a+i-l;
            float f=2*fine[k]-.5f, delta=4*wide[k]-1.5f-f;
            mask[j*w+i]=std::uint8_t(255*std::clamp(f+delta*std::clamp(2-8*std::abs(delta),0.f,1.f),0.f,1.f));
        }
    }
    return mask;
}

// Circular station coordinates keep a continuous gradient through the
// timing line. The nearest side uses the sampled road tangent, including
// through tight chicanes. The pit lane retains its own painted apron.
void pavement(Vertices& v,const Circuit& c,unsigned w,unsigned h,float dx,float dy) {
    const auto path=c.baseRoute();
    const int n=int(path.size());
    if (!n)return;
    std::vector<float> best(v.size(),16*16);
    for(auto& p:v)p.colour={0,0,24};
    for(int k=0;k<n;++k){
        auto a=path[k],axis=grounds::normalise(path[(k+1)%n]-path[(k+n-1)%n]);
        if (c.suzuka() && std::abs(k-4773)<47)continue;
        const int x1=std::max(1,int((a.x-16)/dx)+1),y1=std::max(1,int((a.y-16)/dy)+1);
        const int x2=std::min(int(w)-2,int((a.x+16)/dx)+2),y2=std::min(int(h)-2,int((a.y+16)/dy)+2);
        for(int y=y1;y<=y2;++y)for(int x=x1;x<=x2;++x){
            const auto index=y*w+x;
            auto& p=v[index];
            const double rx=p.position[0]-a.x,ry=p.position[1]-a.y;
            const float d=float(rx*rx+ry*ry);
            if(d>=best[index])continue;
            best[index]=d;
            const double station=k+axis.x*rx+axis.y*ry;
            const auto phase=float(station*grounds::tau/n);
            p.colour={std::cos(phase),std::sin(phase),float(axis.x*ry-axis.y*rx)};
        }
    }
}

void buildField(Land& land,const Circuit& c) {
    auto& field=land.terrain;
    auto& floor=land.floor;
    const bool period=c.period || c.suzuka();
    field.extentX=float(c.width);field.extentY=float(c.height);
    auto layer=c.layers.find("height");
    if (layer!=c.layers.end() && layer->second.size()==size_t(c.columns)*c.rows) {
        auto [lo,hi]=std::minmax_element(layer->second.begin(),layer->second.end());
        if (!period && *lo==*hi) std::fill(field.field.begin(),field.field.end(),*lo);
        else {
            double step=std::max(1.,std::sqrt(c.width*c.height/480000.));
            auto nx=int(std::ceil(c.width/step)),ny=int(std::ceil(c.height/step));
            field.width=nx+1;field.height=ny+1;field.field.resize(size_t(nx+1)*(ny+1));
            auto survey=layer->second;
            int w=c.columns,h=c.rows;
            soften(survey,w,h,1,3);
            for (int y=0;y<=ny;y++) for (int x=0;x<=nx;x++) {
                double a=std::clamp(double(x)*w/nx-.5,0.,w-1.),b=std::clamp(double(y)*h/ny-.5,0.,h-1.);
                int i=int(a),j=int(b);
                auto row=[&](int n){return std::lerp(survey[n*w+i],survey[n*w+std::min(i+1,w-1)],float(a-i));};
                float height=std::lerp(row(j),row(std::min(j+1,h-1)),float(b-j));
                // Cut the harbour out of the outer field. The low-tide
                // line is wholly beyond both the street and pit walls.
                if (c.period && c.period->round==3 && a*.5>120 &&
                    b*.5>=grounds::harbourEdge(a*.5)-.67) height=-3.4f;
                field.field[y*(nx+1)+x]=height;
            }
        }
    }
    Vertices v;std::vector<unsigned> indices;
    const unsigned nx=field.width,ny=field.height,w=nx+2,h=ny+2;
    v.reserve(size_t(w)*h);indices.reserve(size_t(w-1)*(h-1)*6);
    float dx=field.extentX/(nx-1),dy=field.extentY/(ny-1);
    for (unsigned j=0;j<h;j++) for (unsigned i=0;i<w;i++) {
        auto x=std::clamp(i,1u,nx)-1,y=std::clamp(j,1u,ny)-1;
        float a=i==0?-700.f:i==nx+1?field.extentX+700:x*dx;
        float b=j==0?-700.f:j==ny+1?field.extentY+700:y*dy;
        auto local=[&](unsigned r,unsigned s){return field.field[s*nx+r];};
        auto l=x?x-1:x,r=std::min(x+1,nx-1),u=y?y-1:y,d=std::min(y+1,ny-1);
        Vec normal=unit({(local(l,y)-local(r,y))/((r-l)*dx),(local(x,u)-local(x,d))/((d-u)*dy),1});
        v.push_back({{a,b,local(x,y)},components(normal),{1,1,1},0});
        if (!period && i+1<w && j+1<h) {
            unsigned k=j*w+i;
            indices.insert(indices.end(),{k,k+1,k+w,k+w,k+1,k+w+1});
        }
    }
    if(period){
        pavement(v,c,w,h,dx,dy);
        // A view down the road only needs part of the height grid.
        // Include the border quads in the bounds of their own batches.
        constexpr unsigned tile=46;
        for(unsigned y=0;y<h-1;y+=tile)for(unsigned x=0;x<w-1;x+=tile){
            Vec low{1e7f,1e7f,1e7f},high{-1e7f,-1e7f,-1e7f};
            const auto lastX=std::min(w-1,x+tile),lastY=std::min(h-1,y+tile);
            const int first=int(indices.size());
            for(unsigned j=y;j<=lastY;++j)for(unsigned i=x;i<=lastX;++i) {
                const auto k=j*w+i;
                const auto p=asVec(v[k].position);
                low={std::min(low.x,p.x),std::min(low.y,p.y),std::min(low.z,p.z)};
                high={std::max(high.x,p.x),std::max(high.y,p.y),std::max(high.z,p.z)};
                if(i<lastX && j<lastY) indices.insert(indices.end(),{k,k+1,k+w,k+w,k+1,k+w+1});
            }
            const auto span=high-low;
            land.groundTiles.push_back({(high+low)*.5f,.5f*std::sqrt(span.dot(span))+1,first,
                                        int(indices.size())-first,0});
        }
    }
    floor.upload(v,false,indices);
}
}

void Land::paint() {
    const auto& c=*course;
    auto& cell=c.groundCells.empty()?c.cells:c.groundCells;
    int w=c.columns,h=c.rows;
    if (w<=0 || h<=0 || cell.size()!=size_t(w)*h)
        throw std::runtime_error("The circuit has no usable surface.");
    GLint limit=0;glGetIntegerv(GL_MAX_TEXTURE_SIZE,&limit);
    if (std::max(w,h)>limit) throw std::runtime_error("The circuit exceeds the GPU texture extent.");
    auto mask=outline(c,cell);
    if (c.suzuka()) {
        // The upper lane continues past the ground raster cut. Overlap the
        // ends of the deck to avoid painting a white line across the road.
        for (auto& deck:c.decks) for (double sign:{-1.,1.}) {
            const auto end=deck.point(sign*deck.extent(),0);
            for (int y=int(end.y*2)-20;y<=int(end.y*2)+20;++y)
                for (int x=int(end.x*2)-20;x<=int(end.x*2)+20;++x) {
                    const auto [along,across]=deck.local((x+.5)/2.,(y+.5)/2.);
                    if (std::abs(std::abs(along)-deck.extent())<3 && std::abs(across)<deck.halfWidth-.15)
                        mask[std::size_t(y)*w+x]=255;
                }
        }
    }
    coverage.bytes(w,h,1,mask.data(),false);
    // Grow street shoulders only as far as concrete, including forked roads.
    Bytes paved;
    if (c.wallGap) {
        paved.resize(cell.size());
        std::vector<int> frontier;
        for (int i=0;i<w*h;i++) if (cell[i]==1) {paved[i]=1;frontier.push_back(i);}
        int passes=int(std::ceil((*c.wallGap+.5)*2*std::sqrt(2.)));
        while (!frontier.empty() && passes-->0) {
            std::vector<int> next;
            for (auto k:frontier) {
                auto fill=[&](int n) {
                    if (!paved[n] && cell[n]!=2) {paved[n]=1;next.push_back(n);}
                };
                if (k%w) fill(k-1);
                if (k%w<w-1) fill(k+1);
                if (k>=w) fill(k-w);
                if (k<w*(h-1)) fill(k+w);
            }
            frontier.swap(next);
        }
    }
    Bytes rgb(cell.size()*3);
    for (int y=0,k=0;y<h;y++) for (int x=0;x<w;x++,k++) {
        auto set=[&](int r,int g,int b) {rgb[k*3]=std::uint8_t(r);rgb[k*3+1]=std::uint8_t(g);rgb[k*3+2]=std::uint8_t(b);};
        int tone=((y+x/3)/24)%2*5;
        if (cell[k]==1) set(99,98,91);
        else if (!c.apron.empty() && c.apron[k]) set(146,139,121);
        else if (!paved.empty() && paved[k]) set(135,125,132);
        else set(108+tone,134+tone,73+tone);
    }
    if (c.suzuka()) {
        // Concrete apron between the pit wall and the garages. Leave the
        // racing and pit-lane masks untouched, including their white lines.
        const auto route=c.baseRoute();
        const auto axis=route[1]-route[0];
        const auto along=axis*(1./axis.length()),across=along.right();
        for (int i=-400;i<=140;++i) for (int j=18;j<=95;++j) {
            const auto p=route[0]+along*(i*.5)+across*(j*.5);
            for (int y=int(p.y*2);y<=int(p.y*2)+1;++y) for (int x=int(p.x*2);x<=int(p.x*2)+1;++x) {
                if (x<0 || y<0 || x>=w || y>=h) continue;
                const int k=y*w+x;
                if (cell[k]) continue;
                const auto d=CircuitPoint{(x+.5)*.5,(y+.5)*.5}-route[0];
                const int tone=std::abs(std::remainder(d.dot(along),7.))<.21 ? -8 : 0;
                rgb[k*3]=144+tone;rgb[k*3+1]=142+tone;rgb[k*3+2]=134+tone;
            }
        }
    }
    if (c.period || c.suzuka()) grounds::paintPeriod(c,rgb);
    grass.bytes(w,h,3,rgb.data());
    buildField(*this,c);
}
Land::Land(std::shared_ptr<const Circuit> survey,int entries):course(std::move(survey)),cars(entries) {
    paint();
    furnish();
    check("Circuit upload");
}
Land::~Land(){if (shadow) DeleteFramebuffers(1,&shadow);}
void Land::shadows(const Program& depth,Vec sun) {
    if (shadow && (sun-previousSun).dot(sun-previousSun)<.00012f) return;
    previousSun=sun;
    int w=std::clamp(int(terrain.extentX*8),1024,6144);
    int h=std::clamp(int(terrain.extentY*8),1024,6144);
    if (!shadow) {
        permanent.create();permanent.shadow(w,h,nullptr);
        setFilter(GL_TEXTURE_2D,false,false,false);
        GenFramebuffers(1,&shadow);
        BindFramebuffer(framebuffer,shadow);
        FramebufferTexture2D(framebuffer,depthAttachment,GL_TEXTURE_2D,permanent.id,0);
        glDrawBuffer(GL_NONE);glReadBuffer(GL_NONE);
        if (CheckFramebufferStatus(framebuffer)!=complete) throw std::runtime_error("Circuit shadow creation failed.");
    } else BindFramebuffer(framebuffer,shadow);
    auto [low,high]=std::minmax_element(terrain.field.begin(),terrain.field.end());
    float mid=(*low+*high)*.5f, dz=1.f/(35+(*high-*low)*.5f);
    float kx=2.f/(terrain.extentX+56),ky=2.f/(terrain.extentY+56);
    float a=sun.x/std::max(.2f,sun.z),b=sun.y/std::max(.2f,sun.z);
    light={{{kx,0,-a*kx,kx*(a*mid-terrain.extentX*.5f)},
            {0,ky,-b*ky,ky*(b*mid-terrain.extentY*.5f)},
            {0,0,-dz,dz*mid},{0,0,0,1}}};
    glViewport(0,0,w,h);glDisable(GL_SCISSOR_TEST);
    glEnable(GL_DEPTH_TEST);glClear(GL_DEPTH_BUFFER_BIT);
    depth.use();depth.set("camera",light);depth.set("model",Matrix{});depth.set("articulated",0);
    // This map holds static casters. The track is a receiver, and the
    // shader intentionally samples just above a scenery silhouette.
    fixtures.draw();
    BindFramebuffer(framebuffer,0);
}
} // namespace df::graphics
