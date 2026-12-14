#!/usr/bin/env python3
"""Build-free integration test runner for the TCP multi-client server.

Each TestSpec gets a fresh server process. The runner waits for readiness,
executes one unittest method (or verifies an expected fatal exit), stops the
server, and waits 15 seconds before starting the next testcase.
"""

import argparse
import csv
import os
import re
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_DIR = Path(__file__).resolve().parent
PRODUCTION_EXECUTABLE = ROOT / "build" / "tcp_server.exe"
VALIDATION_EXECUTABLE = ROOT / "build" / "tcp_validation.exe"
CONFIG_FILE = ROOT / "config" / "server.conf"
LOG_ROOT = ROOT / "logs" / "test_runs"
REPORT_ROOT = ROOT / "reports"

READY_MARKER = "Server is listening..."
STARTUP_TIMEOUT = 12.0
SHUTDOWN_TIMEOUT = 6.0
INTER_TEST_DELAY = 3.0


@dataclass(frozen=True)
class TestSpec:
    name: str
    unittest_id: str | None
    purpose: str
    expected: str
    executable: str = "validation"
    server_args: tuple[str, ...] = ()
    expects_fatal_exit: bool = False


TESTS = [
    # Production queue / normal server behaviour.
    TestSpec(
        "basic_echo",
        "tests.test_suite.TestBasicConnection.test_echo",
        "Verify a basic TCP client receives its original payload.",
        "The server returns the exact payload.",
    ),
    TestSpec(
        "active_disconnect",
        "tests.test_suite.TestDisconnectHandling.test_active_client_disconnects_during_receive",
        "Disconnect an active client and verify worker reuse.",
        "Remaining clients and a replacement client receive correct echoes.",
    ),
    TestSpec(
        "queued_disconnect",
        "tests.test_suite.TestDisconnectHandling.test_queued_client_disconnects_before_worker_assignment",
        "Disconnect a client while it is waiting in the thread-pool queue.",
        "Live queued clients are served and the disconnected client is cleaned up.",
    ),
    TestSpec(
        "connection_reset",
        "tests.test_suite.TestTcpErrors.test_client_reset_after_successful_echo",
        "Perform normal communication and then close with TCP RST.",
        "The server processes the reset and terminates the connection cleanly.",
    ),
    TestSpec(
        "broken_pipe_after_reset",
        "tests.test_suite.TestTcpErrors.test_server_send_after_client_reset",
        "Reset the client immediately after sending data.",
        "The server survives the abrupt client reset.",
    ),
    TestSpec(
        "thread_pool_stress",
        "tests.test_suite.TestThreadPool.test_more_clients_than_workers",
        "Serve more simultaneous clients than there are workers.",
        "Every accepted client receives its own uncorrupted echo.",
    ),
    TestSpec(
        "bounded_queue_overload",
        "tests.test_suite.TestThreadPool.test_bounded_queue_rejects_excess_clients",
        "Occupy all workers, fill the bounded queue, and exceed its capacity.",
        "The first workers and queued clients are served; excess clients receive rejection byte 0x01.",
    ),

    # Validation-only fault injection. Every case gets a fresh validation server.
    TestSpec(
        "worker_failure_after_dequeue",
        "tests.test_suite.TestWorkerFailure.test_failure_after_dequeue_disconnects_client",
        "Inject an exception after a worker dequeues a client.",
        "The affected client is disconnected and the server process does not crash.",
        executable="validation",
        server_args=("--test-worker-failure=after-dequeue",),
    ),
    TestSpec(
        "worker_failure_after_active_registration",
        "tests.test_suite.TestWorkerFailure.test_failure_after_active_registration_disconnects_client",
        "Inject an exception after active-client registration.",
        "The affected client is disconnected and active-client cleanup runs.",
        executable="validation",
        server_args=("--test-worker-failure=after-active-registration",),
    ),
    TestSpec(
        "worker_failure_before_queue_insertion",
        "tests.test_suite.TestWorkerFailure.test_failure_before_queue_insertion_rejects_client",
        "Inject an exception before ownership transfers into the queue.",
        "The client is rejected, and the server remains running.",
        executable="validation",
        server_args=("--test-worker-failure=before-queue-insertion",),
    ),
    TestSpec(
        "worker_failure_after_queue_insertion",
        "tests.test_suite.TestWorkerFailure.test_failure_after_queue_insertion_still_serves_client",
        "Inject an exception after successful queue insertion.",
        "The committed client remains queued and receives its echo.",
        executable="validation",
        server_args=("--test-worker-failure=after-queue-insertion",),
    ),
    TestSpec(
        "queue_allocation_failure",
        "tests.test_suite.TestQueueAllocationFailure.test_bad_alloc_rejects_one_client_and_preserves_resources",
        "Trigger a real std::bad_alloc from the validation queue allocator.",
        "The failed insertion is rejected, other clients are served, and FD/thread counts return to baseline.",
        executable="validation",
        server_args=("--test-worker-failure=queue-allocation-failure",),
    ),
    TestSpec(
        "accept_econnaborted_recovery",
        "tests.test_suite.TestAcceptErrors.test_server_continues_after_econnaborted",
        "Inject ECONNABORTED in accept() and verify a later connection succeeds.",
        "The server remains available and echoes a subsequent connection.",
        executable="validation",
        server_args=("--test-accept-econnaborted",),
    ),
    TestSpec(
        "accept_fatal_exit",
        None,
        "Inject a fatal accept error and verify the server exits unsuccessfully.",
        "The validation server exits within the timeout with a non-zero status.",
        executable="validation",
        server_args=("--test-accept-fatal",),
        expects_fatal_exit=True,
    ),
]


