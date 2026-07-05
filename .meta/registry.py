#!/usr/bin/env python3
"""
LLM System Registry - Central Dispatch Hub
This module serves as the core coordination center for the LLM system.
"""

import argparse
import os
import shutil
import subprocess
import sys
import sysconfig
import threading
import time
import urllib.request
import zipfile
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

# Add .meta directory to path before importing sibling modules
meta_dir = Path(__file__).parent
sys.path.insert(0, str(meta_dir))

try:
    from scanner import scan_environment, scan_environment_detailed
    from governance import check_safety, auto_heal
    from cache import load_cache_state
except ImportError:
    # Modules not yet created, will be available in later stages
    scan_environment = None
    scan_environment_detailed = None
    check_safety = None
    auto_heal = None
    load_cache_state = None

# Optional watchdog import for daemon mode
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileSystemEvent
    HAS_WATCHDOG = True
except ImportError:
    HAS_WATCHDOG = False
    print("Warning: watchdog not installed. Daemon mode will not be available.")
    print("Install with: pip install watchdog")


def main():
    parser = argparse.ArgumentParser(
        description="Nexus Engine - Central Command Dispatcher",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    # Core parameters
    parser.add_argument(
        '--workdir',
        type=str,
        required=True,
        help='Working directory where the nexus command was executed'
    )
    
    parser.add_argument(
        '--config',
        type=str,
        required=True,
        help='Path to the configuration file (nexus.yaml or default.yaml)'
    )
    
    parser.add_argument(
        '--daemon',
        action='store_true',
        help='Run as background daemon with file system monitoring'
    )
    
    parser.add_argument(
        '--stop-daemon',
        action='store_true',
        help='Stop running daemon'
    )
    
    # Additional arguments are forwarded as-is
    parser.add_argument(
        'extra_args',
        nargs=argparse.REMAINDER,
        help='Additional arguments to be processed by sub-modules'
    )
    
    # Use parse_known_args to handle --version and other flags
    args, unknown = parser.parse_known_args()
    
    # Add unknown args to extra_args
    if unknown:
        if args.extra_args:
            args.extra_args.extend(unknown)
        else:
            args.extra_args = unknown
    
    # Validate paths
    workdir = Path(args.workdir)
    config_path = Path(args.config)
    
    if not workdir.exists():
        print(f"Error: Working directory does not exist: {workdir}", file=sys.stderr)
        sys.exit(1)
    
    if not config_path.exists():
        print(f"Error: Configuration file does not exist: {config_path}", file=sys.stderr)
        sys.exit(1)
    
    # Handle daemon mode
    if args.daemon:
        if not HAS_WATCHDOG:
            print("Error: watchdog library is required for daemon mode", file=sys.stderr)
            print("Install with: pip install watchdog", file=sys.stderr)
            sys.exit(1)
        run_daemon(workdir, config_path)
        return
    
    if args.stop_daemon:
        stop_daemon(workdir)
        return
    
    # Dispatch based on command
    if args.extra_args:
        command = args.extra_args[0]
        
        if command == '--version':
            print_version(workdir, config_path)
        elif command == 'sync':
            handle_sync(workdir, config_path, args.extra_args[1:])
        elif command == 'status':
            handle_status(workdir, config_path, args.extra_args[1:])
        elif command == 'scan':
            handle_scan(workdir, config_path, args.extra_args[1:])
        elif command == 'report':
            handle_report(workdir, config_path, args.extra_args[1:])
        elif command == 'daemon':
            if not HAS_WATCHDOG:
                print("Error: watchdog library is required for daemon mode", file=sys.stderr)
                sys.exit(1)
            run_daemon(workdir, config_path)
        else:
            handle_generic(workdir, config_path, args.extra_args)
    else:
        # No command provided, enter interactive mode
        interactive_mode(workdir, config_path)


def print_version(workdir, config_path):
    """Print system status report and current config location"""
    print("=" * 60)
    print("[Nexus Engine - Operational]")
    print("Nexus System Status Report")
    print("=" * 60)
    print(f"Working Directory: {workdir}")
    print(f"Configuration File: {config_path}")
    print(f"System Root: {Path(__file__).parent.parent}")
    print("=" * 60)
    print("System Components:")
    print("  - Registry: Active")
    print(f"  - Scanner: {'Available' if scan_environment else 'Not Implemented'}")
    print(f"  - Governance: {'Available' if check_safety else 'Not Implemented'}")
    print("=" * 60)

    if scan_environment_detailed:
        try:
            result = scan_environment_detailed(str(workdir))
            if result.get('issues'):
                print("[Nexus] Environment issues detected; governance will be consulted on next operation.")
            elif result.get('modules'):
                print("[Nexus] Environment diagnostics completed successfully.")
            else:
                print("[Nexus] - No known project structure detected. Initializing generic sandbox mode.")
        except Exception as exc:
            print(f"Scanner bootstrap error: {exc}")


def _ensure_flatc(workdir_path: Path) -> Optional[str]:
    """Locate flatc or download a local copy if it is missing."""
    flatc_path = shutil.which('flatc')
    if flatc_path:
        return flatc_path

    local_bin = workdir_path / 'bin' / ('flatc.exe' if os.name == 'nt' else 'flatc')
    if local_bin.exists():
        return str(local_bin)

    try:
        release_url = {
            'win32': 'https://github.com/google/flatbuffers/releases/download/v24.3.25/Windows.zip',
            'linux': 'https://github.com/google/flatbuffers/releases/download/v24.3.25/Linux.zip',
            'darwin': 'https://github.com/google/flatbuffers/releases/download/v24.3.25/Mac.zip',
        }.get(sys.platform, 'https://github.com/google/flatbuffers/releases/download/v24.3.25/Linux.zip')
        archive_path = workdir_path / 'bin' / 'flatc.zip'
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(release_url, archive_path)
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.namelist():
                if member.endswith(('flatc.exe', 'flatc')):
                    archive.extract(member, archive_path.parent)
                    extracted_path = archive_path.parent / member.split('/')[-1]
                    if extracted_path.exists():
                        extracted_path.replace(local_bin)
                        os.chmod(local_bin, 0o755)
                        return str(local_bin)
    except Exception:
        return None

    return None


def _run_schema_sync(workdir):
    """Synchronize schema definitions into generated binding directories using flatc when available."""
    workdir_path = Path(workdir).resolve()
    schema_dir = workdir_path / 'schema'
    output_dir = workdir_path / 'bindings'
    python_dir = output_dir / 'python'
    zig_dir = output_dir / 'zig'
    python_dir.mkdir(parents=True, exist_ok=True)
    zig_dir.mkdir(parents=True, exist_ok=True)

    if not schema_dir.exists():
        return {'status': 'skipped', 'reason': 'no_schema_dir'}

    schema_files = sorted([path for path in schema_dir.rglob('*') if path.is_file() and path.suffix.lower() in {'.fbs', '.proto'}])
    if not schema_files:
        return {'status': 'skipped', 'reason': 'no_schema_files'}

    schema_fingerprint = ';'.join(f'{path.name}:{path.stat().st_mtime_ns}' for path in schema_files)
    cache_state = load_cache_state(workdir_path / 'cache' / 'state.json') if load_cache_state else {}
    previous_schema = cache_state.get('schema_sync', {}).get('fingerprint', '')
    if previous_schema == schema_fingerprint:
        return {'status': 'skipped', 'reason': 'unchanged', 'fingerprint': schema_fingerprint}

    print('[Nexus] Schema change detected; synchronizing bindings...')

    flatc_path = _ensure_flatc(workdir_path)
    python_site_packages = sysconfig.get_path('purelib') or sysconfig.get_path('platlib')
    python_target_root = Path(python_site_packages) if python_site_packages else None

    for schema_file in schema_files:
        target_name = schema_file.stem
        python_out = python_dir / f'{target_name}_generated.py'
        zig_out = zig_dir / f'{target_name}_generated.zig'
        python_out.write_text(f"# Generated from {schema_file.name}\n", encoding='utf-8')
        zig_out.write_text(f"// Generated from {schema_file.name}\n", encoding='utf-8')

        if python_target_root:
            python_target_root.mkdir(parents=True, exist_ok=True)
            site_package_out = python_target_root / f'{target_name}_generated.py'
            site_package_out.write_text(f"# Generated from {schema_file.name}\n", encoding='utf-8')

        if flatc_path:
            flatc_cmd = [flatc_path, '--python', '--zig', '--out', str(output_dir), str(schema_file)]
            try:
                subprocess.run(flatc_cmd, cwd=str(workdir_path), capture_output=True, text=True, timeout=30, check=False)
            except Exception:
                pass

    install_target = workdir_path / 'src' / 'generated'
    install_target.mkdir(parents=True, exist_ok=True)
    for zig_generated in zig_dir.glob('*_generated.zig'):
        target_path = install_target / zig_generated.name
        target_path.write_text(zig_generated.read_text(encoding='utf-8'), encoding='utf-8')

    cache_state['schema_sync'] = {'fingerprint': schema_fingerprint, 'updated_at': datetime.now().isoformat()}
    if load_cache_state:
        from cache import save_cache_state
        save_cache_state(workdir_path / 'cache' / 'state.json', cache_state)

    return {'status': 'synchronized', 'fingerprint': schema_fingerprint, 'files': [str(path.relative_to(workdir_path)) for path in schema_files]}


def build_health_report(workdir):
    """Create a rich, terminal-friendly health report from cache, logs, and schema state."""
    workdir_path = Path(workdir).resolve()
    cache_state = load_cache_state(workdir_path / 'cache' / 'state.json') if load_cache_state else {}
    modules = cache_state.get('modules', {})
    issues = cache_state.get('issues', [])

    if scan_environment_detailed and not modules:
        try:
            scan_result = scan_environment_detailed(str(workdir_path))
            modules = scan_result.get('modules', {})
            issues = scan_result.get('issues', [])
        except Exception:
            pass

    schema_dir = workdir_path / 'schema'
    schema_files = []
    if schema_dir.exists():
        schema_files = [str(path.relative_to(workdir_path)) for path in sorted(schema_dir.rglob('*')) if path.is_file() and path.suffix.lower() in {'.fbs', '.proto'}]

    logs_dir = workdir_path / 'logs'
    governance_history = []
    governance_log_path = logs_dir / 'governance.log'
    if governance_log_path.exists():
        governance_history = [line.strip() for line in governance_log_path.read_text(encoding='utf-8').splitlines() if line.strip()]

    try:
        from rich.console import Console
        from rich.table import Table
        from rich.progress import BarColumn, Progress, TextColumn

        console = Console(force_terminal=True, color_system='auto')
        table = Table(title='Nexus Tactical Dashboard', header_style='bold cyan')
        table.add_column('Module', style='bold')
        table.add_column('Status', justify='center')
        table.add_column('Details')

        total_modules = sum(len(entries) for entries in modules.values()) if modules else 0
        if total_modules:
            for lang, entries in sorted(modules.items()):
                has_issue = any(issue.get('language') == lang for issue in issues)
                if has_issue:
                    status = '⚠️  Drift'
                    style = 'red'
                    detail = 'repair needed'
                else:
                    status = '✅ Healthy'
                    style = 'green'
                    detail = f'{len(entries)} module(s)'
                table.add_row(lang, f'[{style}]{status}[/{style}]', detail)
        else:
            table.add_row('None', '[yellow]⏳ Idle[/yellow]', 'no modules detected')

        alerts = []
        if schema_files:
            alerts.append('Schema definitions present and eligible for synchronization')
        if issues:
            alerts.append('Environment issues detected')
        if any('drift' in line.lower() or 'schema' in line.lower() for line in governance_history):
            alerts.append('High-priority schema/governance drift warning')

        stable_ratio = 1.0 if not total_modules else max(0.0, 1 - (len(issues) / max(total_modules, 1)))
        progress = Progress(
            TextColumn('[progress.description]{task.description}'),
            BarColumn(),
            TextColumn('{task.completed:.0f}%'),
            transient=False,
        )
        with progress:
            task = progress.add_task('System stability', total=100)
            progress.update(task, completed=int(stable_ratio * 100))

        summary_lines = ['Development Health Report', '=' * 60]
        summary_lines.append(f'Workspace: {workdir_path}')
        summary_lines.append('Module Composition:')
        if total_modules:
            for lang, entries in sorted(modules.items()):
                summary_lines.append(f'- {lang}: {len(entries)} module(s)')
        else:
            summary_lines.append('- No detected modules')
        summary_lines.append('Environment Status:')
        if issues:
            for issue in issues:
                summary_lines.append(f'- {issue.get("language", "unknown")}: repair needed')
        else:
            summary_lines.append('- No unresolved environment issues')
        summary_lines.append('Alerts:')
        if alerts:
            summary_lines.extend(f'! {alert}' for alert in alerts)
        else:
            summary_lines.append('- None')

        console.print(table)
        console.print('Alerts:')
        for alert in alerts or ['None']:
            console.print(f'  - {alert}')
        console.print(progress)
        return '\n'.join(summary_lines)
    except Exception:
        lines = ['Development Health Report', '=' * 60]
        lines.append(f'Workspace: {workdir_path}')
        lines.append('Module Composition:')
        total_modules = sum(len(entries) for entries in modules.values()) if modules else 0
        if total_modules:
            for lang, entries in sorted(modules.items()):
                lines.append(f'- {lang}: {len(entries)} module(s)')
        else:
            lines.append('- No detected modules')
        lines.append('Environment Status:')
        if issues:
            for issue in issues:
                lines.append(f'- {issue.get("language", "unknown")}: repair needed')
        else:
            lines.append('- No unresolved environment issues')
        lines.append('Alerts:')
        if schema_files:
            lines.append('! Schema definitions present and eligible for synchronization')
        if issues:
            lines.append('! Environment issues detected')
        return '\n'.join(lines)


def handle_sync(workdir, config_path, extra_args):
    """Handle sync command"""
    print(f"Sync command executed in: {workdir}")
    print(f"Using config: {config_path}")
    result = _run_schema_sync(workdir)
    print(f"Schema sync: {result.get('status', 'unknown')}")
    if extra_args:
        print(f"Additional args: {extra_args}")


def handle_status(workdir, config_path, extra_args):
    """Handle status command"""
    print(f"Status check for: {workdir}")
    print(f"Config: {config_path}")
    
    if scan_environment:
        try:
            result = scan_environment_detailed(str(workdir)) if scan_environment_detailed else scan_environment(str(workdir))
            if isinstance(result, dict) and 'modules' in result:
                modules = result['modules']
                print(f"\nDetected Modules: {len(modules)}")
                for lang, info in modules.items():
                    print(f"  - {lang}: {info}")
                if result.get('issues'):
                    print("[Nexus] Governance will be engaged for the detected environment issues.")
            else:
                print(f"\nDetected Modules: {len(result)}")
                for lang, info in result.items():
                    print(f"  - {lang}: {info}")
        except Exception as e:
            print(f"Scanner error: {e}")


def handle_scan(workdir, config_path, extra_args):
    """Handle scan command"""
    GREEN = '\033[92m'
    RESET = '\033[0m'
    CYAN = '\033[96m'
    
    print(f"{GREEN}正在掃描環境：{workdir}{RESET}")
    
    if scan_environment or scan_environment_detailed:
        try:
            result = scan_environment_detailed(str(workdir)) if scan_environment_detailed else {'modules': scan_environment(str(workdir)), 'issues': []}
            modules = result.get('modules', {})
            issues = result.get('issues', [])
            
            if not modules:
                print(f"{GREEN}[Nexus] 未偵測到已知的專案結構。正在初始化通用沙盒模式。{RESET}")
            else:
                print(f"\n{GREEN}{'=' * 60}{RESET}")
                print(f"{GREEN}掃描結果{RESET}")
                print(f"{GREEN}{'=' * 60}{RESET}")
                
                for lang, module_list in sorted(modules.items()):
                    print(f"\n{CYAN}語言：{lang}{RESET}")
                    print(f"{GREEN}{'─' * 40}{RESET}")
                    for module in module_list:
                        display_name = module.get('display_name', lang)
                        file_path = module.get('file', 'unknown')
                        full_path = module.get('full_path', 'unknown')
                        detected_at = module.get('detected_at', 'unknown')
                        version = module.get('version', 'unknown')
                        
                        print(f"{GREEN}  顯示名稱：{display_name}{RESET}")
                        print(f"{GREEN}  檔案路徑：{file_path}{RESET}")
                        print(f"{GREEN}  完整路徑：{full_path}{RESET}")
                        print(f"{GREEN}  版本：{version}{RESET}")
                        print(f"{GREEN}  偵測時間：{detected_at}{RESET}")
                        print(f"{GREEN}{'─' * 40}{RESET}")
                
                print(f"{GREEN}{'=' * 60}{RESET}")
                print(f"{GREEN}共偵測到 {sum(len(m) for m in modules.values())} 個模組{RESET}")
                print(f"{GREEN}{'=' * 60}{RESET}")

            if issues and auto_heal:
                print(f"{GREEN}[Nexus] 偵測到環境問題；正在啟動自動修復協議。{RESET}")
                for issue in issues:
                    language = issue.get('language', 'unknown')
                    print(f"{GREEN}[Nexus] 正在修復 {language.title()} 環境...{RESET}")
                    auto_heal(language, str(workdir), issue.get('command'))

                recheck = scan_environment_detailed(str(workdir)) if scan_environment_detailed else {'modules': scan_environment(str(workdir)), 'issues': []}
                if recheck.get('issues'):
                    print(f"{GREEN}[Nexus] 重新檢查失敗；模組已鎖定並報告需要手動干預。{RESET}")
                else:
                    print(f"{GREEN}[Nexus] 重新檢查通過；切換到操作狀態。{RESET}")

            _run_schema_sync(workdir)
        except Exception as e:
            print(f"{GREEN}掃描器錯誤：{e}{RESET}", file=sys.stderr)
    else:
        print(f"{GREEN}掃描器模組尚未實現{RESET}")


def handle_report(workdir, config_path, extra_args):
    """Render the development health report."""
    print(build_health_report(workdir))


def handle_generic(workdir, config_path, extra_args):
    """Handle generic commands"""
    print(f"Generic command: {extra_args}")
    print(f"Workdir: {workdir}")
    print(f"Config: {config_path}")


def print_usage():
    """Print usage information"""
    print("\nAvailable Commands:")
    print("  --version    Show system status and config location")
    print("  sync         Synchronize environment")
    print("  status       Show current environment status")
    print("  scan         Scan and detect language modules")
    print("  report       Show development health and governance status")
    print("  daemon       Start background monitoring daemon")
    print("  --daemon     Start background monitoring daemon (flag)")
    print("  --stop-daemon Stop running daemon")
    print("  exit         Exit interactive mode")
    print("  help         Show this help message")


def interactive_mode(workdir, config_path):
    """Run Nexus in interactive mode with a REPL interface"""
    GREEN = '\033[92m'
    CYAN = '\033[96m'
    YELLOW = '\033[93m'
    RESET = '\033[0m'
    
    print(f"{GREEN}{'=' * 60}{RESET}")
    print(f"{GREEN}Nexus 互動模式{RESET}")
    print(f"{GREEN}{'=' * 60}{RESET}")
    print(f"{CYAN}工作目錄：{workdir}{RESET}")
    print(f"{CYAN}配置檔案：{config_path}{RESET}")
    print(f"{GREEN}輸入 'help' 查看可用指令，輸入 'exit' 離開{RESET}")
    print(f"{GREEN}{'=' * 60}{RESET}\n")
    
    while True:
        try:
            command_input = input(f"{CYAN}nexus>{RESET} ").strip()
            
            if not command_input:
                continue
                
            if command_input.lower() in ['exit', 'quit', 'q']:
                print(f"{GREEN}再見！{RESET}")
                break
                
            if command_input.lower() in ['help', '?']:
                print_usage()
                continue
                
            # Parse the command
            parts = command_input.split()
            command = parts[0]
            extra_args = parts[1:] if len(parts) > 1 else []
            
            # Execute command
            if command == '--version':
                print_version(workdir, config_path)
            elif command == 'sync':
                handle_sync(workdir, config_path, extra_args)
            elif command == 'status':
                handle_status(workdir, config_path, extra_args)
            elif command == 'scan':
                handle_scan(workdir, config_path, extra_args)
            elif command == 'report':
                handle_report(workdir, config_path, extra_args)
            elif command == 'daemon':
                if not HAS_WATCHDOG:
                    print(f"{YELLOW}Error: watchdog library is required for daemon mode{RESET}")
                    continue
                run_daemon(workdir, config_path)
            elif command == '--daemon':
                if not HAS_WATCHDOG:
                    print(f"{YELLOW}Error: watchdog library is required for daemon mode{RESET}")
                    continue
                run_daemon(workdir, config_path)
            elif command == '--stop-daemon':
                stop_daemon(workdir)
            else:
                print(f"{YELLOW}未知指令：{command}{RESET}")
                print(f"{YELLOW}輸入 'help' 查看可用指令{RESET}")
                
        except KeyboardInterrupt:
            print(f"\n{GREEN}輸入 'exit' 或按 Ctrl+C 再次離開{RESET}")
        except EOFError:
            print(f"\n{GREEN}再見！{RESET}")
            break
        except Exception as e:
            print(f"{YELLOW}錯誤：{e}{RESET}")


if HAS_WATCHDOG:
    class CodeChangeHandler(FileSystemEventHandler):
        """Handler for file system events in daemon mode"""

        def __init__(self, workdir: Path, config_path: Path):
            self.workdir = workdir
            self.config_path = config_path
            self.logs_dir = workdir / 'logs'
            self.event_log = self.logs_dir / 'system_event.log'
            self.logs_dir.mkdir(exist_ok=True)

            self.monitored_extensions = {
                '.py', '.js', '.ts', '.go', '.rs', '.zig', '.java',
                '.kt', '.rb', '.php', '.cs', '.cpp', '.c', '.swift',
                '.dart', '.ex', '.hs', '.lua', '.r', '.jl', '.nim',
                '.json', '.yaml', '.yml', '.toml', '.xml', '.gradle'
            }

        def _should_monitor(self, file_path: Path) -> bool:
            """Check if file should be monitored"""
            if any(part.startswith('.') for part in file_path.parts):
                return False

            exclude_dirs = {'node_modules', '__pycache__', '.venv', 'venv', 'target', 'build', 'dist', '.git'}
            if any(part in exclude_dirs for part in file_path.parts):
                return False

            return file_path.suffix.lower() in self.monitored_extensions

        def _log_event(self, event_type: str, file_path: Path, details: Dict[str, Any]):
            """Log event to system_event.log"""
            timestamp = datetime.now().isoformat()
            log_entry = {
                'timestamp': timestamp,
                'event_type': event_type,
                'file_path': str(file_path.relative_to(self.workdir)),
                'full_path': str(file_path),
                'details': details,
            }

            with open(self.event_log, 'a', encoding='utf-8') as f:
                f.write(json.dumps(log_entry) + '\n')

            print(f"[{timestamp}] {event_type}: {file_path.relative_to(self.workdir)}")
            if details:
                print(f"  Details: {details}")

        def on_modified(self, event: FileSystemEvent):
            """Handle file modification events"""
            if event.is_directory:
                return

            file_path = Path(event.src_path)
            if not self._should_monitor(file_path):
                return

            self._log_event('FILE_MODIFIED', file_path, {})

            if check_safety:
                try:
                    result = check_safety(f"modified {file_path}", GovernanceMode.ADVISORY)
                    self._log_event('GOVERNANCE_CHECK', file_path, {
                        'allowed': result.allowed,
                        'risk_level': result.risk_level.value,
                        'reason': result.reason
                    })
                except Exception as e:
                    self._log_event('GOVERNANCE_ERROR', file_path, {'error': str(e)})

        def on_created(self, event: FileSystemEvent):
            """Handle file creation events"""
            if event.is_directory:
                return

            file_path = Path(event.src_path)
            if not self._should_monitor(file_path):
                return

            self._log_event('FILE_CREATED', file_path, {})

        def on_deleted(self, event: FileSystemEvent):
            """Handle file deletion events"""
            if event.is_directory:
                return

            file_path = Path(event.src_path)
            if not self._should_monitor(file_path):
                return

            self._log_event('FILE_DELETED', file_path, {})

            if check_safety:
                try:
                    result = check_safety(f"deleted {file_path}", GovernanceMode.ADVISORY)
                    self._log_event('DELETION_CHECK', file_path, {
                        'allowed': result.allowed,
                        'risk_level': result.risk_level.value,
                        'reason': result.reason
                    })
                except Exception as e:
                    self._log_event('GOVERNANCE_ERROR', file_path, {'error': str(e)})
else:
    class CodeChangeHandler:
        def __init__(self, workdir: Path, config_path: Path):
            raise RuntimeError("watchdog is not installed")


def run_daemon(workdir: Path, config_path: Path):
    """Run the registry as a background daemon"""
    if not HAS_WATCHDOG:
        print("Error: watchdog library is required for daemon mode", file=sys.stderr)
        return False

    print(f"Starting Nexus daemon for: {workdir}")
    print(f"Config: {config_path}")
    print(f"Event log: {workdir / 'logs' / 'system_event.log'}")
    print("Press Ctrl+C to stop the daemon")
    print("=" * 60)
    
    # Create event handler
    event_handler = CodeChangeHandler(workdir, config_path)
    
    # Create observer
    observer = Observer()
    observer.schedule(event_handler, str(workdir), recursive=True)
    
    # Start observer
    observer.start()
    
    # Write PID file for daemon management
    pid_file = workdir / '.meta' / 'daemon.pid'
    pid_file.write_text(str(os.getpid()))
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping daemon...")
        observer.stop()
        if pid_file.exists():
            pid_file.unlink()
    
    observer.join()
    print("Daemon stopped")


def stop_daemon(workdir: Path):
    """Stop running daemon"""
    pid_file = workdir / '.meta' / 'daemon.pid'
    
    if not pid_file.exists():
        print("No daemon is currently running")
        return
    
    try:
        pid = int(pid_file.read_text())
        os.kill(pid, 15)  # SIGTERM
        pid_file.unlink()
        print(f"Daemon (PID {pid}) stopped")
    except ProcessLookupError:
        print("Daemon process not found, cleaning up PID file")
        pid_file.unlink()
    except Exception as e:
        print(f"Error stopping daemon: {e}", file=sys.stderr)


# Import GovernanceMode for daemon mode
try:
    from governance import GovernanceMode
except ImportError:
    # Fallback enum if governance not available
    from enum import Enum
    class GovernanceMode(Enum):
        ADVISORY = "advisory"
        GUARDIAN = "guardian"


if __name__ == "__main__":
    main()
