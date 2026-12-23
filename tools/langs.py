"""
Tian Way — реестр языков сайта для шагов сборки (data/i18n/languages.json).

Первый язык в реестре — основной (русский): его страницы лежат в корне, остальные — в папке-префиксе (en/, zh/).
enabled: false — язык не собирается для сайта. Посмотреть такой язык на компьютере:
    TW_PREVIEW_LANGS=zh python3 tools/build.py
(перед выгрузкой собрать снова без TW_PREVIEW_LANGS — папка языка и ссылки на него исчезнут).
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = 'https://tianway.kg/'


def _load():
    data = json.loads((ROOT / 'data' / 'i18n' / 'languages.json').read_text(encoding='utf-8'))
    return data['languages']


ALL = _load()
_preview = {c.strip() for c in os.environ.get('TW_PREVIEW_LANGS', '').split(',') if c.strip()}
ENABLED = [l for l in ALL if l.get('enabled') or l['code'] in _preview]
DEFAULT = ALL[0]
OTHERS = [l for l in ENABLED if l is not DEFAULT]          # языки, которые собираются из русских страниц
DISABLED = [l for l in ALL if l not in ENABLED]
BY_CODE = {l['code']: l for l in ALL}


def page_url(name: str, lang: dict) -> str:
    """полный адрес страницы на tianway.kg (с .html — короткие адреса делает tools/clean_urls.py)"""
    base = SITE + lang['prefix']
    return base if name == 'index.html' else base + name


def short_url(name: str, lang: dict) -> str:
    return page_url(name, lang).removesuffix('.html')


def lang_of_path(rel: str) -> dict:
    """язык страницы по ее пути от корня сайта: 'en/rent.html' → en, 'rent.html' → ru"""
    for l in OTHERS + DISABLED:
        if l['prefix'] and rel.startswith(l['prefix']):
            return l
    return DEFAULT
