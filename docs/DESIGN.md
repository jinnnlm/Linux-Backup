# Design document

**TraceBack — File Integrity, Backup & Recovery**

Jim Lloyd Mondragon, Shiela Mae Nonescan, Allysseus Durban, and Keana Rose Andoque  
CIT 244 / BSIT-4A · December 04, 2026 · jimlloyd.mondragon@wvsu.edu.ph

## Problem and objective

A shared Linux workspace can lose approved work when a file is deleted, edited, or given different access permissions. The latest backup may contain the edited version. The utility records the version a user approves, finds the corresponding stored version after a change, and exports a verified copy. The desktop window supports everyday use, and explicit terminal commands and cron share the same backup engine.

## Functional requirements

| Operation | User-visible result |
| --- | --- |
| Desktop launch | Open Overview with no arguments, from the applications menu, or through the explicit `gui` command. |
| Backup Profile selection | Register distinct existing directories, choose by display name, and switch or inspect details. CLI jobs use stable IDs. |
| Manage Profile | Rename a display label or relocate one profile storage location without changing its ID or source. Preview and confirm before applying changes. |
| Baseline | Approve the current set of regular files and modes. Replacing approval requires `--replace` or explicit menu confirmation. |
| Audit | Report counts and paths for additions, deletions, content changes, and mode changes. Identify the newest matching approved snapshot when available. Optionally save the report. |
| Backup | Create a dated verified snapshot. Reuse eligible unchanged files from an earlier snapshot. Publish only after verification. |
| Restore | Select a snapshot and path, verify the saved bytes and mode, and export independently to a separate folder with overwrite protection. |
| Status | Check available space, baseline presence, the latest verified backup and its age, and the most recent recorded attempt. |
| Combined reviews | Read health metadata for the catalog, or explicitly audit a subset or all. Keep errors and successful results separate. |

Each Backup Profile covers one local Linux source and one local repository. Multiple independent profiles can protect different folders without moving the originals. The scanner includes nested regular files, hidden files, and names with spaces. It reports symbolic links and special files as skipped. Paths use slash-separated relative names. Backslashes and drive-like prefixes are rejected. Empty directories, special permission bits, directory metadata, ownership, ACLs, extended attributes, remote storage, and automatic retention are outside the recovery contract.

## Components and data flow

```mermaid
flowchart TD
  cron[User cron] --> cli[Argparse commands]
  installed[Installed TraceBack commands] --> cli
  source[Python source entry point] --> cli
  desktop[Applications menu] --> gui[Qt Widgets desktop]
  cli -->|default or gui| gui
  gui --> worker[One background request]
  worker --> adapter[Structured desktop adapter]
  adapter --> operations
  adapter --> management
  cli --> selector[Backup Profile selector and catalog]
  selector --> menu[One profile action menu]
  selector --> management[Manage Profile]
  menu --> management
  selector --> reviews[Explicit combined reviews]
  cli --> reviews
  reviews --> operations
  cli --> operations[Shared operations]
  menu --> operations
  cli --> setup[Setup and config validation]
  operations --> scanner[Streaming scanner]
  operations --> repository[Repository and metadata]
  operations --> rsync[rsync]
  rsync --> staging[Private staging data]
  staging --> scanner
  scanner --> verification[Compare source and staged records]
  verification --> published[Publish verified snapshot]
```

`pyproject.toml` maps the `traceback` and `linux-backup` commands to the same CLI and the `traceback-gui` and `linux-backup-gui` commands to the same GUI entry point. The checkout script also dispatches through argparse. Qt loads lazily on the GUI path after dependency and platform checks. `targets.py` provides shared target resolution, and `desktop.py` adapts typed requests and structured results. `profiles.py` owns the catalog, `reviews.py` handles observations and guarded reports, and `service.py` uses the scanner, repository, manifest, and path primitives.

