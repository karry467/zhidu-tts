"""Low-latency streaming TTS engine with sentence chunking, concurrent prefetch, LRU disk cache, and Edge-TTS/Mock WAV synthesis."""

from __future__ import annotations

import array
import asyncio
import hashlib
import io
import json
import logging
import math
import re
import shutil
import subprocess
import threading
import time
import wave
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Sequence

from .nlp_parser import Segment
from .voices import VoiceProfile, VoiceRegistry, get_default_registry

logger = logging.getLogger(__name__)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？!?；;…])+")


@dataclass(frozen=True)
class SynthesisChunk:
    """Fine-grained sentence-level synthesis unit."""

    chunk_id: int
    segment_index: int
    sub_index: int
    text: str
    speaker: str
    voice_id: str
    rate: str
    pitch: str
    pause_ms: int
    emotion: str = "neutral"
    emotion_label: str = "平静"
    gender: str = "unknown"
    is_last_in_segment: bool = True


@dataclass
class AudioChunkResult:
    """Synthesized PCM audio chunk along with latency & provenance telemetry."""

    chunk: SynthesisChunk
    pcm_bytes: bytes
    sample_rate: int
    duration_ms: float
    synthesis_ms: float
    from_cache: bool
    backend_used: str  # "mock" | "edge_tts" | "edge_tts_fallback_mock"


@dataclass
class ChapterSynthesisResult:
    """Aggregate output of synthesizing a chapter with streaming prefetch."""

    chunks: list[AudioChunkResult]
    wav_path: Path | None
    timeline_path: Path | None
    ttfa_ms: float  # Time-To-First-Audio (ms)
    total_ms: float
    audio_duration_ms: float
    cache_hits: int
    cache_misses: int
    fallback_count: int
    sample_rate: int
    timeline: list[dict]

    @property
    def cache_hit_rate(self) -> float:
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total > 0 else 0.0


def chunk_segments(
    segments: Sequence[Segment],
    *,
    max_chunk_chars: int = 42,
    intra_pause_ms: int = 120,
) -> list[SynthesisChunk]:
    """Split segments into sentence-level chunks to minimize time-to-first-audio."""
    chunks: list[SynthesisChunk] = []
    chunk_id = 0

    for seg in segments:
        raw = seg.text.strip()
        if not raw:
            continue

        if len(raw) <= max_chunk_chars:
            pieces = [raw]
        else:
            pieces = _split_into_sentences(raw, max_chunk_chars)

        for sub_idx, piece in enumerate(pieces):
            is_last = sub_idx == len(pieces) - 1
            chunks.append(
                SynthesisChunk(
                    chunk_id=chunk_id,
                    segment_index=seg.index,
                    sub_index=sub_idx,
                    text=piece,
                    speaker=seg.speaker,
                    voice_id=seg.voice_id or "zh-CN-YunjianNeural",
                    rate=seg.rate,
                    pitch=seg.pitch,
                    pause_ms=seg.pause_ms if is_last else intra_pause_ms,
                    emotion=seg.emotion,
                    emotion_label=seg.emotion_label,
                    gender=seg.gender,
                    is_last_in_segment=is_last,
                )
            )
            chunk_id += 1

    return chunks


def _split_into_sentences(text: str, max_chars: int) -> list[str]:
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(text) if p.strip()]
    merged: list[str] = []

    for part in parts:
        # Further split oversized single sentence at commas if needed
        if len(part) > max_chars:
            subparts = [s.strip() for s in re.split(r"(?<=[，,、])", part) if s.strip()]
        else:
            subparts = [part]

        for sub in subparts:
            if merged and len(merged[-1]) + len(sub) <= max_chars:
                merged[-1] += sub
            else:
                merged.append(sub)

    return merged or [text]


