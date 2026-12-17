// SPDX-License-Identifier: BSD-2-Clause-Patent
// TB710FU iPadOS 27 minimal virtual HID keyboard/consumer device.
//
// Purpose: p143 showed the whole userspace stack alive and the lock screen
// presented, then iPadOS blanked the display (auto-lock) and nothing could
// wake it because no HID input driver was linked. This probe publishes one
// virtual HID device carrying the same Keyboard + Consumer descriptor as the
// sheng iPadOS 27 reference (NativeHidInput.cpp, 24A446) and periodically
// reports Consumer Menu (Home). That wakes/unlocks the lock screen and resets
// the idle timer so the desktop can be inspected over CDC.
//
// The IOHIDDevice binary layout is the shipped iPadOS 27 (24A446) kernelcache
// class: 207 slots, instance size 0xd0, slot diversities from
// UniXNU-sheng/scripts/hid-device-24A446.json. The device is allocated through
// a runtime OSMetaClass subclass and adopts the live vtable copied from the
// family object, exactly like package/Tb710fuInput/Tb710fuInputProbe.cpp.
#include <IOKit/IOBufferMemoryDescriptor.h>
#include <IOKit/IOLib.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IORegistryEntry.h>
#include <IOKit/IOService.h>
#include <kern/thread.h>
#include <libkern/OSKextLib.h>
#include <libkern/c++/OSBoolean.h>
#include <libkern/c++/OSIterator.h>
#include <libkern/c++/OSMetaClass.h>
#include <libkern/c++/OSSymbol.h>
#include <mach/kmod.h>
#include <pexpert/pexpert.h>
#include <stdint.h>
#include <string.h>

#if defined(__arm64e__)
#include <ptrauth.h>
#else
#error "TB710FU virtual HID targets arm64e"
#endif

extern "C" {
extern kmod_info_t g_kernel_kmod_info;
extern volatile uint32_t native_legacy_transfer_calls;
}

