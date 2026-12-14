"""Tests for low-latency streaming TTS engine, WAV stitching, LRU cache, and fallback."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from zhidu.core.pipeline import NovelAnalyzer
from zhidu.core.tts_engine import LRUDiskCache, TTSEngine, chunk_segments


class TestTTSEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.sample_text = (PROJECT_ROOT / "samples" / "sample_chapter.txt").read_text(
            encoding="utf-8"
        )
        self.analysis = NovelAnalyzer().analyze(self.sample_text)

    def test_sentence_chunking_splits_long_segments(self) -> None:
        chunks = chunk_segments(self.analysis.segments, max_chunk_chars=30)
        self.assertGreater(len(chunks), len(self.analysis.segments))
        self.assertTrue(all(c.text.strip() for c in chunks))

    def test_valid_wav_and_timeline_export_with_lru_cache_hit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="zhidu_test_") as tmp:
            tmp_path = Path(tmp)
            wav_path = tmp_path / "chapter.wav"
            timeline_path = tmp_path / "chapter.timeline.json"
            cache_dir = tmp_path / "cache"

            engine = TTSEngine(
                mode="mock",
                max_workers=4,
                cache_dir=cache_dir,
                cache_max_items=128,
            )

            cold = engine.synthesize_chapter(
                self.analysis.segments,
                output_wav_path=wav_path,
                timeline_path=timeline_path,
                use_cache=True,
            )
            self.assertTrue(wav_path.is_file())
            self.assertTrue(timeline_path.is_file())
            self.assertEqual(cold.cache_hits, 0)
            self.assertGreater(cold.cache_misses, 0)

            # Validate WAV header & non-empty frames
            with wave.open(str(wav_path), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getsampwidth(), 2)
                self.assertEqual(wf.getframerate(), 24000)
                self.assertGreater(wf.getnframes(), 24000 * 5)

            # Validate timeline JSON structure
            timeline_data = json.loads(timeline_path.read_text(encoding="utf-8"))
            self.assertEqual(len(timeline_data["segments"]), len(cold.chunks))
            self.assertGreater(timeline_data["audio_duration_ms"], 5000.0)

            # Second synthesis should hit LRU disk cache 100% and run dramatically faster
            warm = engine.synthesize_chapter(
                self.analysis.segments,
                use_cache=True,
            )
            self.assertEqual(warm.cache_hits, len(warm.chunks))
            self.assertEqual(warm.cache_misses, 0)
            self.assertLess(warm.total_ms, cold.total_ms)

    def test_concurrent_prefetch_achieves_over_50pct_latency_reduction(self) -> None:
        """Verify >=50% reduction in both TTFA and total latency under realistic I/O RTT."""
        with tempfile.TemporaryDirectory(prefix="zhidu_lat_") as tmp:
            engine = TTSEngine(
                mode="mock",
                max_workers=4,
                prefetch_window=8,
                cache_dir=Path(tmp) / "cache",
                simulated_rtt_ms=40.0,
                simulated_ms_per_char=1.5,
            )

            baseline = engine.synthesize_baseline_sequential(self.analysis.segments)
            optimized = engine.synthesize_chapter(self.analysis.segments, use_cache=False)

            ttfa_reduction = 1.0 - (optimized.ttfa_ms / baseline.ttfa_ms)
            total_reduction = 1.0 - (optimized.total_ms / baseline.total_ms)

            self.assertGreaterEqual(
                ttfa_reduction,
                0.50,
                msg=f"TTFA reduction {ttfa_reduction:.2%} < 50% "
                f"(base={baseline.ttfa_ms}ms, opt={optimized.ttfa_ms}ms)",
            )
            self.assertGreaterEqual(
                total_reduction,
                0.50,
                msg=f"Total reduction {total_reduction:.2%} < 50% "
                f"(base={baseline.total_ms}ms, opt={optimized.total_ms}ms)",
            )

    def test_lru_cache_eviction(self) -> None:
        with tempfile.TemporaryDirectory(prefix="zhidu_lru_") as tmp:
            cache = LRUDiskCache(Path(tmp), max_items=2)
            cache.put("k1", b"\x01\x00" * 100, 24000)
            cache.put("k2", b"\x02\x00" * 100, 24000)
            # Touch k1 so k2 becomes least recently used
            self.assertIsNotNone(cache.get("k1"))
            cache.put("k3", b"\x03\x00" * 100, 24000)
            self.assertEqual(cache.size(), 2)
            self.assertIsNotNone(cache.get("k1"))
            self.assertIsNone(cache.get("k2"))
            self.assertIsNotNone(cache.get("k3"))

    def test_live_mode_gracefully_falls_back_to_mock_on_network_error(self) -> None:
        engine = TTSEngine(mode="live", max_workers=2, cache_dir=None)
        with patch.object(
            engine.live_synth,
            "synthesize_pcm",
            side_effect=RuntimeError("simulated network offline"),
        ), self.assertLogs("zhidu.core.tts_engine", level="WARNING"):
            res = engine.synthesize_chapter(self.analysis.segments[:3], use_cache=False)
            self.assertEqual(len(res.chunks), len(chunk_segments(self.analysis.segments[:3])))
            self.assertEqual(res.fallback_count, len(res.chunks))
            self.assertTrue(all(c.backend_used == "edge_tts_fallback_mock" for c in res.chunks))


if __name__ == "__main__":
    unittest.main()
