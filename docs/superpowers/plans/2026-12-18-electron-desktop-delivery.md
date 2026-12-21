# Electron Desktop Delivery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a reproducible Windows x64 Electron desktop archive that starts TV-Buddy through a visible Electron shell, preserves the existing server release assets, and reports startup failures without silently exiting.

**Architecture:** Move the desktop source into `_tv-buddy-src/desktop`, keep runtime binaries, Python, generated channel data, credentials, databases, and build output out of version control, and make `desktop/scripts/stage.mjs` consume explicit paths for the server binary, Python runtime, and broadcast assets. The Windows workflow builds the Rust server and desktop archive on a Windows runner, validates the archive in a clean directory, and publishes it as a separate release asset alongside the existing server artifacts. The Electron process owns only its child server process and keeps expected startup errors in the main window.

**Tech Stack:** Electron 45, electron-builder 26, Node.js 22 in CI, Rust stable with the existing Windows MSVC target, Python Embedded 3.13.12, Node test runner, GitHub Actions.

**Spec:** Existing approved desktop delivery scope in the conversation; no separate design document was requested.

## Global Constraints

- Do not overwrite or stop the existing user installation under `tvb-desktop/dist-verified` or its data directory.
- Do not commit `desktop/vendor`, `desktop/node_modules`, `desktop/dist*`, `desktop/data`, databases, credentials, caches, or downloaded runtimes.
- The Electron shell must remain open and show a Chinese diagnostic when the configured port is occupied; it must not kill an unknown process.
- The selected A logo is the primary icon: dark-blue rounded tile, television outline, ice-cyan play mark; the tray uses a simplified monochrome form.
- Existing server release assets and their names remain unchanged.
- External release publication, tag creation, and pushing require explicit user authorization at execution time; local implementation and verification do not.
- No credentials or generated initial passwords may be printed in CI logs or committed.

---

### Task 1: Consolidate the desktop source tree

**Files:**
- Create: `desktop/package.json`
- Create: `desktop/package-lock.json`
- Create: `desktop/electron-builder.yml`
- Create: `desktop/src/**`
- Create: `desktop/scripts/service.test.cjs`
- Create: `desktop/scripts/wizard.test.cjs`
- Create: `desktop/scripts/smoke.cjs`
- Create: `desktop/scripts/stage.mjs`
- Create: `desktop/assets/**` for source scripts and the approved public channel catalog
- Modify: `.gitignore`
- Modify: `README.md`

**Interfaces:**
- Produces a self-contained source project whose `npm test` does not need the local `tvb-desktop` directory.
- `desktop/scripts/stage.mjs` receives `TV_BUDDY_SERVER_BINARY`, `TV_BUDDY_ASSETS_DIR`, and `TV_BUDDY_PYTHON_DIR` when CI supplies prepared inputs; local defaults resolve to the repository's build output and `desktop/assets`.

- [ ] **Step 1: Inspect the source assets before copying them.**

Read `fm.py`, `fm_epg.py`, `fm_epg_stdout.py`, and the first and last portions of `group_radio.json`. Confirm that no credential, private endpoint, or generated runtime state is copied into the public source tree. Keep only the scripts and catalog required by `wizard.js`.

- [ ] **Step 2: Copy the existing desktop source into the repository.**

Create `desktop/` under `_tv-buddy-src` and copy the working Electron source, tests, package metadata, builder configuration, smoke test, and staging script from `tvb-desktop/`. Do not copy `vendor/`, `node_modules/`, `data/`, `dist/`, `dist-fixed/`, `dist-repair/`, or `dist-verified/`.

- [ ] **Step 3: Add the source asset directory and update ignore rules.**

Place the approved broadcast scripts and catalog under `desktop/assets/`, update `desktop/scripts/stage.mjs` to use that directory by default, and extend `.gitignore` for `desktop/vendor/`, `desktop/node_modules/`, `desktop/data/`, `desktop/dist*/`, `desktop/build/`, `desktop/*.db*`, and `desktop/**/admin_initial_credentials.txt`.

- [ ] **Step 4: Run the desktop tests from the repository copy.**

Run:

```bash
cd /h/工具/AI/iptv/_tv-buddy-src/desktop
npm ci
npm test
```

Expected: all desktop tests pass without reading the old sibling project.

- [ ] **Step 5: Update the README download distinction.**

Document that server archives contain command-line/server binaries and the Windows desktop ZIP contains the Electron shell, embedded server, Python runtime, and first-run setup. Do not include a real password or local path.

---

### Task 2: Make staging reproducible and safe

**Files:**
- Modify: `desktop/scripts/stage.mjs`
- Modify: `desktop/package.json`
- Test: `desktop/scripts/stage.test.cjs`

**Interfaces:**
- `stage.mjs` accepts explicit environment inputs and copies only validated files into `desktop/vendor`.
- The staging test can run without downloading Python and verifies missing input errors before any partial package is used.

- [ ] **Step 1: Write failing staging tests.**

