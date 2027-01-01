#include "arrays.hpp"
#include <iostream>
#include <fstream>

using namespace df::npz;
namespace fs=std::filesystem;
namespace {
void require(bool value) { if (!value) throw std::runtime_error("Array integrity check failed."); }
template <class F> void reject(F f) {
    try { f(); } catch (const std::exception&) { return; }
    throw std::runtime_error("Malformed archive was accepted.");
}
}

int main(int argc,char** argv)
{
    try {
        if (argc<3) throw std::runtime_error("arrays-tests <data directory> <temporary directory> [actor.npz]");
        fs::path data=argv[1], path=fs::path(argv[2])/"roundtrip.npz";
        fs::create_directories(path.parent_path());
        auto models=read(data/"grid_drivers.npz");
        require(models.at("s2").values<float>({26,80,64}).size()==26*80*64);
        require(models.at("numbers").values<std::int64_t>({26})[25]==32);
        require(models.at("p0").values<double>({26,12,2,3}).size()==26*72);
        const auto gru=read(data/"grid_memory.npz");
        require(gru.at("inputs").text(15)=="roll" && gru.at("outputs").text(15)=="entry_speed");
        require(gru.at("window").scalar<std::int64_t>()==60);
        require(read(data/"grid_road.npz").at("spatial").shape==Shape{1260,6,16});
        const auto radio=read(data/"radio_clips.npz");
        require(radio.at("pcm").values<std::int16_t>().size()==3400960);
        require(read(data/"sigma_1989.npz").at("rgb").shape==Shape{1024,1536,3});
        models["test"]=Array::strings({3},{"Test","René","国旗 🏁"});
        models["scalar"]=Array::number(3.5);
        write(path,models);
        const auto loaded=read(path);
        require(loaded.at("test").text(2)=="国旗 🏁" && loaded.at("scalar").scalar<double>()==3.5);
        for (const auto& [key,array]:models) require(loaded.at(key).bytes==array.bytes);
        reject([&]{ (void)read(path,20); });
        reject([&]{ (void)loaded.at("p0").values<float>(); });
        reject([&]{ (void)loaded.at("s0").values<float>({26,80,64}); });
        { std::fstream f(path,std::ios::in|std::ios::out|std::ios::binary);
          f.seekp(180); f.put(char(92)); }
        reject([&]{ (void)read(path); });
        fs::remove(path);
        const Bytes fixed{203,72,205,201,201,7,0};
        require(inflate(fixed,5)==Bytes{'h','e','l','l','o'});
        reject([&]{ (void)inflate(fixed,4); });
        const Bytes stored{1,3,0,252,255,1,2,3};
        require(inflate(stored,3)==Bytes{1,2,3});
        reject([&]{ (void)inflate(std::span<const std::uint8_t>(stored).first(6),3); });
        if (argc>3) {
            const auto actor=read(argv[3]);
            require(actor.at("mean").count()==126 && actor.at("wi").shape==Shape{26,384,126});
            require(actor.at("numbers").values<std::int16_t>({26}).front()==7);
            write(path,actor);
            const auto copy=read(path);
            for (const auto& [key,array]:actor) {
                require(copy.at(key).bytes==array.bytes && copy.at(key).shape==array.shape &&
                        copy.at(key).dtype==array.dtype);
            }
            std::cout << "Verified all " << actor.size() << " five-lap actor arrays and shapes.\n";
        }
        std::cout << "Native DEFLATE, NPZ, asset, dtype, Unicode and corruption checks passed.\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n'; return 1;
    }
}
