# Backup Profile verification

December 01, 2026 · Asia/Manila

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

Previous project runs verified earlier versions. The user's earlier Kali demo and scheduler results are historical and do not establish that 1.1.0 ran on a Kali desktop or through cron.

## Verify on Kali

Use the [Kali transfer steps](../README.md#development-and-vmware-source-transfer) if you are updating a separate copy. From the updated checkout on Kali, run:

```bash
pipx install --force .
app="${PIPX_BIN_DIR:-$HOME/.local/bin}/linux-backup"
CIT244_TEST_INSTALLED="$app" python3 -m unittest discover -s tests -v
bash scripts/demo.sh
bash scripts/profile_demo.sh
"$app"
```

For the desktop check, run `python3 scripts/install_launcher.py "$app"` and open **Linux Backup** from Kali's applications menu. For the actual scheduler check, run `sudo systemctl enable --now cron` and follow the [per-profile cron procedure](DEMO.md#prove-the-backup-was-scheduled). Capture the fixed profile ID, before and after snapshot lists, and log. Confirm that changing the interactive selection does not affect the job target, then remove only the test entry.

To verify scheduling after relocation, follow the [temporary same-ID cron check](DEMO.md#scheduler-check-after-relocation). Compare the log's new snapshot ID with the snapshot manifest under the relocated path. The Kali desktop and live cron are separate from the observed WSL results.
