# 智读 · 智能小说朗读系统 (Zhidu TTS)

基于 **Python / PySide6 / Edge-TTS / NLP 角色与情感分析 / 并发预取低延迟合成** 构建的桌面级中文有声小说智能朗读工作台。支持自动拆分旁白与角色对话、识别角色性别与年龄原型、分析 7 维文本情感并自适应调控语速/语调/停顿，同时内置 **12 种中文神经音色库** 与 **在线 Edge-TTS / 离线确定性 PCM WAV 双引擎自动降级** 机制。

---

## 核心特性

- **12 种中文神经音色库 (`src/zhidu/core/voices.py`)**：覆盖沉稳男旁白、温柔女旁白、新闻/悬疑播音男声、青年男主、灵动少女、明朗少年、沧桑老者、粤语御姐、东北/陕西/台湾/粤语地域特色等 12 个 `edge-tts` 音色，并为离线 `MockSynthesizer` 分配独立基频与泛音包络。
- **中文小说解析与角色性别/年龄自动识别 (`src/zhidu/core/nlp_parser.py`)**：
  - 兼容 `“...”`、`「...」`、`『...』`、`"... "` 等引号规范，准确分离旁白与对话，支持前置/后置引导语、插叙式双引号及指代消解（`她`/`他` 及双人交替对话补全）。
  - 结合称谓词典（小姐/少女/师妹 vs 公子/老者/将军）、语境代词和中文人名用字性别库，在全书级 `CharacterCast` 中持续累积证据并自动分配性别与年龄匹配的独立音色（支持界面手动覆盖）。
- **7 维文本情感分析与自适应韵律控制 (`src/zhidu/core/emotion.py`)**：融合对话引导动词（`怒喝`/`哽咽`/`轻声`/`惊呼`等）、情感词典与标点强度（`！`/`？`/`……`/`？！`），输出差异化的 `rate`（语速）、`pitch`（语调）与 `pause_ms`（段间停顿）。
- **低延迟流式语音合成引擎 (`src/zhidu/core/tts_engine.py`)**：采用 **句级分片 + `ThreadPoolExecutor` 有界预取窗口 + 内容哈希 LRU 磁盘缓存**，相较朴素串行阻塞合成实现 **>= 50% 的首包与总耗时延迟优化**，并支持章节有声书 `.wav` 拼接与 `.timeline.json` 时间轴导出。
- **PySide6 桌面工作台 & CLI 双形态 (`src/zhidu/ui/main_window.py`, `main.py`)**：可视化展示分句情感韵律表、角色音色下拉覆盖面板、12 音色试听浏览器与实时性能监控卡片；同时支持一键 CLI 批处理。

---

## 系统架构

```mermaid
flowchart LR
    A["中文小说文本 (.txt / 编辑器)"] --> B["NovelParser\n引号分句 · 说话人提取 · 指代消解"]
    B --> C["CharacterCast\n性别/年龄识别 · 12音色自动配对"]
    B --> D["EmotionAnalyzer\n7维情感打分 · 语速/语调/停顿控制"]
    C --> E["NovelAnalyzer\n带韵律参数的有序 Segment 列表"]
    D --> E
    E --> F["句级切分 chunk_segments"]
    F --> G["TTSEngine 并发预取池\nThreadPoolExecutor + 有界窗口"]
    G --> H{"LRU 磁盘缓存\nSHA-256 命中?"}
    H -- "命中 (<2ms)" --> K["有序流式音频块"]
    H -- "未命中" --> I{"APP_MODE"}
    I -- "live" --> J1["Edge-TTS 神经语音\n(失败自动回退 Mock)"]
    I -- "mock" --> J2["MockSynthesizer\n确定性多音色 PCM WAV"]
    J1 --> K
    J2 --> K
    K --> L["WAV 拼接 + timeline.json 导出\n& PySide6 桌面播控"]
```

---

## 内置 12 音色库总览

| 序号 | 名称 | Edge-TTS Voice ID | 性别 | 年龄/定位 | 角色原型与风格 | 离线基频 |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: |
| 1 | 云健 | `zh-CN-YunjianNeural` | 男 | mature (旁白/角色) | 沉稳男旁白 / 豪迈武侠男 | 128 Hz |
| 2 | 晓晓 | `zh-CN-XiaoxiaoNeural` | 女 | young (旁白/角色) | 温柔女旁白 / 温婉女主 | 238 Hz |
| 3 | 云扬 | `zh-CN-YunyangNeural` | 男 | mature (旁白/角色) | 新闻朗读腔 / 悬疑播音男声 | 140 Hz |
| 4 | 云希 | `zh-CN-YunxiNeural` | 男 | young (旁白/角色) | 青年男声 / 阳光男主 | 158 Hz |
| 5 | 晓伊 | `zh-CN-XiaoyiNeural` | 女 | youth (角色) | 灵动少女 | 274 Hz |
| 6 | 云夏 | `zh-CN-YunxiaNeural` | 男 | youth (角色) | 明朗少年男声 | 184 Hz |
| 7 | 云哲 | `zh-TW-YunJheNeural` | 男 | elder (角色) | 沧桑老者 / 沉厚台腔男 | 104 Hz |
| 8 | 晓曼 | `zh-HK-HiuMaanNeural` | 女 | mature (角色) | 御姐女声 / 粤语特色 | 206 Hz |
| 9 | 晓北 | `zh-CN-liaoning-XiaobeiNeural` | 女 | mature (角色) | 东北方言爽朗女声 | 224 Hz |
| 10 | 晓妮 | `zh-CN-shaanxi-XiaoniNeural` | 女 | mature (角色) | 陕西方言飒爽女声 | 216 Hz |
| 11 | 晓臻 | `zh-TW-HsiaoChenNeural` | 女 | young (角色) | 台湾甜美女声 | 256 Hz |
| 12 | 云龙 | `zh-HK-WanLungNeural` | 男 | elder (角色) | 粤语沉厚男声 / 江湖枭雄 | 112 Hz |

