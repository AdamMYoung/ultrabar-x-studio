from ultrabarx_studio.domain.ports import Clock
from ultrabarx_studio.infrastructure.clock import SystemClock


def test_system_clock_satisfies_port_and_is_timezone_aware():
    clock = SystemClock()
    assert isinstance(clock, Clock)
    assert clock.now().tzinfo is not None
