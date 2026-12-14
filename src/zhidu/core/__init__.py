"""Core NLP, emotion, voice, and low-latency TTS synthesis modules."""

from .emotion import EmotionAnalyzer, EmotionResult, EmotionType
from .nlp_parser import CharacterCast, CharacterProfile, NovelParser, Segment
from .pipeline import AnalysisResult, NovelAnalyzer
from .tts_engine import (
    AudioChunkResult,
    ChapterSynthesisResult,
    LRUDiskCache,
    MockSynthesizer,
    SynthesisChunk,
    TTSEngine,
)
from .voices import VoiceProfile, VoiceRegistry, get_default_registry

__all__ = [
    "AnalysisResult",
    "AudioChunkResult",
    "ChapterSynthesisResult",
    "CharacterCast",
    "CharacterProfile",
    "EmotionAnalyzer",
    "EmotionResult",
    "EmotionType",
    "LRUDiskCache",
    "MockSynthesizer",
    "NovelAnalyzer",
    "NovelParser",
    "Segment",
    "SynthesisChunk",
    "TTSEngine",
    "VoiceProfile",
    "VoiceRegistry",
    "get_default_registry",
]
