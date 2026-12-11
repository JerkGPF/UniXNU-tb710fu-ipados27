# L3: External Submodules

Status: **ACTIVE** (`exp/pl001-native-metal-l2-l3`, unlocked after Gate 1 `dev-gate1-clean-boot`).

## Mounted Submodule

- **`external/NativeMetal`**: `https://github.com/UniXNU/NativeMetal.git` (branch `feat/a740-bringup`, pinned commit `60f4f9f39a6e7c9d1e823f0ef8319992a91c89df` — includes all A750 PR #10/#11 & PR #1..#18 fixes, prior to A740-only `nm02`/`nm03`/`nm04a` rewrites).
  - Zero `metal2vulkan`, zero Vulkan/Turnip runtime, zero `libLLVM`.
  - Direct Apple AIR -> Mesa NIR -> Adreno 750 (`0x43051401`) IR3 compiler (`cpp/air-to-nir`), A740/A750 PM4 emitter (`cpp/pm4-a740`), checked C ABI bridge (`rust/native-metal-v2-ffi`, `rust/metal-plan`, `rust/backend-xnu-adreno`), and `arm64e` macOS 27.3 `IOGPUMetalDevice` plugin (`objc/NativeAdrenoMetalV2`).

Physical isolation rule: `external/NativeMetal` remains an independent upstream Git Submodule. Never copy legacy `metal2vulkan`, Turnip, or old `AdrenoMetal` files into this repository.
