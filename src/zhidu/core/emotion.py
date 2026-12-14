"""Chinese text emotion classifier and adaptive prosody controller."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class EmotionType(str, Enum):
    """Seven supported emotional states for novel narration & dialogue."""

    NEUTRAL = "neutral"
    HAPPY = "happy"
    ANGRY = "angry"
    SAD = "sad"
    TENSE = "tense"
    SURPRISED = "surprised"
    GENTLE = "gentle"


EMOTION_LABELS_ZH: dict[EmotionType, str] = {
    EmotionType.NEUTRAL: "平静",
    EmotionType.HAPPY: "喜悦",
    EmotionType.ANGRY: "愤怒",
    EmotionType.SAD: "悲伤",
    EmotionType.TENSE: "紧张/悬疑",
    EmotionType.SURPRISED: "惊讶",
    EmotionType.GENTLE: "温柔",
}

EMOTION_COLORS: dict[EmotionType, str] = {
    EmotionType.NEUTRAL: "#64748B",
    EmotionType.HAPPY: "#10B981",
    EmotionType.ANGRY: "#EF4444",
    EmotionType.SAD: "#3B82F6",
    EmotionType.TENSE: "#F59E0B",
    EmotionType.SURPRISED: "#A855F7",
    EmotionType.GENTLE: "#EC4899",
}

# Distinct base prosody profile for each emotion: (rate_pct, pitch_hz, pause_ms)
_BASE_PROSODY: dict[EmotionType, tuple[int, int, int]] = {
    EmotionType.NEUTRAL: (0, 0, 320),
    EmotionType.HAPPY: (10, 6, 260),
    EmotionType.ANGRY: (16, 8, 200),
    EmotionType.SAD: (-15, -8, 560),
    EmotionType.TENSE: (12, -4, 220),
    EmotionType.SURPRISED: (18, 12, 190),
    EmotionType.GENTLE: (-10, 3, 440),
}

# Dialogue cue verbs (high weight: +2.6)
_CUE_LEXICON: dict[EmotionType, tuple[str, ...]] = {
    EmotionType.HAPPY: (
        "笑道", "大笑", "欢笑", "喜道", "欣喜", "眉开眼笑", "乐呵呵", "欢呼", "雀跃", "笑着",
    ),
    EmotionType.ANGRY: (
        "怒喝", "咆哮", "怒吼", "怒道", "厉声", "暴喝", "冷哼", "咬牙", "拍案", "呵斥",
        "怒斥", "冷笑", "喝道", "嘶吼", "暴怒",
    ),
    EmotionType.SAD: (
        "哽咽", "啜泣", "哭诉", "叹息", "长叹", "黯然", "悲声", "低泣", "落泪", "呜咽",
        "苦笑", "喃喃", "哀叹", "泪流", "抽泣",
    ),
    EmotionType.TENSE: (
        "急促", "压低声音", "颤声", "紧张", "警惕", "沉声", "冷峻", "凝重", "低喝", "急声",
        "催促", "屏息", "嘶声", "厉喝",
    ),
    EmotionType.SURPRISED: (
        "惊呼", "失声", "惊愕", "惊道", "愕然", "骇然", "尖叫", "大惊", "倒吸", "震惊",
        "瞠目", "吃惊",
    ),
    EmotionType.GENTLE: (
        "轻声", "柔声", "温声", "温和", "安慰", "抚慰", "微笑", "浅笑", "低语", "耳语",
        "细语", "叮嘱", "慈祥", "柔和", "轻笑",
    ),
}

# Content keywords (medium weight: +1.5)
_TEXT_LEXICON: dict[EmotionType, tuple[str, ...]] = {
    EmotionType.HAPPY: (
        "太好了", "哈哈", "开心", "高兴", "喜悦", "恭喜", "成功", "胜利", "终于赢了", "真棒",
        "愉快", "欣慰", "欢喜", "庆贺", "畅快", "妙极", "好极了", "笑颜", "春风得意",
    ),
    EmotionType.ANGRY: (
        "混账", "可恶", "找死", "放肆", "休想", "闭嘴", "滚开", "卑鄙", "无耻", "岂有此理",
        "该死", "决不饶", "愤怒", "怒火", "叛徒", "滚出去", "受死", "欺人太甚", "胡说八道",
        "竟敢", "找抽", "去死",
    ),
    EmotionType.SAD: (
        "对不起", "遗憾", "永别", "再见了", "可惜", "悲伤", "难过", "心痛", "眼泪", "泪水",
        "孤单", "寂寞", "失去", "死了", "离去", "绝望", "无力", "凄凉", "凋零", "陨落",
        "挽回", "愧疚", "悔恨", "苍凉",
    ),
    EmotionType.TENSE: (
        "小心", "快跑", "别动", "危险", "埋伏", "杀气", "黑影", "屏住呼吸", "来不及", "危机",
        "紧绷", "逼近", "陷阱", "刺客", "悬疑", "脚步声", "暗处", "屏息", "紧盯", "血腥",
        "致命", "戒备", "寒芒", "骤变",
    ),
    EmotionType.SURPRISED: (
        "什么", "怎么可能", "不可能", "居然", "竟然", "天哪", "不会吧", "当真", "难以置信",
        "何方神圣", "怎么会", "啊", "咦", "糟了", "竟然是", "莫非", "吓了一跳", "大吃一惊",
    ),
    EmotionType.GENTLE: (
        "别怕", "放心", "没事的", "有我在", "乖", "辛苦了", "慢慢来", "保重", "温暖", "安心",
        "陪伴", "柔和", "轻轻", "温柔", "莫要急躁", "不必惊慌", "歇息", "照顾好", "护你",
    ),
}


@dataclass(frozen=True)
class EmotionResult:
    """Classified emotion and resulting TTS prosody controls."""

    emotion: EmotionType
    label_zh: str
    score: float
    intensity: float  # 0.0 .. 1.0
    rate: str  # e.g., "+16%", "-15%"
    pitch: str  # e.g., "+8Hz", "-8Hz"
    pause_ms: int  # e.g., 180 .. 650
    signals: tuple[str, ...] = ()

    @property
    def rate_percent(self) -> int:
        return int(self.rate.replace("%", ""))

    @property
    def pitch_hz(self) -> int:
        return int(self.pitch.replace("Hz", ""))

    def prosody_summary(self) -> str:
        return f"语速 {self.rate} | 语调 {self.pitch} | 停顿 {self.pause_ms}ms"


def _format_signed(value: int, suffix: str) -> str:
    return f"+{value}{suffix}" if value >= 0 else f"{value}{suffix}"


class EmotionAnalyzer:
    """Rule + lexicon + punctuation emotion analyzer with prosody mapping."""

    def analyze(self, text: str, cue: str = "", is_dialogue: bool = True) -> EmotionResult:
        scores: dict[EmotionType, float] = {e: 0.0 for e in EmotionType}
        signals: list[str] = []

        # 1. Dialogue tag / cue verbs (strongest direct author intent)
        if cue:
            for emotion, words in _CUE_LEXICON.items():
                for word in words:
                    if word in cue:
                        scores[emotion] += 2.8
                        signals.append(f"动词:{word}")

        # 2. Content lexicon scoring
        for emotion, words in _TEXT_LEXICON.items():
            for word in words:
                if word in text:
                    scores[emotion] += 1.6
                    signals.append(f"词汇:{word}")

        # 3. Punctuation signals
        excl_count = text.count("！") + text.count("!")
        quest_count = text.count("？") + text.count("?")
        ellipsis_count = text.count("……") + text.count("...")

        if ("？！" in text or "！？" in text or "?!" in text or "!?" in text):
            scores[EmotionType.SURPRISED] += 1.8
            scores[EmotionType.ANGRY] += 0.8
            signals.append("标点:?!")
        else:
            if excl_count >= 2:
                scores[EmotionType.ANGRY] += 1.1
                scores[EmotionType.TENSE] += 0.9
                scores[EmotionType.SURPRISED] += 0.8
                signals.append(f"标点:！x{excl_count}")
            elif excl_count == 1:
                scores[EmotionType.ANGRY] += 0.5
                scores[EmotionType.TENSE] += 0.6
                scores[EmotionType.HAPPY] += 0.4
                scores[EmotionType.SURPRISED] += 0.5
                signals.append("标点:！")

            if quest_count >= 1:
                scores[EmotionType.SURPRISED] += 0.9
                scores[EmotionType.TENSE] += 0.4
                signals.append("标点:？")

        if ellipsis_count >= 1:
            scores[EmotionType.SAD] += 0.9
            scores[EmotionType.TENSE] += 0.5
            scores[EmotionType.GENTLE] += 0.4
            signals.append("标点:……")

        # Narration without strong emotion words stays calm more readily.
        threshold = 1.2 if is_dialogue else 1.5
        non_neutral = {k: v for k, v in scores.items() if k != EmotionType.NEUTRAL}
        best_emotion, best_score = max(non_neutral.items(), key=lambda item: item[1])

        if best_score < threshold:
            chosen = EmotionType.NEUTRAL
            intensity = 0.2
            best_score = 0.0
        else:
            chosen = best_emotion
            intensity = min(1.0, max(0.35, best_score / 5.0))

        base_rate, base_pitch, base_pause = _BASE_PROSODY[chosen]

        # Fine-grained intensity modulation keeping each emotion clearly separated.
        if chosen != EmotionType.NEUTRAL:
            extra_factor = intensity - 0.5  # -0.15 .. +0.5
            rate_val = round(base_rate + extra_factor * (4 if base_rate >= 0 else -4))
            pitch_val = round(base_pitch + extra_factor * (3 if base_pitch >= 0 else -3))
            pause_val = round(base_pause + extra_factor * (60 if base_pause >= 400 else -30))
        else:
            rate_val, pitch_val, pause_val = base_rate, base_pitch, base_pause

        # Narration slightly moderates extreme prosody swings for natural listening.
        if not is_dialogue and chosen != EmotionType.NEUTRAL:
            rate_val = round(rate_val * 0.75)
            pitch_val = round(pitch_val * 0.75)

        rate_val = max(-18, min(22, rate_val))
        pitch_val = max(-12, min(14, pitch_val))
        pause_val = max(180, min(650, pause_val))

        return EmotionResult(
            emotion=chosen,
            label_zh=EMOTION_LABELS_ZH[chosen],
            score=round(best_score, 2),
            intensity=round(intensity, 2),
            rate=_format_signed(rate_val, "%"),
            pitch=_format_signed(pitch_val, "Hz"),
            pause_ms=pause_val,
            signals=tuple(signals[:6]),
        )
