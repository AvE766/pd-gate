"""Люди по месту в тексте: поле анкеты, ответ на «ваша фамилия?», обращение, подпись. Слово может быть любым, даже незнакомым словарю."""
import re

from . import nick
from .morph import info, parses, yo
from .names import CAR, KIN, LAT_STOP, STOP, THING, in_quotes, is_role, listed_surname
from .rules import Span

# буквы соседних алфавитов -> похожие русские, один к одному: Гүлзат, Цімох
ALIKE = str.maketrans("ӘәҒғҚқҢңӨөҰұҮүҺһІіЎўЇїЄєҐґЈјҲҳӮӯҶҷӢӣ", "АаГгКкНнОоУуУуХхИиУуИиЕеГгЙйХхУуЧчИи")
W = r"[А-ЯЁA-Z][А-Яа-яЁёA-Za-z'’-]*[А-Яа-яЁёA-Za-z]"
FIELD = re.compile(rf"(?im)^[\W\d]*(?:фамилия|имя|отчество|фамилия,? имя(?:,? отчество)?|ф\.?\s?и\.?\s?о\.?|(?:first|last|full|middle|given|family)[ _]?name|surname|name)(?: \([^)\n]*\))?[ \t]*[:—–-][ \t]*(?-i:(?P<a>{W}(?: {W}){{0,3}}))")
ASK = re.compile(r"(?im)(?:фамили[яюи]|имя|отчество|зовут|представьтесь|как к вам обращаться|получатель|отправитель)[ \t]*[?.:!]*[ \t]*\n+[ \t]*(?:[^\n:]{1,25}:|\[[^\]\n]{1,20}\]|[-–—])?[ \t]*(?P<a>[^\n,.!?;]{3,60})")
HELLO = re.compile(rf"(?m)^[> \t]*(?P<a>{W}(?: {W})?)[,!] ?(?=(?i:добр|здравст|прив|приветств|спасибо|салам|доброго))|(?i:здравствуйте|добрый день|добрый вечер|доброе утро|привет|уважаем\w+)[,!]? (?P<b>{W}(?: {W})?)(?=[,!.\n])")
SIGN = re.compile(rf"(?m)\n[ \t]*\n[ \t]*(?P<a>{W}(?: {W}){{0,2}})[ \t]*(?=\n|$)")
CALLS = re.compile(rf"(?<!\w)(?P<a>[А-ЯЁа-яё][а-яё]{{2,}})(?= (?:беспокоит|на связи|у телефона)\b)|(?i:зовут|\b(?:his|her) name is|\bdear|\bmy (?:name is|wife|husband|son|daughter)|\bthis is|\bI am|\bI'm) (?P<b>[A-Z][a-z]{{2,}}(?: [A-Z][a-z]+)?)|\b(?:Mrs|Mr|Ms|Miss|Dr)\.? (?P<c>[A-Z][\w'-]+(?: [A-Z][\w'-]+){{0,2}})")
FOREIGN = re.compile(r"(?<!\w)(?:Herr|Frau|[Dd]oamna|[Dd]omnul|Madame|Monsieur|Señora?|Signora?) (?P<a>[A-ZÀ-Ž][\w'-]+(?: [A-ZÀ-Ž][\w'-]+)?)")
KIN_CAP = re.compile(r"(?<![А-Яа-яё])(?i:заказчи(?:к|ца|ку|ка)|клиент(?:ка|ки|ке|у|а)?|пациент(?:ка|ки|а)?|сестр[аыеу]|т[её]т[яиею]|дяд[яиею]|жен[аыеу]|муж[ау]?|сын[ау]?|доч(?:ь|ка|ери|ку)|брат[ау]?|бабушк[аиеу]|племянни(?:к|ца|цы|ку|ка)|внучк[аиеу]|внук[ау]?|подруг[аиеу]|сосед(?:ка|ки|а|у)?|мастер[ау]?|стаж[её]р[ау]?|курьер[ау]?|водител[ьяю]|инженер[ау]?|сотрудни(?:к|ца|цы|цу)|коллег[аиеу]|директор[ау]?|руководител[ьяю]|начальни(?:к|ка|ку)|спец\.)(?: (?:мо[яйеёю]|мою|моего|моей|наш[аеу]?|его|е[её]|их))? (?P<a>[А-ЯЁ][а-яё]{2,}|[A-ZÀ-Ž][\w'-]{2,}(?: [A-ZÀ-Ž][\w'-]{2,})?)(?![\w»\"-])")
FROM = re.compile(r"(?<![А-Яа-яё])[Оо]т (?P<a>[А-ЯЁ][а-яё]{2,}) и (?P<b>[А-ЯЁ][а-яё]{2,})(?![\w-])")
NAMED = re.compile(r"(?i:фамили\w+)[^.\n]{0,40}[«\"](?P<a>[А-ЯЁ][а-яё]{2,})[»\"]")
LASTLINE = re.compile(r"[.!?…)] ?\n?[ \t]*(?P<a>[А-ЯЁ][а-яё]{2,})[ \t]*\.?\s*\Z")
MID = re.compile(r"(?<=[а-яё,] )(?P<a>[А-ЯЁ][а-яё]{2,})(?![\w»\"-])")
CYR_NICK = re.compile(r"(?<![\w@./])@[А-Яа-яЁё][\wЁё.]{2,30}")
INIT_L = re.compile(r"(?<![\w.])(?:[А-ЯЁA-Z]\.[ \u00a0]?){1,2}$")
PARTICLE = re.compile(r"(?: (?:ван|фон|дер|ден|де|ибн|бин|аль|эль|van|von|der|den|de|bin|ibn|al|el|la|di|da))+ [A-ZА-ЯЁ][\w'-]+")
LAW = re.compile(r"(?i)(?:закон|правил|принцип|эффект|теорем|кривая|кривую|синдром|болезн|диаграмм|шкал|критери)[а-яё]{0,3} (?:[А-ЯЁ][а-яё]+(?: ?[-—–] ?| и ))?$")
NOPE = set("да нет не ага угу так ну сейчас минуту записываю диктую можно верно принято хорошо понял поняла спасибо слушаю алло адрес номер телефон отчество фамилия имя город".split())
HI = set("ассаламу ассалам ассалому алейкум салам уалейкум ассалаумагалейкум салем саламатсызбы добрый доброе здравствуйте".split())


