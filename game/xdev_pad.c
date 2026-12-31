/* The game links with -Wl,--wrap=XamInputGetState: its calls come here. See xdev_pad.h. */
#include <string.h>
#include <time.h>
#include "xdev_pad.h"
#ifdef XDEV_PAD_HOST_TEST
#include "../tests/kernel_stub.h"
#else
#include <xsdk/kernel.h>
#include <xsdk/log.h>
#endif

volatile XdevPadMailbox xdev_pad __attribute__((aligned(64), used)) = { .signature = "KYPAD01" };

/* The message being played: a copy, so the PC can write the next one. One thread reads the controllers. */
static struct
{
	XdevPadStep steps[XDEV_PAD_STEPS];
	uint32_t user, count, stay, step, step_polls;
	uint64_t step_started;
	int started;
} s_play;

uint32_t __real_XamInputGetState(uint32_t user_index, uint32_t flags, INPUT_STATE *state);
uint32_t __wrap_XamInputGetState(uint32_t user_index, uint32_t flags, INPUT_STATE *state);

static uint64_t milliseconds(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC, &t);
	return (uint64_t)t.tv_sec * 1000 + (uint64_t)t.tv_nsec / 1000000;
}

static void take(uint32_t number)
{
	__sync_synchronize();
	s_play.user = xdev_pad.user;
	s_play.count = xdev_pad.count <= XDEV_PAD_STEPS ? xdev_pad.count : 0;
	s_play.stay = xdev_pad.stay;
	for (uint32_t i = 0; i < s_play.count; i++)
	{
		s_play.steps[i].ms = xdev_pad.steps[i].ms;
		if (s_play.steps[i].ms > XDEV_PAD_LONGEST_MS)
			s_play.steps[i].ms = XDEV_PAD_LONGEST_MS;
		for (int j = 0; j < 12; j++)
			s_play.steps[i].gamepad[j] = xdev_pad.steps[i].gamepad[j];
	}
	s_play.step = s_play.step_polls = 0;
	s_play.started = 0;
	xdev_pad.taken = number;
}

uint32_t __wrap_XamInputGetState(uint32_t user_index, uint32_t flags, INPUT_STATE *state)
{
	static const uint8_t rest[12];
	static uint32_t packet = 0x40000000;
	uint32_t result = __real_XamInputGetState(user_index, flags, state);
	const uint32_t number = xdev_pad.send;

	if (number != xdev_pad.taken)
		take(number);
	if (!xdev_pad.taken || user_index != s_play.user || !state)
		return result;

	if (s_play.step < s_play.count)
	{
		const uint64_t now = milliseconds();

		if (!s_play.started)
		{
			s_play.started = 1;
			s_play.step_started = now;
		}
		/* Long enough, and seen by the game even when one of its frames lasts longer than the step */
		if (s_play.step_polls >= XDEV_PAD_LEAST_POLLS && now - s_play.step_started >= s_play.steps[s_play.step].ms)
		{
			s_play.step++;
			s_play.step_polls = 0;
			s_play.step_started = now;
		}
	}
	if (s_play.step < s_play.count)
	{
		const uint8_t *pad = s_play.steps[s_play.step].gamepad;

		s_play.step_polls++;
		xdev_pad.polls++;
		if (memcmp(pad, rest, sizeof(rest)))
			xdev_pad.pressed++;
		state->packet_number = ++packet;
		memcpy(&state->gamepad, pad, sizeof(state->gamepad));
		return 0;
	}
	if (xdev_pad.finished != xdev_pad.taken)
		xdev_pad.finished = xdev_pad.taken;
	if (result && s_play.stay)
	{
		memset(state, 0, sizeof(*state));
		state->packet_number = packet;
		return 0;
	}
	return result;
}
