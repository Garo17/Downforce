#include "legacy_envelope.hpp"
#include "academy_internal.hpp"
#include <charconv>

namespace df::legacy::detail {
namespace {
void require(bool okay) {
    if (!okay) throw std::runtime_error("The original unattended session checksum is invalid.");
}
void escaped(std::string& result,unsigned code) {
    constexpr std::string_view digits="0123456789abcdef";
    result+="\\u";
    for (unsigned shift:{12,8,4,0}) result+=digits[(code>>shift)&15];
}
void appendAscii(std::string& result,std::string_view utf8) {
    for (std::size_t offset=0;offset<utf8.size();) {
        const auto lead=static_cast<unsigned char>(utf8[offset++]);
        if (lead<127) {
            result+=char(lead);
            continue;
        }
        if (lead==127) {
            escaped(result,lead);
            continue;
        }
        const unsigned extra=lead<0xe0 ? 1 : lead<0xf0 ? 2 : 3;
        require(offset+extra<=utf8.size());
        unsigned code=lead&((1u<<(6-extra))-1);
        for (unsigned i=0;i<extra;++i) code=(code<<6)|(static_cast<unsigned char>(utf8[offset++])&63);
        if (code<=0xffff) escaped(result,code);
        else {
            code-=0x10000;
            escaped(result,0xd800+(code>>10));
            escaped(result,0xdc00+(code&1023));
        }
    }
}
void number(std::string& result,double value) {
    char buffer[64];
    const auto encoded=std::to_chars(buffer,buffer+sizeof(buffer),value,std::chars_format::scientific);
    require(encoded.ec==std::errc{});
    const auto mantissa=std::string_view(buffer,encoded.ptr);
    const auto marker=mantissa.find('e');
    require(marker!=mantissa.npos && marker+2<mantissa.size());
    const auto suffix=mantissa.substr(marker+2);
    int exponent=0;
    require(std::from_chars(suffix.data(),suffix.data()+suffix.size(),exponent).ec==std::errc{});
    if (mantissa[marker+1]=='-') exponent=-exponent;
    if (exponent<-4 || exponent>=16) {
        result+=mantissa;
        return;
    }
    auto digits=std::string(mantissa.substr(0,marker));
    if (digits[0]=='-') {
        result+='-';
        digits.erase(0,1);
    }
    const auto dot=digits.find('.');
    if (dot!=digits.npos) digits.erase(dot,1);
    const auto point=exponent+1;
    if (point<=0) {
        result+="0.";
        result.append(static_cast<std::size_t>(-point),'0');
        result+=digits;
    } else if (point>=int(digits.size())) {
        result+=digits;
        result.append(static_cast<std::size_t>(point)-digits.size(),'0');
        result+=".0";
    } else {
        result+=digits.substr(0,point);
        result+='.';
        result+=digits.substr(point);
    }
}
void append(std::string& result,const Json& node) {
    if (node.is_number() && !node.is_integer()) {
        number(result,node.as_number());
    } else if (node.is_string()) {
        appendAscii(result,node.dump());
    } else if (node.is_array()) {
        result+='[';
        const auto& values=node.as_array();
        for (const auto& value:values) {
            if (&value!=&values.front()) result+=',';
            append(result,value);
        }
        result+=']';
    } else if (node.is_object()) {
        result+='{';
        bool first=true;
        for (const auto& [key,value]:node.as_object()) {
            if (!first) result+=',';
            first=false;
            appendAscii(result,Json(key).dump());
            result+=':';
            append(result,value);
        }
        result+='}';
    } else {
        result+=node.dump();
    }
}
} // namespace

const Json& delegated(const Json& envelope) {
    require(envelope.is_object() && envelope.size()==2);
    const auto& state=envelope["state"];
    const auto& checksum=envelope["check"].as_string();
    require(state.is_object() && checksum.size()==64);
    require(unattendedChecksum(state)==checksum);
    return state;
}

std::string unattendedChecksum(const Json& state) {
    std::string bytes;
    append(bytes,state);
    return academy::hashBytes(bytes);
}

std::string floatText(double value) {
    std::string result;
    number(result,value);
    return result;
}
} // namespace df::legacy::detail
