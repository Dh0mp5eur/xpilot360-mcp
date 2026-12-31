# xpilot360-mcp

[Français](README.fr.md)

**An MCP server to drive and test your own ports on a real Xbox 360.** An assistant sends the test build, launches it, presses
buttons on the controller, sees the picture, measures the speed, closes the game and reads its log. It can also be used from the
command line.

> **Some names are French**: the tool arguments, the controller buttons and the scenario orders. The messages are in English, and
> this page explains the names you need.

> **Not for just any game**: only for games you compile yourself with [xSDK](https://github.com/xenosworks/xsdk).

## MCP server

Once the game is prepared (next section), copy `exemples/mcp.json` to `.mcp.json` at the root of your project (keep it out of
Git: it contains the console's address).

| Tool | Effect |
|---|---|
| `xbox_status` | what is running |
| `xbox_launch` | backup, upload if the program has changed, launch; picks up a test that is already running |
| `xbox_upload` | sends the program and the data that have changed (`data` in the `.toml`), without launching; creates the game's folder if it is missing |
| `xbox_press` | plays button presses, returns the picture |
| `xbox_screenshot` | returns the picture |
| `xbox_measure` | frames per second |
| `xbox_close` | closes the game, returns the log and the crashes |
| `xbox_log` | copies the log to the PC at any time, even without a session; returns the end of it, or the lines that contain a given text |
| `xbox_run_scenario` | a whole test run, repeatable |

The assistant can only launch the games named in the configuration: it chooses no path, no file and no memory address.

Tool arguments:

| Argument | Tools | Meaning |
|---|---|---|
| `jeu` | `xbox_launch`, `xbox_upload`, `xbox_log`, `xbox_run_scenario` | the game; not needed if there is only one |
| `touches` | `xbox_press` | the presses to play |
| `attendre` | `xbox_press`, `xbox_screenshot` | seconds to wait before the picture |
| `image` | `xbox_press` | return the picture afterwards (yes by default) |
| `nom` | `xbox_screenshot` | file name for the picture |
| `secondes` | `xbox_measure` | duration, 10 by default |
| `chercher` | `xbox_log` | keep only the lines that contain this text |
| `lignes` | `xbox_log` | number of lines returned, 40 by default |
| `scenario` | `xbox_run_scenario` | the orders of the scenario |
| `reprendre` | `xbox_status` | resume after the console went silent, only once the user has looked at the screen |

## Adding it to a port

1. In its `CMakeLists.txt`, after the target, then build in another folder with `-DXPILOT_DIR=<this folder>`:

   ```cmake
   if(XPILOT_DIR)
     include(${XPILOT_DIR}/jeu/xpilot.cmake)
     xpilot_ajouter(default)
   endif()
   ```

   `xpilot_ajouter` means "add xpilot". Without `XPILOT_DIR`, nothing is added. **Never publish a test build**: any PC on the
   network can drive it.
2. Copy `exemples/jeu.toml` into the project and fill it in.
3. Configure the MCP server (previous section), or use the command line.

## Command line

The same code, without an assistant, for example to replay a scenario:

```sh
XBOX_HOST=<address> pc/xpilot.py etat
XBOX_HOST=<address> pc/xpilot.py essai mygame.toml menu.txt
XBOX_HOST=<address> pc/xpilot.py upload mygame.toml
XBOX_HOST=<address> pc/xpilot.py log mygame.toml
```

`etat` shows what is running, `essai` runs a whole scenario, `upload` sends the test program and the data without launching,
`log` copies and prints the game's log. A fifth command, `mcp`, starts the MCP server (see `exemples/mcp.json`).

`pc/manette.py` describes the buttons, `ORDERS` in `pc/seance.py` the scenario orders. Pictures, save backups, log and report go
to `resultats/<date>/` (results) next to the `.toml`.

A press is written `<buttons joined by +>:<milliseconds>`. Buttons: `a b x y lb rb start back l3 r3`, `haut` (up), `bas` (down),
`gauche` (left), `droite` (right), `rien` (nothing). Triggers: `lt=` `rt=` (0 to 255). Sticks: `lx=` `ly=` `rx=` `ry=` (-32768 to
32767).

Scenario orders, one per line (`#` starts a comment), as in `exemples/menu.txt`:

| Order | Meaning |
|---|---|
| `attendre 20` | wait 20 seconds |
| `appuyer droite:120 rien:300 a:120` | press these buttons |
| `capture menu` | take a picture named `menu` |
| `mesurer 10` | measure the frame rate for 10 seconds |
| `jusqua menu 6 a:120` | press until the screen `[repere.menu]` of the `.toml` appears, 6 times at most |
| `verifier menu` | fail if this is not that screen |
| `appuyer_fin a:120` | this press must close the game |

A `repere` (landmark) is a screen to recognise, by an area of it that never changes.

## Contents

| Folder | Role |
|---|---|
| `jeu/` (game) | two C files added to the test build (`--wrap`): not a line of the game to change |
| `pc/` | the MCP server and the command line, connected to the console through XBDM (port 730) |
| `tests/run.sh` | everything on the PC: the game-side code in PowerPC under `qemu`, against a fake console (30 s; run it on its own, it depends on timing) |
| `exemples/` (examples) | a game's description file, a scenario, the MCP server configuration |

You need: a console that runs unsigned code, with the Xbdm plugin and Aurora or Omni360; a game made with xSDK that reads the
controller with `XamInputGetState` and displays in 1280x720 through `xsdk_present` (vulkan4xenon does); on the PC, Linux,
Python 3.11 and Pillow. For the tests: `qemu-ppc` and `powerpc-linux-gnu-gcc`.

## Precautions

- One connection at a time, even between two programs; nothing stays open between two requests.
- At the console's first silence, everything stops until a human has looked at the screen.
- Deletes nothing, never touches `default.xex`, keeps on the PC (`remplaces/`, replaced files) any replaced file that it had not
  sent itself, never starts on top of another game.
- "PASSED" means "no error": look at the pictures. They show what the game computed, not the HDMI output or the sound.
- A screen capture stops the game for about 0.2 s.

## Status

Tried on 31 December 2026 on one console (Jasper, kernel 17559) with one game (Driver), through the MCP server: a whole scenario,
then a session (launch, presses, capture, measurement, closing with the log). Back to the Omni360 dashboard, no crash.
The tool's messages were translated into English after this test; this version has only been run against the fake console.

Not yet tried on a console: `xbox_upload`, `xbox_log`, the PC program run by hand, Aurora as the starting point, the effect of the
triggers in game, and the stop on silence during a test (only seen with a console that was unreachable before the launch).

## Sources and licence

The idea of an MCP server to see and drive the console comes from
[xbox360-dev-loop](https://github.com/brooklynDev/xbox360-dev-loop) (MIT); no code was taken from it.

MIT, see `LICENSE`. Independent project, not affiliated with Microsoft. Written with the help of Claude (Anthropic).
