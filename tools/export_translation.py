"""
Tian Way — таблица текстов для вычитки перевода: python3 tools/export_translation.py zh
Пишет _docs/TianWay_perevod_<код>.xlsx (папка _docs не выгружается). В сборке сайта не участвует.
Столбец «Код» — откуда текст (по нему правки возвращаются в файлы): zh.json#…, zh-scripts.json#…, home:hero.title_zh, seo:rent.title …
В ячейках: перенос строки = <br>, теги <b>, <small>, <a …> и {подстановки} оставлены как в файлах.
"""
import hashlib
import html
import json
import re
import sys
import zipfile
from datetime import date

import build_i18n as bi
import build_seo21 as s21
from langs import BY_CODE, ROOT

PAGES = ['index', 'rent', 'rent-extras', 'rent-booking', 'trips', 'tour-issyk-ring', 'tour-issyk-north', 'tour-issyk-winter',
         'fishing', 'faq', 'privacy']
NAMES = {'index': 'Главная', 'rent': 'Аренда', 'rent-extras': 'Аренда: услуги', 'rent-booking': 'Аренда: бронирование', 'trips': 'Путешествия',
         'tour-issyk-ring': 'Тур «Большое кольцо»', 'tour-issyk-north': 'Тур «Северный берег»', 'tour-issyk-winter': 'Зимний тур',
         'fishing': 'Рыбалка и охота', 'faq': 'Вопросы', 'privacy': 'Политика'}
FILES = {'home': 'Главная', 'routes': 'Маршруты на главной', 'reviews': 'Отзывы', 'rent': 'Аренда', 'tours': 'Туры', 'site': 'Подвал'}


def show(s: str) -> str:
    s = re.sub(r'\s*<br\s*/?>\s*', '\n', str(s or ''))
    return html.unescape(re.sub(r'[ \t]+', ' ', s.replace('&nbsp;', ' ').replace('\u00a0', ' '))).strip()


def key_id(s: str) -> str:
    return hashlib.md5(s.encode()).hexdigest()[:8]


def fields(o, code, path=''):
    """все поля *_<код> в данных панели: (путь, русский, английский, перевод)"""
    if isinstance(o, dict):
        for k, v in o.items():
            if k.endswith('_' + code) and isinstance(v, str) and v.strip():
                b = k[:-len(code) - 1]
                yield f'{path}{k}', o.get(b), o.get(b + '_en'), v
            else:
                yield from fields(v, code, f'{path}{k}.')
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from fields(v, code, f'{path}{i}.')


def collect(code):
    rj = bi.read_json
    words, en = rj(f'data/i18n/{code}.json'), {bi.norm(k): v for k, v in rj('data/i18n/en.json').items()}
    skip = {bi.norm(k) for f in ('cms', 'privacy') for k in rj(f'data/i18n/{f}-{code}.json')}
    seo = rj('data/seo.json')
    skip |= {bi.norm(html.escape(p['ru'][k], quote=q)) for p in seo.values() if isinstance(p, dict) and 'ru' in p
             for k in ('title', 'description') for q in (True, False) if k in p['ru']}
    skip |= {bi.norm(html.escape(t, quote=q)) for k, v in s21.META.items() if '/' not in k for t in v for q in (True, False)}
    skip |= {v[0] for v in s21.ALT.values()}
    seen, order = {}, []

    class Rec(bi.Translator):
        def get(self, text):
            k = bi.norm(text)
            if k in self.words and k not in skip:
                if k not in seen:
                    seen[k] = []
                    order.append(k)
                if self.page not in seen[k]:
                    seen[k].append(self.page)
            return super().get(text)

    tr = Rec(words, code)
    for p in PAGES:
        tr.page = p
        tr.units(bi.TOKEN.findall(bi.add_wechat((ROOT / f'{p}.html').read_text(encoding='utf-8'), BY_CODE[code])))
    where = lambda ps: NAMES[ps[0]] if len(ps) == 1 else 'Все страницы' if len(ps) > 7 else ', '.join(NAMES[p] for p in ps)
    pages = [(where(seen[k]), k, en.get(k), tr.words[k], f'{code}.json#{key_id(k)}') for k in order]
    panel = [(FILES[f], r, e, z, f'{f}:{p}') for f in FILES for p, r, e, z in fields(rj(f'data/{f}.json'), code)]
    ens = rj('data/i18n/en-scripts.json')
    scripts = [('Кнопки и сообщения', k, ens.get(k), v, f'{code}-scripts.json#{key_id(k)}')
               for k, v in rj(f'data/i18n/{code}-scripts.json').items() if not k.startswith('_')]
    policy = [('Политика', r, e, z, f'privacy:{p}') for p, r, e, z in fields(rj('data/privacy.json'), code)]
    find = []
    word = {'title': 'заголовок', 'description': 'описание', 'h1': 'заголовок на странице', 'service': 'название услуги'}
    for p in PAGES:
        for i, k in enumerate(('title', 'description')):
            if f'{code}/{p}.html' in s21.META:   # SEO 2.1 важнее seo.json
                find.append((f'{NAMES[p]}: {word[k]}', s21.META[f'{p}.html'][i], s21.META[f'en/{p}.html'][i], s21.META[f'{code}/{p}.html'][i], f'seo21:{p}.{k}'))
            elif code in seo.get(p, {}):
                find.append((f'{NAMES[p]}: {word[k]}', *(seo[p][l][k] for l in ('ru', 'en', code)), f'seo:{p}.{k}'))
        for k in ('h1', 'service'):
            if k in seo.get(p, {}).get(code, {}):
                find.append((f'{NAMES[p]}: {word[k]}', *(seo[p][l][k] for l in ('ru', 'en', code)), f'seo:{p}.{k}'))
    if code == 'zh':
        find += [('Подпись к фото', *v, f'alt:{k}') for k, v in s21.ALT.items()]
    return [('Страницы', pages), ('Тексты из панели', panel), ('Кнопки и сообщения', scripts), ('Политика', policy), ('Для поисковиков', find)]


