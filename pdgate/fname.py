"""Названия файлов. В них нет контекста, поэтому правило обратное: видно только знакомое, остальное прячем."""
import re
import unicodedata

from .morph import info, parses
from .vault import ALT, CASE_WORDS

CASES = "|".join(sorted(set(CASE_WORDS.values())))
BARE = re.compile(rf"\[?(?<![A-Za-zА-Яа-яЁё])({ALT})_(\d+)(?:-(\d+))?(?:\.({CASES})(?![а-яё]))?(?!\d)\]?")
LATIN = frozenset("""agreement agreements contract contracts addendum amendment annex appendix exhibit schedule assignment invoice proforma pro forma receipt act acts report letter letters memo memorandum
nda mou loi spa sha sla kyc aml po msa sow dd no nr num of and the to for from by with without on in at a an or re vs per
share shares purchase sale sales sell transfer lease tenancy rent loan service services supply agency employment consulting consultancy franchise license licence consignment settlement deed
payment payments third party parties buyer seller company client customer supplier vendor agent principal lender borrower tenant landlord employer employee director shareholder partner
draft final copy scan scanned signed unsigned clean redline version ver rev revised new old original translation translated page pages part template form sample example
en eng ru rus ar de fr es english russian arabic german french
january february march april may june july august september october november december jan feb mar apr jun jul aug sep sept oct nov dec
pdf doc docx xls xlsx csv txt md img image photo file document documents doc docs list table data base export report reports price prices offer quote quotation order orders bank statement statements account accounts tax vat
passport visa certificate registration trade commercial power attorney resolution minutes meeting board general terms conditions policy privacy confidential internal external usd eur aed rub gbp
masked print card individual corporate reference protocol annual monthly quarterly project plan budget summary review check delivery warranty equipment office property real estate insurance claim notice termination confirmation request response""".split())
CYR = frozenset("""договор дог доп допник допсоглашение соглашение приложение акт счет счёт фактура накладная поручение доверенность протокол решение устав письмо кп тз тк нда пд смета спецификация
копия скан подпись подписи подписано подписан черновик проект финал итог версия вер ред редакция правки исправлено исправленный новый старый общий без под на от по к с со о об и в во из для до за при или не
англ рус анг руб долл евро инн бик рф оаэ ип ооо ао пао зао гк мсб нпд усн ндс г год года номер лист стр страница часть
чат чата чаты чатов звонок звонка звонки звонков запись записи текст тексты сообщение сообщения заметка заметки диалог диалоги фото
январь января февраль февраля март марта апрель апреля май мая июнь июня июль июля август августа сентябрь сентября октябрь октября ноябрь ноября декабрь декабря""".split())
STEMS = re.compile(r"(?:договор|соглашени|допсоглашени|приложени|поручени|доверенност|накладн|спецификаци|смет|расписк|заявлени|заявк|справк|выписк|выгрузк|переч[ае]н|реестр|список|списк|отч[её]т|протокол|собрани|решени|устав|политик|инструкци"
                   r"|регламент|положени|анкет|резюме|переписк|письм|уведомлени|претензи|расч[её]т|график|план|бланк|шаблон|образец|образц|таблиц|баз|данн|документ|паспорт|свидетельств|лицензи|сертификат|полис|квитанци|чек|чек-лист|плат[её]ж|оплат"
                   r"|презентаци|предложени|коммерческ|трудов|агентск|дополнительн|гарантийн|товарн|кассов|банковск|налогов|бухгалтерск|кадров|штатн|аренд|поставк|займ|услуг|работ|подряд|купл|продаж|ремонт|визов|копи|верси|проект|выписк|бриф|опросник|вопрос|ответ)[а-яё]{0,5}(?:-отч[её]т[а-я]*)?")
ROLES = re.compile(r"(?:клиент|покупател|продав|заказчик|исполнител|подрядчик|поставщик|арендатор|арендодател|агент|принципал|сотрудник|работник|директор|партн[её]р|учредител|участник|акционер|бухгалтер|менеджер|мастер|водител|пациент|ученик|физлиц|юрлиц)[а-яё]*")
TOKEN = re.compile(r"[^\W_]+(?:['’‑-][^\W\d_]+)*")


def _date(d):
    n = [int(d[a:b]) for a, b in ((0, 2), (2, 4), (4, 8))] if len(d) == 8 else None
    m = [int(d[a:b]) for a, b in ((6, 8), (4, 6), (0, 4))] if len(d) == 8 else None
    return any(x and 0 < x[0] < 32 and 0 < x[1] < 13 and 1990 < x[2] < 2100 for x in (n, m))


