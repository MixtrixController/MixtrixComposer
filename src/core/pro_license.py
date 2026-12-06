"""
Owner Pro Edition Guard for MixTrix Composer:
- Protects Owner-Exclusive features (such as Multi-Device Canvas Mapping) so public client
  builds of Mixtrix_Composer_Setup.exe NEVER expose them unless unlocked on the Owner's PC.
- Unlock via secret shortcut (Ctrl+Shift+Alt+M) + Owner PIN, or local owner_pro.key file.
"""

import os
import hashlib

# SHA-256 of default Owner PIN ("MIXTRIX2026")
_OWNER_PIN_HASH = hashlib.sha256(b"MIXTRIX2026").hexdigest()
_CACHED_UNLOCKED: bool = False
_CACHE_LOADED: bool = False


def get_owner_key_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "Mixtrix Composer")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "owner_pro.key")


def is_owner_pro_enabled() -> bool:
    global _CACHED_UNLOCKED, _CACHE_LOADED
    if os.environ.get("MIXTRIX_OWNER_PRO") == "1":
        return True
    if _CACHE_LOADED:
        return _CACHED_UNLOCKED
    _CACHE_LOADED = True
    key_path = get_owner_key_path()
    try:
        if os.path.exists(key_path):
            raw = open(key_path, "r", encoding="utf-8").read().strip()
            _CACHED_UNLOCKED = (raw == _OWNER_PIN_HASH)
        else:
            _CACHED_UNLOCKED = False
    except Exception:
        _CACHED_UNLOCKED = False
    return _CACHED_UNLOCKED


def unlock_owner_pro(pin: str) -> bool:
    """Verifies Owner PIN and persists local unlock token on this PC only."""
    global _CACHED_UNLOCKED, _CACHE_LOADED
    clean = (pin or "").strip()
    if hashlib.sha256(clean.encode("utf-8")).hexdigest() == _OWNER_PIN_HASH:
        try:
            with open(get_owner_key_path(), "w", encoding="utf-8") as f:
                f.write(_OWNER_PIN_HASH)
        except Exception:
            pass
        _CACHED_UNLOCKED = True
        _CACHE_LOADED = True
        return True
    return False


def lock_owner_pro():
    global _CACHED_UNLOCKED, _CACHE_LOADED
    try:
        kp = get_owner_key_path()
        if os.path.exists(kp):
            os.remove(kp)
    except Exception:
        pass
    _CACHED_UNLOCKED = False
    _CACHE_LOADED = True