SHORT = "Ни|Ли|Пак|Ким|Цой|Тен|Югай|Хан|Кан|Юн|Нам|Лим|Шин|Дин|Ан|Но|Ю|Эм|О|Те|Огай|Хван|Хе|Тэ|Шор|Шац|Кац|Бах|Мун|Сон|Чен|Лю|Ван|Ма|Го"
SHORT_R = re.compile(rf"[ \u00a0](?:{SHORT})(?![\w-]|\.\w)")   # Владислав Ни
CELL = re.compile(r"[А-ЯЁ][а-яё]{2,} [А-ЯЁ]\.")   # Дарима Б.
EN = set("""james john robert michael william david richard joseph thomas charles christopher daniel matthew anthony mark steven paul andrew joshua kevin brian george edward ronald timothy jason jeffrey ryan jacob gary nicholas eric jonathan stephen larry
justin scott brandon benjamin samuel frank gregory raymond patrick jack dennis jerry tyler aaron jose henry adam douglas nathan peter zachary kyle noah ethan jeremy walter keith roger terry sean gerald carl harold dylan arthur lawrence jordan jesse bryan
mary patricia jennifer linda elizabeth barbara susan jessica sarah karen lisa nancy betty sandra margaret ashley kimberly emily donna michelle carol amanda melissa deborah stephanie rebecca laura helen sharon cynthia kathleen amy angela shirley brenda emma
anna pamela nicole samantha katherine christine rachel carolyn janet maria olivia heather diane julie joyce victoria ruth virginia lauren kelly christina joan evelyn judith andrea hannah megan cheryl jacqueline martha madison teresa gloria sara janice ann
nathalie marieke pierre jean marie claire sophie camille luc julien antoine giulia marco luca paolo giovanni francesca hans klaus jurgen stefan sabine ulrike heike petra anke pablo carlos juan miguel sofia lucia carmen eleni nikos yannis dimitris maria
mehmet mustafa ahmet ayse fatma emre murat ali omar ahmed mohammed mohamed muhammad khalid hassan hussein fatima aisha layla yusuf ibrahim abdul raj priya amit sanjay deepak wei li ming chen yuki hiroshi kenji lars sven bjorn erik ingrid astrid jan piet kees""".split())
EN_MAN = re.compile(rf"(?<![\w@./-])(?P<a>[A-Z][a-z]+(?: (?:van|von|der|den|de|la|di|da|bin|al|el))*(?: [A-Z][\w'-]+){{1,2}})(?![\w@])")
SAID = re.compile(r"(?i)(?<![а-яё])(?:фамили[яюи]|семь[яеюи]|ака|на имя(?: мамы| папы| жены| мужа)?|это(?= [а-яё]+ (?:из|слушай|звоню|беспокоит)\b)) (?P<a>[а-яё]{4,}(?: [а-яё]{4,})?)(?![\w-])")
FAMILY = re.compile(r"(?<![а-яё])(?i:семь(?:я|и|е|ю|[её]й)) (?P<a>[А-ЯЁ][а-яё]+)(?![\w-])")
START = re.compile(r"(?<=[.!?:] )(?P<a>[А-ЯЁ][а-яё]{3,}(?:[оеё]в|[иы]н)а?)(?=, )")
LINE_NAME = re.compile(r"(?m)(?:^|(?<=[:.!?] ))(?P<a>[А-ЯЁ][а-яё]{2,}) (?P<b>[а-яё]+)")
LOWER = re.compile(r"(?<![\w@./-])[а-яё]{5,}(?![\w@-])")
LAT_PAIR = re.compile(r"(?<![\w@./-])(?:(?P<a>[A-Z]\. ?[A-Z][a-z]{3,}|[A-Z][a-z]+(?: (?:van|von|der|den|de)){1,2} [A-Z][a-z]+)|(?P<b>[A-Z][a-z]{2,} [A-Z][a-z]+(?:shvili|dze|[yi]an|enko|[oe]va?|skiy|sky|skaya|uly|kyzy))|(?P<c>[A-Z]{3,}(?:OV|EV|IN|OVA|EVA|INA|ENKO|SKIY|SKAYA) [A-Z]{3,}))(?![\w@])")
CAPS_DOC = re.compile(r"(?<![\w-])(?P<a>[A-Z]{3,}(?: [A-Z]{2,}){1,2})(?=,? (?:\d{2} ?\d{7}|[A-Z]{0,2}\d{6,9}|passport|\d\d[./-]\d\d[./-]\d{4}))")
LOW_PATR = re.compile(r"(?<![а-яё-])(?P<a>[а-яё]{3,} [а-яё]{3,} (?P<p>[а-яё]{5,}(?:ович|евич|ьич|овн|евн|ичн)(?:а|у|ем|ом|е|ы|ой|ою)?))(?![а-яё-])")
CROWD = set("коллеги друзья девочки девушки ребята всем все мама народ команда господа мужчины дамы товарищи партнеры клиенты соседи родители мальчики дорогие уважаемые дамы жители собственники админ админы шеф начальник босс брат сестра да нет ок".split())


