#!/usr/bin/env bash
set -euo pipefail

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
if [[ $(uname -s) != Linux || $EUID == 0 ]] || ! command -v rsync >/dev/null; then
    printf '%s\n' 'Run the Backup Profile demo as a regular Linux user with rsync installed.' >&2
    exit 1
fi
evidence=$(mktemp -d /var/tmp/cit244-profiles-XXXXXX)
evidence=$(cd -- "$evidence" && pwd -P)
export XDG_CONFIG_HOME="$evidence/settings"
printf 'Backup Profile evidence: %s\n' "$evidence"
mkdir -p "$evidence/work" "$evidence/thesis" "$evidence/travel"
printf 'Approved work\n' > "$evidence/work/notes.txt"
printf 'Approved thesis\n' > "$evidence/thesis/notes.txt"
printf 'Travel notes\n' > "$evidence/travel/notes.txt"

run() { python3 "$project/file_audit_backup.py" "$@"; }
expect_failure() {
    local output=$1 code
    shift
    if run "$@" > "$output" 2>&1; then
        printf 'Expected an error from %s\n' "$*" >&2
        return 1
    else
        code=$?
        cat -- "$output"
        [[ $code == 1 ]]
    fi
}

# Record approval and a snapshot using the legacy entry points before migration.
printf '%s\n' "$evidence/work" "$evidence/work-backups" "$evidence/work-recovered" 0 26 | run setup
run baseline
run backup
printf 'q\n' | run menu | tee "$evidence/migration.txt"
grep -Fq 'Default [default]' "$evidence/migration.txt"

printf '%s\n' 'Thesis Draft' "$evidence/thesis" c "$evidence/thesis-backups" "$evidence/thesis-recovered" 0 26 yes | run profiles add
printf '%s\n' 'Travel Photos' "$evidence/travel" c "$evidence/travel-backups" "$evidence/travel-recovered" 0 26 yes | run profiles add
run profiles | tee "$evidence/profiles.txt"
thesis=$(awk -F '[][]' '/^Thesis Draft /{print $2}' "$evidence/profiles.txt")
travel=$(awk -F '[][]' '/^Travel Photos /{print $2}' "$evidence/profiles.txt")
[[ -n $thesis && -n $travel ]]

# Select Thesis, check its details and back it up, then switch to Default.
printf 'abc\n2\n8\n1\n3\n9\n1\n6\n7\n' | run menu | tee "$evidence/menu.txt"
grep -Fq "linux-backup --profile $thesis backup" "$evidence/menu.txt"
grep -Fq 'Backup Profile: Default [default]' "$evidence/menu.txt"
thesis_old=$(run --profile "$thesis" snapshots | awk '/ verified$/{print $1;exit}')
work_old=$(run --profile default snapshots | awk '/ verified$/{print $1;exit}')

printf 'Edited thesis\n' > "$evidence/thesis/notes.txt"
printf 'Edited work\n' > "$evidence/work/notes.txt"
run --profile "$thesis" backup
run --profile "$thesis" audit | tee "$evidence/thesis-audit.txt"
grep -Fq "Approved-version snapshot: $thesis_old" "$evidence/thesis-audit.txt"
run --profile default audit | tee "$evidence/work-audit.txt"
grep -Fq "Approved-version snapshot: $work_old" "$evidence/work-audit.txt"
run --profile "$thesis" restore "$thesis_old" notes.txt --output-dir "$evidence/thesis-recovered"
run --profile default restore "$work_old" notes.txt --output-dir "$evidence/work-recovered"
[[ $(cat -- "$evidence/thesis-recovered/notes.txt") == 'Approved thesis' ]]
[[ $(cat -- "$evidence/work-recovered/notes.txt") == 'Approved work' ]]

# Raise the threshold through a disposable explicit config using the same repository.
python3 - "$evidence" "$thesis" <<'PY'
import json
from pathlib import Path
import shutil
import sys

root, identity = Path(sys.argv[1]), sys.argv[2]
config = json.loads((root / f"settings/linux-backup/profiles/{identity}.json").read_text())
config["minimum_free_mib"] = shutil.disk_usage(config["repository_dir"]).total / 1048576 + 1
(root / "controlled-failure.json").write_text(json.dumps(config))
PY
expect_failure "$evidence/failed-backup.txt" --config "$evidence/controlled-failure.json" backup
grep -Fq 'Insufficient free space' "$evidence/failed-backup.txt"

# Disconnect only the demo's Travel folder and audit it alongside a healthy profile.
mv -- "$evidence/travel" "$evidence/travel-offline"
expect_failure "$evidence/overview.txt" profiles status
grep -Fq 'Latest attempt: failed' "$evidence/overview.txt"
grep -Fq 'Source availability: Unavailable' "$evidence/overview.txt"
expect_failure "$evidence/selected-audit.txt" profiles audit --ids "$travel" "$thesis" --report "$evidence/combined-report.txt"
grep -Fq "Travel Photos [$travel]: ERROR — not evaluated" "$evidence/combined-report.txt"
grep -Fq "Thesis Draft [$thesis]: OK — 1 unique changed paths" "$evidence/combined-report.txt"
grep -Fq "Approved-version snapshot: $thesis_old" "$evidence/combined-report.txt"

printf '\nAll Backup Profile demo assertions passed. Evidence: %s\n' "$evidence"
printf 'Reopen the selector: XDG_CONFIG_HOME=%q python3 %q menu\n' "$XDG_CONFIG_HOME" "$project/file_audit_backup.py"
printf 'Thesis stable ID: %s\nTravel stable ID: %s\nCombined report: %s\n' "$thesis" "$travel" "$evidence/combined-report.txt"
