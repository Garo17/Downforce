#include "window.hpp"
#include "capture.hpp"
#include "front.hpp"
#include "grid_networks.hpp"
#include <chrono>
#include <fstream>
#include <iostream>

namespace {
using namespace df;
using namespace df::ui;
using namespace df::desktop;
using namespace std::chrono_literals;

void check(bool value,std::string_view failure) {
    if (!value) throw std::runtime_error(std::string(failure));
}

std::string bytes(const fs::path& file) {
    std::ifstream input(file,std::ios::binary);
    check(bool(input),"Expected a test save file.");
    return {std::istreambuf_iterator<char>(input),std::istreambuf_iterator<char>()};
}

Book constructor(Mode mode,bool iron=false) {
    auto settings=career::defaultsFor(mode);
    settings.seed=1967;settings.name="Save Test";settings.laps=3;settings.ironman=iron;
    auto book=Book::create(settings);
    while (!book.founded()) {
        auto entry=*book.nextSession();
        career::Classification result;
        result.clocks=6600;
        for (int i=0;i<6;++i) {result.laps[i]=entry.laps;result.finish[i]=50.+i;}
        book.submit(entry,result);
    }
    return book;
}

void settle(Front& front) {
    const auto expiration=std::chrono::steady_clock::now()+120s;
    while (front.busy() && std::chrono::steady_clock::now()<expiration) {
        front.tick(0);
        if (front.busy()) std::this_thread::sleep_for(1ms);
    }
    check(!front.busy(),"Timed out opening the test weekend.");
    check(front.error.empty(),front.error);
}

void draw(Front& front,const fs::path& output={},std::string_view name={}) {
    front.render(width,height);
    gl::check("Manual session save test");
    check(front.error.empty(),front.error);
    if (!output.empty() && !name.empty()) capturePng(output/(std::string(name)+".png"),width,height);
}

void chord(Front& front,bool copy=false,bool repeat=false) {
    front.key(VK_CONTROL);
    if (copy) front.key(VK_SHIFT);
    front.key('S',repeat);
    front.held[VK_CONTROL]=front.held[VK_SHIFT]=false;
}

void practiceSteps(journal::Recording& record,int count) {
    for (int i=0;i<count;++i) record.step({i<240 ? .84:0.,i>=240 ? .57:0.,i<150 ? .002:0.,0,false});
}

void exact(const Front& front,const Json& snapshot,std::uint64_t ticks) {
    check(front.recording && front.recording->inputs().size()==ticks,"Unexpected session input count.");
    check(front.recording->snapshot()==snapshot,"The session state differs from the saved checkpoint.");
}

void openSlots(const fs::path& assets,const fs::path& sandbox,const fs::path& output,DriverModel model) {
    check(fs::create_directory(sandbox),"Expected a fresh Open Slots test folder.");
    const auto original=sandbox/"career.json", backup=sandbox/"career.bak";
    const auto originalSlot=sandbox/"slots"/"gp1-20000101-000000-000000-Original.json";
    fs::create_directory(originalSlot.parent_path());
    const auto initial=constructor(Mode::GP1).document();
    write_json_atomic(original,initial,2);
    write_json_atomic(backup,initial,4);
    write_json_atomic(originalSlot,initial,2);
    const auto originalBytes=bytes(original),backupBytes=bytes(backup),slotBytes=bytes(originalSlot);

    Front front(assets,sandbox,model,true,true);
    front.open(storage::Shelf::career);
    check(front.page=="office","Career did not open in the office.");
    front.enter(true);
    front.startWork(0);settle(front);
    check(front.page=="weekend" && !front.recording->weekend().started(),"Expected a pristine race weekend.");
    chord(front);
    check(front.next && !front.next->checkpoint.is_null(),"Explicit save skipped the untouched entry sheet.");
    exact(front,front.next->checkpoint,0);

    front.plan.run=Run::practice;front.plan.laps=1;front.plan.seat=1;front.timedRain=true;
    front.launchSession();
    practiceSteps(*front.recording,381);
    front.recording->act(journal::Command::mixture,1,-1);
    front.recording->act(journal::Command::order,0,journal::orders({2,1,drivers::Tactic::race,false}));
    draw(front);front.key(VK_SPACE);
    check(front.paused,"Could not pause wet practice.");
    const auto rolling=front.file->primary(),recovery=front.file->backup();
    const auto zeroBytes=bytes(rolling);
    front.message.clear();
    draw(front,output,"Practice paused before save");
    chord(front);
    check(front.message=="Career saved." && front.paused && front.page=="live" && !front.held['S'],"Ctrl+S changed the controls or active desk.");
    const auto practiceAtSave=front.recording->snapshot();
    check(front.next->checkpoint==practiceAtSave && bytes(recovery)==zeroBytes && front.file->slots().size()==1,
        "Ctrl+S failed to write the tick-381 rolling file or changed a dated slot.");
    draw(front,output,"Practice paused after Ctrl S");

    Front twin(assets,sandbox,model,true,true);
    twin.open(storage::Shelf::career);
    twin.startWork(0);settle(twin);
    check(twin.page=="live" && twin.paused,"Reopened practice did not return paused.");
    exact(twin,practiceAtSave,381);
    for (auto* recording:{front.recording.get(),twin.recording.get()}) practiceSteps(*recording,123);
    exact(twin,front.recording->snapshot(),504);

    draw(front);front.key('X');
    check(front.page=="result","Practice did not finish through the timing screen.");
    front.plan.run=Run::qualifying;front.plan.release={1,2};front.timedRain=false;
    front.launchSession();
    for (int i=0;i<1030;++i) front.recording->step();
    front.recording->act(journal::Command::order,0,journal::orders({1,1,drivers::Tactic::race,false}));
    draw(front);front.key(VK_SPACE);
    check(front.paused,"Could not pause qualifying.");
    const auto qualifyingStart=bytes(rolling);
    front.message.clear();
    draw(front,output,"Qualifying paused before copy");
    chord(front,true);
    check(front.message=="Copy saved. Open Career Files with F12 in your office." && front.paused && !front.held['S'],
        "Ctrl+Shift+S changed the controls or failed to acknowledge the copy.");
    draw(front,output,"Qualifying paused after Ctrl Shift S");
    const auto qualifyingAtCopy=front.recording->snapshot();
    const auto slots=front.file->slots();
    check(slots.size()==2 && !slots[0].legacy && slots[1].legacy && front.next->checkpoint==qualifyingAtCopy &&
        bytes(rolling)+"\n"==bytes(slots[0].path) && bytes(recovery)==qualifyingStart,"The dated copy differs from the rolling file or replaced recovery.");
    chord(front,true,true);
    check(front.file->slots().size()==2 && bytes(recovery)==qualifyingStart && !front.held['S'],
        "An auto-repeated Ctrl+Shift+S modified the save or applied the brake.");

    draw(front);front.key(VK_SPACE);
    check(!front.paused,"Could not unpause qualifying.");
    for (int i=0;i<127;++i) front.recording->step();
    const auto later=front.recording->snapshot();
    chord(front);
    check(front.next->checkpoint==later && !front.paused && !front.held['S'],"An unpaused save lost the live tick or applied the brake.");
    twin.open(storage::Shelf::career);
    draw(twin);twin.key(VK_F12);
    check(twin.page=="files" && twin.slots.size()==2 && twin.slots.front().path==slots[0].path,"Career Files did not open on the newly saved copy.");
    draw(twin);twin.issue("restore0");
    check(bool(twin.confirmAction),"Restoring a dated copy did not ask for confirmation.");
    draw(twin);twin.key(VK_RETURN);
    check(twin.page=="office" && twin.next->checkpoint==qualifyingAtCopy,"Career Files restored the wrong checkpoint.");
    twin.startWork(0);settle(twin);
    check(twin.page=="live" && twin.paused && twin.recording->weekend().race().waiting(1),"Restored qualifying lost pause or the release queue.");
    exact(twin,qualifyingAtCopy,1534);
    for (int i=0;i<127;++i) twin.recording->step();
    exact(twin,later,1661);

    twin.recording->drive();
    twin.finishEvent();draw(twin);twin.key(VK_RETURN);
    check(twin.page=="weekend" && twin.plan.run==Run::race,"Finished qualifying did not return to the race entry sheet.");
    twin.launchSession();
    const auto raceStart=twin.recording->inputs().size();
    for (int i=0;i<807;++i) twin.recording->step();
    check(twin.recording->weekend().race().elapsed>0,"The race countdown did not finish.");
    chord(twin,true);
    const auto racing=twin.recording->snapshot();
    const auto raceSlots=twin.file->slots();
    check(raceSlots.size()==4 && twin.next->checkpoint==racing && bytes(rolling)+"\n"==bytes(raceSlots.front().path),
        "Live race did not save a separate copy at tick 807.");
    front.open(storage::Shelf::career);front.startWork(0);settle(front);
    check(front.paused && front.recording->weekend().report().run==Run::race,"Reopened Grand Prix did not return paused.");
    exact(front,racing,raceStart+807);
    for (auto* recording:{front.recording.get(),twin.recording.get()})
        for (int i=0;i<121;++i) recording->step();
    exact(front,twin.recording->snapshot(),raceStart+928);

    check(bytes(original)==originalBytes && bytes(backup)==backupBytes && bytes(originalSlot)==slotBytes,
        "Native saves changed the original career, its recovery file or its dated slot.");
    std::cout<<"Open Slots: pristine entry, practice 381 to 504, F12 qualifying copy 1534 to 1661, race copy 807 to 928,"
        " running save, recovery and original bytes passed.\n";
}

void ironman(const fs::path& assets,const fs::path& sandbox,const fs::path& output,DriverModel model) {
    check(fs::create_directory(sandbox),"Expected a fresh Ironman test folder.");
    storage::RollingFile setup(sandbox,storage::Shelf::career);
    setup.create(constructor(Mode::GP1,true));
    Front front(assets,sandbox,model,true,true);
    front.open(storage::Shelf::career);front.enter(true);front.startWork(0);settle(front);
    front.plan.run=Run::practice;front.plan.laps=1;front.launchSession();
    for (int i=0;i<173;++i) front.recording->step();
    draw(front);front.key(VK_SPACE);front.message.clear();
    const auto before=bytes(setup.primary());
    draw(front,output,"Ironman paused before copy attempt");
    chord(front,true);
    check(front.paused && front.message=="Ironman uses one rolling file." && front.file->slots().empty() &&
        !fs::exists(setup.primary().parent_path()/"slots") && bytes(setup.backup())==before,
        "Ironman did not save the rolling file while rejecting the copy.");
    draw(front,output,"Ironman paused after Ctrl Shift S");
    const auto saved=front.recording->snapshot();
    check(front.next->checkpoint==saved && saved["ticks"].as_unsigned()==173,"Ironman copy attempt lost the rolling tick.");
    front.open(storage::Shelf::career);front.startWork(0);settle(front);
    check(front.paused,"Reopened Ironman was running.");
    exact(front,saved,173);
    std::cout<<"Ironman: Ctrl+Shift+S saved tick 173, reported one rolling file, created no copies and reopened paused.\n";
}

void quickAndStandalone(const fs::path& assets,const fs::path& sandbox,DriverModel model) {
    check(fs::create_directory(sandbox),"Expected a fresh mode test folder.");
    storage::RollingFile quick(sandbox,storage::Shelf::career);
    quick.create(constructor(Mode::Quick));
    Front front(assets,sandbox,model,true,true);
    front.open(storage::Shelf::career);
    chord(front,true);
    check(front.file->slots().size()==1,"Original Quick Career office copy shortcut was lost.");
    front.go("garage");front.message.clear();chord(front,true);
    check(front.message.empty() && front.file->slots().size()==1,"Garage used the previously opened career.");
    front.open(storage::Shelf::season);front.create(Mode::Championship);
    const auto old=bytes(front.file->primary());
    front.message.clear();chord(front,true);
    check(front.message.empty() && bytes(front.file->primary())==old && front.file->slots().empty(),"Standalone championship accepted a career copy.");
    std::cout<<"Quick Career office shortcut, garage isolation and standalone championship isolation passed.\n";
}
}

int wmain(int argc,wchar_t** argv) try {
    check(argc==2 || argc==3,"Usage: session-save-tests ASSETS [SCREENSHOTS]");
    check(GetEnvironmentVariableW(L"DOWNFORCE_HOME",nullptr,0)>0,"Set DOWNFORCE_HOME to an isolated test directory.");
    const auto assets=fs::absolute(argv[1]),sandbox=storage::homeDirectory();
    const auto output=argc==3 ? fs::absolute(argv[2]):fs::path{};
    check(fs::is_directory(sandbox) && fs::is_empty(sandbox),"DOWNFORCE_HOME must be an empty test directory.");
    check(output.empty() || (fs::is_directory(output) && fs::is_empty(output)),"The screenshot directory must be empty.");
    Window window(GetModuleHandleW(nullptr),true);
    const auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    openSlots(assets,sandbox/"open-slots",output,model);
    ironman(assets,sandbox/"ironman",output,model);
    quickAndStandalone(assets,sandbox/"quick-and-standalone",model);
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
