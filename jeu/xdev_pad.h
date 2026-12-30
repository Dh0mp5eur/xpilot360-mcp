/* Test builds only: a mailbox where the PC leaves controller input, over XBDM's setmem (pc/manette.py).
 * No code is changed in the running game: only this structure's bytes. */
#ifndef XDEV_PAD_H
#define XDEV_PAD_H
#include <stdint.h>

enum { XDEV_PAD_STEPS = 32, XDEV_PAD_LONGEST_MS = 10000, XDEV_PAD_LEAST_POLLS = 2 };

typedef struct
{
	uint32_t ms;
	uint8_t gamepad[12];		/* INPUT_GAMEPAD: buttons, triggers, sticks */
} XdevPadStep;

typedef struct
{
	char signature[8];
	/* The PC's. XBDM writes byte by byte: `send` goes from one number to the next by its last byte alone,
	 * written after everything else, so the game never sees half of a message. */
	uint32_t send;
	/* The game's: the last number taken, and the last played to its end */
	uint32_t taken, finished;
	/* The PC's */
	uint32_t user, count, stay;	/* stay: afterwards, a controller at rest if none is there */
	/* The game's: calls answered, and those with something pressed */
	uint32_t polls, pressed;
	uint32_t reserved[6];
	XdevPadStep steps[XDEV_PAD_STEPS];
} XdevPadMailbox;

_Static_assert(sizeof(XdevPadMailbox) == 64 + 16 * XDEV_PAD_STEPS, "pc/manette.py knows this layout");
#endif
