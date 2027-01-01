#pragma once

#include "scene.hpp"

#include <functional>
#include <span>

namespace df::graphics { struct Program; }
namespace df::ui { class Board; }

namespace df::adelaide {

inline constexpr int photoWidth=1152, photoHeight=768;
inline constexpr std::size_t photoLimit=36;
inline constexpr double photoFlashTime=.055;

struct PhotoPost { int station,side; };
inline constexpr std::array<PhotoPost,16> photoPosts{{
    {206,1},{230,-1},{346,1},{650,-1},{806,1},{950,-1},{1214,-1},{1446,-1},
    {1778,-1},{1854,1},{2690,-1},{2710,-1},{2950,1},{3130,-1},{3462,-1},{3758,-1}
}};
inline constexpr std::array<PhotoPost,16> japanPosts{{
    {198,-1},{562,1},{704,1},{943,-1},{1195,1},{1490,-1},{1861,1},{2136,1},
    {2276,1},{2615,1},{2740,-1},{3656,-1},{3814,-1},{4905,-1},{5253,1},{5470,-1}
}};
// Positive distances from the road axis, behind the local barrier. These
// positions are shared by the camera operators and their raised platforms.
inline constexpr std::array<float,16> japanPostsOffset{
    17,14,15,15,15,17,26,14,13,13,13,17,15,17,13,19
};

enum class PhotoSubject { car, battle, overtake, crash, fire, rescue, oil, debris };

struct PhotoCaption {
    int station=0, number=0, rival=0;
    double elapsed=0;
    bool longLens=false;
    PhotoSubject subject=PhotoSubject::car;
    bool japan=false;
};

struct Exposure {
    PhotoCaption caption;
    Camera camera;
    std::size_t focus=0;
};

struct Photograph {
    PhotoCaption caption;
    unsigned texture=0;
};

struct PhotographerPose {
    Matrix legs,torso,head,lens;
    std::array<Matrix,2> forearms;
    int number=0;
    bool flash=false;
};

// Trackside actors are posed once on the session clock. A shutter renders one
// normal scene pass from the lens to the film target, without a pixel transfer.
class Press {
public:
    Press();
    ~Press();
    Press(const Press&)=delete;
    Press& operator=(const Press&)=delete;

    std::span<const Exposure> advance(Frame frame,const View& view,const Terrain& ground,
                                     std::span<const Node> route);
    std::span<const PhotographerPose> poses() const;
    void develop(const Exposure& exposure,
                 const std::function<void(const Camera&,std::size_t,unsigned)>& render);
    void draw(const graphics::Program& shader,const Camera* camera,Vec origin,float span,
              bool flash=true);
    void clear();

    std::size_t size() const;
    const Photograph& photo(std::size_t index) const;
    std::filesystem::path save(std::size_t index) const;

private:
    struct Data;
    std::unique_ptr<Data> data;
};

std::string photoStem(const PhotoCaption& caption);
std::string_view photoSubjectName(PhotoSubject subject);

class Gallery {
public:
    bool active() const {return opened;}
    std::size_t index() const {return selected;}
    void open(const Press& press);
    void close();
    void key(Press& press,unsigned key);
    void click(Press& press,const ui::Board& board,int width,int height,int x,int y);
    void draw(const Press& press,ui::Board& board,std::span<const Node> route,int width,int height) const;

private:
    bool opened=false,failed=false;
    std::size_t selected=0;
    std::string status;
};

} // namespace df::adelaide
