"""Вариант А: строгие таблицы, переписки, уменьшительные, список фамилий. Все люди выдуманы."""
import datetime as dt
import re

import openpyxl
import pytest

from pdgate import chat, engine, gate, nick
from pdgate.vault import Vault


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path))
    gate.main(["new", "klinika-1"])
    return tmp_path / "clients" / "klinika-1"


def hide(text):
    v = Vault()
    engine.mask_segments([(text, "")], v)
    out = engine.mask_segments([(text, "")], v)[0][0]
    return out, v


def book(p):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Выгрузка за март"])
    ws.append(["Дата", "Клиент", "Сумма", "Заметка", "Скидка"])
    ws.append([dt.datetime(2026, 3, 1), "Рябинин Олег", 18400, "любит кофе", 0.15])
    ws.append([dt.datetime(2026, 3, 2), "Рябинин Олег", 7200, "сосед главврача", 5])
    ws.append([dt.datetime(2026, 3, 2), "постоянный гость", 7200, "любит кофе", 5])
    wb.save(p)


def cells(p):
    return [[c.value for c in r] for r in openpyxl.load_workbook(p).active.iter_rows()]


def test_strict_table_closed_by_default(box, capsys):
    book(box / "1_in" / "март.xlsx")
    assert gate.main(["mask", "klinika-1"]) == 0
    assert "открыто 0, закрыто целиком 5" in capsys.readouterr().out
    assert gate.main(["approve", "klinika-1"]) == 0
    rows = cells(next((box / "2_clean").iterdir()))
    assert rows[1] == ["Дата", "Клиент", "Сумма", "Заметка", "Скидка"]
    for r in rows[2:]:
        assert all(re.fullmatch(r"\[[А-Я_]+\d+(?:-\d+)?(?:\.\w+)?\]", str(c)) for c in r), r
    assert rows[2][1] == rows[3][1] and rows[2][1].startswith("[ФИО_"), "один клиент, одна метка"
    assert rows[2][3] == rows[4][3], "одинаковые ячейки получают одну метку"
    assert "любит" not in (box / "Проверка.html").read_text("utf-8").split("class='file fold'", 1)[1]


def test_strict_table_open_columns_and_restore(box, tmp_path):
    book(box / "1_in" / "март.xlsx")
    gate.main(["mask", "klinika-1"])
    p = box / "Колонки.txt"
    p.write_text(p.read_text("utf-8").replace("- Дата", "+ Дата").replace("- Сумма", "+ Сумма"), "utf-8")
    assert gate.main(["approve", "klinika-1"]) == 1, "отметки поменялись, нужна новая проверка"
    gate.main(["mask", "klinika-1"])
    assert "+ Сумма" in p.read_text("utf-8") and "- Заметка" in p.read_text("utf-8")
    gate.main(["approve", "klinika-1"])
    clean = next((box / "2_clean").iterdir())
    rows = cells(clean)
    assert rows[2][2] == 18400 and rows[2][0] == dt.datetime(2026, 3, 1)
    assert str(rows[2][3]).startswith("[ЯЧЕЙКА_") and str(rows[2][4]).startswith("[ЯЧЕЙКА_")
    assert gate.main(["restore", "klinika-1", str(clean)]) == 0
    back = cells(next((box / "3_out").iterdir()))
    assert back == cells(box / "1_in" / "март.xlsx"), "числа и даты вернулись числами и датами"


