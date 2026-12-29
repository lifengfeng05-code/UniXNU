// SPDX-License-Identifier: BSD-2-Clause-Patent
//
// Platform queries that the shared ArmCpu driver expects a board to provide.
//
// ArmCpu::psciIdleEnter() calls these while it weighs a CPU idle request. On sheng they
// come from kits/sheng/ShengPlatformPower.cpp, which drives SM8550 PMGR hardware and
// therefore says nothing true about pandora.
//
// The three CPU idle hooks are function-pointer *variables* in arm64's idle path (see the
// sheng-psci-idle patch on the fork); ArmCpu only calls them when they are set, so NULL is
// the documented "no platform idle support" state. Do not define them as functions: a
// function symbol is never NULL and would install itself as the hook.
//
// Each function below is the single definition the kernel links; replace the body with the
// real driver call when the corresponding pandora component lands.
#include <stdbool.h>
#include <stdint.h>

/* cpu_id_t is the kernel's CPU number type. */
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
