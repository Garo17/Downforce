#pragma once
#include "world.hpp"

namespace df::graphics {
struct WeatherEffects {
    WeatherEffects()=default;
    WeatherEffects(const WeatherEffects&)=delete;
    WeatherEffects& operator=(const WeatherEffects&)=delete;
    ~WeatherEffects();
    Camera reflection(const Program& scene,const Camera& cam,Frame frame,int focus);
    void surface(const Program& scene,const Camera& cam,const View& view,int w,int h,GLuint destination);
    void draw(const Camera& cam,Frame frame,const Fleet& fleet,const View& view,float rain,
              float seconds,int width,int height,GLuint vao);
private:
    void prepare();
    GLuint target=0;
    Picture colour,depth;
    Program spray,visor;
};
} // namespace df::graphics
