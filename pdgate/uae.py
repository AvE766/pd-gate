"""Адреса ОАЭ и похожие на них адреса латиницей: кусочки через запятую в любом порядке."""
import re

from .rules import Span

CITIES = (r"(?:Dubai|Abu Dhabi|Sharjah|Ajman|Ras Al Khaimah|RAK|Fujairah|Umm Al Quwain|Al Ain|UAE|United Arab Emirates|Дубай|Абу[- ]Даби|Шарджа|Аджман|Фуджейра|ОАЭ|"
          r"Almaty|Astana|Shymkent|Tashkent|Samarkand|Bishkek|Dushanbe|Ashgabat|Yerevan|Gyumri|Tbilisi|Batumi|Kutaisi|Baku|Ganja|Minsk|Brest|Gomel|Grodno|Chi[sș]in[aă]u|"
          r"Armenia|Georgia|Azerbaijan|Kazakhstan|Uzbekistan|Kyrgyzstan|Tajikistan|Turkmenistan|Belarus|Moldova)")
AREA = (r"(?:JVC(?: District \d{1,2})?|JVT|JLT|JBR|DIFC|DSO|Dubai Marina|Downtown(?: Dubai)?|Business Bay|(?:The )?Palm Jumeirah|Al (?:Barsha|Sufouh|Quoz|Nahda|Reem Island|Majaz|Khan|Nuaimiya|Furjan|Jaddaf|Karama|Rigga|Warqa|Satwa|Wasl|Qusais|Mamzar|Taawun)(?: (?:\d|South|Heights|First|Second))?|"
        r"Deira|Bur Dubai|Karama|Satwa|Mirdif|Dubailand|Tilal Al Ghaf|Arabian Ranches(?: \d)?|Dubai Hills(?: Estate)?|Damac Hills(?: \d)?|(?:Dubai )?Silicon Oasis|Motor City|(?:Dubai )?Sports City|Discovery Gardens|International City|Meydan|MBR City|Jumeirah(?: (?:\d|Village Circle|Village Triangle|Lake Towers|Beach Residence|Golf Estates|Park|Islands))?|"
        r"Umm Suqeim(?: \d)?|Nad Al Sheba(?: \d)?|Oud Metha|Yas Island|Saadiyat(?: Island)?|Reem Island|Khalifa City(?: A)?|Expo City|Town Square|Dubai South|Tecom|Barsha Heights|Bluewaters(?: Island)?|City Walk|Ajman Corniche|Dubai (?:Creek Harbour|Production City|Investment Park|Studio City)|"
        r"Дубай(?: Марин[аеу]| Хиллс)|Бизнес[- ]Б[эе]й|Даунтаун\w?|Пальм[аеы] Джумейр[аеы]|Джумейр[аеыу](?: \d)?|Аль[- ]Барш[аеу](?: \d)?|ДжейВиСи|Мирдиф)")
BUILD = re.compile(r"(?i)\b(?:towers?|residences?|vista|rise|palm|pinnacle|gate|heights|views?|villas|apartments|mansions?|court|plaza|square|colony|community|compound|cluster|oasis|creek|crescent|boulevard|building|bldg|rose|lofts?|point|walk|lagoons?|grande|opera|harbour|terraces?|greens|address|burj|bay|park|house|hotel|"
                   r"street|road|avenue|district|microdistrict|binghatti|emaar|damac|azizi|sobha|тауэрс?|резиденс\w*|гейт|билдинг|бурдж|вилл[аы]|апартамент\w*|виста|бинг?хатти|хайтс|вью)\b")
UNIT = (r"(?:(?i:unit|flat|apt|apartment|office|off|villa|townhouse|penthouse|studio|suite|store|showroom|room|bed ?space|floor|street|st|str|building|bldg|bld|block|tower|cluster|phase|entrance|way|house|plot|shop|warehouse|"
        r"кв|квартира|вилла|таунхаус|студия|офис|апартаменты|апарт|дом|этаж|стрит|билдинг|тауэр)\.? ?(?:№|#|No\.? ?)?[A-Z]{0,2}-?\d{1,5}[A-Z]?(?:-\d{1,4})?"
        r"|(?i:tower|building|bldg|block|cluster|entrance|wing|phase) [A-Z]\d?(?![\w'’-])|(?i:p\.? ?o\.? ?box):? ?\d{2,6})")
