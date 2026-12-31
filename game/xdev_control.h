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
	uint32_t reserved[4];
} XdevControl;

_Static_assert(sizeof(XdevControl) == 192, "pc/console.py knows this layout");
#endif
