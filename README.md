# Nexus Command Center

A modular, intelligent system for managing development environments with automatic language detection, safety governance, cross-project compatibility, and real-time event-driven monitoring.

## System Architecture (Highest Specification)

```
AI-Driven/
├── bin/
│   └── nexus.ps1        # PowerShell entry script
├── .meta/
│   ├── registry.py      # Central dispatch hub with watchdog daemon
│   ├── scanner.py       # Intelligent environment scanner with auto-heal
│   ├── governance.py    # Safety and rule enforcement with tree-sitter AST
│   ├── event_bus.py     # IPC mechanism for cross-process communication
│   └── state_manager.py # Stateless agent isolation with state.json
├── profiles/
│   ├── default.yaml     # Default configuration with auto-heal rules
│   └── state.json       # Agent state storage (auto-generated)
├── logs/
│   ├── scanner_error.log
│   ├── governance.log
│   ├── system_event.log # Real-time event logging
│   ├── auto_heal.log    # Environment healing logs
│   └── event_bus.log    # IPC event history
└── deploy_nexus.ps1    # Deployment script
```

## Features

### Stage 1: Foundation
- **Path Detection**: Automatically detects current working directory
- **Config Fallback**: Uses local `nexus.yaml` or falls back to `profiles/default.yaml`
- **Parameter Forwarding**: All arguments passed through without loss
- **Central Registry**: Argparse-based dispatch hub with workdir and config parameters

### Stage 2: Intelligent Scanner
- **Recursive Scanning**: Traverses directories up to configurable depth
- **Multi-Language Support**: Detects 20+ programming languages
  - JavaScript/TypeScript (package.json, tsconfig.json)
  - Python (pyproject.toml, requirements.txt, setup.py)
  - Go (go.mod)
  - Rust (Cargo.toml)
  - Zig (build.zig)
  - Java (pom.xml, build.gradle)
  - And 15+ more languages
- **Error Isolation**: Logs errors to `logs/scanner_error.log` without system failure
- **Module Registration**: Maps detected modules with language type and version
- **Environment Auto-Heal**: Automatically detects and fixes missing dependencies

### Stage 3: Governance Core
- **Dual Mode Operation**:
  - **Advisory Mode**: Requires manual confirmation (Y/N) for high-risk operations
  - **Guardian Mode**: Auto-fixes logical conflicts with detailed logging
- **High-Risk Detection**: Identifies:
  - File deletion operations
  - Directory overwrites
  - Unsigned binary execution
  - System configuration modifications
  - Network operations
  - Database operations
- **Auto-Fix Capabilities**: Automatically resolves version conflicts, type mismatches, and dependency issues
- **Comprehensive Logging**: All actions logged to `logs/governance.log`

### Stage 4: Deployment
- **PATH Injection**: Permanently adds `bin/` to Windows User PATH
- **PowerShell Alias**: Defines `nexus` function in `$PROFILE`
- **Verification**: Tests installation with `nexus --version`

### Upgrade 1: Event-Driven Daemon Mode
- **Watchdog Integration**: Real-time file system monitoring using watchdog library
- **Background Daemon**: Runs as persistent process monitoring code changes
- **Instant Governance Checks**: Automatic safety checks on file save
- **Real-Time Event Logging**: All events logged to `logs/system_event.log`
- **Daemon Management**: Start/stop daemon with `nexus daemon` and `nexus --stop-daemon`

### Upgrade 2: Semantic AST Analysis
- **Tree-Sitter Integration**: AST parsing for deep code analysis
- **API Signature Detection**: Extracts public function/class signatures
- **Cross-Language Impact Analysis**: Identifies affected modules when APIs change
- **Breaking Change Detection**: Warns when public API signatures are modified
- **Regex Fallback**: Works without tree-sitter using pattern matching

### Upgrade 3: Environment Auto-Healing
- **Language-Specific Healing Rules**: Configured in `auto_heal` section of YAML
- **Automatic Dependency Installation**: Executes install scripts when dependencies missing
- **Nix Integration**: Support for reproducible environments with nix develop
- **Healing Strategy Configuration**: Configurable confirmation requirements
- **Healing Logs**: Detailed logs in `logs/auto_heal.log`

