/* The game links with -Wl,--wrap=xsdk_present_begin,--wrap=xsdk_present_end. See xdev_control.h.
 * XBDM reads a front buffer through the processor's cache, which the GPU goes round: pieces of older frames show.
 * So the game copies the finished frame itself, from the uncached view, into ordinary memory. */
#include <errno.h>
#include <stdlib.h>
#include <time.h>
#include "xdev_control.h"
#ifdef XDEV_PAD_HOST_TEST
#include "../tests/kernel_stub.h"
#else
#include <malloc.h>
#include <xsdk/gpu.h>
#include <xsdk/kernel.h>
#include <xsdk/log.h>
#include <xsdk/present.h>
#include <xsdk/xam.h>
#endif

enum { WIDTH = 1280, HEIGHT = 720, GPU_TIMEOUT_MS = 1000, TIMES = 65536 };		/* TIMES: a power of two, as `frames` wraps; 18 minutes at 60 a second */

/* mallinfo holds malloc's lock while it walks the free blocks: not for every frame. 1024 readings: 17 minutes */
#ifndef XDEV_MEMORY_EVERY_US
#define XDEV_MEMORY_EVERY_US 1000000u
#endif
enum { MEMORIES = 1024 };

static volatile uint32_t s_times[TIMES];
static volatile XdevMemory s_memory[MEMORIES];
volatile XdevControl xdev_control __attribute__((aligned(64), used)) = {
	.signature = "KYCTL01", .times_address = (uint32_t)s_times, .times_count = TIMES,
	.memory_address = (uint32_t)s_memory, .memory_count = MEMORIES
};
static uint32_t s_address, s_exit_seen, s_last_us, s_paused = 1, s_memories, s_memory_us;
static uint32_t *s_copy;

NTSTATUS __real_xsdk_present_begin(uint32_t *address, uint32_t timeout_ms);
NTSTATUS __wrap_xsdk_present_begin(uint32_t *address, uint32_t timeout_ms);
void __real_xsdk_present_end(void);
void __wrap_xsdk_present_end(void);

NTSTATUS __wrap_xsdk_present_begin(uint32_t *address, uint32_t timeout_ms)
{
	const NTSTATUS status = __real_xsdk_present_begin(address, timeout_ms);

	if (NT_SUCCESS(status))
		s_address = *address;
	return status;
}

static uint32_t copy_frame(void)
{
	const uint32_t bytes = xsdk_gpu_resolve_bytes(WIDTH, HEIGHT);
	volatile const uint32_t *from;

	if (!s_address)
		return EAGAIN;
	if (!s_copy && !(s_copy = malloc(bytes)))
		return ENOMEM;
	if (!NT_SUCCESS(xsdk_gpu_wait(xsdk_gpu_fence(), GPU_TIMEOUT_MS)))
		return ETIMEDOUT;
	from = xsdk_present_pixels(s_address);
	for (uint32_t i = 0; i < bytes / 4; i++)
		s_copy[i] = from[i];
	xdev_control.shot_address = (uint32_t)(uintptr_t)s_copy;
	xdev_control.shot_bytes = bytes;
	xdev_control.shot_width = WIDTH;
	xdev_control.shot_height = HEIGHT;
	return 0;
}

static uint32_t clock_us(void)
{
	struct timespec t;

	(void)clock_gettime(CLOCK_MONOTONIC, &t);
	return (uint32_t)t.tv_sec * 1000000u + (uint32_t)t.tv_nsec / 1000u;		/* wraps: only differences are used */
}

/* At every frame: one reading of the processor's time base, one word written. No log, no allocation, no wait. */
static void count_frame(void)
{
	const uint32_t now = clock_us();
	uint32_t us;

	us = s_last_us ? now - s_last_us : 0;
	if (us >= XDEV_TIME_PAUSED)
		us = XDEV_TIME_PAUSED - 1;
	s_times[xdev_control.frames % TIMES] = s_paused ? us | XDEV_TIME_PAUSED : us;
	s_last_us = now;
	s_paused = 0;
	__sync_synchronize();
	xdev_control.frames++;
}

/* After count_frame. Its cost falls in the next frame's time, so it is noted too. */
static void note_memory(void)
{
	volatile XdevMemory *const to = &s_memory[s_memories % MEMORIES];
	MM_QUERY_STATISTICS_RESULT pages;
	struct mallinfo heap;

	if (s_last_us - s_memory_us < XDEV_MEMORY_EVERY_US)
		return;
	s_memory_us = s_last_us;
	pages.size = sizeof(pages);
	if (!NT_SUCCESS(MmQueryStatistics(&pages)))
		return;
	heap = mallinfo();
	to->at_us = s_last_us;
	to->free_pages = pages.title.available_pages;
	to->malloc_bytes = (uint32_t)heap.uordblks + (uint32_t)heap.hblkhd;		/* in the heap, and the large blocks mapped apart */
	to->read_us = clock_us() - s_last_us;
	__sync_synchronize();
	to->frame = xdev_control.frames - 1;
	s_memories++;
}

void __wrap_xsdk_present_end(void)
{
	const uint32_t shot = xdev_control.shot_want, leave = xdev_control.exit_want;

	/* The next frame can't take this buffer: xsdk_present_begin, on this same thread, hands it out. */
	__real_xsdk_present_end();
	count_frame();
	note_memory();
	if (shot != xdev_control.shot_done)
	{
		xdev_control.shot_error = copy_frame();
		__sync_synchronize();
		xdev_control.shot_done = shot;
		s_paused = 1;
	}
	if (leave != s_exit_seen)
	{
		char path[sizeof(xdev_control.exit_path)];

		__sync_synchronize();
		s_exit_seen = leave;
		for (unsigned i = 0; i < sizeof(path); i++)
			path[i] = xdev_control.exit_path[i];
		path[sizeof(path) - 1] = 0;
		xsdk_log_write("[test] the PC ends the game, for %s", path[0] ? path : "the default dashboard");
		if (!path[0])
			exit(0);		/* as when one quits: the console goes where it is set to */
		(void)xsdk_launch(path, 0, 0);
		xdev_control.exit_error = (uint32_t)errno;		/* it came back: it couldn't */
		xsdk_log_write("[test] it can't be started: errno %d", errno);
	}
}
