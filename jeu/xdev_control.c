/* The game links with -Wl,--wrap=xsdk_present_begin,--wrap=xsdk_present_end. See xdev_control.h.
 * XBDM reads a front buffer through the processor's cache, which the GPU goes round: pieces of older frames show.
 * So the game copies the finished frame itself, from the uncached view, into ordinary memory. */
#include <errno.h>
#include <stdlib.h>
#include "xdev_control.h"
#ifdef XDEV_PAD_HOST_TEST
#include "../tests/kernel_stub.h"
#else
#include <xsdk/gpu.h>
#include <xsdk/log.h>
#include <xsdk/present.h>
#include <xsdk/xam.h>
#endif

enum { WIDTH = 1280, HEIGHT = 720, GPU_TIMEOUT_MS = 1000 };

volatile XdevControl xdev_control __attribute__((aligned(64), used)) = { .signature = "KYCTL01" };
static uint32_t s_address, s_exit_seen;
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

void __wrap_xsdk_present_end(void)
{
	const uint32_t shot = xdev_control.shot_want, leave = xdev_control.exit_want;

	/* The next frame can't take this buffer: xsdk_present_begin, on this same thread, hands it out. */
	__real_xsdk_present_end();
	xdev_control.frames++;
	if (shot != xdev_control.shot_done)
	{
		xdev_control.shot_error = copy_frame();
		__sync_synchronize();
		xdev_control.shot_done = shot;
	}
	if (leave != s_exit_seen)
	{
		char path[sizeof(xdev_control.exit_path)];

		__sync_synchronize();
		s_exit_seen = leave;
		for (unsigned i = 0; i < sizeof(path); i++)
			path[i] = xdev_control.exit_path[i];
		path[sizeof(path) - 1] = 0;
		xsdk_log_write("[essai] the PC ends the game, for %s", path[0] ? path : "the default dashboard");
		if (!path[0])
			exit(0);		/* as when one quits: the console goes where it is set to */
		(void)xsdk_launch(path, 0, 0);
		xdev_control.exit_error = (uint32_t)errno;		/* it came back: it couldn't */
		xsdk_log_write("[essai] it can't be started: errno %d", errno);
	}
}
