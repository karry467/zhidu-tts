"""Unified CLI & PySide6 GUI entry point for Zhidu TTS."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure `src/` is on sys.path when running `python main.py` directly
_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from zhidu.config import AppConfig
from zhidu.core.pipeline import NovelAnalyzer
from zhidu.core.tts_engine import TTSEngine
from zhidu.core.voices import get_default_registry


def _run_list_voices() -> int:
    registry = get_default_registry()
    print(f"智读音色库（共 {registry.count()} 种中文神经音色）:")
    print(f"{'序号':<4} {'名称':<6} {'性别':<4} {'年龄':<6} {'Voice ID':<30} {'定位'}")
    print("-" * 88)
    for idx, v in enumerate(registry.list_all(), start=1):
        g = "男" if v.gender == "male" else "女"
        print(f"{idx:<4} {v.display_name:<6} {g:<4} {v.age_group:<6} {v.voice_id:<30} {v.role_label}")
    return 0


def _run_cli(args: argparse.Namespace, config: AppConfig) -> int:
    input_path = Path(args.cli)
    if not input_path.is_file():
        print(f"[ERROR] 找不到输入小说文件: {input_path}", file=sys.stderr)
        return 1

    try:
        raw_text = input_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raw_text = input_path.read_text(encoding="gb18030", errors="replace")

    registry = get_default_registry()
    narrator_voice = args.narrator or config.default_narrator_voice
    analyzer = NovelAnalyzer(registry=registry, narrator_voice_id=narrator_voice)
    analysis = analyzer.analyze(raw_text)

    out_wav = Path(args.out) if args.out else (config.output_dir / f"{input_path.stem}.wav")
    out_timeline = out_wav.with_suffix(".timeline.json")

    mode = args.mode or config.app_mode
    workers = args.workers or config.max_workers

    engine = TTSEngine(
        mode=mode,
        max_workers=workers,
        prefetch_window=max(workers * 2, 4),
        sample_rate=config.sample_rate,
        cache_dir=None if args.no_cache else config.cache_dir,
        cache_max_items=config.cache_max_items,
        registry=registry,
    )
    synth = engine.synthesize_chapter(
        analysis.segments,
        output_wav_path=out_wav,
        timeline_path=out_timeline,
        use_cache=not args.no_cache,
    )

    print("=" * 72)
    print("智读 · 智能小说朗读系统 (Zhidu TTS) — CLI 章节解析与合成报告")
    print("=" * 72)
    print(f"输入文件   : {input_path}")
    print(f"合成引擎   : {mode} (workers={workers}, cache={'off' if args.no_cache else 'on'})")
    print(
        f"文本统计   : {analysis.total_chars} 字 | {len(analysis.segments)} 段 "
        f"(旁白 {analysis.narration_count} / 对话 {analysis.dialogue_count})"
    )
    print("\n[角色识别与音色映射]")
    for prof in analysis.profiles():
        v = registry.get(prof.voice_id)
        ev = ", ".join(prof.evidence[:3]) if prof.evidence else "-"
        print(
            f"  - {prof.name:<8} | 性别:{prof.gender_zh:<2} | 年龄:{prof.age_zh:<5} | "
            f"音色:{v.display_name} ({v.voice_id}) | 依据:{ev}"
        )

    print("\n[情感分布]")
    emo_summary = ", ".join(f"{k}:{v}" for k, v in sorted(analysis.emotion_counts.items()))
    print(f"  {emo_summary}")

    print("\n[合成性能与导出]")
    print(f"  分片总数   : {len(synth.chunks)}")
    print(f"  首包延迟   : {synth.ttfa_ms:.2f} ms")
    print(f"  总耗时     : {synth.total_ms:.2f} ms")
    print(f"  音频时长   : {synth.audio_duration_ms / 1000.0:.2f} s")
    print(f"  缓存命中   : {synth.cache_hits}/{synth.cache_hits + synth.cache_misses}")
    if synth.fallback_count:
        print(f"  自动降级   : {synth.fallback_count} 分片回退至 MockSynthesizer")
    print(f"  导出 WAV   : {synth.wav_path}")
    print(f"  导出时间轴 : {synth.timeline_path}")
    print("=" * 72)
    return 0


def _run_gui(config: AppConfig) -> int:
    from PySide6.QtWidgets import QApplication

    from zhidu.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    window = MainWindow(config=config)
    window.show()
    return app.exec()


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="智读 · 智能小说朗读系统 (Zhidu TTS) — 支持桌面 GUI 与命令行批量合成"
    )
    parser.add_argument(
        "--cli",
        metavar="CHAPTER_TXT",
        help="以 CLI 模式解析并合成指定小说文本文件（不启动 GUI）",
    )
    parser.add_argument(
        "--out",
        metavar="OUT_WAV",
        help="CLI 模式导出 WAV 路径（同时生成同名 .timeline.json）",
    )
    parser.add_argument(
        "--mode",
        choices=("mock", "live"),
        help="覆盖 APP_MODE：mock (离线确定性 WAV) 或 live (Edge-TTS 神经语音)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        help="并发预取工作线程数（默认 4）",
    )
    parser.add_argument(
        "--narrator",
        help="覆盖默认旁白音色 Voice ID（例如 zh-CN-XiaoxiaoNeural）",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="禁用内容哈希 LRU 磁盘缓存",
    )
    parser.add_argument(
        "--list-voices",
        action="store_true",
        help="列出内置 12 种中文神经音色库并退出",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    config = AppConfig.from_env()

    if args.list_voices:
        return _run_list_voices()
    if args.cli:
        return _run_cli(args, config)
    return _run_gui(config)


if __name__ == "__main__":
    raise SystemExit(main())
