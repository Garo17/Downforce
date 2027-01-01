#include "random_stream.hpp"
#include <algorithm>
#include <vector>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <bcrypt.h>
#pragma comment(lib, "bcrypt.lib")
#else
#include <openssl/sha.h>
#endif

namespace df {

RandomStream::RandomStream(std::uint64_t value)
{
    const std::array words{std::uint32_t(value),std::uint32_t(value>>32)};
    initialize(std::span(words).first(words[1] ? 2 : 1));
}

RandomStream::RandomStream(std::string_view text)
{
    if (text.size()>1048576) throw std::invalid_argument("Random seed too long.");
    std::array<unsigned char,64> hash{};
    const auto* data=reinterpret_cast<const unsigned char*>(text.data());
#ifdef _WIN32
    struct Provider {
        BCRYPT_ALG_HANDLE handle=nullptr;
        Provider() {
            if (BCryptOpenAlgorithmProvider(&handle,BCRYPT_SHA512_ALGORITHM,nullptr,0)<0)
                throw std::runtime_error("Cannot open the system SHA-512 provider.");
        }
        ~Provider() { BCryptCloseAlgorithmProvider(handle,0); }
    };
    static Provider provider;
    if (BCryptHash(provider.handle,nullptr,0,const_cast<unsigned char*>(data),ULONG(text.size()),
                   hash.data(),ULONG(hash.size()))<0)
        throw std::runtime_error("Could not initialize the random stream.");
#else
    if (!SHA512(data,text.size(),hash.data())) throw std::runtime_error("Could not initialize the random stream.");
#endif
    // String seeds are the original bytes followed by their digest, interpreted
    // as a big-endian integer. The generator consumes its low 32 bits first.
    std::vector<std::uint32_t> seed((text.size()+hash.size()+3)/4);
    for (std::size_t i=0;i<hash.size()+text.size();++i) {
        const auto b=i<hash.size() ? hash[hash.size()-1-i] : data[text.size()+hash.size()-1-i];
        seed[i/4]|=std::uint32_t(b)<<(8*(i%4));
    }
    while (seed.size()>1 && !seed.back()) seed.pop_back();
    initialize(seed);
}

void RandomStream::initialize(std::span<const std::uint32_t> key)
{
    state_[0]=19650218;
    for (unsigned i=1;i<state_.size();++i)
        state_[i]=1812433253u*(state_[i-1]^(state_[i-1]>>30))+i;
    unsigned i=1,j=0;
    const auto next=[&] {
        if (++i==state_.size()) { state_[0]=state_.back(); i=1; }
    };
    for (std::size_t k=std::max(state_.size(),key.size());k;--k) {
        state_[i]=(state_[i]^((state_[i-1]^(state_[i-1]>>30))*1664525u))+key[j]+j;
        next();
        if (++j==key.size()) j=0;
    }
    for (std::size_t k=1;k<state_.size();++k) {
        state_[i]=(state_[i]^((state_[i-1]^(state_[i-1]>>30))*1566083941u))-i;
        next();
    }
    state_[0]=0x80000000u;
}

std::uint32_t RandomStream::word()
{
    if (at_==624) {
        for (unsigned i=0;i<624;++i) {
            const auto bits=(state_[i]&0x80000000u)|(state_[(i+1)%624]&0x7fffffffu);
            state_[i]=state_[(i+397)%624]^(bits>>1)^((bits&1) ? 0x9908b0dfu : 0);
        }
        at_=0;
    }
    auto x=state_[at_++];
    x^=x>>11;
    x^=(x<<7)&0x9d2c5680u;
    x^=(x<<15)&0xefc60000u;
    return x^(x>>18);
}
} // namespace df
