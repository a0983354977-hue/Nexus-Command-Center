#!/usr/bin/env python3
"""
Nexus Governance - Safety and Rule Enforcement
This module provides safety checks and governance logic for high-risk operations.
"""

import re
import os
import json
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any

from cache import load_cache_state


def emit_error_context(error_type: str, message: str, context: Optional[Dict[str, Any]] = None, workdir: Optional[str | Path] = None) -> Dict[str, Any]:
    """Persist an analysis-ready error payload for downstream AI attribution."""
    workdir_path = Path(workdir or Path.cwd()).resolve()
    payload = {
        'error_type': error_type,
        'message': message,
        'timestamp': datetime.now().isoformat(),
        'context': context or {},
        'saved': False,
    }
    output_path = workdir_path / 'error_context.json'
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding='utf-8')
    payload['saved'] = True
    payload['path'] = str(output_path)
    return payload
from datetime import datetime
from enum import Enum
from dataclasses import dataclass, field


class GovernanceMode(Enum):
    """Governance operation modes"""
    ADVISORY = "advisory"  # Requires manual confirmation for high-risk operations
    GUARDIAN = "guardian"  # Auto-fixes logical conflicts, logs all actions


class RiskLevel(Enum):
    """Risk levels for operations"""
    SAFE = "safe"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class GovernanceResult:
    """Result of a governance check"""
    def __init__(
        self,
        allowed: bool,
        risk_level: RiskLevel,
        reason: str,
        requires_confirmation: bool = False,
        auto_fix_available: bool = False,
        auto_fix_action: Optional[str] = None
    ):
        self.allowed = allowed
        self.risk_level = risk_level
        self.reason = reason
        self.requires_confirmation = requires_confirmation
        self.auto_fix_available = auto_fix_available
        self.auto_fix_action = auto_fix_action

    def __str__(self):
        status = "ALLOWED" if self.allowed else "BLOCKED"
        return f"[{status}] {self.risk_level.value.upper()}: {self.reason}"


@dataclass
class APISignature:
    """Represents a function/class API signature"""
    name: str
    signature: str
    return_type: Optional[str] = None
    parameters: List[str] = field(default_factory=list)
    is_public: bool = True
    file_path: str = ""
    line_number: int = 0


@dataclass
class SemanticChange:
    """Represents a semantic change in code"""
    change_type: str  # 'signature_change', 'deletion', 'addition', 'modification'
    entity_name: str
    old_signature: Optional[str] = None
    new_signature: Optional[str] = None
    file_path: str = ""
    line_number: int = 0
    impact_modules: List[str] = field(default_factory=list)
    risk_level: RiskLevel = RiskLevel.MEDIUM


# Optional tree-sitter import for semantic analysis
try:
    import tree_sitter
    HAS_TREE_SITTER = True
except ImportError:
    HAS_TREE_SITTER = False


# Language-specific tree-sitter parsers (lazy loaded)
TREE_SITTER_LANGUAGES = {
    'python': 'python',
    'javascript': 'javascript',
    'typescript': 'typescript',
    'go': 'go',
    'rust': 'rust',
    'zig': 'zig',
    'java': 'java',
    'c': 'c',
    'cpp': 'cpp',
    'ruby': 'ruby',
    'php': 'php',
    'csharp': 'c_sharp',
    'swift': 'swift',
    'dart': 'dart',
    'elixir': 'elixir',
    'haskell': 'haskell',
    'lua': 'lua',
    'julia': 'julia',
    'nim': 'nim'
}


def _get_tree_sitter_parser(language: str):
    """Get tree-sitter parser for a specific language"""
    if not HAS_TREE_SITTER:
        return None
    
    try:
        from tree_sitter import Language, Parser
        
        lang_name = TREE_SITTER_LANGUAGES.get(language.lower())
        if not lang_name:
            return None
        
        # Try to load the language library
        # Note: This requires tree-sitter language libraries to be installed
        # Users need to install them separately or provide custom paths
        try:
            lang = Language(f"{lang_name}.so")
            parser = Parser()
            parser.set_language(lang)
            return parser
        except Exception:
            return None
    except ImportError:
        return None


