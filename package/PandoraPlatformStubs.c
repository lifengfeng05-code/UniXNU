// SPDX-License-Identifier: BSD-2-Clause-Patent
//
// Platform queries that the shared ArmCpu driver expects a board to provide.
//
// ArmCpu::psciIdleEnter() calls these while it weighs a CPU idle request. On sheng they
// come from kits/sheng/ShengPlatformPower.cpp, which drives SM8550 PMGR hardware and
// therefore says nothing true about pandora.
//
// The three CPU idle hooks (arm64_platform_idle_enter_hook, arm64_platform_idle_resume_hook,
// arm64_platform_sleep_hook) are NOT here: patches/xnu/pandora-psci-idle-hooks.patch defines
// them in osfmk/arm64/cpu.c, so both the native and the fileset reference build resolve them.
// Defining them again would be a duplicate symbol.
//
// Each function below is the single definition the kernel links; replace the body with the
// real driver call when the corresponding pandora component lands.
#include <stdbool.h>

/* True while a USB-C DisplayPort sink keeps the DPU active. */
bool native_external_display_active(void) { return false; }

/* Panel power-off request from the platform power path. */
void native_legacy_panel_off(void) { }

/* Set by the platform power driver when the SoC enters system sleep. */
bool sheng_system_sleeping(void) { return false; }

/* True while the scheduler holds work that needs the GPU. */
bool sheng_sched_has_active_gpu_render(void) { return false; }
