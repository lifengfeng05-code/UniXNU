// SPDX-License-Identifier: BSD-2-Clause-Patent
//
// Platform hooks that the shared ArmCpu driver expects a board to provide.
//
// ArmCpu::start() reads these symbols and ArmCpu::psciIdleEnter() calls them when they are
// set. On sheng they come from kits/sheng/ShengPlatformPower.cpp and the sheng PSCI idle
// patch, which drive SM8550 PMGR hardware and therefore say nothing true about pandora.
//
// This file defines every hook as NULL, which is the documented "no platform support"
// state: the idle path keeps its default behaviour and the display and power queries
// report nothing. Each definition is the single place where the real SM8850 driver call
// goes once that component exists.
#include <stdbool.h>
#include <stdint.h>

/* Types as declared by sheng-psci-idle.patch in osfmk/arm64/pac_asm.h's translation unit:
 * cpu_id_t is the kernel's uint32_t alias for a CPU number. */
typedef uint32_t cpu_id_t;

/* CPU idle entry: returns true when the platform took the CPU down. */
bool (*arm64_platform_idle_enter_hook)(cpu_id_t cpu_id, bool no_local_timer,
                                       bool (*migrate_local_timers)(void)) = 0;

/* CPU idle exit, called to restore GICv3 CPU-IF state after a platform idle. */
void (*arm64_platform_idle_resume_hook)(cpu_id_t cpu_id) = 0;

/* Called around the PSCI CPU_SUSPEND request. */
void (*arm64_platform_sleep_hook)(cpu_id_t cpu_id) = 0;

/* True while a USB-C DisplayPort sink keeps the DPU active. */
bool native_external_display_active(void) { return false; }

/* Panel power-off request from the platform power path. */
void native_legacy_panel_off(void) { }

/* Set by the platform power driver when the SoC enters system sleep. */
bool sheng_system_sleeping(void) { return false; }

/* True while the scheduler holds work that needs the GPU. */
bool sheng_sched_has_active_gpu_render(void) { return false; }
