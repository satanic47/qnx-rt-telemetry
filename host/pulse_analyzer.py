"""Host-side telemetry analyzer for QNX-Pulse JSONL frames."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class TelemetryStats:
    count: int
    missed_count: int
    miss_rate_pct: float
    p50_jitter_ns: float
    p95_jitter_ns: float
    p99_jitter_ns: float
    max_abs_jitter_ns: int
    determinism_grade: str


def parse_jsonl_frames(lines: Iterable[str]) -> list[dict]:
    frames: list[dict] = []
    for raw in lines:
        text = raw.strip()
        if not text:
            continue
        obj = json.loads(text)
        if "jitter_ns" not in obj or "period_us" not in obj:
            raise ValueError(f"Malformed telemetry frame: {text}")
        frames.append(obj)
    return frames


def _percentile(sorted_vals: list[int], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return float(sorted_vals[lo])
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def analyze_frames(frames: list[dict]) -> TelemetryStats:
    if not frames:
        return TelemetryStats(
            count=0,
            missed_count=0,
            miss_rate_pct=0.0,
            p50_jitter_ns=0.0,
            p95_jitter_ns=0.0,
            p99_jitter_ns=0.0,
            max_abs_jitter_ns=0,
            determinism_grade="NO_DATA",
        )

    abs_jitters = sorted(abs(int(f["jitter_ns"])) for f in frames)
    missed = sum(1 for f in frames if int(f.get("missed", 0)) > 0)
    count = len(frames)
    miss_rate = round((missed / count) * 100.0, 2)
    p99 = round(_percentile(abs_jitters, 99.0), 1)

    if missed == 0 and p99 < 25_000:
        grade = "A+ DETERMINISTIC"
    elif miss_rate < 1.0 and p99 < 100_000:
        grade = "B ACCEPTABLE"
    else:
        grade = "C JITTER_WARNING"

    return TelemetryStats(
        count=count,
        missed_count=missed,
        miss_rate_pct=miss_rate,
        p50_jitter_ns=round(_percentile(abs_jitters, 50.0), 1),
        p95_jitter_ns=round(_percentile(abs_jitters, 95.0), 1),
        p99_jitter_ns=p99,
        max_abs_jitter_ns=abs_jitters[-1],
        determinism_grade=grade,
    )


def generate_sample_trace(count: int = 120, period_us: int = 1000) -> list[dict]:
    """Generate realistic QNX 8.0 microkernel trace frames for host preview."""
    frames = []
    base_ts = 1_000_000_000
    for seq in range(1, count + 1):
        jitter = ((seq * 137) % 9400) - 2100
        if seq % 45 == 0:
            jitter = 18_400
        frames.append(
            {
                "seq": seq,
                "ts_ns": base_ts + seq * period_us * 1000 + jitter,
                "jitter_ns": jitter,
                "period_us": period_us,
                "missed": 0,
                "task": "motor_ctrl",
            }
        )
    return frames