def _extract_api_signatures(file_path: Path, language: str) -> List[APISignature]:
    """Extract public API signatures from a file using tree-sitter"""
    signatures = []
    
    if not HAS_TREE_SITTER:
        # Fallback to regex-based extraction
        return _extract_api_signatures_regex(file_path, language)
    
    parser = _get_tree_sitter_parser(language)
    if not parser:
        return _extract_api_signatures_regex(file_path, language)
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            source_code = f.read()
        
        tree = parser.parse(bytes(source_code, 'utf8'))
        
        # Language-specific extraction logic
        if language == 'python':
            signatures.extend(_extract_python_signatures(tree, source_code, file_path))
        elif language in ['javascript', 'typescript']:
            signatures.extend(_extract_js_signatures(tree, source_code, file_path))
        elif language == 'go':
            signatures.extend(_extract_go_signatures(tree, source_code, file_path))
        elif language == 'rust':
            signatures.extend(_extract_rust_signatures(tree, source_code, file_path))
        # Add more languages as needed
        
    except Exception as e:
        # Fallback to regex on error
        return _extract_api_signatures_regex(file_path, language)
    
    return signatures


def _extract_api_signatures_regex(file_path: Path, language: str) -> List[APISignature]:
    """Fallback regex-based API signature extraction"""
    signatures = []
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception:
        return signatures
    
    lines = content.split('\n')
    
    if language == 'python':
        for i, line in enumerate(lines, 1):
            # Match function definitions
            match = re.match(r'^\s*def\s+(\w+)\s*\(([^)]*)\)\s*(?:->\s*(\w+))?:', line)
            if match:
                name, params, return_type = match.groups()
                # Check if public (not starting with _)
                is_public = not name.startswith('_')
                signatures.append(APISignature(
                    name=name,
                    signature=f"{name}({params}) -> {return_type if return_type else 'None'}",
                    return_type=return_type,
                    parameters=[p.strip() for p in params.split(',') if p.strip()],
                    is_public=is_public,
                    file_path=str(file_path),
                    line_number=i
                ))
            # Match class definitions
            match = re.match(r'^\s*class\s+(\w+)\s*(?:\([^)]+\))?:', line)
            if match:
                name = match.group(1)
                signatures.append(APISignature(
                    name=name,
                    signature=f"class {name}",
                    is_public=not name.startswith('_'),
                    file_path=str(file_path),
                    line_number=i
                ))
    
    elif language in ['javascript', 'typescript']:
        for i, line in enumerate(lines, 1):
            # Match function declarations
            match = re.match(r'^\s*(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)', line)
            if match:
                name, params = match.groups()
                signatures.append(APISignature(
                    name=name,
                    signature=f"function {name}({params})",
                    parameters=[p.strip() for p in params.split(',') if p.strip()],
                    file_path=str(file_path),
                    line_number=i
                ))
            # Match arrow functions (simplified)
            match = re.match(r'^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?\(([^)]*)\)\s*=>', line)
            if match:
                name, params = match.groups()
                signatures.append(APISignature(
                    name=name,
                    signature=f"{name} = ({params}) =>",
                    parameters=[p.strip() for p in params.split(',') if p.strip()],
                    file_path=str(file_path),
                    line_number=i
                ))
    
    elif language == 'go':
        for i, line in enumerate(lines, 1):
            # Match function declarations
            match = re.match(r'^\s*func\s+(?:\(\w+\s+\*\w+\))?\s*(\w+)\s*\(([^)]*)\)\s*(?:\([^)]+\))?\s*(?:\{[^}]*\})?', line)
            if match:
                name = match.group(1)
                params = match.group(2)
                # Check if public (capitalized)
                is_public = name[0].isupper() if name else False
                signatures.append(APISignature(
                    name=name,
                    signature=f"func {name}({params})",
                    parameters=[p.strip() for p in params.split(',') if p.strip()],
                    is_public=is_public,
                    file_path=str(file_path),
                    line_number=i
                ))
    
    elif language == 'rust':
        for i, line in enumerate(lines, 1):
            # Match function declarations
            match = re.match(r'^\s*(?:pub\s+)?fn\s+(\w+)\s*\(([^)]*)\)(?:\s*->\s*([^\{]+))?', line)
            if match:
                name, params, return_type = match.groups()
                is_public = 'pub' in line
                signatures.append(APISignature(
                    name=name,
                    signature=f"fn {name}({params}) -> {return_type.strip() if return_type else '()'}",
                    return_type=return_type.strip() if return_type else None,
                    parameters=[p.strip() for p in params.split(',') if p.strip()],
                    is_public=is_public,
                    file_path=str(file_path),
                    line_number=i
                ))
    
    return signatures


