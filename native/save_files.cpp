#include "save_files.hpp"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <system_error>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>
#endif

namespace df::storage {
namespace fs=std::filesystem;
namespace {
void check(bool valid,std::string_view message) {
    if (!valid) throw std::runtime_error(std::string(message));
}
Path environment(const char* key) {
#ifdef _WIN32
    const std::string name=key;
    const auto wide=std::wstring(name.begin(),name.end());
    auto length=GetEnvironmentVariableW(wide.c_str(),nullptr,0);
    if (!length) return {};
    std::wstring value(length,0);
    auto written=GetEnvironmentVariableW(wide.c_str(),value.data(),length);
    check(written && written<length,"Game home changed while starting.");
    value.resize(written);
    return value;
#else
    if (auto p=std::getenv(key)) return Path(p);
    return {};
#endif
}
Path parent(const Path& file) {
    return file.parent_path().empty() ? Path(".") : file.parent_path();
}
Path reserve(Path path) { return path.replace_extension(".bak"); }
bool linked(const Path& path) {
#ifdef _WIN32
    auto attributes=GetFileAttributesW(path.c_str());
    if (attributes!=INVALID_FILE_ATTRIBUTES && (attributes&FILE_ATTRIBUTE_REPARSE_POINT)) return true;
#endif
    return fs::is_symlink(fs::symlink_status(path));
}
void directory(const Path& path) {
    check(!linked(path),"Cannot use a linked save directory.");
    fs::create_directories(path);
    check(fs::is_directory(path),"Expected a save directory.");
}
bool safeFile(const Path& path) {
    check(!linked(path),"Cannot use a shortcut as a save file.");
    if (!fs::exists(path)) return false;
    check(fs::is_regular_file(path),"Expected a regular save file.");
    return true;
}
class Access {
#ifdef _WIN32
    HANDLE file_=INVALID_HANDLE_VALUE;
#else
    int file_=-1;
#endif
public:
    explicit Access(Path path) {
        directory(parent(path));
        path+=".lock";
        check(!linked(path),"Cannot lock a linked save file.");
#ifdef _WIN32
        file_=CreateFileW(path.c_str(),GENERIC_WRITE,0,nullptr,OPEN_ALWAYS,
                          FILE_ATTRIBUTE_TEMPORARY|FILE_FLAG_DELETE_ON_CLOSE,nullptr);
        if (file_==INVALID_HANDLE_VALUE) throw std::system_error(int(GetLastError()),std::system_category(),"Cannot lock this save");
#else
        file_=::open(path.c_str(),O_RDWR|O_CREAT|O_NOFOLLOW,0600);
        if (file_<0) throw std::system_error(errno,std::generic_category(),"Cannot open save lock");
        if (flock(file_,LOCK_EX|LOCK_NB)) {
            ::close(file_);
            throw std::runtime_error("Another game is saving this file.");
        }
#endif
    }
    Access(const Access&)=delete;
    Access& operator=(const Access&)=delete;
    ~Access() {
#ifdef _WIN32
        CloseHandle(file_);
#else
        ::close(file_);
#endif
    }
};
std::string contents(const Path& file) {
    // Include a sentinel so that a missing file differs from a truncated file.
    if (!safeFile(file)) return {};
    auto n=fs::file_size(file);
    check(n<=256u<<20,"Save exceeds 256 MiB.");
    std::ifstream input(file,std::ios::binary);
    std::string raw(n+1,'\0');
    check(bool(input) && bool(input.read(raw.data()+1,static_cast<std::streamsize>(n))) &&
          input.peek()==EOF,"Cannot read a stable copy of this save.");
    return raw;
}
std::string timestamp() {
    using namespace std::chrono;
    const auto stamp=system_clock::now();
    auto time=system_clock::to_time_t(stamp);
    std::tm date{};
#ifdef _WIN32
    localtime_s(&date,&time);
#else
    localtime_r(&time,&date);
#endif
    std::ostringstream label;
    label<<std::put_time(&date,"%Y%m%d-%H%M%S-")<<std::setfill('0')<<std::setw(6)
         <<duration_cast<microseconds>(stamp.time_since_epoch()).count()%1000000;
    return label.str();
}
std::string teamLabel(const Book& c) {
    std::string result;
    const auto title=c.teams().front();
    for (const char ch:title)
        if ((ch>='A' && ch<='Z') || (ch>='a' && ch<='z') || (ch>='0' && ch<='9') || ch==' ')
            result.push_back(ch);
    return result.empty() ? "Team" : result;
}
Json records(const Path& home) {
    auto all=Json::object();
    for (auto dir:{home,home/"Native"}) {
        auto file=dir/"records.json";
        if (!safeFile(file)) continue;
        auto data=read_json(file,16u<<20);
        check(data.is_object(),"Unknown lap record format.");
        for (const auto& [k,v]:data.as_object()) if (v.is_number() && v.as_number()>0 && v.as_number()<1e9 &&
                                                  (!all.contains(k) || all[k].as_number()>v.as_number())) all[k]=v;
    }
    return all;
}
}

#ifdef _WIN32
Path windowsHome(const Path& executableFolder,const Path& configured,const Path& localData) {
    if (!configured.empty()) return fs::absolute(configured);
    check(executableFolder.is_absolute(),"The game has no executable directory.");
    const auto portable=executableFolder/portableFolder;
    const auto attributes=GetFileAttributesW(portable.c_str());
    if (attributes!=INVALID_FILE_ATTRIBUTES) {
        check((attributes&FILE_ATTRIBUTE_DIRECTORY) && !(attributes&FILE_ATTRIBUTE_REPARSE_POINT),
              "Portable saves must be a local directory beside the game, without a link or junction.");
        return portable;
    }
    const auto failure=GetLastError();
    check(failure==ERROR_FILE_NOT_FOUND || failure==ERROR_PATH_NOT_FOUND,
          "Cannot read the Portable saves folder. Check its permissions or set DOWNFORCE_HOME.");
    check(!localData.empty(),"Please set DOWNFORCE_HOME.");
    return localData/"Downforce";
}
#endif

Path homeDirectory() {
#ifdef _WIN32
    std::wstring executable(32768,L'\0');
    auto count=GetModuleFileNameW(nullptr,executable.data(),DWORD(executable.size()));
    check(count && count<executable.size(),"Cannot locate the game folder.");
    executable.resize(count);
    auto base=environment("LOCALAPPDATA");
    if (base.empty()) base=environment("USERPROFILE");
    return windowsHome(Path(executable).parent_path(),environment("DOWNFORCE_HOME"),base);
#else
    if (auto folder=environment("DOWNFORCE_HOME");!folder.empty()) return fs::absolute(folder);
    auto base=environment("XDG_DATA_HOME");
    if (base.empty()) {
        base=environment("HOME");
        check(!base.empty(),"Please set DOWNFORCE_HOME.");
        base/=".local/share";
    }
    return base/"downforce";
#endif
}

RollingFile::RollingFile(Path folder,Shelf shelf,Verify verify)
    :home_(fs::absolute(std::move(folder)).lexically_normal()),native_(home_/"Native"),
     main_(native_/(shelf==Shelf::season ? "season.json":"career.json")),backup_(reserve(main_)),
     original_(home_/main_.filename()),shelf_(shelf),verify_(std::move(verify)) {}
bool RollingFile::exists() const {
    return fs::exists(main_) || fs::exists(backup_) || fs::exists(original_) || fs::exists(reserve(original_));
}
void RollingFile::validate(const Book& c) const {
    check((c.mode()==career::Mode::Championship)==(shelf_==Shelf::season),"This save belongs on the other shelf.");
    if (verify_) verify_(c);
}
Opened RollingFile::inspect(const Path& file,bool recover) const {
    auto read=[&](const Path& path,bool recovered) {
        check(safeFile(path),"Missing save file.");
        auto c=Book::open(path);
        validate(c);
        return Opened{std::move(c),path,recovered,file.parent_path()!=native_ && file.parent_path()!=native_/"slots"};
    };
    try {return read(file,false);}
    catch (const std::exception&) {
        auto alternative=reserve(file);
        if (!recover || !safeFile(alternative)) throw;
        return read(alternative,true);
    }
}
void RollingFile::remember(bool recovered,bool ironman) {
    expected_=contents(main_);fallback_=contents(backup_);
    loaded_=true;rescued_=recovered;ironman_=ironman;
}
Opened RollingFile::open() {
    Access guard(main_);
    const bool native=safeFile(main_) || safeFile(backup_);
    auto result=inspect(native ? main_ : original_);
    remember(native && result.recovered,result.book.ironman());
    return result;
}
void RollingFile::compare() const {
    check(expected_==contents(main_) && fallback_==contents(backup_),
          "A different session changed this save. Reopen the career before writing.");
}
void RollingFile::write(const Book& c,bool fresh) {
    validate(c);
    compare();
    auto payload=c.document().dump();
    check(payload.size()<=256u<<20,"This save is too large for this version.");
    if (fresh || (!rescued_ && expected_.empty())) {
        write_file_atomic(backup_,payload);
        fallback_=std::string(1,'\0')+payload;
    } else if (!rescued_) {
        write_file_atomic(backup_,std::string_view(expected_).substr(1));
        fallback_=expected_;
    }
    write_file_atomic(main_,payload);
    expected_=std::string(1,'\0')+payload;
    loaded_=true;rescued_=false;ironman_=c.ironman();
}
void RollingFile::save(const Book& c) {
    check(loaded_,"Open a file or create a career before saving.");
    check(!ironman_ || c.ironman(),"An Ironman career must stay in its own rolling file.");
    Access guard(main_);
    write(c,false);
}
Path RollingFile::keep(const Book& c,std::string_view kind) const {
    auto archive=kind=="history";
    auto folder=native_/(archive ? "history":"slots");
    directory(folder);
    std::string title=archive ? (shelf_==Shelf::season ? "season-" : "career-") : "gp1-";
    title+=timestamp();
    if (!archive) title+="-"+teamLabel(c)+"-"+std::to_string(c.year())+"-R"+(c.rounds()<10?"0":"")+std::to_string(c.rounds());
    auto destination=folder/(title+".json");
    for (unsigned suffix=1;safeFile(destination);++suffix) destination=folder/(title+"-"+std::to_string(suffix)+".json");
    write_json_atomic(destination,c.document(),-1);
    return destination;
}
void RollingFile::create(const Book& c,bool replace) {
    Access guard(main_);
    validate(c);
    if (exists()) {
        check(replace,"A career already exists. Open it or start a new career explicitly.");
        bool native=safeFile(main_) || safeFile(backup_);
        auto prior=inspect(native ? main_ : original_);
        if (loaded_) compare();
        else remember(native && prior.recovered,prior.book.ironman());
        keep(prior.book,"history");
    } else compare();
    write(c,true);
}
Opened RollingFile::import(const Path& source) {
    auto result=inspect(fs::absolute(source));
    Access guard(main_);
    check(!safeFile(main_) && !safeFile(backup_),"A native save already exists in the destination.");
    if (safeFile(original_) || safeFile(reserve(original_)))
        check(fs::absolute(source).lexically_normal()==original_,"Open the existing legacy save before importing another career.");
    write(result.book,true);
    return result;
}
std::vector<Slot> RollingFile::slots() const {
    std::vector<Slot> entries;
    if (shelf_==Shelf::season || ironman_) return entries;
    for (const auto& source:{native_,home_}) {
        auto folder=source/"slots";
        if (linked(folder) || !fs::is_directory(folder)) continue;
        for (const auto& file:fs::directory_iterator(folder)) {
            const auto& path=file.path();
            if (path.filename().native().starts_with(Path("gp1-").native()) && path.extension()==".json" &&
                !linked(path) && file.is_regular_file()) entries.push_back({path,source==home_});
        }
    }
    std::ranges::sort(entries,[](const Slot& a,const Slot& b){return a.path.filename()>b.path.filename();});
    return entries;
}
Path RollingFile::duplicate(const Book& c) {
    check(loaded_ && !ironman_ && !c.ironman() && shelf_==Shelf::career,"Only Open Slots careers can be copied.");
    Access guard(main_);
    write(c,false);
    return keep(c,"slots");
}
Path RollingFile::copyCurrent() {
    check(loaded_ && shelf_==Shelf::career && !expected_.empty() && !rescued_,"Save the active career before making a copy.");
    check(!ironman_,"Ironman uses one rolling file.");
    Access guard(main_);
    compare();
    return keep(inspect(main_,false).book,"slots");
}
Opened RollingFile::restore(const Slot& slot,const Book* current) {
    check(!ironman_ && (!current || !current->ironman()),"Ironman uses one rolling file.");
    Access guard(main_);
    check(!exists() || (current && loaded_),"Open the current career before restoring another.");
    compare();
    auto files=slots();
    auto found=std::ranges::find(files,slot.path,&Slot::path);
    check(found!=files.end(),"Choose a saved career from the slot list.");
    auto result=inspect(found->path);
    check(!result.book.ironman(),"Cannot restore an Ironman career from an open slot.");
    if (current) {
        validate(*current);
        keep(*current,"slots");
    }
    write(result.book,true);
    return result;
}

Records::Records(Path folder):home_(std::move(folder)),times_(records(home_)) {}
std::optional<double> Records::best(std::string_view key) const {
    if (auto found=times_.find(key)) return found->as_number();
    return {};
}
bool Records::record(std::string_view key,double value) {
    check(!key.empty() && key.size()<=128 && value>0 && value<1e9,"Invalid lap record.");
    const auto file=home_/"Native"/"records.json";
    Access guard(file);
    auto next=records(home_);
    if (next.contains(key) && value>=next[key].as_number()) {times_=std::move(next);return false;}
    next[key]=value;
    write_json_atomic(file,next);
    times_=std::move(next);
    return true;
}
} // namespace df::storage
