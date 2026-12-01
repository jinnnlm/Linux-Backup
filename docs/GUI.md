# TraceBack desktop guide

Install the GUI extra and open **TraceBack** in the applications menu or run `traceback`. The `linux-backup` and `linux-backup-gui` aliases use the same settings as `traceback` and `traceback-gui`. Explicit terminal commands also work in a headless installation. [Installation and commands](../README.md)

## First profile

1. Select **Add Profile** and enter a name such as **Research**. Browse to an existing working directory. Your files stay in that directory.
2. Review the suggested backup repository and recovery destination. The repository holds snapshots and approval metadata. A recovery destination holds independent exported copies. Customize either path and the thresholds if needed.
3. Choose **Review Profile**, check the resolved paths and generated stable ID, then choose **Save Profile**.
4. On Overview, open **More actions → Create / Replace Baseline** and confirm what to approve. A baseline records fingerprints and permissions. Then choose **Back Up Now** to publish recoverable contents.
5. Protect another existing folder by adding another profile. Use the **Current profile** picker or either profile table to change context.

Open the picker with **Alt+P**. Type all or part of a profile name, path, or stable ID, then select a result and press Enter or **Switch Profile**. On a page, **Ctrl+F** focuses its main search field. Search matches literal text without regard to case. Clear the query to see the full table again. Tables have their own scrollbars, and the page controls stay in place while you scroll.

The GUI records a new baseline or a replacement only after a separate confirmation. Review the name and source carefully before replacing approval. An unchanged snapshot can still match a previously approved file after later snapshots contain edits.

## Overview and File Changes

**Recent backups** counts profiles with a verified snapshot within each profile's overdue interval. **Needs attention** counts each profile once when it has any reported issue, such as missing approval, an overdue or missing backup, low space, inaccessible data, or a failed latest attempt. A profile can have a recent snapshot and a subsequent failure. The selected profile and Details explain the issue. Free-space figures describe the selected repository's filesystem.

Overview’s summary cards cover the whole registered or explicit-config context. **Showing … profiles** counts the filtered rows. On Backup Profiles you can also filter by health. If a search hides the current row, the header retains the current profile and row actions require a visible selection again.

Overview reads metadata. **Not checked** means no audit has run for that profile in this GUI session. **Last checked** identifies the time of an on-demand observation. Results marked **Historical** were observed under different settings, approval, or latest backup metadata. Use **Refresh** after another instance or cron runs. Local timestamps include a timezone; snapshot and CLI metadata retain UTC.

On **File Changes**, choose **Run Audit** for the current profile or **Audit Profiles** to select several. The audit picker counts all selected IDs, including those hidden by its search, and reviews the chosen names and IDs before running. The summary shows each observation time, unique changed paths, and category counts. A path can match multiple categories. Filter by audited profile, file path, or change type. **No matching results** describes the filter. **No changes in completed audit** describes an observation, and **Not evaluated** includes failures. **Export Report** writes the complete audit observations to a new path outside protected folders.

## Recovery

On **Backups & Recovery**, search snapshots by ID or date, choose a visible snapshot, and search its recorded file paths. A filter that hides the selected snapshot clears the file selection and requires you to choose a visible snapshot again. For a changed file with a valid match, **Restore Approved Version** on File Changes selects the snapshot that contains the approved bytes and mode.

Choose or browse to a separate output folder. The review shows the profile, source, chosen file, snapshot date and full ID, and actual output file. Confirm **Restore** to verify and publish one independent copy. When it finishes, open the containing folder from the result dialog. If the output already exists, choose a new folder. Review the live file separately before moving any recovered copy into your working folder.

## Details and copy

Select an activity row on Overview and choose **View details**. It shows the profile, stable ID, recorded UTC timestamp and local offset, event outcome, relevant paths, and any snapshot ID or failure message. For file and snapshot rows, use the corresponding **Details** action. Double-click or press Enter on those rows to open details. Select a table cell and press **Ctrl+C**, or right-click it and choose **Copy cell**. A **Copy** button in a dialog copies the full value even when the display wraps it.

