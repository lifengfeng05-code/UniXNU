#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurfaceRef.h>
#include <cstdio>
#include <cstdint>

extern "C" void nm_run_metal_pixel_probe(void) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        std::printf("NM_PROBE: MTLCreateSystemDefaultDevice -> %p (%s)\n",
                    (__bridge void *)dev, dev ? dev.name.UTF8String : "nil");
        std::fflush(stdout);
        if (!dev) return;

        id<MTLCommandQueue> q = [dev newCommandQueue];
        if (!q) {
            std::printf("NM_PROBE: newCommandQueue FAILED\n");
            std::fflush(stdout);
            return;
        }

        // Test 1: Normal shared BGRA8Unorm texture clear to RED (B=0x00, G=0x40, R=0xFF, A=0xFF -> 0xFFFF4000)
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                      width:64
                                                                                     height:64
                                                                                  mipmapped:NO];
        td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        td.storageMode = MTLStorageModeShared;
        id<MTLTexture> tex = [dev newTextureWithDescriptor:td];
        if (!tex) {
            std::printf("NM_CLEAR_TEST: newTexture FAILED\n");
        } else {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
            rpd.colorAttachments[0].texture = tex;
            rpd.colorAttachments[0].loadAction = MTLLoadActionClear;
            rpd.colorAttachments[0].storeAction = MTLStoreActionStore;
            rpd.colorAttachments[0].clearColor = MTLClearColorMake(1.0, 0.25, 0.0, 1.0);
            id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
            [enc endEncoding];
            [cb commit];
            [cb waitUntilCompleted];
            uint32_t px[4] = {0, 0, 0, 0};
            [tex getBytes:px bytesPerRow:64 * 4 fromRegion:MTLRegionMake2D(0, 0, 4, 1) mipmapLevel:0];
            std::printf("NM_CLEAR_TEST: status=%ld err=%s px=0x%08x 0x%08x 0x%08x 0x%08x\n",
                        (long)cb.status,
                        cb.error ? cb.error.localizedDescription.UTF8String : "none",
                        px[0], px[1], px[2], px[3]);
        }

        // Test 2: IOSurface-backed BGRA8Unorm texture clear to GREEN (0xFF00FF00)
        NSDictionary *surfProps = @{
            (id)kIOSurfaceWidth: @(64),
            (id)kIOSurfaceHeight: @(64),
            (id)kIOSurfaceBytesPerElement: @(4),
            (id)kIOSurfaceBytesPerRow: @(256),
            (id)kIOSurfaceAllocSize: @(64 * 256),
            (id)kIOSurfacePixelFormat: @((uint32_t)'BGRA'),
        };
        IOSurfaceRef surf = IOSurfaceCreate((__bridge CFDictionaryRef)surfProps);
        if (!surf) {
            std::printf("NM_IOSURF_TEST: IOSurfaceCreate FAILED\n");
        } else {
            id<MTLTexture> itex = [dev newTextureWithDescriptor:td iosurface:surf plane:0];
            if (!itex) {
                std::printf("NM_IOSURF_TEST: newTextureWithDescriptor:iosurface: FAILED\n");
            } else {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
                rpd.colorAttachments[0].texture = itex;
                rpd.colorAttachments[0].loadAction = MTLLoadActionClear;
                rpd.colorAttachments[0].storeAction = MTLStoreActionStore;
                rpd.colorAttachments[0].clearColor = MTLClearColorMake(0.0, 1.0, 0.0, 1.0);
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
                [enc endEncoding];
                [cb commit];
                [cb waitUntilCompleted];
                IOSurfaceLock(surf, kIOSurfaceLockReadOnly, nullptr);
                const uint32_t *base = (const uint32_t *)IOSurfaceGetBaseAddress(surf);
                uint32_t p0 = base ? base[0] : 0xDEADu;
                uint32_t p1 = base ? base[1] : 0xDEADu;
                IOSurfaceUnlock(surf, kIOSurfaceLockReadOnly, nullptr);
                std::printf("NM_IOSURF_TEST: status=%ld err=%s surf_px=0x%08x 0x%08x\n",
                            (long)cb.status,
                            cb.error ? cb.error.localizedDescription.UTF8String : "none",
                            p0, p1);
            }
            CFRelease(surf);
        }

        // Test 3: 3D fullscreen triangle draw (BLUE = 0xFF0000FF) on a 64x64 BGRA8Unorm texture
        NSString *src =
            @"#include <metal_stdlib>\n"
             "using namespace metal;\n"
             "vertex float4 vs_main(uint vid [[vertex_id]]) {\n"
             "  float2 p[3] = { float2(-1,-1), float2(3,-1), float2(-1,3) };\n"
             "  return float4(p[vid], 0.0, 1.0);\n"
             "}\n"
             "fragment float4 fs_main() { return float4(0.0, 0.0, 1.0, 1.0); }\n";
        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:src options:nil error:&err];
        if (!lib) {
            std::printf("NM_DRAW_TEST: newLibraryWithSource FAILED: %s\n",
                        err ? err.localizedDescription.UTF8String : "nil");
        } else {
            id<MTLFunction> vs = [lib newFunctionWithName:@"vs_main"];
            id<MTLFunction> fs = [lib newFunctionWithName:@"fs_main"];
            MTLRenderPipelineDescriptor *ppd = [[MTLRenderPipelineDescriptor alloc] init];
            ppd.vertexFunction = vs;
            ppd.fragmentFunction = fs;
            ppd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
            setenv("NM_DUMP_SMOKE_IB", "1", 1);
            id<MTLRenderPipelineState> pso = [dev newRenderPipelineStateWithDescriptor:ppd error:&err];
            if (!pso) {
                unsetenv("NM_DUMP_SMOKE_IB");
                std::printf("NM_DRAW_TEST: newRenderPipelineState FAILED: %s\n",
                            err ? err.localizedDescription.UTF8String : "nil");
            } else {
                id<MTLTexture> dtex = [dev newTextureWithDescriptor:td];
                id<MTLCommandBuffer> cb = [q commandBuffer];
                MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
                rpd.colorAttachments[0].texture = dtex;
                rpd.colorAttachments[0].loadAction = MTLLoadActionClear;
                rpd.colorAttachments[0].storeAction = MTLStoreActionStore;
                rpd.colorAttachments[0].clearColor = MTLClearColorMake(1.0, 0.0, 0.0, 1.0);
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
                [enc setRenderPipelineState:pso];
                [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                [enc endEncoding];
                [cb commit];
                [cb waitUntilCompleted];
                unsetenv("NM_DUMP_SMOKE_IB");
                uint32_t px[4] = {0, 0, 0, 0};
                [dtex getBytes:px bytesPerRow:64 * 4 fromRegion:MTLRegionMake2D(16, 16, 4, 1) mipmapLevel:0];
                std::printf("NM_DRAW_TEST: status=%ld err=%s px=0x%08x 0x%08x (BLUE=0xff0000ff, RED_CLEAR=0xffff0000)\n",
                            (long)cb.status,
                            cb.error ? cb.error.localizedDescription.UTF8String : "none",
                            px[0], px[1]);
            }
        }

        // Test 4: Compute shader writing 0xCAFEBABE to a shared MTLBuffer
        NSString *csSrc =
            @"#include <metal_stdlib>\n"
             "using namespace metal;\n"
             "kernel void cs_main(device uint *out [[buffer(0)]], uint tid [[thread_position_in_grid]]) {\n"
             "  out[tid] = 0xCAFEBABEu + tid;\n"
             "}\n";
        id<MTLLibrary> clib = [dev newLibraryWithSource:csSrc options:nil error:&err];
        if (!clib) {
            std::printf("NM_CS_TEST: newLibraryWithSource FAILED: %s\n",
                        err ? err.localizedDescription.UTF8String : "nil");
        } else {
            id<MTLFunction> cs = [clib newFunctionWithName:@"cs_main"];
            id<MTLComputePipelineState> cpso = [dev newComputePipelineStateWithFunction:cs error:&err];
            if (!cpso) {
                std::printf("NM_CS_TEST: newComputePipelineState FAILED: %s\n",
                            err ? err.localizedDescription.UTF8String : "nil");
            } else {
                id<MTLBuffer> buf = [dev newBufferWithLength:256 options:MTLResourceStorageModeShared];
                memset(buf.contents, 0, 256);
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLComputeCommandEncoder> enc = [cb computeCommandEncoder];
                [enc setComputePipelineState:cpso];
                [enc setBuffer:buf offset:0 atIndex:0];
                [enc dispatchThreads:MTLSizeMake(4, 1, 1) threadsPerThreadgroup:MTLSizeMake(4, 1, 1)];
                [enc endEncoding];
                [cb commit];
                [cb waitUntilCompleted];
                const uint32_t *u = (const uint32_t *)buf.contents;
                std::printf("NM_CS_TEST: status=%ld err=%s out=0x%08x 0x%08x 0x%08x 0x%08x\n",
                            (long)cb.status,
                            cb.error ? cb.error.localizedDescription.UTF8String : "none",
                            u[0], u[1], u[2], u[3]);
            }
        }
        std::fflush(stdout);
    }
}