def familiar(w):
    """Можно ли показать это слово из названия."""
    lw = w.lower()
    if w.isdigit():
        return len(w) < 5 or _date(w)
    if re.fullmatch(r"(?:v|ver|rev|q|p|№|в|р|ч|стр)?\d{1,3}(?:st|nd|rd|th|й|го|я|е)?", lw):
        return True
    if len(w) == 1 and w.islower():
        return True
    if "-" in w or "‑" in w:
        return all(familiar(x) for x in re.split(r"[-‑]", w) if x)
    n = re.fullmatch(r"([a-zа-яё]{3,})\d{1,2}", lw)   # «чат2», «договор3»
    if n and (n[1] in CYR or n[1] in LATIN or STEMS.fullmatch(n[1])):
        return True
    if re.search(r"\d", w) or re.search(r"[a-z]", lw) and re.search(r"[а-яё]", lw):
        return False
    if re.fullmatch(r"[a-z]+", lw):
        return lw in LATIN and (len(w) > 1 or w.islower())
    if not re.fullmatch(r"[а-яё]+", lw):
        return False
    if lw in CYR:
        return len(w) > 1 or w.islower()
    if ROLES.fullmatch(lw) or STEMS.fullmatch(lw):
        return True
    if w[:1].isupper():   # «Ветер», «Роса», «Сокол»: с большой буквы это может быть фирма или фамилия
        return False
    k = info(lw)
    if not k["known"] or not k["common"] or len(lw) < 4 or any(k[x] for x in ("name", "patr", "surn", "fam", "geo", "listed")):
        return False
    return not any("anim" in p.tag for p in parses(lw) if p.score > 0.1)   # «мельник», «волк»


def hide(name, vault):
    """Название (часть могла быть уже спрятана) -> название, где незнакомые слова заменены метками."""
    s = unicodedata.normalize("NFC", name)
    out, last = "", 0
    for m in [*BARE.finditer(s), None]:
        out += _plain(s[last:m.start() if m else len(s)], vault)
        if m:
            out += f"[{m[0].strip('[]')}]"
            last = m.end()
    return out


# рядом с именем или фирмой это часть имени: April Summers, May, June, ООО
DOUBLE = frozenset("april may june august march jan mar mark ооо ао пао зао ип and of the to for from by with without on in at a an al de ru en ar и в на от по к с о из для до за при или не без под trade commercial power general bank star".split())


def stem(raw, vault, words=(), forms=(), deep=False, firms=False, strict=False):
    """Название исходного файла -> безопасное название чистой копии."""
    from . import engine
    s = re.sub(r"_+", " ", unicodedata.normalize("NFC", raw))
    ps = engine.mask_segments([(s, "")], vault, words, forms, deep, firms, strict)[3][0]
    chosen = {x for w, t in words if t != "НЕТ" for x in re.findall(r"[^\W_]+", w.lower())} | {f[1:] for f in forms if f.startswith("!")}
    show = lambda w: w.lower() not in chosen and w.lower() not in DOUBLE and bool(re.fullmatch(r"[^\W\d_]{2,}", w)) and familiar(w)
    out, last = "", 0
    for a, b, mark in sorted(ps):
        out += s[last:a]
        val, last = s[a:b], b
        ts = list(TOKEN.finditer(val))
        if not mark.startswith(("[ФИО", "[КОМПАНИЯ", "[СЛОВАРЬ", "[АККАУНТ")) or not any(show(t[0]) for t in ts) or all(show(t[0]) for t in ts):
            out += mark
            continue
        i = at = 0   # «GREGOR AGREEMENT KLR»: слово «agreement» показываем, остальное прячем
        while i < len(ts):
            if show(ts[i][0]):
                i += 1
                continue
            j = i
            while j + 1 < len(ts) and not show(ts[j + 1][0]):
                j += 1
            out += val[at:ts[i].start()] + vault.put(mark[1:mark.rindex("_")], val[ts[i].start():ts[j].end()])
            at, i = ts[j].end(), j + 1
        out += val[at:]
    return flat(hide(out + s[last:], vault))


def _plain(s, vault):
    s = s.replace("_", " ")
    res, last, ts = "", 0, list(TOKEN.finditer(s))
    i = 0
    while i < len(ts):
        if familiar(ts[i][0]):
            i += 1
            continue
        j = i   # соседние незнакомые слова прячем одной меткой
        while j + 1 < len(ts) and not familiar(ts[j + 1][0]) and re.fullmatch(r"[ .&'’-]{1,3}", s[ts[j].end():ts[j + 1].start()]):
            j += 1
        res += s[last:ts[i].start()] + vault.put("СЛОВАРЬ", s[ts[i].start():ts[j].end()])
        last = ts[j].end()
        i = j + 1
    return res + s[last:]


def flat(name):
    """«[ФИО_1] акт» -> «ФИО_1_акт»: скобки в имени файла мешают."""
    return re.sub(r"_{2,}", "_", re.sub(r"[\[\]]", "", name).replace(" ", "_")).strip("_") or "файл"


def marked(stem):
    """Обратно: метки без скобок получают скобки, чтобы их понял возврат."""
    return re.sub(r"(?<=\])_|_(?=\[)", " ", BARE.sub(lambda m: f"[{m[0].strip('[]')}]", stem))
