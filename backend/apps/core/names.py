"""Member names on the English site.

A nickname written in Chinese is shown on the English site in pinyin ("张浩" becomes "Zhang Hao").
Members can change the spelling in their settings (`User.name_latin`). Latin-script names are shown as
written on both sites: they are names, not interface text.
"""

from __future__ import annotations

import re
from typing import Any

from django.utils import translation
from pypinyin import lazy_pinyin

HAN = re.compile(r"[㐀-鿿]")
_RUNS = re.compile(r"([㐀-鿿]+)")

# Common single-character surnames, and compound ones. A two- or three-character name that starts
# with one reads as surname + given name ("Li Na", "Zhang Haoran"); anything else as a nickname.
SURNAMES = set(
    "王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢"
    "姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤常温康施"
    "文牛樊葛邢安齐易乔伍庞颜倪庄聂章鲁岳翟殷詹申欧耿关兰焦俞左柳甘祝包宁尚符舒阮柯纪梅童凌毕单季裴霍涂成苗谷"
    "盛曲翁冉骆蓝路游辛靳管柴蒙鲍华喻祁蒲房滕屈饶解牟艾尤阳时穆农司卓古吉缪简车项连芦麦褚娄窦戚岑景党宫费卜冷晏"
    "席卫米柏宗瞿桂全佟应臧闵苟邬边卞姬师和仇栾隋商刁沙荣巫寇桑郎甄丛仲虞敖巩明佘池查麻苑迟邝"
)
# Surnames read differently from the character's everyday reading
SURNAME_READINGS = {
    "曾": "zeng", "单": "shan", "解": "xie", "仇": "qiu", "区": "ou", "查": "zha", "朴": "piao", "盖": "ge",
    "乐": "yue", "覃": "qin", "缪": "miao", "翟": "zhai", "召": "shao", "种": "chong", "秘": "bi",
    "尉迟": "yuchi", "长孙": "zhangsun",
}  # fmt: skip
COMPOUND_SURNAMES = set("欧阳 司马 诸葛 上官 东方 皇甫 慕容 令狐 司徒 夏侯 公孙 尉迟 长孙".split())


def has_han(text: str) -> bool:
    return bool(HAN.search(text or ""))


def _syllables(run: str) -> list[str]:
    # pypinyin writes ü as "v". After l and n it is spelled "yu", as on passports (吕 → Lyu, 女 → Nyu);
    # elsewhere (ju, qu, xu, yu) it is plain "u".
    return [re.sub(r"^([ln])v", r"\1yu", s).replace("v", "u") for s in lazy_pinyin(run)]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _run_to_pinyin(run: str) -> str:
    syl = _syllables(run)
    n = len(run)
    if n >= 3 and run[:2] in COMPOUND_SURNAMES:
        cut = 2
    elif 2 <= n <= 3 and run[0] in SURNAMES:
        cut = 1
    elif n == 2 and run[0] in "老小阿":
        return f"{_cap(syl[0])} {_cap(syl[1])}"
    elif n == 4:
        cut = 2
    else:
        return _cap("".join(syl))
    surname = SURNAME_READINGS.get(run[:cut]) or "".join(syl[:cut])
    return f"{_cap(surname)} {_cap(''.join(syl[cut:]))}"


def to_pinyin(name: str) -> str:
    """Pinyin for the Chinese parts of a name; other characters are kept ("Amy 李" → "Amy Li")."""
    parts = [p.strip() for p in _RUNS.split((name or "").strip())]
    return " ".join(_run_to_pinyin(p) if HAN.match(p) else p for p in parts if p)[:60]


def current_lang(context: dict[str, Any] | None = None) -> str:
    """The interface language: from the request in a serializer context, else Django's active language."""
    from .i18n import get_request_lang

    request = (context or {}).get("request")
    if request is not None:
        return get_request_lang(request)
    return "zh" if (translation.get_language() or "").startswith("zh") else "en"


def name_in(display_name: str, name_latin: str, username: str, lang: str) -> str:
    """The name to show on the `lang` site."""
    name = display_name or username
    if lang == "en" and has_han(name):
        return name_latin or to_pinyin(name) or username
    return name


CLOSED_ACCOUNT = {"en": "Deleted member", "zh": "已注销用户"}


def display_name_for(user: Any, lang: str) -> str:
    if getattr(user, "deleted_at", None):
        return CLOSED_ACCOUNT["zh" if lang == "zh" else "en"]
    return name_in(user.display_name, getattr(user, "name_latin", ""), user.username, lang)
