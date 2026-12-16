// SPDX-License-Identifier: BSD-2-Clause-Patent
// Minimal AppleARMBacklight-compatible service for TB710FU on iPadOS 27.
//
// CoreBrightness (inside backboardd) finds the built-in display's backlight by
// backlight-control=true and takes it only when IOObjectConformsTo(service,
// "AppleARMBacklight") holds. For that built-in display it also starts the
// libEDR server (com.apple.libEDR.Notification) that QuartzCore's IOMFBServer
// sends to synchronously once CADeviceHasBacklight is true. Without this
// service the display is created without a usable backlight and the render
// server can stall with the display server lock held (sheng int-236).
//
// This first version publishes the properties CoreBrightness needs
// (backlight-marketing-table, backlight-calibration-parameters,
// IODisplayParameters.BrightnessMilliNits, backlight-control) and accepts
// brightness requests; it does not drive the SY7758 backlight hardware yet.
#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>
#include <IOKit/IOPlatformExpert.h>
#include <libkern/c++/OSData.h>
#include <libkern/c++/OSDictionary.h>
#include <libkern/c++/OSMetaClass.h>
#include <libkern/c++/OSNumber.h>
#include <libkern/c++/OSSymbol.h>
#include <pexpert/pexpert.h>
#include <mach/kmod.h>
#include <stdint.h>
#include <string.h>

extern kmod_info_t g_kernel_kmod_info;
extern "C" kern_return_t OSKextLoadKextWithIdentifier(const char *identifier);
extern "C" void tb710fu_backlight_static_init(void) __asm__("__GLOBAL__sub_I_Tb710fuBacklight.cpp");

namespace {
constexpr uint32_t kMinNits = 2, kMidNits = 140, kMaxNits = 500;
constexpr uint32_t kMaxLevel = 2047;
}

/* Diagnostic state read by TB710FU BL: report line. */
/* [0] probe ran [1] arg on [2] AppleARMPlatform load [3] postModLoad/handle [4] metaclass found
 * [5] init+attach [6] registerService [7] setProperties calls [8] last published level */
extern "C" volatile int32_t tb710fu_backlight_status[12];
extern "C" volatile int32_t tb710fu_backlight_status[12] = {0};

class Tb710fuBacklight : public IOService {
    OSDeclareDefaultStructors(Tb710fuBacklight)
    static inline const OSMetaClass *gAppleClass = nullptr;
    static inline bool gImpersonating = false;
    static const OSMetaClass *appleMetaClass(const OSMetaClassBase *) { return gAppleClass; }

    bool impersonate() {
        enum { kSlots = 320, kGetMetaClass = 7 };
        const OSSymbol *name = OSSymbol::withCString("AppleARMBacklight");
        gAppleClass = name ? OSMetaClass::getMetaClassWithName(name) : nullptr;
        OSSafeReleaseNULL(name);
        tb710fu_backlight_status[4] = gAppleClass ? 1 : 0;
        if (!gAppleClass) return false;
#if __has_feature(ptrauth_calls)
        // arm64e: vtable entries are signed, so getMetaClass() below answers
        // the AppleARMBacklight metaclass once this flag is set.
        __atomic_store_n(&gImpersonating, true, __ATOMIC_RELEASE);
        return true;
#else
        uintptr_t *copy = static_cast<uintptr_t *>(IOMalloc(kSlots * sizeof(uintptr_t)));
        if (!copy) return false;
        memcpy(copy, *reinterpret_cast<uintptr_t **>(this), kSlots * sizeof(uintptr_t));
        copy[kGetMetaClass] = reinterpret_cast<uintptr_t>(&appleMetaClass);
        __asm__ volatile("dmb ish" ::: "memory");
        *reinterpret_cast<uintptr_t **>(this) = copy;
        return true;
#endif
    }

    void publishCalibration() {
        const int32_t table[] = {(int32_t)(kMinNits << 16), (int32_t)(kMidNits << 16), (int32_t)(kMaxNits << 16)};
        if (OSData *marketing = OSData::withBytes(table, sizeof table)) {
            setProperty("backlight-marketing-table", marketing);
            marketing->release();
        }
        if (OSData *value = OSData::withBytes(&table[2], sizeof table[2])) {
            setProperty("LmaxProduct", value);
            value->release();
        }
        const struct { const char *key; uint32_t nits; } products[] = {{"LminProduct", kMinNits}, {"LmidProduct", kMidNits}};
        for (const auto &product : products) {
            if (OSNumber *value = OSNumber::withNumber(product.nits, 32)) {
                setProperty(product.key, value);
                value->release();
            }
        }
        OSDictionary *calibration = OSDictionary::withCapacity(6);
        if (!calibration) return;
        const struct { const char *key; uint32_t nits; } fields[] = {
            {"lMinProduct", kMinNits}, {"lMidProduct", kMidNits}, {"lMaxProduct", kMaxNits},
            {"lMinPanel", kMinNits}, {"lMidPanel", kMidNits}, {"lMaxPanel", kMaxNits}};
        for (const auto &field : fields) {
            if (OSNumber *number = OSNumber::withNumber((uint64_t)field.nits << 16, 32)) {
                calibration->setObject(field.key, number);
                number->release();
            }
        }
        setProperty("backlight-calibration-parameters", calibration);
        calibration->release();
    }

