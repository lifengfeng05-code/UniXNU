/*
 * Standalone iOS arm64/arm64e on-device smoke binary for Adreno 840v2 (Gen8) NativeAdrenoABI v2.
 *
 * Tests real hardware end-to-end without touching HakiosMetal.bundle or backboardd:
 *   AGXAccelerator(0x4147) -> Tunnel Probe -> QUERY -> GET_DEVICE_INFO (0x44050a31) ->
 *   BO_ALLOC + BO_MAP + BO_CPU_MAP + IOConnectMapMemory64 ->
 *   SUBMIT(CP_MEMCPY + CACHE_FLUSH7 + WFI + CP_MEM_WRITE) -> WAIT_FENCE -> CPU readback check.
 */
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
extern "C" void nm_run_metal_pixel_probe(void);
#include <vector>

#include <mach/mach.h>
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>

#include "native_adreno_abi_v2.h"

namespace {

constexpr uint32_t kCpWaitForIdle = 38;
constexpr uint32_t kCpMemWrite = 61;
constexpr uint32_t kCpEventWrite7 = 70;
constexpr uint32_t kCpMemcpy = 117;
constexpr uint32_t kEvtCacheFlush7 = 48; // CACHE_FLUSH7 in adreno_common.xml

inline uint32_t pm4_odd_parity_bit(uint32_t val) {
    return (0x9669u >> (0xfu & ((val) ^ ((val) >> 4) ^ ((val) >> 8) ^ ((val) >> 12) ^
                                ((val) >> 16) ^ ((val) >> 20) ^ ((val) >> 24) ^ ((val) >> 28)))) & 1u;
}

inline uint32_t pm4_type7_header(uint32_t opcode, uint32_t payload_dwords) {
    return (7u << 28) |
           ((payload_dwords & 0x7FFFu) << 0) |
           (pm4_odd_parity_bit(payload_dwords) << 15) |
           ((opcode & 0x7Fu) << 16) |
           (pm4_odd_parity_bit(opcode) << 23);
}

kern_return_t tunnel_call(io_connect_t conn, uint32_t method,
                          const void *in_data, size_t in_len,
                          void *out_data, size_t *out_len) {
    std::vector<uint8_t> buf(sizeof(NativeAdrenoTunnelHeader) + in_len);
    NativeAdrenoTunnelHeader hdr{NATIVE_ADRENO_TUNNEL_MAGIC, method};
    std::memcpy(buf.data(), &hdr, sizeof(hdr));
    if (in_len > 0 && in_data != nullptr) {
        std::memcpy(buf.data() + sizeof(hdr), in_data, in_len);
    }
    return IOConnectCallStructMethod(conn, 0, buf.data(), buf.size(), out_data, out_len);
}

struct MappedBo {
    uint64_t handle = 0;
    uint64_t iova = 0;
    uint32_t token = 0;
    mach_vm_address_t cpu_addr = 0;
    mach_vm_size_t cpu_size = 0;
};

bool alloc_and_map_bo(io_connect_t conn, uint64_t bytes, MappedBo &bo) {
    NativeAdrenoAbiBoAlloc alloc_req{bytes, 12, 0};
    NativeAdrenoAbiBoAllocReply alloc_rep{};
    size_t out_len = sizeof(alloc_rep);
    kern_return_t kr = tunnel_call(conn, kNativeAdrenoMethodBoAlloc, &alloc_req, sizeof(alloc_req), &alloc_rep, &out_len);
    if (kr != KERN_SUCCESS || alloc_rep.handle == 0) {
        std::fprintf(stderr, "BO_ALLOC failed: kr=0x%x\n", kr);
        return false;
    }
    bo.handle = alloc_rep.handle;

    NativeAdrenoAbiBoMap map_req{};
    map_req.handle = bo.handle;
    map_req.permissions = 3; // READ | WRITE
    NativeAdrenoAbiBoMapReply map_rep{};
    out_len = sizeof(map_rep);
    kr = tunnel_call(conn, kNativeAdrenoMethodBoMap, &map_req, sizeof(map_req), &map_rep, &out_len);
    if (kr != KERN_SUCCESS || map_rep.iova == 0) {
        std::fprintf(stderr, "BO_MAP failed: kr=0x%x\n", kr);
        return false;
    }
    bo.iova = map_rep.iova;

    NativeAdrenoAbiBoCpuMap cpu_req{bo.handle};
    NativeAdrenoAbiBoCpuMapReply cpu_rep{};
    out_len = sizeof(cpu_rep);
    kr = tunnel_call(conn, kNativeAdrenoMethodBoCpuMap, &cpu_req, sizeof(cpu_req), &cpu_rep, &out_len);
    if (kr != KERN_SUCCESS || cpu_rep.token == 0) {
        std::fprintf(stderr, "BO_CPU_MAP failed: kr=0x%x\n", kr);
        return false;
    }
    bo.token = cpu_rep.token;

    kr = IOConnectMapMemory64(conn, bo.token, mach_task_self(), &bo.cpu_addr, &bo.cpu_size, kIOMapAnywhere);
    if (kr != KERN_SUCCESS || bo.cpu_addr == 0) {
        std::fprintf(stderr, "IOConnectMapMemory64 failed: kr=0x%x\n", kr);
        return false;
    }
    return true;
}

void free_bo(io_connect_t conn, MappedBo &bo) {
    if (bo.cpu_addr != 0) {
        IOConnectUnmapMemory64(conn, bo.token, mach_task_self(), bo.cpu_addr);
        bo.cpu_addr = 0;
    }
    if (bo.handle != 0) {
        NativeAdrenoAbiBoFree req{bo.handle};
        size_t out_len = 0;
        tunnel_call(conn, kNativeAdrenoMethodBoFree, &req, sizeof(req), nullptr, &out_len);
        bo.handle = 0;
    }
}

} // namespace

