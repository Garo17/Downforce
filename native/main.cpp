#include "window.hpp"
#include "launch_options.hpp"
#include "capture.hpp"
#include "adelaide_game.hpp"
#include "adelaide_photo.hpp"
#include "corner_plan.hpp"
#include "demo.hpp"
#include "ui_review.hpp"
#include "audio.hpp"
#include "audio_scene.hpp"
#include "radio.hpp"
#include "race_profile.hpp"
#include "render.hpp"
#include "memory.hpp"
#include "grid_networks.hpp"
#include "live.hpp"
#include "pilot.hpp"
#include "creator_ui.hpp"
#include "display.hpp"
#include "inspection.hpp"
#include "scene.hpp"
#include <shellapi.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <fstream>
#include <numbers>
#include <random>
#include <string>
#include <vector>

namespace df {
namespace {
namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;
using namespace desktop;
// Used only by --smoke-test. Interactive frames stay on the GPU.
void capture(const fs::path& path)
{
    std::vector<unsigned char> pixels(width*height*3);
    glReadBuffer(GL_BACK);
    glReadPixels(0,0,width,height,GL_RGB,GL_UNSIGNED_BYTE,pixels.data());
    gl::check("Back buffer capture");
    auto [lo,hi]=std::minmax_element(pixels.begin(),pixels.end());
    if (*hi-*lo<80) throw std::runtime_error("Unexpectedly blank game frame.");
    std::ofstream out;
    out.exceptions(std::ios::badbit|std::ios::failbit);
    out.open(path,std::ios::binary);
    out<<"P6\n"<<width<<" "<<height<<"\n255\n";
    for (int row=height-1;row>=0;--row)
        out.write(reinterpret_cast<char*>(pixels.data()+row*width*3),width*3);
}

void smoke(Window& window, Renderer& renderer, const fs::path& dir, const DriverModel& model)
{
    Game game(renderer.route(),model);
    auto& v=game.view;
    auto draw=[&](const wchar_t* filename=nullptr) {
        renderer.draw(game.frame(),v,width,height);
        if (filename) capture(dir/filename);
        window.flip();
    };
    draw(L"menu.ppm");
    v.hud=false;
    draw(L"grid.ppm");
    v.lens=Lens::cockpit;
    draw(L"onboard.ppm");
    for (int i=1;i<26;++i) {
        v.focus=i;
        draw();
    }
    v.focus=0;
    v.lens=Lens::chase;
    v.hud=true;
    game.press(VK_RETURN);
    for (int i=0;i<361;++i) game.update(tickSeconds);
    if (!v.automatic || v.phase!=Phase::running) throw std::runtime_error("Grid did not start.");
    if (game.race.decisions()!=26) throw std::runtime_error("Incomplete neural grid.");
    std::ofstream report(dir/"result.txt");
    report<<"Neural drivers="<<game.race.decisions()<<" decision_hz=30\n";
    report<<glGetString(GL_RENDERER)<<"\nOpenGL "<<glGetString(GL_VERSION)<<"\n";
    GLint samples=0;
    glGetIntegerv(0x80A9,&samples);
    report<<width<<"x"<<height<<" samples="<<samples<<" cars="<<game.race.cars.size()<<"\n";
    for (int lens=0;lens<3;++lens) {
        game.press('1'+lens);
        for (int i=0;i<10;++i) { game.update(1./60); draw(); }
        glFinish();
        const auto start=Clock::now();
        constexpr int frames=240;
        for (int i=0;i<frames;++i) {
            game.update(1./60);
            draw();
        }
        glFinish();
        auto seconds=std::chrono::duration<double>(Clock::now()-start).count();
        report<<"lens="<<lens<<" frames="<<frames<<" seconds="<<seconds<<" fps="<<frames/seconds<<"\n";
        draw(lens==0 ? L"race.ppm":lens==1 ? L"cockpit.ppm":L"aerial.ppm");
    }
    if (game.race.cars.front().speed<5) throw std::runtime_error("Autopilot did not launch.");
    // Inspect a lap beyond pit straight with all render paths active.
    for (int i=0; i<12; ++i) {
        for (int n=0; n<1200; ++n) game.update(tickSeconds);
        v.lens=Lens(i%3);
        draw();
        if (i==3) capture(dir/L"street.ppm");
    }
    v.lens=Lens::chase;
    game.press('F');
    if (v.focus!=1) throw std::runtime_error("Driver selection failed.");
    game.press(VK_SPACE);
    double t=game.race.elapsed;
    game.update(.1);
    if (v.phase!=Phase::paused || game.race.elapsed!=t) throw std::runtime_error("Pause failed.");
    game.press(VK_RETURN); game.press(VK_TAB); game.press(VK_SPACE);
    game.held['W']=true;
    for (int i=0;i<600;++i) game.update(tickSeconds);
    if (v.automatic || game.race.cars.size()!=1 || game.race.cars[0].speed<10)
        throw std::runtime_error("Manual time trial did not start.");
    game.press('R');
    if (game.race.cars[0].speed!=0) throw std::runtime_error("Recovery failed.");
    v.lens=Lens::rear;
    draw(L"rear.ppm");
    report<<"PASS\n";
}

void benchmark(Window& window, Renderer& renderer, const fs::path& dir, const DriverModel& model)
{
    Game game(renderer.route(),model);
    game.view.lens=Lens::cockpit;
    game.view.automatic=true;
    game.view.phase=Phase::running;
    auto draw=[&] {
        renderer.draw(game.frame(),game.view,width,height);
        window.flip();
    };
    for (int i=0; i<30; ++i) draw();
    glFinish();
    auto start=Clock::now();
    int frames=0;
    while (game.race.cars.front().lap==1 && frames<60*240) {
        game.update(1./60);
        draw();
        ++frames;
    }
    glFinish();
    double seconds=std::chrono::duration<double>(Clock::now()-start).count();
    if (game.race.cars.front().lap!=2) throw std::runtime_error("Benchmark lap did not finish.");
    std::ofstream report(dir/"benchmark.txt");
    report<<glGetString(GL_RENDERER)<<"\nOpenGL "<<glGetString(GL_VERSION)<<"\n";
    report<<"Adelaide DF-89, 26 cars, cockpit with mirrors, HUD, no audio, uncapped\n";
    GLint samples=0;
    glGetIntegerv(0x80A9,&samples);
    report<<width<<"x"<<height<<" samples="<<samples<<" simulation_hz=120 ticks_per_frame=2\n";
    report<<"neural_decisions="<<game.race.decisions()<<" decision_hz=30\n";
    report<<"lap_s="<<game.race.cars.front().last<<" frames="<<frames<<" wall_s="<<seconds
          <<" fps="<<frames/seconds<<"\n";
}

class DemoView {
    Window& window;
    POINT saved{};
    bool windowed=false,looking=false;
public:
    explicit DemoView(Window& game):window(game) {}
    ~DemoView() {releaseMouse();}
    void releaseMouse() {
        if (!looking) return;
        if (GetForegroundWindow()==window.handle) SetCursorPos(saved.x,saved.y);
        ShowCursor(TRUE);
        looking=false;
    }
    void update(ui::Front& front,RECT& bounds) {
        if (front.b.software() || !front.spectating() || !front.error.empty() || front.confirmAction) {
            releaseMouse();
            if (windowed) {
                window.toggle();
                GetClientRect(window.handle,&bounds);
                windowed=false;
            }
            return;
        }
        if (!window.isFullscreen()) {
            windowed=true;
            window.toggle();
            GetClientRect(window.handle,&bounds);
        }
        POINT centre{bounds.right/2,bounds.bottom/2},cursor{};
        if (GetForegroundWindow()!=window.handle || !ClientToScreen(window.handle,&centre) || !GetCursorPos(&cursor)) return;
        if (!looking) {
            saved=cursor;
            ShowCursor(FALSE);
            looking=true;
        } else if (cursor.x==centre.x && cursor.y==centre.y) return;
        else ui::lookFreeCamera(front,cursor.x-centre.x,cursor.y-centre.y);
        SetCursorPos(centre.x,centre.y);
    }
};

void play(Window& window,std::unique_ptr<Renderer>& renderer,const fs::path& root,bool trial,bool watch,bool sprint,bool muted,
          const DriverModel& model,const std::optional<pilot::Policy>& policy,fs::path track,
          const std::string& direct,std::optional<unsigned> variation,const fs::path& check)
{
    using ui::Return;
    const bool verifying=!check.empty();
    std::optional<Audio> audio;
    auto home=verifying?check/"launch-profile":storage::homeDirectory();
    if (!verifying && home==root/storage::portableFolder)
        SetWindowTextW(window.handle,L"DOWNFORCE   /   Grand Prix One   /   Portable saves");
    ui::Front front(root,policy?policy->profile(home):home,policy?policy->apply(model):model,muted || verifying,verifying,window.software());
    if (!verifying) front.attach(audio.emplace());
    front.state<Renderer*>("renderer")=renderer.get();
    ui::applyDisplay(front);
    if (direct.starts_with("suzuka-"))
        track=root/"circuits"/"Suzuka_1989.json";
    else if (direct=="v10" || direct=="attack" || direct=="pair" || direct=="watch")
        track=root/"circuits"/"Adelaide_1995.json";
    if (!track.empty()) {
        if (!fs::is_regular_file(track) && !track.has_parent_path()) {
            const auto found=std::ranges::find_if(front.circuits,[&](const fs::path& candidate){
                return candidate.filename()==track || candidate.stem()==track;
            });
            if (found!=front.circuits.end()) track=*found;
        }
        auto path=fs::weakly_canonical(track);
        if (!fs::is_regular_file(path)) throw std::runtime_error("Circuit not found: "+track.string());
        if (!trial && !watch && !sprint && direct.empty()) ui::creatorImport(front,path);
        else {
            auto it=std::ranges::find_if(front.circuits,[&](const auto& p){return fs::equivalent(path,p);});
            size_t index=size_t(it-front.circuits.begin());
            if (it==front.circuits.end()) front.circuits.push_back(path);
            front.loadTrack(index);
        }
    }
    if (policy) front.notify("Local GP1 driver   /   "+policy->fingerprint.substr(0,12)+"   /   Separate career files");
    std::vector<Node> road;
    if (renderer) road=renderer->route();
    else {
        try {
            Reader pack(root/"Adelaide.dfpack");
            road=pack.array<Node>(pack.count(100000));
            Reader::require(road.size()>=3);
        } catch (const std::exception&) {
            road=Course::from(Circuit::load(root/"circuits"/"Adelaide_1995.json")).nodes;
        }
    }
    if (!window.fallbackReason.empty()) front.notify("3D graphics unavailable. Using the software view.");
    auto game=std::make_unique<Game>(road,model);
    game->software=window.software();
    DemoView demo(window);
    adelaide::Gallery photos;
    auto fallback=[&](const gl::Error& reason) {
        if (window.software()) throw reason;
        demo.releaseMouse();
        photos.close();
        ui::switchToSoftware(front,window,reason.what());
        if (!verifying) DragAcceptFiles(window.handle,TRUE);
        renderer.reset();
        game->software=true;
        game->setFeed(Feed::race);
        game->notify("3D graphics interrupted. Continuing in the software view.");
    };
    bool onGrid=false;
    if (!track.empty() && front.circuit.route.empty() && (direct=="wet" || direct=="dry" || trial || watch || sprint))
        ui::creatorImport(front,track);
    else if (direct.starts_with("suzuka-")) {
        if (!front.circuit.originalSuzuka()) throw std::runtime_error("The Suzuka 1989 layout or start line is missing.");
        front.issue(direct.substr(7));
    }
    else if (!direct.empty()) front.issue(direct);
    else if (!track.empty() && (trial || watch || sprint)) front.issue(trial?"drive":"dry");
    else if (trial || watch || sprint) {
        onGrid=true;
        if (trial) game->grid(true);
        if (watch) game->press(VK_RETURN);
    }
    game->view.muted=front.muted;
    if (!verifying) {
        DragAcceptFiles(window.handle,TRUE);
        ShowWindow(window.handle,SW_SHOW);
    }
    auto last=Clock::now(),counter=last;
    int frames=0;
    bool active=true;
    for (;;) {
        RECT bounds{};
        GetClientRect(window.handle,&bounds);
        MSG msg;
        while (PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)) {
            if (msg.message==WM_QUIT) {
                try {front.close();return;}
                catch (const std::exception& e) {
                    front.error=e.what();front.blur();onGrid=false;
                    continue;
                }
            }
            if (photos.active() && (msg.message==WM_KEYDOWN || msg.message==WM_CHAR ||
                (msg.message>=WM_MOUSEFIRST && msg.message<=WM_MOUSELAST))) {
                if (msg.message==WM_KEYDOWN && !(msg.lParam&(1<<30)))
                    photos.key(renderer->press(),unsigned(msg.wParam));
                if (msg.message==WM_LBUTTONDOWN)
                    photos.click(renderer->press(),front.b,bounds.right,bounds.bottom,
                                 short(LOWORD(msg.lParam)),short(HIWORD(msg.lParam)));
                if (msg.message==WM_MOUSEMOVE)
                    front.b.cursor=ui::Board::virtualPoint(bounds.right,bounds.bottom,
                                                         short(LOWORD(msg.lParam)),short(HIWORD(msg.lParam)));
                if (!photos.active()) {front.b.cursor={-1,-1};last=Clock::now();}
                continue;
            }
            if (renderer && msg.message==WM_KEYDOWN && msg.wParam==VK_F8 && !(msg.lParam&(1<<30)) && !front.spectating() &&
                (onGrid || ((front.circuit.adelaide || front.circuit.originalSuzuka()) && !front.busy() && front.error.empty() &&
                 !front.confirmAction && (front.page=="drive-live" || (front.page=="live" && front.held[VK_SHIFT]))))) {
                front.silence();
                front.held.fill(false);
                game->held.fill(false);
                front.b.cursor={-1,-1};
                photos.open(renderer->press());
                continue;
            }
            if (msg.message==WM_DROPFILES) {
                const auto drop=reinterpret_cast<HDROP>(msg.wParam);
                if (!onGrid && !front.busy() && !front.confirmAction && front.error.empty() &&
                    (front.page=="garage" || front.page=="guide" || front.page=="creator-import" ||
                     front.page=="creator-edit" || front.page=="creator-file" || front.page=="creator-pack")) {
                    try {
                        if (DragQueryFileW(drop,0xffffffff,nullptr,0)!=1)
                            throw std::runtime_error("Drop one circuit or pack file at a time.");
                        auto length=DragQueryFileW(drop,0,nullptr,0);
                        std::wstring filename(length+1,L'\0');
                        if (!length || DragQueryFileW(drop,0,filename.data(),length+1)!=length)
                            throw std::runtime_error("Could not read the dropped filename.");
                        filename.resize(length);
                        ui::creatorImport(front,filename);
                    } catch (const std::exception& e) {front.error=e.what();}
                }
                DragFinish(drop);
                continue;
            }
            if (msg.message==WM_KEYDOWN && msg.wParam<256) {
                auto key=unsigned(msg.wParam);
                bool repeat=bool(msg.lParam&(1<<30));
                const bool telemetry=front.page=="live" || front.page=="wall" || front.page=="wall-hardware" ||
                                     front.page=="weekend" || front.page=="run-setup";
                const bool fullscreenChord=(GetKeyState(VK_SHIFT)&0x8000) || (GetKeyState(VK_CONTROL)&0x8000);
                if (key==VK_F11 && !front.spectating() && (onGrid || !telemetry || fullscreenChord)) {
                    if (!repeat) window.toggle();
                }
                else if (onGrid) {
                    if (key==VK_ESCAPE && !repeat && !game->spectator()) {
                        if (trial || watch || sprint) {front.close();return;}
                        if (game->view.muted!=front.muted) front.toggleMute();
                        front.silence();onGrid=false;front.go("garage");front.blur();
                    } else {
                        if (!game->held[key] && !repeat) game->press(key);
                        game->held[key]=true;
                        if (game->garage) {
                            if (game->view.muted!=front.muted) front.toggleMute();
                            front.silence();onGrid=false;front.go("garage");front.blur();
                        }
                    }
                } else front.key(int(key),repeat);
            } else if (msg.message==WM_KEYUP && msg.wParam<256) {
                front.held[msg.wParam]=false;game->held[msg.wParam]=false;
            } else if (msg.message==WM_CHAR && !onGrid) front.character(wchar_t(msg.wParam));
            else if (msg.message==WM_LBUTTONDOWN && onGrid && game->spectator() &&
                     game->view.phase==Phase::flag && !game->media()) {
                const auto action=front.b.action(ui::Board::virtualPoint(bounds.right,bounds.bottom,
                                            short(LOWORD(msg.lParam)),short(HIWORD(msg.lParam))));
                if (action=="again") game->press('R');
                if (action=="press") game->press(VK_F10);
                if (action=="home") {
                    game->press(VK_RETURN);
                    if (game->view.muted!=front.muted) front.toggleMute();
                    front.silence();onGrid=false;front.go("garage");front.blur();
                }
            }
            else if (msg.message==WM_MOUSEWHEEL && onGrid && game->spectator())
                game->press(GET_WHEEL_DELTA_WPARAM(msg.wParam)>0?VK_OEM_PLUS:VK_OEM_MINUS);
            else if (msg.message==WM_MOUSEWHEEL && !onGrid &&
                     (front.page=="drive-live" || front.page=="live" || front.page=="inspect")) {
                const int key=GET_WHEEL_DELTA_WPARAM(msg.wParam)>0?VK_OEM_PLUS:VK_OEM_MINUS;
                front.key(key);front.held[key]=false;
            }
            else if (front.page=="inspect" && !onGrid && msg.message>=WM_MOUSEMOVE && msg.message<=WM_RBUTTONUP &&
                     ui::inspectionMouse(front,int(msg.message),
                         ui::Board::virtualPoint(bounds.right,bounds.bottom,short(LOWORD(msg.lParam)),short(HIWORD(msg.lParam))),
                         int(msg.wParam))) {
                if (msg.message==WM_RBUTTONDOWN || msg.message==WM_LBUTTONDOWN) SetCapture(window.handle);
                else if (msg.message==WM_LBUTTONUP || msg.message==WM_RBUTTONUP) ReleaseCapture();
            }
            else if (msg.message==WM_MOUSEMOVE && !onGrid) {
                if (msg.wParam&MK_LBUTTON)
                    front.drag(bounds.right,bounds.bottom,short(LOWORD(msg.lParam)),short(HIWORD(msg.lParam)));
                else front.hover(bounds.right,bounds.bottom,short(LOWORD(msg.lParam)),short(HIWORD(msg.lParam)));
            }
            else if (msg.message==WM_LBUTTONUP && !onGrid) front.dragging={};
            else if (msg.message==WM_LBUTTONDOWN && !onGrid)
                front.click(bounds.right,bounds.bottom,short(LOWORD(msg.lParam)),short(HIWORD(msg.lParam)));
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        if (front.requested==Return::exit) {front.close();return;}
        if (front.requested!=Return::none) {
            front.silence();front.blur();game->held.fill(false);
            if (renderer) renderer->press().clear();
            try {
                if (game->japan()!=front.circuit.originalSuzuka()) {
                    if (front.circuit.originalSuzuka()) {
                        auto course=Course::from(front.circuit);
                        game=std::make_unique<Game>(std::move(course.nodes),model,std::move(course.physics));
                    } else game=std::make_unique<Game>(road,model);
                    game->software=window.software();
                }
                game->view.muted=front.muted;
                if (front.requested==Return::watch || front.requested==Return::attack || front.requested==Return::pair) {
                    auto mode=front.requested==Return::attack?Showcase::attack:
                              front.requested==Return::pair?Showcase::pair:Showcase::field;
                    game->start(mode,root/"data",variation?*variation:std::random_device{}());
                } else game->grid(front.requested==Return::solo);
                onGrid=true;
            } catch (const std::exception& e) {front.error=e.what();onGrid=false;}
            front.requested=Return::none;
            last=Clock::now();
        }
        if (verifying) {
            while (front.busy() && Clock::now()-counter<std::chrono::minutes(2)) {
                front.finished.wait_for(std::chrono::milliseconds(5));
                front.tick(0);
            }
            if (front.busy()) throw std::runtime_error("The requested launch did not finish.");
            if (!front.error.empty()) throw std::runtime_error(front.error);
            auto preview=[&] {
                if (!onGrid) front.render(width,height);
                else if (renderer) game->draw(front,*renderer,width,height);
                else game->drawSoftware(front,width,height);
            };
            try {preview();}
            catch (const gl::Error& e) {fallback(e);preview();}
            if (!front.error.empty()) throw std::runtime_error(front.error);
            if (window.software()) {
                if (wglGetCurrentContext() && window.fallbackReason.empty())
                    throw std::runtime_error("The explicit software launch unexpectedly has an OpenGL context.");
                capturePng(check/"launch.png",width,height,front.b.pixels());
                window.present(front.b);
                if (onGrid && trial) {
                    game->press(VK_SPACE);
                    game->held['W']=true;
                    for (int tick=0;tick<600;++tick) game->update(tickSeconds);
                    if (game->view.phase!=Phase::running || game->race.cars.front().speed<5)
                        throw std::runtime_error("The software time trial did not start and drive.");
                    game->drawSoftware(front,width,height);
                    capturePng(check/"driving.png",width,height,front.b.pixels());
                    window.present(front.b);
                }
            } else {
                gl::check("Launch preview");
                capturePng(check/"launch.png",width,height);
            }
            std::ofstream report(check/"result.txt");
            if (onGrid) {
                const auto count=game->race.cars.size();
                report<<"Opened "<<(game->japan()?"Suzuka":"Adelaide")<<" with "<<count<<(count==1?" car":" cars");
            } else if (front.page=="creator-edit") report<<"Opened circuit editor";
            else if (front.page=="live" || front.page=="drive-live") report<<"Opened "<<front.page<<" for "<<front.circuit.name;
            else report<<"Opened "<<front.page;
            report<<"\nPASS\n";
            if (!report) throw std::runtime_error("Could not record launch test.");
            std::ofstream backend(check/"backend.txt");
            backend<<(window.software()?"Software":"OpenGL")<<'\n';
            if (!backend) throw std::runtime_error("Could not record the display backend.");
            return;
        }
        GetClientRect(window.handle,&bounds);
        if (GetForegroundWindow()!=window.handle || IsIconic(window.handle) || bounds.right<1 || bounds.bottom<1) {
            if (active) {demo.releaseMouse();game->pause();front.blur();front.silence();active=false;}
            MsgWaitForMultipleObjects(0,nullptr,FALSE,100,QS_ALLINPUT);
            last=Clock::now();
            continue;
        }
        active=true;
        auto now=Clock::now();
        double dt=std::chrono::duration<double>(now-last).count();
        last=now;
        bool idle=false;
        try {
            if (renderer && !wglGetCurrentContext()) throw gl::Error("The OpenGL context was lost.");
            if (photos.active()) {
                photos.draw(renderer->press(),front.b,renderer->photoRoute(),bounds.right,bounds.bottom);
                idle=true;
            } else if (onGrid) {
                game->update(dt);
                if (renderer) game->draw(front,*renderer,bounds.right,bounds.bottom);
                else game->drawSoftware(front,bounds.right,bounds.bottom);
                game->sound(*audio,dt);
                const auto phase=game->view.phase;
                idle=phase==Phase::grid || phase==Phase::paused || (phase==Phase::flag && !game->media());
            } else {
                front.tick(dt);
                demo.update(front,bounds);
                front.updateSound(dt);
                front.render(bounds.right,bounds.bottom);
                idle=!front.busy() && !front.spectating() && front.page!="live" && front.page!="drive-live" && front.page!="sound" && front.page!="inspect";
            }
            window.present(front.b);
        } catch (const gl::Error& e) {
            fallback(e);
            last=Clock::now();
            continue;
        }
        ++frames;
        double interval=std::chrono::duration<double>(now-counter).count();
        if (interval>.5) {
            game->view.fps=frames/interval;
            frames=0;counter=now;
        }
        if (idle) MsgWaitForMultipleObjects(0,nullptr,FALSE,45,QS_ALLINPUT);
        else if (window.software()) {
            auto spent=std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-now).count();
            if (spent<16) MsgWaitForMultipleObjects(0,nullptr,FALSE,DWORD(16-spent),QS_ALLINPUT);
        }
    }
}
} // namespace
} // namespace df

