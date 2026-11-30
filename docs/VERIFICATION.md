# Review verification

November 30, 2026 · Asia/Manila

## Checks run for this review

| Check | Result |
| --- | --- |
| `python3 -m unittest discover -s tests -v` in Ubuntu WSL with `CIT244_TEST_INSTALLED` set | **40 passed, zero skips.** Ran as UID 1000 with Python 3.12.3 and real rsync 3.2.7. This includes the installed entry point, error and interruption handling, and rejection of a legacy attempt log that is not a regular file. |
| Fresh isolated `pipx install` | pipx 1.8.0 built and installed Linux Backup 1.0.0 from the reviewed checkout in a fresh temporary home and bin directory. |
| Installed walkthrough outside the checkout | Used an isolated home, the README's three `~/.../BackupPractice` paths, the default config location, and the exact `example.txt` contents. Verified two snapshots, the audit's older approved ID, recovered text and mode `640`, and the no-argument and explicit-config menus. |
| `bash scripts/demo.sh` in WSL | Passed the full demo, including the expected overwrite and low-space errors. Evidence is at `/var/tmp/cit244-demo-py7iciba` in that WSL distribution. |
| Demo with a symlinked temporary parent | Ran the demo in a disposable checkout with its fixture created through a symlink. The generated config used the canonical path, and the app still rejected a user-supplied path through that symlink. |
| Windows and syntax | `python -m unittest discover -s tests -q` passed eight portable tests and skipped 32 Linux-only tests. Python `compileall` and `bash -n scripts/demo.sh` passed. |
| Documentation and Git | Checked local links and anchors, the seven menu labels, and course, author, contact, license, and package metadata. `git diff --check` passed. A public read-only Git request confirmed remote `HEAD` points to `main` at `d837ba3`. |

The Linux suite also verifies writer locking, real hard links, unavailable rsync, invalid config, unreadable source files, unsafe restore paths, occupied outputs, and interrupted backup and config writes. It injects a disk-full copy failure rather than filling the filesystem. The [design traceability table](DESIGN.md#requirement-traceability) links each requirement to its implementation and verification.

## Historical evidence

The user previously reported 30 passing tests, a completed demo, a cron-triggered backup, and an approved-file menu restore in Kali. Those results apply to the prior revision.

## Remaining Kali and GitHub checks

VMware reported zero running guests during this review. WSL verified launcher generation and command behavior. To check the actual desktop entry, run the following from the reviewed Kali checkout, then select **Linux Backup** in the applications menu.

```bash
pipx install --force .
python3 scripts/install_launcher.py
```

For the scheduler check, enable cron and generate a new demo on Kali. Paste its printed `# CIT244-TEST` line with `crontab -e`, then collect the log and snapshot list after the next minute boundary. Remove the test line after gathering the evidence. [Cron evidence steps](DEMO.md#prove-the-backup-was-scheduled)

```bash
sudo systemctl enable --now cron
bash scripts/demo.sh
crontab -e
```

The fresh pipx check used the reviewed local source. Once you commit and push it to `origin/main`, verify that revision from a fresh GitHub clone. Use an isolated pipx directory to keep the regular installation separate.

```bash
review_dir=$(mktemp -d)
git clone https://github.com/jinnnlm/Linux-Backup.git "$review_dir/Linux-Backup"
cd "$review_dir/Linux-Backup"
PIPX_HOME="$review_dir/pipx" PIPX_BIN_DIR="$review_dir/bin" pipx install .
"$review_dir/bin/linux-backup" --help
```
