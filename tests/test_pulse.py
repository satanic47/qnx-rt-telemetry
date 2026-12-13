import json
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host"))

from pulse_analyzer import (
    _percentile,
    analyze_frames,
    generate_sample_trace,
    parse_jsonl_frames,
)
from pulse_server import make_handler


class PulseAnalyzerUnitTests(unittest.TestCase):
    def test_01_empty_frames_returns_no_data(self):
        stats = analyze_frames([])
        self.assertEqual(stats.count, 0)
        self.assertEqual(stats.missed_count, 0)
        self.assertEqual(stats.miss_rate_pct, 0.0)
        self.assertEqual(stats.determinism_grade, "NO_DATA")

    def test_02_parse_ignores_blank_lines(self):
        frames = parse_jsonl_frames([
            "",
            "   ",
            '{"seq":1,"ts_ns":10,"jitter_ns":500,"period_us":1000,"missed":0,"task":"t1"}',
            "\n",
        ])
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["task"], "t1")

    def test_03_parse_rejects_missing_jitter_ns(self):
        with self.assertRaises(ValueError):
            parse_jsonl_frames(['{"seq":1,"period_us":1000}'])

    def test_04_parse_rejects_missing_period_us(self):
        with self.assertRaises(ValueError):
            parse_jsonl_frames(['{"seq":1,"jitter_ns":100}'])

    def test_05_parse_rejects_invalid_json(self):
        with self.assertRaises(json.JSONDecodeError):
            parse_jsonl_frames(["{not-valid-json"])

    def test_06_negative_jitter_uses_absolute_value(self):
        frames = [
            {"jitter_ns": -12000, "period_us": 1000, "missed": 0},
            {"jitter_ns": 3000, "period_us": 1000, "missed": 0},
        ]
        stats = analyze_frames(frames)
        self.assertEqual(stats.max_abs_jitter_ns, 12000)

    def test_07_single_frame_percentiles_equal_value(self):
        stats = analyze_frames([{"jitter_ns": 4200, "period_us": 1000, "missed": 0}])
        self.assertEqual(stats.p50_jitter_ns, 4200.0)
        self.assertEqual(stats.p95_jitter_ns, 4200.0)
        self.assertEqual(stats.p99_jitter_ns, 4200.0)

    def test_08_percentile_empty_list_returns_zero(self):
        self.assertEqual(_percentile([], 99.0), 0.0)

    def test_09_percentile_interpolates_linearly(self):
        self.assertEqual(_percentile([100, 200], 50.0), 150.0)

    def test_10_grade_a_plus_deterministic(self):
        frames = [{"jitter_ns": 5000, "period_us": 1000, "missed": 0} for _ in range(20)]
        stats = analyze_frames(frames)
        self.assertEqual(stats.determinism_grade, "A+ DETERMINISTIC")

    def test_11_grade_b_acceptable_when_p99_between_25k_and_100k(self):
        frames = [{"jitter_ns": 40000, "period_us": 1000, "missed": 0} for _ in range(20)]
        stats = analyze_frames(frames)
        self.assertEqual(stats.determinism_grade, "B ACCEPTABLE")

    def test_12_grade_c_when_p99_exceeds_100k(self):
        frames = [{"jitter_ns": 150000, "period_us": 1000, "missed": 0} for _ in range(20)]
        stats = analyze_frames(frames)
        self.assertEqual(stats.determinism_grade, "C JITTER_WARNING")

    def test_13_grade_b_with_low_miss_rate(self):
        frames = [{"jitter_ns": 1000, "period_us": 1000, "missed": 0} for _ in range(199)]
        frames.append({"jitter_ns": 5000, "period_us": 1000, "missed": 1})
        stats = analyze_frames(frames)
        self.assertEqual(stats.missed_count, 1)
        self.assertEqual(stats.miss_rate_pct, 0.5)
        self.assertEqual(stats.determinism_grade, "B ACCEPTABLE")

    def test_14_grade_c_when_miss_rate_at_or_above_one_percent(self):
        frames = [{"jitter_ns": 1000, "period_us": 1000, "missed": 0} for _ in range(99)]
        frames.append({"jitter_ns": 5000, "period_us": 1000, "missed": 1})
        stats = analyze_frames(frames)
        self.assertEqual(stats.miss_rate_pct, 1.0)
        self.assertEqual(stats.determinism_grade, "C JITTER_WARNING")

    def test_15_generate_sample_trace_custom_count_and_period(self):
        frames = generate_sample_trace(count=15, period_us=500)
        self.assertEqual(len(frames), 15)
        self.assertTrue(all(f["period_us"] == 500 for f in frames))

    def test_16_generate_sample_trace_timestamps_increase(self):
        frames = generate_sample_trace(count=30, period_us=1000)
        self.assertEqual(frames[0]["seq"], 1)
        self.assertEqual(frames[-1]["seq"], 30)
        self.assertGreater(frames[-1]["ts_ns"], frames[0]["ts_ns"])

    def test_17_generate_sample_trace_grades_deterministic(self):
        stats = analyze_frames(generate_sample_trace(count=120))
        self.assertEqual(stats.determinism_grade, "A+ DETERMINISTIC")


class PulseServerIntegrationTests(unittest.TestCase):
    def _run_server(self, trace_path=None):
        srv = HTTPServer(("127.0.0.1", 0), make_handler(trace_path))
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        return srv, port

    def _get(self, port, path):
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read().decode("utf-8")
        conn.close()
        return resp.status, body

    def test_18_http_root_serves_html_dashboard(self):
        srv, port = self._run_server()
        try:
            status, html = self._get(port, "/")
            self.assertEqual(status, 200)
            self.assertIn("QNX-Pulse", html)
            self.assertIn("/dev/qnxpulse", html)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_19_http_api_telemetry_returns_sample_json(self):
        srv, port = self._run_server()
        try:
            status, body = self._get(port, "/api/telemetry")
            self.assertEqual(status, 200)
            data = json.loads(body)
            self.assertEqual(data["stats"]["count"], 120)
            self.assertEqual(len(data["frames"]), 120)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_20_http_api_telemetry_reads_custom_trace_file(self):
        with TemporaryDirectory() as tmp:
            trace = Path(tmp) / "trace.jsonl"
            trace.write_text(
                '{"seq":1,"ts_ns":1,"jitter_ns":900,"period_us":250,"missed":0,"task":"imu"}\n'
                '{"seq":2,"ts_ns":2,"jitter_ns":1100,"period_us":250,"missed":0,"task":"imu"}\n',
                encoding="utf-8",
            )
            srv, port = self._run_server(trace)
            try:
                status, body = self._get(port, "/api/telemetry")
                self.assertEqual(status, 200)
                data = json.loads(body)
                self.assertEqual(data["stats"]["count"], 2)
                self.assertEqual(data["frames"][0]["task"], "imu")
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
