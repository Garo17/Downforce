#pragma once

#include "json.hpp"
#include "race.hpp"

#include <cmath>
#include <cstdint>
#include <filesystem>
#include <map>
#include <memory>
#include <optional>
#include <span>

namespace df {

// Metres in the gameplay frame: east, south and up. Raster cells are 0.5 m square.
struct CircuitPoint {
    double x = 0, y = 0;

    CircuitPoint operator+(CircuitPoint point) const { return {x + point.x, y + point.y}; }
    CircuitPoint operator-(CircuitPoint point) const { return {x - point.x, y - point.y}; }
    CircuitPoint operator*(double factor) const { return {x * factor, y * factor}; }
    double dot(CircuitPoint point) const { return x * point.x + y * point.y; }
    double cross(CircuitPoint point) const { return x * point.y - y * point.x; }
    double length() const { return std::hypot(x, y); }
    CircuitPoint right() const { return {-y, x}; }
    friend bool operator==(CircuitPoint, CircuitPoint) = default;
};

struct CircuitCrossing { double fraction; bool forward; };

struct CircuitGate {
    CircuitPoint center, forward, a, b;
    std::optional<double> elevation;
    std::optional<CircuitCrossing> crossing(CircuitPoint from, CircuitPoint to) const;
};

struct CircuitDeck {
    CircuitPoint center, forward;
    double halfWidth = 0, halfDeck = 0, ramp = 0, height = 0, depth = 0;
    double extent() const { return halfDeck + ramp; }
    CircuitPoint local(double x, double y) const;
    CircuitPoint point(double along, double across) const;
    double elevation(double along) const;
};

struct CircuitKerb {
    std::size_t index;
    CircuitPoint center, forward;
    int side;
    CircuitPoint point(double along, double across) const;
    double rise(double x, double y) const;
};

struct CircuitSpawn { CircuitPoint center; double heading; };
struct PeriodCourse;

class Circuit {
public:
    static constexpr int cellsPerMetre = 2;
    static Circuit load(const std::filesystem::path& path, bool builtInAdelaide = false);

    std::filesystem::path path;
    std::string name;
    int columns = 0, rows = 0;
    double width = 0, height = 0, length = 0;
    bool reverse = false, adelaide = false;
    unsigned worksLevel = 0;
    std::optional<double> designHalfWidth, wallGap;
    std::optional<int> turns;
    std::vector<std::uint8_t> cells, groundCells, apron;
    std::map<std::string, std::vector<float>, std::less<>> layers;
    std::vector<CircuitPoint> route;
    std::vector<double> routeElevations;
    std::vector<CircuitGate> gates;
    std::vector<CircuitDeck> decks;
    std::vector<CircuitKerb> kerbs;
    std::optional<CircuitSpawn> spawn;
    std::vector<CircuitPoint> worksMarkers;
    // Survey data for the original 1989 routes. Reversing or relocating a
    // grid keeps its landscape but disables the signed pit itinerary.
    std::shared_ptr<const PeriodCourse> period;
    bool originalPeriod() const {
        return period && !reverse && !worksLevel && !route.empty() && route.front()==base_.front();
    }

    DrivingSurface surfaceAt(double x, double y, std::optional<double> reference = {}) const;
    bool racingSurfaceAt(double x, double y, std::optional<double> reference = {}) const;
    double heightAt(double x, double y) const;
    double drivingHeight(double x, double y, double reference) const;
    double gripAt(double x, double y) const;
    double bumpAt(double x, double y) const;
    double drainageAt(double x, double y) const;
    WheelRoad wheelRoad(double x, double y, std::optional<double> reference = {}) const;
    std::vector<CircuitPoint> wallsNear(double x, double y, double radius,
                                        std::optional<double> reference = {}) const;