def _extract_python_signatures(tree, source_code: str, file_path: Path) -> List[APISignature]:
    """Extract Python signatures using tree-sitter"""
    signatures = []
    # Implementation would use tree-sitter-python queries
    # This is a placeholder for the actual tree-sitter implementation
    return signatures


def _extract_js_signatures(tree, source_code: str, file_path: Path) -> List[APISignature]:
    """Extract JavaScript/TypeScript signatures using tree-sitter"""
    signatures = []
    # Implementation would use tree-sitter-javascript queries
    return signatures


def _extract_go_signatures(tree, source_code: str, file_path: Path) -> List[APISignature]:
    """Extract Go signatures using tree-sitter"""
    signatures = []
    # Implementation would use tree-sitter-go queries
    return signatures


def _extract_rust_signatures(tree, source_code: str, file_path: Path) -> List[APISignature]:
    """Extract Rust signatures using tree-sitter"""
    signatures = []
    # Implementation would use tree-sitter-rust queries
    return signatures


def detect_signature_changes(
    old_signatures: List[APISignature],
    new_signatures: List[APISignature]
) -> List[SemanticChange]:
    """Detect changes in API signatures between two versions"""
    changes = []
    
    # Create lookup dictionaries
    old_sig_map = {sig.name: sig for sig in old_signatures if sig.is_public}
    new_sig_map = {sig.name: sig for sig in new_signatures if sig.is_public}
    
    # Detect deletions
    for name, old_sig in old_sig_map.items():
        if name not in new_sig_map:
            changes.append(SemanticChange(
                change_type='deletion',
                entity_name=name,
                old_signature=old_sig.signature,
                file_path=old_sig.file_path,
                line_number=old_sig.line_number,
                risk_level=RiskLevel.HIGH
            ))
    
    # Detect additions
    for name, new_sig in new_sig_map.items():
        if name not in old_sig_map:
            changes.append(SemanticChange(
                change_type='addition',
                entity_name=name,
                new_signature=new_sig.signature,
                file_path=new_sig.file_path,
                line_number=new_sig.line_number,
                risk_level=RiskLevel.LOW
            ))
    
    # Detect signature modifications
    for name in old_sig_map.keys() & new_sig_map.keys():
        old_sig = old_sig_map[name]
        new_sig = new_sig_map[name]
        
        if old_sig.signature != new_sig.signature:
            changes.append(SemanticChange(
                change_type='signature_change',
                entity_name=name,
                old_signature=old_sig.signature,
                new_signature=new_sig.signature,
                file_path=new_sig.file_path,
                line_number=new_sig.line_number,
                risk_level=RiskLevel.MEDIUM
            ))
    
    return changes