---

## 7 维情感韵律映射表

| 情感类别 (`EmotionType`) | 中文标签 | 基础语速 (`rate`) | 基础语调 (`pitch`) | 基础段间停顿 (`pause_ms`) | 典型触发信号 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `neutral` | 平静 | `+0%` | `+0Hz` | `320 ms` | 常规叙述与平稳对话 |
| `happy` | 喜悦 | `+10%` | `+6Hz` | `260 ms` | `欣喜道`/`大笑`、`太好了`/`哈哈` |
| `angry` | 愤怒 | `+16%` | `+8Hz` | `200 ms` | `怒喝`/`咆哮`、`混账`/`休想`、`！！` |
| `sad` | 悲伤 | `-15%` | `-8Hz` | `560 ms` | `哽咽`/`啜泣`、`对不起`/`凋零`、`……` |
| `tense` | 紧张/悬疑 | `+12%` | `-4Hz` | `220 ms` | `压低声音`/`颤声`、`别动`/`埋伏`/`黑影` |
| `surprised` | 惊讶 | `+18%` | `+12Hz` | `190 ms` | `惊呼`/`失声`、`怎么可能`/`什么`、`？！` |
| `gentle` | 温柔 | `-10%` | `+3Hz` | `440 ms` | `轻声`/`安慰道`、`别怕`/`有我在` |

> 注：引擎会根据情感置信度强度在安全边界（语速 `-18% ~ +22%`、语调 `-12Hz ~ +14Hz`、停顿 `180ms ~ 650ms`）内微调参数，并对旁白自动做幅度收敛以保证长听舒适度。

---

## 低延迟合成基准测试 (`scripts/benchmark_latency.py`)

在样本章节 `samples/sample_chapter.txt`（436 字 / 20 段 -> 21 句级分片，模拟云端 TTS 网络 I/O 模型：`RTT=120ms + 6ms/字`，`workers=4`）上的实测对比：

| 合成策略 | 首包延迟 (TTFA) | 总耗时 (Total) | TTFA 降幅 | 总耗时降幅 |
| :--- | :---: | :---: | :---: | :---: |
| 1. 朴素串行阻塞基线 | `5578.7 ms` | `5578.7 ms` | baseline | baseline |
| 2. 句级并发预取（冷启动） | `317.9 ms` | `1839.6 ms` | **-94.3%** | **-67.0%** |
| 3. 并发预取 + LRU 磁盘缓存命中 | `2.0 ms` | `17.5 ms` | **-100.0%** | **-99.7%** |

---

## 快速开始

### 1. 克隆与环境准备

```bash
git clone https://github.com/karry467/zhidu-tts.git
cd zhidu-tts
pip install -r requirements.txt
copy .env.example .env
```

> 说明：默认 `.env` 配置为 `APP_MODE=mock`，离线可 100% 稳定运行并生成多音色差异化 PCM WAV；如需启用微软在线神经语音，将 `APP_MODE` 设为 `live`（或在界面顶部下拉框直接切换），网络异常时自动无感回退至离线引擎。如需 `live` 模式拼接 `.wav`，请确保系统 `PATH` 中已安装 `ffmpeg`。

### 2. 启动桌面工作台 (GUI)

```bash
python main.py
```

### 3. 命令行一键分析与导出 (CLI)

```bash
# 查看内置 12 种音色
python main.py --list-voices

# 离线模式合成示例章节并导出 WAV + 时间轴 JSON
python main.py --cli samples/sample_chapter.txt --out output/demo.wav --mode mock

# 在线 Edge-TTS 神经语音模式（失败自动降级）
python main.py --cli samples/sample_chapter.txt --out output/demo_live.wav --mode live
```

### 4. 运行性能基准测试与全量单测

```bash
# 延迟优化基准测试（可加 --mode live 实测在线 Edge-TTS）
python scripts/benchmark_latency.py

# 全量单元测试（含无头 PySide6 GUI 冒烟测试）
python -m unittest discover -s tests -v
```

---

## 项目目录结构

```text
zhidu-tts/
├── main.py                        # 统一 GUI / CLI 启动入口
├── requirements.txt               # 最小依赖清单
├── .env.example                   # 环境变量配置模板
├── samples/
│   └── sample_chapter.txt         # 多角色、7 情感示例小说章节
├── scripts/
│   └── benchmark_latency.py       # 串行基线 vs 并发预取延迟压测脚本
├── src/zhidu/
│   ├── config.py                  # 配置与 .env 加载器
│   ├── core/
│   │   ├── voices.py              # 12 音色库与自动角色匹配
│   │   ├── nlp_parser.py          # 引号分句、说话人提取、性别/年龄识别、CharacterCast
│   │   ├── emotion.py             # 7 维情感分析与自适应韵律控制
│   │   ├── pipeline.py            # 章节分析编排管道
│   │   └── tts_engine.py          # 句级切分、并发预取池、LRU 磁盘缓存、WAV 拼接与时间轴
│   └── ui/
│       ├── styles.py              # 深色现代工作台 QSS 样式表
│       └── main_window.py         # PySide6 桌面朗读工作台
└── tests/
    ├── test_voices.py             # 12 音色库测试
    ├── test_nlp_parser.py         # 对话分割与角色性别识别测试
    ├── test_emotion.py            # 7 维情感与韵律映射测试
    ├── test_tts_engine.py         # >=50% 延迟优化、WAV 输出、LRU 缓存与降级测试
    └── test_cli_and_gui.py        # CLI 端到端 & 无头 PySide6 冒烟测试
```
