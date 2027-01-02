# xpilot360-mcp

[Français](README.fr.md)

**An MCP server to drive and test your own ports on a real Xbox 360.** An assistant sends the test build, launches it, presses
buttons on the controller, sees the picture, measures the speed, closes the game and reads its log. It can also be used from the
command line.

> **Not for just any game**: only for games you compile yourself with [xSDK](https://github.com/xenosworks/xsdk).

## MCP server

Once the game is prepared (next section), copy `examples/mcp.json` to `.mcp.json` at the root of your project (keep it out of
Git: it contains the console's address).

| Tool | Effect |
|---|---|
| `xbox_status` | what is running |
| `xbox_launch` | backup, upload if the program has changed, launch; picks up a test that is already running |
| `xbox_upload` | sends the program and the data that have changed (`data` in the `.toml`), without launching; creates the game's folder if it is missing |
| `xbox_press` | plays button presses, returns the picture |
| `xbox_screenshot` | returns the picture |
| `xbox_until` | presses until a known screen appears, returns the picture |
| `xbox_verify` | says whether this is a known screen, returns the picture |
| `xbox_measure` | frames per second, and the stutters: the longest frame, the frames that took too long, and when; the memory, and whether it rises steadily; can press buttons meanwhile |
| `xbox_close` | closes the game, returns the log, the crashes and the path of the recorded scenario |
| `xbox_log` | copies the log to the PC even without a session, once the game is closed (the console may refuse it before); returns the end of it, or the lines that contain a given text |
| `xbox_run_scenario` | a whole test run, repeatable |

The assistant can only launch the games named in the configuration: it chooses no path, no file and no memory address.

`xbox_until` and `xbox_verify` work during a session, and only with the screens declared as `[landmark.…]` in the game's `.toml`
(their descriptions list them). They do what the `until` and `verify` scenario orders do; a screen that does not match is an
answer for `xbox_verify`, and `xbox_until` returns the last picture when it gives up.

Tool arguments:

| Argument | Tools | Meaning |
|---|---|---|
| `game` | `xbox_launch`, `xbox_upload`, `xbox_log`, `xbox_run_scenario` | the game; not needed if there is only one |
| `buttons` | `xbox_press`, `xbox_until`, `xbox_measure` | the presses to play (for `xbox_until`, one round of them; for `xbox_measure`, none by default) |
| `pad` | `xbox_press`, `xbox_until`, `xbox_measure` | the controller that presses, 1 or 2; 1 by default (see "Controller 2") |
| `screen` | `xbox_until`, `xbox_verify` | the name of a landmark |
| `most` | `xbox_until` | rounds of presses at most, 0 to 99 |
| `wait` | `xbox_press`, `xbox_screenshot` | seconds to wait before the picture |
| `image` | `xbox_press` | return the picture afterwards (yes by default) |
| `name` | `xbox_screenshot` | file name for the picture |
| `seconds` | `xbox_measure` | duration, 10 by default |
| `search` | `xbox_log` | keep only the lines that contain this text |
| `lines` | `xbox_log` | number of lines returned, 40 by default |
| `scenario` | `xbox_run_scenario` | the orders of the scenario |
| `resume` | `xbox_status` | resume after the console went silent, only once the user has looked at the screen |

## Controller 2

`pad=2` in `xbox_press`, `xbox_until` and `xbox_measure`, or `pad2` before the presses in a scenario (`press pad2 start:120`), presses on
controller 2, for example to join a two-player game. Without it, controller 1 presses.

- **Only one controller is simulated at a time.** Pressing on one unplugs the other, unless a real one is switched on: the game may
  pause. The tool says so at each change, but cannot tell whether a real controller is there. To switch freely between the two,
  leave two real controllers on, without touching them.
- **A game that does not read controller 2** never plays the press: the tool refuses it after about 5 s, drops it, and controller
  1 works again. In a scenario, this is a failure.
- **Pressing on both at the same time is not possible**, nor is keeping both simulated: `game/` would have to change.

## Recording a session

What succeeds during a session (`xbox_press`, `xbox_screenshot`, `xbox_until`, `xbox_verify`, `xbox_measure`) is written as a
scenario in `results/<date>/scenario.txt`, to replay with `xbox_run_scenario` or `pc/xpilot.py run`. The file is rewritten after
every order, so it is there even if the console goes silent or the server stops; `xbox_close` gives its path. No order, no file.

- **Waits**: the time really passed since the last order noted, the assistant's thinking included, cut at 30 s (the real time is
  then given in a comment: raise the value by hand if a loading needs it). A `wait` that was asked for is never shortened. A
  replay is therefore slower than needed, and can only be too fast after a long silence in the session.
- The picture returned by `xbox_press` becomes `capture view`.
- A refused order is not noted. Two things are left as comments: an `xbox_until` that gave up (its presses are **not** replayed,
  so the replay may diverge) and an `xbox_verify` that answered no.
- A press after which the game is found closed becomes `press_last`; if the log shows a crash, it becomes a comment. A game
  closed by hand just after a press is taken to have been closed by that press.
- A session picked up on a running game says so at the top: its scenario does not start from the beginning.

## Frame times

`xbox_measure` and the `measure` order give the average, then what an average hides:

```
measure: 29.4 frames per second over 10 s
frames: usually 33.3 ms, longest 183.4 ms at 6.2 s
too long (over 41.7 ms): 3 of 294: 66.7 ms at 2.1 s, 183.4 ms at 6.2 s, 50.0 ms at 8.0 s
```

- **What is measured**: the time between the ends of two frames on the game's side (`xsdk_present_end`), **not what the TV shows**.
  A finished frame waits for the screen's refresh, so a small irregularity may not be visible.
- **Too long**: half a refresh of a 60 Hz screen (8.3 ms) more than the usual time, which is the median of the measure. That is
  about 25 ms at 60 frames per second and 41.7 ms at 30. A game that is slow all the time has no stutter: look at the average.
- **When**: seconds from the start of the measure, to within about a frame.
- **Measuring a loading**: `xbox_measure` with `buttons` (`measure 20 a:120` in a scenario) presses once the measure has begun.
  `xbox_press` followed by a measure misses the loading: it only returns when the game has read the whole press, and a game that is
  loading does not read the controller. The presses must not last longer than the measure. If the game has not read all of them at
  the end, the tool says so; if it has read nothing, the order fails, but what was measured is kept.
- **Captures** stop the game: the frame after one is counted apart, never as a stutter.
- **Game frozen or loading at the end**: the last frame is not over, so the tool estimates how long it has lasted.
- **In the game**: 256 KB of memory, for the last 65536 frames (18 minutes at 60 per second). Nothing is read during the
  measure, and nothing is logged, allocated or waited for at each frame.
- **A test build from before 4.5.0** still works, with the average alone and a message: rebuild it to get the frame times.

## Memory

`xbox_measure` and the `measure` order also give the memory, to spot leaks:

```
memory: malloc 41.2 MB at the start, 42.2 MB at the end, highest 44.0 MB at 12.0 s, +512 KB per minute
memory: free 380.1 MB at the start, 379.1 MB at the end, lowest 377.0 MB at 12.0 s, +512 KB per minute taken
memory: steady rise until the end: malloc 498 KB per minute, pages taken 505 KB per minute. Not a proof of a leak: a loading or a cache does it too, measure for longer
```

| | Counts | Does not count |
|---|---|---|
| `malloc` (`mallinfo`) | the blocks not yet freed (`malloc`, `new`), small and large, with malloc's own overhead | what does not go through malloc: textures and other GPU memory (`xsdk_gpu_alloc`), thread stacks, `mmap`, the program and its static variables |
| `free` (`MmQueryStatistics`) | the 4 KB pages that the kernel has left for the game: textures, stacks and the program are all in what was taken | what happens inside memory already taken: a freed small block often stays with the game, and a small leak may fill old holes before taking a page |

- **A leak in textures** shows in `free` alone; a small leak in blocks shows in `malloc` first.
- **The heap is not taken in one block**: xSDK only reserves addresses at the start, and takes pages as the heap grows. But a game
  that allocates one big block and shares it out itself hides its leaks from both numbers.
- **Per minute**: from start to end, so a single loading counts in it. **Steady rise**: the measure is cut in six, and the
  lowest of each part is above that of the part before; its rate leaves out the first part, and less than 16 KB after it is not reported. It needs 30 s or more. Memory that
  rises and then stays level is not reported, nor is a leak that comes in rare steps, for example one at each loading:
  for that one, come back to the same place after each loading, measure, and compare the ends.
- **When**: the game looks about once a second, as a frame ends, never at each frame, because `mallinfo` holds malloc's lock
  while it goes through the free blocks. The start is the last look before the measure. A peak between two looks, or during a
  loading that shows no frame, is not seen. `slowest_read_ms` in the report says what the slowest look cost the game.
- **The first capture** takes 3.6 MB, kept until the game ends: take one before measuring, not during.
- **In the game**: 20 KB more, for the last 1024 looks (17 minutes).
- **A test build from before 4.7.0** still works, with a message that the memory is not available: **rebuild the test build** to get it.

## The report

`results/<date>/report.json` says what happened. So that two runs can be compared later, it also keeps:

- `program`: the digest of the test program, the same as in `uploads.json`. Missing when a session picks up a game that is
  already running: nothing tells which build it is.
- `scenario`: the path of `scenario.txt`, the scenario that was run, or the one recorded from the session.
- `measure_seconds`: the duration asked for each of the `measures`, in the same order.
- `measure_frames` (since 4.5.0): the frame times of each of the `measures`, in the same order, or `null` when the test build does not
  give them. `worst` lists the 10 longest of the frames that took `too_long`, in order of time. `longest_ms` and `too_long` leave
  out the frames in `after_capture`, and the one that was not over (`frozen_at_end_s`).
- `measure_memory` (since 4.7.0): the memory during each of the `measures`, in the same order, or `null` when the test build does not
  give it. Sizes are in KB. `steady_per_minute_kb` is 0 when there is no steady rise, and `null` when the measure is too short to tell.

Reports from before 4.3.0 do not have all of these. Nothing compares two runs yet.

## Adding it to a port

1. In its `CMakeLists.txt`, after the target, then build in another folder with `-DXPILOT_DIR=<this folder>`:

   ```cmake
   if(XPILOT_DIR)
     include(${XPILOT_DIR}/game/xpilot.cmake)
     xpilot_add(default)
   endif()
   ```

   Without `XPILOT_DIR`, nothing is added. **Never publish a test build**: any PC on the
   network can drive it.
2. Copy `examples/game.toml` into the project and fill it in.
3. Configure the MCP server (previous section), or use the command line.

## Command line

The same code, without an assistant, for example to replay a scenario:

```sh
XBOX_HOST=<address> pc/xpilot.py status
XBOX_HOST=<address> pc/xpilot.py run mygame.toml menu.txt
XBOX_HOST=<address> pc/xpilot.py upload mygame.toml
XBOX_HOST=<address> pc/xpilot.py log mygame.toml
```

`status` shows what is running, `run` runs a whole scenario, `upload` sends the test program and the data without launching,
`log` copies and prints the game's log. A fifth command, `mcp`, starts the MCP server (see `examples/mcp.json`).

`pc/pad.py` describes the buttons, `ORDERS` in `pc/session.py` the scenario orders. Pictures, save backups, log and report go
to `results/<date>/` next to the `.toml`.

A press is written `<buttons joined by +>:<milliseconds>`. Buttons: `a b x y lb rb start back l3 r3 up down left right`, and
`none` (nothing pressed). Triggers: `lt=` `rt=` (0 to 255). Sticks: `lx=` `ly=` `rx=` `ry=` (-32768 to 32767).

Scenario orders, one per line (`#` starts a comment), as in `examples/menu.txt`:

| Order | Meaning |
|---|---|
| `wait 20` | wait 20 seconds |
| `press right:120 none:300 a:120` | press these buttons |
| `press pad2 start:120` | the same on controller 2; `pad2` also goes before the presses of `until`, `measure` and `press_last` |
| `capture menu` | take a picture named `menu` |
| `measure 10` | measure the frame rate, the frame times and the memory for 10 seconds |
| `measure 20 a:120` | the same for 20 seconds, pressing once the measure has begun |
| `until menu 6 a:120` | press until the screen `[landmark.menu]` of the `.toml` appears, 6 times at most |
| `verify menu` | fail if this is not that screen |
| `press_last a:120` | this press must close the game |

A landmark is a screen to recognise, by an area of it that never changes.

## Contents

| Folder | Role |
|---|---|
| `game/` | two C files added to the test build (`--wrap`): not a line of the game to change |
| `pc/` | the MCP server and the command line, connected to the console through XBDM (port 730) |
| `tests/run.sh` | everything on the PC: the game-side code in PowerPC under `qemu`, against a fake console (about 90 s; run it on its own, it depends on timing) |
| `examples/` | a game's description file, a scenario, the MCP server configuration |

You need: a console that runs unsigned code, with the Xbdm plugin and Aurora or Omni360; a game made with xSDK that reads the
controller with `XamInputGetState` and displays in 1280x720 through `xsdk_present` (vulkan4xenon does); on the PC, Linux,
Python 3.11 and Pillow. For the tests: `qemu-ppc` and `powerpc-linux-gnu-gcc`.

## Precautions

- One connection at a time, even between two programs; nothing stays open between two requests.
- At the console's first silence, everything stops until a human has looked at the screen.
- Deletes nothing, never touches `default.xex`, keeps on the PC (`replaced/`) any replaced file that it had not
  sent itself, never starts on top of another game.
- "PASSED" means "no error": look at the pictures. They show what the game computed, not the HDMI output or the sound.
- A screen capture stops the game for about 0.2 s.

## Status

Version 4.0.0 tried on 31 December 2026 on one console (Jasper, kernel 17559) with one game (Driver), through the MCP server:
`xbox_status`, `xbox_upload` (the program only), a whole scenario, a session (launch, presses, capture, measurement, closing)
and `xbox_log` with a search, after closing. Back to the Omni360 dashboard, no crash.

Not yet tried on a console: sending a game's data (`data` in the `.toml`), Aurora as the starting point, and the stop on silence during a test (only seen with a console that was unreachable before the launch). Tried on
2 January 2027 with Driver: the PC program run by hand (`run`), and the triggers in game (the car speeds up, then brakes).
`xbox_log` while Driver is running: the console refuses it (`414- access denied`), the session goes on; the log can be read after closing.

Version 4.1.0 adds `xbox_until` and `xbox_verify`. `xbox_until` tried on 1 and 2 January 2027 on a real console with Driver,
`xbox_verify` on 2 January: a yes and a no, both right.

Version 4.2.0 records a session as a scenario. Tried on 1 January 2027 on a real console with Driver: a session was recorded
(`xbox_close` gave the file) and that file was replayed. On 2 January, a press that closed the game was noted as
`press_last`: the tool first says that the game no longer answers, then `xbox_status` or `xbox_close` sees it closed. That file was not replayed. The other cases (refused order, resumed session, silence, crash) were only tested against the fake console.

Version 4.3.0 adds the program, the scenario and the durations to the report. Tried on 1 and 2 January 2027 on a
real console with Driver, sessions and scenarios.

Version 4.4.0 adds controller 2. Tried on 1 January 2027 on a real console with Driver and two real controllers on: controllers 2, 1
and 2 in turn moved through the menu, neither was seen unplugged, and the recorded session replayed with the same pictures.
**Not yet tried on a console**: without a real controller, a game that does not read controller 2, a two-player game.
`press_last pad2` tried on 2 January 2027: controller 2 closed the game from its menu.

Version 4.5.0 adds the frame times. Tried on 1 and 2 January 2027 on a real console with Driver: in the menu, while driving (60 s),
across a loading (75 s) and for 10 minutes. **Not yet tried on a console**: a game frozen at the end of the measure. `game/` has changed: **rebuild the test build** to get them.

Version 4.6.0 adds presses during a measure. Tried on 2 January 2027 on a real console with Driver: a city chosen with `buttons`, its
loading (about 4 s) seen from the start of a 20 s measure; then in a scenario, with `pad2`, and with presses not over at the end.
**Not yet tried on a console**: presses not read at all. `game/` has not changed: no need to rebuild. `xbox_measure` is no longer declared read-only: an assistant may ask before using it.

Version 4.7.0 adds the memory. Tried on 2 January 2027 on a real console with Driver: 30 s in the menu, 60 s of driving, three loadings of the
same city in a row, 60 s without moving; a look cost the game 0.04 ms at most. **Not yet tried on a console**: a real leak, a measure of several
minutes, a build from before 4.7.0. `game/` has changed: **rebuild the test build** to get it.

## Coming from version 3

Arguments, orders, buttons, commands, folders and files now have English names. In a port: include `game/xpilot.cmake` and call
`xpilot_add`; in the `.toml`, `[repere.…]` becomes `[landmark.…]`; rewrite your scenarios; rename `envois.json` to `uploads.json`.

## Sources and licence

The idea of an MCP server to see and drive the console comes from
[xbox360-dev-loop](https://github.com/brooklynDev/xbox360-dev-loop) (MIT); no code was taken from it.

MIT, see `LICENSE`. Independent project, not affiliated with Microsoft. Written with the help of Claude (Anthropic).
