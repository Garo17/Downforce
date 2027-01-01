#include "pilot_cuda.hpp"
#include "pilot_cuda_layout.hpp"

#include <bit>
#include <functional>
#include <numeric>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#elif defined(__linux__)
#include <dlfcn.h>
#endif

namespace df::pilot {

#if defined(_WIN32) || defined(__linux__)
namespace {

constexpr char ptx[] =
#include "pilot_cuda_ptx.inc"
    ;

// Only the CUDA Driver API is needed. The context owns its allocations and
// module and releases both even if initialization or a kernel fails.
struct Context;
struct Function;
struct Module;
using DeviceAddress = unsigned long long;

#ifdef _WIN32
template<class... Arguments> using Entry = int (WINAPI*)(Arguments...);
#else
template<class... Arguments> using Entry = int (*)(Arguments...);
#endif

class Library {
public:
    Library() {
        if (!handle) throw std::runtime_error("NVIDIA CUDA driver library is unavailable");
    }

    ~Library() {
#ifdef _WIN32
        FreeLibrary(handle);
#else
        dlclose(handle);
#endif
    }

    Library(const Library&) = delete;
    Library& operator=(const Library&) = delete;

    template<class E> E load(const char* name) const {
#ifdef _WIN32
        const auto symbol = GetProcAddress(handle, name);
#else
        const auto symbol = dlsym(handle, name);
#endif
        if (!symbol) throw std::runtime_error(std::string("NVIDIA CUDA driver is missing ") + name);
        return std::bit_cast<E>(symbol);
    }

private:
#ifdef _WIN32
    HMODULE handle = LoadLibraryExW(L"nvcuda.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
#else
    void* handle = dlopen("libcuda.so.1", RTLD_NOW | RTLD_LOCAL);
#endif
};

class Driver {
    Library library;

public:
    Entry<unsigned> init = library.load<decltype(init)>("cuInit");
    Entry<int*> deviceCount = library.load<decltype(deviceCount)>("cuDeviceGetCount");
    Entry<int*, int> device = library.load<decltype(device)>("cuDeviceGet");
    Entry<char*, int, int> deviceName = library.load<decltype(deviceName)>("cuDeviceGetName");
    Entry<Context**, unsigned, int> create = library.load<decltype(create)>("cuCtxCreate_v2");
    Entry<Context*> destroy = library.load<decltype(destroy)>("cuCtxDestroy_v2");
    Entry<Module**, const void*> loadModule = library.load<decltype(loadModule)>("cuModuleLoadData");
    Entry<Function**, Module*, const char*> kernel = library.load<decltype(kernel)>("cuModuleGetFunction");
    Entry<DeviceAddress*, std::size_t> allocate = library.load<decltype(allocate)>("cuMemAlloc_v2");
    Entry<DeviceAddress, unsigned char, std::size_t> fill = library.load<decltype(fill)>("cuMemsetD8_v2");
    Entry<DeviceAddress, const void*, std::size_t> upload = library.load<decltype(upload)>("cuMemcpyHtoD_v2");
    Entry<void*, DeviceAddress, std::size_t> download = library.load<decltype(download)>("cuMemcpyDtoH_v2");
    Entry<Function*, unsigned, unsigned, unsigned, unsigned, unsigned, unsigned, unsigned, void*, void**, void**>
        launch = library.load<decltype(launch)>("cuLaunchKernel");
    Entry<int, const char**> errorName = library.load<decltype(errorName)>("cuGetErrorName");

    void check(int result, const char* operation) const {
        if (!result) return;
        const char* name = nullptr;
        errorName(result, &name);
        throw std::runtime_error(std::string(operation) + ": " + (name ? name : std::to_string(result)));
    }
};

struct Session {
    Driver driver;
    Context* context = nullptr;
    std::string name;

    Session() {
        driver.check(driver.init(0), "initializing the CUDA driver");
        int count = 0, device = 0;
        driver.check(driver.deviceCount(&count), "checking CUDA devices");
        if (!count) throw std::runtime_error("no visible CUDA GPU");
        driver.check(driver.device(&device, 0), "selecting the CUDA GPU");
        char buffer[256]{};
        driver.check(driver.deviceName(buffer, sizeof(buffer), device), "identifying the CUDA GPU");
        name = buffer;
        driver.check(driver.create(&context, 0, device), "creating the CUDA context");
    }

    ~Session() { driver.destroy(context); }

    DeviceAddress buffer(std::size_t size) const {
        DeviceAddress address{};
        driver.check(driver.allocate(&address, size), "allocating CUDA fitting memory");
        return address;
    }

    template<class T> void send(DeviceAddress destination, std::span<const T> values) const {
        driver.check(driver.upload(destination, values.data(), values.size_bytes()), "uploading CUDA fitting data");
    }

