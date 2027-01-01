#include "json.hpp"

#include <algorithm>
#include <atomic>
#include <charconv>
#include <cmath>
#include <fstream>
#include <system_error>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <cerrno>
#include <cstdlib>
#include <unistd.h>
#endif

namespace df {
namespace {

constexpr int depthLimit = 256;
constexpr char hexadecimal[] = "0123456789abcdef";

// Return the encoded width, rejecting overlong encodings, surrogates and
// codepoints outside Unicode. The caller handles ASCII and string escapes.
std::size_t utf8Width(std::string_view text, std::size_t i)
{
    const auto byte = [&](std::size_t offset) { return static_cast<unsigned char>(text[i + offset]); };
    const auto first = byte(0);
    if (first < 0x80) return 1;
    std::size_t width = 0;
    if (first >= 0xc2 && first <= 0xdf) width = 2;
    if (first >= 0xe0 && first <= 0xef) width = 3;
    if (first >= 0xf0 && first <= 0xf4) width = 4;
    if (!width || width > text.size() - i) return 0;
    for (std::size_t j = 1; j < width; ++j) {
        if ((byte(j) & 0xc0) != 0x80) return 0;
    }
    if ((first == 0xe0 && byte(1) < 0xa0) || (first == 0xed && byte(1) > 0x9f)
        || (first == 0xf0 && byte(1) < 0x90) || (first == 0xf4 && byte(1) > 0x8f)) return 0;
    return width;
}

void appendUtf8(std::string& text, unsigned code)
{
    if (code < 0x80) text += static_cast<char>(code);
    else if (code < 0x800) {
        text += static_cast<char>(0xc0 | (code >> 6));
        text += static_cast<char>(0x80 | (code & 0x3f));
    } else if (code < 0x10000) {
        text += static_cast<char>(0xe0 | (code >> 12));
        text += static_cast<char>(0x80 | ((code >> 6) & 0x3f));
        text += static_cast<char>(0x80 | (code & 0x3f));
    } else {
        text += static_cast<char>(0xf0 | (code >> 18));
        text += static_cast<char>(0x80 | ((code >> 12) & 0x3f));
        text += static_cast<char>(0x80 | ((code >> 6) & 0x3f));
        text += static_cast<char>(0x80 | (code & 0x3f));
    }
}

struct Parser {
    std::string_view input;
    std::size_t i = 0;

