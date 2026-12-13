# QNX-Pulse — Real-Time Microkernel Telemetry & Jitter Profiler for QNX SDP 8.0

**Track:** Developer Tooling & Host Tools (Bonus: Best Use of QNX-Specific Technologies)

QNX-Pulse is a deterministic, lightweight telemetry resource manager (`/dev/qnxpulse`) and host-side jitter profiler built for **QNX Software Development Platform (SDP) 8.0** (x86_64 QEMU & Raspberry Pi 5 aarch64).

## Architecture

1. **QNX Target Resource Manager (`src/qnxpulse_resmgr.c`)**
   - Registers `/dev/qnxpulse` via QNX Neutrino `dispatch_create()`, `resmgr_attach()`, and `iofunc_attr_init()`.
   - Measures real-time loop period jitter with `clock_gettime(CLOCK_MONOTONIC)` and records lock-free ring-buffer samples (`latency_ns`, `period_ns`, `deadline_missed`).
   - Supports native QNX `MsgSend` / `MsgReceive` / `MsgReply` IPC for ultra-low-overhead telemetry producers (`src/qnxpulse_probe.c`).
2. **Host-Side Telemetry Analyzer & Web Dashboard (`host/pulse_analyzer.py`, `host/pulse_server.py`)**
   - Streams or ingests CSV/JSONL frames from `/dev/qnxpulse` over SSH/TCP or local capture.
   - Computes **p50, p95, p99, max jitter (ns)**, **deadline miss rate (%)**, and **determinism grade**.
   - Serves a live zero-dependency web dashboard (`http://127.0.0.1:8780`).

## Build on QNX SDP 8.0 (QEMU x86_64 or Raspberry Pi 5 aarch64)

```bash
source ~/qnx800/qnxsdp-env.sh
make qnx-x86_64     # for QEMU x86_64
# or:
make qnx-aarch64    # for Raspberry Pi 5
```

Run on target:
```bash
./build/qnxpulse_resmgr &
./build/qnxpulse_probe --period-us 1000 --samples 2000
cat /dev/qnxpulse > /tmp/pulse_trace.jsonl
```

## Run Host Analyzer & Dashboard (Any OS with Python 3.10+)

```bash
python host/pulse_server.py --port 8780
```

Run automated tests:
```bash
python -m unittest discover -s tests -v
```