`integrity_backup/__init__.py` supplies the display name, icon filename, and stable Qt and desktop identities. The runtime reads the PNG from the installed package and paints it through `QIcon`. The launcher updates `linux-backup.desktop` in place and uses a persistent, per-user copy of the same PNG. Qt exposes TraceBack as the display name while preferences still read the explicit `gui-preferences.ini` under the current profile registry root. [Qt display and desktop properties](https://doc.qt.io/qtforpython-6/PySide6/QtGui/QGuiApplication.html) · [QSettings](https://doc.qt.io/qtforpython-6/PySide6/QtCore/QSettings.html)

## Desktop interactions and state

The Qt main window uses four stacked pages under one persistent header. Fixed page controls surround expanding tables and the recovery splitter. Sort/filter models map view indexes to source rows with stable profile, snapshot, and file keys. Literal, case-insensitive search uses cached row text. Hidden selections clear without selecting a replacement. A worker accepts one task and delivers completion on the Qt thread. Snapshot and file responses must still match the session, profile, and visible selection that requested them before binding to widgets.

The table model supplies the same alignment role for each column's header and cells. The header and cell delegate paint text against a shared inset, with the sort marker on the opposite edge. A flexible text column takes spare viewport width until it is manually resized. Sort keys use recorded instants and numeric counts or byte sizes. A failed snapshot refresh clears its earlier action targets and keeps the diagnostic visible.

Review dialogs collect intent before submitting to the engine. Baseline replacement rechecks approval under the repository writer lock. Restore review binds a stable target, a snapshot manifest, and the final output path. The shared restore verifier checks the manifest, bytes, mode, and output again before publishing. Storage review passes the existing plan to the durable relocation engine. The GUI never reads confirmation from the terminal.

The overview reads repository metadata and the latest attempt records. A recent verified backup and a later failed attempt can both appear. Audits record bounded observations with start/finish times, raw category counts, and available baseline and matched-snapshot file digests. Result filtering changes the view of that batch. Original-value fields and table copy actions use the mapped source data. Theme and geometry use a separate XDG preferences file, and startup goes to Overview. Original icons, Inter Variable and its license, and offline help load through package resources outside the checkout.

## Configuration and repository layout

The app directory is `linux-backup/` under `$XDG_CONFIG_HOME`, with `~/.config` as the fallback. It contains the legacy `config.json`, version 1 `profiles.json`, and `profiles/<id>.json`. The selector takes a list snapshot before mapping numbers to stable IDs. It registers a valid legacy config once as `Default` (`default`), unless the source is registered. It resolves relative directories from the original config before copying, preserving all repository data. Explicit `--config` commands and targetless non-menu commands use the legacy file rules. No scheduled command relies on a menu choice.

The catalog records each ID, name, and canonical path anchors. Per-profile JSON uses the standard config fields. Reads verify the loaded paths agree with those anchors. Registration rejects duplicate names and sources and checks all directory roles for overlap, including application metadata paths. Symlink checks precede resolution. The repository identity guard rejects unowned nonempty repositories. The wizard reviews the expanded paths and requires confirmation before any settings write.

The Add Backup Profile wizard suggests `~/Backups/LinuxBackup/<readable-name>-<stable-id>` and `~/Recovered/LinuxBackup/<readable-name>-<stable-id>`. `profiles.storage_prefix` normalizes the validated name with NFKD, removes combining marks, replaces runs outside ASCII letters and digits with hyphens, and trims the result to at most 48 characters. An empty prefix becomes `Profile`. The wizard appends the full generated ID so equal prefixes still produce distinct paths. Manage Profile uses the same calculation to suggest a new directory during review. Ordinary operations use saved absolute paths, including ID-only, imported, and custom directories.

Registration takes the nonblocking `.profiles.lock`, rechecks against the current catalog, writes the complete settings to a new filename, then publishes the catalog by atomic replacement. A failure between the two writes can leave an unlisted settings file. The earlier catalog remains valid. Exact orphaned legacy settings can be reused on retry. Malformed catalog data is reported instead of reset.

`source_dir` and `repository_dir` are required strings. `restore_dir` is the default for the menu and can be omitted in existing configs. Direct restore takes `--output-dir`. Directory values resolve relative to the config's directory, with home expansion and symlink checks. All three directories must be disjoint. The source must be readable and searchable. `minimum_free_mib` is nonnegative and defaults to 100. `overdue_hours` is positive and defaults to 26. Both must be finite numbers at most 1e12.

```text
repository/
  repository.json                 # version and canonical source path
  .lock                           # exclusive writer lock
  baseline.json                   # approved source manifest
  attempts/<timestamp>-<id>.json  # one atomic outcome record per run
  snapshots/<snapshot-id>/
    manifest.json                 # verified snapshot metadata
    data/                         # regular file copies
  .staging-<random>/              # unpublished work, outside snapshots/
```

Repository identity metadata uses version 1 and the canonical source path. The application refuses to adopt a populated repository with missing identity or to use one associated with a different source. Baseline and snapshot manifests written by this version use schema 2. Each includes `version`, `kind`, `source`, and `created_at` in UTC. `files` maps a relative path to `sha256` (64 lowercase hexadecimal characters), `mode` (ordinary permission bits as an integer), and `size` (nonnegative bytes). `skipped` records excluded paths and their type. A snapshot also includes an `id` matching its directory and `verified: true`. Dates are parsed into timezone-aware values for sorting. Version 1 manifests from the earlier project remain readable and can lack size, and the previous `attempts.jsonl` is read when no new attempt records exist.

Each new backup attempt record has source, schema version, UTC time, outcome, and either a snapshot ID or an actionable error. JSON metadata is written to a temporary sibling, flushed, and renamed over the target. A failed attempt file write leaves previously recorded outcomes intact.

## Approval and lookup

The scanner checks file type without following links, streams SHA-256, and records ordinary access bits and size. It compares file identity and metadata before and after reading to catch common changes during a scan. Any read or traversal failure aborts the scan. A missing, invalid, or unreadable baseline prevents an audit from classifying files. Backup operations preserve baseline approval.

Audit compares the live and baseline path sets. Bytes and permissions are compared independently, so a file can contribute to both change counts. For each changed or deleted file, it searches completed validated manifests by descending recorded creation time. The source, relative path, SHA-256, and ordinary permission bits must match. A new file has no baseline version. The latest verified snapshot is printed separately from the recovery recommendation for each file. An invalid completed manifest causes a metadata error instead of an incomplete search presented as a definitive result.

## Backup, locking, and publication

1. The command, menu, and cron invocation all take the same nonblocking Linux `flock`. Baseline creation and replacement also take it. A second writer receives exit 3 from the command line. It can retry after the holder finishes.
2. Check the repository's available space against the configured floor and scan the source. Pass a NUL-delimited list of approved regular-file paths to rsync via stdin. An argument array accepts spaces without shell interpolation. rsync skips links, devices and other special files, preserves ordinary access modes and mtimes, and uses `--checksum` for content comparison. `--modify-window=-1` uses subsecond mtime when checking reuse on supported Linux filesystems.
3. Copy into a new staging directory. Use `--link-dest` with the newest completed data directory when a prior snapshot is available. Old completed files can share inodes with new snapshots. The application avoids `--inplace`, mode changes, and writes to prior snapshots.
4. Scan staging, compare paths, SHA-256, ordinary modes and size with the source manifest, and re-scan the source. Any mismatch, unexpected special file in staging, or read/copy error stops the run. If verified, save the manifest beside copied data and rename staging to `snapshots/<id>` on the same filesystem.
5. Record the outcome. If rsync or verification fails, clean up this run's staging and publish no snapshot. If a verified rename succeeded but writing its attempt record fails, the command identifies the already published ID and returns an error for reporting. Status derives the latest verified backup from completed manifests independently of attempt history.

Keep the source quiet while running backup. Pre- and post-copy scans detect many changes, but the filesystem remains live between observations. An actual disk-full error can occur after checking the floor and may also prevent recording an attempt. stderr and redirected cron output carry the error in that case. Config or lock failures before a writer starts are reported to stderr. A crash can leave unlisted staging. The operator can inspect it and remove abandoned staging after confirming no job is running. Retention is manual. Use physically separate storage for protection from source disk failure.

## Profile management and relocation recovery

The label update takes the catalog writer lock and replaces only the selected row's name. The catalog uses the same normalized duplicate check as add. Menus and commands keep the stable ID and read the current settings each time.

The shared operation lock at `.operations.lock` sits in application state. CLI entry points acquire it before reading a target and retain it through the last path use. The lock order is operation lock first, then the catalog writer lock for short settings work or the repository writer lock for data operations. Combined reviews release the catalog writer lock before scans. Management releases all locks for input and rebuilds the reviewed plan under the exclusive operation lock. If a backup is using shared access, an exclusive relocation attempt returns retryable exit `3`.

The relocation plan captures the selected raw catalog row, previous managed JSON and known alias contents, directory and parent inode identities, and the completed snapshot IDs. It checks path isolation, permissions, device IDs, and space for application metadata. A same-filesystem move uses descriptor-relative Linux `renameat2` with `RENAME_NOREPLACE`; settings-only restore changes leave the filesystem directories alone. The relocation checks repository identity and completed snapshot manifests without rehashing the stored files.

Before mutation, the app writes and syncs `relocation-pending.json` with a prepared plan. It syncs the renamed directory entries and atomically replaces the affected settings and relocation history. It verifies the stored location and settings agreement before marking the journal committed. A fresh process under exclusive access rolls back a prepared transaction or verifies a committed transaction before removing the journal. Rollback writes accept only recorded metadata values and move the recorded inode back only when the old path is unoccupied. Repeating recovery after another interruption is safe. Ambiguous state retains the journal and reserves both paths. Unrelated explicit configs can continue if the reservation records are readable.

The durable `relocations.json` keeps retired paths reserved after the journal clears and after further moves. A legacy config for the same source and old path is updated in the transaction. Other legacy overlaps are rejected. Separate config copies and user-chosen log targets require manual updates. All commands that share the state, including cron and direct checkout scripts, must be updated before moving. External edits and older executables cannot be coordinated.

## Restore and status

Restore validates the snapshot ID, loads the completed manifest, and finds the selected relative file. It rejects traversal, symlink components, protected destinations, and an existing output. Linux directory descriptors with `O_NOFOLLOW` protect the source and destination walks. The recovered copy is written to a temporary file, checked against the manifest, given the recorded mode, and flushed. An atomic no-overwrite link publishes the independent output, and the temporary name is unlinked. The snapshot's inode is never used for the exported copy.

Status reads metadata and checks filesystem free space. It does not hash file contents. The latest verified snapshot, overdue status, and latest attempt remain separate so a failed run can be visible beside an older recovery point. With no baseline, snapshot, or prior attempt, status shows that initial state. The common command exit codes and operator remedies are in [README.md](../README.md).

## Combined reviews

The status overview resolves each entry without recursively scanning the source. It checks source availability separately and reuses repository status to show historical data when readable. An error for one entry does not stop the rest. Status supplies no change counts.

The audit resolves the entire requested selection to ordered, deduplicated stable IDs before work. It snapshots catalog entries and calls the normal audit sequentially. Each result records start and finish times and its own unique-path and category counts. A failed check has no counts. Ctrl+C identifies the incomplete profiles and stops the remaining scans. Exit `1` takes precedence over retryable exit `3`; findings are successful evaluations. A combined report preflights all registered destinations before scans. After evaluation it briefly holds the catalog lock to recheck the destination against the latest entries and publishes a new file atomically. Existing files and symlinks are refused. A missing source can be reported if its paths are known. A corrupt config can make report preflight fail. No catalog lock is held while a file audit runs.

## Requirement traceability

| User requirement | Command or implementation | Verification |
| --- | --- | --- |
| Install and open the GUI or explicit commands from any directory | `pyproject.toml`, `cli.main`, `gui/launch.py` | Installed-entry and packaged resource checks; explicit menu and headless dispatch regressions. |
| Confirm requests and keep the desktop responsive | `gui/dialogs.py`, `gui/workers.py`, `desktop.py` | Qt tests cover validation, approval, concurrent submissions, context changes, and safe window close. |
| Add, inspect and switch Backup Profiles | `profiles add`, `profile_menu.selector`, `ProfileRegistry` | Five-source registry test, duplicate and overlap checks, switch and details, failed publication and writer contention tests. |
| Suggest readable storage and retain existing paths | `profiles.storage_prefix`, `profile_menu.add_profile`, `ProfileRegistry.load` | Prefix bounds and punctuation, Unicode fallback, distinct IDs after prefix collisions, and live audit against an existing ID-only snapshot. |
| Keep legacy and scheduled targets stable | `ProfileRegistry.register_legacy`, `--profile`, `--config` | Real-rsync legacy and fixed-target regressions, relative paths, and explicit config operation with a corrupt catalog. |
| Manage one profile and retain recoverability | `profiles rename`, `profiles move-storage`, `management.py`, `coordination.py` | Normalized names, alias publication, real hard-link preservation, no-overwrite race, injected crashes, and competing CLI processes. |
| Configure independent paths and thresholds | `setup`, `config.default_config_path`, `validate_config`, `atomic_json` | `SetupTests`, `ConfigPathTests`, and `ConfigurationTests` cover XDG, explicit override, bad input, declined and interrupted setup. |
| Approve or deliberately replace the reference | `baseline`, `service.create_baseline`, `scanner.scan` | `BaselineTests`, `ScannerTests`, menu replacement test, and demo. |
| Audit changes and save the approved-version recommendation | `audit --report`, `service.audit`, `compare_files` | Scanner categories, unreadable CLI audit, CLI report and newest-match tests, and demo. |
| Reuse unchanged storage and verify before publication | `backup`, `service.run_rsync`, `Repository.lock` | Real rsync integration tests check hard links, mode and mtime, and staging. Threshold, interrupted copy, injected rsync failure and verification mismatch exercise failure paths. A physically full disk is simulated. |
| List and recover one approved file safely | `snapshots`, `restore`, `service.restore`, `paths.open_directory` | Real restore tests, invalid paths, overwrite refusal, damaged data, older format support, and menu confirmation. |
| Report current backup health | `status`, `service.status`, `Repository.latest_attempt` | Initial status runs without a content scan. Low-space checks distinguish a failed attempt from the last verified backup, and a malformed legacy log is rejected. |
| Review multiple Backup Profiles | `profiles status`, `profiles audit`, `reviews.py` | Five-row read-only overview, subset and all audits, partial outcomes, interruption, safe report publication, and real-rsync isolated recovery. |
| Launch from the applications menu | `scripts/install_launcher.py` | Entry generation checks absolute executables, escaped paths, a packaged icon, and `Terminal=false`. Kali Xfce acceptance needs the live VM. |
| Align tables and retain useful ordering | `gui/widgets.py`, `gui/pages.py` | Offscreen sorting and resizing regression, plus measured rendered text insets and Wayland captures. |
| Schedule jobs and gather reproducible evidence | `scripts/demo.sh`, `scripts/profile_demo.sh`, per-profile crontab instructions | Both Linux demos and noninteractive commands checked. A scheduler-triggered run in Kali is a separate presentation check. |
| Install a published revision | `pyproject.toml`, README maintainer workflow | Isolated pipx installation checks the reviewed checkout. Repeat from a fresh GitHub clone after pushing the revision. |

## Evaluation

The supplied requirement DOCX sets the weights for design (20%), implemented and commented code (40%), standalone documentation (30%), and demonstration with error handling (10%). The suite checks the scanner, repository, real rsync copies, restoration, locking, and both terminal entry points. The repeatable demo records a deliberately failed backup. Follow the demo guide to verify a scheduler-triggered run on Kali. [Demonstration guide](DEMO.md) · [Development verification](VERIFICATION.md)
