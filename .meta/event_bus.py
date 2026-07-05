#!/usr/bin/env python3
"""
Nexus Event Bus - Inter-Process Communication (IPC) Mechanism
This module provides a lightweight event bus for cross-process communication between system components.
"""

import json
import socket
import threading
import queue
import time
from pathlib import Path
from typing import Dict, List, Callable, Optional, Any
from datetime import datetime
from dataclasses import dataclass, asdict


@dataclass
class Event:
    """Represents a system event"""
    event_type: str
    source: str
    timestamp: str
    data: Dict[str, Any]
    event_id: str = ""


class EventBus:
    """
    Lightweight event bus for IPC using Unix Domain Sockets (Linux/Mac) or Named Pipes (Windows).
    Falls back to file-based communication if sockets are not available.
    """
    
    def __init__(self, workdir: Path, use_sockets: bool = True):
        self.workdir = workdir
        self.use_sockets = use_sockets
        self.subscribers: Dict[str, List[Callable]] = {}
        self.event_queue = queue.Queue()
        self.running = False
        self.event_log = workdir / 'logs' / 'event_bus.log'
        self.event_log.parent.mkdir(exist_ok=True)
        
        # Socket/pipe configuration
        self.socket_path = workdir / '.meta' / 'event_bus.sock'
        self.pipe_name = r'\\.\pipe\nexus_event_bus'  # Windows named pipe
        
        # State file for persistence
        self.state_file = workdir / 'profiles' / 'state.json'
    
    def subscribe(self, event_type: str, callback: Callable[[Event], None]) -> None:
        """Subscribe to specific event types"""
        if event_type not in self.subscribers:
            self.subscribers[event_type] = []
        self.subscribers[event_type].append(callback)
    
    def unsubscribe(self, event_type: str, callback: Callable[[Event], None]) -> None:
        """Unsubscribe from event types"""
        if event_type in self.subscribers:
            self.subscribers[event_type].remove(callback)
            if not self.subscribers[event_type]:
                del self.subscribers[event_type]
    
    def publish(self, event_type: str, source: str, data: Dict[str, Any]) -> str:
        """
        Publish an event to the bus.
        
        Returns the event ID.
        """
        event_id = f"{int(time.time() * 1000)}_{source}"
        event = Event(
            event_type=event_type,
            source=source,
            timestamp=datetime.now().isoformat(),
            data=data,
            event_id=event_id
        )
        
        # Add to queue
        self.event_queue.put(event)
        
        # Log event
        self._log_event(event)
        
        # Notify subscribers
        self._notify_subscribers(event)
        
        return event_id
    
    def _notify_subscribers(self, event: Event) -> None:
        """Notify all subscribers of the event"""
        if event.event_type in self.subscribers:
            for callback in self.subscribers[event.event_type]:
                try:
                    callback(event)
                except Exception as e:
                    self._log_error(f"Subscriber error: {e}")
    
    def _log_event(self, event: Event) -> None:
        """Log event to event bus log"""
        try:
            with open(self.event_log, 'a', encoding='utf-8') as f:
                f.write(json.dumps(asdict(event)) + '\n')
        except Exception as e:
            print(f"Failed to log event: {e}")
    
    def _log_error(self, message: str) -> None:
        """Log error to event bus log"""
        try:
            with open(self.event_log, 'a', encoding='utf-8') as f:
                f.write(f"ERROR: {message}\n")
        except Exception:
            pass
    
    def start(self) -> None:
        """Start the event bus processing loop"""
        self.running = True
        self.process_thread = threading.Thread(target=self._process_events, daemon=True)
        self.process_thread.start()
    
    def stop(self) -> None:
        """Stop the event bus processing loop"""
        self.running = False
        if hasattr(self, 'process_thread'):
            self.process_thread.join(timeout=5)
    
    def _process_events(self) -> None:
        """Process events from the queue"""
        while self.running:
            try:
                event = self.event_queue.get(timeout=1)
                self._notify_subscribers(event)
            except queue.Empty:
                continue
            except Exception as e:
                self._log_error(f"Event processing error: {e}")
    
    def get_events(self, event_type: Optional[str] = None, limit: int = 100) -> List[Event]:
        """
        Retrieve events from the log.
        
        Args:
            event_type: Filter by event type (None for all)
            limit: Maximum number of events to retrieve
        
        Returns:
            List of events
        """
        events = []
        
        if not self.event_log.exists():
            return events
        
        try:
            with open(self.event_log, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            # Process in reverse order (newest first)
            for line in reversed(lines[-limit:]):
                try:
                    event_data = json.loads(line.strip())
                    event = Event(**event_data)
                    
                    if event_type is None or event.event_type == event_type:
                        events.append(event)
                except (json.JSONDecodeError, TypeError):
                    continue
        
        except Exception as e:
            self._log_error(f"Failed to retrieve events: {e}")
        
        return events
    
    def clear_events(self, older_than_hours: int = 24) -> int:
        """
        Clear old events from the log.
        
        Returns the number of events removed.
        """
        if not self.event_log.exists():
            return 0
        
        removed = 0
        cutoff_time = datetime.now().timestamp() - (older_than_hours * 3600)
        
        try:
            with open(self.event_log, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            filtered_lines = []
            for line in lines:
                try:
                    event_data = json.loads(line.strip())
                    event_time = datetime.fromisoformat(event_data['timestamp']).timestamp()
                    
                    if event_time >= cutoff_time:
                        filtered_lines.append(line)
                    else:
                        removed += 1
                except (json.JSONDecodeError, TypeError, KeyError):
                    filtered_lines.append(line)
            
            with open(self.event_log, 'w', encoding='utf-8') as f:
                f.writelines(filtered_lines)
        
        except Exception as e:
            self._log_error(f"Failed to clear events: {e}")
        
        return removed


class IPCClient:
    """
    Client for connecting to the event bus via IPC.
    """
    
    def __init__(self, workdir: Path):
        self.workdir = workdir
        self.socket_path = workdir / '.meta' / 'event_bus.sock'
        self.pipe_name = r'\\.\pipe\nexus_event_bus'
        self.connected = False
    
    def send_event(self, event: Event) -> bool:
        """
        Send an event via IPC.
        
        Returns True if successful, False otherwise.
        """
        try:
            event_data = json.dumps(asdict(event))
            
            # Try socket-based IPC first
            if self._try_socket_send(event_data):
                return True
            
            # Fallback to file-based IPC
            return self._try_file_send(event_data)
        
        except Exception as e:
            print(f"IPC send failed: {e}")
            return False
    
    def _try_socket_send(self, data: str) -> bool:
        """Try to send via Unix Domain Socket or Named Pipe"""
        try:
            if os.name == 'nt':  # Windows
                # Windows named pipe
                with open(self.pipe_name, 'w') as pipe:
                    pipe.write(data + '\n')
                return True
            else:
                # Unix domain socket
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.connect(str(self.socket_path))
                sock.sendall((data + '\n').encode('utf-8'))
                sock.close()
                return True
        except Exception:
            return False
    
    def _try_file_send(self, data: str) -> bool:
        """Fallback to file-based IPC"""
        try:
            ipc_dir = self.workdir / '.meta' / 'ipc'
            ipc_dir.mkdir(exist_ok=True)
            
            timestamp = int(time.time() * 1000)
            ipc_file = ipc_dir /	f"event_{timestamp}.json"
            
            with open(ipc_file, 'w') as f:
                f.write(data)
            
            return True
        except Exception:
            return False
    
    def receive_events(self, callback: Callable[[Event], None]) -> None:
        """
        Start receiving events via IPC.
        
        This method blocks and calls the callback for each received event.
        """
        try:
            if os.name == 'nt':  # Windows
                self._receive_pipe(callback)
            else:
                self._receive_socket(callback)
        except Exception as e:
            print(f"IPC receive failed: {e}")
    
    def _receive_socket(self, callback: Callable[[Event], None]) -> None:
        """Receive via Unix Domain Socket"""
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.connect(str(self.socket_path))
        
        buffer = ""
        while True:
            data = sock.recv(4096).decode('utf-8')
            if not data:
                break
            
            buffer += data
            while '\n' in buffer:
                line, buffer = buffer.split('\n', 1)
                try:
                    event_data = json.loads(line)
                    event = Event(**event_data)
                    callback(event)
                except (json.JSONDecodeError, TypeError):
                    continue
    
    def _receive_pipe(self, callback: Callable[[Event], None]) -> None:
        """Receive via Windows Named Pipe"""
        with open(self.pipe_name, 'r') as pipe:
            for line in pipe:
                try:
                    event_data = json.loads(line.strip())
                    event = Event(**event_data)
                    callback(event)
                except (json.JSONDecodeError, TypeError):
                    continue


# Standard event types
EVENT_TYPES = {
    'FILE_MODIFIED': 'File was modified',
    'FILE_CREATED': 'File was created',
    'FILE_DELETED': 'File was deleted',
    'API_CHANGED': 'API signature changed',
    'DEPENDENCY_MISSING': 'Dependency missing detected',
    'ENVIRONMENT_HEALED': 'Environment auto-healed',
    'GOVERNANCE_CHECK': 'Governance check performed',
    'SCAN_COMPLETE': 'Environment scan completed',
    'DAEMON_STARTED': 'Daemon process started',
    'DAEMON_STOPPED': 'Daemon process stopped'
}


if __name__ == "__main__":
    # Test the event bus
    import sys
    import os
    
    test_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    
    bus = EventBus(test_dir)
    bus.start()
    
    # Publish test events
    bus.publish('FILE_MODIFIED', 'test_source', {'file': 'test.py', 'changes': 'added function'})
    bus.publish('SCAN_COMPLETE', 'scanner', {'modules_found': 5})
    
    # Retrieve events
    events = bus.get_events(limit=10)
    print(f"Retrieved {len(events)} events")
    for event in events:
        print(f"  {event.event_type}: {event.source}")
    
    bus.stop()