int WINAPI wWinMain(HINSTANCE instance,HINSTANCE,PWSTR,int)
{
    using namespace df;
    using namespace df::desktop;
    SetProcessDPIAware();
    LaunchOptions options;
    auto& test=options.test;
    try {
        int argc=0;
        std::unique_ptr<wchar_t*,decltype(&LocalFree)> argv(CommandLineToArgvW(GetCommandLineW(),&argc),&LocalFree);
        if (!argv) throw std::runtime_error("Unable to read the launch arguments.");
        std::vector<std::wstring_view> args;
        for (int i=1;i<argc;++i) args.emplace_back(argv.get()[i]);
        options.parse(args);
        if (!test.empty()) fs::create_directories(test);
        auto& weights=options.weights;
        const auto& driverPath=options.driverPath;
        const auto& corners=options.corners;
        const auto& gridModels=options.gridModels;
        std::optional<pilot::Policy> policy;
        if (!driverPath.empty()) policy=pilot::Policy::load(driverPath);
        std::array<wchar_t,32768> path{};
        GetModuleFileNameW(nullptr,path.data(),DWORD(path.size()));
        const auto root=fs::path(path.data()).parent_path();
        if (weights.empty()) weights=root/L"Adelaide.dfai";
        const std::string cornerSource=corners.empty()?"packaged":
            df::adelaide::setCornerCandidateDirectory(fs::absolute(corners));
        const auto model=drivers::loadModel(weights,root/"data",gridModels);
        if (!corners.empty()) df::adelaide::validateCornerCandidates(model);
        if (!test.empty() && (!corners.empty() || !gridModels.empty())) {
            std::ofstream sources(test/"driver-sources.txt");
            sources<<"Corner plans "<<cornerSource<<"\nGrid specialists "
                   <<fs::absolute(gridModels.empty()?root/"data":gridModels)<<"\n"
                   <<model->controls->individual.size()<<" drivers, "<<model->controls->stations<<" stations\n";
            if (!sources) throw std::runtime_error("Could not record the test driver selection.");
        }
        wchar_t softwareFlag[8]{};
        const bool graphicsTest=options.uiTest || options.checkAdelaide || options.measure ||
            (!test.empty() && !options.selected() && !options.software);
        const bool software=options.software || (!graphicsTest &&
            GetEnvironmentVariableW(L"DOWNFORCE_SOFTWARE",softwareFlag,DWORD(std::size(softwareFlag)))==1 && softwareFlag[0]==L'1');
        Window window(instance,!test.empty(),software?DisplayMode::software:
            graphicsTest?DisplayMode::openGL:DisplayMode::automatic);
        if (options.uiTest) {
            desktop::review(window,root,test,policy?policy->apply(model):model,options.referenceSaves);
            return 0;
        }
        std::unique_ptr<Renderer> renderer;
        if (!window.software()) {
            try {renderer=std::make_unique<Renderer>(root/L"Adelaide.dfpack");}
            catch (const std::runtime_error& e) {
                if (graphicsTest) throw;
                window.useSoftware(e.what());
            }
        }
        if (options.checkAdelaide) {
            desktop::reviewAdelaide(window,*renderer,root,test,model,options.reviewAdelaideFrames);
            std::ofstream(test/"result.txt")<<"PASS\n";
        } else if (options.fullRace) {
            Game session(renderer->route(),model);
            desktop::raceProfile(window,*renderer,session,root,test,options.muted);
        } else if (options.measure) benchmark(window,*renderer,test,model);
        else if (!test.empty() && !options.selected() && renderer) smoke(window,*renderer,test,model);
        else play(window,renderer,root,options.solo,options.watch,options.sprint,options.muted,model,policy,
                  options.track,options.direct,options.variation,test);
        return 0;
    } catch (const std::exception& e) {
        if (test.empty()) MessageBoxA(nullptr,e.what(),"DOWNFORCE",MB_ICONERROR);
        else {
            std::error_code ignored;
            fs::create_directories(test,ignored);
            std::ofstream(test/(options.measure?"benchmark.txt":"result.txt"))<<"FAIL\n"<<e.what()<<"\n";
        }
        return 1;
    }
}