class LRUDiskCache:
    """Thread-safe content-hash LRU disk cache for synthesized PCM WAV chunks."""

    def __init__(self, cache_dir: Path, max_items: int = 256) -> None:
        self.cache_dir = Path(cache_dir)
        self.max_items = max(1, max_items)
        self._lock = threading.Lock()
        self._index_path = self.cache_dir / "cache_index.json"
        self._order: OrderedDict[str, str] = OrderedDict()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._load_index()

    def _load_index(self) -> None:
        if not self._index_path.is_file():
            return
        try:
            data = json.loads(self._index_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for key in data:
                    if isinstance(key, str) and (self.cache_dir / f"{key}.wav").is_file():
                        self._order[key] = f"{key}.wav"
        except (OSError, json.JSONDecodeError):
            self._order.clear()

    def _save_index(self) -> None:
        try:
            self._index_path.write_text(
                json.dumps(list(self._order.keys()), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    @staticmethod
    def make_key(
        backend: str,
        voice_id: str,
        rate: str,
        pitch: str,
        text: str,
        sample_rate: int,
    ) -> str:
        payload = f"{backend}|{voice_id}|{rate}|{pitch}|{sample_rate}|{text}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]

    def get(self, key: str) -> bytes | None:
        with self._lock:
            filename = self._order.get(key)
            if not filename:
                return None
            wav_file = self.cache_dir / filename
            if not wav_file.is_file():
                self._order.pop(key, None)
                return None
            self._order.move_to_end(key)
            try:
                return _read_wav_pcm(wav_file.read_bytes())
            except Exception:
                self._order.pop(key, None)
                return None

    def put(self, key: str, pcm_bytes: bytes, sample_rate: int) -> None:
        with self._lock:
            filename = f"{key}.wav"
            wav_file = self.cache_dir / filename
            wav_file.write_bytes(_wrap_pcm_as_wav(pcm_bytes, sample_rate))
            self._order[key] = filename
            self._order.move_to_end(key)

            while len(self._order) > self.max_items:
                old_key, old_filename = self._order.popitem(last=False)
                old_path = self.cache_dir / old_filename
                try:
                    old_path.unlink(missing_ok=True)
                except OSError:
                    pass
            self._save_index()

    def clear(self) -> None:
        with self._lock:
            for filename in list(self._order.values()):
                try:
                    (self.cache_dir / filename).unlink(missing_ok=True)
                except OSError:
                    pass
            self._order.clear()
            self._save_index()

    def size(self) -> int:
        with self._lock:
            return len(self._order)


def _wrap_pcm_as_wav(pcm_bytes: bytes, sample_rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _read_wav_pcm(wav_bytes: bytes) -> bytes:
    buf = io.BytesIO(wav_bytes)
    with wave.open(buf, "rb") as wf:
        return wf.readframes(wf.getnframes())


def _parse_signed_int(val: str, suffix: str) -> int:
    try:
        return int(val.replace(suffix, "").strip())
    except ValueError:
        return 0


class MockSynthesizer:
    """Deterministic offline PCM WAV synthesizer with distinct voice timbre & prosody."""

    _TIMBRE_HARMONICS: dict[str, tuple[tuple[float, float], ...]] = {
        "deep": ((1.0, 0.58), (2.0, 0.28), (3.0, 0.14)),
        "warm": ((1.0, 0.65), (2.0, 0.25), (3.0, 0.10)),
        "bright": ((1.0, 0.50), (2.0, 0.30), (3.0, 0.20)),
        "crisp": ((1.0, 0.48), (2.0, 0.26), (3.0, 0.16), (4.0, 0.10)),
        "mellow": ((1.0, 0.72), (2.0, 0.20), (3.0, 0.08)),
        "velvet": ((1.0, 0.56), (2.0, 0.32), (3.0, 0.12)),
    }

    def __init__(
        self,
        registry: VoiceRegistry | None = None,
        sample_rate: int = 24000,
        simulated_rtt_ms: float = 0.0,
        simulated_ms_per_char: float = 0.0,
    ) -> None:
        self.registry = registry or get_default_registry()
        self.sample_rate = sample_rate
        self.simulated_rtt_ms = max(0.0, simulated_rtt_ms)
        self.simulated_ms_per_char = max(0.0, simulated_ms_per_char)

    def synthesize_pcm(
        self, text: str, voice_id: str, rate: str = "+0%", pitch: str = "+0Hz"
    ) -> bytes:
        # Optional I/O delay modeling for realistic latency benchmarking
        if self.simulated_rtt_ms > 0 or self.simulated_ms_per_char > 0:
            delay_s = (
                self.simulated_rtt_ms + len(text) * self.simulated_ms_per_char
            ) / 1000.0
            time.sleep(delay_s)

        profile: VoiceProfile = self.registry.get(voice_id)
        rate_pct = _parse_signed_int(rate, "%")
        pitch_hz = _parse_signed_int(pitch, "Hz") + profile.default_pitch_offset_hz

        # Calculate syllable duration from text length & speaking rate
        speed_factor = max(0.55, min(1.8, 1.0 + rate_pct / 100.0))
        effective_chars = max(2, min(len(text), 90))
        # ~75ms per syllable in compact preview audio so files are crisp and lightweight
        total_sec = max(0.18, (effective_chars * 0.075) / speed_factor)
        total_samples = int(self.sample_rate * total_sec)

        base_freq = max(75.0, profile.base_freq_hz + pitch_hz * 1.8)
        harmonics = self._TIMBRE_HARMONICS.get(
            profile.timbre, self._TIMBRE_HARMONICS["warm"]
        )

        # Precompute a 1024-sample single-cycle timbre wavetable for fast pure-Python synthesis
        table_size = 1024
        table_mask = table_size - 1
        two_pi = 2.0 * math.pi
        wavetable = [
            sum(w * math.sin(two_pi * m * idx / table_size) for m, w in harmonics)
            for idx in range(table_size)
        ]

        # Deterministic melodic contour derived from text characters
        syllable_count = max(2, min(effective_chars, 24))
        samples_per_syl = max(1, total_samples // syllable_count)
        sr = float(self.sample_rate)
        amplitude = 9200.0
        table_scale = table_size / sr

        samples = array.array("h", [0]) * total_samples
        phase_idx = 0.0
        inv_total = 1.0 / float(max(1, total_samples - 1))
        inv_syl = 1.0 / float(samples_per_syl)
        text_len = len(text)

        for syl_idx in range(syllable_count):
            start_i = syl_idx * samples_per_syl
            end_i = total_samples if syl_idx == syllable_count - 1 else start_i + samples_per_syl
            ch_code = ord(text[syl_idx % text_len])
            tone_ratio = 0.92 + ((ch_code % 9) / 9.0) * 0.16
            syl_base_step = base_freq * tone_ratio * table_scale

            for i in range(start_i, end_i):
                local_pos = (i - start_i) * inv_syl
                if local_pos < 0.12:
                    env = local_pos * 8.333333
                elif local_pos > 0.85:
                    env = (1.0 - local_pos) * 6.666667
                    if env < 0.0:
                        env = 0.0
                else:
                    env = 1.0

                phase_idx += syl_base_step * (1.0 - 0.06 * (i * inv_total))
                val = wavetable[int(phase_idx) & table_mask] * env * amplitude
                if val > 32767.0:
                    val = 32767.0
                elif val < -32767.0:
                    val = -32767.0
                samples[i] = int(val)

        return samples.tobytes()


class EdgeTTSSynthesizer:
    """Microsoft Edge-TTS online neural synthesizer with automatic PCM conversion."""

    def __init__(self, sample_rate: int = 24000, timeout_sec: float = 20.0) -> None:
        self.sample_rate = sample_rate
        self.timeout_sec = timeout_sec
        self._ffmpeg_path = shutil.which("ffmpeg")

    def synthesize_pcm(
        self, text: str, voice_id: str, rate: str = "+0%", pitch: str = "+0Hz"
    ) -> bytes:
        mp3_bytes = self._fetch_mp3(text, voice_id, rate, pitch)
        if not mp3_bytes:
            raise RuntimeError("Edge-TTS returned empty audio stream")
        return self._decode_mp3_to_pcm(mp3_bytes)

    def _fetch_mp3(self, text: str, voice_id: str, rate: str, pitch: str) -> bytes:
        import edge_tts

        async def _run() -> bytes:
            comm = edge_tts.Communicate(text=text, voice=voice_id, rate=rate, pitch=pitch)
            chunks: list[bytes] = []
            async for msg in comm.stream():
                if msg.get("type") == "audio":
                    data = msg.get("data")
                    if isinstance(data, (bytes, bytearray)):
                        chunks.append(bytes(data))
            return b"".join(chunks)

        return asyncio.run(asyncio.wait_for(_run(), timeout=self.timeout_sec))

    def _decode_mp3_to_pcm(self, mp3_bytes: bytes) -> bytes:
        if not self._ffmpeg_path:
            raise RuntimeError("ffmpeg not found on PATH for MP3->PCM decoding")
        proc = subprocess.run(
            [
                self._ffmpeg_path,
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "mp3",
                "-i",
                "pipe:0",
                "-ar",
                str(self.sample_rate),
                "-ac",
                "1",
                "-f",
                "s16le",
                "pipe:1",
            ],
            input=mp3_bytes,
            capture_output=True,
            timeout=self.timeout_sec,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"ffmpeg decode failed: {err}")
        return proc.stdout


class TTSEngine:
    """Streaming concurrent-prefetch TTS engine with LRU disk cache and WAV stitching."""

    def __init__(
        self,
        *,
        mode: str = "mock",
        max_workers: int = 4,
        prefetch_window: int = 8,
        sample_rate: int = 24000,
        cache_dir: Path | None = None,
        cache_max_items: int = 256,
        registry: VoiceRegistry | None = None,
        simulated_rtt_ms: float = 0.0,
        simulated_ms_per_char: float = 0.0,
    ) -> None:
        self.mode = mode if mode in {"mock", "live"} else "mock"
        self.max_workers = max(1, max_workers)
        self.prefetch_window = max(self.max_workers, prefetch_window)
        self.sample_rate = sample_rate
        self.registry = registry or get_default_registry()
        self.cache = (
            LRUDiskCache(cache_dir, max_items=cache_max_items)
            if cache_dir is not None
            else None
        )
        self.mock_synth = MockSynthesizer(
            registry=self.registry,
            sample_rate=sample_rate,
            simulated_rtt_ms=simulated_rtt_ms,
            simulated_ms_per_char=simulated_ms_per_char,
        )
        self.live_synth = EdgeTTSSynthesizer(sample_rate=sample_rate)

    def _synthesize_single(
        self, chunk: SynthesisChunk, *, use_cache: bool
    ) -> AudioChunkResult:
        t0 = time.perf_counter()
        cache_key = LRUDiskCache.make_key(
            self.mode,
            chunk.voice_id,
            chunk.rate,
            chunk.pitch,
            chunk.text,
            self.sample_rate,
        )

        if use_cache and self.cache is not None:
            cached = self.cache.get(cache_key)
            if cached is not None:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                dur_ms = (len(cached) / 2.0 / self.sample_rate) * 1000.0
                return AudioChunkResult(
                    chunk=chunk,
                    pcm_bytes=cached,
                    sample_rate=self.sample_rate,
                    duration_ms=round(dur_ms, 2),
                    synthesis_ms=round(elapsed_ms, 2),
                    from_cache=True,
                    backend_used=self.mode,
                )

        backend_used = self.mode
        if self.mode == "live":
            try:
                pcm = self.live_synth.synthesize_pcm(
                    chunk.text, chunk.voice_id, chunk.rate, chunk.pitch
                )
                backend_used = "edge_tts"
            except Exception as exc:
                logger.warning(
                    "Edge-TTS failed for chunk %s (%s); falling back to MockSynthesizer: %s",
                    chunk.chunk_id,
                    chunk.voice_id,
                    exc,
                )
                pcm = self.mock_synth.synthesize_pcm(
                    chunk.text, chunk.voice_id, chunk.rate, chunk.pitch
                )
                backend_used = "edge_tts_fallback_mock"
        else:
            pcm = self.mock_synth.synthesize_pcm(
                chunk.text, chunk.voice_id, chunk.rate, chunk.pitch
            )
            backend_used = "mock"

        if use_cache and self.cache is not None and backend_used != "edge_tts_fallback_mock":
            self.cache.put(cache_key, pcm, self.sample_rate)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        dur_ms = (len(pcm) / 2.0 / self.sample_rate) * 1000.0
        return AudioChunkResult(
            chunk=chunk,
            pcm_bytes=pcm,
            sample_rate=self.sample_rate,
            duration_ms=round(dur_ms, 2),
            synthesis_ms=round(elapsed_ms, 2),
            from_cache=False,
            backend_used=backend_used,
        )

    def synthesize_stream(
        self,
        segments: Sequence[Segment],
        *,
        use_cache: bool = True,
        max_chunk_chars: int = 42,
    ) -> Iterator[AudioChunkResult]:
        """Yield synthesized chunks strictly in order using a concurrent prefetch window."""
        chunks = chunk_segments(segments, max_chunk_chars=max_chunk_chars)
        if not chunks:
            return

        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            inflight: OrderedDict[int, Future[AudioChunkResult]] = OrderedDict()
            next_submit = 0

            # Prime prefetch window
            while next_submit < len(chunks) and len(inflight) < self.prefetch_window:
                c = chunks[next_submit]
                inflight[c.chunk_id] = pool.submit(
                    self._synthesize_single, c, use_cache=use_cache
                )
                next_submit += 1

            while inflight:
                _, fut = inflight.popitem(last=False)
                result = fut.result()

                # Refill prefetch window as soon as a slot frees up
                while next_submit < len(chunks) and len(inflight) < self.prefetch_window:
                    c = chunks[next_submit]
                    inflight[c.chunk_id] = pool.submit(
                        self._synthesize_single, c, use_cache=use_cache
                    )
                    next_submit += 1

                yield result

    def synthesize_chapter(
        self,
        segments: Sequence[Segment],
        *,
        output_wav_path: Path | None = None,
        timeline_path: Path | None = None,
        use_cache: bool = True,
        max_chunk_chars: int = 42,
        on_progress: Callable[[int, int, AudioChunkResult], None] | None = None,
    ) -> ChapterSynthesisResult:
        """Synthesize full chapter via streaming prefetch, stitch WAV, and write timeline JSON."""
        chunks_plan = chunk_segments(segments, max_chunk_chars=max_chunk_chars)
        total_chunks = len(chunks_plan)

        t_start = time.perf_counter()
        ttfa_ms = 0.0
        results: list[AudioChunkResult] = []
        cache_hits = 0
        cache_misses = 0
        fallback_count = 0

        for idx, res in enumerate(
            self.synthesize_stream(
                segments, use_cache=use_cache, max_chunk_chars=max_chunk_chars
            )
        ):
            if idx == 0:
                ttfa_ms = (time.perf_counter() - t_start) * 1000.0
            results.append(res)
            if res.from_cache:
                cache_hits += 1
            else:
                cache_misses += 1
            if res.backend_used == "edge_tts_fallback_mock":
                fallback_count += 1
            if on_progress is not None:
                on_progress(idx + 1, total_chunks, res)

        total_ms = (time.perf_counter() - t_start) * 1000.0

        stitched_pcm, timeline, audio_duration_ms = self._stitch_audio(results)

        saved_wav: Path | None = None
        if output_wav_path is not None:
            saved_wav = Path(output_wav_path)
            saved_wav.parent.mkdir(parents=True, exist_ok=True)
            saved_wav.write_bytes(_wrap_pcm_as_wav(stitched_pcm, self.sample_rate))

        saved_timeline: Path | None = None
        if timeline_path is not None:
            saved_timeline = Path(timeline_path)
            saved_timeline.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "sample_rate": self.sample_rate,
                "audio_duration_ms": round(audio_duration_ms, 2),
                "ttfa_ms": round(ttfa_ms, 2),
                "total_synthesis_ms": round(total_ms, 2),
                "cache_hits": cache_hits,
                "cache_misses": cache_misses,
                "segments": timeline,
            }
            saved_timeline.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        return ChapterSynthesisResult(
            chunks=results,
            wav_path=saved_wav,
            timeline_path=saved_timeline,
            ttfa_ms=round(ttfa_ms, 2),
            total_ms=round(total_ms, 2),
            audio_duration_ms=round(audio_duration_ms, 2),
            cache_hits=cache_hits,
            cache_misses=cache_misses,
            fallback_count=fallback_count,
            sample_rate=self.sample_rate,
            timeline=timeline,
        )

    def synthesize_baseline_sequential(
        self, segments: Sequence[Segment]
    ) -> ChapterSynthesisResult:
        """Naive blocking sequential baseline (no chunking, no concurrency, no cache)."""
        t_start = time.perf_counter()
        results: list[AudioChunkResult] = []
        fallback_count = 0

        for idx, seg in enumerate(segments):
            if not seg.text.strip():
                continue
            chunk = SynthesisChunk(
                chunk_id=idx,
                segment_index=seg.index,
                sub_index=0,
                text=seg.text.strip(),
                speaker=seg.speaker,
                voice_id=seg.voice_id or "zh-CN-YunjianNeural",
                rate=seg.rate,
                pitch=seg.pitch,
                pause_ms=seg.pause_ms,
                emotion=seg.emotion,
                emotion_label=seg.emotion_label,
                gender=seg.gender,
                is_last_in_segment=True,
            )
            res = self._synthesize_single(chunk, use_cache=False)
            results.append(res)
            if res.backend_used == "edge_tts_fallback_mock":
                fallback_count += 1

        # In naive whole-chapter blocking mode, playback only starts after full synthesis completes.
        total_ms = (time.perf_counter() - t_start) * 1000.0
        _, timeline, audio_duration_ms = self._stitch_audio(results)

        return ChapterSynthesisResult(
            chunks=results,
            wav_path=None,
            timeline_path=None,
            ttfa_ms=round(total_ms, 2),
            total_ms=round(total_ms, 2),
            audio_duration_ms=round(audio_duration_ms, 2),
            cache_hits=0,
            cache_misses=len(results),
            fallback_count=fallback_count,
            sample_rate=self.sample_rate,
            timeline=timeline,
        )

    def _stitch_audio(
        self, results: Sequence[AudioChunkResult]
    ) -> tuple[bytes, list[dict], float]:
        buf = bytearray()
        timeline: list[dict] = []
        cursor_ms = 0.0

        for res in results:
            c = res.chunk
            start_ms = cursor_ms
            buf.extend(res.pcm_bytes)
            cursor_ms += res.duration_ms
            end_ms = cursor_ms

            if c.pause_ms > 0:
                silence_samples = int(self.sample_rate * (c.pause_ms / 1000.0))
                buf.extend(b"\x00\x00" * silence_samples)
                cursor_ms += c.pause_ms

            timeline.append(
                {
                    "chunk_id": c.chunk_id,
                    "segment_index": c.segment_index,
                    "speaker": c.speaker,
                    "gender": c.gender,
                    "voice_id": c.voice_id,
                    "emotion": c.emotion,
                    "emotion_label": c.emotion_label,
                    "rate": c.rate,
                    "pitch": c.pitch,
                    "pause_ms": c.pause_ms,
                    "start_ms": round(start_ms, 2),
                    "end_ms": round(end_ms, 2),
                    "from_cache": res.from_cache,
                    "text": c.text,
                }
            )

        return bytes(buf), timeline, cursor_ms