def test_columns_inherited_by_next_export(box):
    (box / "1_in" / "март.csv").write_text("Дата;Клиент;Сумма\n01.03.2026;Чуб Геннадий;100\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    p = box / "Колонки.txt"
    p.write_text(p.read_text("utf-8").replace("- Сумма", "+ Сумма"), "utf-8")
    (box / "1_in" / "апрель.csv").write_text("Дата;Клиент;Сумма\n01.04.2026;Чуб Геннадий;200\n", "utf-8")
    (box / "1_in" / "другое.csv").write_text("Дата;Сумма\n01.04.2026;300\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    gate.main(["approve", "klinika-1"])
    t = "\n".join(f.read_text("utf-8") for f in (box / "2_clean").iterdir())
    assert "100" in t and "200" in t and "300" not in t and "Чуб" not in t


def test_table_without_header_keeps_first_row_hidden(box):
    (box / "1_in" / "список.csv").write_text("Чуб Геннадий;Kia;400\nБорода Инна;Lada;500\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    gate.main(["approve", "klinika-1"])
    t = next((box / "2_clean").iterdir()).read_text("utf-8")
    assert "Чуб" not in t and "Kia" not in t and "- Колонка A" in (box / "Колонки.txt").read_text("utf-8")


WA = """12.03.2026, 09:02 - Лиля Админ создала группу «Салон»
12.03.2026, 09:04 - Лиля Админ: кто сегодня первая
12.03.2026, 09:05 - Снежок: я. спроси у риты
12.03.2026, 09:06 - Рита: Лиль, запиши Жанкину клиентку
12.03.2026, 09:07 - Лиля Админ: ок. Ритуля, роза на ногтях 300, вера в себя бесплатно
12.03.2026, 09:08 - Рита: Снежок опять опаздывает, Маргарита Соболь недовольна
"""


@pytest.mark.parametrize("text", [
    WA,
    re.sub(r"(?m)^(\S+, \d\d:\d\d) -", r"[\1:11]", WA),
    re.sub(r"(?m)^(\S+), (\d\d:\d\d) - ([^:\n]+): (.*)$", r"\3, [\1 \2]\n\4\n", WA),
])
def test_chat_authors(text):
    out, _ = hide(text)
    for w in ("Лил", "Лиль", "Снежок", "Рита", "риты", "Ритуля", "Жанкину", "Соболь", "Маргарита"):
        assert w not in out, (w, out)
    for w in ("роза на ногтях 300", "вера в себя", "опять опаздывает", "Админ"):
        assert w in out, (w, out)


def test_nicknames_share_number():
    out, v = hide("Маргарита Соболь пришла. Звонила Рита. Ритуля, привет! Встретили Риту у входа.")
    assert len(set(re.findall(r"ФИО_(\d+)", out))) == 1, out
    assert v.restore(out)[0] == "Маргарита Соболь пришла. Звонила Рита. Ритуля, привет! Встретили Риту у входа."


def test_different_people_stay_apart():
    out, _ = hide("Пришли Александр Чуб и Александра Верба. Потом Саша уехал. Рита и Римма остались.")
    a = re.findall(r"ФИО_(\d+)", out)
    assert len(set(a)) == 5, out   # Саша подходит обоим, поэтому получает свой номер


def test_full_name_first_even_if_later_in_text(box):
    (box / "1_in" / "а.txt").write_text("Рита звонила. Передай Соболь.\n", "utf-8")
    (box / "1_in" / "б.txt").write_text("Маргарита Соболь, мастер.\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    gate.main(["approve", "klinika-1"])
    t = "".join(f.read_text("utf-8") for f in (box / "2_clean").iterdir())
    assert len(set(re.findall(r"ФИО_(\d+)", t))) == 1, t


def test_surname_list():
    out, _ = hide("Глория записывает, потом Борода переносит. Спросили Синицу. В тетради Новый год и Договор.")
    assert "Борода" not in out and "Синицу" not in out
    assert "Новый год" in out and "Договор" in out


def test_transcript_speakers():
    t = "\n".join(["Борода: Добрый день.", "Клиент: Здравствуйте, итого сколько?", "Борода: Итого: 500 рублей.", "Клиент: Хорошо.", "[00:12:31] Марлен: Я на связи.", "Борода: Адрес: уточним."])
    out, _ = hide(t)
    assert "Борода" not in out and "Марлен" not in out
    assert out.count("Клиент:") == 2 and "Итого:" in out and "Адрес:" in out


def test_encoded_mail_is_opened(box):
    from email.message import EmailMessage
    m = EmailMessage()
    m["From"], m["Subject"] = "Инна Борода <inna@mail.ru>", "Запись"
    m.set_content("Запишите Чуба Геннадия, 8 903 555-01-99", cte="base64")
    (box / "1_in" / "письмо.eml").write_bytes(bytes(m))
    gate.main(["mask", "klinika-1"])
    gate.main(["approve", "klinika-1"])
    t = next((box / "2_clean").iterdir()).read_text("utf-8")
    assert "Запишите" in t and "Чуб" not in t and "555" not in t and "inna" not in t


def test_nick_table():
    assert nick.canon("Ритуля") == {"маргарита"} == nick.canon("рита")
    assert nick.canon("саша") == {"александр", "александра"}
    assert not nick.is_nick("тема") and not nick.is_nick("машина")
    assert chat.authors("просто текст: без переписки")[1] is False


def test_dash_word_does_not_crash():
    out, _ = hide("Он то-то сказал, а -нибудь и --ов нет. Звонил Пётр Чуб.")
    assert "Чуб" not in out


@pytest.mark.parametrize("a,b", [("8 926 510", "44 87"), ("тел ее 8 926 510", "44 87"), ("+7 965", "089 31 64")])
def test_phone_split_between_messages(a, b):
    out, _ = hide(f"12.03.2026, 09:04 - Рита: привет\n12.03.2026, 09:05 - Рита: {a}\n12.03.2026, 09:06 - Рита: {b}\n12.03.2026, 09:07 - Рита: заказ 44 87 готов\n")
    assert a[-6:] not in out and f": {b}" not in out, out
    assert "заказ 44 87 готов" in out


@pytest.mark.parametrize("text,gone", [
    ("почта надя точка чуб собака яндекс точка ру", "надя точка"),
    ("живу карла маркса пятьдесят три квартира восемнадцать", "пятьдесят три"),
    ("дата рождения двадцать третье мая шестьдесят первого", "третье мая"),
    ("полис ХХХ 0345128877", "0345128877"),
    ("Место: Большая Садовая 122", "Садовая"),
    ("Амир Халиуллин 3.11.2013", "3.11.2013"),
    ("Ответственные: Пахомова, Нурмагамбетова", "Нурмагамбетова"),
    ("пришла GANIEVA DILYARA", "GANIEVA"),
])
def test_spoken_and_rare(text, gone):
    assert gone not in hide(text)[0]


@pytest.mark.parametrize("text", ["роза 300 рублей, вера в себя", "Встреча 12.03.2026 в 10:00, договор от 14.05.2009", "Букет «Вера» и пицца маргарита",
                                  "Выручка 340 тысяч рублей, заявок двести двенадцать", "Заказ 2026-0416, склад 4, машина готова", "Поздравляем с 8 Марта"])
def test_ordinary_text_untouched(text):
    assert hide(text)[0] == text


def test_page_offers_only_safe_columns(box):
    rows = ["Дата;Клиент;Сумма;Статус;Комментарий;Индекс;Ответственный"]
    rows += [f"0{i % 9 + 1}.03.2026;Чуб Геннадий;{i * 100 + 5};{'оплачен' if i % 2 else 'отмена'};звонить после {i};41005{i % 9};Снежок" for i in range(30)]
    (box / "1_in" / "март.csv").write_text("\n".join(rows) + "\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    page = (box / "Проверка.html").read_text("utf-8")
    safe = dict(re.findall(r'data-c="([^"]+)" data-safe=(\d)', page))
    assert safe == {"Дата": "1", "Клиент": "0", "Сумма": "1", "Статус": "1", "Комментарий": "0", "Индекс": "0", "Ответственный": "0"}
    assert "checked>" not in page, "сама программа ничего не открывает"


def test_page_shows_what_is_left_in_open_columns(box):
    (box / "1_in" / "март.csv").write_text("Клиент;Заметка\nЧуб Геннадий;ждёт зюзюка\nЧуб Геннадий;ждёт зюзюка\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    p = box / "Колонки.txt"
    p.write_text(p.read_text("utf-8").replace("- ", "+ "), "utf-8")
    gate.main(["mask", "klinika-1"])
    page = (box / "Проверка.html").read_text("utf-8")
    assert "Клиент (спрятано всё)" in page and "<a>зюзюка</a><i>×2</i>" in page


def test_old_dictionary_keeps_entries(box):
    (box / "Словарь.txt").write_text(gate.OLD_DICT + "зюзюк;ФИО\n", "utf-8")
    (box / "1_in" / "а.txt").write_text("пришёл зюзюк\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    t = (box / "Словарь.txt").read_text("utf-8")
    assert "зюзюк;ФИО" in t and "СПРЯТАТЬ" in t
    gate.main(["approve", "klinika-1"])
    assert "зюзюк" not in next((box / "2_clean").iterdir()).read_text("utf-8")


def test_page_puts_strange_leftovers_first(box):
    rows = [f"rec_{i:03};petr{i}@mail.ru" for i in range(40)] + ["rec_040;abc (зюзюк"]
    (box / "1_in" / "база.csv").write_text("ид;почта\n" + "\n".join(rows) + "\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    p = box / "Колонки.txt"
    p.write_text(p.read_text("utf-8").replace("- ", "+ "), "utf-8")
    gate.main(["mask", "klinika-1"])
    page = (box / "Проверка.html").read_text("utf-8").split("id=d>")[1]
    assert page.index("в первую очередь") < page.index("зюзюк") < page.index("похожих"), "сначала странное, потом ряды номеров"


@pytest.mark.parametrize("m", ["roman.zuev0445 @mail.ru", "roman.zuev0445@ mail.ru", "roman.zuev0445 @ mail.ru", "роман.зуев0445 @mail.ru", "роман.зуев0445@mail.ru"])
def test_mail_with_stray_space(m):
    out, _ = hide(f"почта: {m}, звонить днём")
    assert "roman" not in out and "роман" not in out and "0445" not in out and "mail.ru" not in out and "звонить днём" in out
    assert "тг" in hide("пиши в тг @zuev_r")[0]


def test_crm_working_columns_stay_and_row_is_one_person(box):
    rows = ["Фамилия;Имя;Отчество;Телефон;Сегмент клиента;Продукт;Менеджер;Комментарий менеджера"]
    rows += [f"Чуб;Инна;Олеговна;+7 916 555-10-{i};Премиум;Страховой полис;Глеб Синица;был Гончар" if i % 2 else f"Чуб;Римма;Львовна;+7 916 555-11-{i};Розничный;Консультация;Олег Чиж;" for i in range(10, 60)]
    (box / "1_in" / "crm.csv").write_text("\n".join(rows) + "\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    p = box / "Колонки.txt"
    p.write_text(p.read_text("utf-8").replace("- ", "+ "), "utf-8")
    gate.main(["mask", "klinika-1"])
    gate.main(["approve", "klinika-1"])
    f = next((box / "2_clean").iterdir())
    lines = [ln.split(";") for ln in f.read_text("utf-8").splitlines()[1:]]
    num = lambda s: re.search(r"ФИО_(\d+)", s)[1]
    for a in lines:
        assert num(a[0]) == num(a[1]) == num(a[2]), a
        assert a[3].startswith("[ТЕЛ") and a[6].startswith("[ФИО")
        assert a[4] in ("Премиум", "Розничный") and a[5] in ("Страховой полис", "Консультация"), a
        assert "Гончар" not in a[7]
    assert num(lines[0][0]) != num(lines[1][0]), "однофамильцы: разные люди"
    gate.main(["restore", "klinika-1", str(f)])
    assert next((box / "3_out").iterdir()).read_text("utf-8") == (box / "1_in" / "crm.csv").read_text("utf-8")


@pytest.mark.parametrize("text,gone", [
    ("Живёт: ул. Академика Арцимовича, 17, кв. 12", "Арцимовича"),
    ("следующий Владимир Александрович Гусь, наб. реки Мойки 40", "Владимир"),
    ("Слава забрал кота", "Слава"),
    ("вчера Гулькина клиентка звонила", "Гулькина"),
    ("Подписали: Пахомова, Нурмагамбетова, Зарецкий", "Зарецкий"),
])
def test_second_round_hides(text, gone):
    assert gone not in hide(text)[0]


@pytest.mark.parametrize("text", ["Тема растёт с каждым днём", "ООО «Роза Ветров» прислало счёт", "теплоход, класс «Лев Толстой»", "Роза 300 рублей, пион 450", "чек 0004581229 пробит"])
def test_second_round_keeps(text):
    assert hide(text)[0] == text


def test_column_of_people_catches_odd_names(box):
    names = ["Чуб Инна", "Верба Олег", "Зуева Дарья", "Гринь Степан", "Самарская Искра", "Орлова Нонна"]
    (box / "1_in" / "a.csv").write_text("Кто звонил;Товар\n" + "".join(f"{n};Ваза Нежность\n" for n in names), "utf-8")
    gate.main(["mask", "klinika-1"])
    p = box / "Колонки.txt"
    p.write_text(p.read_text("utf-8").replace("- ", "+ "), "utf-8")
    gate.main(["mask", "klinika-1"])
    gate.main(["approve", "klinika-1"])
    t = next((box / "2_clean").iterdir()).read_text("utf-8")
    assert "Самарская" not in t and "Искра" not in t and t.count("Ваза Нежность") == 6


def test_third_round_chat():
    out, _ = hide("14.09.2026, 07:30 - лёха борода: я на объекте\n14.09.2026, 07:31 - Farid M: ок\n14.09.2026, 07:32 - Нвер: Борода взял мой перфоратор\n"
                  "14.09.2026, 07:33 - Нвер: Кеш, живёт рядом, Осенний бульвар 11-2-45\n")
    for w in ("борода", "Борода", "Farid", " M:", "Кеш", "11-2-45"):
        assert w not in out, (w, out)
    assert "взял мой перфоратор" in out


@pytest.mark.parametrize("text,gone", [("шлагбаум откроет охранник толик", "толик"), ("хозяйка Евдокия Павловна Зайчик", "Зайчик")])
def test_third_round_names(text, gone):
    assert gone not in hide(text)[0]


def test_speaker_label_is_not_address():
    assert "Спикер 2" in hide("Спикер 1: адрес уточните\nСпикер 2: сейчас")[0]