Add tests that run staging in a temporary project-shaped directory with a fake server executable, a fake Python directory containing `python.exe` and `python3.exe`, and a source assets directory. Assert that staging copies the server, Python files, scripts, catalog, and license; assert that a missing explicit server path exits with a clear error and does not fall back to a sibling working-tree binary.

- [ ] **Step 2: Run the focused staging tests and verify they fail.**

Run:

```bash
cd /h/工具/AI/iptv/_tv-buddy-src/desktop
node --test scripts/stage.test.cjs
```

Expected: FAIL because the current script hard-codes the sibling workspace and performs an implicit network download.

- [ ] **Step 3: Implement explicit staging inputs.**

Use `process.env.TV_BUDDY_SERVER_BINARY`, `process.env.TV_BUDDY_ASSETS_DIR`, and `process.env.TV_BUDDY_PYTHON_DIR`; default the asset directory to `desktop/assets` and require the server and Python paths when running in CI. Keep the local convenience path only when the expected local target exists. Validate required files before copying, create a fresh `vendor` staging tree, and run the embedded Python import check without logging secrets.

- [ ] **Step 4: Run staging tests and the existing desktop tests.**

Run:

```bash
cd /h/工具/AI/iptv/_tv-buddy-src/desktop
node --test scripts/stage.test.cjs scripts/*.test.cjs
```

Expected: all tests pass and no Python download is attempted by tests.

- [ ] **Step 5: Build a local directory package from isolated inputs.**

Prepare inputs from the existing local server build and a copy of the Python runtime into a temporary directory, run `npm run dist`, and verify the resulting package contains `TV-Buddy.exe`, `resources/tv-buddy.exe`, `resources/python/python.exe`, and `resources/assets/group_radio.json`.

---

### Task 3: Integrate the approved A logo

**Files:**
- Create: `desktop/build/icon.svg`
- Create: `desktop/build/icon.ico`
- Create: `desktop/build/tray-icon.svg`
- Modify: `desktop/electron-builder.yml`
- Modify: `desktop/src/main.js`
- Test: `desktop/scripts/icon.test.cjs`

**Interfaces:**
- `desktop/build/icon.svg` is the canonical vector source.
- `desktop/build/icon.ico` is used by electron-builder for the executable and window icon.
- `desktop/build/tray-icon.svg` is rendered at 16px as a monochrome tray icon.

- [ ] **Step 1: Write failing icon integration tests.**

Assert that the builder configuration points to `build/icon.ico`, the SVG contains the dark-blue tile and cyan play mark, and `main.js` loads the packaged icon rather than the current 1x1 data URL. Assert that both `BrowserWindow` and `Tray` receive the same brand family with the tray using the monochrome asset.

- [ ] **Step 2: Run the icon tests and verify they fail.**

Run:

```bash
cd /h/工具/AI/iptv/_tv-buddy-src/desktop
node --test scripts/icon.test.cjs
```

Expected: FAIL because the builder has no icon and `main.js` still creates the tray from a 1x1 placeholder.

- [ ] **Step 3: Add the vector assets and ICO.**

Create the A design as an ASCII SVG source with a dark-blue rounded square, white television outline, and ice-cyan play triangle. Create the monochrome tray SVG with the same silhouette and no color plate. Generate a Windows ICO containing 16, 24, 32, 48, 64, 128, and 256 pixel images using an available local image conversion tool; do not add a runtime image dependency.

- [ ] **Step 4: Wire the assets into Electron.**

Set `win.icon: build/icon.ico`, pass the absolute icon path to `BrowserWindow`, load `tray-icon.svg` with `nativeImage.createFromPath`, and resize only for the tray. Keep tray creation after the window so the application can still show a startup error.

- [ ] **Step 5: Run icon tests and package inspection.**

Run the focused test and `electron-builder --win dir`. Inspect the generated executable metadata and verify the app directory includes the icon resources without copying the source vendor binaries into the Git working tree.

---

### Task 4: Preserve visible startup diagnostics

**Files:**
- Modify: `desktop/src/service.js`
- Modify: `desktop/src/main.js`
- Modify: `desktop/src/shell/shell.html`
- Modify: `desktop/src/shell/shell.css`
- Modify: `desktop/src/shell/shell.js`
- Modify: `desktop/scripts/service.test.cjs`

**Interfaces:**
- `TvBuddyService.start(port)` rejects with a localized error and leaves `state === 'error'` without spawning when the port is occupied.
- The renderer displays `service.error` in the main window and leaves restart/start actions available after the failure.

- [ ] **Step 1: Keep the port conflict regression test as the RED/GREEN contract.**

Use a blocker bound to `0.0.0.0`, call `service.start(port)`, assert the error includes the port, assert `service.child === null`, and assert `service.state === 'error'`. Keep the readiness-exit and startup-timeout tests bounded by the Node test timeout.

- [ ] **Step 2: Verify the contract against the current implementation.**

Run:

