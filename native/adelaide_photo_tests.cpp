#include "adelaide_photo.hpp"
#include "board.hpp"
#include "capture.hpp"
#include "gp_driver.hpp"
#include "live.hpp"
#include "png.hpp"
#include "save_files.hpp"
#include "track_probe.hpp"
#include "window.hpp"

#include <filesystem>
#include <format>
#include <iostream>

namespace {
using namespace df;
using namespace df::adelaide;
namespace fs=std::filesystem;

void check(bool value,std::string_view message)
{
    if (!value) throw std::runtime_error(std::string(message));
}

struct Survey {
    std::vector<Node> road;
    Terrain terrain;
    explicit Survey(Reader& input):road(input.array<Node>(input.count(100000))),terrain(input) {}
};

int wrap(int i) {return (i+3780)%3780;}

Car passing(const Survey& survey,int station,double speed=50,int number=7,double offset=0,bool reverse=false)
{
    const auto& n=survey.road[wrap(station)];
    const auto& a=survey.road[wrap(station-1)];
    const auto& b=survey.road[wrap(station+1)];
    const auto heading=std::atan2(double(b.y-a.y),double(b.x-a.x));
    Car car;
    car.x=n.x-offset*std::sin(heading);car.y=n.y+offset*std::cos(heading);
    car.z=survey.terrain.sample(float(car.x),float(car.y));
    car.heading=heading+(reverse?3.141592653589793:0);
    car.trackDistance=wrap(station);
    car.number=number;car.speed=speed;
    return car;
}

View liveView(Lens lens=Lens::cockpit)
{
    View view;
    view.phase=Phase::running;view.lens=lens;view.hud=false;view.automatic=true;
    return view;
}

void inspectPost(Renderer& renderer,const Survey& survey,double elapsed,const fs::path& path)
{
    auto view=liveView(Lens::inspection);
    view.zoom=.55f;view.orbit=1.48f;view.elevation=.31f;
    const std::vector<Car> field{passing(survey,650,0,7,-7.6)};
    renderer.draw({field,elapsed},view,desktop::width,desktop::height);
    desktop::capturePng(path,desktop::width,desktop::height);
}

#ifndef DF_PHOTO_BASELINE

void centred(const Exposure& shot,const Car& car)
{
    const auto& m=shot.camera.matrix.m;
    const auto z=car.z+.54;
    const auto clip=[&](int i) {return m[i][0]*car.x+m[i][1]*car.y+m[i][2]*z+m[i][3];};
    const auto depth=clip(3);
    check(depth>1 && std::abs(clip(0)/depth)<.115 && std::abs(clip(1)/depth)<.115,
          "The optical axis missed the passing car.");
}

void tracking(const Survey& survey)
{
    Press press;
    auto view=liveView();
    const std::vector<Car> empty(1,passing(survey,111,0));
    press.advance({empty,2},view,survey.terrain,survey.road);
    check(press.poses().size()==32,"Expected two photographers at all sixteen posts.");
    const auto initial=press.poses()[6];
    press.advance({empty,4},view,survey.terrain,survey.road);
    const auto later=press.poses()[6];
    check(initial.legs.axis(3).z==later.legs.axis(3).z && initial.legs.m[0][0]==later.legs.m[0][0],
          "A resting photographer moved their feet.");
    check(initial.head.m[0][0]!=later.head.m[0][0] && !later.flash,"Waiting photographers lost their idle motion.");
    for (const auto post:photoPosts) {
        for (const double speed:{50.,80.}) {
            press.clear();
            std::vector<Car> cars(1);
            std::vector<PhotoCaption> found;
            for (int d=-52;d<=18;++d) {
                cars[0]=passing(survey,post.station+d,speed);
                const auto elapsed=4+d/speed;
                const auto shots=press.advance({cars,elapsed},view,survey.terrain,survey.road);
                for (const auto& shot:shots) if (shot.caption.station==post.station) {
                    centred(shot,cars[0]);
                    found.push_back(shot.caption);
                    const auto site=std::ranges::find_if(photoPosts,[&](const auto& p) {return p.station==post.station;});
                    const auto lens=std::size_t(site-photoPosts.begin())*2+!shot.caption.longLens;
                    check(press.poses()[lens].flash,"A shutter did not fire its own hot-shoe flash.");
                }
                check(press.advance({cars,elapsed},view,survey.terrain,survey.road).empty(),
                      "A repeat frame fired another shutter.");
            }
            const auto location=std::format(" at {} m and {:.0f} m/s",post.station,speed);
            if (speed==50) check(found.size()==2 && found.front().longLens && !found.back().longLens,
                                 "Expected a paired approach and passing exposure"+location);
            else check(std::ranges::count_if(found,[](const auto& p) {return !p.longLens;})==1,
                       "The short zoom missed a fast approach"+location);
        }
    }
    press.clear();
    std::vector<Car> cars{passing(survey,629,0)};
    for (const double t:{0.,.04,1.,1.6})
        check(press.advance({cars,t},view,survey.terrain,survey.road).empty(),"A stopped car fired a shutter.");
    cars[0]=passing(survey,653);
    check(press.advance({cars,10},view,survey.terrain,survey.road).empty(),"A replay seek fired a shutter.");
    cars[0]=passing(survey,657);
    check(press.advance({cars,10.08},view,survey.terrain,survey.road).size()==1,"A live pass after a seek was lost.");
    cars[0]=passing(survey,659);
    view.phase=Phase::paused;
    check(press.advance({cars,10.12},view,survey.terrain,survey.road).empty(),"A paused race fired a shutter.");
}

void coverage(const Survey& survey,const Course& original,const Course& reversed)
{
    auto view=liveView();
    RaceSettings settings;
    settings.track=reversed.physics;
    Race reverse(reversed.nodes,2,3,{},settings);
    Press press;
    std::vector<Car> field(2);
    std::vector<PhotoCaption> pictures;
    for (int d=-48;d<=18;d+=2) {
        field[0]=passing(survey,650-d,50,7,.2,true);
        field[1]=passing(survey,664-d,47,8,1.1,true);
        if (d%4==0) std::swap(field[0],field[1]);
        const double now=4+d/50.;
        for (const auto& shot:press.advance({field,now,&reverse},view,survey.terrain,survey.road))
            if (shot.caption.station==650) pictures.push_back(shot.caption);
    }
    check(pictures.size()==2 && pictures[0].longLens && !pictures[1].longLens,
          "Reversing the circuit and reordering the field broke the paired shutter sequence.");

    press.clear();pictures.clear();
    for (int d=-48;d<=15;++d) {
        field[0]=passing(survey,650+d,50,7,-1.9);
        field[1]=passing(survey,649+d,50,8,1.9);
        const double now=15+d/50.;
        for (const auto& shot:press.advance({field,now},view,survey.terrain,survey.road)) if (shot.caption.station==650) {
            check(shot.caption.subject==PhotoSubject::battle && shot.caption.number+shot.caption.rival==15,
                  "A close battle lost its two-car subject.");
            for (const auto& car:field)
                check(shot.camera.sphere({float(car.x),float(car.y),float(car.z+.54)},.25f),
                      "The battle photograph clipped a car's position.");
            pictures.push_back(shot.caption);
        }
    }
    check(!pictures.empty(),"No photographer noticed the close battle.");

    settings.track=original.physics;
    auto live=std::make_shared<LiveSettings>();live->damage=false;live->officials=false;
    settings.live=std::move(live);
    Race incident(original.nodes,1,3,{},settings);
    incident.cars[0]=passing(survey,638,0);
    press.clear();pictures.clear();
    for (int i=0;i<100;++i) {
        const auto time=19.5+i*.04;
        if (i==13) incident.live()->majorImpacts.push_back({0,time,Strike{33,0,HitEnd::front,0,0,true}});
        for (const auto& shot:press.advance({incident.cars,time,&incident},view,survey.terrain,survey.road)) {
            check(shot.caption.subject==PhotoSubject::crash && !shot.caption.number,"Crash photo has a passing-car caption.");
            pictures.push_back(shot.caption);
        }
    }
    check(pictures.size()>=2,"The stationary crash did not trigger the independent cameras.");
    std::cout<<"PASS reverse approach and stable subjects, two-car composition and stationary incident coverage\n";
}

std::vector<unsigned char> readTexture(unsigned id)
{
    std::vector<unsigned char> pixels(std::size_t(photoWidth)*photoHeight*4);
    glBindTexture(GL_TEXTURE_2D,id);
    glGetTexImage(GL_TEXTURE_2D,0,GL_RGBA,GL_UNSIGNED_BYTE,pixels.data());
    gl::check("Regression readback");
    return pixels;
}

void checkPrint(const fs::path& file,const std::vector<unsigned char>& pixels)
{
    const auto image=loadPng(file);
    check(image.columns==photoWidth && image.rows==photoHeight,"Export dimensions differ from the press negative.");
    const auto stride=std::size_t(photoWidth)*4;
    std::size_t y=0;
    for (int i=photoHeight-1;i>=0;--i,++y)
        check(std::equal(pixels.begin()+i*stride,pixels.begin()+(i+1)*stride,image.rgba.begin()+y*stride),
              "The exported PNG changed the exposure's pixels.");
    std::array<bool,256> green{};
    for (std::size_t i=1;i<pixels.size();i+=4) green[pixels[i]]=true;
    check(std::ranges::count(green,true)>80,"The press exposure contains no usable race scene.");
}

void rollLimit(const Camera& camera)
{
    Press press;
    for (int i=0;i<40;++i) {
        Exposure shot{{650,7,0,float(i),false,PhotoSubject::car},camera,0};
        press.develop(shot,[&](const Camera&,std::size_t,unsigned output) {
            gl::BindFramebuffer(gl::framebuffer,output);
            glClearColor(float(i)/40,.3f,.7f,1);
            glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
        });
    }
    check(press.size()==36 && press.photo(0).caption.elapsed==4 && press.photo(35).caption.elapsed==39,
          "The press roll retained the wrong exposures.");
    for (std::size_t i=0;i<press.size();++i) for (std::size_t j=i+1;j<press.size();++j)
        check(press.photo(i).texture!=press.photo(j).texture,"Two negatives share a mutable image.");
}

void suite(Renderer& renderer,const Survey& survey,const fs::path& out)
{
    auto& press=renderer.press();
    press.clear();
    auto view=liveView();
    std::vector<Car> cars(1);
    double flash=-1,elapsed=0;
    for (int d=-46;d<=15;d+=2) {
        cars[0]=passing(survey,650+d);
        elapsed=5+d/50.;
        const auto old=press.size();
        renderer.draw({cars,elapsed},view,desktop::width,desktop::height);
        if (old==press.size() || flash>=0) continue;
        flash=elapsed;
        inspectPost(renderer,survey,flash,out/"after-flash.png");
    }
    check(press.size()==2 && press.photo(0).caption.longLens && !press.photo(1).caption.longLens,
          "Expected two real shutter-time renders from the cockpit and its mirrors.");
    check(flash>=0 && !press.poses()[6].flash,"A flash remained after the exposure.");
    const auto first=readTexture(press.photo(0).texture);
    const auto second=readTexture(press.photo(1).texture);
    check(first!=second,"The telephoto and short zoom used the same picture.");
    inspectPost(renderer,survey,elapsed,out/"after-actors.png");
    renderer.draw({cars,elapsed},view,desktop::width,desktop::height);
    desktop::capturePng(out/"before-gallery.png",desktop::width,desktop::height);

    ui::Board board;
    Gallery gallery;
    gallery.open(press);
    check(gallery.active() && gallery.index()==1,"Gallery did not open on the latest exposure.");
    gallery.draw(press,board,survey.road,desktop::width,desktop::height);
    desktop::capturePng(out/"after-zoom.png",desktop::width,desktop::height);
    gallery.key(press,VK_RIGHT);
    check(gallery.index()==0,"Gallery did not wrap to the oldest exposure.");
    gallery.draw(press,board,survey.road,desktop::width,desktop::height);
    desktop::capturePng(out/"after-telephoto.png",desktop::width,desktop::height);
    const auto exported=press.save(0),copy=press.save(0);
    check(exported.parent_path()==storage::homeDirectory()/"Photos" && copy!=exported,
          "The export did not respect redirected storage and unique filenames.");
    check(copy.stem().string()==exported.stem().string()+"-2","Duplicate save did not get the next free suffix.");
    checkPrint(exported,first);checkPrint(copy,first);
    gallery.draw(press,board,survey.road,desktop::width,desktop::height);
    gallery.click(press,board,desktop::width,desktop::height,256,739);
    check(gallery.index()==1,"The gallery next button did not advance the frame.");
    gallery.key(press,'S');
    const auto zoom=storage::homeDirectory()/"Photos"/(photoStem(press.photo(1).caption)+".png");
    checkPrint(zoom,second);
    gallery.key(press,VK_ESCAPE);
    check(!gallery.active(),"Escape did not close the gallery.");
    cars[0]=passing(survey,667);
    renderer.draw({cars,5.36},view,desktop::width,desktop::height);
    check(readTexture(press.photo(0).texture)==first,"A later live camera changed an existing film exposure.");

    for (int size:{2,6,26}) {
        press.clear();
        cars.resize(size);
        for (int i=1;i<size;++i) cars[std::size_t(i)]=passing(survey,88+i,0,7+i);
        for (int d=-40;d<=18;d+=3) {
            cars[0]=passing(survey,650+d);
            renderer.draw({cars,8+d/50.},view,desktop::width,desktop::height);
        }
        check(press.size()==2,"A field size changed the two-lens shutter sequence.");
        check(press.photo(0).caption.number==7 && press.photo(1).caption.number==7,"The wrong car was photographed.");
    }
    Camera unusedCamera{};
    rollLimit(unusedCamera);
    const auto stem=photoStem({206,7,31,4.1,true,PhotoSubject::battle});
    check(stem=="Adelaide-Close-Battle-07-31-0004100-0206m","The battle filename lost either car number.");
    check(photoStem({206,0,0,4.1,false,PhotoSubject::oil})=="Adelaide-Incident-Oil-Spill-0004100-0206m",
          "The incident filename lost its subject.");
    std::cout<<"PASS real two-lens race photos in 1, 2, 6 and 26-car views, immutable film, modal browsing and exact PNG exports\n";
}

void actualRace(Renderer& renderer,const fs::path& root,const Course& course)
{
    auto model=drivers::loadModel(root/"Adelaide.dfai",root/"data");
    RaceSettings settings;settings.track=course.physics;
    Race race(course.nodes,26,3,model,settings);
    auto view=liveView();
    auto& press=renderer.press();press.clear();
    bool sawPass=false;
    for (int tick=0;tick<120*20;++tick) {
        race.step({},true);
        if (tick%8!=0) continue;
        const auto at=race.ticks();
        renderer.draw({race.cars,race.elapsed,&race},view,desktop::width,desktop::height);
        check(race.ticks()==at,"An exposure changed the live race clock.");
        for (std::size_t i=0;i<press.size();++i) sawPass|=press.photo(i).caption.subject==PhotoSubject::car;
        if (sawPass && press.size()>=2) break;
    }
    check(sawPass && press.size()>=2,"The live 26-car race yielded no press photographs.");
    ui::Board board;
    Gallery gallery;
    const auto tick=race.ticks();
    const auto roll=press.size();
    gallery.open(press);
    for (int i=0;i<3;++i) {
        gallery.draw(press,board,renderer.route(),desktop::width,desktop::height);
        gallery.key(press,VK_LEFT);
    }
    check(race.ticks()==tick && press.size()==roll,"Browsing the film changed the race or its roll.");
    std::cout<<"PASS live 26-car DF-89 grid, "<<roll<<" frames at tick "<<tick<<", gallery held race time\n";
}

#endif
} // namespace

