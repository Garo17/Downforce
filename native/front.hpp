#pragma once
#include "plan.hpp"
#include "save_files.hpp"
#include "journal.hpp"
#include "audio_scene.hpp"
#include "sound_lab.hpp"
#include <any>
#include <future>
#include <map>
#include <thread>

namespace df {class Renderer;class Audio;}
namespace df::ui {
namespace fs=std::filesystem;
using Book=career::Career;
using Mode=career::Mode;
using Action=std::function<void()>;
enum class Return { none,exit,sprint,solo,watch,attack,pair };
struct Control {
    std::string id,caption;
    int key=0;
    Style style=Style::normal;
    std::string help;
};
struct Front {
    Board b;
    fs::path root,home;
    TrainingGround ground;
    storage::Records records;
    std::vector<fs::path> circuits;
    size_t circuitIndex=0;
    Circuit circuit;
    std::string recordId;
    bool muted=false,testing=false;
    Audio* output=nullptr;
    AudioPreferences mixer;
    RaceAudio raceAudio;
    SoundLab soundLab;
    bool audioChanged=false,finalRadio=false;
    void updateSound(double dt);
    void audioDesk();
    void audioLevel(AudioLayer layer,float change);
    void channel();
    void silence();
    void toggleMute();
    void attach(Audio& audio);
    std::map<std::string,std::any,std::less<>> states;
    template<class T> T& state(const std::string& name) {
        auto& part=states[name];
        if (!part.has_value()) part.emplace<T>();
        return std::any_cast<T&>(part);
    }
    Return requested=Return::none;
    std::string page="garage",error,message;
    double seconds=0,noticeUntil=0;
    std::array<bool,256> held{};
    std::map<std::string,Action,std::less<>> actions;

    // An open rolling file is the only authority for a shelf. Changes are
    // committed to disk before the UI adopts the new book.
    std::unique_ptr<storage::RollingFile> file;
    std::optional<Book> book;
    career::Founding founder;
    career::Config config;
    bool editing=false,replaceName=false;
    std::string confirmText,confirmLabel;
    Action confirmAction;
    std::optional<career::SessionSpec> next;
    std::vector<storage::Slot> slots;
    int offset=0,selection=0,seat=0;
    std::string backPage;

    // While a job owns the simulation the main thread draws the timing card
    // only. Its continuation is called after the join on the window thread.
    std::string activity;
    std::atomic_int progress=0,goal=0;
    std::future<Action> finished;
    std::jthread worker;
    std::unique_ptr<journal::Recording> recording;
    SessionChoice plan;
    double accumulator=0;
    bool paused=false,automatic=true;
    int shift=0;

    Front(fs::path assets,fs::path saveDirectory,DriverModel drivers,bool silence=false,bool diagnostics=false,bool software=false);
    ~Front();
    void render(int width,int height);
    void tick(double dt);
    void key(int code,bool repeat=false);
    void character(wchar_t symbol);
    void hover(int width,int height,int x,int y);
    std::function<void(float)> dragging;
    void slider(std::string id,Box box,double fraction,Action reset,std::function<void(float)> set,
                Colour colour=teal);
    void drag(int width,int height,int x,int y);
    void click(int width,int height,int x,int y);
    void blur();
    void close();
    void issue(std::string id);
    void go(std::string to);
    void notify(std::string caption);
    void confirm(std::string text,std::string accept,Action call);
    void errorCard();
    void waiting();
    void run(std::string title,std::function<Action(std::stop_token)> work);
    void cancel();
    bool busy() const {return finished.valid();}
    bool spectating() const;
    void button(const Control& control,Box box,Action action={});
    void bar(Box box,std::initializer_list<Control> controls,float gap=8);
    void select(std::string id,Box box,std::string caption,int key,bool chosen,Action call);
    void arrows(std::string id,Box box,std::string caption,Action prev,Action nextOption,int left=0,int right=0);
    void primary(std::string id,Box box,std::string caption,Action call={},int key=13);
    void back(std::string id,std::string label="BACK");
    void menu();
    void loadTrack(size_t index);
    void changeTrack(int delta);
    void garage();
    void guide();
    void open(storage::Shelf shelf);
    void openCharter();
    void edit(std::function<void(Book&)> action,std::string success={});
    void refresh();
    void create(Mode mode);
    void landing();
    void saveDesk();
    bool saveShortcut(bool repeat);
    void founding();
    career::ChampionshipEntry& championshipEntry();
    void openChampionship(career::ChampionshipEntry entry);
    void charter();
    void championship();
    void office();
    void calendar();
    void table();
    void enter(bool fill);
    void startWork(int count,bool importLegacy=false);
    void weekend();
    void openWall(std::string to);
    void serviceDesk();
    void pitPlan();
    void storeTyres();
    void runSetup();
    void launchBoard();
    void wall();
    void wallRepairs();
    void wallPeople();
    void wallHardware();
    void wallTrack();
    void acceptStops();
    void addStop(bool immediate=false);
    void adviseStop();
    void suspend();
    void launchSession();
    void finishEvent();
    void updateLive(double dt);
    void timing();
    void raceResults();
    void raceReview(bool damage);
    void delegateRun(bool all);
    void commitEvent(bool final,bool savePlan=true);
    void commitEvent(bool final,bool savePlan,bool forceCheckpoint);
    bool submitted=false;
    bool timedRain=false;
    std::uint64_t lastCheckpoint=0;
};
} // namespace df::ui