```bash
cd /h/工具/AI/iptv/_tv-buddy-src/desktop
node --test --test-concurrency=1 --test-timeout=5000 scripts/service.test.cjs
```

Expected: PASS for the current service behavior after the harness supplies `pythonDir`; this records the behavior before UI changes.

- [ ] **Step 3: Improve the visible diagnostic copy only where needed.**

Keep the error in `#message`, add a concise instruction that the user can close the previous manually started service or change the bind port in the management panel, and ensure `start` and `restart` are not permanently disabled after `busy` returns to false. Do not add code that terminates an unknown process or automatically changes the configured port.

- [ ] **Step 4: Verify the renderer contract.**

Run the desktop test suite, then start the Electron app with a temporary data directory and an intentionally blocked port. Confirm the window remains open, the status changes to `服务异常`, the port number is visible, and the existing user installation is untouched.

---

### Task 5: Add the Windows desktop CI package

**Files:**
- Modify: `.github/workflows/ci.yml`
- Create: `desktop/scripts/verify-archive.cjs`
- Modify: `desktop/package.json`
- Modify: `README.md`

**Interfaces:**
- The `desktop` job produces one artifact named `tv-buddy-desktop-windows-x64` containing `TV-Buddy-Desktop-windows-x64-${version}.zip` and its `.sha256` sidecar.
- The tag `publish` job downloads the desktop artifact and attaches it to the same release without changing the six server asset names.

- [ ] **Step 1: Add a clean-archive verifier before workflow wiring.**

Write `verify-archive.cjs` to extract the ZIP into a unique temporary directory, assert the Electron executable, embedded server executable, Python executable, broadcast assets, and `data` absence, and launch the packaged app with a temporary data root or a controlled smoke mode. Do not print application logs that can contain generated credentials.

- [ ] **Step 2: Run the verifier against a local archive and verify its failure mode.**

Run:

```bash
cd /h/工具/AI/iptv/_tv-buddy-src/desktop
node scripts/verify-archive.cjs path/to/TV-Buddy-Desktop-windows-x64.zip
```

Expected: it reports a precise missing-file or startup failure rather than silently succeeding.

- [ ] **Step 3: Add the Windows desktop job.**

Create a job conditioned on tag pushes or manual dispatch, running on `windows-2022`, that checks out the repository, downloads the frontend artifact, installs Rust and the Windows MSVC target, builds `tv-buddy.exe`, installs Node 22, runs `npm ci` and desktop tests, provisions Python Embedded 3.13.12 with a fixed SHA-256 check, sets `TV_BUDDY_SERVER_BINARY`, `TV_BUDDY_PYTHON_DIR`, and `TV_BUDDY_ASSETS_DIR`, runs `npm run dist`, zips the generated `win-unpacked` directory under a stable name, verifies it, computes the SHA-256 sidecar, and uploads the artifact.

- [ ] **Step 4: Extend tag publication without changing server assets.**

Make `publish` depend on the desktop job, download both server and desktop artifacts, verify six server checksums plus the desktop checksum, and pass all files to the existing release action. Keep the existing release name, server archive names, and unsigned/notarization disclosure unchanged.

- [ ] **Step 5: Validate workflow syntax and local equivalents.**

Use a YAML parser available in the repository or CI lint command, then run the local equivalents for `npm ci`, `npm test`, staging, archive creation, checksum generation, and archive verification. Do not create a tag, push, or modify an existing GitHub release during local validation.

---

### Task 6: End-to-end isolated Windows acceptance

**Files:**
- Modify: `desktop/scripts/smoke.cjs` if the clean-package test exposes a real defect
- Modify: `README.md` if user-facing steps are incomplete

**Interfaces:**
- The final archive can be copied to a new directory and launched by double-click without depending on the source tree, `node`, Rust, or a separately installed Python.

- [ ] **Step 1: Extract the archive to a fresh temporary directory.**

Use a directory outside `tvb-desktop/dist-verified` and outside the repository's runtime data. Record the archive SHA-256 before extraction.

- [ ] **Step 2: Launch the Electron executable and complete the golden path.**

Double-click the executable, confirm the Electron window appears, allow first-run setup to create credentials, confirm the initial username/password is shown once, open the management panel, verify the panel login, copy the playlist and EPG URLs, close the window to hide it in the tray, reopen it, and use the explicit exit command to stop the owned server.

- [ ] **Step 3: Verify persistence and port conflict behavior.**

Restart from the same extracted directory and verify saved state/data remains. Separately block the configured port with a known temporary process, launch the app, confirm the window stays open with the localized port error, and confirm the blocker remains alive.

- [ ] **Step 4: Verify no existing user data changed.**

Compare timestamps and hashes for the existing `tvb-desktop/dist-verified` executable and data directory before and after testing. Do not delete or overwrite any existing user files.

- [ ] **Step 5: Report verification evidence.**

Report the exact local archive path, SHA-256, test commands, pass/fail results, and any remaining limitation. Do not claim GitHub publication until the user separately authorizes the release operation.