def read_config_integer(config_path: Path, key: str, default: int | None = None) -> int:
    if not config_path.is_file():
        raise FileNotFoundError(f"Server configuration not found: {config_path}")

    text = config_path.read_text(encoding="utf-8", errors="replace")
    match = re.search(
        rf"^\s*{re.escape(key)}\s*=\s*(\d+)\s*(?:#.*)?$",
        text,
        re.MULTILINE | re.IGNORECASE,
    )
    if not match:
        if default is not None:
            return default
        raise ValueError(f"Could not find {key}=<positive integer> in {config_path}")

    value = int(match.group(1))
    if value < 1:
        raise ValueError(f"{key} must be at least 1")
    return value


def make_run_directory() -> tuple[Path, str]:
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    LOG_ROOT.mkdir(parents=True, exist_ok=True)
    REPORT_ROOT.mkdir(parents=True, exist_ok=True)

    candidate = LOG_ROOT / stamp
    suffix = 1
    while candidate.exists():
        candidate = LOG_ROOT / f"{stamp}_{suffix:02d}"
        suffix += 1

    candidate.mkdir(parents=True)
    return candidate, candidate.name


def append_log(path: Path, message: str) -> None:
    with path.open("a", encoding="utf-8") as stream:
        stream.write(message.rstrip("\n") + "\n")
        stream.flush()


def shutil_which(command: str) -> str | None:
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(directory) / command
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def executable_for(spec: TestSpec) -> Path:
    return VALIDATION_EXECUTABLE if spec.executable == "validation" else PRODUCTION_EXECUTABLE


def server_command(spec: TestSpec) -> list[str]:
    command = [str(executable_for(spec)), *spec.server_args]
    stdbuf = shutil_which("stdbuf")
    if stdbuf:
        command = [stdbuf, "-oL", "-eL", *command]
    return command


def wait_for_server_ready(
    process: subprocess.Popen,
    log_path: Path,
    timeout: float,
) -> tuple[bool, str]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return False, f"Server exited during startup with code {process.returncode}"
        try:
            content = log_path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            content = ""
        if READY_MARKER in content:
            return True, "Server readiness marker observed."
        time.sleep(0.05)
    return False, f"Server did not report readiness within {timeout:.1f} seconds"


