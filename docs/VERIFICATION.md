# TraceBack verification

December 02, 2026 · Asia/Manila

## TraceBack branding update

Tested base commit `7bdf161` plus the current uncommitted desktop, stabilization, and TraceBack changes. The wheel keeps the `linux-backup` distribution at version `1.2.0`.

| Check | Environment | Result |
| --- | --- | --- |
| Fresh pipx wheel and four executable aliases | Ubuntu WSL, launched from a directory outside the source checkout | Passed. The packaged PNG matches the approved file byte-for-byte. The `traceback` executable name leaves Python's standard-library `traceback` module available. |
| Prior profile, preferences, and scheduled-style commands | Disposable XDG catalog created by the previous Linux Backup build, Python 3.12.3, rsync 3.2.7 | Passed. Both CLI names published verified snapshots with a Qt import guard and no display. Both GUI names loaded the existing profile and saved Light theme and window geometry. File checks confirmed the catalog, profile, and baseline bytes matched those from the previous build, and the previous snapshot remained listed. |
| Launcher upgrade and parser | Isolated XDG data directory and GIO on Ubuntu WSL | Passed. Two runs left one `linux-backup.desktop` entry with `Name=TraceBack`, `Terminal=false`, and a persistent PNG. GIO launched the intended executable from a path with spaces and `%`. |
| Dark, Light, and compact layouts | WSLg Wayland, PySide6/Qt 6.10.3 | Passed. Reviewed the sidebar and About branding and compact Overview with fixture records. Captures below are from the branded app. |
| Final regression suite and demos | Ubuntu WSL under UID 1000, real rsync, Qt offscreen and a fresh pipx install | Passed. 89 tests in 44.820 seconds with zero failures or skips. Both demo scripts passed. |
| Kali Xfce menu, window grouping, and live cron | Kali VMware VM | Pending target verification. Follow the [Kali demonstration](DEMO.md#desktop-acceptance-on-kali-xfce). |

### Reproduce the Linux checks

From the reviewed checkout, build and install a wheel into a disposable pipx environment with the GUI extra. Point `CIT244_TEST_INSTALLED` at the old-name entry point from that installation. The installed-entry test also checks the other three commands beside it.

```bash
QT_QPA_PLATFORM=offscreen \
  CIT244_TEST_INSTALLED='/var/tmp/cit244-traceback.0Oiu1G/release bin/linux-backup' \
  /var/tmp/cit244-gui-dev.rCvjXz/bin/python -m unittest discover -s tests -v
bash scripts/demo.sh
bash scripts/profile_demo.sh
```

The WSL fixture is `/var/tmp/cit244-traceback.0Oiu1G`. It includes `release-wheel.txt`, `release-pipx.txt`, `release-suite.txt`, `release-demo.txt`, `release-profile-demo.txt`, `release-gui.txt`, `installed-verified.txt`, and `desktop-parsing.txt`.

### Branded WSLg captures

- Overview in [Dark at 1280×720](desktop-evidence/traceback/overview-dark.png), [Light at 1366×768](desktop-evidence/traceback/overview-light.png), and [Dark at 940×600](desktop-evidence/traceback/overview-dark-compact.png)
- Help / About in [Dark](desktop-evidence/traceback/about-dark.png) and [Light](desktop-evidence/traceback/about-light.png)

## Earlier Linux Backup stabilization

This earlier run tested base commit `7bdf161` plus the desktop, refinement, and stabilization changes that preceded the TraceBack update. The screenshots in this and the other earlier sections show the Linux Backup identity.

| Requirement or feature | Check or scenario | Evidence or test reference | Environment | Result | Remaining action |
| --- | --- | --- | --- | --- | --- |
| Baseline, backup, audit, recovery | Two independent practice sources, four change categories, a matching older snapshot, independent restore, occupied-output refusal | `test_core.py`, `test_desktop.py`, the two demos, and the screenshots below | Ubuntu WSL, real rsync and Wayland | Passed | Repeat the practice walkthrough in Kali |
| Management and backup safety | Stable IDs, data and hard links after relocation, conflicts, stale review and journal recovery | `test_management.py`, `test_profiles.py`, `profile_demo.sh` | Ubuntu WSL, normal Linux account | Passed | Verify same-ID cron on Kali |
| Validation and failures | Missing or malformed metadata, unavailable source, rejected paths, missing or nonzero rsync, low space, interrupted or unverified backup | `test_cli.py`, `test_core.py`, `test_desktop.py`, `test_management.py` | Ubuntu WSL, private fixtures and controlled failures | Passed | — |
| Interaction and ordering | 32 profiles, filtering, hidden selections, copy, worker lifecycle, real header clicks, byte-size sort, timestamp offsets and failed-refresh recovery | `test_gui.py` | PySide6/Qt 6.10.3, offscreen on WSL | Passed | Check Xfce keyboard and popup behavior |
| Rendered table alignment | Compared heading and row text in the rendered Qt window. Sampled text ink was 12–13 logical px from its column edge, with a shared 11 px paint inset. Verified full headings and the numeric sort indicators. | `normal.txt` and `scaled.txt` in the visual fixture and captures below | WSLg Wayland, Dark at 1280×720, Light at 1366×768, 125% scaling at 1280×720 physical | Passed | Check the same views in the Kali VM |
| Installation and compatibility | Fresh wheel with GUI extra, launch outside checkout, packaged resources, terminal-free desktop entry, old profile and approval loaded, headless backup without importing Qt | Wheel, installed-command checks, and `test_cli.py` | Isolated pipx in Ubuntu WSL, Wayland and display-free runs | Passed | Launch from the Kali applications menu |
| Static checks and documentation | Python compile, Bash syntax for both demos, diff whitespace and local documentation links | Developer checks, README, design, and demo guide | Windows source checkout and Ubuntu WSL | Passed | Record the final Kali demo against the reviewed build |
| Kali Xfce and live cron | Applications-menu launch and one scheduler-triggered backup after relocation | [Kali checklist](DEMO.md#desktop-acceptance-on-kali-xfce) | Kali Xfce in VMware | Not run | Complete on the target VM |

### Commands and recorded evidence

The final suite passed **89 tests in 62.432 seconds**, with zero failures or skips. Both demo scripts passed. The Linux runs used UID 1000, Python 3.12.3, rsync 3.2.7, and PySide6/Qt 6.10.3. Before the fix, the two focused tests reproduced an actionable stale selection after a failed snapshot refresh and incorrect ordering of timestamps with different offsets. Both regressions are covered in the passing full run.

```bash
QT_QPA_PLATFORM=offscreen \
  CIT244_TEST_INSTALLED='/var/tmp/cit244-table-check.4VkZg8/bin outside checkout/linux-backup' \
  /var/tmp/cit244-gui-dev.rCvjXz/bin/python -m unittest discover -s tests -v
bash /var/tmp/cit244-table-check.4VkZg8/source/scripts/demo.sh
bash /var/tmp/cit244-table-check.4VkZg8/source/scripts/profile_demo.sh
python -m compileall -q integrity_backup scripts tests
git diff --check
```

The isolated build used `pip wheel --no-deps` followed by `pipx install "$wheel[gui]"` and a final private reinstall with `--force`. The final run recorded `full-suite-final.txt`, `legacy-demo-final.txt`, `profile-demo-final.txt`, and `wheel-final.txt` in `/var/tmp/cit244-table-check.4VkZg8` in WSL. The visual fixture and measured insets are in `/var/tmp/cit244-table-visual.6dw6lv`, with `normal.txt` and `scaled.txt` recording rendered checks. The repository has no configured linter.

### Actual before and after

- **Before stabilization** · [Overview](desktop-evidence/refinement/overview-refined-dark.png), [File Changes](desktop-evidence/refinement/file-changes-filters.png), [Recovery](desktop-evidence/refinement/recovery-tables.png)
- **Final Overview** · [Dark](desktop-evidence/stabilization/overview-dark.png), [Light](desktop-evidence/stabilization/overview-light.png), [Profile setup](desktop-evidence/stabilization/profile-setup.png), [Backup Profiles](desktop-evidence/stabilization/profiles-dark.png)
- **Final File Changes** · [Dark](desktop-evidence/stabilization/audit-dark.png), [Light](desktop-evidence/stabilization/audit-light.png)
- **Final Recovery** · [Dark](desktop-evidence/stabilization/recovery-dark.png), [Light](desktop-evidence/stabilization/recovery-light.png), [125% scaling](desktop-evidence/stabilization/recovery-125-percent.png)
- **Restore demonstration** · [Approved snapshot review](desktop-evidence/stabilization/approved-restore.png), [Occupied output refusal](desktop-evidence/stabilization/occupied-output.png)

## Earlier desktop usability refinement

| Check | Observed result |
| --- | --- |
| Ubuntu WSL with PySide6 6.10.3, offscreen, real rsync and a refreshed private pipx installation | **87 passed, zero skipped.** Tests cover 32 profiles, literal Unicode and path search, stable IDs after filtering and sorting, visible-row action guards, audit scope review, exact-value copy, theme changes, and background completion after switching profiles. |
| Wayland desktop | Displayed the four-page app at 1280×720 and 1366×768, checked page actions at 1536×864, and displayed a 1280×720 capture at 125% scaling (1024×576 logical). Checked all four app dropdowns and the folder picker location popup in both themes. |
| Packaged and installed resources | The wheel contained the original Inter Variable 4.1 font, SIL OFL, search icon and both chevrons. From outside the checkout, Qt resolved **Inter Variable at 14 px** and the installed application loaded its resources. |
| Pending target check | Repeat the interactive keyboard, popup, and scaling checks on Kali Xfce in VMware. |

These are captures of the running desktop with temporary fixture records.

- **Before:** [Dark Overview](desktop-evidence/overview-dark.png), [Light Overview](desktop-evidence/overview-light.png)
- **After:** [Dark Overview at 1280×720](desktop-evidence/refinement/overview-refined-dark.png), [Light Overview at 1366×768](desktop-evidence/refinement/overview-refined-light.png), [125% scaling](desktop-evidence/refinement/overview-125-percent.png)
- **Selection and filters:** [Profile picker](desktop-evidence/refinement/searchable-profile-picker.png), [File Changes](desktop-evidence/refinement/file-changes-filters.png), [Recovery tables](desktop-evidence/refinement/recovery-tables.png)
- **Popups:** [Dark health filter](desktop-evidence/refinement/health-popup-dark.png), [Light health filter](desktop-evidence/refinement/health-popup-light.png), [Dark folder location](desktop-evidence/refinement/folder-location-dark.png), [Light folder location](desktop-evidence/refinement/folder-location-light.png)
- **Complete values:** [Backup Activity Details](desktop-evidence/refinement/backup-activity-details.png)

## Desktop release 1.2.0

Ubuntu WSL used UID 1000, Python 3.12.3, PySide6/Qt 6.10.3, and rsync 3.2.7. Qt widget regressions ran on the offscreen platform. A separate WSLg Wayland session displayed the working app at 1280×720 with temporary practice profiles.

| Check | Observed result |
| --- | --- |
| `QT_QPA_PLATFORM=offscreen CIT244_TEST_INSTALLED=… python -m unittest discover -s tests -v` | **83 passed, zero skipped.** Covers the legacy engine, installed CLI, desktop adapter, Qt navigation, preferences, dialogs, worker completion and shutdown, and recovery of an approved file from an older snapshot. |
| GUI and wheel packaging | Built Linux Backup 1.2.0 and installed the GUI extra into a private pipx environment. From outside the checkout, verified the explicit headless command, selector launch on Wayland, packaged icon and help, and an actionable error with the display variables absent. Generated the desktop entry with `Terminal=false` and absolute paths. |
| Launch and dependency boundaries | The default installed command opened the empty Overview on Wayland. A separate wheel installation without Qt ran help and profile status. Its GUI command returned exit `1` with the installation instruction. Forced XCB startup returned exit `1` and identified the WSL environment's missing cursor library. |
| Real Wayland workflow | Displayed both themes, opened the add form, audited two practice profiles, recovered an older approved file, refused an occupied output, and previewed and moved one repository. The source retained its edited bytes. The relocated repository kept its snapshot IDs and the other profile kept its storage. |
| Regression demos | `bash scripts/demo.sh` and `bash scripts/profile_demo.sh` both passed in WSL. |
| Windows portable checks | **11 passed, 72 skipped** for Linux or Qt-specific behavior. Python compilation and diff checks passed. |
| Remaining target checks | Kali Xfce applications-menu launch, DPI and keyboard testing in the VM, and a live cron job after relocation. |

### Actual Wayland captures

These captures show the running implementation with real temporary fixture records.

- [Dark Overview](desktop-evidence/overview-dark.png) and [Light Overview](desktop-evidence/overview-light.png)
- [Add Profile](desktop-evidence/add-profile.png) and [selected audit](desktop-evidence/audit-profiles.png)
- [Approved restore review](desktop-evidence/approved-restore-review.png) and [occupied output refusal](desktop-evidence/occupied-output.png)
- [Storage move review](desktop-evidence/storage-move-review.png)

See the [Kali desktop acceptance walkthrough](DEMO.md#desktop-acceptance-on-kali-xfce) for target-specific checks.

The primary button foreground and fill pairs measured 6.95:1 in Dark and 4.54:1 in Light. The installed font preference is Inter, followed by Noto Sans, DejaVu Sans, and system sans.

## Manage Profile update

| Check | Observed result |
| --- | --- |
| Ubuntu WSL `CIT244_TEST_INSTALLED=… python3 -m unittest discover -s tests -q` | **68 passed, zero skipped** as UID 1000 with Python 3.12.3 and real rsync 3.2.7. Includes snapshot and hard-link preservation, native no-overwrite races, validation and rollback, injected process exits at each publication step, and recovery after another interrupted process. |
| Isolated pipx installation and another working directory | Verified the installed 1.1.0 command with private XDG state. Competing scheduled-style backup commands received exit `3` during relocation. An idle menu refreshed to the new paths. A later installed backup used the same ID and wrote the logged snapshot to the relocated repository. These were direct subprocess checks. |
| WSL demos and installed acceptance walkthrough | Both existing demos passed. The two-profile walkthrough kept both snapshot lists, the baseline, and shared inodes. The installed menu moved the restored copy, which contained `approved original` with mode `640`. An occupied destination returned exit `1`. Evidence is in `/var/tmp/cit244-manage-checks-3dGwmR`. |
| Windows portable suite | **9 passed, 59 skipped**. Skips require Linux or rsync. |

The relocation fixtures never use real profile paths. See the [two-profile acceptance walkthrough](DEMO.md#manage-profile-acceptance) for snapshot, inode, baseline, and restore checks, and the [interruption recovery procedure](DEMO.md#interruption-recovery) for the isolated failure tests.

## Readable storage naming update

| Check | Observed result |
| --- | --- |
| Ubuntu WSL `CIT244_TEST_INSTALLED=… python3 -m unittest discover -s tests -v` | **57 passed, zero skipped**, as UID 1000 with real rsync 3.2.7. Covered prefix bounds, punctuation, Unicode fallback, and collisions. An existing ID-only profile still recommended its real older snapshot, and its saved config, repository files, and restored file matched the fixture's original contents. Imported and custom settings continued to resolve to their existing paths. |
| Isolated WSL `pipx install --force` and installed wizard check | Rebuilt 1.1.0 in the existing isolated pipx test environment. From outside the checkout, created a new profile for a distinct test source and checked that its saved paths and Details matched the suggestions and full ID. |
| `bash scripts/demo.sh` and `bash scripts/profile_demo.sh` | Both passed in WSL, including the legacy config and custom destinations. Evidence at `/var/tmp/cit244-demo-p1rq52dw` and `/var/tmp/cit244-profiles-TD2Pfp`. |
| Windows `python -m unittest discover -s tests -q` | Nine portable tests passed; 48 Linux-dependent tests skipped. Python syntax, Bash syntax of both demos, and `git diff --check` passed. |

For the installed acceptance check on Kali, use the [readable storage walkthrough](DEMO.md#check-suggested-storage-names) after reinstalling from the updated checkout. This update was verified on WSL; the Kali desktop and live cron checks below remain separate.

## Prior Backup Profile feature verification

| Check | Observed result |
| --- | --- |
| `CIT244_TEST_INSTALLED=… python3 -m unittest discover -s tests -v` in Ubuntu WSL | **54 passed, zero skipped.** Ran as UID 1000 with Python 3.12.3 and real rsync 3.2.7. Includes five profiles, stable selection, isolation, catalog contention and interrupted publication, legacy restoration, and mixed and interrupted reviews. |
| Fresh isolated `pipx install` in WSL | Installed 1.1.0 in `/var/tmp/cit244-1-1-0-pipx-fOaI5F`, with a separate installation home and binary directory. The installed-entry regression ran in the full Linux suite. |
| Installed command from outside the checkout | Verified wizard, selection and switching, metadata overview, fixed-ID backup with closed input and a scheduler-style environment, and publication of a combined report with one unavailable profile. This was a direct command invocation. |
| `bash scripts/demo.sh` | All assertions passed. Legacy explicit config, verified snapshots, older approved copy, overwrite refusal and controlled low-space failure worked. |
| `bash scripts/profile_demo.sh` | All assertions passed. Registered Default from an existing baseline and snapshot, added and switched profiles, restored independent contents, and saved a partial report containing both failure and success. |
| Windows `python -m unittest discover -s tests -q` | Eight portable tests passed. The 46 Linux or rsync-dependent tests were skipped. |
| Developer checks | Python `compileall`, Bash syntax of both demos, local documentation links and menu labels, and `git diff --check` passed. |

The suite injects disk-full copy failures. Both demos use a controlled free-space threshold for reproducible failure. Neither requires filling a disk. Tests also check that metadata-only status does not scan or run rsync, that selected audits scan only their chosen sources, and that review results keep distinct counts and approved snapshot IDs. See the [design traceability table](DESIGN.md#requirement-traceability).

WSL evidence is at `/var/tmp/cit244-demo-u3c4gz6u` and `/var/tmp/cit244-profiles-oU3ClI`. The latter contains `combined-report.txt`, `overview.txt`, `failed-backup.txt`, and the restored copies. The operating system may clean up temporary evidence.

## Earlier evidence

Previous Kali demo and scheduler records apply to their original revisions.

## Verify on Kali

Use the [Kali transfer steps](../README.md#development-and-vmware-source-transfer) if you are updating a separate copy. From the updated checkout on Kali, run:

```bash
pipx install --force ".[gui]"
bin="${PIPX_BIN_DIR:-$HOME/.local/bin}"
python3 -m venv .venv
.venv/bin/python -m pip install ".[gui]"
QT_QPA_PLATFORM=offscreen CIT244_TEST_INSTALLED="$bin/linux-backup" .venv/bin/python -m unittest discover -s tests -v
bash scripts/demo.sh
bash scripts/profile_demo.sh
python3 scripts/install_launcher.py "$bin/traceback-gui"
"$bin/traceback"
```

Open **TraceBack** from Kali's applications menu and follow the isolated desktop walkthrough. Confirm the menu and taskbar show the icon, only one entry exists, and theme and geometry carry over. For the actual scheduler check, enable cron if needed with `sudo systemctl enable --now cron` and follow the [per-profile cron procedure](DEMO.md#prove-the-backup-was-scheduled). Capture the stable ID, before and after snapshot lists, and log. Verify the selected GUI profile can change while the scheduled ID stays fixed, then remove only the test entry.

To verify scheduling after relocation, follow the [temporary same-ID cron check](DEMO.md#scheduler-check-after-relocation). Compare the log's new snapshot ID with the snapshot manifest under the relocated path. The Kali desktop and live cron are separate from the observed WSL results.
