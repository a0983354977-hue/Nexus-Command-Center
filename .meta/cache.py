#!/usr/bin/env python3
"""Persistent cache helpers for Nexus scanning and governance state."""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional


def ensure_cache_dir(workdir: str | Path) -> Path:
    workdir_path = Path(workdir).resolve()
    cache_dir = workdir_path / 'cache'
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def cache_path(workdir: str | Path) -> Path:
    return ensure_cache_dir(workdir) / 'state.json'


def load_cache_state(path: Optional[str | Path] = None) -> Dict[str, Any]:
    state_path = Path(path) if path else cache_path('.')
    if not state_path.exists():
        return {}
    try:
        return json.loads(state_path.read_text(encoding='utf-8'))
    except Exception:
        return {}


def save_cache_state(path: Optional[str | Path], state: Dict[str, Any]) -> Dict[str, Any]:
    state_path = Path(path) if path else cache_path('.')
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2, sort_keys=True), encoding='utf-8')
    return state


def compute_directory_fingerprint(path: str | Path) -> str:
    directory = Path(path).resolve()
    if not directory.exists():
        return ''

    parts = []
    for child in sorted(directory.iterdir(), key=lambda item: item.name.lower()):
        try:
            if child.is_dir():
                parts.append(f"D:{child.name}:{child.stat().st_mtime_ns}")
            else:
                parts.append(f"F:{child.name}:{child.stat().st_mtime_ns}:{child.stat().st_size}")
        except Exception:
            continue
    payload = '|'.join(parts).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()