PLACE = re.compile(r"(?i)(?:ул\.?|улиц\w+|пр\.|просп\w*\.?|метро|жк|г\.|город\w*|с\.|пос\w*\.?|район\w*|фирм\w+|магазин\w*|бренд\w*|модел\w+|товар\w*|сорт\w*|на|в|из|до|по)[ ]$")


def usable(w, strict=True):
    """Слово может быть именем: не роль, не служебное; strict ещё и не обычное слово."""
    lw = yo(w)
    if len(w) < 2 or lw in STOP | CAR | NOPE | HI or lw in LAT_STOP or is_role(w) or KIN.fullmatch(lw) and not info(w)["name"]:
        return False
    if not re.search("[А-Яа-яЁё]", w):
        return True
    k = info(w)
    return not strict or not k["common"] or k["name"] or k["surn"] or listed_surname(w, 100)


def find(text, talk):
    out = []

    def add(a, s, p, sure=False, strict=True):
        ws = s.split()
        if ws and all(usable(w.strip(".-'’"), strict) for w in ws):
            out.append(Span(a, a + len(s), "ФИО", p, sure))
    for m in FIELD.finditer(text):
        add(m.start("a"), m["a"], 58, True, False)
    for m in ASK.finditer(text):
        s = m["a"].rstrip()
        if len(s.split()) < 4 and re.fullmatch(r"[А-Яа-яЁёA-Za-z' -]+", s) and any(parses(w)[0].tag.POS in ("NOUN", "ADJF", None) or not info(w)["known"] for w in s.split()):
            add(m.start("a"), s, 53)
    for rx, p in ((HELLO, 53), (SIGN, 51), (CALLS, 53)):
        for m in rx.finditer(text):
            for g in m.groupdict():
                if m[g]:
                    s = m[g]
                    if rx is SIGN and not (len(s.split()) < 4 and any(known_person(w) for w in s.split())):
                        continue
                    if s.isupper() and len(s) < 6:
                        continue
                    if rx is HELLO and any(yo(w) in CROWD for w in s.split()):
                        continue
                    add(m.start(g), s, p, strict=rx is not HELLO)
    for m in FOREIGN.finditer(text):
        out.append(Span(m.start("a"), m.end("a"), "ФИО", 53, False))
    for rx in (KIN_CAP, FROM, NAMED, LASTLINE):
        for m in rx.finditer(text):
            for g, w in m.groupdict().items():
                k = info(w)
                if rx is LASTLINE and not (known_person(w) or nick.first_name(w) >= 5) or is_role(w) or k["geo"] and not k["name"] and nick.first_name(w) < 5:
                    continue
                add(m.start(g), w, 47, strict=False)
    for m in MID.finditer(text):   # «поправил Ярик», «Алмаз извинялся», «Перезвонить Жумабековой»
        w = m["a"]
        k = info(w)
        if (k["name"] and not k["geo"] or nick.first_name(w) >= 5 and not k["geo"] or not k["known"] and k["surnlike"]) and usable(w, False) and not THING.search(text[max(0, m.start() - 16):m.start()]) and yo(w) not in CAR and not PLACE.search(text[max(0, m.start() - 14):m.start()]) and not in_quotes(text, m.start()) and not re.match(r" (?:район|област|улиц|ул\.|шоссе|проспект|пр|\d)", text[m.end():m.end() + 9]):
            add(m.start(), w, 44, strict=False)
    for m in EN_MAN.finditer(text):
        ws = m["a"].lower().split()
        if ws[0] in EN and not set(ws) & LAT_STOP and not re.search(r"(?i)\b(?:street|avenue|road|hotel|tower|street|bay|beach|group|university|bank)$", m["a"]):
            out.append(Span(m.start(), m.end(), "ФИО", 53, False))
    for m in CAPS_DOC.finditer(text):
        out.append(Span(m.start("a"), m.end("a"), "ФИО", 53, False))
    for m in LOW_PATR.finditer(text):
        a, b, _ = m["a"].split()
        words = [w for w in (a, b) if info(w)["known"] and not (info(w)["name"] or info(w)["surn"] or info(w)["surnlike"])]
        if (info(m["p"])["patr"] or re.search(r"(?:овна|евна|ович|евич)(?:а|у|ем|ом|е|ы|ой)?$|(?:овн|евн)(?:ы|е|у|ой)$", m["p"])) and not words:
            out.append(Span(m.start("a"), m.end("a"), "ФИО", 53, False))
    for m in SAID.finditer(text):   # расшифровка без заглавных: «фамилия бжахов», «это тамуна из агентства»
        at = m.start("a")
        for w in m["a"].split():
            k = info(w)
            if not (not k["known"] or k["surnlike"] and not k["common"]) or not usable(w):
                break
            out.append(Span(at, at + len(w), "ФИО", 47, False))
            at += len(w) + 1
    for m in LOWER.finditer(text):   # «повар у нас хасанби»: словарь не знает, в списке имён есть
        k = info(m[0])
        if not (k["common"] or k["geo"] or k["listed"]) and nick.first_name(m[0]) >= 3 and usable(m[0]) and not THING.search(text[max(0, m.start() - 16):m.start()]) and not PLACE.search(text[max(0, m.start() - 14):m.start()]):
            out.append(Span(m.start(), m.end(), "ФИО", 43, False))
    for m in FAMILY.finditer(text):
        add(m.start("a"), m["a"], 47, strict=False)
    for m in START.finditer(text):   # «Сейтжанов, с тебя кофе»: незнакомая словарю фамилия в начале фразы
        k = info(m["a"])
        if k["surnlike"] and not k["common"] and not k["geo"] and not k["known"]:
            add(m.start("a"), m["a"], 44)
    for m in LINE_NAME.finditer(text) if talk else ():   # «Ислам боится Бурана», «Коль запиши меня» в начале реплики
        w, nxt = m["a"], parses(m["b"])[0].tag
        if nick.first_name(w) >= 100 and info(w)["name"] and nxt.POS == "VERB" and nxt.person == "3per" and nxt.number == "sing" or nick.vocative(w) and nxt.mood == "impr":
            add(m.start("a"), w, 46, strict=False)
    for m in LAT_PAIR.finditer(text):
        if not set(re.findall("[a-z]+", m[0].lower())) & LAT_STOP:
            out.append(Span(m.start(), m.end(), "ФИО", 53, False))
    for m in CYR_NICK.finditer(text):
        out.append(Span(m.start(), m.end(), "АККАУНТ", 60, False))
    if talk:   # незнакомое словарю слово с большой буквы в переписке: Берме, Мунгалов, Мехрубон
        for m in re.finditer(r"(?<![\w«\"“@./-])[А-ЯЁ][а-яё]{3,}(?![\w»\"-])(?! ?\d)", text):
            w = m[0]
            k = info(w)
            if (not k["known"] or k["surnlike"] and not k["common"]) and not k["geo"] and usable(w) and not in_quotes(text, m.start()) and not re.search(r"(?:ать|ять|ить|еть|ция|ость|ение|ание|ировать|юсь|ешь|ишь|йте|ться|тся|оо|аа|уу|хаха)$", w) \
                    and not re.search(r"(?i)(?:ул\.?|улиц\w+|пр\.|просп\w*\.?|метро|жк|г\.|город\w*|с\.|пос\w*\.?|район\w*|фирм\w+|магазин\w*|бренд\w*|модел\w+|на|в|из|до|по)[ ]$", text[max(0, m.start() - 12):m.start()]) and not re.match(r" (?:район|област|улиц|ул\.|шоссе|проспект|пр)", text[m.end():m.end() + 9]):
                out.append(Span(m.start(), m.end(), "ФИО", 43, False))
    return out