# ---------- запись xlsx без библиотек ----------
def cell(ref, text, style):
    t = html.escape(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(text)), quote=False)
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{t}</t></is></c>' if text != '' else f'<c r="{ref}" s="{style}"/>'


def sheet(rows, widths, styles, freeze=True, flt=True):
    out = []
    for i, r in enumerate(rows, 1):
        st = styles(i, r)
        lines = max(sum(-(-max(1, sum(2 if ord(c) > 0x2e80 else 1 for c in ln)) // max(1, int(w * .95))) for ln in str(v).split('\n')) for v, w in zip(r, widths))
        ht = f' ht="{min(409, max(18, lines * 15 + 4))}" customHeight="1"'
        out.append(f'<row r="{i}"{ht}>' + ''.join(cell(f'{chr(65 + j)}{i}', v, st[j]) for j, v in enumerate(r)) + '</row>')
    last = f'{chr(64 + len(widths))}{len(rows)}'
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews><sheetView showGridLines="0" workbookViewId="0">'
            + ('<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>' if freeze else '') + '</sheetView></sheetViews><cols>'
            + ''.join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths, 1)) + '</cols><sheetData>'
            + ''.join(out) + '</sheetData>' + (f'<autoFilter ref="A1:{last}"/>' if flt else '')
            + '<pageSetup orientation="landscape" fitToHeight="0"/></worksheet>')


STYLES = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="4"><font><sz val="11"/><name val="Arial"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Arial"/></font><font><sz val="9"/><color rgb="FF8A8A8A"/><name val="Arial"/></font><font><b/><sz val="16"/><name val="Arial"/></font></fonts>
<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF38402C"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFFF6CC"/></patternFill></fill></fills>
<borders count="2"><border/><border><left/><right/><top/><bottom style="thin"><color rgb="FFDDDDDD"/></bottom></border></borders>
<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="6"><xf><alignment vertical="top" wrapText="1"/></xf>
<xf fontId="1" fillId="2" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
<xf borderId="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf fillId="3" borderId="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf fontId="2" borderId="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf fontId="3" applyFont="1"/></cellXfs></styleSheet>'''


def main(code):
    lang = BY_CODE[code]['name']
    groups = collect(code)
    head = ['№', 'Где на сайте', 'Русский', 'English', lang, 'Правка редактора', 'Комментарий', 'Код (не менять)']
    total = sum(len(g[1]) for g in groups)
    # строка «Правка / Комментарий» на первом листе — пример заполнения
    guide = [[f'Tian Way — перевод сайта ({lang})', ''], [f'Собрано {date.today():%d.%m.%Y}, текстов: {total}', ''], ['', ''],
             ['Что делать редактору', 'Сверить столбец с переводом с русским и английским. Если текст хороший, ничего не писать.'],
             ['Куда писать', 'Только в желтые ячейки: «Правка редактора» — готовый новый текст целиком, «Комментарий» — если нужно пояснить.'],
             ['Пример', 'Перевод: 我们在您身边 → Правка редактора: 随时为您服务 → Комментарий: так звучит естественнее'],
             ['Не менять', 'Tian Way и названия моделей (Forland S1, Great Wall Freedom Cannon, Toyota Prado), столбец «Код».'],
             ['Служебные знаки', 'Метки в угловых скобках (<b>, <small>, <a …>) и слова в фигурных ({n}, {date}, {sum}) нужны сайту: их нужно сохранить, переставлять можно.'],
             ['Скобки 【…】', 'Места для реквизитов компании в политике, их заполнит Tian Way.'],
             ['Длина', 'Желательно не длиннее нынешнего перевода: на кнопках и карточках мало места.'], ['', '']]
    guide += [[f'Лист «{n}»', f'{len(r)} текстов'] for n, r in groups]
    sheets = [('Инструкция', sheet(guide, [34, 100], lambda i, r: [5 if i == 1 else 0, 0], False, False))]
    for name, rows in groups:
        data = [head] + [[str(i), w, show(r), show(e), show(z), '', '', c] for i, (w, r, e, z, c) in enumerate(rows, 1)]
        sheets.append((name, sheet(data, [6, 24, 44, 44, 40, 40, 28, 26], lambda i, r: [1] * 8 if i == 1 else [4, 2, 2, 2, 2, 3, 3, 4])))
    out = ROOT / '_docs' / f'TianWay_perevod_{code}.xlsx'
    R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, len(sheets) + 1)) + '</Types>')
        zf.writestr('_rels/.rels', f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{R}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        zf.writestr('xl/workbook.xml', f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="{R}"><sheets>' + ''.join(f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, _) in enumerate(sheets, 1)) + '</sheets></workbook>')
        zf.writestr('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + ''.join(f'<Relationship Id="rId{i}" Type="{R}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1)) + f'<Relationship Id="rId99" Type="{R}/styles" Target="styles.xml"/></Relationships>')
        zf.writestr('xl/styles.xml', STYLES)
        for i, (_, x) in enumerate(sheets, 1):
            zf.writestr(f'xl/worksheets/sheet{i}.xml', x)
    print(out.relative_to(ROOT), {n: len(r) for n, r in groups}, 'пустых английских:', sum(not r[2] for _, g in groups for r in g))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'zh')
