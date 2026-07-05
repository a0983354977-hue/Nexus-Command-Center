#!/usr/bin/env python3
"""
Nexus State Manager - Stateless Agent Isolation
This module provides state management for ensuring agents are stateless and can switch projects cleanly.
"""

import json
import threading
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime
from dataclasses import dataclass, field, asdict
from hashlib import sha256


@dataclass
class AgentState:
    """State for a single language agent"""
    language: str
    version: str
    last_scan: str
    detected_modules: List[str] = field(default_factory=list)
    dependencies: Dict[str, str] = field(default_factory=dict)
    environment_status: str = "unknown"  # unknown, valid, invalid, healing
    last_heal: Optional[str] = None
    api_signatures: Dict[str, str] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProjectState:
    """State for a project"""
    project_path: str
    project_hash: str
    last_updated: str
    agents: Dict[str, AgentState] = field(default_factory=dict)
    global_settings: Dict[str, Any] = field(default_factory=dict)
    scan_history: List[Dict[str, Any]] = field(default_factory=list)
    healing_history: List[Dict[str, Any]] = field(default_factory=list)


class StateManager:
    """
    Manages state for stateless agent isolation.
    All state is stored in profiles/state.json to ensure agents can be switched cleanly.
    """
    
    def __init__(self, workdir: Path):
        self.workdir = workdir
        self.state_file = workdir / 'profiles' / 'state.json'
        self.state_file.parent.mkdir(exist_ok=True)
        self.lock = threading.Lock()
        self.current_state: Optional[ProjectState] = None
        self._load_state()
    
    def _load_state(self) -> None:
        """Load state from file"""
        with self.lock:
            if self.state_file.exists():
                try:
                    with open(self.state_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    
                    # Convert to ProjectState
                    self.current_state = ProjectState(
                        project_path=data.get('project_path', str(self.workdir)),
                        project_hash=data.get('project_hash', ''),
                        last_updated=data.get('last_updated', datetime.now().isoformat()),
                        global_settings=data.get('global_settings', {}),
                        scan_history=data.get('scan_history', []),
                        healing_history=data.get('healing_history', [])
                    )
                    
                    # Load agent states
                    agents_data = data.get('agents', {})
                    for lang, agent_data in agents_data.items():
                        self.current_state.agents[lang] = AgentState(**agent_data)
                
                except (json.JSONDecodeError, TypeError) as e:
                    print(f"Failed to load state, creating new: {e}")
                    self._create_new_state()
            else:
                self._create_new_state()
    
    def _create_new_state(self) -> None:
        """Create a new state for the current project"""
        project_hash = self._compute_project_hash()
        
        self.current_state = ProjectState(
            project_path=str(self.workdir),
            project_hash=project_hash,
            last_updated=datetime.now().isoformat()
        )
        
        self._save_state()
    
    def _compute_project_hash(self) -> str:
        """Compute a hash of the project for change detection"""
        try:
            # Hash key files to detect project changes
            key_files = []
            for pattern in ['package.json', 'pyproject.toml', 'go.mod', 'Cargo.toml', 'build.zig']:
                matches = list(self.workdir.rglob(pattern))
                key_files.extend(matches)
            
            hash_input = str(self.workdir)
            for file_path in sorted(key_files):
                if file_path.is_file():
                    hash_input += str(file_path) + str(file_path.stat().st_mtime)
            
            return sha256(hash_input.encode()).hexdigest()[:16]
        
        except Exception:
            return sha256(str(self.workdir).encode()).hexdigest()[:16]
    
    def _save_state(self) -> None:
        """Save state to file"""
        with self.lock:
            if self.current_state:
                self.current_state.last_updated = datetime.now().isoformat()
                
                # Convert to dict
                state_dict = {
                    'project_path': self.current_state.project_path,
                    'project_hash': self.current_state.project_hash,
                    'last_updated': self.current_state.last_updated,
                    'global_settings': self.current_state.global_settings,
                    'scan_history': self.current_state.scan_history,
                    'healing_history': self.current_state.healing_history,
                    'agents': {
                        lang: asdict(agent_state)
                        for lang, agent_state in self.current_state.agents.items()
                    }
                }
                
                with open(self.state_file, 'w', encoding='utf-8') as f:
                    json.dump(state_dict, f, indent=2, default=str)
    
    def get_agent_state(self, language: str) -> Optional[AgentState]:
        """Get state for a specific language agent"""
        with self.lock:
            return self.current_state.agents.get(language)
    
    def set_agent_state(self, language: str, state: AgentState) -> None:
        """Set state for a specific language agent"""
        with self.lock:
            self.current_state.agents[language] = state
            self._save_state()
    
    def update_agent_state(self, language: str, **updates) -> None:
        """Update specific fields of an agent's state"""
        with self.lock:
            if language not in self.current_state.agents:
                self.current_state.agents[language] = AgentState(
                    language=language,
                    version="unknown",
                    last_scan=datetime.now().isoformat()
                )
            
            agent_state = self.current_state.agents[language]
            for key, value in updates.items():
                if hasattr(agent_state, key):
                    setattr(agent_state, key, value)
            
            self._save_state()
    
    def record_scan(self, scan_result: Dict[str, Any]) -> None:
        """Record a scan result in history"""
        with self.lock:
            scan_entry = {
                'timestamp': datetime.now().isoformat(),
                'result': scan_result
            }
            
            self.current_state.scan_history.append(scan_entry)
            
            # Keep only last 100 scans
            if len(self.current_state.scan_history) > 100:
                self.current_state.scan_history = self.current_state.scan_history[-100:]
            
            self._save_state()
    
    def record_healing(self, healing_result: Dict[str, Any]) -> None:
        """Record a healing result in history"""
        with self.lock:
            healing_entry = {
                'timestamp': datetime.now().isoformat(),
                'result': healing_result
            }
            
            self.current_state.healing_history.append(healing_entry)
            
            # Keep only last 50 healings
            if len(self.current_state.healing_history) > 50:
                self.current_state.healing_history = self.current_state.healing_history[-50:]
            
            self._save_state()
    
    def get_global_setting(self, key: str, default: Any = None) -> Any:
        """Get a global setting"""
        with self.lock:
            return self.current_state.global_settings.get(key, default)
    
    def set_global_setting(self, key: str, value: Any) -> None:
        """Set a global setting"""
        with self.lock:
            self.current_state.global_settings[key] = value
            self._save_state()
    
    def clear_agent_state(self, language: str) -> None:
        """Clear state for a specific agent"""
        with self.lock:
            if language in self.current_state.agents:
                del self.current_state.agents[language]
                self._save_state()
    
    def clear_all_agent_states(self) -> None:
        """Clear all agent states (for project switching)"""
        with self.lock:
            self.current_state.agents.clear()
            self.current_state.scan_history.clear()
            self.current_state.healing_history.clear()
            self.current_state.project_hash = self._compute_project_hash()
            self._save_state()
    
    def check_project_changed(self) -> bool:
        """Check if the project has changed since last state save"""
        with self.lock:
            current_hash = self._compute_project_hash()
            return current_hash != self.current_state.project_hash
    
    def get_state_summary(self) -> Dict[str, Any]:
        """Get a summary of the current state"""
        with self.lock:
            return {
                'project_path': self.current_state.project_path,
                'project_hash': self.current_state.project_hash,
                'last_updated': self.current_state.last_updated,
                'agents_count': len(self.current_state.agents),
                'agents': {
                    lang: {
                        'version': state.version,
                        'environment_status': state.environment_status,
                        'module_count': len(state.detected_modules)
                    }
                    for lang, state in self.current_state.agents.items()
                },
                'scan_count': len(self.current_state.scan_history),
                'healing_count': len(self.current_state.healing_history)
            }
    
    def export_state(self, export_path: Path) -> bool:
        """Export state to a file"""
        try:
            with self.lock:
                with open(export_path, 'w', encoding='utf-8') as f:
                    json.dump(asdict(self.current_state), f, indent=2, default=str)
            return True
        except Exception as e:
            print(f"Failed to export state: {e}")
            return False
    
    def import_state(self, import_path: Path) -> bool:
        """Import state from a file"""
        try:
            with open(import_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            with self.lock:
                self.current_state = ProjectState(
                    project_path=data.get('project_path', str(self.workdir)),
                    project_hash=data.get('project_hash', ''),
                    last_updated=data.get('last_updated', datetime.now().isoformat()),
                    global_settings=data.get('global_settings', {}),
                    scan_history=data.get('scan_history', []),
                    healing_history=data.get('healing_history', [])
                )
                
                agents_data = data.get('agents', {})
                for lang, agent_data in agents_data.items():
                    self.current_state.agents[lang] = AgentState(**agent_data)
                
                self._save_state()
            
            return True
        except Exception as e:
            print(f"Failed to import state: {e}")
            return False


class StatelessAgent:
    """
    Base class for stateless language agents.
    All state is managed through StateManager.
    """
    
    def __init__(self, language: str, state_manager: StateManager):
        self.language = language
        self.state_manager = state_manager
        self._load_agent_state()
    
    def _load_agent_state(self) -> None:
        """Load agent state from state manager"""
        state = self.state_manager.get_agent_state(self.language)
        if state:
            self.state = state
        else:
            self.state = AgentState(
                language=self.language,
                version="unknown",
                last_scan=datetime.now().isoformat()
            )
            self.state_manager.set_agent_state(self.language, self.state)
    
    def save_state(self) -> None:
        """Save current agent state"""
        self.state_manager.set_agent_state(self.language, self.state)
    
    def update_environment_status(self, status: str) -> None:
        """Update environment status"""
        self.state.environment_status = status
        self.state.last_scan = datetime.now().isoformat()
        self.save_state()
    
    def add_detected_module(self, module: str) -> None:
        """Add a detected module"""
        if module not in self.state.detected_modules:
            self.state.detected_modules.append(module)
            self.save_state()
    
    def update_dependency(self, name: str, version: str) -> None:
        """Update a dependency"""
        self.state.dependencies[name] = version
        self.save_state()
    
    def update_api_signature(self, api_name: str, signature: str) -> None:
        """Update an API signature"""
        self.state.api_signatures[api_name] = signature
        self.save_state()
    
    def clear_state(self) -> None:
        """Clear agent state (for project switching)"""
        self.state_manager.clear_agent_state(self.language)
        self._load_agent_state()


if __name__ == "__main__":
    # Test the state manager
    import sys
    
    test_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    
    manager = StateManager(test_dir)
    
    # Test agent state
    manager.update_agent_state(
        'python',
        version='3.9',
        environment_status='valid',
        detected_modules=['requests', 'numpy']
    )
    
    # Record scan
    manager.record_scan({
        'modules_found': 2,
        'scan_duration': 1.5
    })
    
    # Get summary
    summary = manager.get_state_summary()
    print("State Summary:")
    print(json.dumps(summary, indent=2))
