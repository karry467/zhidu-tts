"""Tests for the 12-voice Chinese registry and character voice matcher."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from zhidu.core.voices import VoiceRegistry, get_default_registry


EXPECTED_VOICE_IDS = {
    "zh-CN-YunxiNeural",
    "zh-CN-XiaoxiaoNeural",
    "zh-CN-YunjianNeural",
    "zh-CN-XiaoyiNeural",
    "zh-CN-YunyangNeural",
    "zh-CN-YunxiaNeural",
    "zh-CN-liaoning-XiaobeiNeural",
    "zh-CN-shaanxi-XiaoniNeural",
    "zh-TW-HsiaoChenNeural",
    "zh-TW-YunJheNeural",
    "zh-HK-HiuMaanNeural",
    "zh-HK-WanLungNeural",
}


class TestVoiceRegistry(unittest.TestCase):
    def setUp(self) -> None:
        self.registry: VoiceRegistry = get_default_registry()

    def test_twelve_distinct_chinese_voices_registered(self) -> None:
        voices = self.registry.list_all()
        self.assertGreaterEqual(self.registry.count(), 12)
        actual_ids = {v.voice_id for v in voices}
        self.assertTrue(EXPECTED_VOICE_IDS.issubset(actual_ids))
        # Every voice has a distinct offline mock base frequency so characters sound distinct
        freqs = [v.base_freq_hz for v in voices]
        self.assertEqual(len(freqs), len(set(freqs)))

    def test_gender_and_narrator_filtering(self) -> None:
        males = self.registry.filter_by(gender="male")
        females = self.registry.filter_by(gender="female")
        narrators = self.registry.get_narrator_voices()
        elders = self.registry.filter_by(age_group="elder")

        self.assertGreaterEqual(len(males), 5)
        self.assertGreaterEqual(len(females), 5)
        self.assertEqual(len(males) + len(females), self.registry.count())
        self.assertGreaterEqual(len(narrators), 3)
        self.assertGreaterEqual(len(elders), 2)

    def test_character_selection_respects_gender_age_and_diversity(self) -> None:
        narrator = "zh-CN-YunjianNeural"
        v1 = self.registry.select_voice_for_character(
            gender="male", age_group="young", used_voice_ids={narrator}, narrator_voice_id=narrator
        )
        v2 = self.registry.select_voice_for_character(
            gender="male",
            age_group="elder",
            used_voice_ids={narrator, v1.voice_id},
            narrator_voice_id=narrator,
        )
        v3 = self.registry.select_voice_for_character(
            gender="female",
            age_group="youth",
            used_voice_ids={narrator, v1.voice_id, v2.voice_id},
            narrator_voice_id=narrator,
        )

        self.assertEqual(v1.gender, "male")
        self.assertNotEqual(v1.voice_id, narrator)
        self.assertEqual(v2.gender, "male")
        self.assertEqual(v2.age_group, "elder")
        self.assertEqual(v3.gender, "female")
        self.assertEqual(v3.age_group, "youth")
        self.assertEqual(len({narrator, v1.voice_id, v2.voice_id, v3.voice_id}), 4)


if __name__ == "__main__":
    unittest.main()