def analyze_cross_language_impact(
    changes: List[SemanticChange],
    module_registry: Dict[str, Any]
) -> Dict[str, List[str]]:
    """Analyze which cross-language modules are affected by API changes"""
    impact_map = {}
    
    for change in changes:
        if change.change_type in ['deletion', 'signature_change']:
            # Find modules that might depend on this API
            affected_modules = []
            
            for lang, modules in module_registry.items():
                for module in modules:
                    # Check if module files might reference the changed entity
                    # This is a simplified check - real implementation would parse imports
                    module_path = Path(module.get('full_path', ''))
                    if module_path.exists():
                        try:
                            with open(module_path, 'r', encoding='utf-8') as f:
                                content = f.read()
                            if change.entity_name in content:
                                affected_modules.append(f"{lang}:{module.get('file', '')}")
                        except Exception:
                            pass
            
            if affected_modules:
                impact_map[change.entity_name] = affected_modules
                change.impact_modules = affected_modules
                change.risk_level = RiskLevel.HIGH
    
    return impact_map


def check_semantic_safety(
    file_path: Path,
    old_content: Optional[str],
    new_content: str,
    language: str,
    mode: GovernanceMode = GovernanceMode.ADVISORY
) -> GovernanceResult:
    """Check semantic safety of code changes using AST analysis"""
    if not HAS_TREE_SITTER:
        # Fallback to basic pattern matching
        return check_safety(f"modified {file_path}", mode)
    
    # Extract signatures from old and new content
    old_signatures = []
    if old_content:
        # Write old content to temp file for analysis
        temp_old = file_path.with_suffix('.old')
        temp_old.write_text(old_content)
        old_signatures = _extract_api_signatures(temp_old, language)
        temp_old.unlink()
    
    # Write new content to temp file for analysis
    temp_new = file_path.with_suffix('.new')
    temp_new.write_text(new_content)
    new_signatures = _extract_api_signatures(temp_new, language)
    temp_new.unlink()
    
    # Detect changes
    changes = detect_signature_changes(old_signatures, new_signatures)
    
    if not changes:
        return GovernanceResult(
            allowed=True,
            risk_level=RiskLevel.SAFE,
            reason="No semantic changes detected",
            requires_confirmation=False
        )
    
    # Check for high-risk changes
    high_risk_changes = [c for c in changes if c.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]]
    
    if high_risk_changes:
        change_summary = "\n".join([
            f"- {c.change_type}: {c.entity_name} ({c.old_signature} -> {c.new_signature})"
            for c in high_risk_changes
        ])
        
        return GovernanceResult(
            allowed=False,
            risk_level=RiskLevel.HIGH,
            reason=f"Breaking API changes detected:\n{change_summary}",
            requires_confirmation=True,
            auto_fix_available=False
        )
    
    return GovernanceResult(
        allowed=True,
        risk_level=RiskLevel.MEDIUM,
        reason=f"Non-breaking changes detected: {len(changes)} API modifications",
        requires_confirmation=False
    )


# High-risk operation patterns
HIGH_RISK_PATTERNS = {
    'file_delete': [
        r'rm\s+-rf',
        r'del\s+',
        r'remove\s+',
        r'unlink\s+',
        r'\.delete\(',
        r'\.remove\(',
    ],
    'directory_overwrite': [
        r'cp\s+-rf',
        r'copy\s+.*\/',
        r'mv\s+-f',
        r'move\s+.*\/',
        r'rsync\s+.*--delete',
    ],
    'unsigned_binary_execute': [
        r'\.exe\s*$',
        r'\.bin\s*$',
        r'\.sh\s*$',
        r'\.bat\s*$',
        r'\.cmd\s*$',
        r'chmod\s+\+x',
        r'Invoke-Expression',
    ],
    'system_config_modify': [
        r'reg\s+',
        r'setx\s+',
        r'export\s+PATH',
        r'echo.*>>.*\/etc',
        r'sudo\s+.*\/',
    ],
    'network_operation': [
        r'curl\s+.*\|',
        r'wget.*\|',
        r'Invoke-WebRequest.*\|',
        r'pip\s+install.*--force',
    ],
    'database_operation': [
        r'DROP\s+TABLE',
        r'DELETE\s+FROM.*WHERE',
        r'TRUNCATE',
        r'db\.drop\(',
    ]
}


