## Protect an existing folder

Choose **Add Profile**, enter a display name and browse to your working folder. TraceBack assigns a stable ID and suggests separate storage paths. Saving records the settings. Your original files stay in the source folder.

- **More actions → Create / Replace Baseline** records the approved file fingerprints and permissions.
- **Back Up Now** creates a verified snapshot with recoverable contents.
- **File Changes** compares the current source with approval. Use **Audit Profiles** to select several registered profiles.
- **Backups & Recovery** lets you browse a snapshot and export one verified, independent file. An audit can find an older snapshot that contains the approved version.

## Find profiles and inspect records

Use **Alt+P** to open the current-profile picker. Type a name, path, or ID, then select a result and press Enter or choose **Switch Profile**. **Ctrl+F** focuses the active page's search. Filters operate on loaded results and a hidden row needs a visible selection before you can act.

Use **Appearance** in the header to change the theme. Select an activity row and open **View details**. Copy values with the dialog's **Copy** buttons, **Ctrl+C** in a table, or **Copy cell** from the table's context menu. A snapshot ID identifies a backup. A file's SHA-256 is the fingerprint recorded for its contents.

## Manage storage and scheduled backups

Open **Manage Profile** to rename the label or review a change to one storage path. A disk move requires a new final directory on the same filesystem. Use the same stable ID and application state in any existing cron entry. Close older app sessions and update scheduled executables before relocating.

## Install or update

Close older instances, then update the Git checkout and run `pipx install --force ".[gui]"`. Refresh the applications-menu entry with `python3 scripts/install_launcher.py`. Launch **TraceBack** from the menu or run `traceback`. Existing `linux-backup` commands, profiles, and preferences still work.

[Full application manual](https://github.com/jinnnlm/Linux-Backup#readme)

Jim Lloyd Mondragon, Shiela Mae Nonescan, Allysseus Durban, and Keana Rose Andoque  
CIT 244 · MIT License · jimlloyd.mondragon@wvsu.edu.ph
