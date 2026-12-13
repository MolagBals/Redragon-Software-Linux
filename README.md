# Redragon M686 Vampire Elite on Linux

This workspace contains a Linux command-line path to the mouse's existing
experimental protocol backend, plus reverse-engineering notes from the supplied
Windows package. It does not install system files or write to the mouse unless
you run the installer or an explicit apply/read-write command.

## Hardware found on this machine

The connected USB device is the M686 2.4 GHz receiver, VID:PID `25a7:fa34`
(revision `1300`). The user supplied successful reads for both onboard profiles.
Profile 1 is saved at `profiles/user-read-profile1.ini`; profile 2 is at
`profiles/receiver-profile2.ini`. At the captured time, profile 1 reported
1000 Hz, DPI 400/800/1600/2000/2400 with stage 3 active; profile 2 reported
125 Hz, DPI 1000/2000/4000/8000/16000 with stage 2 active. Both reads reported
30% battery and the same button mappings. Raw 69-report dumps are saved under
`captures/receiver-profile{1,2}-raw.txt`. The M686 also enumerates as
`25a7:fa35` when connected by USB cable. The vendor `Cfg.ini` lists both IDs and two sensor tables
(`0x3325`, `0x3335`). Its default DPI stages are 1000/2000/4000/8000/10000 for
sensor `0x3325`, and 1000/2000/4000/8000/16000 for `0x3335`.

The shipped app is `OemDrv.exe`, a 32-bit native PE (not a .NET program).
`Lowerdev.dll` imports Windows HID APIs including `HidD_SetFeature`,
`HidD_GetFeature`, `HidD_SetOutputReport`, `HidD_GetInputReport`, and SetupAPI
device enumeration. The app contains the strings `OpenHidDevice` and
`GetInputReport`. This is consistent with a vendor-HID control path, but static
imports/strings do not prove which calls run or their exact report contents.

The English localization exposes Main, Advanced, Macro, and Lighting pages.
Visible controls include button remapping, macros, five DPI levels and colors,
USB polling rate (125/250/500/1000 Hz), LED modes/color/brightness/speed,
profiles, and Windows pointer settings. This describes UI capability, not
confirmation that every option is stored by the mouse. The upstream Linux
backend has no M686 polling-rate writer, so the GUI displays that value read-only.

## Requirements

- C++17 compiler, CMake 3.15+, and libusb-1.0 development files for the
  upstream backend.
- Python 3.10+ with tkinter for the GUI (install `python3-tk` on Debian/Ubuntu
  if it is missing).
- `pkexec`/PolicyKit for the helper and GUI read/apply actions; `sudo` to run
  `install-helper.sh`.
- A second pointing device while writing to the mouse.

## Build and use

The upstream `mouse_m908` implementation has an M686 backend for both IDs and
can be built locally:

```sh
cmake -S upstream -B build
cmake --build build --parallel
./m686ctl --help
python3 -m unittest discover -s tests
```

`build/` is generated and gitignored. If the helper is already installed, its
patched binary is `/usr/local/libexec/redragon-m686/mouse_m908`; you can use it
with `./m686ctl --binary /usr/local/libexec/redragon-m686/mouse_m908 ...` instead
of rebuilding. Otherwise run the build commands above first.

### Tests

```sh
python3 -m unittest discover -s tests
```

The Python suite has 38 tests. The C++ packet helpers can be checked with:

```sh
g++ -std=c++17 -Iupstream/include/m686 tests/m686_button_packet_test.cpp -o /tmp/m686_button_packet_test && /tmp/m686_button_packet_test
g++ -std=c++17 -Iupstream/include/m686 tests/test_m686_packet.cpp -o /tmp/test_m686_packet && /tmp/test_m686_packet
```

Install the fixed root-owned helper and PolicyKit actions once, then launch the
Tk GUI as your normal user:

```sh
sudo ./install-helper.sh
python3 m686_gui.py
```

The app opens with the saved profile-1 snapshot, then reads the live
device through the helper. Applying changes asks PolicyKit to authenticate and
sends only the fixed M686 actions through the installed helper; the GUI itself
never runs as root. The helper never sends a whole-profile update: it sanitizes
the pending profile and invokes one narrow M686 action per changed setting —
`--write-button <name>` for buttons, `--write-dpi` for the DPI table, and
`--write-lighting` for the lighting template. If nothing changed, it does not
write the pending profile or contact the device.

### Live readback on launch and after each write

At startup the GUI reads profile 1 from the device and replaces the saved or
captured values with the device's actual DPI, poll rate, and button mappings.
If the read is unavailable or PolicyKit is cancelled, the GUI keeps the saved
or captured values and says explicitly that they are not a live read. A
`Refresh from device` button repeats the read at any time.

After every successful narrow write, the app immediately reads the device back
and compares the fields the M686 reader exposes: poll rate, all five DPI values,
and all eight button mappings. It stops at the first mismatch, displays the
device's actual values, and reports what was completed and what failed. It does
not claim a successful apply unless those readbacks matched. The M686 reader
does not print lighting mode, so a lighting write is reported as the backend
returning success but is explicitly marked as not read back; verify lighting
visually. Each readback is a separate privileged read, so PolicyKit may ask for
authentication again after a write. If you cancel that readback, the GUI reports
the write as unverified rather than claiming success.