    [[noreturn]] void fail(const char* note) const {
        throw std::runtime_error("JSON byte " + std::to_string(i + 1) + ": " + note);
    }
    char peek() const { return i < input.size() ? input[i] : '\0'; }
    bool take(char character) {
        if (i == input.size() || input[i] != character) return false;
        ++i;
        return true;
    }
    void expect(char character) {
        if (!take(character)) throw std::runtime_error("JSON byte " + std::to_string(i + 1) + ": expected '" + character + "'");
    }
    void whitespace() {
        while (peek() == ' ' || peek() == '\n' || peek() == '\r' || peek() == '\t') ++i;
    }
    Json literal(std::string_view token, Json value) {
        if (input.substr(i, token.size()) != token) fail("invalid literal");
        i += token.size();
        return value;
    }
    unsigned escapedCodepoint() {
        unsigned code = 0;
        for (int digit = 0; digit < 4; ++digit) {
            const char h = peek();
            code *= 16;
            if (h >= '0' && h <= '9') code += unsigned(h - '0');
            else if (h >= 'a' && h <= 'f') code += unsigned(h - 'a' + 10);
            else if (h >= 'A' && h <= 'F') code += unsigned(h - 'A' + 10);
            else fail("expected four hexadecimal digits for Unicode escape");
            ++i;
        }
        return code;
    }
    std::string string() {
        expect('"');
        std::string value;
        while (i < input.size()) {
            if (take('"')) return value;
            if (take('\\')) {
                if (i == input.size()) fail("unterminated string escape");
                switch (input[i++]) {
                case '"': value += '"'; break;
                case '\\': value += '\\'; break;
                case '/': value += '/'; break;
                case 'b': value += '\b'; break;
                case 'f': value += '\f'; break;
                case 'n': value += '\n'; break;
                case 'r': value += '\r'; break;
                case 't': value += '\t'; break;
                case 'u': {
                    auto code = escapedCodepoint();
                    if (code >= 0xd800 && code <= 0xdbff) {
                        if (!take('\\') || !take('u')) fail("expected a UTF-16 low surrogate");
                        const auto low = escapedCodepoint();
                        if (low < 0xdc00 || low > 0xdfff) fail("invalid UTF-16 low surrogate");
                        code = 0x10000 + ((code - 0xd800) << 10) + low - 0xdc00;
                    } else if (code >= 0xdc00 && code <= 0xdfff) fail("unpaired UTF-16 low surrogate");
                    appendUtf8(value, code);
                    break;
                }
                default: fail("invalid string escape");
                }
                continue;
            }
            if (static_cast<unsigned char>(peek()) < 0x20) fail("unescaped control character");
            const auto width = utf8Width(input, i);
            if (!width) fail("invalid UTF-8");
            value += input.substr(i, width);
            i += width;
        }
        fail("unterminated string");
    }
    void digits() {
        const auto start = i;
        while (peek() >= '0' && peek() <= '9') ++i;
        if (i == start) fail("expected digit");
    }
    Json number() {
        const auto start = i;
        const bool negative = take('-');
        if (!take('0')) digits();
        bool floating = take('.');
        if (floating) digits();
        if (take('e') || take('E')) {
            floating = true;
            if (!take('+')) take('-');
            digits();
        }
        const auto first = input.data() + start;
        const auto last = input.data() + i;
        if (!floating && negative) {
            std::int64_t value{};
            if (std::from_chars(first, last, value).ec == std::errc{}) return value;
        } else if (!floating) {
            std::uint64_t value{};
            if (std::from_chars(first, last, value).ec == std::errc{}) return value;
        } else {
            double value{};
            if (std::from_chars(first, last, value, std::chars_format::general).ec == std::errc{}) return value;
        }
        fail("number outside supported range");
    }
    Json node(int depth = 0) {
        if (depth > depthLimit) fail("nesting limit exceeded");
        whitespace();
        switch (peek()) {
        case '"': return string();
        case 'n': return literal("null", nullptr);
        case 't': return literal("true", true);
        case 'f': return literal("false", false);
        case '[': {
            ++i;
            Json::Array values;
            whitespace();
            if (take(']')) return values;
            do {
                values.push_back(node(depth + 1));
                whitespace();
            } while (take(','));
            expect(']');
            return values;
        }
        case '{': {
            ++i;
            Json::Object values;
            whitespace();
            if (take('}')) return values;
            do {
                whitespace();
                auto key = string();
                whitespace();
                expect(':');
                auto value = node(depth + 1);
                if (!values.emplace(std::move(key), std::move(value)).second) fail("duplicate object key");
                whitespace();
            } while (take(','));
            expect('}');
            return values;
        }
        default:
            if (peek() == '-' || (peek() >= '0' && peek() <= '9')) return number();
            fail("expected a JSON value");
        }
    }
};

void writeString(std::string& out, std::string_view value)
{
    out += '"';
    for (std::size_t i = 0; i < value.size();) {
        const auto byte = static_cast<unsigned char>(value[i]);
        switch (byte) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\b': out += "\\b"; break;
        case '\f': out += "\\f"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (byte < 0x20) {
                out += "\\u00";
                out += hexadecimal[byte >> 4];
                out += hexadecimal[byte & 15];
            } else {
                const auto width = utf8Width(value, i);
                if (!width) throw std::runtime_error("Cannot serialize invalid UTF-8 as JSON");
                out += value.substr(i, width);
                i += width;
                continue;
            }
        }
        ++i;
    }
    out += '"';
}

void writeNode(std::string& out, const Json& node, int indent, int depth)
{
    if (depth > depthLimit) throw std::runtime_error("JSON nesting limit exceeded");
    const auto line = [&](int level) {
        if (indent >= 0) {
            out += '\n';
            out.append(static_cast<std::size_t>(level * indent), ' ');
        }
    };
    if (node.is_null()) out += "null";
    else if (node.is_bool()) out += node.as_bool() ? "true" : "false";
    else if (node.is_number()) {
        char buffer[64];
        std::to_chars_result encoded;
        if (node.is_integer()) {
            try { encoded = std::to_chars(buffer, buffer + sizeof(buffer), node.as_integer()); }
            catch (const std::runtime_error&) { encoded = std::to_chars(buffer, buffer + sizeof(buffer), node.as_unsigned()); }
        } else encoded = std::to_chars(buffer, buffer + sizeof(buffer), node.as_number());
        const std::string_view token(buffer, static_cast<std::size_t>(encoded.ptr - buffer));
        out += token;
        if (!node.is_integer() && token.find_first_of(".eE") == token.npos) out += ".0";
    } else if (node.is_string()) writeString(out, node.as_string());
    else if (node.is_array()) {
        out += '[';
        bool first = true;
        for (const auto& value : node.as_array()) {
            if (!first) out += ',';
            first = false;
            line(depth + 1);
            writeNode(out, value, indent, depth + 1);
        }
        if (!first) line(depth);
        out += ']';
    } else {
        out += '{';
        bool first = true;
        for (const auto& [key, value] : node.as_object()) {
            if (!first) out += ',';
            first = false;
            line(depth + 1);
            writeString(out, key);
            out += ':';
            if (indent >= 0) out += ' ';
            writeNode(out, value, indent, depth + 1);
        }
        if (!first) line(depth);
        out += '}';
    }
}

std::string pathText(const std::filesystem::path& path)
{
    const auto utf8 = path.u8string();
    return {utf8.begin(), utf8.end()};
}

} // namespace

