# TraceBack demonstration on Kali Linux

Jim Lloyd Mondragon, Shiela Mae Nonescan, Allysseus Durban, and Keana Rose Andoque  
CIT 244 / BSIT-4A · December 04, 2026 · jimlloyd.mondragon@wvsu.edu.ph

## Desktop acceptance on Kali Xfce

Explain the problem in one example. A working file can be edited after approval, and the newest backup can legitimately contain the edit. TraceBack uses a SHA-256 baseline and recorded permissions to find the verified snapshot with the approved bytes and mode. Python and rsync perform the backup and recovery. The Qt desktop runs those operations in the background.

From the checkout, install or refresh the desktop package and create an isolated practice catalog. These commands do not edit real profile settings.

```bash
pipx install --force ".[gui]"
python3 scripts/install_launcher.py
app="${PIPX_BIN_DIR:-$HOME/.local/bin}/traceback"
fixture=$(mktemp -d /var/tmp/cit244-gui-demo.XXXXXX)
export XDG_CONFIG_HOME="$fixture/settings"
mkdir -p "$fixture/research/source" "$fixture/notes/source" "$fixture/relocated"
printf 'approved original\n' > "$fixture/research/source/report.txt"
printf 'archived notes\n' > "$fixture/research/source/removed.txt"
printf 'same bytes, different mode\n' > "$fixture/research/source/permissions.txt"
printf 'separate profile\n' > "$fixture/notes/source/notes.txt"
chmod 640 "$fixture/research/source/report.txt" "$fixture/research/source/permissions.txt"
printf 'Practice directory %s\n' "$fixture"
"$app" gui
```