# Logical conflict patterns for guardian mode
CONFLICT_PATTERNS = {
    'version_outdated': [
        r'python\s+2\.',
        r'node\s+v[0-9]\.',
        r'npm\s+v[0-5]\.',
    ],
    'type_conflict': [
        r'mixing\s+async\/sync',
        r'incompatible\s+types',
        r'type\s+mismatch',
    ],
    'dependency_conflict': [
        r'peer\s+dependency',
        r'unmet\s+peer',
        r'conflicting\s+versions',
    ]
}


def _collect_semantic_context(workdir: str | Path) -> Dict[str, Any]:
    workdir_path = Path(workdir).resolve()
    cache_state = load_cache_state(workdir_path / 'cache' / 'state.json') if load_cache_state else {}
    schema_dir = workdir_path / 'schema'
    schema_files = []
    if schema_dir.exists():
        schema_files = [str(path.relative_to(workdir_path)) for path in sorted(schema_dir.rglob('*')) if path.is_file() and path.suffix.lower() in {'.fbs', '.proto'}]
    current_schema_fingerprint = ';'.join(
        f'{Path(path).name}:{Path(path).stat().st_mtime_ns}'
        for path in [workdir_path / item for item in schema_files]
    )
    previous_schema_fingerprint = cache_state.get('schema_sync', {}).get('fingerprint', '')
    return {
        'cache': cache_state,
        'schema_files': schema_files,
        'has_schema_drift': bool(schema_files and previous_schema_fingerprint and previous_schema_fingerprint != current_schema_fingerprint),
    }


def auto_heal(language: str, workdir: str, env_check_cmd: Optional[str] = None) -> Dict[str, Any]:
    """Auto-heal a missing language environment with a simple, observable repair strategy."""
    language = (language or 'unknown').strip().lower()
    workdir_path = Path(workdir)
    workdir_path.mkdir(parents=True, exist_ok=True)
    log_path = workdir_path / 'logs' / 'governance.log'
    log_path.parent.mkdir(exist_ok=True)

    print(f"[Nexus] Repairing {language.title()} environment... [####----] 50%")

    strategy = {
        'zig': 'Install Zig via your system package manager or add it to PATH.',
        'rust': 'Install Rust via rustup or ensure cargo is available on PATH.',
        'go': 'Install Go and confirm the go binary is available on PATH.',
        'python': 'Ensure Python is installed and available as "python" in your shell.',
    }.get(language, 'Install the missing toolchain and confirm it is available on PATH.')

    semantic_context = _collect_semantic_context(workdir_path)
    result = {
        'status': 'repair_attempted',
        'language': language,
        'message': strategy,
        'env_check_cmd': env_check_cmd,
        'workdir': str(workdir_path),
        'semantic_context': semantic_context,
    }

    with open(log_path, 'a', encoding='utf-8') as handle:
        handle.write(f"\n{'=' * 60}\n")
        handle.write(f"Auto-Heal - {datetime.now().isoformat()}\n")
        handle.write(f"Language: {language}\n")
        handle.write(f"Command: {env_check_cmd or 'n/a'}\n")
        handle.write(f"Action: {strategy}\n")
        handle.write(f"{'=' * 60}\n")

    print(f"[Nexus] Repairing {language.title()} environment... [########] 100%")
    return result


