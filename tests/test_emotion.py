"""Tests for the 7-class Chinese emotion analyzer and adaptive prosody controls."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from zhidu.core.emotion import EmotionAnalyzer, EmotionType


class TestEmotionAnalyzer(unittest.TestCase):
    def setUp(self) -> None:
        self.analyzer = EmotionAnalyzer()

    def test_all_seven_emotions_classified_with_distinct_prosody(self) -> None:
        cases = {
            EmotionType.NEUTRAL: ("今日微风和煦，众人沿着青石路缓缓前行。", ""),
            EmotionType.HAPPY: ("太好了！哈哈，我们终于成功赢下这一局啦！", "欣喜道"),
            EmotionType.ANGRY: ("混账东西！竟敢背叛师门，今日休想活着离开！", "怒喝道"),
            EmotionType.SAD: ("对不起……我没能护住家人，眼泪再也止不住了……", "哽咽道"),
            EmotionType.TENSE: ("别动！暗处有杀气逼近，小心前方埋伏！", "压低声音道"),
            EmotionType.SURPRISED: ("什么？！失踪十年的玉佩怎么可能在这里？！", "失声惊呼"),
            EmotionType.GENTLE: ("别怕，有我在身边陪伴，安心歇息吧。", "轻声安慰道"),
        }

        prosody_tuples: set[tuple[str, str, int]] = set()

        for expected_emotion, (text, cue) in cases.items():
            res = self.analyzer.analyze(text, cue=cue, is_dialogue=True)
            self.assertEqual(
                res.emotion,
                expected_emotion,
                msg=f"Expected {expected_emotion}, got {res.emotion} (signals={res.signals})",
            )
            self.assertTrue(res.rate.endswith("%"))
            self.assertTrue(res.pitch.endswith("Hz"))
            self.assertGreaterEqual(res.rate_percent, -18)
            self.assertLessEqual(res.rate_percent, 22)
            self.assertGreaterEqual(res.pitch_hz, -12)
            self.assertLessEqual(res.pitch_hz, 14)
            self.assertGreaterEqual(res.pause_ms, 180)
            self.assertLessEqual(res.pause_ms, 650)
            prosody_tuples.add((res.rate, res.pitch, res.pause_ms))

        # Every single one of the 7 emotions produces a distinct prosody profile
        self.assertEqual(len(prosody_tuples), 7)

    def test_prosody_directional_sanity(self) -> None:
        angry = self.analyzer.analyze("放肆！滚出去！", cue="咆哮道")
        sad = self.analyzer.analyze("可惜……再也见不到了……", cue="哽咽道")
        surprised = self.analyzer.analyze("怎么可能？！", cue="惊呼道")

        self.assertGreater(angry.rate_percent, 0)
        self.assertLess(sad.rate_percent, 0)
        self.assertLess(sad.pitch_hz, 0)
        self.assertGreater(sad.pause_ms, angry.pause_ms)
        self.assertGreater(surprised.pitch_hz, 6)


if __name__ == "__main__":
    unittest.main()