int main() {
    io_service_t svc = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("AGXAccelerator"));
    if (svc == IO_OBJECT_NULL) {
        std::fprintf(stderr, "FAIL: AGXAccelerator service not found\n");
        return 1;
    }
    io_connect_t conn = IO_OBJECT_NULL;
    kern_return_t kr = IOServiceOpen(svc, mach_task_self(), NATIVE_ADRENO_PLUGIN_OPEN_TYPE, &conn);
    IOObjectRelease(svc);
    if (kr != KERN_SUCCESS) {
        std::fprintf(stderr, "FAIL: IOServiceOpen(0x4147) failed: 0x%x\n", kr);
        return 1;
    }

    // 1. Tunnel probe
    size_t zero_len = 0;
    kr = tunnel_call(conn, NATIVE_ADRENO_PROBE_METHOD, nullptr, 0, nullptr, &zero_len);
    if (kr != KERN_SUCCESS) {
        std::fprintf(stderr, "FAIL: tunnel probe failed: 0x%x\n", kr);
        IOServiceClose(conn);
        return 1;
    }

    // 2. QUERY + GET_DEVICE_INFO
    NativeAdrenoAbiParams params{};
    size_t out_len = sizeof(params);
    kr = tunnel_call(conn, kNativeAdrenoMethodQuery, nullptr, 0, &params, &out_len);
    if (kr != KERN_SUCCESS || params.abi_version != 2) {
        std::fprintf(stderr, "FAIL: QUERY failed: kr=0x%x abi=%u\n", kr, params.abi_version);
        IOServiceClose(conn);
        return 1;
    }

    NativeAdrenoAbiDeviceInfo info{};
    out_len = sizeof(info);
    kr = tunnel_call(conn, kNativeAdrenoMethodGetDeviceInfo, nullptr, 0, &info, &out_len);
    if (kr != KERN_SUCCESS) {
        std::fprintf(stderr, "FAIL: GET_DEVICE_INFO failed: 0x%x\n", kr);
        IOServiceClose(conn);
        return 1;
    }
    std::printf("OK: AGXAccelerator connected: abi=v%u chip=0x%08x gmem=%uMiB ubwc=%u hbb=%u\n",
                params.abi_version, info.chip_id, info.gmem_bytes / (1024u * 1024u),
                info.ubwc_version, info.highest_bank_bit);

    // 3. Allocate src, dst, ib BOs
    MappedBo src{}, dst{}, ib{};
    if (!alloc_and_map_bo(conn, 4096, src) ||
        !alloc_and_map_bo(conn, 4096, dst) ||
        !alloc_and_map_bo(conn, 4096, ib)) {
        free_bo(conn, ib);
        free_bo(conn, dst);
        free_bo(conn, src);
        IOServiceClose(conn);
        return 1;
    }

    auto *src_u32 = reinterpret_cast<volatile uint32_t *>(src.cpu_addr);
    auto *dst_u32 = reinterpret_cast<volatile uint32_t *>(dst.cpu_addr);
    auto *ib_u32 = reinterpret_cast<uint32_t *>(ib.cpu_addr);
    for (uint32_t i = 0; i < 64; ++i) {
        src_u32[i] = 0x11223344u + i;
        dst_u32[i] = 0;
    }
    dst_u32[128] = 0; // marker at +0x200

    // 4. Emit Gen8 PM4 IB1: CP_MEMCPY(64 dwords) -> CACHE_FLUSH7 -> WFI -> CP_MEM_WRITE(marker)
    size_t w = 0;
    ib_u32[w++] = pm4_type7_header(kCpMemcpy, 5);
    ib_u32[w++] = 64u;
    ib_u32[w++] = static_cast<uint32_t>(src.iova & 0xFFFFFFFFull);
    ib_u32[w++] = static_cast<uint32_t>(src.iova >> 32);
    ib_u32[w++] = static_cast<uint32_t>(dst.iova & 0xFFFFFFFFull);
    ib_u32[w++] = static_cast<uint32_t>(dst.iova >> 32);
    ib_u32[w++] = pm4_type7_header(kCpEventWrite7, 1);
    ib_u32[w++] = kEvtCacheFlush7;
    ib_u32[w++] = pm4_type7_header(kCpWaitForIdle, 0);
    const uint64_t marker_iova = dst.iova + 0x200ull;
    ib_u32[w++] = pm4_type7_header(kCpMemWrite, 3);
    ib_u32[w++] = static_cast<uint32_t>(marker_iova & 0xFFFFFFFFull);
    ib_u32[w++] = static_cast<uint32_t>(marker_iova >> 32);
    ib_u32[w++] = 0xA8402027u;

    // 5. Submit IB1 + WaitFence
    auto *sub = static_cast<NativeAdrenoAbiSubmit *>(std::calloc(1, sizeof(NativeAdrenoAbiSubmit)));
    sub->buffer_count = 1;
    sub->queue = 1;
    sub->buffers[0].handle = ib.handle;
    sub->buffers[0].iova = ib.iova;
    sub->buffers[0].bytes = w * sizeof(uint32_t);

    NativeAdrenoAbiSubmitReply sub_rep{};
    out_len = sizeof(sub_rep);
    kr = tunnel_call(conn, kNativeAdrenoMethodSubmit, sub, sizeof(*sub), &sub_rep, &out_len);
    std::free(sub);
    if (kr != KERN_SUCCESS || sub_rep.fence == 0) {
        std::fprintf(stderr, "FAIL: SUBMIT failed: kr=0x%x fence=%llu\n", kr, (unsigned long long) sub_rep.fence);
        free_bo(conn, ib);
        free_bo(conn, dst);
        free_bo(conn, src);
        IOServiceClose(conn);
        return 1;
    }

    NativeAdrenoAbiWaitFence wait_req{sub_rep.fence, 2000000000ull};
    zero_len = 0;
    kr = tunnel_call(conn, kNativeAdrenoMethodWaitFence, &wait_req, sizeof(wait_req), nullptr, &zero_len);
    if (kr != KERN_SUCCESS) {
        std::fprintf(stderr, "FAIL: WAIT_FENCE(%llu) failed: 0x%x\n", (unsigned long long) sub_rep.fence, kr);
        free_bo(conn, ib);
        free_bo(conn, dst);
        free_bo(conn, src);
        IOServiceClose(conn);
        return 1;
    }

    // 6. Verify GPU writeback
    uint32_t mismatches = 0;
    for (uint32_t i = 0; i < 64; ++i) {
        if (dst_u32[i] != 0x11223344u + i) {
            mismatches++;
        }
    }
    const uint32_t marker = dst_u32[128];
    const bool ok = (mismatches == 0 && marker == 0xA8402027u);
    std::printf("%s: fence=%llu memcpy_mismatches=%u marker=0x%08x\n",
                ok ? "PASS" : "FAIL", (unsigned long long) sub_rep.fence, mismatches, marker);

    free_bo(conn, ib);
    free_bo(conn, dst);
    free_bo(conn, src);
    IOServiceClose(conn);

    // 7. Probe Metal bundle dlopen + MTLCreateSystemDefaultDevice + pixel clear readback
    void *h = dlopen("/hakios/lib/HakiosMetal.bundle/HakiosMetal", RTLD_NOW);
    if (!h) {
        std::printf("NM_PROBE: dlopen FAILED: %s\n", dlerror() ?: "unknown");
    } else {
        std::printf("NM_PROBE: dlopen OK (%p)\n", h);
    }
    nm_run_metal_pixel_probe();
    std::fflush(stdout);
    return ok ? 0 : 1;
}