A write command that exits nonzero is no longer treated as an automatic failure.
The app still reads the device back immediately. If the readback matches the
intended DPI/poll rate/buttons, it treats the change as applied and shows a
warning that the write command exited nonzero. If the readback still differs, it
fails and stops, showing the device's actual values and the command output.

The wrapper always selects model 686. Read the active profile (read-only
protocol query):

```sh
./m686ctl read
mkdir -p captures
./m686ctl read --output captures/current.ini
```

Capture the raw reports used by the upstream implementation:

```sh
mkdir -p captures
./m686ctl dump --output captures/current-reports.txt
```

Named output files are not overwritten unless `--force` is added.

To apply an edited INI, use an explicit second confirmation. The example config
is only a starting point; review it before use:

```sh
cp upstream/examples/example_m686.ini my-m686.ini
$EDITOR my-m686.ini
./m686ctl apply my-m686.ini --confirm-write
```

The apply command prompts for the exact text `WRITE M686`; without both the
flag and typed confirmation it will not call the writer. It writes persistent
mouse settings. Keep another working pointing device available. Do not assume
the raw dump is a restore image.

USB access may need elevated permission. On this host the device node was
`root:root` mode `0644`, so an unprivileged read initially failed. The user
later read the receiver with `sudo`; that snapshot is saved in
`profiles/user-read-profile1.ini`. The user has since verified writes and
readback, including a 4000→400 DPI change. This workspace does not install a
udev rule; the optional rule is in `udev/70-redragon-m686.rules` for only
`25a7:fa34` and `25a7:fa35`.
Install/reload it yourself with administrator privileges if you want to avoid
running the CLI as root; then unplug/replug the receiver or mouse:

```sh
sudo install -m 0644 udev/70-redragon-m686.rules /etc/udev/rules.d/70-redragon-m686.rules
sudo udevadm control --reload-rules
```

Running a read as root is another option, but the upstream backend claims the
mouse's USB interfaces temporarily. Keep another input device available while
the command runs.

## What is known about M686 support

The Linux GUI edits DPI stages, eight button mappings, and the two LED templates
`rainbow`/`off` for profile 1. Polling rate is displayed read-only because the
upstream code parses the value but never sends it in `write_settings()`. Profile
2 editing, macros, custom LED color, and lighting speed are not exposed. The
current dumps match the upstream rainbow template in both profiles. The user has
verified read, write, readback, and a 4000→400 DPI change on the device. Button
and lighting writes remain experimental; the M686 reader does not expose
lighting, so the GUI does not claim lighting readback. Apply enforces a device
readback after every write and treats a nonzero write-exit as non-fatal only
when the readback matches; if the readback differs, it stops and shows the
actual values.

The upstream backend is explicitly marked experimental. Its code recognizes
`25a7:fa34` (receiver) and `25a7:fa35` (wired mouse). It reads only the active
profile and writes profile 1. Make sure the mouse's mode switch is on profile 1
before using the GUI; profile 2 editing is not exposed. The example labels custom
LED color/brightness non-working and says only some modes have been observed to
work. The GUI's readback logic is implemented and tested; it reads the live
profile on launch and after each write. The user's verified DPI changes are the
live result; the assistant's session has not performed additional hardware writes.

The original app's `Cfg.ini` and XML identify the configurable surface and
model IDs, but do not disclose a complete HID protocol. The supplied DLL
imports expose a Windows HID path. Deep native decompilation was unavailable in
this environment (no Ghidra/Hopper/IDA provider); no runtime trace of the
Windows app was made. The Linux implementation in `upstream/` is existing
community code, not a complete independent protocol reconstruction.

## Repository layout and GitHub notes

This is intended to be committed as one flat repository. `upstream/` is vendored
source with its `.git` directory removed so GitHub does not see an embedded
repository; local changes are documented in `UPSTREAM_PATCHES.md`.

Generated files are gitignored: `build/`, `__pycache__/`, `*.pyc`, test/type
caches, and virtualenvs. `captures/` and `profiles/` are intentional snapshots
and evidence and are kept. No system files are installed by the workspace
itself; `install-helper.sh` requires sudo and installs the helper, model, and
PolicyKit policy under `/usr/local` and `/usr/share`.

## Files

- `m686ctl` — guarded CLI for read, raw dump, and explicitly confirmed apply.
- `m686_gui.py` / `m686_gui_model.py` — Tk GUI and profile validation.
- `m686_privileged.py`, `packaging/org.redragon.m686.policy`, and
  `install-helper.sh` — root-owned fixed-command helper with PolicyKit auth.
- `upstream/` — vendored `dokutan/mouse_m908` source at commit `965d71f`
  (GPL-3.0-or-later), including its M686 implementation and example config.
- `UPSTREAM_PATCHES.md` — local changes to the vendored upstream source.
- `THIRD_PARTY_NOTICES.md` — license/provenance notes.
- `profiles/user-read-profile1.ini` and `profiles/receiver-profile2.ini` — user-provided snapshots.
- `captures/` — raw reports and USB descriptors used for reverse engineering.
- `udev/70-redragon-m686.rules` — optional VID/PID-scoped access rule for direct CLI use.
- `build/` — generated build output, gitignored; run the build commands above.

The upstream project and manufacturer are independent and unofficial. Use the
experimental writer at your own risk. The original GUI/CLI/helper scripts in
this workspace have no license selected yet; add a `LICENSE` file before
publishing if your distribution requires one.
