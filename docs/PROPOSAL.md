# Linux Final Project Proposal

## 1. Student Information

- Student names: Jim Lloyd Mondragon, Shiela Mae Nonescan, Allysseus Durban, and Keana Rose Andoque
- Course/Section: CIT 244 / BSIT-4A
- Date Submitted: December 04, 2026
- Contact: jimlloyd.mondragon@wvsu.edu.ph

## 2. Project Title

Linux File Integrity, Backup, and Recovery Utility

Application name: Linux Backup. Installed command: `linux-backup`.

## 3. Problem Statement & Objective

Shared Linux lab workspaces can change through accidental edits, deletions, or altered file permissions. A student needs a way to identify which saved copy still matches the version they approved. This project records a trusted baseline, identifies changes, and finds a completed backup containing the approved bytes and access permissions. Its objective is to provide verified recovery through a terminal menu and scriptable commands while automating incremental backups with user cron.

## 4. Proposed Solution & Functionality

The application organizes existing working directories as independent Backup Profiles. Each profile has a separate local repository with approval and verified snapshots. A Python scanner streams SHA-256 and records access modes and sizes. The audit reports changed files and finds the newest snapshot matching the approved contents and permissions. rsync copies into staging and reuses unchanged files through hard links. Python verifies the copy before publishing. The menu and commands share the same operations and support metadata-only status and explicitly selected audits across profiles.

Essential features:

1. Create a trusted, explicitly replaceable baseline associated with the source directory.
2. Audit added, deleted, content-modified, and permission-changed files and identify the newest snapshot matching approval.
3. Create verified full/incremental snapshots with rsync and schedule them through a user crontab.
4. Restore one selected regular file into an independent, checked export without overwriting source, snapshots, or an existing output.
5. Display free space, last verified recovery point, overdue status, and latest attempt for one or all Backup Profiles without hashing source files.
6. Manage a registered profile by changing its display label or relocating one of its storage directories on the same filesystem. Keep the stable ID and source. Review storage changes and use a durable journal to recover interrupted moves.

## 5. Technologies & Resources

The utility uses Python 3.10+ and a Bash demo launcher. Standard-library modules include `argparse`, `hashlib`, `pathlib`, `json`, `subprocess`, `tempfile`, `fcntl`, `ctypes`, and `unittest`. Linux tools include rsync and user cron. Storage relocation uses Linux no-overwrite directory renames and requires current app versions that share the same application state. Students can run the application directly with `python3`, install the `linux-backup` command with pipx, or start the same menu from a per-user desktop launcher.

Kali Linux in VMware is the target. Students run the app, tests, demo, and user cron jobs as their logged-in account. Package installation and enabling cron can require `sudo`. A Linux filesystem that supports hard links is needed for storage reuse. A same-disk repository demonstrates recovery from file mistakes. A separate storage device is needed for recovery from source disk failure. The operator manages retention.

## 6. Project Deliverables (Self-Check)

- [x] Design Document (20%): [DESIGN.md](DESIGN.md), with problem, requirements, architecture, interactions, and errors.
- [x] Implemented Code/Scripts (40%): shared Python modules, command line, numbered menu, checked Linux demo, and focused comments.
- [x] Professional Documentation (30%): standalone [README.md](../README.md) covering installation, setup, operation, scheduling, updates, and removal.
- [x] Demonstration materials (10%): legacy and Backup Profile demos, a deliberate backup failure, a partial audit with a safe report, and [presentation and evidence steps](DEMO.md). Capture the installed version and scheduled backup on Kali for submission.

The project is MIT-licensed and hosted at [jinnnlm/Linux-Backup](https://github.com/jinnnlm/Linux-Backup). The supplied `CIT 244 Final Project -Requirement.docx` defines the four deliverables and their weights. [MIT License](../LICENSE) · [GitHub Issues](https://github.com/jinnnlm/Linux-Backup/issues)