namespace {

constexpr unsigned kVhidVtableSlots = 207u;
constexpr unsigned kVhidSlotGetMetaClass = 7u;
constexpr unsigned kVhidSlotNewReportDescriptor = 180u;
constexpr unsigned kVhidSlotHandleReport = 181u;
constexpr unsigned kVhidInstanceBytes = 0xd0u;
constexpr uint16_t kMetaClassBaseDiversity = 0xcda1;

// Linked addresses of the 24A446 original class (collection addresses from
// hid-device-24A446.json plus the fixed 0x1f000000000 collection slide).
constexpr uintptr_t kIohidDeviceMetaClassVA = 0xfffffff00bb40ff8ULL;
constexpr uintptr_t kIohidDeviceC2VA = 0xfffffff00a1b5574ULL;

// Slot diversities of the original IOHIDDevice vtable in iPadOS 27 24A446
// (kernelcache sha256 38e6d9fa5f789b8228f4617ef4c6d2a3fd8ab564abdc9b62920f1db53fc1780a).
const uint16_t kVhidSlotDiversity[kVhidVtableSlots] = {
    0x3771, 0x56b7, 0xbaa2, 0x3607, 0x2e4a, 0x3a87, 0x89a9, 0xfffc, 0xfc74, 0x5635, 0xbe60, 0x32e5,
    0x9209, 0x4a6a, 0xedc5, 0x5c68, 0x6a10, 0x7a2a, 0xaf75, 0x137e, 0x0655, 0x43aa, 0x12e9, 0x4578,
    0x4275, 0xff53, 0x1814, 0x122e, 0x13f6, 0x1d35, 0xacb1, 0x7eb0, 0x1262, 0x82eb, 0x164e, 0x37a5,
    0xb659, 0x6c51, 0xa20f, 0xb3b6, 0x6bcb, 0x5a20, 0x5062, 0x00d7, 0x7c85, 0x8a26, 0x3539, 0x688b,
    0x1e60, 0x1955, 0x0689, 0xc256, 0xa383, 0xf021, 0x1f0a, 0xb4bb, 0x8ffc, 0xb5b9, 0x8764, 0x5d96,
    0x80d9, 0x0c9c, 0x5d0a, 0xcbcc, 0x617d, 0x848a, 0x2312, 0x3540, 0xc257, 0x3025, 0x9fc2, 0x5038,
    0xc666, 0x6cc3, 0x550c, 0xa19a, 0xa51b, 0x4577, 0x573c, 0x1a4e, 0x6c3d, 0xb049, 0xc4b2, 0xc90d,
    0x7d59, 0x4897, 0x3c68, 0xb085, 0x4529, 0x639f, 0xccfb, 0x55eb, 0xe933, 0xaec3, 0x5ec5, 0x5219,
    0xc6b2, 0x8a43, 0x4a20, 0xd9f2, 0x981a, 0xa27f, 0xc4f9, 0x6b87, 0x60a1, 0x7e78, 0x36aa, 0x86ef,
    0x9be9, 0x7318, 0x93b7, 0x638e, 0x61a6, 0x9175, 0x136b, 0xdb58, 0x4a31, 0x0988, 0x5393, 0xabe0,
    0x0ad9, 0x6c99, 0xd52d, 0xe213, 0x308f, 0xd78d, 0x3a1d, 0xa390, 0x240b, 0x1b89, 0x8d3c, 0x2652,
    0x7f14, 0x0759, 0x63c4, 0x800f, 0x9cc2, 0x02ac, 0x785f, 0xcc6b, 0x82cd, 0x808e, 0x37ce, 0xa4c7,
    0xe8de, 0xa343, 0x4bc0, 0xf8a6, 0xac7f, 0x7974, 0xea1b, 0x4b35, 0x9eb4, 0x595a, 0x5b2b, 0x699e,
    0x2b52, 0xf40e, 0x0ddb, 0x0f88, 0x8700, 0x36c3, 0x058e, 0xf16e, 0x3a71, 0xda1e, 0x10b6, 0x8654,
    0xfd21, 0xa730, 0x2b56, 0x6be3, 0x86ed, 0x4f55, 0x4897, 0x01c8, 0x6408, 0xd333, 0x3fbc, 0x4e1a,
    0x3f76, 0xd548, 0x9296, 0xad83, 0x6d62, 0x6941, 0x0607, 0x3df7, 0xbc2d, 0x8d01, 0x7733, 0x1079,
    0x54cf, 0x78ae, 0xda9e, 0x6cc1, 0xe70b, 0xfc7f, 0x2a3a, 0xc7e7, 0xe558, 0x1bbd, 0xde60, 0xb2ed,
    0x58a1, 0x15ed, 0xb1e1
};

// Report 1: boot keyboard; Report 2: Consumer bits (bit0 Menu/Home, bit1
// Power, bit2 Volume+, bit3 Volume-). Copied from sheng NativeHidInput.cpp.
const uint8_t kVhidDescriptor[] = {
    0x05, 0x01, 0x09, 0x06, 0xa1, 0x01, 0x85, 0x01,
    0x05, 0x07, 0x19, 0xe0, 0x29, 0xe7, 0x15, 0x00, 0x25, 0x01,
    0x75, 0x01, 0x95, 0x08, 0x81, 0x02,
    0x75, 0x08, 0x95, 0x01, 0x81, 0x03,
    0x19, 0x00, 0x29, 0x65, 0x15, 0x00, 0x25, 0x65,
    0x75, 0x08, 0x95, 0x06, 0x81, 0x00,
    0x85, 0x02, 0x05, 0x0c, 0x09, 0x40, 0x09, 0x30, 0x09, 0xe9, 0x09, 0xea, 0x15, 0x00, 0x25, 0x01,
    0x75, 0x01, 0x95, 0x04, 0x81, 0x02,
    0x75, 0x04, 0x95, 0x01, 0x81, 0x03, 0xc0
};

bool is_kernel_pointer(const void *pointer)
{
    const uintptr_t value = (uintptr_t)pointer;
    return value >= (uintptr_t)0xfffff00000000000ULL && value != (uintptr_t)~0ULL;
}

const OSMetaClass *find_meta_class(const char *name)
{
    const OSSymbol *symbol = OSSymbol::withCString(name);
    const OSMetaClass *meta = nullptr;
    if (!symbol) return nullptr;
    meta = OSMetaClass::getMetaClassWithName(symbol);
    symbol->release();
    return meta;
}

struct VhidObject {
    uint8_t familyStorage[kVhidInstanceBytes];
};

class Tb710fuVhidMetaClass final : public OSMetaClass {
public:
    static void *operator new(size_t, void *p) noexcept { return p; }
    Tb710fuVhidMetaClass(const char *name, const OSMetaClass *superClass, unsigned int size)
        : OSMetaClass(name, superClass, size) {}
    OSObject *alloc() const override { return nullptr; }
};

alignas(Tb710fuVhidMetaClass) unsigned char gVhidMetaStorage[sizeof(Tb710fuVhidMetaClass)];
const OSMetaClass *gVhidMetaClass = nullptr;
bool gVhidMetaAttempted = false;
uintptr_t gVhidSlide = 0;
IOService *gVhidDevice = nullptr;
IOService *gVhidProvider = nullptr;
uint64_t *gVhidTable = nullptr;
uint64_t gVhidVtable[kVhidVtableSlots];
bool gVhidStarted = false;

const OSMetaClass *vhid_get_meta_class(const void *)
{
    return gVhidMetaClass;
}

IOReturn vhid_new_report_descriptor(const void *, IOMemoryDescriptor **out)
{
    if (!out) return kIOReturnBadArgument;
    *out = IOBufferMemoryDescriptor::withBytes(kVhidDescriptor, sizeof(kVhidDescriptor), kIODirectionNone);
    return *out ? kIOReturnSuccess : kIOReturnNoMemory;
}

void install_override(uint64_t *table, unsigned slot, const void *function)
{
    const void *raw = ptrauth_strip(function, ptrauth_key_function_pointer);
    table[slot] = (uint64_t)(uintptr_t)ptrauth_sign_unauthenticated(
        raw, ptrauth_key_function_pointer,
        ptrauth_blend_discriminator(&table[slot], kVhidSlotDiversity[slot]));
}

bool adopt_vtable(IOService *device, uint64_t *table)
{
    void *live = ptrauth_strip(*(void **)(void *)device, ptrauth_key_cxx_vtable_pointer);
    if (!live || !is_kernel_pointer(live)) {
        printf("TB710FU vhid: live vtable pointer unusable\n");
        return false;
    }
    for (unsigned i = 0; i < kVhidVtableSlots; ++i) {
        const uint64_t entry = ((const uint64_t *)live)[i];
        const void *raw = ptrauth_strip((const void *)(uintptr_t)entry, ptrauth_key_function_pointer);
        if (!entry || !is_kernel_pointer(raw)) {
            printf("TB710FU vhid: vtable slot %u does not strip to kernel text\n", i);
            return false;
        }
        table[i] = (uint64_t)(uintptr_t)ptrauth_sign_unauthenticated(
            (void *)raw, ptrauth_key_function_pointer,
            ptrauth_blend_discriminator((void *)&table[i], kVhidSlotDiversity[i]));
    }
    install_override(table, kVhidSlotGetMetaClass, (const void *)&vhid_get_meta_class);
    install_override(table, kVhidSlotNewReportDescriptor, (const void *)&vhid_new_report_descriptor);
    void *vptr = ptrauth_sign_unauthenticated(
        (void *)table, ptrauth_key_cxx_vtable_pointer,
        ptrauth_blend_discriminator((void *)device, kMetaClassBaseDiversity));
    *(void **)(void *)device = vptr;
    return true;
}

typedef IOReturn (*VhidHandleReportFn)(IOService *, IOMemoryDescriptor *, uint32_t, uint32_t);

IOReturn submit_home(bool down)
{
    if (!gVhidDevice || !gVhidTable) return kIOReturnNotAttached;
    const unsigned char bytes[2] = {2, static_cast<unsigned char>(down ? 0x01 : 0x00)};
    IOBufferMemoryDescriptor *report = IOBufferMemoryDescriptor::withBytes(
        bytes, sizeof(bytes), kIODirectionNone);
    if (!report) return kIOReturnNoMemory;
    const unsigned slot = kVhidSlotHandleReport;
    void *function = ptrauth_auth_and_resign(
        (void *)(uintptr_t)gVhidTable[slot], ptrauth_key_function_pointer,
        ptrauth_blend_discriminator(&gVhidTable[slot], kVhidSlotDiversity[slot]),
        ptrauth_key_function_pointer, 0);
    IOReturn result = function ? ((VhidHandleReportFn)function)(gVhidDevice, report, 0u, 0u)
                               : kIOReturnNotPermitted;
    report->release();
    return result;
}

bool has_event_driver(IORegistryEntry *parent, unsigned depth)
{
    if (!depth || !parent) return false;
    OSIterator *it = parent->getChildIterator(gIOServicePlane);
    if (!it) return false;
    bool found = false;
    while (OSObject *child = it->getNextObject()) {
        IORegistryEntry *entry = OSDynamicCast(IORegistryEntry, child);
        if (!entry) continue;
        if (entry->metaCast("IOHIDEventDriver")) { found = true; break; }
        if (has_event_driver(entry, depth - 1u)) { found = true; break; }
    }
    it->release();
    return found;
}

IOService *find_hid_resource(void)
{
    OSDictionary *match = IOService::serviceMatching("IOHIDResource");
    if (!match) return nullptr;
    IOService *service = IOService::waitForMatchingService(match, 5000000000ULL);
    match->release();
    return service;
}

const OSMetaClass *ensure_vhid_metaclass(void)
{
    if (gVhidMetaClass) return gVhidMetaClass;
    if (gVhidMetaAttempted) return nullptr;
    const OSMetaClass *super = find_meta_class("IOHIDDevice");
    if (!super) {
        (void)OSKextLoadKextWithIdentifier("com.apple.iokit.IOHIDFamily");
        super = find_meta_class("IOHIDDevice");
    }
    if (!super) return nullptr;
    gVhidMetaAttempted = true;
    if (super->getClassSize() != kVhidInstanceBytes) {
        printf("TB710FU vhid: IOHIDDevice extent 0x%x, expected 0x%x\n",
               (unsigned)super->getClassSize(), kVhidInstanceBytes);
        return nullptr;
    }
    const uintptr_t metaAddr = (uintptr_t)super;
    const uintptr_t slide = metaAddr - kIohidDeviceMetaClassVA;
    const uintptr_t c2Addr = kIohidDeviceC2VA + slide;
    if ((slide & 0x3fffull) != 0 || slide > (1ULL << 30) ||
        c2Addr < 0xfffffff000000000ULL || c2Addr >= 0xffffffff00000000ULL) {
        printf("TB710FU vhid: bad slide 0x%llx meta=0x%llx c2=0x%llx\n",
               (unsigned long long)slide, (unsigned long long)metaAddr,
               (unsigned long long)c2Addr);
        return nullptr;
    }
    gVhidSlide = slide;
    void *handle = OSMetaClass::preModLoad(g_kernel_kmod_info.name);
    if (!handle) {
        printf("TB710FU vhid: preModLoad failed\n");
        return nullptr;
    }
    Tb710fuVhidMetaClass *meta = new (gVhidMetaStorage) Tb710fuVhidMetaClass(
        "Tb710fuVhidDevice", super, (unsigned int)sizeof(VhidObject));
    const OSReturn status = OSMetaClass::postModLoad(handle);
    printf("TB710FU vhid: metaclass=%p super=%p size=0x%x slide=0x%llx postModLoad=%x\n",
           (const void *)meta, (const void *)super, (unsigned)sizeof(VhidObject),
           (unsigned long long)slide, (unsigned)status);
    if (status != kOSReturnSuccess) return nullptr;
    gVhidMetaClass = meta;
    return meta;
}

IOService *create_vhid_device(const OSMetaClass *meta)
{
    VhidObject *object = (VhidObject *)OSObject::operator new(sizeof(VhidObject));
    if (!object) return nullptr;
    memset(object, 0, sizeof(VhidObject));
    const uintptr_t c2Addr = kIohidDeviceC2VA + gVhidSlide;
    printf("TB710FU vhid: constructing object=%p meta=%p c2=0x%llx slide=0x%llx\n",
           (const void *)object, (const void *)meta, (unsigned long long)c2Addr,
           (unsigned long long)gVhidSlide);
    typedef void (*C2Fn)(void *, const OSMetaClass *);
    C2Fn c2 = (C2Fn)ptrauth_sign_unauthenticated((void *)c2Addr, ptrauth_key_function_pointer, 0);
    c2(object, meta);
    IOService *device = reinterpret_cast<IOService *>(object);
    if (!adopt_vtable(device, gVhidVtable)) {
        device->release();
        return nullptr;
    }
    if (!device->init()) {
        printf("TB710FU vhid: init failed\n");
        device->release();
        return nullptr;
    }
    device->setProperty("Product", "TB710FU Virtual HID");
    device->setProperty("VendorID", 0x17EFu, 32);
    device->setProperty("ProductID", 0x0004u, 32);
    device->setProperty("VersionNumber", 0x0100u, 32);
    device->setProperty("Transport", "Virtual");
    device->setProperty("PrimaryUsagePage", 0x01u, 32);
    device->setProperty("PrimaryUsage", 0x06u, 32);
    device->setProperty("Built-In", kOSBooleanTrue);
    device->setProperty("HIDDefaultBehavior", kOSBooleanTrue);
    return device;
}

bool start_device(IOService *device, IOService *provider)
{
    if (!provider) return false;
    if (!device->attach(provider)) {
        printf("TB710FU vhid: attach failed (%p)\n", (const void *)provider);
        return false;
    }
    if (!device->start(provider)) {
        printf("TB710FU vhid: start failed\n");
        device->detach(provider);
        return false;
    }
    device->registerService();
    gVhidProvider = provider;
    return true;
}

void send_home_cycle(unsigned count)
{
    const IOReturn down = submit_home(true);
    IOSleep(80);
    const IOReturn up = submit_home(false);
    if (count <= 4u || (count % 20u) == 0u) {
        printf("TB710FU vhid: home press #%u down=0x%x up=0x%x\n",
               count, (unsigned)down, (unsigned)up);
    }
}

void vhid_worker(void *, wait_result_t)
{
    int enabled = 1;
    if (PE_parse_boot_argn("tb710fu-vhid", &enabled, sizeof(enabled)) && enabled == 0) {
        printf("TB710FU vhid: disabled by tb710fu-vhid=0\n");
        thread_terminate(current_thread());
        return;
    }
    IOSleep(1000);
    printf("TB710FU vhid: starting (transfers=%u)\n", (unsigned)native_legacy_transfer_calls);
    const OSMetaClass *meta = nullptr;
    for (unsigned i = 0; i < 200u && !meta; ++i) {
        meta = ensure_vhid_metaclass();
        if (!meta) IOSleep(100);
    }
    if (!meta) {
        printf("TB710FU vhid: IOHIDDevice metaclass unavailable\n");
        thread_terminate(current_thread());
        return;
    }
    IOService *resource = find_hid_resource();
    IOService *fallback = IOService::getResourceService();
    printf("TB710FU vhid: resource=%p fallback=%p\n", (const void *)resource, (const void *)fallback);
    gVhidDevice = create_vhid_device(meta);
    if (!gVhidDevice ||
        !((resource && start_device(gVhidDevice, resource)) ||
          (fallback && start_device(gVhidDevice, fallback)))) {
        printf("TB710FU vhid: device bring-up failed\n");
        thread_terminate(current_thread());
        return;
    }
    printf("TB710FU vhid: provider=%s\n",
           gVhidProvider && gVhidProvider->getName() ? gVhidProvider->getName() : "?");
    gVhidTable = gVhidVtable;
    gVhidStarted = true;
    printf("TB710FU vhid: device ready (%p)\n", (const void *)gVhidDevice);

    while (__atomic_load_n(&native_legacy_transfer_calls, __ATOMIC_RELAXED) < 2u) {
        IOSleep(200);
    }
    IOSleep(1000);
    for (unsigned i = 0; !has_event_driver(gVhidDevice, 4u); ++i) {
        if ((i % 50u) == 49u) printf("TB710FU vhid: waiting for IOHIDEventDriver\n");
        IOSleep(200);
    }
    unsigned count = 0;
    for (;;) {
        send_home_cycle(++count);
        IOSleep(15000);
        while (!has_event_driver(gVhidDevice, 4u)) IOSleep(500);
    }
}

}  // namespace

extern "C" int tb710fu_vhid_start(void)
{
    if (gVhidStarted) return 0;
    thread_t thread = nullptr;
    if (kernel_thread_start(vhid_worker, nullptr, &thread) != KERN_SUCCESS) {
        printf("TB710FU vhid: worker spawn failed\n");
        return -1;
    }
    thread_deallocate(thread);
    return 0;
}
