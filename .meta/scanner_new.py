#!/usr/bin/env python3
"""
Nexus Scanner - plugin-driven environment detection and self-diagnosis.
"""

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

DEFAULT_EXCLUDE_DIRS = {
    '.git', '.svn', '.hg',
    'node_modules', '__pycache__', '.venv', 'venv',
    'env', '.env', 'target', 'build', 'dist',
    'out', '.next', '.nuxt', 'vendor', 'bower_components',
    '.cache', 'tmp', 'temp', '.idea', '.vscode'
}

LANGUAGE_SIGNATURES = {
    'rust': {
        'display_name': 'Rust',
        'extensions': ['.rs'],
        'marker_files': ['Cargo.toml'],
        'env_check_cmd': 'cargo --version',
        'lint_command': 'cargo check',
        'priority': 5,
    },
    'zig': {
        'display_name': 'Zig',
        'extensions': ['.zig'],
        'marker_files': ['build.zig'],
        'env_check_cmd': 'zig version',
        'lint_command': 'zig fmt --check',
        'priority': 6,
    },
    'python': {
        'display_name': 'Python',
        'extensions': ['.py'],
        'marker_files': ['requirements.txt', 'pyproject.toml', 'setup.py', 'Pipfile', 'setup.cfg'],
        'env_check_cmd': 'python --version',
        'lint_command': 'python -m py_compile',
        'priority': 3,
    },
    'go': {
        'display_name': 'Go',
        'extensions': ['.go'],
        'marker_files': ['go.mod'],
        'env_check_cmd': 'go version',
        'lint_command': 'go test ./...',
        'priority': 4,
    },
    'javascript': {
        'display_name': 'JavaScript',
        'extensions': ['.js', '.mjs', '.cjs'],
        'marker_files': ['package.json'],
        'env_check_cmd': 'node --version',
        'lint_command': 'node --check',
        'priority': 1,
    },
    'typescript': {
        'display_name': 'TypeScript',
        'extensions': ['.ts', '.tsx'],
        'marker_files': ['tsconfig.json', 'package.json'],
        'env_check_cmd': 'tsc --version',
        'lint_command': 'tsc --noEmit',
        'priority': 2,
    },
}

active_environment: Dict[str, Dict[str, Any]] = {}


class ScannerError(Exception):
    """Raised when the scanner cannot complete its work."""


