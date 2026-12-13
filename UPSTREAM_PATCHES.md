# Local patches to upstream mouse_m908

The vendored `upstream/` tree is `dokutan/mouse_m908` at commit `965d71f`
(2026-07-09), with these local changes. The upstream `.git` directory was
removed so this project can be committed as one flat repository.

- `include/help.h` — help text for the narrow `--write-button`, `--write-dpi`,
  and `--write-lighting` modes.
- `include/m686/constructor.cpp` — seed all twelve physical mapping slots from
  the upstream button-packet defaults. The M686 config exposes only eight slots;
  zero-initializing the hidden slots prevents a partial per-button write from
  sending indeterminate bytes.
- `include/m686/mouse_m686.h` — public `write_dpi_settings(rd_profile)` and
  `write_led_settings(rd_profile)` wrappers, a `write_button_mapping_one(int)`
  declaration, and a comment cleanup.
- `include/m686/writers.cpp` — implement `write_button_mapping_one`; include
  `button_packet.h`.
- `include/m686/button_packet.h` — new helper that packs two adjacent physical
  button mappings into a 17-byte report.
- `mouse_m908.cpp` — add `--write-button`, `--write-dpi`, and `--write-lighting`;
  require `-c` for the narrow modes; dispatch narrow writes only on the M686
  backend; keep the existing full-profile path. The narrow block is reindented
  relative to upstream; the full-profile behavior is unchanged.

Validation: a clean CMake build succeeds, the C++ packet checks pass, and the
Python suite passes. The GUI uses the narrow modes and reads the device back
after each write.