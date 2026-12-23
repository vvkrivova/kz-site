"""
Tian Way — то, что зависит от списка языков (data/i18n/languages.json). Запускается из tools/build.py, руками не нужно.

1. .pages.yml (панель): у каждого поля *_en рядом — такое же поле для остальных языков (*_zh …). Меняют английское поле —
   остальные пересобираются по нему; язык убрали из реестра — его поля исчезают.
2. api/langs.php: язык сайта → название по-русски (комментарий сделки) и шаблон для поля «Язык общения» в Битриксе.
"""
import re

from langs import ALL, DEFAULT, ROOT


def cms_fields() -> None:
    f = ROOT / '.pages.yml'
    others = [l for l in ALL if l is not DEFAULT and l['code'] != 'en']
    lines, blocks, i = f.read_text(encoding='utf-8').split('\n'), [], 0
    # поля строкой ({ name: x_en, … }) и блоком (- name: x_en и строки глубже)
    head = re.compile(r'^(\s*)- (?:\{ )?name: (\w+)_([a-z]{2})(?=$|,)')
    en_names = {m.group(2) for m in map(head.match, lines) if m and m.group(3) == 'en'}
    non_lang = {'id', 'qr'}
    while i < len(lines):
        m = head.match(lines[i])
        if not m or m.group(2) not in en_names or m.group(3) in non_lang:
            blocks.append(lines[i])
            i += 1
            continue
        j = i + 1
        while j < len(lines) and lines[j].strip() and len(lines[j]) - len(lines[j].lstrip()) > len(m.group(1)):
            j += 1
        block, i = lines[i:j], j
        if m.group(3) != 'en':
            continue                      # поля остальных языков собираются заново ниже
        blocks += block
        for l in others:
            for s in block:
                s = s.replace(f'name: {m.group(2)}_en', f'name: {m.group(2)}_{l["code"]}')
                s = s.replace('английской', l['name_ru_f']).replace('английский', l['name_ru'])
                blocks.append(s)
    new = '\n'.join(blocks)
    if new != f.read_text(encoding='utf-8'):
        f.write_text(new, encoding='utf-8')
        print('поля языков в панели: .pages.yml')


def php_str(s: str) -> str:
    return s.replace('\\', '\\\\').replace("'", "\\'")


def server_langs() -> None:
    def row(l: dict) -> str:
        rx = php_str(l['crm_match'].replace('/', r'\/'))
        return f"    '{php_str(l['code'])}' => array('{php_str(l['name_ru'])}', '/{rx}/iu'),\n"
    rows = ''.join(row(l) for l in ALL)
    text = ("<?php\n/* Собирается из data/i18n/languages.json (tools/build_langs.py) — руками не править.\n"
            "   Язык сайта → название для комментария сделки и шаблон варианта в поле «Язык общения» (lead.php). */\n"
            f"return array(\n{rows});\n")
    f = ROOT / 'api' / 'langs.php'
    if not f.exists() or f.read_text(encoding='utf-8') != text:
        f.write_text(text, encoding='utf-8')
        print('языки для сервера: api/langs.php')


def htaccess_langs() -> None:
    """синхронизация префиксов языков в .htaccess для 301 с .html на короткие адреса"""
    f = ROOT / '.htaccess'
    if not f.exists():
        return
    prefixes = '|'.join(re.escape(l['prefix']) for l in ALL if l['prefix'])
    if not prefixes:
        return
    s = f.read_text(encoding='utf-8')
    new = re.sub(r'\(\(\?:(?:[a-z]{2}/\|)*[a-z]{2}/\)\?\)', f'((?:{prefixes})?)', s)
    if new != s:
        f.write_text(new, encoding='utf-8')
        print('префиксы языков: .htaccess')


def clean_removed() -> None:
    """собранные файлы языков, которых в реестре больше нет (словари <код>.json остаются — их пишут руками)"""
    codes = {l['code'] for l in ALL}
    for d, pat in (('data', r'(?:reviews|routes)\.([a-z]{2})\.js'), ('data/i18n', r'([a-z]{2})-scripts\.js|(?:cms|privacy)-([a-z]{2})\.json')):
        for f in (ROOT / d).iterdir():
            m = re.fullmatch(pat, f.name)
            if m and next(g for g in m.groups() if g) not in codes:
                f.unlink()
                print('убран файл удаленного языка:', f.relative_to(ROOT))


if __name__ == '__main__':
    cms_fields()
    server_langs()
    htaccess_langs()
    clean_removed()
