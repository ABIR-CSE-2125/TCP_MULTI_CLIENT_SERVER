# TCP Multi-Server Integration Test Runner

This test framework uses the already-built server executable and the existing
`config/server.conf`. It does not run `make` or `run.sh`.

## Files expected in the project root

```text
build/tcp_server.exe
config/server.conf
tests/run_tests.py
tests/test_suite.py
```

Copy the supplied `tests/` directory into the TCP project root. The runner
expects `NUM_THREAD=<positive integer>` in `config/server.conf` and currently
tests the server at `127.0.0.1:8080`.

## Run

From the TCP project root:

```bash
python3 tests/run_tests.py
```

List available cases:

```bash
python3 tests/run_tests.py --list
```

Run only cases whose names contain a substring:

```bash
python3 tests/run_tests.py --only disconnect
```

## Output

Each test case gets a fresh server process. The runner captures server output
and Python unittest output in a separate log file. A CSV report is generated
for the complete run.

```text
logs/test_runs/YYYY-MM-DD_HH-MM/
reports/test_report_YYYY-MM-DD_HH-MM.csv
```

If a run directory already exists for the same minute, `_01`, `_02`, etc. is
appended to avoid overwriting earlier results.

## Server test arguments

- `--test-worker-failure` for the combined worker-failure and recovery test.
- `--test-accept-econnaborted` for accept recovery after `ECONNABORTED`.
- `--test-accept-fatal` for the expected non-zero fatal accept exit test.

The fatal accept test passes only if the server exits with a non-zero status
within the configured startup timeout.
