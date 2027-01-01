#pragma once
#include "world.hpp"
#include <map>

namespace df::graphics::track_effects {

inline float fraction(float value) { return value-std::floor(value); }
inline float ease(float a,float b,float value) {
    const auto f=std::clamp((value-a)/(b-a),0.f,1.f);
    return f*f*(3-2*f);
}
inline float random(unsigned seed) {
    seed^=seed>>16;seed*=0x7feb352du;seed^=seed>>15;seed*=0x846ca68bu;seed^=seed>>16;
    return float(seed>>8)*(1.f/16777216.f);
}

inline float treadInk(float phase,float across) {
    // One repeatable 128 m strip in tread space. Cache its pressure bands
    // and worn grooves so a grid braking together does not evaluate them
    // separately for every affected road texel.
    constexpr unsigned length=4096,lanes=65;
    static const auto pattern=[] {
        std::vector<unsigned char> ink(length*lanes);
        for (unsigned step=0;step<length;++step) {
            const float angle=float(step)*2*std::numbers::pi_v<float>/length;
            const float pressure=.86f+.13f*std::sin(angle*37)+.12f*std::sin(angle*107)+.065f*std::sin(angle*307);
            std::array<float,3> centre{},depth{};
            const std::array spread{-.53f,.42f,.77f};
            for (unsigned g=0;g<spread.size();++g) {
                const auto lane=spread[g];
                centre[g]=lane+.11f*std::sin(angle*39+lane*8)+.04f*std::sin(angle*91);
                depth[g]=.41f+.24f*std::sin(angle*31+lane*11);
            }
            for (unsigned lane=0;lane<lanes;++lane) {
                const float side=float(lane)/32-1;
                float density=pressure;
                for (unsigned g=0;g<centre.size();++g) {
                    const float groove=(side-centre[g])/.18f;
                    density*=1-depth[g]*std::exp(-groove*groove);
                }
                ink[step*lanes+lane]=static_cast<unsigned char>(std::lround(std::clamp(density,.12f,1.f)*255));
            }
        }
        return ink;
    }();
    const auto step=unsigned(std::lround(32*phase))&(length-1);
    const auto lane=unsigned(std::lround(std::clamp(across,-1.f,1.f)*32+32));
    return pattern[step*lanes+lane]*(1.f/255);
}

struct PixelBounds {
    int left=0,bottom=0,right=0,top=0;
    bool empty() const {return right<=left || top<=bottom;}
    void include(int x,int y) {
        if (empty()) {*this={x,y,x+1,y+1};return;}
        left=std::min(left,x);bottom=std::min(bottom,y);
        right=std::max(right,x+1);top=std::max(top,y+1);
    }
};

// RGBA/one-channel uploads in this pass share the renderer's unpack state.
struct Unpack {
    static constexpr GLenum rowLength=0x0cf2;
    GLint alignment=0,stride=0;
    Unpack() {
        glGetIntegerv(GL_UNPACK_ALIGNMENT,&alignment);
        glGetIntegerv(rowLength,&stride);
        glPixelStorei(GL_UNPACK_ALIGNMENT,1);
    }
    ~Unpack() {
        glPixelStorei(rowLength,stride);
        glPixelStorei(GL_UNPACK_ALIGNMENT,alignment);
    }
};

class RubberAtlas {
    static constexpr int metres=8,ppm=24,pitch=metres*ppm+2;
    struct Tile {
        unsigned slot;
        std::vector<unsigned char> pixels=std::vector<unsigned char>(pitch*pitch);
        PixelBounds dirty{0,0,pitch,pitch};
    };
    Picture image_;
    int columns_=1,rows_=1,stride_=0,slots_=0,uploadedRows_=0;
    std::vector<unsigned char> lookup_;
    std::map<int,Tile> tiles_;
    PixelBounds lookupDirty_;
public:
    void reset(const Terrain& ground) {
        columns_=std::max(1,int(std::ceil(ground.extentX/metres)));
        rows_=std::max(1,int(std::ceil(ground.extentY/metres)));
        stride_=slots_=uploadedRows_=0;
        lookup_.assign(size_t(columns_)*rows_*2,255);
        lookupDirty_={0,0,2*columns_,rows_};
        tiles_.clear();
    }
    void stroke(Vec a,Vec b,float halfWidth,float start,float finish,float phase) {
        const auto delta=b-a;
        const float length=std::hypot(delta.x,delta.y);
        if (length<.0001f) return;
        if (!stride_) {
            GLint supported=0;
            glGetIntegerv(GL_MAX_TEXTURE_SIZE,&supported);
            const int limit=std::min(8192,int(supported));
            stride_=std::min(255,limit/pitch);
            slots_=stride_*std::min(255,(limit-rows_)/pitch);
            if (columns_*2>limit || slots_<=0) {stride_=1;slots_=0;}
        }
        const float soft=std::max(.8f/ppm,.36f*halfWidth),reach=halfWidth+soft;
        const int left=int(std::floor((std::min(a.x,b.x)-reach)*ppm));
        const int right=int(std::ceil((std::max(a.x,b.x)+reach)*ppm));
        const int bottom=int(std::floor((std::min(a.y,b.y)-reach)*ppm));
        const int top=int(std::ceil((std::max(a.y,b.y)+reach)*ppm));
        constexpr int size=pitch-2;
        const Vec forward{delta.x/length,delta.y/length,0};
        for (int y=std::max(0,(bottom-1)/size);y<std::min(rows_,top/size+1);++y)
            for (int x=std::max(0,(left-1)/size);x<std::min(columns_,right/size+1);++x) {
                const int key=y*columns_+x;
                auto found=tiles_.find(key);
                if (found==tiles_.end()) {
                    const auto slot=unsigned(tiles_.size());
                    if (slot>=unsigned(slots_)) continue;
                    found=tiles_.try_emplace(key,Tile{slot}).first;
                    lookup_[2*key]=static_cast<unsigned char>(slot%stride_);
                    lookup_[2*key+1]=static_cast<unsigned char>(slot/stride_);
                    lookupDirty_.include(2*x,y);lookupDirty_.include(2*x+1,y);
                }
                const int ox=x*size-1,oy=y*size-1;
                const int first=std::max(left,ox),last=std::min(right,ox+pitch);
                auto& tile=found->second;
                for (int j=std::max(bottom,oy);j<std::min(top,oy+pitch);++j)
                    for (int i=first;i<last;++i) {
                        const float dx=(i+.5f)/ppm-a.x,dy=(j+.5f)/ppm-a.y;
                        const float along=dx*forward.x+dy*forward.y;
                        const float clamped=std::clamp(along,0.f,length);
                        const float crossTrack=dy*forward.x-dx*forward.y;
                        const float distance=std::hypot(along-clamped,crossTrack);
                        if (distance>=reach) continue;
                        const float alpha=ease(0,2*soft,reach-distance)*treadInk(phase+along,crossTrack/halfWidth)
                            *std::lerp(start,finish,clamped/length);
                        const auto value=static_cast<unsigned char>(std::lround(std::clamp(alpha,0.f,1.f)*255));
                        auto& texel=tile.pixels[(j-oy)*pitch+i-ox];
                        if (value>texel) {texel=value;tile.dirty.include(i-ox,j-oy);}
                    }
            }
    }
    void bind(const Program& scene) {
        if (tiles_.empty()) {
            scene.set("rubberLayout",Vec{float(std::max(columns_,rows_)*metres+1),1,0});
            return;
        }
        if (!image_.id) glGenTextures(1,&image_.id);
        image_.bind(6);
        scene.set("rubberLayout",Vec{metres,pitch,float(rows_)});
        const int count=int((tiles_.size()+stride_-1)/stride_);
        const bool replace=count>uploadedRows_;
        if (replace) {
            const int limit=slots_/stride_;
            uploadedRows_=std::min(limit,std::max(count,std::max(2,uploadedRows_*2)));
            glTexImage2D(GL_TEXTURE_2D,0,0x8229,std::max(stride_*pitch,2*columns_),
                         rows_+uploadedRows_*pitch,0,GL_RED,GL_UNSIGNED_BYTE,nullptr);
            setFilter(GL_TEXTURE_2D,false,false,false);
            lookupDirty_={0,0,2*columns_,rows_};
        }
        if (lookupDirty_.empty() && !dirty_) return;
        Unpack unpack;
        const auto upload=[](const PixelBounds& b,int x,int y,int stride,const unsigned char* pixels) {
            if (b.empty()) return;
            glPixelStorei(Unpack::rowLength,stride);
            glTexSubImage2D(GL_TEXTURE_2D,0,x+b.left,y+b.bottom,b.right-b.left,b.top-b.bottom,
                            GL_RED,GL_UNSIGNED_BYTE,pixels+b.bottom*stride+b.left);
        };
        upload(lookupDirty_,0,0,2*columns_,lookup_.data());
        lookupDirty_={};
        for (auto& [key,tile]:tiles_) {
            if (replace) tile.dirty={0,0,pitch,pitch};
            upload(tile.dirty,int(tile.slot%stride_)*pitch,rows_+int(tile.slot/stride_)*pitch,pitch,tile.pixels.data());
            tile.dirty={};
        }
        dirty_=false;
    }
    void changed() {dirty_=true;}
private:
    bool dirty_=false;
};

class MarbleMap {
    static constexpr int tile=32;
    Picture image_;
    int width_=0,height_=0,columns_=0;
    float scale_=1,rate_=1;
    std::vector<unsigned char> pixels_;
    std::vector<PixelBounds> dirty_;
    std::vector<int> active_;
    bool ready_=false;
public:
    void reset(const Terrain& ground,size_t count) {
        scale_=std::min(1.f,2048.f/std::max(ground.extentX,ground.extentY));
        width_=std::max(1,int(std::ceil(ground.extentX*scale_)));
        height_=std::max(1,int(std::ceil(ground.extentY*scale_)));
        columns_=(width_+tile-1)/tile;
        rate_=std::pow(float(std::max(size_t(1),count)),-.55f);
        pixels_.clear();dirty_.clear();active_.clear();ready_=false;
    }
    void change(float x,float y,float dose) {
        if (x<0 || y<0) return;
        const int col=int(x*scale_),row=int(y*scale_);
        if (col>=width_ || row>=height_) return;
        if (pixels_.empty()) {
            if (!dose) return;
            pixels_.resize(size_t(width_)*height_*3);
            dirty_.resize(size_t(columns_)*((height_+tile-1)/tile));
        }
        auto& value=pixels_[(size_t(row)*width_+col)*3+1];
        const auto level=static_cast<unsigned char>(dose ? value+std::lround((255-value)*std::min(1.f,rate_*dose))
                                                          : int(.55f*value));
        if (level==value) return;
        value=level;
        const int key=(row/tile)*columns_+col/tile;
        auto& bounds=dirty_[key];
        if (bounds.empty()) active_.push_back(key);
        bounds.include(col,row);
    }
    void bind(const Program& scene) {
        if (pixels_.empty()) return;
        if (!image_.id) glGenTextures(1,&image_.id);
        image_.bind(14);
        Uniform2f(scene.location("depositScale"),scale_/width_,scale_/height_);
        if (active_.empty()) return;
        Unpack unpack;
        glPixelStorei(Unpack::rowLength,width_);
        if (!ready_) {
            glTexImage2D(GL_TEXTURE_2D,0,GL_RGB8,width_,height_,0,GL_RGB,GL_UNSIGNED_BYTE,pixels_.data());
            setFilter(GL_TEXTURE_2D,false,false,false);
            ready_=true;
        } else for (int key:active_) {
            const auto& b=dirty_[key];
            glTexSubImage2D(GL_TEXTURE_2D,0,b.left,b.bottom,b.right-b.left,b.top-b.bottom,
                            GL_RGB,GL_UNSIGNED_BYTE,pixels_.data()+(size_t(b.bottom)*width_+b.left)*3);
        }
        for (int key:active_) dirty_[key]={};
        active_.clear();
    }
};

} // namespace df::graphics::track_effects
