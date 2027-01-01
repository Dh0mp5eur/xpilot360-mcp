/* Test builds only: the PC asks for a still copy of a frame, or for the game to end and start another title (pc/console.py). */
#ifndef XDEV_CONTROL_H
#define XDEV_CONTROL_H
#include <stdint.h>

typedef struct
{
	char signature[8];
	uint32_t frames;			/* the game's: frames presented, so a hang shows */
	/* The PC adds one to shot_want by its last byte alone; the game answers with shot_done, all else written before. */
	uint32_t shot_want, shot_done, shot_address, shot_bytes, shot_width, shot_height, shot_error;
	/* The same, exit_path written first; empty: just end, the console goes to its default dashboard. exit_error: errno where the title couldn't be started; the game goes on. */
	uint32_t exit_want, exit_error;
	char exit_path[128];
	/* The game's, never changed; 0 in builds from before 4.5.0. times[n % times_count] is the time in microseconds between
	 * the ends of frames n - 1 and n, written before `frames` goes from n to n + 1: below `frames`, all are complete. */
	uint32_t times_address, times_count;
	uint32_t reserved[2];
} XdevControl;

/* In a time: the game stood still for the PC (a picture was copied), so it says nothing of the game's own pace */
#define XDEV_TIME_PAUSED 0x80000000u

_Static_assert(sizeof(XdevControl) == 192, "pc/console.py knows this layout");
#endif
