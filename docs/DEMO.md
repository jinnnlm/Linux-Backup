# Kali Linux demonstration

Jim Lloyd Mondragon, Shiela Mae Nonescan, Allysseus Durban, and Keana Rose Andoque  
CIT 244 / BSIT-4A · December 04, 2026 · jimlloyd.mondragon@wvsu.edu.ph

## Presentation outline

1. Explain how an edit, deletion, or permission change can make the live file differ from the version someone approved. Show that the installed command, checkout entry point, and desktop launcher reach the same numbered menu and operations.
2. Show the baseline, first full snapshot, and second snapshot. Explain checksum verification, staging, and hard links.
3. Use the menu to audit and restore an approved file from the older snapshot. Check the exported bytes and access mode.
4. Show the handled low-space error and the prior verified backup still visible in status.
5. Present the actual cron-launched snapshot and the evidence from the redirected output.

## Show setup and the installed launch

In the final Kali checkout, install the application with pipx and verify the command. If an earlier `linux-backup` is installed, follow the README update steps after testing this checkout. [Installation and updates](../README.md)

```bash
project_dir=$PWD
pipx ensurepath
pipx install .
app="${PIPX_BIN_DIR:-$HOME/.local/bin}/linux-backup"
"$app" --help
python3 scripts/install_launcher.py "$app"
```

Create the practice directories and `example.txt` from the README, then run `"$app" setup`. Enter each directory path separately, pressing Enter after every answer. Accept the thresholds with Enter. If you are keeping your current config, pass `--config` with a fresh config path. [Full setup example](../README.md#one-time-setup)

Use `cd "$HOME"` and run `"$app"` to show the numbered menu from outside the checkout. Select **Linux Backup** in Kali's applications menu to verify the desktop entry opens a terminal with the default configuration. Run the script below to create the repeatable two-snapshot scenario for the rest of the presentation.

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

Type an invalid choice such as `9`, then `2`. Show that input recovers and the audit recommends the older approved ID for `nested/.lab/settings.conf`. Choose `5`, paste that ID, enter `nested/.lab/settings.conf`, and press Enter to use the menu's separate `menu-restored` folder. Review the snapshot, file, and destination. Type `yes` to confirm. Choose `6` to show status and `7` to exit.

Set `EVIDENCE` to the full path shown after `Demo evidence directory`, then inspect the export and source.

```bash
EVIDENCE='PASTE_THE_EXACT_PRINTED_EVIDENCE_PATH'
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

For a scheduler check of the final installed executable, follow the README's absolute-path `linux-backup` cron example with a normal setup config and a fresh test log. The script-generated line exercises the checkout's Python entry point. Both reach the same backup function.

## Evidence checklist

- Capture `id`, the unit test summary, and `pipx list` or `command -v linux-backup` in Kali.
- Capture setup's saved-config message and the installed menu launched outside the checkout. If using the desktop entry, capture the app menu result and opened terminal.
- Save the script's printed evidence directory, `terminal-transcript.txt`, `reports/audit.txt`, and the two `repository/snapshots/*/manifest.json` files.
- Capture the audit row with the approved ID and the distinct latest verified ID. Record the menu restore review, confirmation, restored text, and `stat` mode. Capture the live file's edited value too.
- Capture `Insufficient free space`, exit `1`, the same snapshot IDs, and the failed attempt in `status`.
- Capture the `# CIT244-TEST` line, before and after snapshot lists, redirected cron log, UTC timestamp and new ID, then the installed crontab after removing only the test line.

Plain text terminal output is enough to record these checks. Screenshots are optional. Keep generated evidence outside the staged project files, and review paths and log contents before sharing them.