Json::Json(double value) : data_(value)
{
    if (!std::isfinite(value)) throw std::runtime_error("JSON requires finite numbers");
}

std::int64_t Json::as_integer() const
{
    return require<std::int64_t>("signed integer");
}

std::uint64_t Json::as_unsigned() const
{
    if (const auto* signedValue = std::get_if<std::int64_t>(&data_)) {
        if (*signedValue >= 0) return static_cast<std::uint64_t>(*signedValue);
        throw std::runtime_error("Expected nonnegative JSON integer");
    }
    return require<std::uint64_t>("unsigned integer");
}

double Json::as_number() const
{
    if (const auto* signedValue = std::get_if<std::int64_t>(&data_)) return static_cast<double>(*signedValue);
    if (const auto* unsignedValue = std::get_if<std::uint64_t>(&data_)) return static_cast<double>(*unsignedValue);
    return require<double>("number");
}

std::size_t Json::size() const
{
    if (is_array()) return as_array().size();
    if (is_object()) return as_object().size();
    return is_null() ? 0 : 1;
}

const Json* Json::find(std::string_view key) const
{
    if (!is_object()) return nullptr;
    const auto& values = as_object();
    const auto entry = values.find(key);
    return entry == values.end() ? nullptr : &entry->second;
}

Json* Json::find(std::string_view key)
{
    return const_cast<Json*>(std::as_const(*this).find(key));
}

const Json& Json::at(std::string_view key) const
{
    if (const auto* item = find(key)) return *item;
    throw std::out_of_range("Missing JSON field " + std::string(key));
}

Json& Json::at(std::string_view key)
{
    return const_cast<Json&>(std::as_const(*this).at(key));
}

Json& Json::operator[](std::string_view key)
{
    if (is_null()) data_ = Object{};
    return as_object().try_emplace(std::string(key)).first->second;
}

void Json::push_back(Json value)
{
    if (is_null()) data_ = Array{};
    as_array().push_back(std::move(value));
}

Json Json::parse(std::string_view utf8)
{
    if (utf8.starts_with("\xef\xbb\xbf")) utf8.remove_prefix(3);
    Parser parser{utf8};
    auto document = parser.node();
    parser.whitespace();
    if (parser.i != utf8.size()) parser.fail("trailing data");
    return document;
}

std::string Json::dump(int indent) const
{
    if (indent < -1 || indent > 32) throw std::runtime_error("Invalid JSON indent width");
    std::string text;
    writeNode(text, *this, indent, 0);
    return text;
}

Json read_json(const std::filesystem::path& path, std::size_t maxBytes)
{
#ifdef _WIN32
    struct Reader {
        HANDLE file;
        ~Reader() { if (file != INVALID_HANDLE_VALUE) CloseHandle(file); }
    } reader{CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE,
                         nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL | FILE_FLAG_SEQUENTIAL_SCAN, nullptr)};
    LARGE_INTEGER length{};
    if (reader.file == INVALID_HANDLE_VALUE || !GetFileSizeEx(reader.file, &length) || length.QuadPart < 0
        || static_cast<std::uintmax_t>(length.QuadPart) > maxBytes) {
        throw std::runtime_error("Cannot read JSON file within its size limit: " + pathText(path));
    }
    std::string bytes(static_cast<std::size_t>(length.QuadPart), '\0');
    for (std::size_t start = 0; start < bytes.size();) {
        const DWORD part = static_cast<DWORD>(std::min<std::size_t>(bytes.size() - start, 16u << 20));
        DWORD read{};
        if (!ReadFile(reader.file, bytes.data() + start, part, &read, nullptr) || read != part) {
            throw std::runtime_error("Cannot read JSON file: " + pathText(path));
        }
        start += read;
    }