1. Open **TraceBack** from the Xfce applications menu. Confirm there is one entry with the emerald icon and that it opens the TraceBack window without a terminal. For the isolated exercise, use the launch from the command above.
2. Use **Add Profile** twice. Name the practice profiles **Research** and **Notes**. Browse to each printed source and set distinct repository and recovery paths under the fixture. For Research, use `research-repo` and `research-restored`. For Notes, use `notes-repo` and `notes-restored`. Review the resolved paths and save. The app generates the IDs.
3. In Research, open **More actions → Create / Replace Baseline**, confirm, then choose **Back Up Now**. Copy the first snapshot ID from the result dialog. For Notes, create its own baseline and backup. In the fixture terminal, run the four changes below and back up Research again.
4. In **File Changes**, select both profiles through **Audit Profiles** and review the names and IDs before running. Expect four changed paths in Research and zero in Notes. Compare observation times and filter by **Content modified**. Export to a new path under the fixture outside the profile folders. Select Research's modified file and use **Restore Approved Version**. Confirm the older snapshot ID and output file. Compare the recovered text and mode with the original approved values and confirm the live file still says `edited source`.
5. Open **Backup Profiles → Manage Profile** for Research. Rename it to **Research Archive**. Preview a move using `$fixture/relocated` as the parent and an unused folder name. Apply it, compare snapshot IDs, and restore a sample to a fresh output folder. Notes should retain its paths and snapshot IDs.
6. Trigger a safe refusal by restoring to an already occupied output file or by previewing a move to a directory that already exists. Read the error and verify the earlier result stays accessible.
7. Use **Appearance** in the header on either page. Try Dark and Light, close the window when idle, and reopen with the same XDG state. At 1280×720 and 1366×768, scroll tables and confirm the toolbar stays fixed. Increase display scaling and check the action buttons and keyboard focus. Press **Alt+P**, type a known profile, use Down and Enter, and verify that typing alone leaves the selected profile unchanged. Use **Ctrl+F** for the active page's search.
8. Use **View Details** to copy the same Research ID, or run `"$app" profiles`. Adapt the [scheduler check after relocation](#scheduler-check-after-relocation) to this fixture by setting `RESEARCH_ID`, `NOTES_ID`, and `new_repo` from Details and collecting before lists. Confirm one cron-created log ID matches a manifest in the new repository. Remove only the temporary test entry.

```bash
printf 'edited source\n' > "$fixture/research/source/report.txt"
printf 'new material\n' > "$fixture/research/source/added.txt"
rm -- "$fixture/research/source/removed.txt"
chmod 600 "$fixture/research/source/permissions.txt"
```

### Final screenshot checklist

- The Xfce menu entry and Help / About showing the TraceBack icon and name.
- Overview in Dark and Light, with the sidebar brand and the profile status and activity tables visible.
- Profile setup or the searchable profile picker.
- File Changes with the audit summary and the four change categories.
- Backups & Recovery with right-aligned counts and byte sizes, plus the approved-version restore review.
- Occupied-output refusal, followed by continued use of the app.

Capture those views from the reviewed Kali build. Earlier Linux Backup captures show the prior identity. Keep the fixture and test logs separate from real profile records. [Desktop guide](GUI.md) · [Observed Wayland evidence](VERIFICATION.md)

## Command-line presentation outline

1. Explain how an edit, deletion, or permission change can make a working file differ from approval. Show the Backup Profile selector and distinct source paths. Both terminal entry points and the desktop launcher use the same operations.
2. Show the baseline, first full snapshot, and second snapshot. Explain checksum verification, staging, and hard links.
3. Use the menu to audit and restore an approved file from the older snapshot. Check the exported bytes and access mode.
4. Show the handled low-space error and the prior verified backup still visible in status. Audit one healthy and one unavailable profile and save their distinct results in a combined report.
5. Present the actual cron-launched snapshot and the evidence from the redirected output.

## Show setup and the installed launch

In the final Kali checkout, install the application with pipx and verify the command. If an earlier `linux-backup` is installed, follow the README update steps after testing this checkout. The numbered menu is useful for comparing the same actions in a terminal. [Installation and updates](../README.md)

```bash
project_dir=$PWD
pipx ensurepath
pipx install ".[gui]"
app="${PIPX_BIN_DIR:-$HOME/.local/bin}/traceback"
"$app" --help
python3 scripts/install_launcher.py "${PIPX_BIN_DIR:-$HOME/.local/bin}/traceback-gui"
```

Run `"$app" menu` and choose **A — Add Backup Profile**. Enter a display name and an existing source. TraceBack automatically generates a stable profile ID. A profile you name `Thesis Draft` gets suggestions such as `~/Backups/LinuxBackup/Thesis-Draft-PROFILE_ID` and `~/Recovered/LinuxBackup/Thesis-Draft-PROFILE_ID`, where `PROFILE_ID` stands for the generated ID. Press Enter for suggested storage and thresholds, review the paths, and type `yes` to save. [Full setup example](../README.md#one-time-setup)

Use `cd "$HOME"` and run `"$app" menu` to show the terminal selector from outside the checkout. Return to the checkout for the demos.

### Check suggested storage names

Use a separate catalog and a distinct test source. The wizard saves the paths, and Details shows them without creating a backup or a recovered file.

```bash
naming_check=$(mktemp -d /var/tmp/linux-backup-naming.XXXXXX)
naming_check=$(cd "$naming_check" && pwd -P)
mkdir "$naming_check/source"
printf '%s\n' "$naming_check/source"
XDG_CONFIG_HOME="$naming_check/settings" "$app" menu
```

Choose **A**, enter `Lab Notes` and the printed source path, accept the suggestions, and type `yes`. Select the new profile and choose **8**. Both saved paths should end in `Lab-Notes-` followed by the exact ID in the heading. Exit with **7**. To check a pre-existing profile in its usual catalog, run `"$app" --profile OLD_ID menu` with its real ID and choose **8**. Compare the source, repository, and restore paths to that profile's settings from before the update.

## Backup Profile demonstration

```bash
cd "$project_dir"
bash scripts/profile_demo.sh
```

This script puts its settings, sources, repositories, and restored files in a fresh temporary directory. It creates a legacy baseline and backup first, then shows them under **Default** after one-time registration. It adds **Thesis Draft** and **Travel Photos** from two existing fixture folders and chooses custom storage within the fixture. It uses the menu to select Thesis, view details, create a baseline and backup, then switch to Default. Both Default and Thesis contain `notes.txt` with different approved contents. After editing the originals, the script audits and restores each approved version separately. Thesis also gets a newer verified snapshot with the edited data.

The script deliberately fails a Thesis backup through a disposable high-threshold config. It moves only its own Travel fixture to simulate a disconnected source. The overview shows Thesis's recent verified backup and later failed attempt. The selected audit returns `1` because Travel is unavailable, while Thesis reports one modified path and the older approved snapshot ID. The `combined-report.txt` evidence includes both results.

To walk through it manually, set `PROFILE_EVIDENCE` to the exact printed directory and use the printed IDs. Keep the custom XDG directory scoped to a demonstration terminal.

```bash
PROFILE_EVIDENCE='PASTE_THE_PRINTED_BACKUP_PROFILE_EVIDENCE_PATH'
export XDG_CONFIG_HOME="$PROFILE_EVIDENCE/settings"
linux-backup profiles
linux-backup menu
```

1. Confirm Default is already registered and shows its original baseline and snapshot under **6**. Choose **9** and select Thesis. Use **8** to show its ID and paths, and **2** to compare the edited file to approval. Use **5** with the approved snapshot ID, `notes.txt`, and a new output directory. The script has already used the default restore destination once.
2. Return with **9** and choose **S**. Compare Thesis's verified snapshot with its failed latest attempt. Travel is unavailable. Status supplies no change counts.
3. Choose **U**, select the current numbers for Thesis and Travel (in the unchanged fixture, `2,3`), and enter a new absolute report path outside the profile folders and settings. For example, enter the printed evidence directory followed by `/manual-selected.txt`. Confirm the audit lists only those two profiles. Travel should be marked not evaluated. Exit with **Q**.
4. To repeat the controlled failure, run `linux-backup --config "$PROFILE_EVIDENCE/controlled-failure.json" backup`, expect exit `1`, then use `linux-backup --profile THESIS_ID status` to show the previous snapshot remains available. Replace `THESIS_ID` with the printed stable ID.

The automated suite registers five independent folders and checks status for all five. The three fixture entries keep the on-screen demonstration easy to read.

## Manage Profile acceptance

Use a new terminal and an installed command built from the updated checkout. The following commands use disposable directories on Kali's Linux filesystem and a private catalog. The fixture supplies the display names `Research` and `Notes` to the wizard and reads the IDs that TraceBack generates.

```bash
app="${PIPX_BIN_DIR:-$HOME/.local/bin}/linux-backup"
fixture=$(mktemp -d /var/tmp/cit244-manage-demo.XXXXXX)
export XDG_CONFIG_HOME="$fixture/settings"
mkdir "$fixture/research-src" "$fixture/notes-src" "$fixture/new storage"
printf 'approved original\n' > "$fixture/research-src/approved.txt"
printf 'unchanged file\n' > "$fixture/research-src/fixed.txt"
printf 'independent notes\n' > "$fixture/notes-src/notes.txt"
chmod 640 "$fixture/research-src/approved.txt"

add_fixture_profile() {
  printf '%s\n' "$1" "$fixture/$2-src" c "$fixture/$2-repo" \
    "$fixture/$2-restored" 0 26 yes | "$app" profiles add
}
add_fixture_profile Research research
add_fixture_profile Notes notes
RESEARCH_ID=$("$app" profiles | awk '$1 == "Research" { print substr($2, 2, length($2)-2) }')
NOTES_ID=$("$app" profiles | awk '$1 == "Notes" { print substr($2, 2, length($2)-2) }')
printf 'Research %s\nNotes %s\n' "$RESEARCH_ID" "$NOTES_ID"

"$app" --profile "$RESEARCH_ID" baseline
"$app" --profile "$NOTES_ID" baseline
"$app" --profile "$NOTES_ID" backup
"$app" --profile "$NOTES_ID" snapshots > "$fixture/notes.before"
"$app" --profile "$RESEARCH_ID" backup
FIRST=$("$app" --profile "$RESEARCH_ID" snapshots | awk '$NF == "verified" { print $1; exit }')
printf 'edited live copy\n' > "$fixture/research-src/approved.txt"
"$app" --profile "$RESEARCH_ID" backup
"$app" profiles rename "$RESEARCH_ID" "Research Archive"
"$app" --profile "$RESEARCH_ID" snapshots > "$fixture/research.before"
cp "$fixture/research-repo/baseline.json" "$fixture/approved-baseline.json"
stat -c '%d:%i %a' "$fixture/research-repo"/snapshots/*/data/fixed.txt > "$fixture/links.before"

new_repo="$fixture/new storage/Research-Archive-$RESEARCH_ID"
"$app" profiles move-storage "$RESEARCH_ID" --backup-dir "$new_repo" --dry-run
test -d "$fixture/research-repo" && test ! -e "$new_repo"
"$app" profiles move-storage "$RESEARCH_ID" --backup-dir "$new_repo" --yes
test ! -e "$fixture/research-repo"
"$app" --profile "$RESEARCH_ID" snapshots | tee "$fixture/research.after"
diff -u "$fixture/research.before" "$fixture/research.after"
cmp "$fixture/approved-baseline.json" "$new_repo/baseline.json"
stat -c '%d:%i %a' "$new_repo"/snapshots/*/data/fixed.txt > "$fixture/links.after"
diff -u "$fixture/links.before" "$fixture/links.after"
"$app" --profile "$RESEARCH_ID" audit
"$app" --profile "$RESEARCH_ID" restore "$FIRST" approved.txt --output-dir "$fixture/research-restored"
cat "$fixture/research-restored/approved.txt"
stat -c '%a' "$fixture/research-restored/approved.txt"
"$app" --profile "$NOTES_ID" snapshots > "$fixture/notes.after"
diff -u "$fixture/notes.before" "$fixture/notes.after"
test -d "$fixture/notes-repo"

mkdir "$fixture/occupied"
move_exit=0
"$app" profiles move-storage "$RESEARCH_ID" --backup-dir "$fixture/occupied" --yes || move_exit=$?
printf 'Expected exit 1, got %s\n' "$move_exit"
test "$move_exit" -eq 1
```

The audit should recommend the first snapshot for `approved.txt`. The recovered file should contain `approved original` with mode `640`. The shared inode listing and both snapshot lists should match their before files. The occupied destination should be refused while the new repository stays usable. To repeat the experience in the menu, enter **10** in **Research Archive** or **M** on the selector. Choose **3** and an unused folder under `$fixture/new storage` to move the existing recovered copy. Then choose **8** in the main menu to see the updated saved paths. The **Notes** profile keeps its ID, settings, and repository.

### Interruption recovery

From the updated checkout, run the recovery checks in temporary fixtures. They exit a child process immediately before and after the rename, settings writes, commit marker, and journal removal. A separate process checks that recovery preserves the inode and that catalog, managed config, and legacy alias agree. The second test places an unexpected file at the old location, exercises the refusal, and exits another process during rollback before verifying the next retry.

```bash
python3 -m unittest -v \
  tests.test_management.ManagementTests.test_fresh_process_recovers_every_publication_step \
  tests.test_management.ManagementTests.test_interrupted_recovery_and_ambiguous_disk_state
```

For an actual interrupted move, run the updated command with the same application state, for example `linux-backup --profile PROFILE_ID status`. A prepared move rolls back and a committed move is verified. If recovery stops, retain `relocation-pending.json` and `relocations.json` in the app settings directory. Read the reported old and new paths and make the original filesystem and settings accessible again. If the app reports an unexpected entry or edited settings, preserve copies and verify the recorded inode and before/after values before clearing a conflict. Never replace or merge a directory as a repair. Retry the status command, then compare snapshots and restore a sample. A dry run leaves any existing pending state alone.

### Scheduler check after relocation

Keep the acceptance fixture's `app`, `fixture`, `RESEARCH_ID`, `NOTES_ID`, `new_repo`, and `XDG_CONFIG_HOME` values. First check that cron is active in Kali. Save the current snapshot list, print a temporary crontab line, and add that line with `crontab -e`. Its stable ID is the same one used before relocating.

```bash
systemctl is-active cron
"$app" --profile "$RESEARCH_ID" snapshots > "$fixture/before-cron"
printf '* * * * * XDG_CONFIG_HOME="%s" "%s" --profile %s backup >> "%s" 2>&1 # CIT244-MOVE-TEST\n' \
  "$XDG_CONFIG_HOME" "$app" "$RESEARCH_ID" "$fixture/move-cron.log"
crontab -e
```

Wait across a minute boundary without running a manual backup. Edit the crontab again to remove only the line ending `# CIT244-MOVE-TEST`, then inspect the evidence.

```bash
crontab -l
tail -n 20 "$fixture/move-cron.log"
cron_id=$(awk '/Verified backup published:/ { id=$4 } END { print id }' "$fixture/move-cron.log")
test -n "$cron_id"
grep -F "[$RESEARCH_ID]" "$fixture/move-cron.log"
grep -F "$cron_id" "$fixture/before-cron"   # Expect no match
"$app" --profile "$RESEARCH_ID" snapshots | grep -F "$cron_id"
test -f "$new_repo/snapshots/$cron_id/manifest.json"
test ! -e "$fixture/research-repo"
"$app" --profile "$NOTES_ID" snapshots | diff -u "$fixture/notes.before" -
```

Record the scheduled log, the new snapshot ID in the relocated repository, and the unchanged snapshot list for **Notes**. If cron is inactive, the earlier scheduling section shows how to enable it. [Cron setup](#prove-the-backup-was-scheduled)

## Run the checks and create the demo

Start Kali in VMware and log in with the student account. Install Python, rsync, and cron. Use the finalized clone or a fresh copy on Kali's own filesystem. Run these commands from that project's root. [Development transfer](../README.md#development-and-vmware-source-transfer)

```bash
cd "$project_dir"
id
python3 file_audit_backup.py --help
python3 -m unittest discover -s tests -v
bash scripts/demo.sh
```

The demo creates a fresh `cit244-demo-*` directory under `/var/tmp` and writes `demo/config.json` at the project root. It prints the canonical absolute evidence path, which may differ if `/var/tmp` is a symlink. Use the exact printed path for follow-up commands. Expect these events in order.

1. `baseline` records four regular files. A symbolic link and a FIFO are reported as skipped. The unchanged `audit` prints `No changes`.
2. The first `backup` publishes the approved snapshot. The script changes `nested/.lab/settings.conf` from `LAB_MODE=safe` to `LAB_MODE=risk` while preserving size and mtime, deletes `docs/recovery plan.txt`, adds `new notes.txt`, and changes `permissions.txt` from mode `640` to `600`.
3. The second `backup` publishes the edited state. An unchanged file shares its inode across snapshots. The older data and mode remain intact. The baseline stays the approved reference.
4. `audit --report` shows one path per change category. The hidden config, deleted plan, and permissions-only change match the first snapshot. The newly added notes have no approved version. The latest verified backup is the second snapshot.
5. `restore` exports the approved hidden config and the deleted plan into `script-restored`. The script checks approved bytes, mode `640` for the config, and independence from the snapshot inode. A repeated restore exits `1` with `Output already exists`.
6. The script runs `backup` using `config.failure.local.json`, whose minimum free space exceeds the repository filesystem's capacity. Expect exit `1` and `Insufficient free space`. The snapshot list still contains the same two IDs. `status` shows the newer of those IDs as verified and the latest attempt as failed.

The script retains the audit report, baseline, snapshot manifests, attempt records, transcript, copies, and `NEXT-STEPS.txt` in the printed evidence directory. The operating system's temporary-file cleanup policy determines how long they remain there. Copy any evidence you need to a permanent folder. Each fresh run updates `demo/config.json` to point to the new fixture.

## Show the terminal menu

```bash
python3 file_audit_backup.py --config demo/config.json audit
python3 file_audit_backup.py --config demo/config.json snapshots
python3 file_audit_backup.py --config demo/config.json status
python3 file_audit_backup.py --config demo/config.json menu
```

Type an invalid choice such as `abc`, then `2`. Show that input recovers and the audit recommends the older approved ID for `nested/.lab/settings.conf`. Choose `5`, paste that ID, enter `nested/.lab/settings.conf`, and press Enter to use the menu's separate `menu-restored` folder. Review the snapshot, file, and destination. Type `yes` to confirm. Choose `6` to show status and `7` to exit.

Set `EVIDENCE` to the full path shown after `Demo evidence directory`, then inspect the export and source.

```bash
EVIDENCE='PASTE_THE_EXACT_PRINTED_EVIDENCE_PATH'
export XDG_CONFIG_HOME="$EVIDENCE/settings"
cat "$EVIDENCE/NEXT-STEPS.txt"
cat "$EVIDENCE/menu-restored/nested/.lab/settings.conf"
stat -c '%a %n' "$EVIDENCE/menu-restored/nested/.lab/settings.conf"
cat "$EVIDENCE/source/nested/.lab/settings.conf"
```

The exported copy contains `LAB_MODE=safe` and has mode `640`. The source contains `LAB_MODE=risk`.

To show that the installed app can use the same demo independently of the checkout, open a terminal in another directory and run it with the absolute fixture config printed in `NEXT-STEPS.txt`.

```bash
linux-backup --config "$EVIDENCE/config.json" menu
```

## Show the handled backup error

Repeat the failure from the terminal before the cron test if you want to show it live.

```bash
python3 file_audit_backup.py --config "$EVIDENCE/config.failure.local.json" backup
echo "Exit status $?"
python3 file_audit_backup.py --config demo/config.json snapshots
python3 file_audit_backup.py --config demo/config.json status
```

The exit status is `1`. The same two completed snapshots remain available. Status displays the failure and the most recent verified recovery point.

## Prove the backup was scheduled

Start the cron service in Kali and check that it is active. Keep the VM running at the scheduled time. Use the logged-in user for crontab changes.

```bash
sudo systemctl enable --now cron
systemctl is-active cron
date --iso-8601=seconds
python3 file_audit_backup.py --config "$EVIDENCE/config.json" snapshots
python3 file_audit_backup.py --config "$EVIDENCE/config.json" status
crontab -e
```

Paste the **every-minute** line printed in `NEXT-STEPS.txt`, ending with `# CIT244-TEST`. The interpreter, script, fixture config, and redirected log paths are absolute. This line stays tied to the current evidence directory even if a later demo updates the root demo config.

Wait across a minute boundary without running a manual backup. Then collect the following output.

```bash
date --iso-8601=seconds
crontab -l
tail -n 20 "$EVIDENCE/cron.log"
python3 file_audit_backup.py --config "$EVIDENCE/config.json" snapshots
python3 file_audit_backup.py --config "$EVIDENCE/config.json" status
journalctl -u cron --since '5 minutes ago' --no-pager
```

Look for `Verified backup published` in the cron log, a new matching snapshot ID and time in the observed window, and a successful latest attempt. Save those outputs with the installed test entry. If the journal is available, capture its matching scheduler event. The approved-version recommendation stays on the older snapshot because the job saved the edited source.

Open `crontab -e` again and remove only the project's line ending `# CIT244-TEST`. Check `crontab -l` afterward. Keep other jobs in place. The README includes the permanent daily example. [Scheduling instructions](../README.md#schedule-backups-and-verify-cron)

For a scheduler check of a Backup Profile, use the stable Thesis ID from the profile demo. Set `XDG_CONFIG_HOME` explicitly in the test line because the fixture uses a private catalog. Replace the example path, username, and `THESIS_ID` with your values. Quote paths with spaces and escape literal `%` as `\%`.

```cron
* * * * * XDG_CONFIG_HOME='/var/tmp/PROFILE_EVIDENCE/settings' '/home/student/.local/bin/linux-backup' --profile THESIS_ID backup >> '/var/tmp/PROFILE_EVIDENCE/profile-cron.log' 2>&1 # CIT244-PROFILE-TEST
```

Before adding it, record `linux-backup --profile THESIS_ID snapshots` and `linux-backup --profile default snapshots` in the demo terminal. Run `crontab -e` and add the test line. While waiting across a minute boundary, use the selector to switch to Default without starting a backup. Confirm the log reports Thesis and its new verified ID, and that Default received no new snapshot from the test. Remove only `# CIT244-PROFILE-TEST` with `crontab -e`. Kali must be running with cron active.

## Evidence checklist

- Capture `id`, the unit test summary, and `pipx list` or `command -v linux-backup` in Kali.
- Capture setup's saved-config message and the installed menu launched outside the checkout. If using the desktop entry, capture the app menu result and opened terminal.
- Save the script's printed evidence directory, `terminal-transcript.txt`, `reports/audit.txt`, and the two `repository/snapshots/*/manifest.json` files.
- Capture the audit row with the approved ID and the distinct latest verified ID. Record the menu restore review, confirmation, restored text, and `stat` mode. Capture the live file's edited value too.
- Capture `Insufficient free space`, exit `1`, the same snapshot IDs, and the failed attempt in `status`.
- Capture the `# CIT244-TEST` line, before and after snapshot lists, redirected cron log, UTC timestamp and new ID, then the installed crontab after removing only the test line.
- Capture the profile selector, switch and details, `overview.txt`, and `combined-report.txt` from the isolated profile demo.

Plain text terminal output is enough to record these checks. Screenshots are optional. Keep generated evidence outside the staged project files, and review paths and log contents before sharing them.
