#pragma once

#include "adelaide_photo.hpp"
#include "world.hpp"

#include <deque>

namespace df::adelaide::photo_detail {

inline constexpr float eyeHeight=1.58f, reach=.21f, deckHeight=.70f, aimHeight=.54f;
inline constexpr Vec neck{0,.11f,1.51f};
inline constexpr std::array<Vec,2> elbows{{{-.325f,.32f,1.335f},{.19f,.30f,1.212f}}};
inline constexpr std::array<Vec,2> grips{{{-.10f,.065f,-.018f},{.014f,.22f,-.069f}}};
inline constexpr std::size_t people=photoPosts.size()*2, variants=8;

struct Angle { double yaw=0,pitch=0; };
struct Pan {
    Angle start,end;
    double began,hold,length;
};

struct Photographer {
    Matrix base;
    Vec front;
    Angle standby,aim;
    std::optional<Pan> pan;
    int number=0, assignment=0, rival=0;
    PhotoSubject assignmentType=PhotoSubject::car;
    double assigned=-1, release=0;
    double lastShot=-1e9;
    bool fired=false, locked=false, assignmentFired=false;
};

struct CrashPosition {
    std::size_t driver;
    double started;
    Vec point;
};

struct Kit {
    graphics::Geometry legs,shirt,head,forearm;
};

struct Cast {
    std::array<Kit,variants> figures;
    std::array<graphics::Geometry,2> lenses,flashes;
    Cast();
};

class Film {
public:
    ~Film();
    void expose(const Exposure& exposure,const std::function<void(const Camera&,std::size_t,unsigned)>& render);
    std::filesystem::path save(const Photograph& frame,const std::filesystem::path& folder) const;
    const Photograph& photo(std::size_t index) const {return frames.at(index);}
    std::size_t size() const {return frames.size();}
    void clear() {frames.clear();}
private:
    std::deque<Photograph> frames;
    std::array<GLuint,photoLimit+1> textures{};
    std::size_t slot=0;
    GLuint drawTarget=0,resolveTarget=0,colour=0,depth=0;
    void prepare();
};

} // namespace df::adelaide::photo_detail

namespace df::adelaide {

struct Press::Data {
    std::array<photo_detail::Photographer,photo_detail::people> photographers;
    std::array<PhotographerPose,photo_detail::people> poses;
    std::vector<Exposure> exposures;
    std::unique_ptr<photo_detail::Cast> cast;
    photo_detail::Film film;
    const Race* race=nullptr;
    const Circuit* course=nullptr;
    const Node* survey=nullptr;
    double elapsed=-1,idleTime=-1;
    bool installed=false, active=false, reverse=false;
    std::array<double,photo_detail::people> contestShots{};
    std::array<std::pair<int,int>,photo_detail::people> contestPairs{};
    std::vector<photo_detail::CrashPosition> crashPositions;
};

} // namespace df::adelaide
