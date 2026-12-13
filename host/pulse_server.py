"""Zero-dependency HTTP dashboard for QNX-Pulse telemetry traces."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from pulse_analyzer import analyze_frames, generate_sample_trace, parse_jsonl_frames

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>QNX-Pulse Real-Time Telemetry Dashboard</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 0; background: #0f172a; color: #f8fafc; }
    .wrap { max-width: 980px; margin: 0 auto; padding: 24px; }
    h1 { margin: 0 0 6px; font-size: 26px; }
    .sub { color: #94a3b8; margin: 0 0 24px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 24px; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 16px; }
    .lbl { font-size: 13px; color: #94a3b8; display: block; margin-bottom: 4px; }
    .val { font-size: 24px; font-weight: 700; }
    .grade { color: #2dd4bf; }
    table { width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 10px; overflow: hidden; }
    th, td { text-align: left; padding: 10px 14px; border-bottom: 1px solid #334155; font-size: 14px; }
    th { color: #94a3b8; }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>QNX-Pulse · Microkernel Telemetry &amp; Jitter Profiler</h1>
    <p class="sub">Ingests /dev/qnxpulse JSONL frames from QNX SDP 8.0 (QEMU x86_64 or Raspberry Pi 5)</p>
    <div id="kpis" class="grid"></div>
    <table>
      <thead><tr><th>Seq</th><th>Task</th><th>Period (us)</th><th>Jitter (ns)</th><th>Missed</th></tr></thead>
      <tbody id="rows"></tbody>
    </table>
  </div>
  <script>
    fetch('/api/telemetry').then(r => r.json()).then(data => {
      const s = data.stats;
      document.getElementById('kpis').innerHTML = `
        <div class="card"><span class="lbl">Grade</span><span class="val grade">${s.determinism_grade}</span></div>
        <div class="card"><span class="lbl">Samples</span><span class="val">${s.count}</span></div>
        <div class="card"><span class="lbl">p99 Jitter</span><span class="val">${s.p99_jitter_ns} ns</span></div>
        <div class="card"><span class="lbl">Max |Jitter|</span><span class="val">${s.max_abs_jitter_ns} ns</span></div>
        <div class="card"><span class="lbl">Deadline Misses</span><span class="val">${s.missed_count} (${s.miss_rate_pct}%)</span></div>
      `;
      document.getElementById('rows').innerHTML = data.frames.slice(0, 15).map(f =>
        `<tr><td>${f.seq}</td><td>${f.task}</td><td>${f.period_us}</td><td>${f.jitter_ns}</td><td>${f.missed}</td></tr>`
      ).join('');
    });
  </script>
</body>
</html>
"""


def make_handler(trace_path: Path | None):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/telemetry":
                if trace_path and trace_path.exists():
                    frames = parse_jsonl_frames(trace_path.read_text(encoding="utf-8").splitlines())
                else:
                    frames = generate_sample_trace()
                payload = json.dumps({"stats": asdict(analyze_frames(frames)), "frames": frames}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(payload)
                return

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(DASHBOARD_HTML.encode("utf-8"))

        def log_message(self, format, *args):
            return

    return Handler


def main():
    parser = argparse.ArgumentParser(description="QNX-Pulse Host Dashboard")
    parser.add_argument("--port", type=int, default=8780)
    parser.add_argument("--trace", type=Path, default=None)
    args = parser.parse_args()
    server = HTTPServer(("127.0.0.1", args.port), make_handler(args.trace))
    print(f"QNX-Pulse dashboard listening at http://127.0.0.1:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
