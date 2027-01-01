#pragma once
#include "career.hpp"
#include <memory>

namespace df::storage {
using Path=std::filesystem::path;
using Book=career::Career;
Path homeDirectory();
#ifdef _WIN32
// Selecting a portable profile must never fall through to the user's usual saves.
inline constexpr wchar_t portableFolder[]=L"Portable saves";
Path windowsHome(const Path& executableFolder,const Path& configured,const Path& localData);
#endif
enum class Shelf { season,career };
struct Slot {
    Path path;
    bool legacy=false;
};
struct Opened {
    Book book;
    Path source;
    bool recovered=false,legacy=false;
};

// Opening legacy saves is read-only. The first commit is made to the native
// shelf, leaving the source, its backup and all of its dated copies untouched.
class RollingFile {
public:
    using Verify=std::function<void(const Book&)>;
    RollingFile(Path home,Shelf shelf,Verify verify={});
    const auto& primary() const {return main_;}
    const auto& backup() const {return backup_;}
    const auto& original() const {return original_;}
    bool exists() const;
    Opened open();
    Opened import(const Path& source);
    void save(const Book& book);
    void create(const Book& book,bool replace=false);
    std::vector<Slot> slots() const;
    Path duplicate(const Book& book);
    Path copyCurrent();
    Opened restore(const Slot& candidate,const Book* current);
    Opened inspect(const Path& source,bool recover=true) const;
private:
    Path home_,native_,main_,backup_,original_;
    Shelf shelf_;
    Verify verify_;
    std::string expected_,fallback_;
    bool loaded_=false,rescued_=false,ironman_=false;
    void validate(const Book& book) const;
    void compare() const;
    void remember(bool recovered,bool ironman);
    void write(const Book& book,bool fresh);
    Path keep(const Book& book,std::string_view kind) const;
};

class Records {
    Path home_;
    Json times_;
public:
    explicit Records(Path home);
    std::optional<double> best(std::string_view key) const;
    bool record(std::string_view key,double seconds);
};
} // namespace df::storage
