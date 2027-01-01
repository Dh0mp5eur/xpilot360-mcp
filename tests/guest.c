/* A fake game and a fake XBDM in one PowerPC program (qemu-ppc): guest <port> <polls a second, 0 flat out> <pad there> <reads player 2> [letters] [first frame's number]
 * Letters: o, an old build without the frames' times or the memory; n, one without the memory; s, a capture takes 0.3 s;
 * g, the memory grows by 500 KB a second; lb makes it grow by 4 MB a second for 1.5 s, as a loading does. l3 makes this game stutter, r3 freezes it.
 * setmem writes byte by byte with a pause between bytes, as the console's does (worse, on purpose). */
#include <arpa/inet.h>
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "kernel_stub.h"
#include "xdev_control.h"
extern volatile XdevControl xdev_control;
uint32_t __wrap_XamInputGetState(uint32_t, uint32_t, INPUT_STATE *);
static int s_rate, s_there, s_two, s_slow;
uint32_t __real_XamInputGetState(uint32_t u, uint32_t f, INPUT_STATE *s)
{
	(void)f; memset(s, 0, sizeof(*s));
	if (u || !s_there) return 1167;
	s->packet_number = 7; return 0;
}
/* Three front buffers. The "GPU" fills one only while its fence is waited for, or two frames later: every word is the
 * frame's number, so a copy taken too early, or torn, holds more than one. */
#define WORDS (1280 * 736)
static uint32_t s_front[3][WORDS]; static uint32_t s_frame, s_filled;
static void fill(uint32_t to) { for (; s_filled < to; s_filled++) for (int i = 0; i < WORDS; i++) s_front[s_filled % 3][i] = s_filled + 1; }
NTSTATUS __wrap_xsdk_present_begin(uint32_t *, uint32_t); void __wrap_xsdk_present_end(void);
NTSTATUS __real_xsdk_present_begin(uint32_t *a, uint32_t t) { (void)t; *a = 0x1000 + s_frame % 3; return 0; }
void __real_xsdk_present_end(void) { s_frame++; }
uint32_t xsdk_gpu_resolve_bytes(uint32_t w, uint32_t h) { return w * ((h + 31) & ~31u) * 4; }
uint32_t xsdk_gpu_fence(void) { return s_frame; }
NTSTATUS xsdk_gpu_wait(uint32_t f, uint32_t t) { (void)t; if (s_slow) usleep(300000); fill(f); return 0; }
volatile uint32_t *xsdk_present_pixels(uint32_t a) { return s_front[a - 0x1000]; }
int xsdk_launch(const char *path, const void *d, size_t n)
{
	(void)d; (void)n;
	if (strstr(path, "absent")) { errno = ENOENT; return -1; }
	printf("LAUNCHED %s\n", path); fflush(stdout); _exit(0);
}
/* 20 MB in the heap and 10 MB in large blocks, then what grows. The kernel's pages go by 64 KB, as sbrk takes them */
static int s_grows; static volatile uint64_t s_loading;
static uint64_t now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000; }
struct mallinfo mallinfo(void)
{
	static uint64_t begun; const uint64_t now = now_ms(); struct mallinfo m = { 20 << 20, 10 << 20 };

