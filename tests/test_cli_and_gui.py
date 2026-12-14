"""End-to-end CLI execution and headless PySide6 GUI smoke tests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


class TestCLIAndGUI(unittest.TestCase):
    def test_cli_list_voices(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "main.py"), "--list-voices"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("zh-CN-YunxiNeural", proc.stdout)
        self.assertIn("zh-HK-WanLungNeural", proc.stdout)
        self.assertIn("12", proc.stdout)

    def test_cli_end_to_end_chapter_synthesis(self) -> None:
        with tempfile.TemporaryDirectory(prefix="zhidu_cli_") as tmp:
            out_wav = Path(tmp) / "demo_cli.wav"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(PROJECT_ROOT / "main.py"),
                    "--cli",
                    str(PROJECT_ROOT / "samples" / "sample_chapter.txt"),
                    "--out",
                    str(out_wav),
                    "--mode",
                    "mock",
                    "--no-cache",
                ],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertTrue(out_wav.is_file())
            timeline_file = out_wav.with_suffix(".timeline.json")
            self.assertTrue(timeline_file.is_file())

            with wave.open(str(out_wav), "rb") as wf:
                self.assertEqual(wf.getframerate(), 24000)
                self.assertGreater(wf.getnframes(), 0)

            timeline = json.loads(timeline_file.read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(timeline["segments"]), 15)

    def test_pyside6_gui_offscreen_smoke(self) -> None:
        """Instantiate MainWindow under QT_QPA_PLATFORM=offscreen and verify analysis UI."""
        smoke_code = r"""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / "src"))

from PySide6.QtWidgets import QApplication
from zhidu.ui.main_window import MainWindow

app = QApplication([])
win = MainWindow()
res = win.analyze_chapter()
assert res is not None, "AnalysisResult should not be None"
assert win.segment_table.rowCount() == len(res.segments)
assert win.cast_table.rowCount() >= 5
assert win.voice_table.rowCount() == 12

# Verify manual character voice override updates segment table cleanly
win.override_character_voice("苏晴", "zh-TW-HsiaoChenNeural")
su_segs = [s for s in win.get_analysis_result().segments if s.speaker == "苏晴"]
assert su_segs and all(s.voice_id == "zh-TW-HsiaoChenNeural" for s in su_segs)

win.close()
app.quit()
print("GUI_SMOKE_OK", len(res.segments), win.cast_table.rowCount(), win.voice_table.rowCount())
"""
        env = dict(os.environ)
        env["QT_QPA_PLATFORM"] = "offscreen"
        proc = subprocess.run(
            [sys.executable, "-c", smoke_code],
            cwd=str(PROJECT_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
        self.assertIn("GUI_SMOKE_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