    void publish(uint32_t value) {
        tb710fu_backlight_status[8] = (int32_t)value;
        OSDictionary *brightness = OSDictionary::withCapacity(3);
        OSDictionary *milliNits = OSDictionary::withCapacity(3);
        OSDictionary *parameters = OSDictionary::withCapacity(2);
        OSNumber *min = OSNumber::withNumber(0ULL, 32), *max = OSNumber::withNumber(kMaxLevel, 32);
        OSNumber *current = OSNumber::withNumber(value, 32);
        OSNumber *minMilli = OSNumber::withNumber(kMinNits * 1000ULL, 32), *maxMilli = OSNumber::withNumber(kMaxNits * 1000ULL, 32);
        OSNumber *currentMilli = OSNumber::withNumber((uint64_t)value * kMaxNits * 1000 / kMaxLevel, 32);
        if (brightness && milliNits && parameters && min && max && current && minMilli && maxMilli && currentMilli) {
            brightness->setObject("min", min); brightness->setObject("max", max); brightness->setObject("value", current);
            milliNits->setObject("min", minMilli); milliNits->setObject("max", maxMilli); milliNits->setObject("value", currentMilli);
            parameters->setObject("brightness", brightness);
            parameters->setObject("BrightnessMilliNits", milliNits);
            setProperty("IODisplayParameters", parameters);
        }
        OSSafeReleaseNULL(min); OSSafeReleaseNULL(max); OSSafeReleaseNULL(current);
        OSSafeReleaseNULL(minMilli); OSSafeReleaseNULL(maxMilli); OSSafeReleaseNULL(currentMilli);
        OSSafeReleaseNULL(brightness); OSSafeReleaseNULL(milliNits); OSSafeReleaseNULL(parameters);
    }

    static uint32_t levelForNits(int32_t fixed) {
        if (fixed <= 0) return 0;
        const uint64_t scale = (uint64_t)kMaxNits << 16;
        const uint64_t scaled = ((uint64_t)fixed * kMaxLevel + scale / 2) / scale;
        return scaled < 1 ? 1 : scaled > kMaxLevel ? kMaxLevel : (uint32_t)scaled;
    }

    IOReturn setProperties(OSObject *properties) override {
        tb710fu_backlight_status[7] = tb710fu_backlight_status[7] + 1;
        OSDictionary *dictionary = OSDynamicCast(OSDictionary, properties);
        if (!dictionary) return kIOReturnBadArgument;
        if (OSNumber *nits = OSDynamicCast(OSNumber, dictionary->getObject("brightness-nits"))) {
            publish(levelForNits((int32_t)nits->unsigned32BitValue()));
        } else if (OSNumber *brightness = OSDynamicCast(OSNumber, dictionary->getObject("brightness"))) {
            const int32_t requested = (int32_t)brightness->unsigned32BitValue();
            publish(requested < 0 ? 0 : (uint32_t)requested > kMaxLevel ? kMaxLevel : (uint32_t)requested);
        }
        return kIOReturnSuccess;
    }

public:
    void publishFirst() {
        if (impersonate()) {
            setProperty("NativeSandboxGrantProcess", "backboardd,WindowServer,corebrightnessd");
            setProperty("backlight-control", true);
            const uint8_t force = 1;
            if (OSData *data = OSData::withBytes(&force, sizeof force)) {
                setProperty("force-brightness-control", data);
                data->release();
            }
        }
        publishCalibration();
        publish(kMaxLevel / 2);
        registerService();
        tb710fu_backlight_status[6] = 1;
    }
};

#if __has_feature(ptrauth_calls)
// OSDefineMetaClassAndStructors(Tb710fuBacklight, IOService) with getMetaClass
// answering the AppleARMBacklight metaclass after impersonate().
Tb710fuBacklight::MetaClass Tb710fuBacklight::gMetaClass;
const OSMetaClass * const Tb710fuBacklight::metaClass = &Tb710fuBacklight::gMetaClass;
const OSMetaClass * const Tb710fuBacklight::superClass = &IOService::gMetaClass;
Tb710fuBacklight::Tb710fuBacklight(const OSMetaClass *meta) : IOService(meta) {}
Tb710fuBacklight::~Tb710fuBacklight() {}
const OSMetaClass *Tb710fuBacklight::getMetaClass() const {
    return __atomic_load_n(&gImpersonating, __ATOMIC_ACQUIRE) && gAppleClass ? gAppleClass : &gMetaClass;
}
OSMetaClassConstructorInit(Tb710fuBacklight, IOService, )
OSDefineDefaultStructors(Tb710fuBacklight, IOService)
#else
OSDefineMetaClassAndStructors(Tb710fuBacklight, IOService)
#endif

extern "C" void tb710fu_backlight_probe(void) {
    tb710fu_backlight_status[0] = 1;
    unsigned enabled = 0, tb = 0;
    const bool on = (PE_parse_boot_argn("backlight", &enabled, sizeof enabled) && enabled == 1) ||
                    (PE_parse_boot_argn("tb710fu-backlight", &tb, sizeof tb) && tb > 0);
    if (!on) return;
    tb710fu_backlight_status[1] = 1;
    static bool started = false;
    if (started) return;
    started = true;
    kern_return_t kload = OSKextLoadKextWithIdentifier("com.apple.driver.AppleARMPlatform");
    tb710fu_backlight_status[2] = (int32_t)kload;
    void *handle = OSMetaClass::preModLoad(g_kernel_kmod_info.name);
    if (!handle) { tb710fu_backlight_status[3] = -1; return; }
    tb710fu_backlight_static_init();
    if (OSMetaClass::postModLoad(handle)) { tb710fu_backlight_status[3] = -2; return; }
    tb710fu_backlight_status[3] = 0;
    Tb710fuBacklight *service = OSTypeAlloc(Tb710fuBacklight);
    if (!service) { tb710fu_backlight_status[5] = -1; return; }
    IOService *provider = IOService::getPlatform();
    if (!provider) provider = IOService::getResourceService();
    if (!provider || !service->init() || !service->attach(provider)) {
        tb710fu_backlight_status[5] = -2;
        service->release();
        return;
    }
    tb710fu_backlight_status[5] = 1;
    service->publishFirst();
    service->release();
}
