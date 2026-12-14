"""12-voice Chinese neural voice registry and character-to-voice matcher."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class VoiceProfile:
    """Metadata and acoustic profile for a single TTS voice."""

    voice_id: str
    display_name: str
    role_label: str
    gender: str  # "male" | "female"
    age_group: str  # "youth" | "young" | "mature" | "elder"
    locale: str
    is_narrator: bool
    archetypes: tuple[str, ...]
    style_desc: str
    # Offline Mock WAV synthesizer acoustic signature
    base_freq_hz: float
    timbre: str  # "deep" | "warm" | "bright" | "crisp" | "mellow" | "velvet"
    default_pitch_offset_hz: int = 0

    def label_with_gender(self) -> str:
        gender_zh = "男" if self.gender == "male" else "女"
        return f"{self.display_name}（{gender_zh} · {self.role_label}）"


DEFAULT_VOICES: tuple[VoiceProfile, ...] = (
    VoiceProfile(
        voice_id="zh-CN-YunjianNeural",
        display_name="云健",
        role_label="沉稳男旁白 / 豪迈武侠男",
        gender="male",
        age_group="mature",
        locale="zh-CN",
        is_narrator=True,
        archetypes=("narrator_male", "heroic_male", "mature_male"),
        style_desc="浑厚沉稳、富有叙事张力，适合武侠/玄幻旁白与豪迈男角",
        base_freq_hz=128.0,
        timbre="deep",
    ),
    VoiceProfile(
        voice_id="zh-CN-XiaoxiaoNeural",
        display_name="晓晓",
        role_label="温柔女旁白 / 温婉女主",
        gender="female",
        age_group="young",
        locale="zh-CN",
        is_narrator=True,
        archetypes=("narrator_female", "gentle_female", "young_female"),
        style_desc="细腻温暖、情感自然，适合言情旁白与温柔女主角",
        base_freq_hz=238.0,
        timbre="warm",
    ),
    VoiceProfile(
        voice_id="zh-CN-YunyangNeural",
        display_name="云扬",
        role_label="新闻朗读腔 / 悬疑播音男声",
        gender="male",
        age_group="mature",
        locale="zh-CN",
        is_narrator=True,
        archetypes=("narrator_news", "narrator_suspense", "mature_male"),
        style_desc="字正腔圆、冷峻克制，适合悬疑推理播音与正式旁白",
        base_freq_hz=140.0,
        timbre="crisp",
    ),
    VoiceProfile(
        voice_id="zh-CN-YunxiNeural",
        display_name="云希",
        role_label="青年男声 / 阳光男主",
        gender="male",
        age_group="young",
        locale="zh-CN",
        is_narrator=True,
        archetypes=("young_male", "protagonist_male", "narrator_youth"),
        style_desc="清朗干练、情绪鲜明，适合青年主角与轻小说旁白",
        base_freq_hz=158.0,
        timbre="bright",
    ),
    VoiceProfile(
        voice_id="zh-CN-XiaoyiNeural",
        display_name="晓伊",
        role_label="灵动少女",
        gender="female",
        age_group="youth",
        locale="zh-CN",
        is_narrator=False,
        archetypes=("lively_girl", "youth_female", "young_female"),
        style_desc="清脆灵动、语调轻快，适合古灵精怪的少女与师妹角色",
        base_freq_hz=274.0,
        timbre="bright",
    ),
    VoiceProfile(
        voice_id="zh-CN-YunxiaNeural",
        display_name="云夏",
        role_label="明朗少年男声",
        gender="male",
        age_group="youth",
        locale="zh-CN",
        is_narrator=False,
        archetypes=("youth_male", "young_male"),
        style_desc="朝气清亮、节奏活泼，适合少年角色与机灵随从",
        base_freq_hz=184.0,
        timbre="bright",
    ),
    VoiceProfile(
        voice_id="zh-TW-YunJheNeural",
        display_name="云哲",
        role_label="沧桑老者 / 沉厚台腔男",
        gender="male",
        age_group="elder",
        locale="zh-TW",
        is_narrator=False,
        archetypes=("elder_male", "mature_male", "dialect_tw"),
        style_desc="低沉徐缓、饱经沧桑，适合隐世高人、长老与前辈角色",
        base_freq_hz=104.0,
        timbre="mellow",
        default_pitch_offset_hz=-6,
    ),
    VoiceProfile(
        voice_id="zh-HK-HiuMaanNeural",
        display_name="晓曼",
        role_label="御姐女声 / 粤语特色",
        gender="female",
        age_group="mature",
        locale="zh-HK",
        is_narrator=False,
        archetypes=("royal_female", "mature_female", "dialect_hk"),
        style_desc="干练冷艳、气场十足，适合御姐、女强人与粤语特色角色",
        base_freq_hz=206.0,
        timbre="velvet",
    ),
    VoiceProfile(
        voice_id="zh-CN-liaoning-XiaobeiNeural",
        display_name="晓北",
        role_label="东北方言爽朗女声",
        gender="female",
        age_group="mature",
        locale="zh-CN-liaoning",
        is_narrator=False,
        archetypes=("dialect_dongbei", "mature_female", "lively_female"),
        style_desc="幽默爽快、极具东北地域特色，适合市井豪爽女性角色",
        base_freq_hz=224.0,
        timbre="crisp",
    ),
    VoiceProfile(
        voice_id="zh-CN-shaanxi-XiaoniNeural",
        display_name="晓妮",
        role_label="陕西方言飒爽女声",
        gender="female",
        age_group="mature",
        locale="zh-CN-shaanxi",
        is_narrator=False,
        archetypes=("dialect_shaanxi", "mature_female"),
        style_desc="质朴飒爽、西北韵味浓厚，适合江湖女侠与地域特色配角",
        base_freq_hz=216.0,
        timbre="warm",
    ),
    VoiceProfile(
        voice_id="zh-TW-HsiaoChenNeural",
        display_name="晓臻",
        role_label="台湾甜美女声",
        gender="female",
        age_group="young",
        locale="zh-TW",
        is_narrator=False,
        archetypes=("dialect_tw", "gentle_female", "young_female"),
        style_desc="轻柔甜美、语感绵软，适合温柔闺秀与台湾腔特色角色",
        base_freq_hz=256.0,
        timbre="mellow",
    ),
    VoiceProfile(
        voice_id="zh-HK-WanLungNeural",
        display_name="云龙",
        role_label="粤语沉厚男声 / 江湖枭雄",
        gender="male",
        age_group="elder",
        locale="zh-HK",
        is_narrator=False,
        archetypes=("dialect_hk", "elder_male", "heroic_male"),
        style_desc="醇厚威严、自带港片江湖气场，适合帮派大佬与长辈角色",
        base_freq_hz=112.0,
        timbre="deep",
    ),
)


class VoiceRegistry:
    """Registry managing all 12 Chinese TTS voices and deterministic cast matching."""

    def __init__(self, voices: Iterable[VoiceProfile] = DEFAULT_VOICES) -> None:
        self._voices: dict[str, VoiceProfile] = {v.voice_id: v for v in voices}
        self._ordered: tuple[VoiceProfile, ...] = tuple(self._voices.values())

    def list_all(self) -> list[VoiceProfile]:
        return list(self._ordered)

    def count(self) -> int:
        return len(self._ordered)

    def get(self, voice_id: str) -> VoiceProfile:
        if voice_id in self._voices:
            return self._voices[voice_id]
        return self._ordered[0]

    def has(self, voice_id: str) -> bool:
        return voice_id in self._voices

    def filter_by(
        self,
        *,
        gender: str | None = None,
        age_group: str | None = None,
        is_narrator: bool | None = None,
        archetype: str | None = None,
    ) -> list[VoiceProfile]:
        results: list[VoiceProfile] = []
        for voice in self._ordered:
            if gender is not None and voice.gender != gender:
                continue
            if age_group is not None and voice.age_group != age_group:
                continue
            if is_narrator is not None and voice.is_narrator != is_narrator:
                continue
            if archetype is not None and archetype not in voice.archetypes:
                continue
            results.append(voice)
        return results

    def get_narrator_voices(self) -> list[VoiceProfile]:
        return self.filter_by(is_narrator=True)

    def select_voice_for_character(
        self,
        *,
        gender: str,
        age_group: str = "young",
        used_voice_ids: set[str] | None = None,
        narrator_voice_id: str = "zh-CN-YunjianNeural",
    ) -> VoiceProfile:
        """Pick the best gender- and age-matched voice, preferring unused voices."""
        used = set(used_voice_ids or set())
        target_gender = gender if gender in {"male", "female"} else "male"

        # Prefer dialect-neutral Mandarin voices first unless needed for diversity.
        def _priority_key(v: VoiceProfile) -> tuple[int, int, int, int]:
            is_used = 1 if v.voice_id in used else 0
            is_same_as_narrator = 1 if v.voice_id == narrator_voice_id else 0
            age_mismatch = 0 if v.age_group == age_group else 1
            is_dialect = 1 if v.locale not in {"zh-CN"} else 0
            # For elders, allow zh-TW-YunJheNeural / zh-HK-WanLungNeural ahead of young Mandarin voices.
            if age_group == "elder":
                return (age_mismatch, is_used, is_same_as_narrator, is_dialect)
            return (is_used, age_mismatch, is_same_as_narrator, is_dialect)

        candidates = self.filter_by(gender=target_gender)
        if not candidates:
            candidates = self.list_all()

        candidates.sort(key=_priority_key)
        return candidates[0]


_DEFAULT_REGISTRY = VoiceRegistry()


def get_default_registry() -> VoiceRegistry:
    return _DEFAULT_REGISTRY
