#include "rig_glb.hpp"
#define NOMINMAX
#include <windows.h>
#include <wincodec.h>
#include <wrl/client.h>

namespace df::rig {
namespace {
using Microsoft::WRL::ComPtr;
void good(HRESULT hr) { check(SUCCEEDED(hr),"Cannot convert the seated driver's embedded colour atlas."); }
struct Imaging {
    ComPtr<IWICImagingFactory> wic;
    HRESULT com=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    Imaging() {
        if (com!=RPC_E_CHANGED_MODE) good(com);
        const auto hr=CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&wic));
        if (FAILED(hr) && SUCCEEDED(com)) CoUninitialize();
        good(hr);
    }
    ~Imaging() {wic.Reset(); if (SUCCEEDED(com)) CoUninitialize();}
};
constexpr UINT w=1536,h=1024;
} // namespace

Bytes encodeTexture(const Array& rgb) {
    auto pixels=rgb.values<std::uint8_t>({h,w,3});
    Imaging service;
    ComPtr<IStream> memory;
    good(CreateStreamOnHGlobal(nullptr,TRUE,&memory));
    ComPtr<IWICBitmapEncoder> encoder;
    good(service.wic->CreateEncoder(GUID_ContainerFormatPng,nullptr,&encoder));
    good(encoder->Initialize(memory.Get(),WICBitmapEncoderNoCache));
    ComPtr<IWICBitmapFrameEncode> frame;
    good(encoder->CreateNewFrame(&frame,nullptr));
    good(frame->Initialize(nullptr));
    good(frame->SetSize(w,h));
    WICPixelFormatGUID format=GUID_WICPixelFormat24bppBGR;
    good(frame->SetPixelFormat(&format));
    check(format==GUID_WICPixelFormat24bppBGR,"Unsupported colour layout for the driver texture.");
    for (std::size_t i=0;i<pixels.size();i+=3) std::swap(pixels[i],pixels[i+2]);
    good(frame->WritePixels(h,w*3,w*h*3,pixels.data()));
    good(frame->Commit());
    good(encoder->Commit());
    STATSTG status{};
    good(memory->Stat(&status,STATFLAG_NONAME));
    check(status.cbSize.QuadPart && status.cbSize.QuadPart<16u<<20,"Invalid texture length.");
    Bytes image(status.cbSize.LowPart);
    good(memory->Seek({},STREAM_SEEK_SET,nullptr));
    ULONG read=0;
    good(memory->Read(image.data(),static_cast<ULONG>(image.size()),&read));
    check(read==image.size(),"Incomplete embedded texture.");
    return image;
}
Array decodeTexture(std::span<const std::uint8_t> png) {
    check(png.size()>=33 && png.size()<16u<<20 && !std::memcmp(png.data(),"\x89PNG\r\n\x1a\n",8),
          "The embedded atlas is not a PNG.");
    Imaging service;
    ComPtr<IWICStream> stream;
    good(service.wic->CreateStream(&stream));
    good(stream->InitializeFromMemory(const_cast<BYTE*>(png.data()),static_cast<DWORD>(png.size())));
    ComPtr<IWICBitmapDecoder> decoder;
    good(service.wic->CreateDecoderFromStream(stream.Get(),nullptr,WICDecodeMetadataCacheOnDemand,&decoder));
    ComPtr<IWICBitmapFrameDecode> frame;
    good(decoder->GetFrame(0,&frame));
    UINT width=0,height=0;
    good(frame->GetSize(&width,&height));
    check(width==w && height==h,"The driver atlas must be 1536 by 1024 pixels.");
    ComPtr<IWICFormatConverter> converter;
    good(service.wic->CreateFormatConverter(&converter));
    good(converter->Initialize(frame.Get(),GUID_WICPixelFormat24bppRGB,WICBitmapDitherTypeNone,
                               nullptr,0,WICBitmapPaletteTypeCustom));
    Bytes result(w*h*3);
    good(converter->CopyPixels(nullptr,w*3,w*h*3,result.data()));
    return Array::make<std::uint8_t>({h,w,3},result);
}
} // namespace df::rig