STREET = r"(?:\d{1,3}[A-Za-z]?(?:st|nd|rd|th)? (?:[A-Z][\w'’-]+ ){0,3}(?i:street|road|avenue|ave|boulevard)(?![\w-]))"
LOW = r"(?:towers?|buildings?|residences?|community|compound|cluster|villas|district|microdistrict|street|road|avenue|hotel)"
STOPN = r"(?![\w-]|[.:/]\d)"
CAP = r"[A-ZА-ЯЁ][\w'’-]*"
SEG = re.compile(rf"(?P<street>{STREET})|(?P<city>{CITIES}(?![\w-])(?! {CAP})(?: \d{{4,6}}(?!\d))?)|(?P<area>{AREA}(?![\w-])(?: (?i:street|road|avenue)(?!\w))?(?: {UNIT}(?![\w-]))?(?! (?:{CAP}|{LOW}(?!\w))))|(?P<unit>{UNIT}(?![\w-]))"
                 rf"|(?P<name>{CAP}(?: (?:{CAP}|al|of|the|by|{LOW}))*(?: \d{{1,3}} (?i:{LOW})(?!\w))?(?: \d{{1,2}}{STOPN})?(?: (?:{UNIT}(?![\w-])|[A-Z]{{0,2}}\d{{0,2}}-?\d{{3,4}}{STOPN}))?)"
                 rf"|(?P<num>(?:[A-Z]{{0,2}}-?\d{{2,4}}|\d{{1,2}}[- ]\d{{2,4}}){STOPN})")
UNIT_END = re.compile(rf"(?:{UNIT}|(?:^|[ -])[A-Z]{{0,2}}\d{{0,2}}-?\d{{3,4}})$")
GENERIC = re.compile(r"(?:^|\s)(?:Al|Аль|Umm|Bur|Ras)[ -][A-ZА-ЯЁ]")
SEP = re.compile(r", ?| ?/ | [-–] ")
MONEY = re.compile(r" ?(?:AED|USD|EUR|дирхам|долл|руб|₽|\$|%|тыс|млн|м²|кв\.? ?м|sq|guests|people|pcs|шт|чел|ноч|за ноч)")
START = re.compile(r"(?<![\w-])(?=[A-ZА-ЯЁ]|\d{1,2}[a-z]?(?:st|nd|rd|th)? (?:[A-Z]\w+ )?street|\d{3,4}, [A-Z]|(?:villa|unit|flat|apt|office|apartment|studio|townhouse|room|вилла|кв|офис|студия|апартаменты|квартира) ?\.? ?\d)")


def someone(v):
    """Кусок похож на человека: «Monica», «Donna Reyes»."""
    from .latin import level
    from .morph import info
    ws = re.findall(r"[^\W\d_]{2,}", v)
    return any(level(w) >= 2 if w.isascii() else info(w)["name"] and not info(w)["geo"] for w in ws)


def kind_of(m):
    kind, v = m.lastgroup, m[0]
    ends = UNIT_END.search(v)
    if kind == "area":
        return "flat" if ends and " " in v and ends.start() else "area"
    if kind != "name":
        return kind
    if BUILD.search(v):
        return "flat" if ends else "build"
    if GENERIC.search(v) and not someone(v):
        return "flat" if ends else "area"
    return "sub" if re.search(r" \d{1,2}$", v) else "name"


def find(text):
    """Район, здание, улица, квартира, город. Адрес, если есть и место, и номер."""
    out = []
    for m in START.finditer(text):
        if out and m.start() < out[-1].stop:
            continue
        i, parts = m.start(), []
        word = lambda p: text[p[1]:p[2]]
        while s := SEG.match(text, i):
            kind = kind_of(s)
            if kind == "num" and re.fullmatch(r"(?:19|20)\d\d", s[0]) and not re.search(r"\d", text[m.start():i]):
                break
            parts.append((kind, s.start(), s.end()))
            n = SEP.match(text, s.end())
            if not n:
                break
            i = n.end()
        while parts:   # чужое слово с краю: «Amari, Marina Pinnacle»
            k, nxt = parts[0][0], parts[1][0] if len(parts) > 1 else None
            bad = k == "num" and nxt not in ("build", "flat", "area") or k in ("name", "sub") and (nxt not in ("unit", "flat", "sub") and not (nxt == "build" and " " in word(parts[0]))) or k == "name" and someone(word(parts[0]))
            if not bad:
                break
            parts.pop(0)
        while parts and parts[-1][0] == "name" and (someone(word(parts[-1])) or not re.match(r"\s*(?:[.;)]|\n|$)", text[parts[-1][2]:])):
            parts.pop()
        kinds = [k for k, *_ in parts]
        if not parts or not set(kinds) & {"unit", "flat", "num"}:
            continue
        if len(parts) == 1 and not (BUILD.search(word(parts[0])) and re.search(r"\d", word(parts[0]))):
            continue
        if not (set(kinds) & {"area", "build", "flat", "city"} or "sub" in kinds and "unit" in kinds):
            continue
        if kinds[-1] in ("num", "flat") and MONEY.match(text, parts[-1][2]):
            continue
        out.append(Span(parts[0][1], parts[-1][2], "АДРЕС", 72, False))
    return out
