"""Wait out network outages instead of failing every article.

Batch 41 (2026-11-14): the Mac Studio lost its internet connection at 10:16
for over two hours. Fetch recorded every article it tried as an error, the
model workers failed every call ("claude CLI failed (exit 1)"), and the batch
ended with 129 failed articles and most of the quota unused.

Now, when a fetch or a model call fails, the caller asks ``wait_until_online``
first. If ml.wikipedia.org and api.anthropic.com are both reachable, the
failure was real and is recorded as before. If either is unreachable, the
caller waits here — probing once a minute, for up to six hours — and then
retries the same article. If it never comes back, the article fails as before. Waiting uses no model tokens.
"""

import socket
import threading
import time

HOSTS = ("ml.wikipedia.org", "api.anthropic.com")
CHECK_EVERY = 60            # seconds between probes while offline
MAX_WAIT = 6 * 3600         # give up (and let the article fail) after this

_lock = threading.Lock()


def online(timeout: float = 10) -> bool:
    """True if a TCP connection to port 443 of every host succeeds."""
    for host in HOSTS:
        try:
            with socket.create_connection((host, 443), timeout=timeout):
                pass
        except OSError:
            return False
    return True


def wait_until_online(log=print, max_wait: float | None = None) -> bool:
    """Block while the network is down. True if it waited and the network
    is back; False if it was online all along or never came back.

    Many worker threads may call this at once; one of them probes and logs,
    the others queue on the lock and return as soon as it is released.
    """
    if online():
        return False
    with _lock:
        if online():                 # another thread already waited it out
            return True
        max_wait = MAX_WAIT if max_wait is None else max_wait
        start = time.time()
        log(f"network down ({' / '.join(HOSTS)} unreachable) — "
            f"pausing, checking every {CHECK_EVERY}s")
        while not online():
            if time.time() - start > max_wait:
                log(f"network still down after {max_wait / 3600:.1f} h — "
                    "giving up on this article")
                return False
            time.sleep(CHECK_EVERY)
        log(f"network back after {(time.time() - start) / 60:.0f} min — resuming")
    return True
