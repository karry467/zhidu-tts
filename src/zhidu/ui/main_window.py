"""PySide6 desktop audiobook workbench for Zhidu TTS."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..config import PROJECT_ROOT, AppConfig
from ..core.emotion import EMOTION_COLORS, EmotionType
from ..core.nlp_parser import Segment
from ..core.pipeline import AnalysisResult, NovelAnalyzer
from ..core.tts_engine import AudioChunkResult, ChapterSynthesisResult, TTSEngine
from ..core.voices import VoiceRegistry, get_default_registry
from .styles import APP_STYLESHEET

logger = logging.getLogger(__name__)


class SynthesisWorker(QThread):
    """Background worker executing streaming concurrent TTS without blocking UI."""

    progress = Signal(int, int, float)  # done, total, ttfa_ms
    completed = Signal(object)  # ChapterSynthesisResult
    failed = Signal(str)

    def __init__(
        self,
        engine: TTSEngine,
        segments: list[Segment],
        wav_path: Path,
        timeline_path: Path,
    ) -> None:
        super().__init__()
        self.engine = engine
        self.segments = segments
        self.wav_path = wav_path
        self.timeline_path = timeline_path

    def run(self) -> None:
        try:
            first_ttfa: list[float] = []

            def _on_progress(done: int, total: int, res: AudioChunkResult) -> None:
                if not first_ttfa:
                    first_ttfa.append(res.synthesis_ms)
                self.progress.emit(done, total, first_ttfa[0])

            result = self.engine.synthesize_chapter(
                self.segments,
                output_wav_path=self.wav_path,
                timeline_path=self.timeline_path,
                use_cache=True,
                on_progress=_on_progress,
            )
            self.completed.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    """Main desktop window for Zhidu Intelligent Novel TTS."""

    def __init__(self, config: AppConfig | None = None) -> None:
        super().__init__()
        self.config = config or AppConfig.from_env()
        self.registry: VoiceRegistry = get_default_registry()
        self.analyzer = NovelAnalyzer(
            registry=self.registry,
            narrator_voice_id=self.config.default_narrator_voice,
        )
        self._analysis_result: AnalysisResult | None = None
        self._last_synthesis: ChapterSynthesisResult | None = None
        self._worker: SynthesisWorker | None = None
        self._player = None
        self._audio_output = None

        self.setWindowTitle("智读 · 智能小说朗读系统 (Zhidu TTS)")
        self.resize(1340, 820)
        self.setStyleSheet(APP_STYLESHEET)

        self._init_media_player()
        self._build_ui()
        self._populate_voice_library_table()
        self.load_sample_chapter()
        self.analyze_chapter()

    def _init_media_player(self) -> None:
        """Initialize QtMultimedia player safely (gracefully skipped in offscreen mode)."""
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

            self._player = QMediaPlayer(self)
            self._audio_output = QAudioOutput(self)
            self._audio_output.setVolume(0.85)
            self._player.setAudioOutput(self._audio_output)
        except Exception as exc:
            logger.debug("QtMultimedia unavailable (e.g. headless mode): %s", exc)
            self._player = None
            self._audio_output = None

    def _build_ui(self) -> None:
        central = QWidget(self)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(14, 12, 14, 10)
        root_layout.setSpacing(10)

        # 1. Top Header Bar
        header = QFrame()
        header.setObjectName("HeaderCard")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 10, 16, 10)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_label = QLabel("智读 · 智能小说朗读系统 (Zhidu TTS)")
        title_label.setObjectName("AppTitle")
        subtitle_label = QLabel(
            "12 音色库 · 自动角色性别识别 · 7 维情感韵律控制 · 并发预取低延迟合成"
        )
        subtitle_label.setObjectName("AppSubtitle")
        title_box.addWidget(title_label)
        title_box.addWidget(subtitle_label)
        header_layout.addLayout(title_box, stretch=1)

        # Mode selector + worker count
        controls_layout = QHBoxLayout()
        controls_layout.setSpacing(10)
        controls_layout.addWidget(QLabel("合成引擎:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Mock 离线合成 (确定性 WAV)", "mock")
        self.mode_combo.addItem("Edge-TTS 神经语音 (自动降级)", "live")
        if self.config.app_mode == "live":
            self.mode_combo.setCurrentIndex(1)
        controls_layout.addWidget(self.mode_combo)

        controls_layout.addWidget(QLabel("并发线程:"))
        self.worker_spin = QSpinBox()
        self.worker_spin.setRange(1, 8)
        self.worker_spin.setValue(self.config.max_workers)
        controls_layout.addWidget(self.worker_spin)
        header_layout.addLayout(controls_layout)

        # Live latency metrics
        ttfa_card, self.ttfa_value_label = self._create_metric_card("首包延迟 (TTFA)", "-- ms")
        total_card, self.total_value_label = self._create_metric_card("合成总耗时", "-- ms")
        cache_card, self.cache_value_label = self._create_metric_card("缓存命中率", "-- %")
        header_layout.addWidget(ttfa_card)
        header_layout.addWidget(total_card)
        header_layout.addWidget(cache_card)

        root_layout.addWidget(header)

        # 2. Center Splitter (Left: Novel Editor | Right: Analysis & Cast Tabs)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(6)

        # Left Panel
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)

        editor_toolbar = QHBoxLayout()
        self.btn_load_file = QPushButton("加载 TXT 小说")
        self.btn_load_file.clicked.connect(self.open_txt_file)
        self.btn_load_sample = QPushButton("载入示例章节")
        self.btn_load_sample.clicked.connect(self.load_sample_chapter)
        self.btn_analyze = QPushButton("智能分析章节")
        self.btn_analyze.setObjectName("PrimaryButton")
        self.btn_analyze.clicked.connect(self.analyze_chapter)
        self.btn_clear = QPushButton("清空")
        self.btn_clear.clicked.connect(self._clear_editor)

        editor_toolbar.addWidget(self.btn_load_file)
        editor_toolbar.addWidget(self.btn_load_sample)
        editor_toolbar.addStretch()
        editor_toolbar.addWidget(self.btn_clear)
        editor_toolbar.addWidget(self.btn_analyze)
        left_layout.addLayout(editor_toolbar)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("在此粘贴中文小说正文，或点击上方「加载 TXT 小说」...")
        left_layout.addWidget(self.editor, stretch=1)

        self.editor_stats_label = QLabel("字数: 0 | 分段: 0")
        self.editor_stats_label.setObjectName("AppSubtitle")
        left_layout.addWidget(self.editor_stats_label)

        splitter.addWidget(left_panel)

        # Right Panel (Tabs)
        self.tabs = QTabWidget()

        # Tab 1: Segment breakdown table
        self.segment_table = QTableWidget(0, 10)
        self.segment_table.setHorizontalHeaderLabels(
            [
                "序号",
                "类型",
                "角色",
                "识别性别",
                "情感标签",
                "匹配音色",
                "语速",
                "语调",
                "停顿(ms)",
                "文本预览",
            ]
        )
        self.segment_table.setAlternatingRowColors(True)
        self.segment_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.segment_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        seg_header = self.segment_table.horizontalHeader()
        seg_header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        seg_header.setSectionResizeMode(9, QHeaderView.ResizeMode.Stretch)
        self.tabs.addTab(self.segment_table, "分句解析与韵律参数")

        # Tab 2: Character voice mapping panel
        self.cast_table = QTableWidget(0, 6)
        self.cast_table.setHorizontalHeaderLabels(
            ["角色名", "识别性别", "年龄原型", "出场次数", "判定依据", "配音音色（可手动覆盖）"]
        )
        self.cast_table.setAlternatingRowColors(True)
        self.cast_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        cast_header = self.cast_table.horizontalHeader()
        cast_header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        cast_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        cast_header.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)
        cast_header.resizeSection(5, 250)
        self.tabs.addTab(self.cast_table, "角色音色映射")

        # Tab 3: 12-Voice Library browser
        voice_tab = QWidget()
        voice_tab_layout = QVBoxLayout(voice_tab)
        voice_tab_layout.setContentsMargins(6, 6, 6, 6)
        self.voice_table = QTableWidget(0, 6)
        self.voice_table.setHorizontalHeaderLabels(
            ["音色名称", "Edge-TTS Voice ID", "性别", "年龄/定位", "角色原型", "风格说明"]
        )
        self.voice_table.setAlternatingRowColors(True)
        self.voice_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.voice_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        v_header = self.voice_table.horizontalHeader()
        v_header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        v_header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        voice_tab_layout.addWidget(self.voice_table, stretch=1)

        preview_row = QHBoxLayout()
        preview_row.addStretch()
        self.btn_preview_voice = QPushButton("试听选中音色")
        self.btn_preview_voice.clicked.connect(self.preview_selected_voice)
        preview_row.addWidget(self.btn_preview_voice)
        voice_tab_layout.addLayout(preview_row)

        self.tabs.addTab(voice_tab, f"音色库 ({self.registry.count()} 音色)")

        splitter.addWidget(self.tabs)
        splitter.setSizes([460, 860])
        root_layout.addWidget(splitter, stretch=1)

        # 3. Bottom Synthesis & Playback Bar
        bottom = QFrame()
        bottom.setObjectName("BottomBar")
        bottom_layout = QHBoxLayout(bottom)
        bottom_layout.setContentsMargins(14, 10, 14, 10)
        bottom_layout.setSpacing(10)

        self.btn_synthesize = QPushButton("开始流式合成")
        self.btn_synthesize.setObjectName("PrimaryButton")
        self.btn_synthesize.clicked.connect(self.start_synthesis)

        self.btn_play = QPushButton("播放 / 暂停")
        self.btn_play.setEnabled(False)
        self.btn_play.clicked.connect(self.toggle_playback)

        self.btn_stop = QPushButton("停止")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_playback)

        self.btn_export = QPushButton("导出章节有声书")
        self.btn_export.setObjectName("SuccessButton")
        self.btn_export.clicked.connect(self.export_audiobook)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("就绪")

        bottom_layout.addWidget(self.btn_synthesize)
        bottom_layout.addWidget(self.btn_play)
        bottom_layout.addWidget(self.btn_stop)
        bottom_layout.addWidget(self.progress_bar, stretch=1)
        bottom_layout.addWidget(self.btn_export)

        root_layout.addWidget(bottom)

        self.setCentralWidget(central)
        self.statusBar().showMessage("就绪 · 已加载 12 音色库")

    def _create_metric_card(self, title: str, initial: str) -> tuple[QFrame, QLabel]:
        card = QFrame(self)
        card.setObjectName("MetricCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(1)
        t = QLabel(title, card)
        t.setObjectName("MetricTitle")
        v = QLabel(initial, card)
        v.setObjectName("MetricValue")
        layout.addWidget(t)
        layout.addWidget(v)
        return card, v

    def _populate_voice_library_table(self) -> None:
        voices = self.registry.list_all()
        self.voice_table.setRowCount(len(voices))
        for row, v in enumerate(voices):
            gender_zh = "男" if v.gender == "male" else "女"
            role_tag = "旁白/角色" if v.is_narrator else "角色专用"
            items = [
                f"{v.display_name} ({v.locale})",
                v.voice_id,
                gender_zh,
                f"{v.age_group} · {role_tag}",
                v.role_label,
                f"{v.style_desc}（Mock 基频 {v.base_freq_hz:.0f}Hz）",
            ]
            for col, text in enumerate(items):
                self.voice_table.setItem(row, col, QTableWidgetItem(text))

    def load_sample_chapter(self) -> None:
        sample_path = PROJECT_ROOT / "samples" / "sample_chapter.txt"
        if sample_path.is_file():
            self.editor.setPlainText(sample_path.read_text(encoding="utf-8"))
            self.statusBar().showMessage(f"已载入内置示例章节: {sample_path.name}")
        else:
            self.editor.setPlainText(
                "“别动！”苏晴惊呼道。\n林枫轻声安慰道：“别怕，有我在。”"
            )

    def open_txt_file(self) -> None:
        filepath, _ = QFileDialog.getOpenFileName(
            self, "选择小说文本文件", str(PROJECT_ROOT), "文本文件 (*.txt);;所有文件 (*)"
        )
        if not filepath:
            return
        try:
            text = Path(filepath).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = Path(filepath).read_text(encoding="gb18030", errors="replace")
        self.editor.setPlainText(text)
        self.analyze_chapter()
        self.statusBar().showMessage(f"已加载并分析文件: {Path(filepath).name}")

    def _clear_editor(self) -> None:
        self.editor.clear()
        self.segment_table.setRowCount(0)
        self.cast_table.setRowCount(0)
        self._analysis_result = None
        self.editor_stats_label.setText("字数: 0 | 分段: 0")

    def analyze_chapter(self) -> AnalysisResult | None:
        raw_text = self.editor.toPlainText().strip()
        if not raw_text:
            self.statusBar().showMessage("请先输入或加载小说文本。")
            return None

        result = self.analyzer.analyze(raw_text, reset_cast_mentions=True)
        self._analysis_result = result
        self._refresh_segment_table()
        self._refresh_cast_table()

        self.editor_stats_label.setText(
            f"字数: {result.total_chars} | 总分段: {len(result.segments)} "
            f"(旁白 {result.narration_count} / 对话 {result.dialogue_count}) | "
            f"识别角色: {max(0, len(result.profiles()) - 1)}"
        )
        self.statusBar().showMessage(
            f"章节分析完成：共解析 {len(result.segments)} 段，"
            f"自动匹配 {len(result.profiles())} 组角色音色与 7 维情感韵律。"
        )
        return result

    def get_analysis_result(self) -> AnalysisResult | None:
        return self._analysis_result

    def _refresh_segment_table(self) -> None:
        result = self._analysis_result
        if result is None:
            return

        self.segment_table.setRowCount(len(result.segments))
        for row, seg in enumerate(result.segments):
            voice = self.registry.get(seg.voice_id)
            seg_type_zh = "对话" if seg.segment_type == "dialogue" else "旁白"
            gender_zh = {"male": "男", "female": "女"}.get(seg.gender, "未知")
            preview = seg.text if len(seg.text) <= 44 else f"{seg.text[:44]}…"

            values = [
                str(seg.index + 1),
                seg_type_zh,
                seg.speaker,
                gender_zh,
                seg.emotion_label,
                f"{voice.display_name} ({voice.voice_id})",
                seg.rate,
                seg.pitch,
                str(seg.pause_ms),
                preview,
            ]
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                if col in (0, 1, 3, 4, 6, 7, 8):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if col == 1:
                    bg = "#1E3A8A" if seg.segment_type == "dialogue" else "#334155"
                    item.setBackground(QColor(bg))
                    item.setForeground(QColor("#F8FAFC"))
                elif col == 4:
                    try:
                        emo_hex = EMOTION_COLORS[EmotionType(seg.emotion)]
                    except ValueError:
                        emo_hex = "#64748B"
                    item.setBackground(QColor(emo_hex))
                    item.setForeground(QColor("#FFFFFF"))
                self.segment_table.setItem(row, col, item)

    def _refresh_cast_table(self) -> None:
        result = self._analysis_result
        if result is None:
            return

        profiles = result.profiles()
        all_voices = self.registry.list_all()
        self.cast_table.setRowCount(len(profiles))

        for row, prof in enumerate(profiles):
            evidence_text = "、".join(prof.evidence[:4]) if prof.evidence else "默认规则"
            self.cast_table.setItem(row, 0, QTableWidgetItem(prof.name))
            self.cast_table.setItem(row, 1, QTableWidgetItem(prof.gender_zh))
            self.cast_table.setItem(row, 2, QTableWidgetItem(prof.age_zh))
            self.cast_table.setItem(row, 3, QTableWidgetItem(str(prof.mention_count)))
            self.cast_table.setItem(row, 4, QTableWidgetItem(evidence_text))

            combo = QComboBox()
            selected_idx = 0
            for idx, v in enumerate(all_voices):
                combo.addItem(v.label_with_gender(), v.voice_id)
                if v.voice_id == prof.voice_id:
                    selected_idx = idx
            combo.setCurrentIndex(selected_idx)
            speaker_name = prof.name
            combo.currentIndexChanged.connect(
                lambda _i, sp=speaker_name, cb=combo: self.override_character_voice(
                    sp, cb.currentData()
                )
            )
            self.cast_table.setCellWidget(row, 5, combo)

    def override_character_voice(self, speaker: str, voice_id: str) -> None:
        if not voice_id or self._analysis_result is None:
            return
        self._analysis_result.apply_voice_override(speaker, voice_id)
        self._refresh_segment_table()
        voice = self.registry.get(voice_id)
        self.statusBar().showMessage(
            f"已将角色「{speaker}」的配音切换为 {voice.display_name} ({voice.voice_id})"
        )

    def _build_engine(self) -> TTSEngine:
        mode = self.mode_combo.currentData() or "mock"
        workers = int(self.worker_spin.value())
        return TTSEngine(
            mode=mode,
            max_workers=workers,
            prefetch_window=max(workers * 2, 4),
            sample_rate=self.config.sample_rate,
            cache_dir=self.config.cache_dir,
            cache_max_items=self.config.cache_max_items,
            registry=self.registry,
        )

    def start_synthesis(self, target_wav_path: Path | None = None) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        if self._analysis_result is None:
            self.analyze_chapter()
        if self._analysis_result is None or not self._analysis_result.segments:
            return

        self.config.output_dir.mkdir(parents=True, exist_ok=True)
        if target_wav_path is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            wav_path = self.config.output_dir / f"zhidu_chapter_{stamp}.wav"
        else:
            wav_path = target_wav_path
        timeline_path = wav_path.with_suffix(".timeline.json")

        engine = self._build_engine()
        self.btn_synthesize.setEnabled(False)
        self.btn_export.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("并发预取合成中...")
        self.statusBar().showMessage(
            f"正在以 {engine.mode.upper()} 模式 ({engine.max_workers} 线程并发预取) 合成章节..."
        )

        self._worker = SynthesisWorker(
            engine=engine,
            segments=list(self._analysis_result.segments),
            wav_path=wav_path,
            timeline_path=timeline_path,
        )
        self._worker.progress.connect(self._on_synthesis_progress)
        self._worker.completed.connect(self._on_synthesis_completed)
        self._worker.failed.connect(self._on_synthesis_failed)
        self._worker.start()

    def _on_synthesis_progress(self, done: int, total: int, ttfa_ms: float) -> None:
        pct = int((done / max(1, total)) * 100)
        self.progress_bar.setValue(pct)
        self.progress_bar.setFormat(f"流式合成进度 {done}/{total} 分片 ({pct}%)")
        if done == 1:
            self.ttfa_value_label.setText(f"{ttfa_ms:.1f} ms")

    def _on_synthesis_completed(self, result: ChapterSynthesisResult) -> None:
        self._last_synthesis = result
        self.btn_synthesize.setEnabled(True)
        self.btn_export.setEnabled(True)
        self.progress_bar.setValue(100)
        self.progress_bar.setFormat(
            f"合成完成 · 音频时长 {result.audio_duration_ms / 1000.0:.1f}s"
        )

        self.ttfa_value_label.setText(f"{result.ttfa_ms:.1f} ms")
        self.total_value_label.setText(f"{result.total_ms:.1f} ms")
        self.cache_value_label.setText(f"{result.cache_hit_rate * 100:.0f} %")

        if result.wav_path and result.wav_path.is_file():
            self.btn_play.setEnabled(True)
            self.btn_stop.setEnabled(True)
            if self._player is not None:
                self._player.setSource(QUrl.fromLocalFile(str(result.wav_path)))

        fallback_note = (
            f"（{result.fallback_count} 个分片自动降级至 Mock）"
            if result.fallback_count > 0
            else ""
        )
        self.statusBar().showMessage(
            f"合成完成{fallback_note} · 输出: {result.wav_path} | 首包 {result.ttfa_ms:.1f}ms | 总耗时 {result.total_ms:.1f}ms"
        )

    def _on_synthesis_failed(self, err: str) -> None:
        self.btn_synthesize.setEnabled(True)
        self.btn_export.setEnabled(True)
        self.progress_bar.setFormat("合成失败")
        self.statusBar().showMessage(f"合成失败: {err}")
        QMessageBox.warning(self, "合成失败", f"语音合成过程中发生错误：\n{err}")

    def toggle_playback(self) -> None:
        if self._player is None or self._last_synthesis is None or not self._last_synthesis.wav_path:
            self.statusBar().showMessage("当前环境无可用音频播放设备或尚未合成音频。")
            return
        from PySide6.QtMultimedia import QMediaPlayer

        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
            self.statusBar().showMessage("已暂停朗读")
        else:
            self._player.play()
            self.statusBar().showMessage(f"正在朗读: {self._last_synthesis.wav_path.name}")

    def stop_playback(self) -> None:
        if self._player is not None:
            self._player.stop()
            self.statusBar().showMessage("已停止播放")

    def export_audiobook(self) -> None:
        self.config.output_dir.mkdir(parents=True, exist_ok=True)
        default_file = self.config.output_dir / "zhidu_audiobook.wav"
        filepath, _ = QFileDialog.getSaveFileName(
            self, "导出章节有声书 (WAV + 时间轴 JSON)", str(default_file), "WAV 音频 (*.wav)"
        )
        if not filepath:
            return
        self.start_synthesis(target_wav_path=Path(filepath))

    def preview_selected_voice(self) -> None:
        row = self.voice_table.currentRow()
        if row < 0:
            row = 0
        voices = self.registry.list_all()
        if row >= len(voices):
            return
        voice = voices[row]
        engine = self._build_engine()
        sample_seg = Segment(
            index=0,
            segment_type="dialogue",
            speaker=voice.display_name,
            text=f"你好，我是{voice.display_name}，欢迎体验智读智能小说朗读系统。",
            gender=voice.gender,
            age_group=voice.age_group,
            voice_id=voice.voice_id,
            emotion="neutral",
            emotion_label="平静",
            rate="+0%",
            pitch="+0Hz",
            pause_ms=250,
        )
        preview_wav = self.config.output_dir / f"preview_{voice.voice_id}.wav"
        res = engine.synthesize_chapter([sample_seg], output_wav_path=preview_wav)
        if self._player is not None and res.wav_path:
            self._player.setSource(QUrl.fromLocalFile(str(res.wav_path)))
            self._player.play()
        self.statusBar().showMessage(
            f"正在试听音色：{voice.display_name} ({voice.voice_id}) · 耗时 {res.total_ms:.1f}ms"
        )
