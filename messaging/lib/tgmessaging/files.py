"""Opening the person's own files (the log, the asks, the rate limit's record) safely.

open_regular() opens with O_NOFOLLOW (a link is refused) and O_NONBLOCK (a FIFO or a device
put in the file's place doesn't block the open), refuses anything that isn't a regular file,
then clears O_NONBLOCK, so reads and writes behave as usual.
"""
from __future__ import annotations

import errno
import fcntl
import os
import stat


class NotAFile(OSError):
    """The path is there, but isn't a regular file."""


def open_regular(path, flags: int, mode: int = 0o600) -> int:
    """os.open(<path>, <flags>) of a regular file only (no link, FIFO, socket or device);
    the descriptor, blocking as usual. NotAFile (an OSError) otherwise."""
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, mode)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise NotAFile(errno.EINVAL, f"{path} isn't a regular file")
        fcntl.fcntl(fd, fcntl.F_SETFL, fcntl.fcntl(fd, fcntl.F_GETFL) & ~os.O_NONBLOCK)
    except BaseException:
        os.close(fd)
        raise
    return fd