### Architecture: Event Bus & IPC
- **Lightweight IPC**: Unix Domain Sockets (Linux/Mac) or Named Pipes (Windows)
- **Event Broadcasting**: Real-time event distribution to all agents
- **File-Based Fallback**: IPC works without sockets using file system
- **Event History**: Persistent event logging in `logs/event_bus.log`
- **Subscriber Pattern**: Components subscribe to specific event types

### Architecture: Stateless Agent Isolation
- **State Storage**: All agent state in `profiles/state.json`
- **Project Switching**: Clean state isolation when switching projects
- **Agent State Management**: Per-language agent state with version tracking
- **Project Hash Detection**: Automatic project change detection
- **State Import/Export**: Portable state management

## Installation

1. **Deploy the system**:
   ```powershell
   .\deploy_nexus.ps1
   ```

2. **Restart PowerShell** to apply changes

3. **Verify installation**:
   ```powershell
   nexus --version
   ```

## Usage

### Check System Status
```powershell
nexus --version
```

### Scan Environment
```powershell
nexus scan
```

### Check Status
```powershell
nexus status
```

### Sync Environment
```powershell
nexus sync
```

### Start Daemon Mode
```powershell
nexus daemon
# or
nexus --daemon
```

### Stop Daemon
```powershell
nexus --stop-daemon
```

## Configuration

### Local Configuration
Create `nexus.yaml` in your project directory to override defaults:

```yaml
system:
  mode: "guardian"  # or "advisory"

scanner:
  enabled: true
  max_depth: 10

governance:
  enabled: true
  auto_fix:
    enabled: true
```

### Default Configuration
Edit `profiles/default.yaml` to change system-wide defaults.

## Language Detection

The scanner automatically detects the following languages:

- JavaScript, TypeScript
- Python
- Go, Rust, Zig
- Java, Kotlin
- Ruby, PHP
- C#, C++
- Swift, Dart
- Elixir, Haskell
- Lua, R, Julia
- Nim

## Safety Features

### Advisory Mode
High-risk operations require manual confirmation:
- File deletion (`rm -rf`, `del`)
- Directory overwrites
- Unsigned binary execution
- System config modifications

### Guardian Mode
Logical conflicts are auto-fixed:
- Outdated versions
- Type conflicts
- Dependency conflicts

All actions are logged to `logs/governance.log`.

## Logging

- **Scanner Errors**: `logs/scanner_error.log`
- **Governance Actions**: `logs/governance.log`
- **System Logs**: `logs/system.log`

## Requirements

- Windows PowerShell 5.1+
- Python 3.6+
- (Optional) `toml` package for enhanced TOML parsing
- (Optional) `watchdog` package for daemon mode: `pip install watchdog`
- (Optional) `tree-sitter` package for semantic analysis: `pip install tree-sitter`
- (Optional) `pyyaml` package for auto-heal configuration: `pip install pyyaml`

## Project Independence

The system works from any directory:
- Run `nexus` commands from any project folder
- Uses local `nexus.yaml` if present
- Falls back to default configuration
- No project-specific setup required

## Troubleshooting

### Command not found
- Restart PowerShell after running `deploy.ps1`
- Verify `bin/` is in your PATH: `$env:Path -split ';'`

### Scanner not detecting modules
- Check `logs/scanner_error.log` for errors
- Ensure language definition files exist
- Verify scanner depth configuration

### Governance blocking operations
- Switch to advisory mode in config
- Review `logs/governance.log` for details
- Use `--version` to check current mode

## Development

### Module Structure
- **registry.py**: Central dispatch and command routing
- **scanner.py**: Environment scanning and module detection
- **governance.py**: Safety checks and rule enforcement

### Adding New Languages
Edit `LANGUAGE_PATTERNS` in `.meta/scanner.py`:

```python
'yourlang': {
    'files': ['config.file'],
    'version_keys': ['version'],
    'priority': 21
}
```

### Adding Risk Patterns
Edit `HIGH_RISK_PATTERNS` in `.meta/governance.py`:

```python
'your_risk_type': [
    r'pattern1',
    r'pattern2',
]
```

## License

Internal use system for AI-Driven development environment.
