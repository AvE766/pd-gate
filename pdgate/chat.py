"""Переписки и расшифровки: кто автор строки. Авторов прячем и ищем по всему тексту."""
import re
from collections import Counter

from .morph import info, parses, yo
from .names import KIN, LATW, STOP, WORD, is_role, listed_surname, person_like
from .nick import first_name
from .rules import Span

DAY = r"\d{1,4}[./-]\d{1,2}[./-]\d{2,4}"
TIME = r"\d{1,2}:\d{2}(?::\d{2})?(?:[ \u202f\u00a0]?[AaPp]\.?[Mm]\.?)?"
INV = "[\u200e\u200f\u202a-\u202e]*"
STAMP = rf"(?:\[{DAY},? {TIME}\]|{DAY},? {TIME}(?: [-–—])?|\[{TIME}(?:, {DAY})?\])"
LINE = re.compile(rf"^{INV}{STAMP}[ \u00a0]{INV}(?P<who>[^:\n]{{1,60}}?):(?=[ \n]|$)", re.M)
TG = re.compile(rf"^{INV}(?P<who>[^\n\[\]:]{{1,60}}?),? \[(?:{DAY}|\d{{1,2}} \w+\.? \d{{4}}),?(?: at| в)? {TIME}\]:?[ ]*(?=\n|$)", re.M)
TG2 = re.compile(r"\"(?:from|actor|author|sender)\": ?\"(?P<who>[^\"\n]{1,60})\"|class=\"from_name\">\s*(?P<who2>[^<\n]{1,60}?)\s*<", re.M)
SYS = re.compile(rf"^{INV}{STAMP}[ \u00a0]{INV}(?P<who>[^:\n]{{1,60}}?) (?:(?:добавил|удалил|исключил|пригласил)(?:\(а\)|а)?(?P<to> [^:\n]+)?|(?:создал|изменил|вышел|вышла|покинул|присоединил|закрепил)[^:\n]*)$", re.M)
SPEAK = re.compile(rf"^[ \t>*_#-]*(?P<t>[\[(]?{TIME}[\])]?[ \t]*[-–—]?[ \t]*)?[*_]{{0,2}}(?P<who>[A-Za-zА-Яа-яЁё][^:\n\[\](){{}}|;=/\"«]{{0,45}}?)(?P<t2>[ ]*[\[(]?{TIME}[\])]?)?[*_]{{0,2}}:(?=[ \n*_]|$)", re.M)
NOT_WHO = set("вы вас you я мы они система чат группа итого адрес телефон тема дата сумма копия кому от почта вопрос ответ запись комментарий важно примечание ps p.s пример "
              "сбер тинькофф модератор интервьюер корреспондент корр героиня герой женщина мужчина девушка отец мать лаборатория респондент оператор собеседник голос абонент жилец кандидат соискатель звонящий звонящая hr др from to cc sent subject date робот автоответчик".split())


def words_of(s):
    return [m for m in re.finditer(rf"{WORD.pattern}|{LATW.pattern}|(?<= )[A-Z](?=\.?$)", s)]


HONOR = re.compile(r"(?:байке|эже|ака|опа|апа|хола|ага|агай|эжей)", re.I)   # уважительное обращение, не имя
TECH = re.compile(r"(?i)(?:speaker|user|voice|channel|agent|client|operator|unknown|спикер|голос|участник|канал|оператор|клиент)[_\d.]")   # SPEAKER_00: подпись программы, не человек
FLAT = re.compile(r"(?: из)? \d{1,4}(?:-?[а-яё]{1,2})?(?![\w])")   # «Гена 56кв»: квартира вместо фамилии


def _skip(w):
    if w == "Тёма":
        return False
    lw = yo(w)
    return lw in NOT_WHO or lw in STOP or is_role(w) or (KIN.fullmatch(lw) and not info(w)["name"])


def _label(text, a, b, sure):
    """Какие слова в подписи автора личные."""
    s = text[a:b]
    if re.search(r"\d{5}|@", s):
        return []
    if re.fullmatch(r"(?=.*[_\d])[\w.]{4,}", s) and not TECH.match(s) and re.search(r"[^\W\d_]{3}", s):   # ник одним словом: Zalina_05
        return [(a, b, False)]
    ws = [m for m in words_of(s) if not _skip(m[0])]
    ws = [m for m in ws if (len(m[0]) > 1 or m[0].isupper() and m is not ws[0]) and not (len(m[0]) < 3 and m[0].islower())]
    if not ws:
        return []
    good = [m for m in ws if person_like(m[0])]
    if yo(ws[0][0]) in ORGW and not good:
        return []
    pick = good or (ws if sure else [])
    pick = [m for m in pick if s[m.start() - 1:m.start()] != "(" or m in good]   # Дима (электрик)
    if good:   # «Жанна Маникюр»: занятие не часть имени, а «Инна Борода» часть
        pick = [m for m in ws if m in good or listed_surname(m[0], 20) or re.fullmatch("[A-ZА-ЯЁ]", m[0]) or not info(m[0])["known"] or any("anim" in p.tag for p in parses(m[0]))]
        pick = [m for m in pick if m in good or s[m.start() - 1:m.start()] != "("]
        # второе слово подписи с большой буквы может быть фамилией: «Милана Клин», «Вика Степная»
        pick += [m for m in ws if m not in pick and m.start() > good[0].start() and m[0][0].isupper() and yo(m[0]) not in ORGW and s[m.start() - 1:m.start()] == " "]
        pick.sort(key=lambda m: m.start())
    out = [(a + m.start(), a + m.end(), bool(good)) for m in pick]
    for m in re.finditer(r"\((?:мама|папа|бабушка|дедушка|няня) (?P<a>[А-ЯЁ][а-яё]{2,})", s):
        out.append((a + m.start("a"), a + m.end("a"), False))
    flat = FLAT.match(s, good[-1].end()) if good else None
    if flat:
        out.append((a + good[-1].end() + 1, a + flat.end(), False))
    return out