def known_person(w):
    k = info(w)
    return k["name"] and not k["geo"] or k["patr"] or k["surnlike"] and not k["common"] or nick.first_name(w) >= 20


def widen(text, spans, seg):
    """Инициалы слева («П.А. Вайсман») и частицы справа («Юлиана ван дер Берг») входят в ФИО."""
    for s in spans:
        if s.type != "ФИО" or s.prio >= 98:
            continue
        lo, hi = seg(s.start)
        m = INIT_L.search(text[max(lo, s.start - 7):s.start])
        if m and not re.search(r"(?:^|\W)(?:г|ул|д|с|п|м)\.[ ]?$", text[max(lo, s.start - 4):s.start]):
            s.start = max(lo, s.start - 7) + m.start()
        if s.stop < hi and " " not in text[s.start:s.stop] and info(text[s.start:s.stop])["name"]:
            m = SHORT_R.match(text, s.stop, hi)
            if m:
                s.stop, s.prio = m.end(), s.prio + 1
        m = PARTICLE.match(text, s.stop, hi)
        if m:
            s.stop = m.end()
            s.prio += 2
    return spans


def joined(text, spans):
    """«Юлия Андреевна» и «Андреевна С.» пересекаются: это одно ФИО, берём целиком."""
    ppl = sorted((s for s in spans if s.type == "ФИО" and 50 <= s.prio < 60), key=lambda s: (s.start, -s.stop))
    out = [s for s in spans if not (s.type == "ФИО" and 50 <= s.prio < 60)]
    for s in ppl:
        p = out[-1] if out and out[-1].type == "ФИО" and 50 <= out[-1].prio < 60 else None
        if p and s.start < p.stop and s.stop > p.stop and "\n" not in text[p.start:s.stop] and len(text[p.start:s.stop].split()) < 5:
            p.stop, p.prio, p.sure = s.stop, max(p.prio, s.prio), p.sure or s.sure
        elif p and s.stop <= p.stop and re.fullmatch(r"[A-Za-z'’. -]+", text[p.start:p.stop]):
            p.prio, p.sure = max(p.prio, s.prio), p.sure or s.sure
        else:
            out.append(Span(s.start, s.stop, s.type, s.prio, s.sure))
    return out


def drop(text, spans):
    """Закон Мерфи, эффект Даннинга, «Вера в себя», НДФЛ: не люди."""
    out = []
    for s in spans:
        if s.type == "ФИО" and s.prio < 57:
            val = text[s.start:s.stop].strip(". ")
            if " " not in val:
                if yo(val) in ("лари", "сомони"):   # деньги, а не Лара
                    continue
                if LAW.search(text[max(0, s.start - 40):s.start]) or yo(val) in HI or yo(val) == "вера" and re.match(r" в (?:себя|сво|лучш|успех|результат|люд|завтра)", text[s.stop:s.stop + 14]):
                    continue
                if val.isupper() and 1 < len(val) < 6 and re.search("[А-ЯЁ]", val) and "." not in val and not (info(val)["name"] or info(val)["patr"] or listed_surname(val, 20)):
                    continue
        out.append(s)
    return out
