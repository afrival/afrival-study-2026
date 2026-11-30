"""Clean-room module loader for AfriVal's frozen evaluation protocol.

`code/work_protocol.py` is preserved byte-for-byte against its pre-run SHA-256
hash in `data/FREEZE_MANIFEST_V1.json`. This loader binds its local stdlib
dependencies (`code/channels.py` and `code/langid.py` + `code/data/langid_profiles_v1.json`)
without modifying the frozen protocol file.
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
from typing import Any

CODE_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = CODE_DIR.parent

_BOOTSTRAPPED = False


def _load_file_module(mod_name: str, file_path: pathlib.Path) -> types.ModuleType:
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load module {mod_name} from {file_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def bootstrap() -> None:
    """Register clean-room stdlib shims so frozen `code/work_protocol.py` imports unmodified."""
    global _BOOTSTRAPPED
    if _BOOTSTRAPPED:
        return

    # 1. `afrival.channels` -> `code/channels.py`
    afrival_pkg = sys.modules.get("afrival")
    if afrival_pkg is None:
        afrival_pkg = types.ModuleType("afrival")
        afrival_pkg.__path__ = [str(CODE_DIR)]
        sys.modules["afrival"] = afrival_pkg
    channels_mod = _load_file_module("afrival.channels", CODE_DIR / "channels.py")
    setattr(afrival_pkg, "channels", channels_mod)

    # 2. `v1.langid` -> `code/langid.py` (with `code/data/langid_profiles_v1.json`)
    v1_pkg = sys.modules.get("v1")
    if v1_pkg is None:
        v1_pkg = types.ModuleType("v1")
        v1_pkg.__path__ = [str(CODE_DIR)]
        sys.modules["v1"] = v1_pkg
    langid_mod = _load_file_module("v1.langid", CODE_DIR / "langid.py")
    setattr(v1_pkg, "langid", langid_mod)

    # 3. `v1.stats` -> `code/stats.py`
    stats_mod = _load_file_module("v1.stats", CODE_DIR / "stats.py")
    setattr(v1_pkg, "stats", stats_mod)

    # 4. Minimal `v1.orclient` stub (imported at module level by frozen `work_protocol.py`
    #    for legacy API compatibility; never invoked by WorkEnvironment or grade_work_episode).
    if "v1.orclient" not in sys.modules:
        orclient_stub = types.ModuleType("v1.orclient")
        sys.modules["v1.orclient"] = orclient_stub
        setattr(v1_pkg, "orclient", orclient_stub)

    _BOOTSTRAPPED = True


def load_work_protocol() -> Any:
    """Return the unmodified SHA-256-frozen `code/work_protocol.py` module."""
    bootstrap()
    return _load_file_module("afrival_work_protocol", CODE_DIR / "work_protocol.py")


def load_channels() -> Any:
    """Return the deterministic GSM-7 / UCS-2 / USSD channel engine."""
    bootstrap()
    return sys.modules["afrival.channels"]


def load_langid() -> Any:
    """Return the deterministic stdlib in-language checker."""
    bootstrap()
    return sys.modules["v1.langid"]


def load_desks() -> dict[str, dict[str, Any]]:
    """Return the six shared sector desk tool schemas."""
    mod = _load_file_module("afrival_desks", CODE_DIR / "desks.py")
    return mod.DESKS_6
