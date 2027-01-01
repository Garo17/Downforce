#include "window.hpp"
#include "capture.hpp"
#include "front.hpp"
#include "grid_networks.hpp"
#include "legacy_fixtures.hpp"
#include "packed.hpp"
#include <chrono>
#include <fstream>
#include <iostream>
#include <thread>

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

void settle(Front& front) {
    const auto expiration=std::chrono::steady_clock::now()+120s;
    while (front.busy() && std::chrono::steady_clock::now()<expiration) {
        front.tick(0);
        if (front.busy()) std::this_thread::sleep_for(1ms);
    }
    check(!front.busy(),"Timed out opening the test weekend.");
    check(front.error.empty(),front.error);
}

void frame(Front& f,const fs::path& path={}) {
    f.render(width,height);
    gl::check("Weekend conversion");
    if (!path.empty()) capturePng(path,width,height);
}
void press(Front& f,int key) {
    frame(f);
    f.key(key);
    f.held[key]=false;
}

void desk(const fs::path& assets,const fs::path& directory,const fs::path& images,
          DriverModel model,bool grid,bool previous) {
    check(fs::create_directory(directory),"Expected an unused save directory.");
    const auto original=directory/"career.json";
    const auto filename=grid?"race.json":"practice.json";
    for (const auto& fixture:legacy::testdata::fixtures) {
        if (std::string_view(fixture.name)!=filename) continue;
        std::string encoded;
        for (const auto chunk:fixture.encoded) encoded+=chunk;
        auto data=packed::expand(packed::unbase64(encoded),fixture.length);
        write_file_atomic(original,{reinterpret_cast<const char*>(data.data()),data.size()});
    }
    // The original season program stored the same sheet between sessions,
    // omitting these live-only keys. Derive a sheet from a known recording.
    auto document=Book::open(original).document();
    auto& checkpoint=document["season"]["checkpoint"];
    for (const auto key:{"race","focus","overview","timed"}) checkpoint.as_object().erase(key);
    check(checkpoint.contains("grid")==grid,"Unexpected source grid.");
    document["campaign"]["ironman"]=grid;
    Book::load(document).save(original);
    const auto source=bytes(original);
    auto capture=[&](Front& f,const char* tag) {
        if (!images.empty()) frame(f,images/((grid?std::string("grid-"):std::string("practice-"))+tag+".png"));
    };

    Front f(assets,directory,model,true,true);
    press(f,'K');
    check(f.page=="office" && f.book && f.book->ironman()==grid,"Could not open the original career from the garage.");
    const auto primary=f.file->primary();
    const int rounds=f.book->rounds();
    press(f,VK_RETURN);
    check(f.page=="calendar" && f.next && f.next->checkpoint==checkpoint,"The original season was changed on open.");
    press(f,VK_RETURN);
    capture(f,"prompt");
    check(!fs::exists(primary) && bytes(original)==source,"Loading the original wrote a native checkpoint.");
    if (previous) {
        check(f.error.find("cannot be converted")!=std::string::npos,"Expected the earlier format warning.");
        return;
    }
    check(f.confirmAction && f.confirmLabel=="CONVERT" && f.error.empty(),"Missing conversion prompt.");
    press(f,VK_ESCAPE);
    check(!f.confirmAction && f.page=="calendar" && !fs::exists(primary),"Cancelling wrote a native file.");
    press(f,VK_RETURN);
    press(f,VK_RETURN);
    settle(f);
    check(f.page=="weekend" && f.recording && f.recording->weekend().qualified()==grid &&
          f.plan.run==(grid?Run::race:Run::practice) && fs::exists(primary),"Wrong converted weekend.");
    capture(f,"entry");
    if (!grid) {
        const auto originalPlan=journal::choice(f.plan);
        press(f,'Q');
        check(f.plan.run==Run::qualifying,"The converted weekend could not select qualifying.");
        press(f,'P');
        check(journal::choice(f.plan)==originalPlan,"Switching sessions lost a saved plan.");
    }
    press(f,VK_RETURN);
    check(f.error.empty(),f.error);
    check(f.page=="live","Converted session did not start.");
    for (int i=0;i<853;++i) f.recording->step();
    capture(f,"running");
    check(f.error.empty(),f.error);
    const auto* control=f.recording->weekend().federationControl();
    const auto savedTicks=f.recording->inputs().size();
    if (grid) {
        check(control && control->notice().pending && !f.recording->weekend().pits().delegate && savedTicks==600,
              "The rain stoppage did not freeze the race at tick 600.");
    } else {
        check(savedTicks==853,"Practice did not reach tick 853.");
        press(f,VK_SPACE);
        check(f.paused,"Live session did not pause.");
    }
    press(f,VK_ESCAPE);
    check(f.page=="calendar" && f.next && f.next->checkpoint["ticks"].as_unsigned()==savedTicks,
          "Suspending did not save the exact tick.");
    const auto paused=f.next->checkpoint;
    press(f,VK_F12);
    check(f.page=="files","F12 did not open Career Files.");
    capture(f,"files");
    press(f,'S');
    check(f.file->slots().size()==(grid?0u:1u),"Career Files broke the selected slot policy.");
    check(bytes(original)==source,"Files modified the migration source.");

    if (grid) {
        check(primary.parent_path()==directory/"Native" && primary.filename()=="career.json",
              "Refusing to exercise recovery outside the test directory.");
        f.file->save(*f.book);
        check(bytes(f.file->backup())==bytes(primary),"The test backup did not retain the exact suspended state.");
        std::ofstream(primary,std::ios::binary|std::ios::trunc)<<"interrupted";
    }
    Front again(assets,directory,model,true,true);
    press(again,'K');
    check(again.page=="office" && again.next && again.next->checkpoint==paused,"Reopening lost the suspended session.");
    if (grid) {
        check(again.message.find("backup")!=std::string::npos,"The recovery notice is missing.");
        capture(again,"recovery");
    }
    press(again,VK_RETURN);
    press(again,VK_RETURN);
    settle(again);
    check(again.page=="live" && again.paused && again.recording &&
          again.recording->snapshot()==paused,"Resume did not recreate the exact suspended session.");
    capture(again,"resumed");
    const auto* restoredControl=again.recording->weekend().federationControl();
    if (restoredControl && restoredControl->notice().pending && !again.recording->weekend().pits().delegate)
        press(again,VK_RETURN);
    press(again,VK_RETURN);
    settle(again);
    check(again.page=="result" && again.recording->weekend().done(),"The converted run did not reach results.");
    capture(again,"result");
    const auto clocks=again.recording->weekend().clocks();
    const auto& completed=again.recording->weekend();
    if (grid) {
        check(completed.complete() && completed.result().qualified && completed.result().clocks>savedTicks &&
              completed.result().grid==completed.report().grid,"The race lost its starting order or timing.");
        check(again.book->rounds()==rounds+1,"The converted event was not submitted.");
        const auto after=bytes(primary);
        again.commitEvent(true);
        check(again.book->rounds()==rounds+1 && bytes(primary)==after,"Repeated finalization re-submitted the race.");
        press(again,VK_RETURN);
        check(again.page=="calendar" && again.next && again.next->checkpoint.is_null(),"Result did not return to the next round.");
        press(again,'T');
        check(again.page=="table","Missing post-conversion standings.");
        capture(again,"standings");
        check(Book::open(primary).rounds()==rounds+1,"The scored round was lost on disk.");
    } else {
        check(!completed.complete() && again.book->rounds()==rounds,"Practice incorrectly counted as a Grand Prix.");
        press(again,VK_RETURN);
        check(again.page=="weekend" && again.plan.run==Run::qualifying,"Practice did not advance to qualifying.");
        capture(again,"next");
    }
    check(bytes(original)==source,"The original save changed.");
    std::cout<<(grid?"Ironman race":"Open Slots practice")<<" resumed at "<<savedTicks<<", finished in "<<clocks
             <<" ticks, original bytes preserved and "<<again.book->rounds()-rounds<<" round(s) submitted.\n";
}
} // namespace

int wmain(int argc,wchar_t** argv) try {
    check(argc>=2 && argc<=4,"legacy-desk-tests ASSETS [NEW_OUTPUT_DIRECTORY [--previous]]");
    check(GetEnvironmentVariableW(L"DOWNFORCE_HOME",nullptr,0)>0,"An isolated DOWNFORCE_HOME is required.");
    const auto home=storage::homeDirectory();
    check(home.is_absolute() && fs::is_directory(home) && fs::is_empty(home) && home==fs::canonical(home),
          "Use an empty, independent directory for conversion tests.");
    const auto assets=fs::absolute(argv[1]);
    const auto output=argc>=3?fs::absolute(argv[2]):fs::path{};
    check(output.empty() || fs::create_directory(output),"The output directory must be new.");
    const bool previous=argc==4;
    check(!previous || std::wstring_view(argv[3])==L"--previous","Unknown test mode.");
    Window window(GetModuleHandleW(nullptr),true);
    const auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    desk(assets,home/"open-slots",output,model,false,previous);
    desk(assets,home/"ironman",output,model,true,previous);
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
