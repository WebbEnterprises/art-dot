# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""ART only. Inherited Duet V9 family and trial locations."""
FORKS = dict(
    art=dict(name="Dot ART v2", line="Duet's ART method on your uploaded model", how="https://thecrow.ai/methods/duet/latest/", family_at=(18 / 24, 20 / 24, 21 / 24), trial_at=(6 / 24, 10 / 24, 14 / 24, 17 / 24, 20 / 24, 22 / 24), defaults={}),
)
import threading, hashlib, os
_seen, _lock = {}, threading.Lock()


def sha(path):
    """A file's fingerprint, remembered until the file changes."""
    st = os.stat(path); key = (os.path.realpath(path), st.st_size, st.st_mtime_ns)
    with _lock:
        if key not in _seen:
            with open(path, "rb") as f: _seen[key] = hashlib.file_digest(f, "sha256").hexdigest()
        return _seen[key]
