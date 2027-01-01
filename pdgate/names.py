"""Слой 2: ФИО. Нейросеть Natasha (локально, на процессоре) + словарь имён + правила."""
import re
from functools import lru_cache

from . import nick
from .morph import info, parses, readings, yo
from .rules import Span

WORD = re.compile(r"[А-Яа-яЁё]+(?:[-\u2010\u2011][А-Яа-яЁё]+)*")
LATW = re.compile(r"\b[A-Za-z][a-z']+(?:-[A-Z][a-z]+)?\b")
GAP = r"[ \t\u00a0\u202f]{1,3}"
INITS = r"[А-ЯЁ]\.[ \u00a0]?(?:[А-ЯЁ]\.)?"
FIO_INIT = re.compile(rf"(?<![\w-])(?:([А-ЯЁ][А-Яа-яЁё]+(?:-[А-ЯЁ][а-яё]+)?)[ \u00a0]{{0,2}}{INITS}(?![а-яё])|{INITS}[ \u00a0]{{0,2}}([А-ЯЁ][А-Яа-яЁё]+(?:-[А-ЯЁ][а-яё]+)?))")
FIO_HEAD = re.compile(r"\b(?:staff|ad soyad|nume|e[gğ]itmen|m[uü][sş]teri|child|parent|tenant|landlord|passenger|participant|key holder\w*|хайдовчи|ҳайдовчи|guide|assignee|requester|candidate|lead name|owner|student|teacher|кому|гид|взял|фотограф|кто вед[её]т)\b|хозя(?:ин|йк)|\bфио\b|\bfio\b|ф\.\s?и\.\s?о|фамили|\bимя\b|отчеств|клиент|пациент|гост[ьи]|сотрудник|работник|мастер|менеджер|администратор|"
                      r"контактн\w+ лиц|прозвищ|как зовут|как звать|ответственн|заказчик|покупател|арендатор|собственник|водител|врач|тренер|кандидат|"
                      r"исполнител|руководител|директор|подпис|прораб|заявител|жил[её]?ц|жител|абонент|пассажир|плательщик|нанимател|опекун|участков|свидетел|бригадир|подрядчик|участник|преподавател|учител|ученик|реб[её]н|родител|\bмам|\bпап|турист|отправител|получател|автор|курьер|доктор|специалист|владел|принял|выдал|продавец|агент|представител|(?:\b|_|first|last|full|middle|sur)(?:name|customer|client|guest|patient|employee|manager|nick\w*|agent|driver|trainer|doctor|courier|recipient|owner|contact)\b", re.I)
NOT_HEAD = re.compile(r"(?:\b|_)(?:id|date|type|status|phone|address|company)\b|№|номер|кол-?во|количеств|дата|сумм|тип|статус|телефон|почт|mail|адрес|инн|компани|организац|источник|сегмент|категори|групп|канал|коммент|примеч|замет|описан|продукт|услуг|товар|тариф|согласи|язык|гражданств|\bпол\b|возраст|город|страна|причин|оценк|рейтинг|результат|количество|segment|categor|channel|comment|note|product|service|source|language|country|city|gender|rating", re.I)
TRIG = re.compile(r"(?<![а-яёА-ЯЁ])(?:меня зовут|зовут|это|я|звонил[аи]?|фио|имя|фамилия|клиент\w*|мастер\w*|менеджер\w*|директор\w*|г-н\w*|г-ж\w*|"
                  r"господин\w*|госпож\w*|пациент\w*|гражданин\w*|гр\.|уважаем\w+|врач\w*|доктор\w*|курьер\w*|водител\w*|продавец|продавц\w*|собственник\w*|агент\w*|кандидат\w*|тренер\w*|администратор\w*|медсестр\w*|санитарк\w*|массажист\w*|бригадир\w*|прораб\w*|бухгалтер\w*|охранник\w*|хирург\w*|официант\w*|инженер\w*|заказчик\w*|инспектор\w*|техник|монтажник\w*|диспетчер\w*|экспедитор\w*|кладовщик\w*|повар\w*|продавщиц\w*|секретар\w*|логист\w*|ип)[ :\u00a0]+$", re.I)
WORKER = re.compile(r"(?<![а-яё])(?:инженер|мастер|менеджер|водитель|врач|доктор|курьер|бухгалтер|монтажник|техник|директор|агент)[а-я]{0,2} $", re.I)
TRIG_PLACE = re.compile(r"(?<![а-яё])(?:г\.?|город\w*|в|из|до|на|по|ул\.?|улиц\w+|район\w*) ?$", re.I)
ORG = re.compile(r"^\W*(?:ооо|оао|зао|пао|ао|нко|ано|гуп|муп|фгуп|тоо|llc|ltd)\b", re.I)
STOP = set("займодавец займодатель ооо ао пао зао ип инн кпп огрн огрнип снилс фио рф россия москва тел адрес паспорт договор акт счет итого "
           "клиент менеджер мастер директор врач тренер администратор заказчик исполнитель покупатель продавец поставщик "
           "арендатор арендодатель работник работодатель телеграм ватсап whatsapp гость гости пациент сотрудник агент курьер водитель водила спикер ведущий бот сервис собственник "
           "админ исп отв тема стороны сторона гражданин гражданка коллеги коллега друзья дочь доверитель доверенный поверенный подпись здравствуйте добрый кандидат кандидатка соискатель звонящий звонящая слушатель ведущая аптека ветклиника ветцентр груминг клиентка заведующая заведующий классный госномер марка стажер стажерка сын муж жена супруг супруга мама папа брат сестра бог господь президент".split())
