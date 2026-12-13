import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host"))

from pulse_analyzer import analyze_frames, generate_sample_trace, parse_jsonl_frames


class PulseAnalyzerTests(unittest.TestCase):
    def test_parse_and_analyze_deterministic_trace(self):
        lines = [
            '{"seq":1,"ts_ns":1000000,"jitter_ns":1200,"period_us":1000,"missed":0,"task":"motor"}',
            '{"seq":2,"ts_ns":2000000,"jitter_ns":-800,"period_us":1000,"missed":0,"task":"motor"}',
            '{"seq":3,"ts_ns":3000000,"jitter_ns":4500,"period_us":1000,"missed":0,"task":"motor"}',
        ]
        frames = parse_jsonl_frames(lines)
        stats = analyze_frames(frames)
        self.assertEqual(stats.count, 3)
        self.assertEqual(stats.missed_count, 0)
        self.assertEqual(stats.max_abs_jitter_ns, 4500)
        self.assertEqual(stats.determinism_grade, "A+ DETERMINISTIC")

    def test_sample_trace_has_expected_count(self):
        frames = generate_sample_trace(count=50)
        stats = analyze_frames(frames)
        self.assertEqual(stats.count, 50)
        self.assertEqual(stats.determinism_grade, "A+ DETERMINISTIC")

    def test_empty_frames_returns_no_data(self):
        stats = analyze_frames([])
        self.assertEqual(stats.count, 0)
        self.assertEqual(stats.determinism_grade, "NO_DATA")


if __name__ == "__main__":
    unittest.main()
