"""High-level chapter analysis pipeline uniting NLP, emotion, and voice matching."""

from __future__ import annotations

from dataclasses import dataclass

from .emotion import EmotionAnalyzer, EmotionResult
from .nlp_parser import CharacterCast, CharacterProfile, NARRATOR_SPEAKER, NovelParser, Segment
from .voices import VoiceRegistry, get_default_registry


@dataclass
class AnalysisResult:
    """Complete structured result from analyzing a novel chapter."""

    segments: list[Segment]
    cast: CharacterCast
    emotion_counts: dict[str, int]
    total_chars: int
    dialogue_count: int
    narration_count: int

    def profiles(self) -> list[CharacterProfile]:
        return self.cast.all_profiles()

    def apply_voice_override(self, speaker: str, voice_id: str) -> None:
        self.cast.set_voice_override(speaker, voice_id)
        for seg in self.segments:
            if seg.speaker == speaker:
                seg.voice_id = voice_id


class NovelAnalyzer:
    """Coordinates NovelParser + EmotionAnalyzer + VoiceRegistry."""

    def __init__(
        self,
        registry: VoiceRegistry | None = None,
        narrator_voice_id: str = "zh-CN-YunjianNeural",
        cast: CharacterCast | None = None,
    ) -> None:
        self.registry = registry or get_default_registry()
        self.cast = cast or CharacterCast(
            registry=self.registry, narrator_voice_id=narrator_voice_id
        )
        self.emotion_analyzer = EmotionAnalyzer()

    def analyze(self, raw_text: str, *, reset_cast_mentions: bool = True) -> AnalysisResult:
        if reset_cast_mentions:
            self.cast.clear_mentions()

        parser = NovelParser(cast=self.cast)
        segments = parser.parse(raw_text)

        emotion_counts: dict[str, int] = {}
        dialogue_count = 0
        narration_count = 0
        total_chars = 0

        for seg in segments:
            is_dialogue = seg.segment_type == "dialogue"
            if is_dialogue:
                dialogue_count += 1
            else:
                narration_count += 1
            total_chars += len(seg.text)

            emo: EmotionResult = self.emotion_analyzer.analyze(
                seg.text, cue=seg.cue, is_dialogue=is_dialogue
            )
            seg.emotion = emo.emotion.value
            seg.emotion_label = emo.label_zh
            seg.rate = emo.rate
            seg.pitch = emo.pitch
            seg.pause_ms = emo.pause_ms
            emotion_counts[emo.emotion.value] = emotion_counts.get(emo.emotion.value, 0) + 1

        return AnalysisResult(
            segments=segments,
            cast=self.cast,
            emotion_counts=emotion_counts,
            total_chars=total_chars,
            dialogue_count=dialogue_count,
            narration_count=narration_count,
        )

    def set_narrator_voice(self, voice_id: str) -> None:
        self.cast.set_narrator_voice(voice_id)

    def get_narrator_voice(self) -> str:
        prof = self.cast.get(NARRATOR_SPEAKER)
        return prof.voice_id if prof else self.cast.narrator_voice_id