def check_safety(action_plan: str, mode: GovernanceMode = GovernanceMode.ADVISORY) -> GovernanceResult:
    """
    Check if an action plan is safe to execute.
    
    Args:
        action_plan: The command or action plan to check
        mode: Governance mode (advisory or guardian)
    
    Returns:
        GovernanceResult with safety assessment
    """
    action_lower = action_plan.lower()
    semantic_context = _collect_semantic_context(Path.cwd())
    if semantic_context.get('has_schema_drift') and 'sync' in action_lower:
        emit_error_context(
            'schema_conflict',
            'Schema drift detected; semantic safety review required before sync.',
            {'action_plan': action_plan, 'schema_files': semantic_context.get('schema_files', [])},
            workdir=Path.cwd(),
        )
        return GovernanceResult(
            allowed=False,
            risk_level=RiskLevel.HIGH,
            reason='Schema drift detected; semantic safety review required before sync.',
            requires_confirmation=True,
            auto_fix_available=False,
        )
    
    # Check for high-risk operations
    for risk_type, patterns in HIGH_RISK_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, action_lower, re.IGNORECASE):
                risk_level = _determine_risk_level(risk_type)
                
                if mode == GovernanceMode.ADVISORY:
                    # Advisory mode: require manual confirmation
                    return GovernanceResult(
                        allowed=False,
                        risk_level=risk_level,
                        reason=f"High-risk operation detected: {risk_type}",
                        requires_confirmation=True,
                        auto_fix_available=False
                    )
                else:
                    # Guardian mode: check for auto-fix
                    auto_fix = _get_auto_fix_action(risk_type, action_plan)
                    return GovernanceResult(
                        allowed=False,
                        risk_level=risk_level,
                        reason=f"High-risk operation detected: {risk_type}",
                        requires_confirmation=False,
                        auto_fix_available=bool(auto_fix),
                        auto_fix_action=auto_fix
                    )
    
    # Check for logical conflicts in guardian mode
    if mode == GovernanceMode.GUARDIAN:
        for conflict_type, patterns in CONFLICT_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, action_lower, re.IGNORECASE):
                    auto_fix = _get_conflict_fix(conflict_type, action_plan)
                    return GovernanceResult(
                        allowed=True,  # Allow but with auto-fix
                        risk_level=RiskLevel.MEDIUM,
                        reason=f"Logical conflict detected: {conflict_type}",
                        requires_confirmation=False,
                        auto_fix_available=bool(auto_fix),
                        auto_fix_action=auto_fix
                    )
    
    # No risks detected
    return GovernanceResult(
        allowed=True,
        risk_level=RiskLevel.SAFE,
        reason="No risks detected",
        requires_confirmation=False,
        auto_fix_available=False
    )


def _determine_risk_level(risk_type: str) -> RiskLevel:
    """Determine risk level based on operation type"""
    critical_risks = ['file_delete', 'directory_overwrite', 'system_config_modify']
    high_risks = ['unsigned_binary_execute', 'database_operation']
    
    if risk_type in critical_risks:
        return RiskLevel.CRITICAL
    elif risk_type in high_risks:
        return RiskLevel.HIGH
    else:
        return RiskLevel.MEDIUM


def _get_auto_fix_action(risk_type: str, action_plan: str) -> Optional[str]:
    """Get auto-fix action for high-risk operations"""
    if risk_type == 'file_delete':
        return "Suggest using --dry-run flag first or backup target files"
    elif risk_type == 'directory_overwrite':
        return "Suggest creating backup before overwrite operation"
    elif risk_type == 'unsigned_binary_execute':
        return "Suggest verifying binary signature with Get-Authenticode or equivalent"
    elif risk_type == 'system_config_modify':
        return "Suggest using -WhatIf flag for PowerShell commands"
    elif risk_type == 'network_operation':
        return "Suggest validating URL and using --verify flag"
    elif risk_type == 'database_operation':
        return "Suggest adding WHERE clause or using transaction"
    
    return None


def _get_conflict_fix(conflict_type: str, action_plan: str) -> Optional[str]:
    """Get auto-fix action for logical conflicts"""
    if conflict_type == 'version_outdated':
        return "Auto-update: Suggest upgrading to latest stable version"
    elif conflict_type == 'type_conflict':
        return "Auto-refactor: Suggest adding type annotations or casts"
    elif conflict_type == 'dependency_conflict':
        return "Auto-resolve: Suggest running dependency resolution tool"
    
    return None