	if (!begun) begun = now;
	if (s_grows) m.uordblks += (now - begun) * 500 * 1024 / 1000;
	if (s_loading) m.hblkhd += (now - s_loading < 1500 ? now - s_loading : 1500) * 4096 * 1024 / 1000;
	return m;
}
NTSTATUS MmQueryStatistics(MM_QUERY_STATISTICS_RESULT *r)
{
	const struct mallinfo m = mallinfo();

	if (r->size != sizeof(*r)) return -1;
	r->title.available_pages = 100000 - (m.uordblks + m.hblkhd + 65535) / 65536 * 16; return 0;
}
/* l3: 0.2 s lost 1 s later, and 0.4 s lost 1 s after the first; r3: no frame any more, 1 s later */
static void stumble(uint32_t buttons)
{
	static uint64_t begun; static uint32_t what, done; const uint64_t ms = now_ms();

	if (buttons & 0x100 && !s_loading) s_loading = ms;
	if (!what && (what = buttons & 0xC0)) begun = ms;
	if (!what || ms < begun + 1000 * (done + 1)) return;
	if (what & 0x80) for (;;) pause();
	if (done < 2) usleep(200000 * ++done);
}
static void *game(void *p)
{
	INPUT_GAMEPAD last = {0}; uint32_t was = 99; (void)p;
	for (;;)
	{
		INPUT_STATE s; uint32_t r = __wrap_XamInputGetState(0, 0, &s), o;
		if (r != was || (!r && memcmp(&last, &s.gamepad, 12)))
			printf("%s %04x %d %d %d %d %d %d\n", r ? "absent" : "pad", s.gamepad.buttons, s.gamepad.left_trigger, s.gamepad.right_trigger,
				s.gamepad.thumb_lx, s.gamepad.thumb_ly, s.gamepad.thumb_rx, s.gamepad.thumb_ry), fflush(stdout);
		if (!r && s.gamepad.buttons == 0x8020) _exit(0);	/* y + back quits this game */
		was = r; last = s.gamepad;
		if (s_two)
		{
			static INPUT_GAMEPAD last2; static uint32_t was2 = 1167;	/* player 2 says nothing until it is there */

			o = __wrap_XamInputGetState(1, 0, &s);
			if (o != was2 || (!o && memcmp(&last2, &s.gamepad, 12)))
				printf("2: %s %04x\n", o ? "absent" : "pad", s.gamepad.buttons), fflush(stdout);
			if (!o && s.gamepad.buttons == 0x8020) _exit(0);
			was2 = o; last2 = s.gamepad;
		}
		if (s_rate)
		{
			uint32_t at;

			__wrap_xsdk_present_begin(&at, 0); __wrap_xsdk_present_end();
			if (s_frame > 2 && s_filled + 2 < s_frame) s_filled = s_frame - 2;	/* the "GPU" went on, unseen */
			usleep(1000000 / s_rate);
			stumble(s.gamepad.buttons | last.buttons);
		}
	}
	return 0;
}
int main(int c, char **v)
{
	int l = socket(AF_INET, SOCK_STREAM, 0), one = 1; pthread_t t; char q[600];
	struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons(atoi(v[1])), .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
	if (c > 5 && strchr(v[5], 'o')) xdev_control.times_address = xdev_control.times_count = 0;
	if (c > 5 && strpbrk(v[5], "on")) xdev_control.memory_address = xdev_control.memory_count = 0;
	s_grows = c > 5 && strchr(v[5], 'g');
	s_slow = c > 5 && strchr(v[5], 's'); if (c > 6) xdev_control.frames = strtoul(v[6], 0, 0);
	s_rate = atoi(v[2]); s_there = atoi(v[3]); s_two = atoi(v[4]);
	setsockopt(l, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
	if (bind(l, (void *)&a, sizeof(a)) || listen(l, 4)) return 1;
	pthread_create(&t, 0, game, 0);
	for (;;)
	{
		FILE *f = fdopen(accept(l, 0, 0), "r+"); unsigned at, n; char h[300];
		setvbuf(f, 0, _IONBF, 0); fputs("201- connected\r\n", f);
		while (fgets(q, sizeof(q), f))
		{
			if (sscanf(q, "getmemex addr=0x%x length=0x%x", &at, &n) == 2)
			{
				fputs("203- binary response follows\r\n", f);
				while (n) { unsigned k = n > 1024 ? 1024 : n; n -= k; fputc(k & 255, f); fputc(k >> 8 | (n ? 0 : 128), f); fwrite((void *)at, 1, k, f); at += k; }
			}
			else if (sscanf(q, "setmem addr=0x%x data=%299[0-9a-f]", &at, h) == 2)
			{
				for (n = 0; h[2 * n]; n++) { unsigned b; sscanf(h + 2 * n, "%2x", &b); *(volatile unsigned char *)(at + n) = b; usleep(300); }
				fprintf(f, "200- set %u bytes\r\n", n);
			}
			else { fputs("200- bye\r\n", f); break; }
		}
		fclose(f);
	}
}
