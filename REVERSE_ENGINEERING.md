# M686 reverse-engineering findings

## Artifact identity

Supplied package directory: `/home/andrew/Redragon M686 RGB/`.

- `OemDrv.exe`: PE32 x86 native Windows program; SHA-256
  `d483a08664bd22e0a7433c4aa5ec2eb4ca89e94d691d3e76969ecf428dd30bac`.
- `Lowerdev.dll`: PE32 x86; SHA-256
  `7c90f4476766512e22fff6df35197f5ec5b1f52233bdaa4683fbae8dcc33250d`.
- `InitSetup.dll`: PE32 x86.
- `Cfg.ini`: declares VID `0x25A7`, PIDs `0xFA35` and `0xFA34`, title
  `Redragon M686 RGB`, sensor IDs `0x3325`/`0x3335`, five DPI stages, and
  ten key-code entries per sensor table.

## Direct observations

- `OemDrv.exe` has no CLI/.NET directory. Its imported DLL list is primarily
  Windows UI/system libraries; strings include `OpenHidDevice`,
  `GetInputReport`, `CLedDlg`, `CMacroDlg`, and `CUSBDriver`.
- `Lowerdev.dll` imports HID/SetupAPI operations including
  `HidD_GetAttributes`, `HidD_GetInputReport`, `HidD_SetOutputReport`,
  `HidD_SetFeature`, `HidD_GetFeature`, `HidP_GetCaps`, and HID device
  enumeration. These are static imports, not proof of runtime call flow.
- English `Text/en/text.xml` lists Main, Advanced, Macro, and Lighting pages;
  button mapping, DPI, LED, macro, polling-rate, profile, and Windows pointer
  options are exposed in the UI.
- This Linux host currently sees `25a7:fa34`, described by USB as a Compx/Areson
  2.4G Wireless Receiver, revision `1300`. The user supplied successful reads
  for both onboard profiles. Profile 1 reported battery `30%`, rate `1000 Hz`,
  active DPI stage 3, and `[400, 800, 1600, 2000, 2400]`; profile 2 reported
  battery `30%`, rate `125 Hz`, active stage 2, and
  `[1000, 2000, 4000, 8000, 16000]`. Both decoded the same buttons: left,
  right, middle, side 1 backward, side 2 forward, side 3 profile switch, DPI
  up/down. Snapshots are `profiles/user-read-profile1.ini` and
  `profiles/receiver-profile2.ini`.
- No `25a7:fa35` wired-mouse read has been supplied. The profile observations
  are point-in-time readings. The user has since verified a DPI write/readback
  (4000→400); button and lighting writes remain unverified.
- The supplied `lsusb -v` descriptor shows two HID interfaces: interface 0 is a
  mouse with 7-byte interrupt IN reports at endpoint `0x81`; interface 1 is a
  keyboard with 17-byte interrupt IN reports at endpoint `0x82`. The report
  descriptor bytes were unavailable in that `lsusb` output. The upstream M686
  reader uses interface 1 and endpoint `0x82`, consistent with this layout.
- Each raw dump contains 69 response rows. The profile 1 and profile 2 readouts
  agree on button mapping but differ in report rate and DPI stages, confirming
  the two read sessions returned distinct active-profile data.
- Existing upstream `mouse_m908` commit `965d71f` (2026-07-09) has an M686
  backend. It sends a 17-byte control report using request tuple
  `0x21/0x09/0x0308`, interface `1`, then reads an interrupt report from
  endpoint `0x82`; this describes the community backend's implementation, not
  a traced Windows transaction.
- The upstream M686 writer has code paths for buttons, DPI, and several LED
  modes. It only writes profile 1; profile switching and macros throw explicit
  unsupported errors. Although the reader and config parser expose a report-rate
  setter, `write_settings()` never sends a report-rate packet, so the GUI keeps
  polling rate read-only. The upstream example labels custom LED color/brightness
  as non-working and says only some LED modes were observed to work.

## Inferences and boundaries

The Windows utility likely uses a vendor-specific HID report path through
`Lowerdev.dll`; HID control/feature reports are the strongest current
transport hypothesis. The Linux `mouse_m908` M686 backend uses libusb with a
vendor control report and interrupt reply. In both saved mouse dumps, the bytes
at data addresses `0x54` and `0x5c` match the upstream `rainbow` LED packet
constants, so both profiles likely use that effect. This is a template match,
not an observation of the Windows app UI. We have not established that the
request framing, data fields, checksums, profile handling, or write semantics
match every M686 firmware revision.

The UI and `Cfg.ini` establish advertised options and defaults, not that all
controls persist or are supported. The M686 backend is explicitly experimental;
its config example and source expose unresolved or contradictory behavior.

## Unresolved

- Profiles 1 and 2 were read at the point in time recorded in
  `profiles/user-read-profile1.ini` and `profiles/receiver-profile2.ini`;
  wired-mode `25a7:fa35` remains unobserved. The M686 reader output is explicitly
  incomplete and is not a complete restore image.
- No deep decompilation was available: the REA native-analysis providers
  (Ghidra/Hopper/IDA/Kuna) are not configured here.
- No Windows app runtime trace or USB capture was collected.
- The user has verified a DPI write/readback on this hardware (4000→400).
  Button and lighting writes remain unverified; the GUI reads back after each
  write and does not claim lighting readback.

## Provenance

The Linux source is the upstream `dokutan/mouse_m908` repository, retained under
`upstream/` with its GPL-3.0-or-later license. The vendored tree includes local
patches documented in `UPSTREAM_PATCHES.md`; its `.git` directory was removed so
this project is one flat repository. Local build command:

```sh
cmake -S upstream -B build && cmake --build build --parallel
```
