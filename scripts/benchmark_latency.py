"""Quantitative latency benchmark: naive sequential vs. streaming concurrent prefetch TTS."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC_DIR = _PROJECT_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from zhidu.core.pipeline import NovelAnalyzer
from zhidu.core.tts_engine import TTSEngine


def run_benchmark(
    *,
    chapter_path: Path,
    mode: str = "simulated-cloud",
    workers: int = 4,
    rtt_ms: float = 120.0,
    ms_per_char: float = 6.0,
) -> dict:
    raw_text = chapter_path.read_text(encoding="utf-8")
    analyzer = NovelAnalyzer()
    analysis = analyzer.analyze(raw_text)

    with tempfile.TemporaryDirectory(prefix="zhidu_bench_") as tmp_dir:
        cache_dir = Path(tmp_dir) / "cache"
        engine_mode = "live" if mode == "live" else "mock"
        sim_rtt = 0.0 if mode == "live" else rtt_ms
        sim_mpc = 0.0 if mode == "live" else ms_per_char

        engine = TTSEngine(
            mode=engine_mode,
            max_workers=workers,
            prefetch_window=max(workers * 2, 4),
            cache_dir=cache_dir,
            simulated_rtt_ms=sim_rtt,
            simulated_ms_per_char=sim_mpc,
        )

        # 1. Naive sequential whole-chapter blocking synthesis (no chunking, no concurrency, no cache)
        baseline = engine.synthesize_baseline_sequential(analysis.segments)

        # 2. Streaming sentence-chunked concurrent prefetch synthesis (cold cache)
        cold = engine.synthesize_chapter(analysis.segments, use_cache=True)

        # 3. Warm LRU disk cache synthesis
        warm = engine.synthesize_chapter(analysis.segments, use_cache=True)

    ttfa_reduction_cold = (1.0 - cold.ttfa_ms / max(baseline.ttfa_ms, 0.01)) * 100.0
    total_reduction_cold = (1.0 - cold.total_ms / max(baseline.total_ms, 0.01)) * 100.0
    ttfa_reduction_warm = (1.0 - warm.ttfa_ms / max(baseline.ttfa_ms, 0.01)) * 100.0
    total_reduction_warm = (1.0 - warm.total_ms / max(baseline.total_ms, 0.01)) * 100.0

    return {
        "chapter": str(chapter_path.name),
        "mode": mode,
        "workers": workers,
        "simulated_rtt_ms": sim_rtt,
        "simulated_ms_per_char": sim_mpc,
        "segments": len(analysis.segments),
        "total_chars": analysis.total_chars,
        "stream_chunks": len(cold.chunks),
        "audio_duration_s": round(cold.audio_duration_ms / 1000.0, 2),
        "baseline": {
            "ttfa_ms": baseline.ttfa_ms,
            "total_ms": baseline.total_ms,
        },
        "concurrent_cold": {
            "ttfa_ms": cold.ttfa_ms,
            "total_ms": cold.total_ms,
            "ttfa_reduction_pct": round(ttfa_reduction_cold, 2),
            "total_reduction_pct": round(total_reduction_cold, 2),
        },
        "concurrent_warm_cache": {
            "ttfa_ms": warm.ttfa_ms,
            "total_ms": warm.total_ms,
            "cache_hit_rate_pct": round(warm.cache_hit_rate * 100.0, 2),
            "ttfa_reduction_pct": round(ttfa_reduction_warm, 2),
            "total_reduction_pct": round(total_reduction_warm, 2),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Zhidu TTS Latency Benchmark")
    parser.add_argument(
        "--input",
        default=str(_PROJECT_ROOT / "samples" / "sample_chapter.txt"),
        help="输入章节路径",
    )
    parser.add_argument(
        "--mode",
        choices=("simulated-cloud", "live"),
        default="simulated-cloud",
        help="benchmark 模式：simulated-cloud (离线可复现云端 I/O 模型) 或 live (真实 Edge-TTS)",
    )
    parser.add_argument("--workers", type=int, default=4, help="并发预取工作线程数")
    parser.add_argument("--rtt-ms", type=float, default=120.0, help="模拟单次请求 RTT (ms)")
    parser.add_argument("--ms-per-char", type=float, default=6.0, help="模拟单字生成耗时 (ms)")
    parser.add_argument("--json", action="store_true", help="输出原始 JSON 结果")
    args = parser.parse_args()

    report = run_benchmark(
        chapter_path=Path(args.input),
        mode=args.mode,
        workers=args.workers,
        rtt_ms=args.rtt_ms,
        ms_per_char=args.ms_per_char,
    )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    b = report["baseline"]
    c = report["concurrent_cold"]
    w = report["concurrent_warm_cache"]

    print("=" * 78)
    print("智读 TTS 低延迟合成性能基准测试 (Latency Benchmark)")
    print("=" * 78)
    print(
        f"样本章节 : {report['chapter']} ({report['total_chars']} 字 / "
        f"{report['segments']} 段 -> {report['stream_chunks']} 句级流式分片)"
    )
    print(
        f"测试模式 : {report['mode']} | workers={report['workers']} | "
        f"I/O 模型: RTT={report['simulated_rtt_ms']}ms + {report['simulated_ms_per_char']}ms/字"
    )
    print("-" * 78)
    print(
        f"{'方案':<30} {'首包延迟 TTFA':>14} {'总耗时 Total':>14} {'TTFA 降幅':>10} {'总耗时降幅':>10}"
    )
    print("-" * 78)
    print(
        f"{'1. 朴素串行阻塞基线':<26} {b['ttfa_ms']:>11.1f} ms {b['total_ms']:>11.1f} ms {'(baseline)':>10} {'(baseline)':>10}"
    )
    print(
        f"{'2. 句级并发预取 (冷启动)':<24} {c['ttfa_ms']:>11.1f} ms {c['total_ms']:>11.1f} ms "
        f"{c['ttfa_reduction_pct']:>9.1f}% {c['total_reduction_pct']:>9.1f}%"
    )
    print(
        f"{'3. 并发预取 + LRU 缓存命中':<23} {w['ttfa_ms']:>11.1f} ms {w['total_ms']:>11.1f} ms "
        f"{w['ttfa_reduction_pct']:>9.1f}% {w['total_reduction_pct']:>9.1f}%"
    )
    print("=" * 78)
    passed = c["ttfa_reduction_pct"] >= 50.0 and c["total_reduction_pct"] >= 50.0
    print(
        f"验证结论 : {'PASS (>= 50% 延迟优化目标达成)' if passed else 'FAIL (未达 50% 延迟优化目标)'}"
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
