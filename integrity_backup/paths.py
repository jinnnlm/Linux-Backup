"""Small path guards shared by configuration, manifests, and exports."""
import os
from pathlib import Path, PurePosixPath
import re
import stat

from .errors import AppError


def user_path(value: str | Path) -> Path:
    """Expand a user's home path and turn invalid input into a CLI error."""
    if not os.fspath(value) or "\x00" in os.fspath(value):
        raise AppError("Enter a nonempty path without NUL characters.")
    try:
        return Path(value).expanduser()
    except RuntimeError as exc:
        raise AppError(f"Cannot expand the home directory in {value!r}.") from exc


def inside(path: Path, parent: Path) -> bool:
    """Check lexical containment of paths after the caller validates them."""
    return path == parent or parent in path.parents


def disjoint(first: Path, second: Path) -> bool:
    return not inside(first, second) and not inside(second, first)


def relative_file(value: str) -> str:
    """Accept only an unambiguous relative POSIX path for a manifest file."""
    if not isinstance(value, str) or not value or "\x00" in value or "\\" in value:
        raise AppError("Use a nonempty relative file path with forward slashes.")
    path = PurePosixPath(value)
    if path.is_absolute() or any(p in ("", ".", "..") for p in value.split("/")):
        raise AppError("Unsafe file path: absolute paths and traversal are forbidden.")
    if re.match(r"^[A-Za-z]:", value):
        raise AppError("Unsafe file path: drive paths are forbidden.")
    return path.as_posix()


def snapshot_id(value: str) -> str:
    """Allow a single safe directory name as a snapshot identifier."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value):
        raise AppError("Invalid snapshot ID. Use an ID printed by snapshots.")
    return value


def no_symlinks(path: Path) -> None:
    """Reject existing symlink components, including dangling links."""
    for part in [*reversed(path.parents), path]:
        try:
            if stat.S_ISLNK(part.lstat().st_mode):
                raise AppError(f"Symlink paths are not allowed here: {part}")
        except FileNotFoundError:
            continue


def plain_file(path: Path) -> None:
    no_symlinks(path)
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise AppError(f"Expected a regular file: {path}")
    except FileNotFoundError as exc:
        raise AppError(f"File is missing: {path}") from exc


def open_directory(root: Path, parts=(), *, create=False) -> int:
    """Walk Linux directories by descriptor so a symlink swap cannot escape.

    Used for restore, where destination safety must hold through publication.
    Descriptor-relative operations never follow an intermediate symlink.
    """
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd
    except BaseException:
        os.close(fd)
        raise
