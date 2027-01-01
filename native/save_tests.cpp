#include "save_files.hpp"
#include <chrono>
#include <iostream>
#include <fstream>

using namespace df;
using namespace df::career;
using namespace df::storage;
namespace fs=std::filesystem;
namespace {
void require(bool pass,std::string_view what) {if (!pass) throw std::runtime_error(std::string(what));}
void reject(auto operation,std::string_view what) {
    try {operation();} catch (const std::exception&) {return;}
    throw std::runtime_error("Accepted "+std::string(what));
}
Book quick(std::string name) {
    auto options=defaultsFor(Mode::Quick);options.name=name;options.seed=1967;
    return Book::create(options);
}
#ifdef _WIN32
void portableProfiles(const Path& root) {
    const auto program=fs::absolute(root/"Windows"),local=fs::absolute(root/"Local"),isolated=fs::absolute(root/"isolated");
    const auto portable=program/portableFolder;
    fs::create_directories(program);
    require(windowsHome(program,{},local)==local/"Downforce","Missing local default.");
    require(!fs::exists(local) && !fs::exists(portable),"Looking up a profile created files.");
    fs::create_directory(portable);
    require(windowsHome(program,{},local)==portable,"Portable profile not selected.");
    require(windowsHome(program,isolated,local)==isolated,"Explicit profile must take precedence.");
    RollingFile test(windowsHome(program,{},local),Shelf::career);
    test.create(quick("Travel team"));
    require(test.open().book.teams().front()=="Travel team" && !fs::exists(local) && !fs::exists(isolated),
            "Portable campaign did not stay in its own folder.");
    const auto blocked=fs::absolute(root/"occupied");
    fs::create_directory(blocked);
    std::ofstream(blocked/portableFolder)<<"occupied";
    reject([&]{(void)windowsHome(blocked,{},local);},"a file instead of a portable profile directory");
    require(windowsHome(blocked,isolated,local)==isolated,"A portable marker overrode DOWNFORCE_HOME.");
    std::cout<<"Portable career, explicit profile, original default and invalid directory passed.\n";
}
#endif
void recovery(const Path& home) {
    RollingFile a(home,Shelf::career),b(home,Shelf::career);
    auto first=quick("Red Racing");auto next=quick("Blue Works");auto end=quick("Bronze Racing");
    require(!a.exists(),"Unexpected rolling save");
    a.create(first);
    require(a.exists() && !a.open().recovered && !b.open().legacy,"Fresh career failed.");
    require(read_json(a.primary())==read_json(a.backup()),"Missing initial recovery copy");
    reject([&]{a.create(next);},"implicit overwrite");
    a.save(next);
    reject([&]{b.save(first);},"stale writer");
    require(read_json(a.primary())==next.document() && read_json(a.backup())==first.document(),"Wrong backup generation");
    write_file_atomic(a.primary(),"{");
    auto recovered=b.open();
    require(recovered.recovered && recovered.book.document()==first.document(),"Recovery lost running career.");
    b.save(end);
    require(read_json(b.backup())==first.document() && read_json(b.primary())==end.document(),"Corrupt primary rotated.");
    auto copy=b.duplicate(end);
    b.save(next);
    auto choices=b.slots();
    require(choices.size()==1 && choices[0].path==copy,"Open slot not found.");
    auto restored=b.restore(choices[0],&next);
    auto saved=b.slots();
    require(restored.book.document()==end.document() && saved.size()==2,"Load slot failed to keep old career.");
    auto other=saved.front().path==copy ? saved.back() : saved.front();
    require(read_json(other.path)==next.document(),"Old career replaced.");
    reject([&]{b.restore({b.backup(),false},&end);},"file outside slot list");
    auto forged=copy.parent_path()/"gp1-20990101-000000-corrupt.json";
    write_file_atomic(forged,"{}");
    reject([&]{b.restore({forged,false},&end);},"invalid slot");
    require(read_json(b.primary())==end.document() && read_json(b.backup())==end.document(),"Invalid slot changed active saves.");
    write_file_atomic(b.primary(),"");
    write_file_atomic(b.backup(),"{");
    reject([&]{b.open();},"two broken save files");
    reject([&]{b.save(next);},"overwriting two broken save files");
}
void ironman(const Path& home) {
    auto options=defaultsFor(Mode::GP1);
    options.ironman=true;options.seed=231;
    auto c=Book::create(options);
    RollingFile file(home,Shelf::career);
    file.create(c);
    write_json_atomic(home/"slots"/"gp1-20261229-083000-Test.json",quick("Test").document());
    require(file.slots().empty(),"Ironman showed Open Slots");
    reject([&]{file.duplicate(c);},"Ironman copy");
    reject([&]{file.restore({home/"slots"/"gp1-20261229-083000-Test.json",true},&c);},"Ironman restore");
    reject([&]{file.save(quick("Other"));},"Ironman replacement");
    file.save(c);
    write_file_atomic(file.primary(),"interrupted");
    auto prior=file.open();require(prior.recovered && prior.book.ironman(),"Ironman backup unavailable");
    file.save(prior.book);
    require(read_json(file.primary())==read_json(file.backup()),"Ironman recovery inconsistent.");
}
void migration(const Path& home,const Path& legacy) {
    int n=0;
    for (auto stem:{"legacy-quick-opening","legacy-gp1-charter","legacy-gp1-mid-history","legacy-gp1-opening-season",
                    "legacy-gp1-mid-season","legacy-gp1-second-winter","legacy-championship"}) {
        auto path=legacy/(std::string(stem)+".json");
        auto expected=read_json(path);
        RollingFile file(home/stem,expected.contains("market") ? Shelf::career : Shelf::season);
        fs::create_directories(file.original().parent_path());
        fs::copy_file(path,file.original());
        auto old=file.open();
        require(old.legacy && old.book.document()==expected,"Legacy save changed on discovery");
        auto converted=file.import(file.original());
        require(converted.book.document()==expected && read_json(file.original())==expected &&
                read_json(file.primary())==expected && !file.open().legacy,"Migration changed the original");
        reject([&]{file.import(file.original());},"overwriting an imported file");
        ++n;
    }
    std::cout<<n<<" original championship, career and historical documents preserved.\n";
}
void times(const Path& home) {
    write_json_atomic(home/"records.json",Json::object({{"layout-a",55.2},{"wrong",false}}));
    Records a(home),b(home);
    require(a.best("layout-a")==55.2 && !a.best("wrong") && !a.best("layout-b"),"Invalid personal best");
    require(a.record("layout-a",52.1) && !b.record("layout-a",53) && b.record("layout-b",75.6),"Newer record erased.");
    require(Records(home).best("layout-a")==52.1 && read_json(home/"records.json")["layout-a"].as_number()==55.2,
            "Original record overwritten.");
    reject([&]{a.record("layout-a",0);},"invalid personal best");
}
}
int main(int argc,char** argv) try {
    require(argc>=2,"Specify isolated test location.");
    const auto root=Path(argv[1])/("save-check-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
#ifdef _WIN32
    portableProfiles(root/"portable");
#endif
    recovery(root/"open");ironman(root/"iron");times(root/"times");
    if (argc>=3) migration(root/"migrate",argv[2]);
    std::cout<<"Open Slots, Ironman, rolling backups, stale writes and lap records passed.\n";
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
