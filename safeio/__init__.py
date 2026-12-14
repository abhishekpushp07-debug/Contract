"""Shared command safety: link-free paths, bounded reads and no-replace publication of result sets."""
import errno
import json
import os
from pathlib import Path
import re
import secrets
import stat

__all__ = ["DEFAULT_LIMIT", "DestinationOccupied", "SafeIOError", "Plan", "Reservation", "describe",
           "fresh_directory", "json_bytes", "publish_file", "publish_json", "publish_reports", "read_input",
           "read_json"]

DEFAULT_LIMIT = 4 * 1024 * 1024
STAGE_PREFIX = ".safeio-"
# Test seam: called with the plan after every file is staged and before the first publication.
BEFORE_PUBLISH = None

_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\-]{0,127}")
# A local path: a separator-led run with at least two components, not part of a word such as "and/or".
_ABSOLUTE = re.compile(r"(?<![\w.~-])(?:[A-Za-z]:)?[\\/](?:[^\s\\/'\"]+[\\/])+[^\s\\/'\"]*")


class SafeIOError(OSError, ValueError):
    """A rejected read or publication. The message is a stable code and never a local path."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code

    def __str__(self):
        return self.code


class DestinationOccupied(SafeIOError, FileExistsError):
    """A planned destination already exists (and, unless accepted as identical, is left untouched)."""


def describe(error):
    """Return error text that is safe to print: stable codes, errno names, no local paths."""
    if isinstance(error, SafeIOError):
        return error.code
    if isinstance(error, OSError):
        return "io-error:" + errno.errorcode.get(error.errno or 0, "unknown")
    return _ABSOLUTE.sub("<path>", str(error))


def _os_code(error):
    if isinstance(error, SafeIOError):
        return error
    if isinstance(error, OSError):
        if error.errno in (errno.ELOOP, errno.ENOTDIR, errno.EMLINK):
            return SafeIOError("linked-path")
        if error.errno == errno.EEXIST:
            return DestinationOccupied("destination-occupied")
        if error.errno == errno.ENOENT:
            return SafeIOError("missing-path")
        return SafeIOError("io-error:" + errno.errorcode.get(error.errno or 0, "unknown"))
    return error


def _parts(path):
    path = Path(path)
    return path.anchor or ".", [p for p in path.parts[bool(path.anchor):] if p != "."]


def _walk(path, create=False, created=None, opened=None):
    """Open a directory by descriptor, refusing a link in any component; optionally create missing ones."""
    anchor, parts = _parts(path)
    fd = os.open(anchor, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts:
            if create and part != "..":
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                else:
                    if created is not None:
                        parent = os.dup(fd)
                        if opened is not None:
                            opened.append(parent)
                        created.append((parent, part))
            child = os.open(part, _DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def read_input(path, limit=DEFAULT_LIMIT):
    """Read one regular file whose path holds no link, counting bytes (not characters) against limit."""
    path = Path(path)
    try:
        base = _walk(path.parent)
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=base)
        finally:
            os.close(base)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise SafeIOError("input-not-regular")
            if info.st_size > limit:
                raise SafeIOError("input-too-large")
            chunks, size = [], 0
            while size <= limit:
                chunk = os.read(fd, min(1 << 20, limit + 1 - size))
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
        finally:
            os.close(fd)
    except (OSError, SafeIOError) as error:
        raise _os_code(error) from None
    if size > limit:
        raise SafeIOError("input-too-large")
    return b"".join(chunks)


def read_json(path, limit=DEFAULT_LIMIT, **options):
    """Bounded, link-free read of a UTF-8 JSON document."""
    return json.loads(read_input(path, limit).decode("utf-8"), **options)


def json_bytes(value):
    """The receipt encoding shared by every command: sorted keys, two-space indent, UTF-8, final newline."""
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _name(part):
    if not isinstance(part, str) or not _NAME.fullmatch(part) or part in (".", ".."):
        raise SafeIOError("invalid-name")
    return part


class Plan:
    """An explicit result set under one approved root, published all-or-nothing without replacing anything."""

    def __init__(self, root, identical="reject", unit="file"):
        if identical not in ("reject", "accept") or unit not in ("file", "directory"):
            raise SafeIOError("invalid-mode")
        self.root = Path(root)
        self.identical = identical
        self.unit = unit
        self.entries = []
        self.published = []
        self.written = []

    def add(self, relative, data):
        parts = tuple(_name(p) for p in Path(relative).parts)
        if not parts or not isinstance(data, (bytes, bytearray)):
            raise SafeIOError("invalid-name")
        if any(parts == existing for existing, _data in self.entries):
            raise SafeIOError("duplicate-destination")
        self.entries.append((parts, bytes(data)))
        return self

    def add_json(self, relative, value):
        return self.add(relative, json_bytes(value))

    def ids(self):
        return ["/".join(parts) for parts, _data in self.entries]

    @staticmethod
    def _same(folder, name, data):
        """True when name is a regular file (never a link) holding exactly these bytes."""
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        except OSError:
            return False
        try:
            info = os.fstat(fd)
            return (stat.S_ISREG(info.st_mode) and info.st_size == len(data)
                    and os.pread(fd, len(data) + 1, 0) == data)
        finally:
            os.close(fd)

    def _present(self):
        """Advisory pre-check before anything is created: refuse any occupied destination.

        With identical="accept", a regular file already holding exactly the planned bytes counts as
        published (an idempotent replay); it is never rewritten.
        """
        present = set()
        try:
            root = _walk(self.root)
        except FileNotFoundError:
            return present
        try:
            if self.unit == "directory":
                self._whole_directories(root)
            for index, (parts, data) in enumerate(self.entries):
                fd, opened = root, []
                try:
                    for part in parts[:-1]:
                        fd = os.open(part, _DIRECTORY, dir_fd=fd)
                        opened.append(fd)
                    os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                else:
                    if self.identical == "accept" and self._same(fd, parts[-1], data):
                        present.add(index)
                    else:
                        raise DestinationOccupied("destination-occupied")
                finally:
                    for item in opened:
                        os.close(item)
        finally:
            os.close(root)
        return present

    def _whole_directories(self, root):
        """With unit="directory", an existing non-empty folder must hold exactly its planned files."""
        groups = {}
        for parts, _data in self.entries:
            groups.setdefault(parts[:-1], set()).add(parts[-1])
        for folder, names in groups.items():
            fd, opened = root, []
            try:
                for part in folder:
                    fd = os.open(part, _DIRECTORY, dir_fd=fd)
                    opened.append(fd)
                listing = set(os.listdir(fd))
            except FileNotFoundError:
                continue
            finally:
                for item in opened:
                    os.close(item)
            if listing and listing != names:
                raise DestinationOccupied("destination-occupied")

    def publish(self):
        """Stage every file, then link each into place with no replacement; undo only this run's files."""
        if not self.entries:
            raise SafeIOError("empty-plan")
        opened, created, staged, published = [], [], [], []
        try:
            present = self._present()
            todo = [index for index in range(len(self.entries)) if index not in present]
            if todo:
                root = _walk(self.root, create=True)
                opened.append(root)
            for index in todo:
                parts, data = self.entries[index]
                folder = root
                for part in parts[:-1]:
                    try:
                        os.mkdir(part, 0o700, dir_fd=folder)
                    except FileExistsError:
                        pass
                    else:
                        parent = os.dup(folder)
                        opened.append(parent)
                        created.append((parent, part))
                    folder = os.open(part, _DIRECTORY, dir_fd=folder)
                    opened.append(folder)
                temp = STAGE_PREFIX + secrets.token_hex(12)
                fd = os.open(temp, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
                try:
                    info = os.fstat(fd)
                    staged.append((index, folder, temp, (info.st_dev, info.st_ino)))
                    view = memoryview(data)
                    while view:
                        view = view[os.write(fd, view):]
                    os.fsync(fd)
                    if os.pread(fd, len(data) + 1, 0) != data:
                        raise SafeIOError("staging-mismatch")
                finally:
                    os.close(fd)
            if todo and BEFORE_PUBLISH is not None:
                BEFORE_PUBLISH(self)
            for index, folder, temp, identity in staged:
                parts, data = self.entries[index]
                try:
                    os.link(temp, parts[-1], src_dir_fd=folder, dst_dir_fd=folder, follow_symlinks=False)
                except FileExistsError:
                    if self.identical == "accept" and self._same(folder, parts[-1], data):
                        continue
                    raise DestinationOccupied("destination-occupied") from None
                published.append((index, folder, parts[-1], identity))
                if self._identity(folder, parts[-1]) != identity:
                    raise SafeIOError("staging-mismatch")
            for _index, folder, temp, identity in staged:
                self._remove(folder, temp, identity)
            for folder in {folder for _index, folder, _temp, _identity in staged}:
                os.fsync(folder)
            self.written = ["/".join(self.entries[index][0]) for index, _folder, _name, _identity in published]
            self.published = self.ids()
            return self.published
        except BaseException as error:
            for _index, folder, name, identity in reversed(published):
                self._remove(folder, name, identity)
            for _index, folder, temp, identity in staged:
                self._remove(folder, temp, identity)
            for parent, name in reversed(created):
                try:
                    os.rmdir(name, dir_fd=parent)
                except OSError:
                    pass
            if isinstance(error, (OSError, SafeIOError)):
                raise _os_code(error) from None
            raise
        finally:
            for fd in opened:
                os.close(fd)

    @staticmethod
    def _identity(folder, name):
        try:
            info = os.stat(name, dir_fd=folder, follow_symlinks=False)
        except FileNotFoundError:
            return None
        return (info.st_dev, info.st_ino)

    @classmethod
    def _remove(cls, folder, name, identity):
        """Unlink a name only while it still refers to the file this run staged."""
        if cls._identity(folder, name) == identity:
            try:
                os.unlink(name, dir_fd=folder)
            except FileNotFoundError:
                pass


def fresh_directory(path):
    """Create one new, empty directory under a link-free parent; an existing name is rejected."""
    path = Path(path)
    if path.name in ("", ".", ".."):
        raise SafeIOError("invalid-name")
    try:
        parent = _walk(path.parent, create=True)
        try:
            os.mkdir(path.name, 0o700, dir_fd=parent)
        finally:
            os.close(parent)
    except (OSError, SafeIOError) as error:
        raise _os_code(error) from None
    return path


class Reservation:
    """An exclusively created, empty destination that only its creator may fill or release."""

    def __init__(self, path):
        path = Path(path)
        self.name = _name(path.name)
        try:
            self.folder = _walk(path.parent, create=True)
            try:
                fd = os.open(self.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600,
                             dir_fd=self.folder)
            except BaseException:
                os.close(self.folder)
                raise
        except (OSError, SafeIOError) as error:
            raise _os_code(error) from None
        info = os.fstat(fd)
        os.close(fd)
        self.identity = (info.st_dev, info.st_ino)

    def commit(self, data):
        """Atomically fill the reservation, provided the name still refers to it."""
        temp = STAGE_PREFIX + secrets.token_hex(12)
        try:
            fd = os.open(temp, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=self.folder)
            try:
                view = memoryview(data)
                while view:
                    view = view[os.write(fd, view):]
                os.fsync(fd)
                staged = os.fstat(fd)
            finally:
                os.close(fd)
            if Plan._identity(self.folder, self.name) != self.identity:
                Plan._remove(self.folder, temp, (staged.st_dev, staged.st_ino))
                raise DestinationOccupied("destination-occupied")
            os.replace(temp, self.name, src_dir_fd=self.folder, dst_dir_fd=self.folder)
            os.fsync(self.folder)
        except (OSError, SafeIOError) as error:
            raise _os_code(error) from None
        os.close(self.folder)
        self.folder = None

    def release(self):
        """Remove the reservation if it is still the empty file this run created."""
        if self.folder is None:
            return
        try:
            Plan._remove(self.folder, self.name, self.identity)
        finally:
            os.close(self.folder)
            self.folder = None


def publish_file(path, data, identical="reject"):
    """Publish one new file; its directory path must be link-free and the name must be free."""
    path = Path(path)
    return Plan(path.parent, identical).add(path.name, data).publish()


def publish_json(path, value, identical="reject"):
    return publish_file(path, json_bytes(value), identical)


def publish_reports(root, name, reports, identical="reject"):
    """Publish one JSON receipt per case report, as a single all-or-nothing set under root."""
    plan = Plan(root, identical)
    for report in reports:
        plan.add_json(Path(report["case"]) / name, report)
    return plan.publish()
