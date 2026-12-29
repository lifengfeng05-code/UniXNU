// SPDX-License-Identifier: BSD-2-Clause-Patent
//
// Platform hooks that the shared ArmCpu driver expects a board to provide.
//
// ArmCpu::start() and ArmCpu::psciIdleEnter() call these six symbols. On sheng they come
// from kits/sheng/ShengPlatformPower.cpp, which drives SM8550 PMGR hardware and therefore
// says nothing true about pandora. Until the SM8850 power and display drivers exist this
// file satisfies the link with explicit no-ops: no hardware is touched, the CPU idle path
// reports "nothing is sleeping" and the display path reports "no external display".
//
// Each function is the single definition the kernel links; replace the body with the real
// driver call when the corresponding pandora component lands.
#include <stdbool.h>

/* Set by the platform power driver when the SoC enters system sleep. */
bool sheng_system_sleeping(void) { return false; }

/* True while the scheduler holds work that needs the GPU. */
bool sheng_sched_has_active_gpu_render(void) { return false; }

/* True while a USB-C DisplayPort sink keeps the DPU active. */
bool native_external_display_active(void) { return false; }

/* Panel power-off request from the platform power path. */
void native_legacy_panel_off(void) { }

/* CPU idle entry and exit hooks, called around the PSCI CPU_SUSPEND request. */
void arm64_platform_sleep_hook(unsigned int cpu_id) { (void)cpu_id; }
void arm64_platform_idle_resume_hook(unsigned int cpu_id) { (void)cpu_id; }