KIN = re.compile(r"(?:т[её]т|дяд|баб|дед|сестр|брат|муж|жен|сын|доч|мам|пап|кум|подруг|друг)[а-яё]{0,3}", re.I)
ROLE = re.compile(r"(?:тель|щик|чик|ор|ёр|ер|ент|ант|ист|лог|вед|ца|ница|вец|дец|аг|иат|арь|арша)$")
CAR = set("машина машину машины кашкай кашкая кашкаю камри октавия октавии октавию шкода шкоды шкоду лада лады ладу веста весты весте весту гранта гранты гранте гранту солярис рио спортейдж тигуан креста "
          "анталия анталию анталии анталье бали мальдивы барсик барсика мурка мухтар".split())   # марки, курорты, клички
THING = re.compile(r"(?:пицц|коктейл|торт|салат|сорт|модел|букет|отел|гостиниц|кафе|ресторан|бренд|марк|конфет|шоколад|тариф|диффузор|подсвечник|аромасвеч|статуэтк|фигурк|игрушк|набор|серия|сери|коллекци|ваз|чашк|крем|духи|аромат|свеч|класс|теплоход|кошк|кот|собак|пёс|пес|щен|попуга)[а-яё]{0,4}[ «\"]+$", re.I)   # «пицца маргарита»
LAT_THING = {"Gate", "Mall", "Tower", "Towers", "Hotel", "Bay", "Beach"}   # Marina Gate
LAT_STOP = set("market group trade secret lada vesta granta rio kia skoda victoria secret roman lexus mercedes tesla".split())


def stopped(w):
    return bool(({yo(w)} | {yo(p.normal_form) for p in parses(w) if p.tag.POS == "NOUN"}) & STOP)


def is_role(w):
    """Должность или роль в договоре, а не фамилия."""
    k = info(w)
    base = {yo(w)} | {yo(p.normal_form) for p in parses(w) if p.tag.POS == "NOUN"}
    if not base & STOP and listed_surname(w, 100):   # Синица, Столяр: похоже на роль, но это частая фамилия
        return False
    return bool(base & STOP) or (k["common"] and not k["name"] and not k["fam"] and any(ROLE.search(b) for b in base))
STREET_BEFORE = re.compile(r"(?<![а-яёА-ЯЁ])(?:ул\.?|улиц\w+|просп\w*\.?|пр-т|пер\.?|шоссе|площад\w+|пл\.|станци\w+|метро|м\.|имени|им\.)[ \u00a0]*$", re.I)


@lru_cache(None)
def _nlp():
    from natasha import NewsEmbedding, NewsNERTagger, Segmenter
    return Segmenter(), NewsNERTagger(NewsEmbedding())


def _ner(text):
    from natasha import Doc
    seg, tagger = _nlp()
    d = Doc(text)
    d.segment(seg)
    d.tag_ner(tagger)
    return [(s.start, s.stop, s.type) for s in d.spans]


def noun_like(w, by):
    """Фамилия-обычное слово («Мельник Дмитрий Михайлович»): существительное в том же падеже."""
    cs = {p.tag.case for p in parses(by) if {"Name", "Patr", "Surn"} & set(p.tag.grammemes)}
    if re.search(r"[иы]х$", w.lower()):   # Седых, Черных
        return True
    return any(p.tag.POS == "NOUN" and p.tag.number == "sing" and p.tag.case in cs | {"nomn"} for p in parses(w))


@lru_cache(None)
def listed_surname(w, least=3):
    """Есть ли слово (в любом падеже) в открытом списке фамилий."""
    base = {yo(w)} | {yo(p.normal_form) for p in parses(w) if p.tag.POS in ("NOUN", "ADJF")}
    return len(w) > 2 and any(nick.surname(b) >= least for b in base)


@lru_cache(None)
def rare_surname(w):
    """Незнакомое словарю слово, которое читается как падеж частой фамилии: «к сагитовой», «бабаяну»."""
    return any(nick.surname(nom) >= 50 for g in "mf" for nom, _ in readings(w, g, "Ф")[:4])


def person_like(w):
    k = info(w)
    return k["name"] or k["patr"] or k["surnlike"] or (w[0].isupper() and listed_surname(w, 20) and not is_role(w)) or bool(LATW.fullmatch(w) and lat_kind(w))


def person_cell(s):
    """В строке заголовков такого не бывает: значит, у таблицы нет шапки."""
    ks = [info(w) for w in WORD.findall(s) if yo(w) not in STOP]
    return any(k["patr"] and not k["common"] or k["fam"] and not k["common"] or k["name"] and not k["common"] and not k["geo"] and not k["listed"] for k in ks)


def anim_nom(w):
    """«Злата Волк»: одушевлённое существительное рядом с именем."""
    return any(p.tag.POS == "NOUN" and "anim" in p.tag and p.tag.case == "nomn" for p in parses(w))