A **Snapshot ID** identifies a whole backup. **Baseline file SHA-256** is the recorded fingerprint of the approved file. **Snapshot file SHA-256** is the fingerprint from the selected snapshot’s manifest. The GUI shows each digest when its record supplies it.

Text columns align to the left and numeric counts and byte sizes align to the right. Sort dates by their recorded instants and resize a column by dragging its header separator. Older manifests without a recorded size show a dash.

## Profile management

On **Backup Profiles**, use **View Details** for the stable ID and actual paths, or **Manage Profile** to rename or move one saved storage location. The source can be offline while managing valid settings. A display-name change keeps the stable ID and paths. For a storage move, choose an existing parent and type the new final folder name. The final directory must be absent and an existing storage directory must stay on the same filesystem. An uncreated recovery folder can be updated as a settings-only change.

Preview and confirm before applying. If settings, snapshot metadata, or paths change during review, refresh and review again. Bring every app and scheduled command that shares the catalog up to date before relocating. Use the same stable profile ID and XDG state for the existing cron command. Update independent copied configs and custom log paths where appropriate. Legacy default aliases that match the source and old path are updated through the existing transaction.

## Appearance and Help

Change **Dark** or **Light** in the persistent application header. Appearance applies across the window and dialogs. The app uses the packaged Inter Variable face at 14 logical pixels for body text. If Qt cannot load it, the fallback order is Noto Sans, DejaVu Sans, then system sans. The theme and geometry live in `gui-preferences.ini` in the app's XDG configuration directory. The window opens on Overview, including when older preferences contain a saved page. **Help / About** shows the app version, Qt platform, resolved font, configuration location, offline guidance, and documentation.

While a task runs, navigation stays available and conflicting controls are disabled. Leave the window open until the current task finishes. A backup or move reports success after the engine verifies publication. Scheduling works without the desktop app open. [Cron setup and verification](../README.md#schedule-backups-and-verify-cron)

## Qt and launcher diagnosis

- From a terminal in the graphical session, run `traceback gui` to see startup errors. Set up PATH with `pipx ensurepath` or use the installed absolute executable path. Install or update with `pipx install --force ".[gui]"` from the checkout if PySide6 is missing.
- If Qt cannot open the display, confirm you are signed into the Linux desktop and inspect `DISPLAY`, `WAYLAND_DISPLAY`, and any custom `QT_QPA_PLATFORM`. Use a named command such as `traceback profiles status` for a display-free session.
- For an X11 plugin failure, run the checks below. Kali/Debian provides `libxcb-cursor0` when `libxcb-cursor.so.0` is missing. Use the reported missing library to identify the correct OS package. [Qt Linux runtime requirements](https://doc.qt.io/qt-6/linux-requirements.html)

```bash
QT_DEBUG_PLUGINS=1 traceback gui
qt_python="$(pipx environment --value PIPX_HOME)/venvs/linux-backup/bin/python"
plugins=$("$qt_python" -c 'from PySide6.QtCore import QLibraryInfo; print(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath))')
ldd "$plugins/platforms/libqxcb.so" | grep 'not found'
```

- If the applications-menu entry or icon is missing, rerun `python3 scripts/install_launcher.py` from the refreshed checkout. Check the `linux-backup.desktop` file it prints, the absolute `Exec` and `Icon` entries, and the executable with `traceback-gui --help`. Reinstall from the updated source if the window's packaged resources are missing.
- For an offline source, reconnect it at its saved path. For insufficient space, permissions, missing rsync, failed copy, or Busy, read the error and check the affected path or dependency. Retry after competing work finishes. For an invalid or overlapping destination, choose a new safe path.
- If recovery stops with a pending relocation, preserve both paths and the state files. Read the paths and recovery error before making changes. [Interruption recovery](DEMO.md#interruption-recovery) · [Additional troubleshooting](../README.md#troubleshooting-and-retention)

TraceBack is MIT licensed. PySide6, Qt, and Shiboken have their own licensing. The packaged [third-party notice](../integrity_backup/gui/resources/NOTICE.txt) credits these dependencies and links to their license information.