    template<class T> void receive(std::span<T> values, DeviceAddress source) const {
        driver.check(driver.download(values.data(), source, values.size_bytes()), "reading CUDA fitting results");
    }
};

} // namespace

class CudaFit::Impl {
public:
    Impl(std::span<const Example> examples, const drivers::Dense& initial, std::size_t batchSize)
        : errors(examples.size() * gpu::outputCount) {
        auto& api = session.driver;
        Module* module = nullptr;
        api.check(api.loadModule(&module, ptx), "loading CUDA 13.1 PTX fitting kernels for compute capability 7.5 or newer");
        api.check(api.kernel(&forward, module, "pilotForward"), "locating CUDA forward and backward kernel");
        api.check(api.kernel(&adam, module, "pilotAdam"), "locating CUDA optimizer kernel");

        constexpr auto parameterBytes = gpu::parameterCount * sizeof(float);
        parameter = session.buffer(parameterBytes);
        mean = session.buffer(parameterBytes);
        variance = session.buffer(parameterBytes);
        data = session.buffer(examples.size() * sizeof(gpu::Example));
        order = session.buffer(examples.size() * sizeof(unsigned));
        rows = session.buffer(batchSize * sizeof(gpu::BatchRow));
        losses = session.buffer(errors.size() * sizeof(float));

        std::vector<gpu::Example> converted(examples.size());
        for (std::size_t i = 0; i < examples.size(); ++i) {
            std::ranges::copy(examples[i].observation, converted[i].input);
            std::ranges::copy(examples[i].target, converted[i].target);
        }
        session.send(data, std::span<const gpu::Example>(converted));

        std::array<float, gpu::parameterCount> packed{};
        auto cursor = packed.begin();
        for (const auto* part : {&initial.w, &initial.b, &initial.v, &initial.c, &initial.u, &initial.d})
            cursor = std::ranges::copy(*part, cursor).out;
        session.send(parameter, std::span<const float>(packed));
        api.check(api.fill(mean, 0, parameterBytes), "clearing CUDA Adam means");
        api.check(api.fill(variance, 0, parameterBytes), "clearing CUDA Adam variances");
    }

    Session session;
    Function* forward = nullptr;
    Function* adam = nullptr;
    DeviceAddress parameter{}, mean{}, variance{}, data{}, order{}, rows{}, losses{};
    std::vector<float> errors;
};

CudaFit::CudaFit(std::span<const Example> examples, const drivers::Dense& initial, std::size_t batchSize)
    : impl_(std::make_unique<Impl>(examples, initial, batchSize)) {}
CudaFit::~CudaFit() = default;

const std::string& CudaFit::deviceName() const { return impl_->session.name; }

void CudaFit::beginEpoch(std::span<const unsigned> order) { impl_->session.send(impl_->order, order); }

void CudaFit::update(unsigned offset, unsigned length, float rate, float correction, bool report) {
    auto& state = *impl_;
    auto& api = state.session.driver;
    auto losses = report ? state.losses : DeviceAddress{};
    void* forwardArgs[]{&state.parameter, &state.data, &state.order, &offset, &state.rows, &losses};
    api.check(api.launch(state.forward, length, 1, 1, gpu::forwardThreads, 1, 1, 0, nullptr, forwardArgs, nullptr),
              "running CUDA forward and backward passes");
    void* updateArgs[]{&state.parameter, &state.mean, &state.variance, &state.data, &state.order, &offset, &state.rows,
                       &length, &rate, &correction};
    constexpr unsigned blocks = (gpu::parameterCount + gpu::parameterThreads - 1) / gpu::parameterThreads;
    api.check(api.launch(state.adam, blocks, 1, 1, gpu::parameterThreads, gpu::sampleThreads, 1, 0, nullptr,
                         updateArgs, nullptr), "running CUDA Adam optimization");
}

double CudaFit::loss() {
    auto& state = *impl_;
    state.session.receive(std::span(state.errors), state.losses);
    return std::inner_product(state.errors.begin(), state.errors.end(), state.errors.begin(), 0., std::plus<>(),
                              [](double a, double b) { return a * b; });
}

drivers::Dense CudaFit::weights() {
    std::array<float, gpu::parameterCount> packed{};
    impl_->session.receive(std::span<float>(packed), impl_->parameter);
    if (!std::ranges::all_of(packed, [](float value) { return std::isfinite(value); }))
        throw std::runtime_error("CUDA fitting produced non-finite weights");
    auto slice = [&packed](int begin, int end) { return std::vector<float>(packed.begin() + begin, packed.begin() + end); };
    return {slice(gpu::firstWeights, gpu::firstBias), slice(gpu::firstBias, gpu::secondWeights),
            slice(gpu::secondWeights, gpu::secondBias), slice(gpu::secondBias, gpu::outputWeights),
            slice(gpu::outputWeights, gpu::outputBias), slice(gpu::outputBias, gpu::parameterCount), gpu::inputCount};
}

#else

class CudaFit::Impl {};
CudaFit::CudaFit(std::span<const Example>, const drivers::Dense&, std::size_t) {
    throw std::runtime_error("the CUDA driver backend is unavailable on this platform");
}
CudaFit::~CudaFit() = default;
const std::string& CudaFit::deviceName() const { throw std::logic_error("no CUDA device"); }
void CudaFit::beginEpoch(std::span<const unsigned>) { throw std::logic_error("no CUDA device"); }
void CudaFit::update(unsigned, unsigned, float, float, bool) { throw std::logic_error("no CUDA device"); }
double CudaFit::loss() { throw std::logic_error("no CUDA device"); }
drivers::Dense CudaFit::weights() { throw std::logic_error("no CUDA device"); }

#endif

} // namespace df::pilot