#else
    std::ifstream stream(path, std::ios::binary | std::ios::ate);
    const auto end = stream.tellg();
    if (!stream || end < 0 || static_cast<std::uintmax_t>(end) > maxBytes) {
        throw std::runtime_error("Cannot read JSON file within its size limit: " + pathText(path));
    }
    std::string bytes(static_cast<std::size_t>(end), '\0');
    stream.seekg(0);
    if (!stream.read(bytes.data(), static_cast<std::streamsize>(bytes.size()))) {
        throw std::runtime_error("Cannot read JSON file: " + pathText(path));
    }
#endif
    return Json::parse(bytes);
}

void write_json_atomic(const std::filesystem::path& path, const Json& document, int indent)
{
    auto bytes = document.dump(indent);
    bytes += '\n';
    write_file_atomic(path, bytes);
}

void write_file_atomic(const std::filesystem::path& path, std::string_view bytes)
{
    if (!path.parent_path().empty()) std::filesystem::create_directories(path.parent_path());
#ifdef _WIN32
    static std::atomic<unsigned long> sequence{0};
    std::filesystem::path temporary;
    HANDLE file = INVALID_HANDLE_VALUE;
    do {
        temporary = path;
        temporary += L"." + std::to_wstring(GetCurrentProcessId()) + L"." + std::to_wstring(sequence++) + L".tmp";
        file = CreateFileW(temporary.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file == INVALID_HANDLE_VALUE && GetLastError() != ERROR_FILE_EXISTS) {
            throw std::system_error(static_cast<int>(GetLastError()), std::system_category(), "Opening JSON staging file");
        }
    } while (file == INVALID_HANDLE_VALUE);
    try {
        for (std::size_t start = 0; start < bytes.size();) {
            const DWORD part = static_cast<DWORD>(std::min<std::size_t>(bytes.size() - start, 16u << 20));
            DWORD written{};
            if (!WriteFile(file, bytes.data() + start, part, &written, nullptr) || written != part) {
                throw std::system_error(static_cast<int>(GetLastError()), std::system_category(), "Writing JSON staging file");
            }
            start += written;
        }
        if (!FlushFileBuffers(file)) throw std::system_error(static_cast<int>(GetLastError()), std::system_category(), "Flushing JSON staging file");
        CloseHandle(file);
        file = INVALID_HANDLE_VALUE;
        for (unsigned attempt = 0;; ++attempt) {
            if (MoveFileExW(temporary.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) break;
            const auto error = GetLastError();
            if (attempt == 9 || (error != ERROR_SHARING_VIOLATION && error != ERROR_ACCESS_DENIED)) {
                throw std::system_error(static_cast<int>(error), std::system_category(), "Replacing file");
            }
            Sleep(5 * (attempt + 1));
        }
    } catch (...) {
        if (file != INVALID_HANDLE_VALUE) CloseHandle(file);
        DeleteFileW(temporary.c_str());
        throw;
    }
#else
    auto temporary = path.string() + ".XXXXXX";
    int file = mkstemp(temporary.data());
    if (file == -1) throw std::system_error(errno, std::generic_category(), "Opening JSON staging file");
    try {
        for (std::size_t start = 0; start < bytes.size();) {
            const auto written = write(file, bytes.data() + start, bytes.size() - start);
            if (written < 0 && errno == EINTR) continue;
            if (written <= 0) throw std::system_error(errno, std::generic_category(), "Writing JSON staging file");
            start += static_cast<std::size_t>(written);
        }
        if (fsync(file) != 0) throw std::system_error(errno, std::generic_category(), "Flushing JSON staging file");
        const auto closed = close(file);
        file = -1;
        if (closed != 0) throw std::system_error(errno, std::generic_category(), "Closing JSON staging file");
        std::filesystem::rename(temporary, path);
    } catch (...) {
        if (file != -1) close(file);
        unlink(temporary.c_str());
        throw;
    }
#endif
}

} // namespace df
