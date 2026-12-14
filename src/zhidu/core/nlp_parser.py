"""Chinese novel text parser with dialogue extraction and gender/age recognition."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .voices import VoiceRegistry, get_default_registry

NARRATOR_SPEAKER = "旁白"
UNKNOWN_SPEAKER = "未知角色"

_QUOTE_RE = re.compile(
    r"“([^”]+)”|「([^」]+)」|『([^』]+)』|\"([^\"]+)\""
)

# Common Chinese surnames (covers >90% of Chinese novel character names)
_COMMON_SURNAMES = set(
    "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
    "戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳酆鲍史唐"
    "费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄"
    "和穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁"
    "杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍"
    "虞万支柯昝管卢莫经房裘缪干解应宗丁宣贲邓郁单杭洪包诸左石崔吉钮龚"
    "程嵇邢滑裴陆荣翁荀羊於惠甄曲家封芮羿储靳汲邴糜松井段富巫乌焦巴弓"
    "牧隗山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘钭厉戎祖武符刘景詹束龙"
    "叶幸司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺屠蒙池乔阴郁胥能苍双"
    "闻莘党翟谭贡劳逄姬申扶堵冉宰郦雍却璩桑桂濮牛寿通边扈燕冀郏浦尚农"
    "温别庄晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾终暨居衡步都耿满弘"
    "匡国文寇广禄阙东欧殳沃利蔚越夔隆师巩厍聂晁勾敖融冷辛阚那简饶空曾"
    "毋沙乜养鞠须丰巢关蒯相查后荆红游竺权逯盖益桓公玄慕容欧阳司马东方上官"
)

_FEMALE_TITLES = (
    "大小姐", "二小姐", "小姐", "姑娘", "少女", "女子", "女人", "夫人", "太太", "公主",
    "王妃", "皇后", "妃子", "师妹", "师姐", "仙子", "圣女", "魔女", "女孩", "女生",
    "女士", "阿姨", "大娘", "婆婆", "奶奶", "母亲", "妈妈", "姐姐", "妹妹", "丫鬟",
    "侍女", "丫头", "女侠", "御姐", "女王", "老板娘", "掌柜娘", "郡主",
)

_MALE_TITLES = (
    "老者", "老人", "老头", "老伯", "老夫", "老祖", "先生", "公子", "少爷", "少年",
    "男子", "男人", "大叔", "爷爷", "父亲", "爸爸", "哥哥", "弟弟", "师兄", "师弟",
    "师父", "师尊", "掌门", "长老", "将军", "元帅", "王爷", "皇上", "陛下", "太子",
    "大侠", "剑客", "壮汉", "汉子", "大汉", "黑衣人", "护卫", "老板", "掌柜", "小二",
    "统领", "教主", "宗主", "前辈", "道长", "和尚", "大夫", "捕快", "侍卫",
)

_ALL_ROLE_TITLES = sorted(_FEMALE_TITLES + _MALE_TITLES, key=len, reverse=True)

_ELDER_MARKERS = (
    "老者", "老人", "老头", "老伯", "老夫", "长老", "爷爷", "奶奶", "婆婆", "老祖",
    "师尊", "前辈", "苍老", "白发", "白须", "鹤发", "拄杖", "老迈",
)
_YOUTH_MARKERS = (
    "少女", "少年", "女孩", "男孩", "小童", "丫头", "师妹", "小妹", "小弟", "蹦蹦跳跳",
    "天真", "稚嫩", "娇俏", "灵动", "小丫头",
)
_MATURE_MARKERS = (
    "将军", "元帅", "大叔", "夫人", "掌门", "统领", "王爷", "御姐", "女王", "黑衣人",
    "教主", "宗主", "威严", "沉厚", "冷艳", "大汉", "壮汉", "老板娘",
)

_FEMALE_GIVEN_CHARS = set(
    "晴雪瑶琳婉柔静雅萱涵琪婷妍娜丽芳敏琴秀兰梅莲蓉菲薇蕊珊莹颖嫣璃月灵儿"
    "欣怡茜梦露彤霓裳姝婵娥婧婕媛汐绾鸢芷若韵馨慧曼妮洁霞燕芸菁娇娥眉柳"
    "桃杏樱茉莉芙蕖黛娥媛婧紫嫣青瑶碧菡清婉书瑶"
)

_MALE_GIVEN_CHARS = set(
    "枫轩宇浩然博文字武强刚伟军杰峰磊涛明亮威龙虎豹鹏飞翔阳晨风雷剑锋战铁"
    "钢豪俊哲铭泽远航毅勇超辉凯斌森寒墨尘渊霄宸炎坤乾天辰羽策铮烈恒霆岳川"
    "震苍冥玄凌云昊天阳宏志远征烽狼枭霸魁"
)

_SPEECH_VERBS = sorted(
    (
        "压低声音说", "压低声音道", "忍不住喊道", "忍不住笑道", "忍不住问道",
        "轻声安慰道", "轻声说道", "轻声问道", "轻声叹道", "柔声说道", "柔声道",
        "冷冷地道", "冷冷说道", "沉声说道", "沉声问道", "沉声道", "厉声喝道",
        "怒声喝道", "失声惊呼", "大惊失色", "微微颔首", "缓缓开口", "缓缓说道",
        "冷哼一声", "轻叹一声", "苦笑一声", "冷笑一声", "大笑一声", "低喝一声",
        "惊呼道", "尖叫道", "怒喝道", "咆哮道", "怒吼道", "哽咽道", "哭诉道",
        "冷笑道", "苦笑道", "微笑道", "轻笑道", "大笑道", "欣喜道", "颤声道",
        "急声道", "急促道", "低声道", "轻声道", "温声道", "厉声道", "暴喝道",
        "叹息道", "长叹道", "喃喃道", "反问道", "质问道", "安慰道", "解释道",
        "叮嘱道", "提醒道", "回应道", "接话道", "附和道", "催促道", "喝问道",
        "怒斥道", "呵斥道", "传音道", "低语道", "自语道", "嘀咕道", "悲声道",
        "点头道", "摇头道", "颔首道", "起身道", "转身道", "抬头道", "拱手道",
        "笑道", "问道", "答道", "回道", "喊道", "叫道", "喝道", "吼道", "怒道",
        "叹道", "惊道", "喜道", "哭道", "哼道", "说道", "开口道", "出声道",
        "惊呼", "咆哮", "怒喝", "怒吼", "哽咽", "啜泣", "冷笑", "苦笑", "大笑",
        "微笑", "轻笑", "安慰", "质问", "反问", "叮嘱", "提醒", "叹息", "低语",
        "尖叫", "怒斥", "呵斥", "开口", "出声", "说道", "说", "道", "问", "喊", "叫",
    ),
    key=len,
    reverse=True,
)

_SPEECH_VERB_PATTERN = "|".join(re.escape(v) for v in _SPEECH_VERBS)

# Non-name words that frequently appear before speech verbs
_NON_NAMES = {
    "可是", "但是", "然后", "突然", "忽然", "这时", "此时", "于是", "竟然", "居然",
    "其实", "原来", "不过", "声音", "话音", "空气", "人群", "众人", "房间", "大殿",
    "门外", "身后", "眼中", "心里", "心中", "脸上", "语气", "神色", "目光", "眉头",
    "手里", "脚下", "一声", "一阵", "一道", "一个", "众人", "大家", "周围", "四周",
    "片刻", "须臾", "半晌", "良久", "终于", "立刻", "顿时", "瞬间", "猛地", "缓缓",
    "微微", "轻轻", "冷冷", "淡淡", "默默", "悄悄", "暗暗", "连忙", "急忙", "赶紧",
    "忍不住", "不由得", "只见", "只听", "却见", "忽听", "耳边", "前方", "远处", "暗处",
    "风声", "雨声", "脚步", "剑气", "寒芒", "黑夜", "夜色", "月光", "火光", "殿内",
    "屋外", "院中", "路边", "一旁", "旁边", "对面", "眼前", "此时此刻", "说罢", "话落",
    "言罢", "见状", "闻言", "听罢", "心里", "嘴角", "眼角", "眼眶", "眉头", "手掌",
    "长剑", "佩剑", "目光", "身影", "人影", "不知", "不知谁", "有人", "仿佛", "似乎",
}

_STOP_PREFIXES = (
    "却见", "只见", "只听", "忽听", "此时", "这时", "忽然", "突然", "顿时", "立刻",
    "见状", "闻言", "听罢", "说罢", "话落", "与此同时", "下一刻", "刹那间", "片刻后",
    "另一边", "一旁", "身旁", "身后", "门外", "殿内", "大殿中", "那名", "那位", "这位",
    "这名", "一名", "一位", "只因", "而", "但", "可", "却", "只", "就", "便", "又", "也",
)

_PRONOUN_MALE = {"他", "男子", "那人"}
_PRONOUN_FEMALE = {"她", "女子"}

# Leading adverbs/modifiers stripped when hunting a speaker name before a speech verb
_ADVERB_RE = re.compile(
    r"(?:微微|缓缓|突然|忽然|猛地|轻轻|冷冷地|冷冷|低声|大声|忍不住|连忙|急忙|"
    r"点头|摇头|低头|仰头|抬头|回头|转身|起身|坐下|上前|后退|伸手|抬手|招手|"
    r"拍手|拱手|抱拳|挑眉|睁眼|闭眼|瞪眼|抿嘴|撇嘴|叹气|握拳|拔剑|收剑|嗤笑|"
    r"愣住|一愣|一惊|一震|皱眉|咬牙|眼眶一红|眼眶泛红|深吸一口气|脸色一变|脸色微变|"
    r"大步走来|大步上前|快步走来|蹦蹦跳跳地跑过来|蹦蹦跳跳地|拔出长剑|挥手|"
    r"摆了摆手|拍了拍|摸了摸|指着|盯着|看着|望着|朝|向|对|给|一字一顿地|"
    r"冷哼一声|轻叹一声|神色一凝|眼神一凛|嘴角上扬|眉头紧锁|微微一笑|"
    r"忍不住|不由得|不禁|浑身一颤|身躯一震|气急败坏地|满脸欣喜地|怒不可遏地|"
    r"声音颤抖地|沙哑着嗓子|压低了声音|紧握长剑)"
)

_CLAUSE_SPLIT_RE = re.compile(r"[。！？!?；;\n]+")
_SUBCLAUSE_SPLIT_RE = re.compile(r"[，,、：:]+")


@dataclass
class CharacterProfile:
    """Persistent per-book character record with gender, age, and voice assignment."""

    name: str
    gender: str = "unknown"  # "male" | "female" | "unknown"
    age_group: str = "young"  # "youth" | "young" | "mature" | "elder"
    voice_id: str = ""
    manual_override: bool = False
    mention_count: int = 0
    male_score: float = 0.0
    female_score: float = 0.0
    age_votes: dict[str, int] = field(default_factory=dict)
    evidence: list[str] = field(default_factory=list)

    @property
    def gender_zh(self) -> str:
        return {"male": "男", "female": "女"}.get(self.gender, "未知")

    @property
    def age_zh(self) -> str:
        return {
            "youth": "少年/少女",
            "young": "青年",
            "mature": "成熟",
            "elder": "长者",
        }.get(self.age_group, "青年")


@dataclass
class Segment:
    """Single ordered narration or dialogue segment parsed from a novel chapter."""

    index: int
    segment_type: str  # "narration" | "dialogue"
    speaker: str
    text: str
    cue: str = ""
    gender: str = "unknown"
    age_group: str = "young"
    voice_id: str = ""
    emotion: str = "neutral"
    emotion_label: str = "平静"
    rate: str = "+0%"
    pitch: str = "+0Hz"
    pause_ms: int = 320


def infer_gender_and_age(
    name: str, context: str = ""
) -> tuple[float, float, str | None, list[str]]:
    """Return (male_score, female_score, age_hint, evidence_tags) for a speaker name."""
    male_score = 0.0
    female_score = 0.0
    age_hint: str | None = None
    evidence: list[str] = []

    if name in _PRONOUN_FEMALE:
        female_score += 3.0
        evidence.append("代词:她")
    elif name in _PRONOUN_MALE:
        male_score += 3.0
        evidence.append("代词:他")

    # 1. Explicit role/title lexicon in character name
    for title in _FEMALE_TITLES:
        if title in name:
            female_score += 3.5
            evidence.append(f"称谓:{title}")
            break
    for title in _MALE_TITLES:
        if title in name:
            male_score += 3.5
            evidence.append(f"称谓:{title}")
            break

    # 2. Age markers in name or local context
    combined = f"{name} {context}"
    for marker in _ELDER_MARKERS:
        if marker in combined:
            age_hint = "elder"
            evidence.append(f"年龄:{marker}")
            break
    if age_hint is None:
        for marker in _YOUTH_MARKERS:
            if marker in combined:
                age_hint = "youth"
                evidence.append(f"年龄:{marker}")
                break
    if age_hint is None:
        for marker in _MATURE_MARKERS:
            if marker in combined:
                age_hint = "mature"
                evidence.append(f"年龄:{marker}")
                break

    # 3. Context role/pronoun hints when name appears alongside role words
    if context:
        for title in _FEMALE_TITLES:
            if f"{title}{name}" in context or f"{name}{title}" in context:
                female_score += 3.0
                evidence.append(f"语境称谓:{title}")
                break
        for title in _MALE_TITLES:
            if f"{title}{name}" in context or f"{name}{title}" in context:
                male_score += 3.0
                evidence.append(f"语境称谓:{title}")
                break
        # Check unambiguous pronouns within the same paragraph when only one gender pronoun appears
        has_she = "她" in context
        has_he = "他" in context
        if has_she and not has_he:
            female_score += 1.6
            evidence.append("语境代词:她")
        elif has_he and not has_she:
            male_score += 1.6
            evidence.append("语境代词:他")

    # 4. Chinese given-name character lexicon
    given_part = _extract_given_name(name)
    for ch in given_part:
        if ch in _FEMALE_GIVEN_CHARS:
            female_score += 1.8
            evidence.append(f"名字用字:{ch}(女)")
        if ch in _MALE_GIVEN_CHARS:
            male_score += 1.8
            evidence.append(f"名字用字:{ch}(男)")

    # Nickname prefix "小X" often hints youth unless elder markers already present
    if len(name) == 2 and name.startswith("小") and age_hint is None:
        age_hint = "youth"
        evidence.append("昵称:小字辈")

    return male_score, female_score, age_hint, evidence


def _extract_given_name(name: str) -> str:
    """Strip surname or title suffix to isolate Chinese given-name characters."""
    cleaned = name
    for title in _ALL_ROLE_TITLES:
        if cleaned.endswith(title) and len(cleaned) > len(title):
            cleaned = cleaned[: -len(title)]
            break
        if cleaned.startswith(title) and len(cleaned) > len(title):
            cleaned = cleaned[len(title) :]
            break

    if len(cleaned) == 2 and cleaned[0] in {"小", "阿", "老"}:
        return cleaned[1:]
    if len(cleaned) >= 2 and cleaned[0] in _COMMON_SURNAMES:
        return cleaned[1:]
    return cleaned


class CharacterCast:
    """Persistent per-book cast registry ensuring consistent character voice mapping."""

    def __init__(
        self,
        registry: VoiceRegistry | None = None,
        narrator_voice_id: str = "zh-CN-YunjianNeural",
    ) -> None:
        self.registry = registry or get_default_registry()
        self.narrator_voice_id = narrator_voice_id
        self._profiles: dict[str, CharacterProfile] = {
            NARRATOR_SPEAKER: CharacterProfile(
                name=NARRATOR_SPEAKER,
                gender=self.registry.get(narrator_voice_id).gender,
                age_group=self.registry.get(narrator_voice_id).age_group,
                voice_id=narrator_voice_id,
                manual_override=False,
                mention_count=0,
                evidence=["默认旁白"],
            )
        }

    def set_narrator_voice(self, voice_id: str) -> None:
        if not self.registry.has(voice_id):
            return
        self.narrator_voice_id = voice_id
        voice = self.registry.get(voice_id)
        narr = self._profiles[NARRATOR_SPEAKER]
        narr.voice_id = voice_id
        narr.gender = voice.gender
        narr.age_group = voice.age_group
        narr.manual_override = True

    def set_voice_override(self, name: str, voice_id: str) -> None:
        if not self.registry.has(voice_id):
            return
        if name == NARRATOR_SPEAKER:
            self.set_narrator_voice(voice_id)
            return
        profile = self._profiles.get(name)
        if profile is None:
            voice = self.registry.get(voice_id)
            profile = CharacterProfile(
                name=name,
                gender=voice.gender,
                age_group=voice.age_group,
                voice_id=voice_id,
                manual_override=True,
            )
            self._profiles[name] = profile
        else:
            profile.voice_id = voice_id
            profile.manual_override = True

    def clear_mentions(self) -> None:
        """Reset per-analysis mention counts while keeping manual voice overrides."""
        preserved: dict[str, CharacterProfile] = {}
        for name, profile in self._profiles.items():
            if name == NARRATOR_SPEAKER or profile.manual_override:
                profile.mention_count = 0
                preserved[name] = profile
        self._profiles = preserved

    def register_or_update(self, name: str, context: str = "") -> CharacterProfile:
        if name == NARRATOR_SPEAKER:
            self._profiles[NARRATOR_SPEAKER].mention_count += 1
            return self._profiles[NARRATOR_SPEAKER]

        profile = self._profiles.get(name)
        if profile is None:
            profile = CharacterProfile(name=name)
            self._profiles[name] = profile

        profile.mention_count += 1
        m_score, f_score, age_hint, ev = infer_gender_and_age(name, context)
        profile.male_score += m_score
        profile.female_score += f_score
        if age_hint:
            profile.age_votes[age_hint] = profile.age_votes.get(age_hint, 0) + 1
        for tag in ev:
            if tag not in profile.evidence:
                profile.evidence.append(tag)

        if profile.female_score > profile.male_score and profile.female_score >= 1.2:
            profile.gender = "female"
        elif profile.male_score > profile.female_score and profile.male_score >= 1.2:
            profile.gender = "male"
        elif profile.gender == "unknown":
            profile.gender = "unknown"

        if profile.age_votes:
            profile.age_group = max(
                profile.age_votes.items(), key=lambda item: item[1]
            )[0]

        if not profile.manual_override:
            used_ids = {
                p.voice_id
                for cname, p in self._profiles.items()
                if cname != name and p.voice_id
            }
            # Re-select if not yet assigned or if detected gender no longer matches current voice
            need_assign = not profile.voice_id
            if profile.voice_id and profile.gender in {"male", "female"}:
                current_voice = self.registry.get(profile.voice_id)
                if current_voice.gender != profile.gender:
                    need_assign = True
                elif (
                    profile.age_group == "elder"
                    and current_voice.age_group != "elder"
                ):
                    need_assign = True
                elif (
                    profile.age_group == "youth"
                    and current_voice.age_group != "youth"
                    and profile.gender == "female"
                ):
                    need_assign = True

            if need_assign:
                chosen = self.registry.select_voice_for_character(
                    gender=profile.gender if profile.gender != "unknown" else "male",
                    age_group=profile.age_group,
                    used_voice_ids=used_ids,
                    narrator_voice_id=self.narrator_voice_id,
                )
                profile.voice_id = chosen.voice_id

        return profile

    def get(self, name: str) -> CharacterProfile | None:
        return self._profiles.get(name)

    def all_profiles(self) -> list[CharacterProfile]:
        narr = self._profiles[NARRATOR_SPEAKER]
        others = [
            p for name, p in self._profiles.items() if name != NARRATOR_SPEAKER
        ]
        others.sort(key=lambda p: (-p.mention_count, p.name))
        return [narr] + others


class NovelParser:
    """Parse raw Chinese novel chapters into ordered narration/dialogue segments."""

    def __init__(self, cast: CharacterCast | None = None) -> None:
        self.cast = cast or CharacterCast()

    def parse(self, raw_text: str) -> list[Segment]:
        paragraphs = [p.strip() for p in re.split(r"\r?\n+", raw_text) if p.strip()]
        segments: list[Segment] = []

        recent_speakers: list[str] = []
        last_male_speaker: str | None = None
        last_female_speaker: str | None = None
        pending_subject: str | None = None

        for para in paragraphs:
            matches = list(_QUOTE_RE.finditer(para))
            if not matches:
                # Pure narration paragraph
                subj = self._extract_subject_from_clause(para)
                if subj and subj not in _PRONOUN_MALE and subj not in _PRONOUN_FEMALE:
                    pending_subject = subj
                    prof = self.cast.register_or_update(subj, para)
                    if prof.gender == "male":
                        last_male_speaker = subj
                    elif prof.gender == "female":
                        last_female_speaker = subj

                narr_profile = self.cast.register_or_update(NARRATOR_SPEAKER)
                segments.append(
                    Segment(
                        index=len(segments),
                        segment_type="narration",
                        speaker=NARRATOR_SPEAKER,
                        text=para,
                        gender=narr_profile.gender,
                        age_group=narr_profile.age_group,
                        voice_id=narr_profile.voice_id,
                    )
                )
                continue

            # Split paragraph into interleaved narration chunks and dialogue quotes
            cursor = 0
            para_speaker: str | None = None
            para_cue: str = ""

            for idx, match in enumerate(matches):
                before = para[cursor : match.start()].strip()
                quote_text = next(g for g in match.groups() if g is not None).strip()
                next_start = matches[idx + 1].start() if idx + 1 < len(matches) else len(para)
                after = para[match.end() : next_start].strip()

                if before:
                    narr_profile = self.cast.register_or_update(NARRATOR_SPEAKER)
                    segments.append(
                        Segment(
                            index=len(segments),
                            segment_type="narration",
                            speaker=NARRATOR_SPEAKER,
                            text=before,
                            gender=narr_profile.gender,
                            age_group=narr_profile.age_group,
                            voice_id=narr_profile.voice_id,
                        )
                    )

                speaker_raw, cue_before = self._extract_speaker_and_cue(before, is_before=True)
                speaker_after, cue_after = self._extract_speaker_and_cue(after, is_before=False)

                chosen_raw: str | None = None
                chosen_cue = cue_before or cue_after

                if speaker_raw:
                    chosen_raw = speaker_raw
                    chosen_cue = cue_before or cue_after
                elif speaker_after:
                    chosen_raw = speaker_after
                    chosen_cue = cue_after or cue_before
                elif para_speaker:
                    chosen_raw = para_speaker
                    chosen_cue = chosen_cue or para_cue
                elif pending_subject:
                    chosen_raw = pending_subject
                elif len(recent_speakers) >= 2:
                    # Turn-taking fallback between the two most recent speakers
                    chosen_raw = recent_speakers[-2]
                elif len(recent_speakers) == 1:
                    chosen_raw = recent_speakers[-1]

                speaker = self._resolve_pronoun(
                    chosen_raw,
                    last_male=last_male_speaker,
                    last_female=last_female_speaker,
                )

                # Local context for gender/age inference: before + after + quote
                local_ctx = f"{before} {after}".strip()
                profile = self.cast.register_or_update(speaker, local_ctx)

                if speaker != UNKNOWN_SPEAKER:
                    para_speaker = speaker
                    para_cue = chosen_cue
                    pending_subject = None
                    if not recent_speakers or recent_speakers[-1] != speaker:
                        recent_speakers.append(speaker)
                        if len(recent_speakers) > 6:
                            recent_speakers.pop(0)
                    if profile.gender == "male":
                        last_male_speaker = speaker
                    elif profile.gender == "female":
                        last_female_speaker = speaker

                segments.append(
                    Segment(
                        index=len(segments),
                        segment_type="dialogue",
                        speaker=speaker,
                        text=quote_text,
                        cue=chosen_cue,
                        gender=profile.gender,
                        age_group=profile.age_group,
                        voice_id=profile.voice_id,
                    )
                )

                cursor = match.end()

            tail = para[cursor:].strip()
            if tail:
                narr_profile = self.cast.register_or_update(NARRATOR_SPEAKER)
                segments.append(
                    Segment(
                        index=len(segments),
                        segment_type="narration",
                        speaker=NARRATOR_SPEAKER,
                        text=tail,
                        gender=narr_profile.gender,
                        age_group=narr_profile.age_group,
                        voice_id=narr_profile.voice_id,
                    )
                )

        # Sync final gender/age/voice_id from cast back to all segments (since later
        # paragraphs may have revealed a character's gender/age via pronouns or titles).
        for seg in segments:
            prof = self.cast.get(seg.speaker)
            if prof is not None:
                seg.gender = prof.gender
                seg.age_group = prof.age_group
                seg.voice_id = prof.voice_id

        return segments

    def _resolve_pronoun(
        self,
        raw_speaker: str | None,
        *,
        last_male: str | None,
        last_female: str | None,
    ) -> str:
        if not raw_speaker:
            return UNKNOWN_SPEAKER
        if raw_speaker in _PRONOUN_FEMALE:
            return last_female or "神秘女子"
        if raw_speaker in _PRONOUN_MALE:
            return last_male or "神秘男子"
        return raw_speaker

    def _extract_speaker_and_cue(
        self, text: str, *, is_before: bool
    ) -> tuple[str | None, str]:
        if not text:
            return None, ""

        clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(text) if c.strip()]
        if not clauses:
            return None, ""

        target_clause = clauses[-1] if is_before else clauses[0]
        cue = self._extract_cue(target_clause)

        # Try subclauses near the quote first, then fallback to earlier subclause subject.
        subclauses = [s.strip() for s in _SUBCLAUSE_SPLIT_RE.split(target_clause) if s.strip()]
        if is_before:
            order = list(reversed(subclauses))
        else:
            order = subclauses

        for sub in order:
            candidate = self._extract_name_from_subclause(sub, require_verb=False)
            if candidate:
                if not cue:
                    cue = self._extract_cue(sub)
                return candidate, cue

        # Fallback: inspect adjacent clause if immediate clause had only narration/sound
        if not is_before and len(clauses) > 1:
            candidate = self._extract_subject_from_clause(clauses[1])
            if candidate:
                return candidate, cue

        return None, cue

    def _extract_cue(self, clause: str) -> str:
        matches: list[str] = []
        for verb in _SPEECH_VERBS:
            if verb in clause:
                matches.append(verb)
                if len(matches) >= 2:
                    break
        return " ".join(matches)

    def _extract_subject_from_clause(self, clause: str) -> str | None:
        subclauses = [s.strip() for s in _SUBCLAUSE_SPLIT_RE.split(clause) if s.strip()]
        for sub in subclauses[:2]:
            name = self._extract_name_from_subclause(sub, require_verb=False)
            if name:
                return name
        return None

    def _extract_name_from_subclause(
        self, sub: str, *, require_verb: bool = False
    ) -> str | None:
        cleaned = sub.strip("：:，,、 \t—…")
        if not cleaned:
            return None

        # Strip common leading discourse prefixes ("这时", "只见", "那名"...)
        changed = True
        while changed:
            changed = False
            for prefix in _STOP_PREFIXES:
                if cleaned.startswith(prefix) and len(cleaned) > len(prefix):
                    cleaned = cleaned[len(prefix) :].strip()
                    changed = True
                    break

        if not cleaned:
            return None

        # 0. Handle attributive modifier phrases like "白发苍苍的玄机老者..." or "身穿黑衣的男子..."
        if "的" in cleaned:
            parts_de = cleaned.split("的", 1)
            after_de = parts_de[1].strip()
            if after_de and len(parts_de[0]) <= 12:
                # Avoid recursing infinitely; check if the head after "的" is a character/title
                tail_candidate = self._extract_name_from_subclause(
                    after_de, require_verb=require_verb
                )
                if tail_candidate:
                    return tail_candidate

        # 1. Direct leading pronoun ("她惊呼道", "他冷笑道")
        if cleaned[0] in {"她", "他"}:
            return cleaned[0]

        # 2. Check existing known cast members appearing at the start of the subclause
        for known in sorted(
            (n for n in self.cast._profiles if n not in {NARRATOR_SPEAKER, UNKNOWN_SPEAKER}),
            key=len,
            reverse=True,
        ):
            if cleaned.startswith(known):
                return known

        # 3. Pattern: "<RoleTitle><Name>" like "少女小璃" or "老者玄机"
        for title in _ALL_ROLE_TITLES:
            if cleaned.startswith(title):
                rest = cleaned[len(title) :]
                # Check if followed by a 2-char name like "小璃" or "林枫"
                m_follow = re.match(r"^([\u4e00-\u9fff]{2})", rest)
                if m_follow:
                    cand_name = m_follow.group(1)
                    if self._is_likely_person_name(cand_name):
                        return cand_name
                return title

        # 4. Pattern: "<Surname><Title>" like "赵将军", "苏小姐", "林公子", "王大叔"
        for title in _ALL_ROLE_TITLES:
            m = re.match(rf"^([\u4e00-\u9fff]{{1,2}}{re.escape(title)})", cleaned)
            if m:
                cand = m.group(1)
                if cand[0] in _COMMON_SURNAMES or len(cand) <= 4:
                    if cand[:2] not in _NON_NAMES:
                        return cand

        # 5. Pattern: "<Name><Adverb/Action><SpeechVerb>"
        verb_match = re.search(rf"({_SPEECH_VERB_PATTERN})", cleaned)
        prefix_zone = cleaned[: verb_match.start()] if verb_match else cleaned
        if require_verb and not verb_match:
            return None

        # Remove trailing adverbial modifiers from prefix_zone
        head = _ADVERB_RE.split(prefix_zone)[0].strip("的着了地得 ")
        if not head:
            head = prefix_zone.strip("的着了地得 ")

        # Check leading 3-char or 2-char person name
        m_cn = re.match(r"^([\u4e00-\u9fff]{2,4})", head)
        if m_cn:
            raw_token = m_cn.group(1)
            # Try exact role title inside token first (e.g., "玄机老者")
            for title in _ALL_ROLE_TITLES:
                if raw_token.endswith(title) and len(raw_token) <= 4:
                    if raw_token[:2] not in _NON_NAMES:
                        return raw_token
            # Try 3-char name then 2-char name
            for length in (3, 2):
                if len(raw_token) >= length:
                    cand = raw_token[:length]
                    if self._is_likely_person_name(cand):
                        return cand

        return None

    def _is_likely_person_name(self, token: str) -> bool:
        if len(token) < 2 or len(token) > 3:
            return False
        if token in _NON_NAMES:
            return False
        if any(token.startswith(p) for p in ("一", "这", "那", "不", "没", "正", "在", "被", "把", "将")):
            return False
        # Reject tokens ending in verbs/particles
        if token[-1] in set("说道问喊叫笑叹看望盯指走跑站坐起落来去得地着了过中内外前后上下里边"):
            return False
        if token[0] in {"小", "阿"} and len(token) == 2:
            return True
        if token[0] in _COMMON_SURNAMES:
            # For 3-char candidate, verify the 3rd char isn't a common verb/adverb starter
            if len(token) == 3 and token[2] in set(
                "微缓突忽猛轻冷低大怒急沉厉惊柔暗点摇仰抬回转起坐伸挥摆拍拱抱皱挑睁闭瞪抿撇叹咬握拔收愣望看盯听笑哭喊叫说问走跑站冲跳扑退进出"
            ):
                return False
            return True
        return False
