import tempfile
import unittest
from pathlib import Path

from drawtrace import EVENT, TRACE_HEADER
from runtime_report import summarize_trace


class RuntimeReportTests(unittest.TestCase):
    def test_trace(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "graphics.draw"
            self.assertFalse(summarize_trace(path)["available"])
            records = [(10, 2, 5), (20, 9, 2), (30, 2, 8), (40, 9, 3), (50, 3, 1)]
            path.write_bytes(TRACE_HEADER + b"".join(EVENT.pack(t,k,n,0,0,0,0)
                             for t,k,n in records) + b"x")
            result = summarize_trace(path)
            self.assertEqual(result["events"], 5)
            self.assertEqual(result["completed_frames"], 2)
            self.assertEqual(result["unfinished_calls"], 1)
            self.assertEqual(result["trailing_bytes"], 1)
            self.assertEqual(result["methods"]["drect"]["total_ns"], 13)
            self.assertEqual(result["frame_interval_ns"]["max"], 20)
            self.assertEqual(result["frame_draw_ns"]["max"], 11)
            self.assertEqual(result["frame_draw_ns"]["median"], 9)
            path.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                summarize_trace(path)


if __name__ == "__main__":
    unittest.main()
