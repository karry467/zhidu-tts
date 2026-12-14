"""Tests for Chinese novel segmentation, speaker extraction, and gender/age recognition."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from zhidu.core.nlp_parser import CharacterCast, NARRATOR_SPEAKER, NovelParser
from zhidu.core.pipeline import NovelAnalyzer


class TestNovelParser(unittest.TestCase):
    def test_quote_styles_and_pre_post_dialogue_tags(self) -> None:
        text = (
            '林枫冷笑道：“你以为这样就能拦住我？”\n'
            '“别动！”苏晴惊呼道。\n'
            '老者微微颔首：「年轻人，莫要急躁。」\n'
            '她皱眉问道："接下来怎么办？"\n'
        )
        parser = NovelParser()
        segments = parser.parse(text)
        dialogues = [s for s in segments if s.segment_type == "dialogue"]

        self.assertEqual(len(dialogues), 4)
        self.assertEqual(dialogues[0].speaker, "林枫")
        self.assertEqual(dialogues[0].gender, "male")
        self.assertEqual(dialogues[1].speaker, "苏晴")
        self.assertEqual(dialogues[1].gender, "female")
        self.assertEqual(dialogues[2].speaker, "老者")
        self.assertEqual(dialogues[2].gender, "male")
        self.assertEqual(dialogues[2].age_group, "elder")
        # Pronoun "她" resolves to most recent female speaker "苏晴"
        self.assertEqual(dialogues[3].speaker, "苏晴")
        self.assertEqual(dialogues[3].gender, "female")

    def test_split_quote_and_turn_taking(self) -> None:
        text = (
            "“别怕，”林枫轻声安慰道，“有我在，绝不会让你出事。”\n"
            "苏晴点头道：“我相信你。”\n"
            "“那就出发吧。”\n"
        )
        parser = NovelParser()
        segments = parser.parse(text)
        dialogues = [s for s in segments if s.segment_type == "dialogue"]
        self.assertEqual(len(dialogues), 4)
        self.assertEqual(dialogues[0].speaker, "林枫")
        self.assertEqual(dialogues[1].speaker, "林枫")
        self.assertEqual(dialogues[2].speaker, "苏晴")
        # Unattributed quote alternates back to 林枫
        self.assertEqual(dialogues[3].speaker, "林枫")

    def test_sample_chapter_multi_character_gender_and_age_accuracy(self) -> None:
        sample_text = (PROJECT_ROOT / "samples" / "sample_chapter.txt").read_text(
            encoding="utf-8"
        )
        analyzer = NovelAnalyzer()
        result = analyzer.analyze(sample_text)

        self.assertGreaterEqual(result.dialogue_count, 9)
        self.assertGreaterEqual(result.narration_count, 8)

        cast_map = {p.name: p for p in result.profiles()}
        self.assertIn(NARRATOR_SPEAKER, cast_map)
        self.assertEqual(cast_map["林枫"].gender, "male")
        self.assertEqual(cast_map["苏晴"].gender, "female")
        self.assertEqual(cast_map["小璃"].gender, "female")
        self.assertEqual(cast_map["小璃"].age_group, "youth")
        self.assertEqual(cast_map["玄机老者"].gender, "male")
        self.assertEqual(cast_map["玄机老者"].age_group, "elder")
        self.assertEqual(cast_map["赵将军"].gender, "male")
        self.assertEqual(cast_map["赵将军"].age_group, "mature")

        # Every assigned voice must match the character's recognized gender
        for name in ("林枫", "苏晴", "小璃", "玄机老者", "赵将军"):
            prof = cast_map[name]
            voice = analyzer.registry.get(prof.voice_id)
            self.assertEqual(voice.gender, prof.gender, msg=f"Voice gender mismatch for {name}")

    def test_manual_voice_override_persists_across_reanalysis(self) -> None:
        cast = CharacterCast()
        analyzer = NovelAnalyzer(cast=cast)
        text = "林枫笑道：“太好了！”\n苏晴轻声说道：“放心吧。”"

        res1 = analyzer.analyze(text)
        res1.apply_voice_override("苏晴", "zh-HK-HiuMaanNeural")
        self.assertEqual(cast.get("苏晴").voice_id, "zh-HK-HiuMaanNeural")

        # Re-analyzing keeps manual override intact
        res2 = analyzer.analyze(text, reset_cast_mentions=True)
        su_segs = [s for s in res2.segments if s.speaker == "苏晴"]
        self.assertTrue(all(s.voice_id == "zh-HK-HiuMaanNeural" for s in su_segs))


if __name__ == "__main__":
    unittest.main()
