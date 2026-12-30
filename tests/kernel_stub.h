/* The part of xsdk/kernel.h xdev_pad.c needs, for the PC test */
#include <stdint.h>
typedef struct { uint16_t buttons; uint8_t left_trigger, right_trigger; int16_t thumb_lx, thumb_ly, thumb_rx, thumb_ry; } INPUT_GAMEPAD;
typedef struct { uint32_t packet_number; INPUT_GAMEPAD gamepad; } INPUT_STATE;
/* and what xdev_control.c needs: guest.c's */
typedef int32_t NTSTATUS;
#define NT_SUCCESS(s) ((s) >= 0)
#define xsdk_log_write(...) (void)(printf(__VA_ARGS__), puts(""), fflush(stdout))
#include <stdio.h>
uint32_t xsdk_gpu_resolve_bytes(uint32_t w, uint32_t h);
uint32_t xsdk_gpu_fence(void);
NTSTATUS xsdk_gpu_wait(uint32_t fence, uint32_t timeout_ms);
volatile uint32_t *xsdk_present_pixels(uint32_t address);
int xsdk_launch(const char *path, const void *data, size_t size);
/* exit() here would wait for the lock of the FILE the fake XBDM's thread is reading from: nothing of the kind in a real game */
#include <unistd.h>
#define exit _exit