def stop_server(process: subprocess.Popen, log_path: Path) -> str:
    if process.poll() is not None:
        return f"Server had already exited (code {process.returncode})."

    append_log(log_path, "\n===== RUNNER: requesting graceful server shutdown (SIGINT) =====")
    try:
        process.send_signal(signal.SIGINT)
        process.wait(timeout=SHUTDOWN_TIMEOUT)
        return f"Server stopped after SIGINT (exit code {process.returncode})."
    except subprocess.TimeoutExpired:
        append_log(log_path, "===== RUNNER: SIGINT timeout; sending terminate =====")
        process.terminate()
        try:
            process.wait(timeout=3)
            return f"Server required SIGTERM (exit code {process.returncode})."
        except subprocess.TimeoutExpired:
            append_log(log_path, "===== RUNNER: terminate timeout; sending kill =====")
            process.kill()
            process.wait(timeout=3)
            return f"Server required SIGKILL (exit code {process.returncode})."


def run_one(
    spec: TestSpec,
    run_dir: Path,
    worker_count: int,
    queue_capacity: int,
) -> dict:
    log_path = run_dir / f"{spec.name}.log"
    pid_path = run_dir / f"{spec.name}.server.pid"
    started_at = time.monotonic()
    start_clock = datetime.now().isoformat(timespec="seconds")
    status = "FAIL"
    actual = ""
    remarks = ""
    server = None

    append_log(log_path, f"===== TEST: {spec.name} =====")
    append_log(log_path, f"Started: {start_clock}")
    append_log(log_path, f"Purpose: {spec.purpose}")
    append_log(log_path, f"Expected: {spec.expected}")
    append_log(log_path, f"Server command: {' '.join(server_command(spec))}")

    env = os.environ.copy()
    env.update({
        "TCP_TEST_HOST": "127.0.0.1",
        "TCP_TEST_PORT": "8080",
        "TCP_TEST_WORKER_COUNT": str(worker_count),
        "TCP_TEST_QUEUE_CAPACITY": str(queue_capacity),
        "TCP_TEST_SERVER_LOG": str(log_path),
        "TCP_TEST_SERVER_PID_FILE": str(pid_path),
    })

    try:
        executable = executable_for(spec)
        if not executable.is_file() or not os.access(executable, os.X_OK):
            raise FileNotFoundError(f"Executable missing or not executable: {executable}")

        with log_path.open("a", encoding="utf-8", buffering=1) as server_output:
            server = subprocess.Popen(
                server_command(spec),
                cwd=ROOT,
                stdout=server_output,
                stderr=subprocess.STDOUT,
                env=env,
            )

        pid_path.write_text(str(server.pid), encoding="ascii")

        if spec.expects_fatal_exit:
            try:
                exit_code = server.wait(timeout=STARTUP_TIMEOUT)
            except subprocess.TimeoutExpired:
                actual = f"Server did not exit within {STARTUP_TIMEOUT:.1f} seconds."
            else:
                if exit_code != 0:
                    status = "PASS"
                    actual = f"Server exited as expected with non-zero status {exit_code}."
                else:
                    actual = "Server exited with status 0; a non-zero status was expected."
        else:
            ready, ready_message = wait_for_server_ready(server, log_path, STARTUP_TIMEOUT)
            append_log(log_path, f"===== RUNNER: {ready_message} =====")

            if not ready:
                actual = ready_message
                remarks = "Unittest was not run because the server failed to start."
            else:
                append_log(log_path, "===== RUNNER: starting Python unittest =====")
                result = subprocess.run(
                    [sys.executable, "-m", "unittest", spec.unittest_id, "-v"],
                    cwd=ROOT,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    check=False,
                )

                append_log(log_path, "===== PYTHON UNITTEST OUTPUT =====")
                with log_path.open("a", encoding="utf-8") as test_output:
                    test_output.write(result.stdout or "")
                    if result.stdout and not result.stdout.endswith("\n"):
                        test_output.write("\n")

                server_exit_during_test = server.poll()
                if result.returncode == 0 and server_exit_during_test is None:
                    status = "PASS"
                    actual = "Python unittest passed; server remained running during the test."
                elif result.returncode != 0:
                    actual = f"Python unittest failed with exit code {result.returncode}."
                else:
                    actual = (
                        "Server exited unexpectedly during test "
                        f"with code {server_exit_during_test}."
                    )

    except Exception as error:
        actual = f"Runner error: {type(error).__name__}: {error}"

    finally:
        if server is not None:
            remarks = stop_server(server, log_path)
        append_log(log_path, f"===== RESULT: {status} =====")
        append_log(log_path, f"Actual: {actual}")
        if remarks:
            append_log(log_path, f"Remarks: {remarks}")

    return {
        "test_name": spec.name,
        "purpose": spec.purpose,
        "expected_result": spec.expected,
        "actual_result": actual,
        "status": status,
        "duration_seconds": f"{time.monotonic() - started_at:.3f}",
        "remarks": remarks,
        "log_file": str(log_path.relative_to(ROOT)),
    }


