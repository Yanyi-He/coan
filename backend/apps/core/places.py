"""Canadian place names in both interface languages.

A city is stored once, under its English name (filters and matching compare it), and shown in the
reader's language from this table. A city the table doesn't know is shown as written, except that
the English site never shows one written in Chinese.
"""

from __future__ import annotations

import re

CITY_ZH: dict[str, str] = {
    "Toronto": "多伦多",
    "North York": "北约克",
    "Scarborough": "士嘉堡",
    "Etobicoke": "怡陶碧谷",
    "Markham": "万锦",
    "Richmond Hill": "列治文山",
    "Vaughan": "旺市",
    "Mississauga": "密西沙加",
    "Brampton": "布兰普顿",
    "Oakville": "奥克维尔",
    "Burlington": "伯灵顿",
    "Hamilton": "汉密尔顿",
    "Newmarket": "纽马克特",
    "Aurora": "奥罗拉",
    "Pickering": "皮克林",
    "Ajax": "阿贾克斯",
    "Oshawa": "奥沙瓦",
    "Waterloo": "滑铁卢",
    "Kitchener": "基奇纳",
    "Guelph": "圭尔夫",
    "London": "伦敦",
    "Windsor": "温莎",
    "Kingston": "金斯顿",
    "Ottawa": "渥太华",
    "Montreal": "蒙特利尔",
    "Quebec City": "魁北克城",
    "Vancouver": "温哥华",
    "Burnaby": "本拿比",
    "Richmond": "列治文",
    "Surrey": "素里",
    "Coquitlam": "高贵林",
    "Victoria": "维多利亚",
    "Kelowna": "基洛纳",
    "Calgary": "卡尔加里",
    "Edmonton": "埃德蒙顿",
    "Winnipeg": "温尼伯",
    "Regina": "里贾纳",
    "Saskatoon": "萨斯卡通",
    "Halifax": "哈利法克斯",
    "Fredericton": "弗雷德里克顿",
    "Moncton": "蒙克顿",
    "Charlottetown": "夏洛特敦",
    "St. John's": "圣约翰斯",
}
PROVINCE_ZH: dict[str, str] = {
    "ON": "安大略省",
    "BC": "不列颠哥伦比亚省",
    "AB": "阿尔伯塔省",
    "QC": "魁北克省",
    "MB": "曼尼托巴省",
    "SK": "萨斯喀彻温省",
    "NS": "新斯科舍省",
    "NB": "新不伦瑞克省",
    "NL": "纽芬兰与拉布拉多省",
    "PE": "爱德华王子岛省",
    "YT": "育空地区",
    "NT": "西北地区",
    "NU": "努纳武特地区",
}
COUNTRY_ZH = {"CA": "加拿大", "US": "美国"}
_BY_NAME = {k.casefold(): k for k in CITY_ZH} | {v: k for k, v in CITY_ZH.items()}
_HAN = re.compile(r"[㐀-鿿]")


def normalize_city(name: str) -> str:
    """The stored form: the English name for a known city (typed in either language), else as typed."""
    name = (name or "").strip()
    return _BY_NAME.get(name.casefold(), _BY_NAME.get(name, name))


def city_in(name: str, lang: str) -> str:
    """A stored city in the reader's language."""
    city = normalize_city(name)
    if lang == "zh":
        return CITY_ZH.get(city, city)
    return "" if _HAN.search(city) else city


def place_in(city: str, province: str, country: str, lang: str) -> str:
    """English: "Toronto, ON". Chinese: "安大略省多伦多", largest unit first; a US posting shows the
    country, and a city outside the table shows its province only."""
    if lang != "zh":
        return ", ".join(p for p in (city_in(city, lang), province) if p)
    # A city the table doesn't know is left out: the Chinese site shows no English place names
    name = CITY_ZH.get(normalize_city(city), "")
    if country == "CA" or province in PROVINCE_ZH:
        return f"{PROVINCE_ZH.get(province, '')}{name}" or COUNTRY_ZH["CA"]
    return f"{COUNTRY_ZH.get(country, '')}{name}"