def in_quotes(t, i):
    left = t[max(0, i - 60):i].split("\n")[-1]
    return left.rfind("«") > left.rfind("»")


def lone_surname(t, m):
    """Одиночное «Волк», «Рыбак» с большой буквы в середине фразы: одушевлённое и не роль."""
    w = m[0]
    if is_role(w) or not re.search(r"[а-яё,] $", t[max(0, m.start() - 2):m.start()]) or STREET_BEFORE.search(t[max(0, m.start() - 12):m.start()]) or in_quotes(t, m.start()):
        return False
    if re.search(r"[иы]х$", w) and (any("Surn" in p.tag for p in parses(w)) or nick.surname(w) >= 20):
        return True
    if len(w) > 3 and w[1:].islower() and yo(w) not in STOP and not info(w)["geo"] and parses(w)[0].tag.POS == "NOUN" and listed_surname(w):   # «потом Борода переносит»
        return True
    return any(p.tag.POS == "NOUN" and "anim" in p.tag and "masc" in p.tag and p.tag.number == "sing" and p.score > 0.2 for p in parses(w))


def _title(w):
    return re.sub(r"[А-Яа-яЁё]+", lambda m: m[0][0].upper() + m[0][1:].lower(), w)


def recased(text):
    """Копия текста той же длины: имена в нижнем регистре и КАПСОМ приведены к обычному виду."""
    toks = list(WORD.finditer(text))
    out = list(text)
    for i, m in enumerate(toks):
        w = m[0]
        if len(w) < 3 or not (w.islower() or w.isupper()):
            continue
        k = info(w)
        if yo(w) in CAR or THING.search(text[max(0, m.start() - 16):m.start()]) and k["name"]:
            continue
        if w.isupper():
            if k["name"] or k["patr"] or k["surn"] or k["surnlike"]:
                new = _title(w)
            elif k["common"] and len(w) > 4:
                new = w.lower()
            else:
                continue
        else:
            near = []
            for j in (i - 1, i + 1):
                if 0 <= j < len(toks):
                    a, b = (toks[j].end(), m.start()) if j < i else (m.end(), toks[j].start())
                    if re.fullmatch(GAP, text[a:b]):
                        near.append(info(toks[j][0]))
            nn = any((x["name"] or x["patr"]) for x in near)
            strong = any((x["name"] and not x["common"]) or x["patr"] for x in near)
            kin = i and toks[i - 1].end() + 1 == m.start() and KIN.fullmatch(toks[i - 1][0])
            if k["listed"] and not strong and nick.first_name(w) < 50:
                continue
            if k["patr"] or k["sure"] or (kin and k["name"]) or (k["name"] and not k["common"] and not k["geo"]) \
                    or (k["fam"] and k["known"] and not k["common"] and nick.surname(w) >= 20) \
                    or (k["surn"] and not k["common"] and not k["geo"] and len(w) > 4 and nick.surname(w) >= 50) or yo(w) == "нгуен" \
                    or (k["name"] and TRIG.search(text[max(0, m.start() - 18):m.start()]) and re.search(r"[а-я]{4}[ \u00a0]+$", text[max(0, m.start() - 8):m.start()])) \
                    or (k["name"] and not k["common"] and nick.first_name(w) >= 300 and not TRIG_PLACE.search(text[max(0, m.start() - 12):m.start()])) \
                    or ((k["surn"] or k["fam"]) and len(w) > 4 and WORKER.search(text[max(0, m.start() - 18):m.start()])) \
                    or (not k["known"] and len(w) > 5 and rare_surname(yo(w))):
                new = _title(w)
            elif (k["surnlike"] or k["surn"]) and (not k["common"] or k["fam"]) and nn or not k["known"] and strong and not re.search(r"(?:ц+а|ть?ся|[аеиоуя]л[аои]?|[аеиую]т)$", w):
                new = _title(w)
            elif i + 2 < len(toks) and info(toks[i + 1][0])["name"] and info(toks[i + 2][0])["patr"] and (k["surn"] or listed_surname(w, 20)) and re.fullmatch(GAP, text[m.end():toks[i + 1].start()]) and not is_role(w):
                new = _title(w)   # «стрельцов олег геннадьевич»
            elif strong and not is_role(w) and any("anim" in p.tag for p in parses(w)) and listed_surname(w, 50):   # «дарья мельник»
                new = _title(w)
            elif (k["name"] or k["surn"]) and (strong or (k["name"] and any(x["surnlike"] and not x["common"] for x in near))):
                new = _title(w)
            else:
                continue
        out[m.start():m.end()] = new
    return "".join(out)