def write_csv_report(rows: list[dict], run_name: str) -> Path:
    report_path = REPORT_ROOT / f"test_report_{run_name}.csv"
    fieldnames = [
        "test_name",
        "purpose",
        "expected_result",
        "actual_result",
        "status",
        "duration_seconds",
        "remarks",
        "log_file",
    ]
    with report_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return report_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Run TCP server integration tests")
    parser.add_argument(
        "--only",
        help="Run tests whose names contain this substring (case-insensitive)",
    )
    parser.add_argument("--list", action="store_true", help="List test cases and exit")
    parser.add_argument(
        "--delay",
        type=float,
        default=INTER_TEST_DELAY,
        help=f"Seconds to wait between testcases (default: {INTER_TEST_DELAY:g})",
    )
    args = parser.parse_args()

    if args.delay < 0:
        parser.error("--delay cannot be negative")

    if args.list:
        for test in TESTS:
            print(f"{test.name:42} [{test.executable}] {test.purpose}")
        return 0

    for executable in (PRODUCTION_EXECUTABLE, VALIDATION_EXECUTABLE):
        if not executable.is_file() or not os.access(executable, os.X_OK):
            print(f"ERROR: required executable missing or not executable: {executable}", file=sys.stderr)
            return 2

    try:
        worker_count = read_config_integer(CONFIG_FILE, "NUM_THREAD")
        queue_capacity = read_config_integer(CONFIG_FILE, "max_pending_clients", default=5)
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    selected = TESTS
    if args.only:
        selected = [test for test in TESTS if args.only.lower() in test.name.lower()]
        if not selected:
            print(f"No test names matched {args.only!r}", file=sys.stderr)
            return 2

    run_dir, run_name = make_run_directory()
    print(f"Production executable: {PRODUCTION_EXECUTABLE}")
    print(f"Validation executable: {VALIDATION_EXECUTABLE}")
    print(f"Configuration:         {CONFIG_FILE}")
    print(f"Workers:               {worker_count}")
    print(f"Queue capacity:        {queue_capacity}")
    print(f"Inter-test delay:      {args.delay:g} seconds")
    print(f"Logs:                  {run_dir}")
    print()

    rows = []
    for index, spec in enumerate(selected, start=1):
        print(f"[{index}/{len(selected)}] {spec.name} ...", end=" ", flush=True)
        row = run_one(spec, run_dir, worker_count, queue_capacity)
        rows.append(row)
        print(row["status"])

        if index < len(selected):
            print(
                f"Waiting {args.delay:g} seconds before the next testcase...",
                flush=True,
            )
            time.sleep(args.delay)

    report_path = write_csv_report(rows, run_name)
    passed = sum(row["status"] == "PASS" for row in rows)
    failed = len(rows) - passed

    print("\n========== TEST SUMMARY ==========")
    print(f"Total:  {len(rows)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"CSV:    {report_path}")
    print(f"Logs:   {run_dir}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