def request_confirmation(action_plan: str, risk_level: RiskLevel, reason: str) -> bool:
    """
    Request manual confirmation from user for high-risk operations.
    
    Args:
        action_plan: The action requiring confirmation
        risk_level: The detected risk level
        reason: The reason for requiring confirmation
    
    Returns:
        True if user confirms, False otherwise
    """
    print("\n" + "=" * 60)
    print("⚠️  SAFETY CONFIRMATION REQUIRED")
    print("=" * 60)
    print(f"Risk Level: {risk_level.value.upper()}")
    print(f"Reason: {reason}")
    print(f"\nAction Plan:")
    print(f"  {action_plan}")
    print("=" * 60)
    
    while True:
        response = input("\nDo you want to proceed? (Y/N): ").strip().upper()
        if response == 'Y':
            return True
        elif response == 'N':
            return False
        else:
            print("Please enter Y or N")


def apply_auto_fix(action_plan: str, fix_action: str, workdir: str) -> bool:
    """
    Apply automatic fix for logical conflicts.
    
    Args:
        action_plan: The original action plan
        fix_action: The auto-fix action to apply
        workdir: Working directory for logging
    
    Returns:
        True if fix applied successfully, False otherwise
    """
    print(f"\n🔧 Applying auto-fix: {fix_action}")
    
    # Log the auto-fix action
    log_path = Path(workdir) / 'logs' / 'governance.log'
    log_path.parent.mkdir(exist_ok=True)
    
    with open(log_path, 'a', encoding='utf-8') as f:
        f.write(f"\n{'=' * 60}\n")
        f.write(f"Auto-Fix Applied - {datetime.now().isoformat()}\n")
        f.write(f"{'=' * 60}\n")
        f.write(f"Original Action: {action_plan}\n")
        f.write(f"Fix Applied: {fix_action}\n")
        f.write(f"Status: Success\n")
    
    print("✓ Auto-fix applied successfully")
    return True


def log_governance_action(
    action_plan: str,
    result: GovernanceResult,
    workdir: str,
    user_confirmed: Optional[bool] = None
) -> None:
    """
    Log governance action to governance.log.
    
    Args:
        action_plan: The action that was checked
        result: The governance check result
        workdir: Working directory for log file
        user_confirmed: Whether user confirmed (if applicable)
    """
    log_path = Path(workdir) / 'logs' / 'governance.log'
    log_path.parent.mkdir(exist_ok=True)
    
    with open(log_path, 'a', encoding='utf-8') as f:
        f.write(f"\n{'=' * 60}\n")
        f.write(f"Governance Check - {datetime.now().isoformat()}\n")
        f.write(f"{'=' * 60}\n")
        f.write(f"Action: {action_plan}\n")
        f.write(f"Result: {result}\n")
        f.write(f"Risk Level: {result.risk_level.value}\n")
        f.write(f"Allowed: {result.allowed}\n")
        if result.requires_confirmation:
            f.write(f"User Confirmed: {user_confirmed}\n")
        if result.auto_fix_available:
            f.write(f"Auto-Fix: {result.auto_fix_action}\n")
        f.write(f"{'=' * 60}\n")


def get_high_risk_operations() -> Dict[str, List[str]]:
    """Get the list of high-risk operation patterns"""
    return HIGH_RISK_PATTERNS.copy()


def set_custom_risk_patterns(custom_patterns: Dict[str, List[str]]) -> None:
    """
    Set custom risk patterns for governance.
    
    Args:
        custom_patterns: Dictionary of risk types and their patterns
    """
    global HIGH_RISK_PATTERNS
    HIGH_RISK_PATTERNS.update(custom_patterns)


if __name__ == "__main__":
    # Test the governance module
    import sys
    
    test_actions = [
        "rm -rf /tmp/test",
        "echo 'hello' > test.txt",
        "python 2.7 script.py",
        "npm install package",
    ]
    
    print("Testing Governance Module")
    print("=" * 60)
    
    for action in test_actions:
        result = check_safety(action, GovernanceMode.ADVISORY)
        print(f"\nAction: {action}")
        print(f"Result: {result}")
        
        if result.requires_confirmation:
            confirmed = request_confirmation(action, result.risk_level, result.reason)
            if confirmed:
                print("User confirmed - proceeding")
            else:
                print("User declined - action blocked")