TR = [("shch", "щ"), ("sch", "щ"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"), ("ch", "ч"), ("sh", "ш"), ("yu", "ю"), ("iu", "ю"),
      ("ya", "я"), ("ia", "я"), ("yo", "е"), ("ye", "е"), ("x", "кс"), ("ck", "к"), ("a", "а"), ("b", "б"), ("v", "в"),
      ("w", "в"), ("g", "г"), ("d", "д"), ("e", "е"), ("z", "з"), ("i", "и"), ("y", "ы"), ("k", "к"), ("l", "л"), ("m", "м"),
      ("n", "н"), ("o", "о"), ("p", "п"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"), ("f", "ф"), ("h", "х"), ("c", "к"), ("j", "й")]


@lru_cache(None)
def translit(w):
    w = re.sub(r"(?:iy|ii|yy)$", "ий", w.lower())
    w = re.sub(r"(?<=[aeiou])y(?![aeiou])", "й", w)
    w = re.sub(r"(?<=[bvgdzklmnprstf])y$", "ий", w)
    for a, b in TR:
        w = w.replace(a, b)
    return w


def _lat_forms(w):
    base = translit(w)
    return {base, base.replace("ия", "ья"), re.sub("ия$", "ия", base), base + "ь", base.replace("дж", "ж"), re.sub(r"л(?=[гкчнд])", "ль", base), re.sub(r"н(?=к)", "нь", base)}


@lru_cache(None)
def lat_base(w):
    return max(_lat_forms(w), key=lambda v: max([nick.first_name(v)] + [nick.first_name(c) for c in nick.canon(v)]) if info(v)["name"] else -1)


@lru_cache(None)
def lat_kind(w):
    base = translit(w)
    for v in _lat_forms(w):
        k = info(v)
        if k["name"] and len(v) > 2:
            return "name"
        if k["patr"]:
            return "patr"
        if nick.first_name(v) >= 100 and len(v) > 3:
            return "name"
    return "surn" if info(base)["surnlike"] else ""


def find(text, segs):
    """segs: [(start, stop, hint)] — границы ячеек и абзацев."""
    out = []
    add = lambda a, b, p, sure=True: out.append(Span(a, b, "ФИО", p, sure))
    t2 = recased(text)
    toks = list(WORD.finditer(t2))

    # колонки «ФИО», «Клиент», «Мастер»: ячейка целиком
    for a, b, h in segs:
        if h and b - a < 70 and FIO_HEAD.search(h) and not NOT_HEAD.search(h):
            cell = text[a:b]
            ws = WORD.findall(cell)
            if (1 <= len(ws) <= 4 and not ORG.search(cell) and not re.search(r"[\d@«\"!?;:]", cell)
                    and not any(yo(w) in STOP for w in ws)):
                ks = [info(w) for w in ws]
                strict = re.search(r"фио|фамил|\bимя\b|отчеств|name", h, re.I) and all(w[0].isupper() for w in ws)
                if strict or any(k["name"] or k["patr"] or k["surnlike"] or not k["known"] or re.search(r"[иы]х$", w) for w, k in zip(ws, ks)):
                    ls = len(cell) - len(cell.lstrip())
                    m = re.match(r"(?:[А-Яа-яЁё.\-]+[ \u00a0]*){1,4}", cell.strip())
                    if m:
                        add(a + ls, a + ls + len(m[0].rstrip()), 58,
                            any(k["name"] or k["patr"] or k["surn"] for k in ks))

    for a, b, h in segs:   # в колонке имени одна буква: «С.»
        if h and FIO_HEAD.search(h) and not NOT_HEAD.search(h) and re.fullmatch(r"[А-ЯЁ]\.", text[a:b].strip()):
            add(a, b, 48, False)
    for a, b, h in segs:   # «Света из 3 коттеджа», «Уланбек (+водитель)»: ячейка начинается с имени
        m = re.match(r"\s*([А-ЯЁ][а-яё]{2,})(?= [а-я(]| ?\+)", text[a:b]) if h and b - a < 90 and FIO_HEAD.search(h) and not NOT_HEAD.search(h) else None
        if m and (info(m[1])["name"] or nick.first_name(m[1]) and not info(m[1])["common"]) and yo(m[1]) not in STOP and yo(m[1]) not in CAR:
            add(a + m.start(1), a + m.end(1), 48, False)

    for m in FIO_INIT.finditer(t2):
        w = m[1] or m[2]
        k = info(w)
        one = len(re.findall(r"[А-ЯЁ]\.", m[0])) == 1
        if w.isupper() and len(w) < 5 and m[1] and not (k["name"] or k["surn"]) and re.match(r"[ \u00a0]?[А-ЯЁ][а-яё]", t2[m.end():m.end() + 3]):
            continue   # «по УВР Н. К. Бурмистрова»: инициалы от следующей фамилии
        if yo(w) in STOP or (k["common"] and not k["surn"] and not k["name"] and (one or len(w) < 4)):
            continue
        if STREET_BEFORE.search(t2[max(0, m.start() - 12):m.start()]):
            continue
        add(m.start(), m.end(), 56, not k["common"] or k["surn"])

    # цепочки слов с большой буквы, где есть имя или отчество
    i = 0
    while i < len(toks):
        j = i
        if not toks[i][0][0].isupper() or len(toks[i][0]) < 2:
            i += 1
            continue
        while (j + 1 < len(toks) and toks[j + 1][0][0].isupper() and len(toks[j + 1][0]) > 1
               and re.fullmatch(GAP, t2[toks[j].end():toks[j + 1].start()])):
            j += 1
        run = toks[i:j + 1]
        ks = [info(m[0]) for m in run]
        for x, m in enumerate(run):   # «я Дубровская»: прилагательное по форме, фамилия по месту
            if not ks[x]["surnlike"] and re.search(r"[сц]к(?:ая|ой|ую|ий|ого|ому|им)$", m[0]) and TRIG.search(t2[max(0, m.start() - 18):m.start()]):
                ks[x] = {**ks[x], "surnlike": True}
        core = [x for x, k in enumerate(ks) if (k["name"] or k["patr"] or k["surnlike"]) and yo(run[x][0]) not in STOP and yo(run[x][0]) not in CAR]
        if len(run) == 1 and core and (THING.search(t2[max(0, run[0].start() - 16):run[0].start()]) or re.search(r"\d $", t2[max(0, run[0].start() - 2):run[0].start()]) and ks[0]["common"]):
            core = []   # кошка Маргарита, 8 Марта
        if core:
            lo, hi = core[0], core[-1]
            has_patr = any(ks[x]["patr"] for x in core)
            pure = [x for x in core if ks[x]["name"] and not ks[x]["common"] and not ks[x]["geo"]]
            names = [x for x in core if ks[x]["name"]]
            surn = [x for x in core if ks[x]["surnlike"] and x not in names]
            if has_patr or names:
                near = lambda x, y: not ks[x]["known"] or has_patr and ks[y]["patr"] and not (stopped(run[x][0]) or is_role(run[x][0])) and x > y and (not ks[x]["common"] or listed_surname(run[x][0])) or ((has_patr or anim_nom(run[x][0])) and not (stopped(run[x][0]) or is_role(run[x][0]) and not listed_surname(run[x][0])) and noun_like(run[x][0], run[y][0]))
                if lo > 0 and near(lo - 1, lo):
                    lo -= 1
                if hi + 1 < len(run) and near(hi + 1, hi):
                    hi += 1
            first = lo == 0 and (run[0].start() == 0 or re.search(r"[.!?\n:;][ \t\u00a0»\"]*$", t2[:run[0].start()][-6:]))
            street = STREET_BEFORE.search(t2[max(0, run[lo].start() - 12):run[lo].start()])
            quoted = t2[max(0, run[lo].start() - 1):run[lo].start()] in ("«", '"', "“")
            trig = TRIG.search(t2[max(0, run[lo].start() - 18):run[lo].start()])
            a, b = run[lo].start(), run[hi].end()
            verb = re.match(r"[ \u00a0]([а-яё]+)", t2[b:b + 24]) if first and hi == lo and i == j else None
            if brand(t2, a):
                pass
            elif verb and ks[lo]["name"] and ks[lo]["common"] and not agrees(run[lo][0], verb[1]):
                add(a, b, 47, False)
            elif first and hi == lo and ks[lo]["common"] and not has_patr and re.match(r"[ \u00a0]\d", t2[b:b + 2]):
                pass   # «Роза 300 рублей»
            elif street or (quoted and hi == lo) or (in_quotes(t2, a) and not (has_patr or (names and surn))):
                pass
            elif has_patr or (names and surn) or len(pure) >= 2:
                add(a, b, 55)
            elif pure:
                add(a, b, 50)
            elif names and (trig or not first or t2[b:b + 1] == ":" or (hi == lo and re.match(r"[,!]", t2[b:b + 1]))):
                add(a, b, 48, False)
            elif any(ks[x]["fam"] for x in surn):
                add(a, b, 47, not first)
            elif surn and trig and any(not ks[x]["common"] or re.search(r"[сц]к(?:ая|ой|ую|ий|ого|ому|им)$", run[x][0]) for x in surn):
                add(a, b, 47, True)
            elif surn and not first and any(ks[x]["surn"] and not ks[x]["geo"] and not ks[x]["common"] for x in surn):
                add(a, b, 46, False)
            elif len(run) == 1 and lone_surname(t2, run[0]):
                add(a, b, 46, False)
        elif len(run) == 1 and nick.vocative(run[0][0]) and re.match(r"[ \u00a0]?[,!]", t2[run[0].end():run[0].end() + 2]):
            add(run[0].start(), run[0].end(), 46, False)   # «Свет, глянь»
        elif len(run) == 1 and lone_surname(t2, run[0]):
            add(run[0].start(), run[0].end(), 46, False)
        elif len(run) == 2 and re.search(r"(?:^|[.!?\n:;][ \t\u00a0»\"]*)$", t2[:run[0].start()][-6:]) and lone_surname(t2, run[1]):   # «Спросили Синицу»
            add(run[1].start(), run[1].end(), 46, False)
        i = j + 1

    # имя сразу после «меня зовут», «клиент» и т. п., даже если словарь его не знает
    for m in re.finditer(r"(?:меня зовут|фио:?|г-н\w?|г-жа?|госпож[аеу]|господин\w*)[ \u00a0]+((?:[А-ЯЁ][а-яё]+[ \u00a0]?){1,3})", t2):
        s = m[1].rstrip()
        if not any(yo(w) in STOP for w in s.split()):
            add(m.start(1), m.start(1) + len(s), 49, False)

    for a, b, typ in _ner(t2):
        if typ != "PER":
            continue
        for x in re.finditer(r"[^\n]+", t2[a:b]):   # имя не продолжается в соседней ячейке или абзаце
            _ner_span(text, t2, a + x.start(), a + x.end(), add)

    # латиница: Anna Petrova
    for a, b, h in segs:
        cell = text[a:b].strip()
        if h and FIO_HEAD.search(h) and not NOT_HEAD.search(h) and re.fullmatch(r"[A-Z][a-z'-]*\.?(?: [A-Z][A-Za-z'.-]*){0,3}", cell) \
                and not any(w.lower() in LAT_STOP for w in cell.split()) and (re.search("name|nick|fio|фио|имя|customer|client|recipient|guest|patient|driver|получател|клиент|фамили", h, re.I) or any(lat_kind(w) for w in LATW.findall(cell))):
            add(a + text[a:b].index(cell), a + text[a:b].index(cell) + len(cell), 58, False)
    for a, b, h in segs:   # «petrov_av», «zaza.k» в колонке клиента
        if h and FIO_HEAD.search(h) and not NOT_HEAD.search(h) and re.fullmatch(r"[a-z]{2,}[._][a-z.]{1,14}|[a-z]{1,2}[._][a-z]{3,}", text[a:b].strip()):
            add(a, b, 58, False)
    for m in re.finditer(r"\b[A-Z]{3,}(?: [A-Z]{3,}){1,2}\b", text):   # IVANOV PETR
        if any(lat_kind(w.capitalize()) in ("name", "patr") for w in m[0].split()):
            add(m.start(), m.end(), 56, True)
    for m in re.finditer(r"\b(?:[A-Z][a-z]+(?:-[A-Z][a-z]+)? [A-Z]\.(?: ?[A-Z]\.)?|(?<=IP )[A-Z][a-z]{3,}(?: [A-Z][a-z]+)?)(?!\w)", text):
        add(m.start(), m.end(), 57, False)
    lat = list(LATW.finditer(text))
    i = 0
    while i < len(lat):
        j = i
        while (j + 1 < len(lat) and text[lat[j].end():lat[j + 1].start()] in (" ", "\u00a0") and j - i < 3
               and lat[j][0][0].isupper() == lat[j + 1][0][0].isupper()):
            j += 1
        run = lat[i:j + 1]
        ks = [lat_kind(w[0]) for w in run]
        for x in range(1, len(ks)):   # Grigoriy Volk: имя и любое слово за ним
            if ks[x - 1] == "name" and not ks[x]:
                ks[x] = "surn"
        if any(w[0].lower() in LAT_STOP or w[0] in LAT_THING for w in run):
            ks = [""] * len(run)
        for x, w in enumerate(run):   # «in May», «Pro Max»: не люди, а соседнее слово может быть человеком
            if w[0] in ("May", "Max") and w.start() and text[w.start() - 1] == " ":
                ks[x] = ""
        good = [x for x, k in enumerate(ks) if k and run[x][0][0].isupper()]
        if len(good) >= 2 and ("name" in ks or "patr" in ks) and good[-1] - good[0] == len(good) - 1:
            add(run[good[0]].start(), run[good[-1]].end(), 45, True)
        elif len(good) == 1 and ks[good[0]] == "name" and len(run[good[0]][0]) > 2 and max(map(nick.first_name, {lat_base(run[good[0]][0]), *nick.canon(lat_base(run[good[0]][0]))})) >= 50:
            add(run[good[0]].start(), run[good[0]].end(), 45, False)
        i = j + 1
    return out


def brand(t, i):
    """Название фирмы, а не человек: ООО «Роза Ветров», отель «Милан», класс «Лев Толстой»."""
    left = t[max(0, i - 60):i].split("\n")[-1]
    q = max(left.rfind("«"), left.rfind("“"))
    return q > left.rfind("»") and bool(re.search(r"(?:\b(?:ооо|ао|оао|зао|пао|тд|тк|гк|тц|жк|бц)|(?:отел|гостиниц|кафе|ресторан|магазин|салон|компани|фирм|класс|тариф|букет|клуб|центр|бренд|марк|теплоход|пансионат|санатори)[а-яё]{0,4}) ?$", left[:q], re.I))


def agrees(w, nxt):
    """«Тема растёт»: слово согласовано со сказуемым как обычное. «Тема забрал кота»: не согласовано, значит имя."""
    p = parses(nxt)[0]
    if p.tag.POS not in ("VERB", "PRTS") or p.tag.number != "sing" or not p.tag.gender or p.tag.mood == "impr":
        return True
    return any(q.tag.POS == "NOUN" and q.tag.case == "nomn" and q.tag.number == "sing" and q.tag.gender == p.tag.gender and "Name" not in q.tag for q in parses(w))


def _thing(w):
    k = info(w)
    return is_role(w) or (k["common"] and not k["surn"] and not k["name"] and not any("anim" in p.tag for p in parses(w)))


def _ner_span(text, t2, a, b, add):
    """Проверка находки нейросети: одиночные обычные слова и сокращения отбрасываем."""
    ws = list(WORD.finditer(t2, a, b))
    while ws and is_role(ws[0][0]):
        ws.pop(0)
    # «Жанна Маникюр»: обычное слово после имени не часть ФИО
    while len(ws) > 1 and info(ws[0][0])["name"] and _thing(ws[-1][0]):
        ws.pop()
        b = ws[-1].end()
    if not ws or brand(t2, a) or len(ws) == 1 and (yo(ws[0][0]) in STOP or yo(ws[0][0]) in CAR or THING.search(t2[max(0, a - 16):a]) or not re.search(r"[а-яё]", ws[0][0]) and len(ws[0][0]) < 4 or "-" in ws[0][0] and ws[0][0].split("-")[1].islower() and info(ws[0][0].split("-")[0])["common"]):
        return
    ks = [info(w[0]) for w in ws]
    if len(ws) == 1 and ws[0][0][0].isupper() and all("Poss" in p.tag for p in parses(ws[0][0])) and not KIN.match(ws[0][0]):
        add(ws[0].start(), ws[0].end(), 46, False)   # «Гулькина клиентка», «от Толькиного соседа»
        return
    if len(ws) == 1 and parses(ws[0][0])[0].tag.POS in ("VERB", "INFN", "ADVB") and ks[0]["known"]:
        return
    if len(ws) == 1 and ks[0]["common"] and not ks[0]["geo"] and nick.surname(ws[0][0]) >= 50 and yo(ws[0][0]) not in CAR and ws[0][0][0].isupper() and text[a - 1:a] != "«":
        add(ws[0].start(), ws[0].end(), 46, False)   # «Волк», «Седых»: и нейросеть, и список фамилий за
        return
    if len(ws) == 1 and not ks[0]["name"] and (ks[0]["common"] or (ks[0]["geo"] and not ks[0]["surn"] and nick.surname(ws[0][0]) < 100)):
        return
    if len(ws) == 1 and text[a:b].strip(".").isupper() and not (ks[0]["name"] or ks[0]["surnlike"]):
        return
    if text[a - 1:a] in ("«",) and len(ws) == 1:
        return
    add(ws[0].start(), max(b, ws[-1].end()), 52, any(k["name"] or k["patr"] or k["surnlike"] for k in ks))


def split_tokens(s):
    """«Иванов П.С.» -> слова + разделители (без потерь)."""
    toks = [m for m in re.finditer(r"[А-Яа-яЁё](?=\.)|[А-Яа-яЁёA-Za-z']+(?:[-\u2010\u2011][А-Яа-яЁёA-Za-z]+)*", s)]
    words, seps = [m[0] for m in toks], []
    for a, b in zip(toks, toks[1:] + [None]):
        seps.append(s[a.end():b.start() if b else len(s)])
    return words, seps


def absorb(text, spans, lo_hi):
    """«Преображенская» + «Аполлинария Ивановна», «Шакиров» + «Ильнур Ф.»: фамилия вплотную к имени входит в ФИО."""
    taken = sorted((s.start, s.stop) for s in spans)
    for s in spans:
        if s.type != "ФИО":
            continue
        ws = [w for w in WORD.findall(text[s.start:s.stop]) if len(w) > 1]
        if not ws or len(ws) > 2 or not any(info(w)["name"] or info(w)["patr"] for w in ws):
            continue
        if any(re.search(r"(?:[оеё]в|[иы]н|[сц]к)(?:а|у|ым|ая|ой|ую|ий|ого|ому|им)?$", w) and not info(w)["patr"] for w in ws if not info(w)["name"]):
            continue   # фамилия уже есть
        lo, hi = lo_hi(s.start)
        for m in (re.search(r"([А-ЯЁ][а-яё]{2,}(?:-[А-ЯЁ][а-яё]+)?)[ \u00a0]$", text[lo:s.start]), re.match(r"[ \u00a0]([А-ЯЁ][а-яё]{2,}(?:-[А-ЯЁ][а-яё]+)?)(?!\w)", text[s.stop:hi])):
            if not m:
                continue
            w, k = m[1], info(m[1])
            if yo(w) in STOP or is_role(w) or any(p.tag.POS in ("VERB", "ADVB", "PREP", "CONJ", "NPRO", "PRCL", "INFN") for p in parses(w)[:1]):
                continue
            full = m.re.pattern[0] == "(" and len(ws) == 2 and any(info(x)["patr"] for x in ws) and re.search(r"[а-яё,] $", text[max(lo, lo + m.start(1) - 2):lo + m.start(1)])   # «сервиса Шину Игорю Владимировичу»
            if not (full or k["surnlike"] or k["patr"] or re.search(r"[сц]к(?:ая|ой|ую|ий|ого|ому|им)$", w) or listed_surname(w, 10)):
                continue
            a, b = (lo + m.start(1), s.stop) if m.re.pattern[0] == "(" else (s.start, s.stop + m.end(1))
            if not any(x < b and y > a and (x, y) != (s.start, s.stop) for x, y in taken):
                s.start, s.stop = a, b
                break
    return spans


def listing(text, spans, lo_hi):
    """«Пахомова, Нурмагамбетова, Зарецкий»: сосед по перечню через запятую тоже человек."""
    out, todo, taken = [], [s for s in spans if s.type == "ФИО"], {i for s in spans for i in range(s.start, s.stop)}
    while todo:
        s = todo.pop()
        lo, hi = lo_hi(s.start)
        for m in (re.search(r"(?:^|[ :(\n])([А-ЯЁ][а-яё]{3,}(?:-[А-ЯЁ][а-яё]+)?)(?:, | и )$", text[max(lo, s.start - 40):s.start]), re.match(r"(?:, | и )([А-ЯЁ][а-яё]{3,}(?:-[А-ЯЁ][а-яё]+)?)(?!\w)", text[s.stop:hi])):
            if not m:
                continue
            a = (max(lo, s.start - 40) if m.string != text[s.stop:hi] else s.stop) + m.start(1)
            w, k = m[1], info(m[1])
            if a in taken or yo(w) in STOP or yo(w) in CAR or is_role(w) or k["common"] or k["geo"] and not k["surn"] and nick.surname(w) < 100:
                continue
            if k["name"] or k["patr"] or k["surnlike"] or not k["known"] and (listed_surname(w) or nick.first_name(w)):
                x = Span(a, a + len(w), "ФИО", 44, False)
                out.append(x)
                todo.append(x)
                taken.update(range(a, a + len(w)))
    return out


def propagate(text, spans, found_words, listed=()):
    """Найденная один раз фамилия или имя ищется во всём документе в любой форме и регистре."""
    out = []
    if not found_words:
        return out
    taken = {i for s in spans for i in range(s.start, s.stop)}
    for m in WORD.finditer(text):
        w = m[0]
        if len(w) < 3 or m.start() in taken:
            continue
        k = info(w)
        if k["common"] and not w[0].isupper() and "!" + yo(w) not in listed and not (yo(w) in listed and re.search(r"[сц]к(?:ий|ая|ой|ого|ому|им|ом|ую)$|(?:[оеё]в|[иы]н)(?:а|у|ым|е|ой)?$", w)):
            continue
        if yo(w) in found_words and k["name"] and THING.search(text[max(0, m.start() - 16):m.start()]):
            continue   # «пицца Маргарита» при живой Маргарите
        if yo(w) in found_words:
            if "!" + yo(w) not in listed and STREET_BEFORE.search(text[max(0, m.start() - 12):m.start()]):
                continue
            out.append(Span(m.start(), m.end(), "ФИО", 44, not k["common"]))
    return out


def quiet(text, spans, people):
    """Переписка: «света сказала», «у риты» строчными. Только если такой человек в тексте уже есть и рядом глагол, предлог или запятая."""
    out, toks = [], list(WORD.finditer(text))
    taken = {i for s in spans for i in range(s.start, s.stop)}
    for i, m in enumerate(toks):
        w = m[0]
        if not w.islower() or len(w) < 3 or m.start() in taken or not (info(w)["name"] or nick.vocative(w)) or not nick.canon(w) & people:
            continue
        prev = toks[i - 1][0].lower() if i and text[toks[i - 1].end():m.start()].isspace() else ""
        start = i and re.search(r"(?:^|[\n:.!?] *)$", text[max(0, m.start() - 3):m.start()])
        nxt = parses(toks[i + 1][0]) if i + 1 < len(toks) and text[m.end():toks[i + 1].start()] == " " else ()
        verb = any(p.tag.POS == "VERB" and p.tag.number == "sing" and p.tag.person != "1per" and (start or p.tag.mood != "impr") for p in nxt[:1])
        if start and nxt and nxt[0].word in ("ты", "тебе", "тебя", "а", "ну") or nick.vocative(w) and re.match(r" ?(?:[?.!)]|\n|$)", text[m.end():m.end() + 2]):
            out.append(Span(m.start(), m.end(), "ФИО", 43, False))
            continue
        if verb and any(p.tag.case == "nomn" for p in parses(w)) or prev in ("у", "к", "от", "с", "со", "для", "про") or re.match(r"[ ]?[,!]", text[m.end():m.end() + 2]):
            out.append(Span(m.start(), m.end(), "ФИО", 43, False))
    return out


def column_people(text, segs, spans):
    """В колонке почти все ячейки целиком люди: «Самарская Искра» и «Ашурбеков» в ней тоже люди."""
    from collections import defaultdict
    cols, hit = defaultdict(list), {(s.start, s.stop) for s in spans if s.type == "ФИО"}
    for a, b, col in segs:
        cell = text[a:b]
        if col is not None and cell.strip():
            cols[id(col), col.name].append((a + len(cell) - len(cell.lstrip()), a + len(cell.rstrip())))
    out = []
    for (_, name), cells in cols.items():
        if NOT_HEAD.search(name) or len(cells) < 5 or sum(c in hit for c in cells) < .6 * len(cells):
            continue
        for a, b in cells:
            if (a, b) not in hit and re.fullmatch(r"[А-ЯЁ][а-яё]+(?:-[А-ЯЁ]?[а-яё]+)?(?: [А-ЯЁ][а-яё]+(?:-[А-ЯЁ]?[а-яё]+)?){0,3}", text[a:b]) and not any(stopped(w) or is_role(w) for w in text[a:b].split()):
                out.append(Span(a, b, "ФИО", 57, False))
    return out


def suspects(text):
    """Незнакомые слова и возможные фамилии с большой буквы в середине фразы: не прячем, но показываем человеку."""
    for m in WORD.finditer(text):
        w = m[0]
        if len(w) > 3 and w[0].isupper() and w[1:].islower() and (not info(w)["known"] or info(w)["surn"] or info(w)["name"] or (listed_surname(w) and yo(w) not in STOP)) and re.search(r"[а-яё,] $", text[max(0, m.start() - 2):m.start()]) \
                and not in_quotes(text, m.start()):
            yield m