    void setRoute(std::span<const CircuitPoint> points);
    void setStart(double x, double y, bool reversed = false);
    void prepareKerbs();
    bool suzuka() const;
    bool originalSuzuka() const { return suzuka() && !reverse && !route.empty() && route.front()==base_.front() && !worksLevel; }
    bool hasResponders() const { return adelaide || originalSuzuka(); }
    static std::array<double,2> suzukaWalls(int station);
    bool canBuildChicane() const;
    void prepareVenue(unsigned level = 0);
    std::vector<Node> nodes() const;
    std::string learningKey() const;
    std::string recordKey() const;
    std::optional<std::string> legacyLearningKey() const;
    bool matchesLearningKey(std::string_view recorded) const;
    std::span<const CircuitPoint> baseRoute() const { return base_; }
    std::span<const double> surveyHeight() const { return baseElevations_; }
    static const std::vector<std::array<double,2>>& adelaideWalls();

    // An edit can be stored alongside gameplay data and applied to the source again.
    Json edits() const;
    void applyEdits(const Json& document);

private:
    std::vector<std::uint8_t> pitSurface_;
    std::vector<CircuitPoint> base_, manual_;
    std::vector<double> baseElevations_;
    std::vector<std::array<double, 2>> timingWidths_;
    std::vector<std::size_t> routeOrder_;
    std::map<std::pair<int, int>, std::vector<std::size_t>> kerbBuckets_;

    void loadPainted();
    void loadDesigned(bool builtInAdelaide);
    void configureAdelaide();
    void configureSuzuka();
    void configurePeriod(std::shared_ptr<PeriodCourse> survey);
    void rerouteVenue(std::span<const CircuitPoint> points);
    void loadLayer(std::string_view name, float scale, float bias = 0);
    std::optional<std::size_t> cellIndex(double x, double y) const;
    std::optional<std::pair<double, bool>> deckContact(double x, double y, double reference) const;
    double layerAt(std::string_view name, double x, double y, double fallback) const;
    CircuitPoint direction(std::ptrdiff_t index) const;
    std::array<double, 2> routeWidths(std::size_t index, bool splitApron) const;
};

class CircuitLapTimer {
    friend struct legacy::Anchor;
public:
    enum class Event { none, start, lap, best, invalid };
    explicit CircuitLapTimer(const Circuit& circuit);
    Event step(CircuitPoint from, CircuitPoint to, double dt, std::optional<double> reference = {});

    double elapsed = 0;
    bool active = false, invalid = false, missedCheckpoint = false;
    std::optional<double> last, best;
    std::size_t laps = 0, nextGate = 0;
    std::string message;

private:
    friend class Race;
    // Retain two laps of interpolated gate passages. A larger gap is a lap
    // count. An untimed or invalid lap must never show a guessed interval.
    struct Passage {
        std::size_t gate=0;
        double at=-1, position=0;
    };
    std::vector<Passage> passages_;
    std::vector<double> validLaps_;
    std::optional<double> forwardLine_;
    double raceClock_=-1,progress_=0,travel_=0;
    std::vector<CircuitGate> gates_;
    std::vector<std::pair<std::size_t,CircuitGate>> pitGates_;
    Event start();
};

inline constexpr std::array<std::string_view, 12> circuitCalendar{
    "Goldstone", "Aleph_Park", "Farang", "Villa", "Clementine", "Sandwort", "Mozarelli",
    "Marin_Beach", "Azelia", "Del_Lago", "Mizuki", "Jasmine"
};

std::filesystem::path resolveCircuit(const std::filesystem::path& circuitsDirectory, std::string_view stem,
                                     const std::filesystem::path& optionalHome = {});
std::vector<std::filesystem::path> listCircuits(const std::filesystem::path& circuitsDirectory,
                                                const std::filesystem::path& optionalCustomDirectory = {});

struct CircuitDesignExport {
    Json report, geometry;
    std::string svg;
};

CircuitDesignExport exportCircuitDesign(const Json& specification, bool geometry, bool svg);
void saveCircuitDesign(const std::filesystem::path& path, const Json& specification);
void savePaintedCircuit(const std::filesystem::path& path, int columns, int rows,
                        std::span<const std::uint8_t> cells);

} // namespace df