def get_language_signatures(base_dir: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Combine built-in signatures with plugin definitions from .meta/languages."""
    signatures = {
        lang: dict(signature)
        for lang, signature in LANGUAGE_SIGNATURES.items()
    }

    plugin_dir = (base_dir or Path(__file__).resolve().parent) / 'languages'
    if not plugin_dir.exists() or yaml is None:
        return signatures

    for path in sorted(plugin_dir.glob('*.yaml')):
        try:
            data = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
            if not isinstance(data, dict):
                continue
            name = str(data.get('name') or path.stem).strip().lower()
            if not name:
                continue
            signatures[name] = {
                'display_name': data.get('display_name') or name.title(),
                'extensions': data.get('extensions', []),
                'marker_files': data.get('marker_files', []),
                'env_check_cmd': data.get('install_check') or data.get('validator') or data.get('env_check_cmd'),
                'lint_command': data.get('lint_command'),
                'priority': data.get('priority', 10),
            }
        except Exception:
            continue

    return signatures


def scan_environment(workdir: str, max_depth: int = 10, exclude_dirs: Optional[List[str]] = None) -> Dict[str, List[Dict[str, Any]]]:
    """Scan a workspace and return detected modules."""
    return scan_environment_detailed(workdir, max_depth=max_depth, exclude_dirs=exclude_dirs)['modules']


def scan_environment_detailed(workdir: str, max_depth: int = 10, exclude_dirs: Optional[List[str]] = None) -> Dict[str, Any]:
    """Scan a workspace and provide module plus environment diagnostics."""
    workdir_path = Path(workdir).resolve()
    if not workdir_path.exists():
        raise ScannerError(f"Working directory does not exist: {workdir}")

    if exclude_dirs is None:
        exclude_dirs = list(DEFAULT_EXCLUDE_DIRS)

    signatures = get_language_signatures(Path(__file__).resolve().parent)
    module_registry: Dict[str, List[Dict[str, Any]]] = {}
    error_log: List[str] = []
    seen_dirs = set()

    try:
        _recursive_scan(workdir_path, module_registry, signatures, error_log, 0, max_depth, set(exclude_dirs), seen_dirs)
    except Exception as exc:
        error_log.append(f"Critical scan error: {exc}")

    global active_environment
    active_environment = {}

    for lang, modules in module_registry.items():
        env_check_cmd = modules[0].get('env_check_cmd')
        if env_check_cmd:
            success, output = _run_env_check(env_check_cmd, workdir_path)
            active_environment[lang] = {
                'installed': success,
                'command': env_check_cmd,
                'output': output.strip() or 'No output',
            }
        else:
            active_environment[lang] = {
                'installed': None,
                'command': None,
                'output': 'No env check configured',
            }

    issues = [
        {
            'language': lang,
            'issue_type': 'environment_check_failed',
            'severity': 'high' if not entry.get('installed', True) else 'low',
            'command': entry.get('command'),
            'output': entry.get('output'),
        }
        for lang, entry in active_environment.items()
        if entry.get('installed') is False
    ]

    if error_log or issues:
        _log_errors(error_log or [f"Environment check failed for {issue['language']}" for issue in issues], workdir_path)
        print(_format_environment_report(module_registry, active_environment, issues))

    return {
        'modules': module_registry,
        'active_environment': active_environment,
        'issues': issues,
    }


def _recursive_scan(
    current_path: Path,
    module_registry: Dict[str, List[Dict[str, Any]]],
    signatures: Dict[str, Dict[str, Any]],
    error_log: List[str],
    current_depth: int,
    max_depth: int,
    exclude_dirs: set,
    seen_dirs: set,
) -> None:
    if current_depth > max_depth:
        return

    try:
        if current_path.name in exclude_dirs:
            return

        dir_key = str(current_path.resolve())
        if dir_key in seen_dirs:
            return
        seen_dirs.add(dir_key)

        for lang, signature in signatures.items():
            marker_files = [m for m in signature.get('marker_files', []) if isinstance(m, str)]
            extensions = [e for e in signature.get('extensions', []) if isinstance(e, str)]
            marker_hit = any((current_path / marker).exists() for marker in marker_files)
            extension_hit = any(
                item.is_file() and item.suffix.lower() in {ext.lower() for ext in extensions}
                for item in current_path.iterdir()
                if item.exists()
            )
            if marker_hit or extension_hit:
                module_info = {
                    'language': lang,
                    'display_name': signature.get('display_name', lang.title()),
                    'file': str(current_path.name),
                    'full_path': str(current_path),
                    'version': 'unknown',
                    'priority': signature.get('priority', 10),
                    'detected_at': datetime.now().isoformat(),
                    'env_check_cmd': signature.get('env_check_cmd'),
                    'marker_files': marker_files,
                    'extensions': extensions,
                }
                module_registry.setdefault(lang, []).append(module_info)

        for item in current_path.iterdir():
            if item.is_dir():
                _recursive_scan(
                    item,
                    module_registry,
                    signatures,
                    error_log,
                    current_depth + 1,
                    max_depth,
                    exclude_dirs,
                    seen_dirs,
                )
    except PermissionError as exc:
        error_log.append(f"Permission denied: {current_path} - {exc}")
    except Exception as exc:
        error_log.append(f"Error scanning {current_path}: {exc}")


def _run_env_check(command: str, workdir: Path) -> Tuple[bool, str]:
    try:
        completed = subprocess.run(
            command,
            shell=True,
            cwd=str(workdir),
            capture_output=True,
            text=True,
            timeout=30,
        )
        output = (completed.stdout or '') + (completed.stderr or '')
        return completed.returncode == 0, output.strip()
    except subprocess.TimeoutExpired:
        return False, 'Environment check timed out'
    except Exception as exc:
        return False, str(exc)


def _log_errors(error_log: List[str], workdir_path: Path) -> None:
    logs_dir = workdir_path / 'logs'
    logs_dir.mkdir(exist_ok=True)
    error_log_path = logs_dir / 'scanner_error.log'
    with open(error_log_path, 'a', encoding='utf-8') as handle:
        handle.write(f"\n{'=' * 60}\n")
        handle.write(f"Scanner Error Log - {datetime.now().isoformat()}\n")
        handle.write(f"{'=' * 60}\n")
        for error in error_log:
            handle.write(f"ERROR: {error}\n")


def _format_environment_report(
    module_registry: Dict[str, List[Dict[str, Any]]],
    active_environment: Dict[str, Dict[str, Any]],
    issues: List[Dict[str, Any]],
) -> str:
    lines = ["=" * 60, "Environment Check Report", "=" * 60]
    if module_registry:
        lines.append("Detected languages:")
        for lang, modules in sorted(module_registry.items()):
            entry = active_environment.get(lang, {})
            status = 'OK' if entry.get('installed') is not False else 'FAILED'
            lines.append(f"- {lang}: {status} | {entry.get('command') or 'n/a'}")
    else:
        lines.append("No known project structure detected.")
    if issues:
        lines.append("\nIssues:")
        for issue in issues:
            lines.append(f"- {issue['language']}: {issue.get('output') or 'No details'}")
    else:
        lines.append("\nAll detected environments passed the check.")
    lines.append("=" * 60)
    return "\n".join(lines)


def generate_report(module_registry: Dict[str, List[Dict[str, Any]]]) -> str:
    if not module_registry:
        return "No known project structure detected."

    lines = ["=" * 60, "Nexus Module Report", "=" * 60]
    for lang, modules in sorted(module_registry.items()):
        lines.append(f"{lang}: {len(modules)} detection(s)")
        for module in modules:
            lines.append(f"  - {module['file']} ({module['display_name']})")
    lines.append("=" * 60)
    return "\n".join(lines)


if __name__ == '__main__':
    test_dir = sys.argv[1] if len(sys.argv) > 1 else '.'
    try:
        result = scan_environment_detailed(test_dir)
        print(generate_report(result['modules']))
    except ScannerError as exc:
        print(f"Scanner error: {exc}", file=sys.stderr)
        sys.exit(1)
