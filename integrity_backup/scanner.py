"""One streaming SHA-256 scanner for baselines, audits, and backup verification."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import stat

from .errors import AppError
from .paths import no_symlinks, relative_file

CHUNK_SIZE = 1024 * 1024


@dataclass
class ScanResult:
    files: dict
    skipped: list


def digest_stream(stream) -> str:
    """Hash an open binary stream in chunks so large files fit in memory."""
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(CHUNK_SIZE), b""):
        digest.update(chunk)
    return digest.hexdigest()


def signature(info):
    """Return identity and metadata useful for spotting changes during a read."""
    return (
        info.st_dev, info.st_ino, info.st_size,
        info.st_mtime_ns, info.st_ctime_ns, stat.S_IMODE(info.st_mode),
    )


def scan(root: Path) -> ScanResult:
    """Return only complete data; any unreadable/unstable file aborts the scan.

    Dotfiles are ordinary entries. Links, FIFOs, sockets, and devices are skipped.
    Directory metadata and ownership are intentionally outside the manifest.
    """
    root = Path(root)
    files, skipped = {}, []
    try:
        no_symlinks(root)
        if not root.is_dir():
            raise AppError(f"Cannot scan missing directory: {root}")

        def visit(directory):
            no_symlinks(directory)
            with os.scandir(directory) as entries:
                for entry in sorted(entries, key=lambda e: e.name):
                    path = Path(entry.path)
                    # Path.lstat supplies real file IDs on Windows as well; a
                    # cached DirEntry.stat there can report zero inode/device.
                    info = path.lstat()
                    if stat.S_ISDIR(info.st_mode):
                        visit(path)
                    elif stat.S_ISREG(info.st_mode):
                        name = relative_file(path.relative_to(root).as_posix())
                        no_symlinks(path)
                        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                                     | getattr(os, "O_NONBLOCK", 0))
                        with os.fdopen(fd, "rb") as stream:
                            before = os.fstat(stream.fileno())
                            # Check both the opened inode and the pathname. A file
                            # can be edited in place or replaced during the scan.
                            if not stat.S_ISREG(before.st_mode) or signature(info) != signature(before):
                                raise AppError(f"File changed while scanning; keep source quiet and retry: {path}")
                            digest = digest_stream(stream)
                            after = os.fstat(stream.fileno())
                        if signature(before) != signature(after) or signature(after) != signature(path.lstat()):
                            raise AppError(f"File changed while scanning; keep source quiet and retry: {path}")
                        files[name] = {
                            "sha256": digest,
                            "mode": stat.S_IMODE(before.st_mode) & 0o777,
                            "size": before.st_size,
                        }
                    else:
                        # Never recurse into a symlink, even if it points to a directory.
                        kind = "symbolic link" if stat.S_ISLNK(info.st_mode) else "special file"
                        skipped.append({"path": path.relative_to(root).as_posix(), "kind": kind})
        visit(root)
    except OSError as exc:
        raise AppError(f"Scan failed for {getattr(exc, 'filename', root)}: {exc}. Check read/search permissions and retry.") from exc
    return ScanResult(files, skipped)