MAIL = re.compile(r"^[> \t]*(?:От|Кому|Копия|From|To|Cc|Отправитель|Получатель)[ \t]*:[ \t]*(?P<who>[^\n]{2,300})", re.M | re.I)
SIGN = re.compile(r"^[> \t]*(?:С уважением|С наилучшими|Best regards|Best|Kind regards|Regards|Спасибо)[,.!]?[ \t]*\n[> \t]*(?P<who>[A-ZА-ЯЁ][^\n,;:|]{1,45})", re.M)
ONE = re.compile(r"(?<![\w.@«\"-])[A-ZА-ЯЁ][A-Za-zА-Яа-яЁё'-]+(?: [A-ZА-ЯЁ](?:[A-Za-zА-Яа-яЁё'-]+|\.)){0,2}(?![\w@])")


def mail(text):
    """Письма: люди в строках «От», «Кому», «Копия» и в подписи. Компании и отделы пропускаем."""
    out = []
    for rx in (MAIL, SIGN):
        for m in rx.finditer(text):
            for x in ONE.finditer(text, m.start("who"), m.end("who")):
                ws = x[0].split()
                if any(_skip(w) or yo(w) in ORGW for w in ws if len(w) > 2) or x[0].isupper() and len(x[0]) < 5:
                    continue
                if len(ws) > 1 or person_like(ws[0]):
                    out.append(Span(x.start(), x.end(), "ФИО", 57, any(person_like(w) for w in ws if len(w) > 2)))
    return out


ORGW = set("агентство пекарня лаборатория фулфилмент агрохолдинг кфх пвз доставка отдел служба команда компания группа центр школа студия салон клиника магазин склад бухгалтерия поддержка администрация department team support sales office group ltd llc inc info".split())
PART = re.compile(r"\+?\d(?:[ \-()]{0,2}\d)*")


CODES = {"971": 12, "995": 12, "998": 12, "996": 12, "992": 12, "994": 12, "375": 12, "993": 11, "374": 11, "373": 11}   # сколько цифр в номере страны


def split_phones(text):
    """Номер, набранный в нескольких сообщениях подряд: «8 927 415», следом «0», следом «09-33»."""
    starts = {m.end() for m in LINE.finditer(text)} | {m.end() for m in TG.finditer(text)}
    starts = sorted(starts or {m.end() for m in SPEAK.finditer(text)})
    parts = []
    for a, b in zip(starts, starts[1:] + [len(text)]):
        while a < b and text[a] in " \n":
            a += 1
        body = text[a:b].split("\n", 1)[0]
        tail = re.search(r"(?:^|(?<=[ :]))\+?[789](?:[ \-()]{0,2}\d){2,9}$", body.rstrip())   # «тел её 8 926 510»
        parts.append((PART.match(text, a), re.compile(re.escape(tail[0])).search(text, a + tail.start()) if tail else None))
    out = []
    for i, (m, tail) in enumerate(parts):
        m = tail or m
        d = re.sub(r"\D", "", m[0]) if m else ""
        if not (3 < len(d) < 11 and (re.match(r"[78]9|9\d\d", d) or m[0][0] == "+")):
            continue
        need, got = CODES.get(d[:3], 12 if d[:2] == "90" else 11) if m[0][0] == "+" else 11 if d[0] in "78" else 10, [m]
        skip = 0
        for n, _ in parts[i + 1:i + 5]:
            if len(d) >= need:
                break
            if not n:   # «ой не то отправил» между частями номера
                skip += 1
                if skip > 1:
                    break
                continue
            x = re.sub(r"\D", "", n[0])
            if len(d) + len(x) > need:
                break
            d += x
            got.append(n)
        # цифру легко пропустить: два похожих куска подряд прячем и при неполном номере
        if len(got) > 1 and need - len(d) < 2:
            out += [Span(g.start(), g.end(), "ТЕЛЕФОН", 86) for g in got]
    return out


def authors(text):
    """-> (места, это переписка?)."""
    out, chat = [], 0
    for rx in (LINE, TG, TG2, SYS):
        for m in rx.finditer(text):
            chat += 1
            for g in ("who", "who2", "to"):
                if g in m.groupdict() and m[g]:
                    out += _label(text, m.start(g), m.end(g), g != "to")
    n = Counter(yo(m["who"].strip()) for m in SPEAK.finditer(text))
    talk = sum(c for c in n.values() if c > 1)
    for m in SPEAK.finditer(text):
        who = m["who"].strip()
        if len(who.split()) > 4 or not who[0].isupper():
            continue
        if n[yo(who)] > 1 or m["t"] or m["t2"]:
            ws = words_of(who)
            alive = ws and len([w for w in ws if not HONOR.fullmatch(w[0])]) == 1 and n[yo(who)] > 1 and first_name(ws[0][0]) > 0 or any(any("anim" in p.tag for p in parses(w[0])) or not info(w[0])["known"] for w in ws)
            out += _label(text, m.start("who"), m.start("who") + len(who), alive and len(ws) < 3)
    spans, last = [], None
    out += [(s.start, s.stop, s.sure) for s in mail(text)]
    for a, b, sure in sorted(set(out)):
        if last and re.fullmatch(r"[ \u00a0]", text[last.stop:a]):
            last.stop, last.sure = b, last.sure or sure
        elif not last or a >= last.stop:
            last = Span(a, b, "ФИО", 57, sure)
            spans.append(last)
    return spans, chat > 2 or talk > 5
