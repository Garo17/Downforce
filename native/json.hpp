#pragma once

#include <concepts>
#include <cstdint>
#include <filesystem>
#include <limits>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <variant>
#include <vector>

namespace df {

class Json {
public:
    using Array = std::vector<Json>;
    using Object = std::map<std::string, Json, std::less<>>;

    Json() = default;
    Json(std::nullptr_t) {}
    Json(bool value) : data_(value) {}
    template<std::integral T> requires (!std::same_as<T, bool>)
    Json(T value) {
        if constexpr (std::unsigned_integral<T>) {
            if (std::uint64_t(value) > std::uint64_t(std::numeric_limits<std::int64_t>::max())) {
                data_ = std::uint64_t(value);
                return;
            }
        }
        data_ = std::int64_t(value);
    }
    Json(double value);
    Json(const char* value) : Json(std::string_view(value)) {}
    Json(std::string_view value) : data_(std::string(value)) {}
    Json(std::string value) : data_(std::move(value)) {}
    Json(Array value) : data_(std::move(value)) {}
    Json(Object value) : data_(std::move(value)) {}

    static Json array(Array values = {}) { return values; }
    static Json object(Object values = {}) { return values; }
    static Json parse(std::string_view utf8);
    std::string dump(int indent = -1) const;

    bool is_null() const { return holds<std::monostate>(); }
    bool is_bool() const { return holds<bool>(); }
    bool is_integer() const { return holds<std::int64_t>() || holds<std::uint64_t>(); }
    bool is_number() const { return is_integer() || holds<double>(); }
    bool is_string() const { return holds<std::string>(); }
    bool is_array() const { return holds<Array>(); }
    bool is_object() const { return holds<Object>(); }

    bool as_bool() const { return require<bool>("boolean"); }
    std::int64_t as_integer() const;
    std::uint64_t as_unsigned() const;
    double as_number() const;
    const std::string& as_string() const { return require<std::string>("string"); }
    const Array& as_array() const { return require<Array>("array"); }
    Array& as_array() { return require<Array>("array"); }
    const Object& as_object() const { return require<Object>("object"); }
    Object& as_object() { return require<Object>("object"); }

    std::size_t size() const;
    bool empty() const { return size() == 0; }
    bool contains(std::string_view key) const { return find(key) != nullptr; }
    const Json* find(std::string_view key) const;
    Json* find(std::string_view key);
    const Json& at(std::string_view key) const;
    Json& at(std::string_view key);
    const Json& at(std::size_t index) const { return as_array().at(index); }
    Json& at(std::size_t index) { return as_array().at(index); }
    const Json& operator[](std::string_view key) const { return at(key); }
    Json& operator[](std::string_view key);
    const Json& operator[](std::size_t index) const { return at(index); }
    Json& operator[](std::size_t index) { return at(index); }
    void push_back(Json value);

    template<class T> T get() const {
        if constexpr (std::same_as<T, Json>) return *this;
        else if constexpr (std::same_as<T, bool>) return as_bool();
        else if constexpr (std::signed_integral<T>) {
            const auto integer = as_integer();
            if (integer < std::numeric_limits<T>::min() || integer > std::numeric_limits<T>::max()) {
                throw std::runtime_error("JSON integer outside requested range");
            }
            return static_cast<T>(integer);
        } else if constexpr (std::unsigned_integral<T>) {
            const auto integer = as_unsigned();
            if (integer > std::numeric_limits<T>::max()) {
                throw std::runtime_error("JSON integer outside requested range");
            }
            return static_cast<T>(integer);
        } else if constexpr (std::floating_point<T>) {
            const auto number = as_number();
            if (number < std::numeric_limits<T>::lowest() || number > std::numeric_limits<T>::max()) {
                throw std::runtime_error("JSON number outside requested range");
            }
            return static_cast<T>(number);
        } else if constexpr (std::same_as<T, std::string> || std::same_as<T, std::string_view>) return as_string();
        else if constexpr (std::same_as<T, Array>) return as_array();
        else if constexpr (std::same_as<T, Object>) return as_object();
        else static_assert(!sizeof(T), "Unsupported Json::get type");
    }
    template<class T> T value(std::string_view key, T fallback) const {
        if (const auto* item = find(key)) return item->get<T>();
        return fallback;
    }
    std::string value(std::string_view key, const char* fallback) const {
        return value(key, std::string(fallback));
    }

    friend bool operator==(const Json&, const Json&) = default;

private:
    std::variant<std::monostate, bool, std::int64_t, std::uint64_t, double, std::string, Array, Object> data_;

    template<class T> bool holds() const { return std::holds_alternative<T>(data_); }
    template<class T> const T& require(const char* type) const {
        if (const auto* item = std::get_if<T>(&data_)) return *item;
        throw std::runtime_error(std::string("Expected JSON ") + type);
    }
    template<class T> T& require(const char* type) {
        if (auto* item = std::get_if<T>(&data_)) return *item;
        throw std::runtime_error(std::string("Expected JSON ") + type);
    }
};

Json read_json(const std::filesystem::path& path, std::size_t maxBytes = 256u << 20);
void write_file_atomic(const std::filesystem::path& path, std::string_view bytes);
void write_json_atomic(const std::filesystem::path& path, const Json& document, int indent = 2);

} // namespace df
