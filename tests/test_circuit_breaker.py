import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "controller")))

from circuit_breaker import RemediationCircuitBreaker, CircuitState  # noqa: E402


def test_circuit_breaker_initial_state():
    cb = RemediationCircuitBreaker(max_attempts=3, window_seconds=600, cooldown_seconds=2)
    res = "production-apps/aegis-core"
    assert cb.get_state(res) == CircuitState.CLOSED
    can_proceed, reason = cb.can_remediate(res)
    assert can_proceed is True
    assert reason == "SAFE"


def test_circuit_breaker_cooldown_rejection():
    cb = RemediationCircuitBreaker(max_attempts=3, window_seconds=600, cooldown_seconds=5)
    res = "production-apps/aegis-core"
    cb.record_attempt(res)
    assert cb.get_state(res) == CircuitState.OPEN
    can_proceed, reason = cb.can_remediate(res)
    assert can_proceed is False
    assert "COOLDOWN_ACTIVE" in reason


def test_circuit_breaker_max_attempts_trip():
    cb = RemediationCircuitBreaker(max_attempts=3, window_seconds=600, cooldown_seconds=0)
    res = "production-apps/aegis-core"
    cb.record_attempt(res)
    cb.record_attempt(res)
    cb.record_attempt(res)
    can_proceed, reason = cb.can_remediate(res)
    assert can_proceed is False
    assert "CIRCUIT_TRIPPED" in reason


def test_circuit_breaker_status_payload():
    cb = RemediationCircuitBreaker(max_attempts=3, window_seconds=600, cooldown_seconds=25)
    payload = cb.get_status_payload("production-apps/aegis-core")
    assert payload["resource"] == "production-apps/aegis-core"
    assert payload["state"] == "CLOSED"
    assert payload["max_attempts"] == 3
    assert payload["window_seconds"] == 600


def test_circuit_breaker_half_open_canary_transitions():
    cb = RemediationCircuitBreaker(max_attempts=3, window_seconds=600, cooldown_seconds=0)
    res = "production-apps/aegis-core"

    # Initial attempt enters cooldown -> immediately HALF_OPEN since cooldown_seconds=0
    cb.record_attempt(res)
    assert cb.get_state(res) == CircuitState.HALF_OPEN
    can_proceed, reason = cb.can_remediate(res)
    assert can_proceed is True
    assert reason == "HALF_OPEN_CANARY_PERMITTED"

    # Failed canary moves HALF_OPEN -> OPEN
    cb.record_outcome(res, succeeded=False)
    assert cb.states[res] == CircuitState.OPEN

    # Successful canary moves HALF_OPEN -> CLOSED and resets history
    assert cb.get_state(res) == CircuitState.HALF_OPEN
    cb.record_outcome(res, succeeded=True)
    assert cb.get_state(res) == CircuitState.CLOSED
    assert len(cb.history[res]) == 0


def test_in_flight_guard_blocks_duplicate_remediation():
    cb = RemediationCircuitBreaker(max_attempts=3, window_seconds=600, cooldown_seconds=25)
    res = "production-apps/aegis-core"
    assert cb.can_remediate(res)[0] is True
    cb.begin(res)
    can_proceed, reason = cb.can_remediate(res)
    assert can_proceed is False
    assert "REMEDIATION_IN_PROGRESS" in reason
    cb.end(res)
    assert "REMEDIATION_IN_PROGRESS" not in cb.can_remediate(res)[1]


def test_half_open_allows_only_one_canary_at_a_time():
    cb = RemediationCircuitBreaker(max_attempts=3, window_seconds=600, cooldown_seconds=0)
    res = "production-apps/aegis-core"
    cb.states[res] = CircuitState.HALF_OPEN
    assert cb.can_remediate(res)[0] is True
    cb.begin(res)
    cb.record_attempt(res)
    # A duplicate alert arriving while the canary is still running must be held back.
    assert cb.can_remediate(res)[0] is False


def test_successful_canary_does_not_skip_cooldown():
    cb = RemediationCircuitBreaker(max_attempts=3, window_seconds=600, cooldown_seconds=25)
    res = "production-apps/aegis-core"
    # Stale OPEN state: the last action was long ago and nobody queried the breaker since.
    cb.states[res] = CircuitState.OPEN
    cb.last_action_time[res] = time.time() - 700
    assert cb.can_remediate(res) == (True, "HALF_OPEN_CANARY_PERMITTED")
    cb.begin(res)
    cb.record_attempt(res)
    cb.record_outcome(res, succeeded=True)
    cb.end(res)
    # The canary closed the circuit, but a second alert right after the action must still wait for the cooldown.
    assert cb.get_state(res) == CircuitState.CLOSED
    can_proceed, reason = cb.can_remediate(res)
    assert can_proceed is False
    assert "COOLDOWN_ACTIVE" in reason
