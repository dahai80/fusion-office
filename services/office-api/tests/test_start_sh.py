from __future__ import annotations

import socket
import subprocess
from pathlib import Path

START_SH = Path(__file__).resolve().parents[1] / "start.sh"

REGISTRY_OURS = """services:
  fusion-office-api:
    port: {ours}
  fusion-design:
    port: {theirs}
"""


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def run_check_port(port: int, registry: str | None) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin",
        "FUSION_OFFICE_API_PORT": str(port),
    }
    if registry is None:
        env["FUSION_OFFICE_PORT_REGISTRY"] = "/nonexistent/port-registry.yaml"
    else:
        registry_path = START_SH.parent / ".run" / f"test-registry-{port}.yaml"
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        registry_path.write_text(registry)
        env["FUSION_OFFICE_PORT_REGISTRY"] = str(registry_path)
    return subprocess.run(
        ["bash", str(START_SH), "check-port"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_check_port_allows_own_registered_port() -> None:
    ours, theirs = free_port(), free_port()
    registry = REGISTRY_OURS.format(ours=ours, theirs=theirs)
    result = run_check_port(ours, registry)
    assert result.returncode == 0, result.stderr


def test_check_port_allows_unregistered_port() -> None:
    result = run_check_port(free_port(), None)
    assert result.returncode == 0, result.stderr


def test_check_port_refuses_foreign_registered_port() -> None:
    # Issue #152: a stale office-api launch on 11493 (fusion-design's port)
    # blocked fusion-design startup; the guard must refuse the bind.
    ours, theirs = free_port(), free_port()
    registry = REGISTRY_OURS.format(ours=ours, theirs=theirs)
    result = run_check_port(theirs, registry)
    assert result.returncode == 1
    assert "fusion-design" in result.stderr


def test_check_port_refuses_busy_port() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        probe.listen(1)
        busy_port = probe.getsockname()[1]
        result = run_check_port(busy_port, None)
    assert result.returncode == 1
    assert "already held" in result.stderr
