#include "gl.hpp"
#include "capture.hpp"
#include "json.hpp"
#include <algorithm>
#include <fstream>
#include <wincodec.h>
#include <wrl/client.h>
namespace df::desktop {
namespace {
using Microsoft::WRL::ComPtr;
void check(HRESULT hr) {
    if (FAILED(hr)) throw std::runtime_error("Windows could not encode the game frame.");
}
struct Apartment {
    HRESULT result=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    Apartment() {if (result!=RPC_E_CHANGED_MODE) check(result);}
    ~Apartment() {if (SUCCEEDED(result)) CoUninitialize();}
};
void write(const std::filesystem::path& filename,std::vector<BYTE> rgb,int w,int h,bool invert) {
    if (invert) for (int y=0;y<h/2;++y)
        std::swap_ranges(rgb.begin()+y*w*3,rgb.begin()+(y+1)*w*3,rgb.begin()+(h-y-1)*w*3);
    for (size_t i=0;i<rgb.size();i+=3) std::swap(rgb[i],rgb[i+2]);
    auto [min,max]=std::minmax_element(rgb.begin(),rgb.end());
    if (*max-*min<65) throw std::runtime_error("Unexpectedly blank game capture.");
    Apartment apartment;
    ComPtr<IWICImagingFactory> factory;
    check(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(factory.GetAddressOf())));
    ComPtr<IStream> stream;
    check(CreateStreamOnHGlobal(nullptr,TRUE,&stream));
    ComPtr<IWICBitmapEncoder> encoder;
    check(factory->CreateEncoder(GUID_ContainerFormatPng,nullptr,&encoder));
    check(encoder->Initialize(stream.Get(),WICBitmapEncoderNoCache));
    ComPtr<IWICBitmapFrameEncode> frame;
    check(encoder->CreateNewFrame(&frame,nullptr));
    check(frame->Initialize(nullptr));
    check(frame->SetSize(w,h));
    auto pixelformat=GUID_WICPixelFormat24bppBGR;
    check(frame->SetPixelFormat(&pixelformat));
    if (pixelformat!=GUID_WICPixelFormat24bppBGR) throw std::runtime_error("Invalid frame format.");
    check(frame->WritePixels(h,w*3,UINT(rgb.size()),rgb.data()));
    check(frame->Commit());check(encoder->Commit());
    STATSTG stat{};check(stream->Stat(&stat,STATFLAG_NONAME));
    check(stream->Seek({},STREAM_SEEK_SET,nullptr));
    std::string data(std::size_t(stat.cbSize.QuadPart),'\0');
    ULONG count=0;
    check(stream->Read(data.data(),ULONG(data.size()),&count));
    if (count!=data.size()) throw std::runtime_error("Incomplete game capture.");
    write_file_atomic(filename,data);
}
}
void capturePng(const std::filesystem::path& path,int w,int h) {
    std::vector<BYTE> data(size_t(w)*h*3);
    glReadBuffer(GL_BACK);glPixelStorei(GL_PACK_ALIGNMENT,1);
    glReadPixels(0,0,w,h,GL_RGB,GL_UNSIGNED_BYTE,data.data());
    glPixelStorei(GL_PACK_ALIGNMENT,4);
    gl::check("Game capture");
    write(path,std::move(data),w,h,true);
}
void capturePng(const std::filesystem::path& path,int w,int h,std::span<const std::uint32_t> pixels) {
    if (w<1 || h<1 || pixels.size()!=std::size_t(w)*h) throw std::runtime_error("Invalid software frame size.");
    std::vector<BYTE> rgb;
    rgb.reserve(3*pixels.size());
    for (const auto colour:pixels) {
        rgb.push_back(BYTE(colour>>16));
        rgb.push_back(BYTE(colour>>8));
        rgb.push_back(BYTE(colour));
    }
    write(path,std::move(rgb),w,h,false);
}
void convertPpm(const std::filesystem::path& source,const std::filesystem::path& dest) {
    std::ifstream in(source,std::ios::binary);
    std::string tag;
    int w=0,h=0,size=0;
    if (!(in>>tag>>w>>h>>size) || tag!="P6" || w<1 || h<1 || w>8192 || h>8192 || size!=255 || in.get()!='\n')
        throw std::runtime_error("Invalid reference capture.");
    std::vector<BYTE> data(size_t(w)*h*3);
    if (!in.read(reinterpret_cast<char*>(data.data()),std::streamsize(data.size()))) throw std::runtime_error("Truncated reference.");
    write(dest,std::move(data),w,h,false);
}
} // namespace df::desktop
