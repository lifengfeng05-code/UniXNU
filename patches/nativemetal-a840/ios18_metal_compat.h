/*
 * Minimal Metal 3.1 / iOS 17-26 SDK forward-compatibility shim for compiling
 * NativeAdrenoMetalV2.mm against iPhoneOS16.5.sdk.
 * Strictly isolated under /opt/work/ios27_mi17/exp-nativemetal-a840/bundle-out/.
 */
#pragma once

#ifdef __OBJC__
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>

typedef MTLArgumentAccess MTLBindingAccess;
#define MTLBindingAccessReadOnly  MTLArgumentAccessReadOnly
#define MTLBindingAccessReadWrite MTLArgumentAccessReadWrite
#define MTLBindingAccessWriteOnly MTLArgumentAccessWriteOnly

#ifndef MTL_DATA_TYPE_BFLOAT_SHIM
#define MTL_DATA_TYPE_BFLOAT_SHIM 1
static constexpr MTLDataType MTLDataTypeBFloat  = (MTLDataType)121;
static constexpr MTLDataType MTLDataTypeBFloat2 = (MTLDataType)122;
static constexpr MTLDataType MTLDataTypeBFloat3 = (MTLDataType)123;
static constexpr MTLDataType MTLDataTypeBFloat4 = (MTLDataType)124;
#endif

typedef NS_ENUM(NSInteger, MTLBufferSparseTier) {
    MTLBufferSparseTierNone = 0,
    MTLBufferSparseTier1 = 1,
};

typedef NS_ENUM(NSInteger, MTLTextureSparseTier) {
    MTLTextureSparseTierNone = 0,
    MTLTextureSparseTier1 = 1,
    MTLTextureSparseTier2 = 2,
};

typedef NS_ENUM(NSInteger, MTLShaderValidation) {
    MTLShaderValidationDefault = 0,
    MTLShaderValidationEnabled = 1,
    MTLShaderValidationDisabled = 2,
};

#ifndef MTLAttributeStrideStatic
#define MTLAttributeStrideStatic ((NSUInteger)NSUIntegerMax)
#endif

static constexpr MTLLanguageVersion MTLLanguageVersion3_1 = (MTLLanguageVersion)((3u << 16) + 1u);
static constexpr MTLLanguageVersion MTLLanguageVersion3_2 = (MTLLanguageVersion)((3u << 16) + 2u);

@protocol MTLAllocation <NSObject>
@property (readonly) NSUInteger allocatedSize;
@end

@interface MTLResidencySetDescriptor : NSObject <NSCopying>
@property (nullable, copy, nonatomic) NSString *label;
@property (nonatomic) NSUInteger initialCapacity;
@end

@protocol MTLResidencySet <NSObject>
@property (readonly) id<MTLDevice> device;
@property (nullable, readonly) NSString *label;
@property (readonly) uint64_t allocatedSize;
@property (readonly) NSUInteger allocationCount;
@property (readonly, copy) NSArray<id<MTLAllocation>> *allAllocations;
- (void)requestResidency;
- (void)endResidency;
- (void)addAllocation:(id<MTLAllocation>)allocation;
- (void)addAllocations:(const id<MTLAllocation> __unsafe_unretained _Nonnull * _Nonnull)allocations count:(NSUInteger)count;
- (void)removeAllocation:(id<MTLAllocation>)allocation;
- (void)removeAllocations:(const id<MTLAllocation> __unsafe_unretained _Nonnull * _Nonnull)allocations count:(NSUInteger)count;
- (void)removeAllAllocations;
- (BOOL)containsAllocation:(id<MTLAllocation>)allocation;
- (void)commit;
@end

@interface MTLFunctionReflection : NSObject
@property (readonly) NSArray<id<MTLBinding>> *bindings;
@end

@interface NSObject (MTLCommandBufferResidencyCompat)
- (void)useResidencySet:(id<MTLResidencySet>)residencySet;
- (void)useResidencySets:(const id<MTLResidencySet> __unsafe_unretained _Nonnull * _Nonnull)residencySets count:(NSUInteger)count;
@end

@interface MTLSamplerDescriptor (NMLodBiasCompat)
@property (nonatomic) float lodBias;
@end

#endif /* __OBJC__ */
