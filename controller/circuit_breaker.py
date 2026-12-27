"""
AEGIS Circuit Breaker & Safety Guardrail
Prevents remediation flapping, cascading crashes, and infinite retry loops.
Implements a finite state machine: CLOSED, OPEN, and HALF_OPEN.
"""

import time
from enum import Enum
from typing import Dict, Tuple, Any


class CircuitState(str, Enum):
    CLOSED = "CLOSED"          # Normal operation: automated remediations allowed
    OPEN = "OPEN"              # Tripped: threshold breached or cooldown active, actions halted
    HALF_OPEN = "HALF_OPEN"    # Probe state: trial canary action permitted after cooldown expiry


class RemediationCircuitBreaker:
    def __init__(self, max_attempts: int = 3, window_seconds: int = 600, cooldown_seconds: int = 25):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.cooldown_seconds = cooldown_seconds
        # Key: resource_id (e.g. "production-apps/aegis-core")
        self.states: Dict[str, CircuitState] = {}
        self.history: Dict[str, list] = {}
        self.last_action_time: Dict[str, float] = {}
        # Resources with a remediation still running. Duplicate alerts for them are held back.
        self.in_flight: set = set()

    def _prune_window(self, resource_id: str, now: float) -> list:
        attempts = [t for t in self.history.get(resource_id, []) if now - t < self.window_seconds]
        self.history[resource_id] = attempts
        return attempts

    def get_state(self, resource_id: str) -> CircuitState:
        """Determines and updates the current state of the circuit breaker for a given resource."""
        now = time.time()
        attempts = self._prune_window(resource_id, now)
        state = self.states.get(resource_id, CircuitState.CLOSED)
        last_time = self.last_action_time.get(resource_id, 0.0)

        # If window threshold is breached, circuit must be OPEN
        if len(attempts) >= self.max_attempts:
            self.states[resource_id] = CircuitState.OPEN
            return CircuitState.OPEN

        # Transition OPEN -> HALF_OPEN once cooldown expires (and window is not exhausted)
        if state == CircuitState.OPEN and last_time > 0 and (now - last_time) >= self.cooldown_seconds:
            self.states[resource_id] = CircuitState.HALF_OPEN
            return CircuitState.HALF_OPEN

        # If all attempts in window expired while in HALF_OPEN, reset to CLOSED
        if state == CircuitState.HALF_OPEN and len(attempts) == 0:
            self.states[resource_id] = CircuitState.CLOSED
            return CircuitState.CLOSED

        return state

    def can_remediate(self, resource_id: str) -> Tuple[bool, str]:
        """Checks if a remediation action is safe to execute."""
        if resource_id in self.in_flight:
            return False, f"REMEDIATION_IN_PROGRESS: A remediation for {resource_id} is already running"
        now = time.time()
        state = self.get_state(resource_id)
        last_time = self.last_action_time.get(resource_id, 0.0)
        time_since_last = now - last_time

        # Cooldown always applies after a remediation, even if a successful canary just closed the circuit.
        if state != CircuitState.OPEN and last_time > 0 and time_since_last < self.cooldown_seconds:
            remaining = round(max(0.0, self.cooldown_seconds - time_since_last), 1)
            return False, f"COOLDOWN_ACTIVE: Must wait {remaining}s before retrying {resource_id} (State: {state.value})"

        if state == CircuitState.OPEN:
            attempts = len(self.history.get(resource_id, []))
            if attempts >= self.max_attempts:
                return False, (
                    f"CIRCUIT_TRIPPED: Exceeded {self.max_attempts} attempts within {self.window_seconds}s. "
                    f"Circuit is OPEN. Escalating to human on-call."
                )
            remaining = round(max(0.0, self.cooldown_seconds - time_since_last), 1)
            return False, f"COOLDOWN_ACTIVE: Must wait {remaining}s before retrying {resource_id} (State: OPEN)"

        if state == CircuitState.HALF_OPEN:
            return True, "HALF_OPEN_CANARY_PERMITTED"

        return True, "SAFE"

    def begin(self, resource_id: str):
        """Marks a remediation as running so duplicate alerts cannot start a second one."""
        self.in_flight.add(resource_id)

    def end(self, resource_id: str):
        """Marks the remediation as finished (call from a finally block)."""
        self.in_flight.discard(resource_id)

    def record_attempt(self, resource_id: str):
        """Records a remediation attempt (succeeded or failed) and enters cooldown (OPEN)."""
        now = time.time()
        if resource_id not in self.history:
            self.history[resource_id] = []
        self.history[resource_id].append(now)
        self.last_action_time[resource_id] = now
        # Entering cooldown immediately after an attempt; stays OPEN until cooldown expires or window trips
        if self.states.get(resource_id, CircuitState.CLOSED) != CircuitState.HALF_OPEN:
            self.states[resource_id] = CircuitState.OPEN

    def record_outcome(self, resource_id: str, succeeded: bool):
        """Transitions state based on remediation/canary verification outcome."""
        current_state = self.states.get(resource_id, CircuitState.CLOSED)
        attempts = self._prune_window(resource_id, time.time())

        if current_state == CircuitState.HALF_OPEN:
            if succeeded:
                # Successful canary probe closes the circuit and resets attempt window
                self.states[resource_id] = CircuitState.CLOSED
                self.history[resource_id] = []
            else:
                # Failed canary probe re-opens the circuit
                self.states[resource_id] = CircuitState.OPEN
            return

        if len(attempts) >= self.max_attempts or not succeeded:
            self.states[resource_id] = CircuitState.OPEN

    def get_status_payload(self, resource_id: str = "production-apps/aegis-core") -> Dict[str, Any]:
        """Returns structured status payload for observability & debugging."""
        state = self.get_state(resource_id)
        attempts = len(self.history.get(resource_id, []))
        last_time = self.last_action_time.get(resource_id, 0.0)
        return {
            "resource": resource_id,
            "state": state.value,
            "attempts_in_window": attempts,
            "max_attempts": self.max_attempts,
            "window_seconds": self.window_seconds,
            "cooldown_seconds": self.cooldown_seconds,
            "last_action_timestamp": last_time,
            "seconds_since_last_action": round(time.time() - last_time, 1) if last_time > 0 else None,
        }