int wmain(int argc,wchar_t** argv) try {
    check(argc==3,"Usage: adelaide-photo-tests ASSETS OUTPUT");
    const auto root=fs::absolute(argv[1]);
    const auto out=fs::weakly_canonical(fs::absolute(argv[2]));
    check(out.is_absolute() && out.has_relative_path(),"Use an isolated directory for press review output.");
    fs::create_directories(out);
    const auto pack=root/"Adelaide.dfpack";
    Reader reader(pack);
    const Survey survey(reader);
#ifndef DF_PHOTO_BASELINE
    const auto history=out/(L"profile-"+std::to_wstring(GetCurrentProcessId())+L"-"+std::to_wstring(GetTickCount64()));
    check(history.is_absolute() && history.parent_path()==out && !fs::exists(history),"Unsafe press test profile.");
    check(SetEnvironmentVariableW(L"DOWNFORCE_HOME",history.c_str())!=0,"Could not redirect press test saves.");
    check(storage::homeDirectory()==history,"Press test may not use a player profile.");
    tracking(survey);
    const auto definition=root/"circuits"/"Adelaide_1995.json";
    const auto original=Course::load(definition,true);
    auto reverse=Circuit::load(definition,true);
    const auto& start=survey.road[350];
    reverse.setStart(start.x,start.y,true);
    coverage(survey,original,Course::from(std::move(reverse)));
#endif
    desktop::Window window(GetModuleHandleW(nullptr),true);
    Renderer renderer(pack);
    renderer.graphicsSettings(1,0);
#ifdef DF_PHOTO_BASELINE
    inspectPost(renderer,survey,4.56,out/"before-flash.png");
    inspectPost(renderer,survey,5.28,out/"before-actors.png");
#else
    suite(renderer,survey,out);
    actualRace(renderer,root,original);
#endif
    return 0;
} catch (const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
