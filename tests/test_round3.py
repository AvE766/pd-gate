"""Случаи распознавания, переписанные на других выдуманных людей и номера."""
import pytest

from pdgate import engine


def left(text, hint=None):
    """Текст, в котором найденное заменено чертой."""
    full, _, spans = engine.detect([(text, hint)])
    for s in sorted(spans, key=lambda s: -s.start):
        full = full[:s.start] + "_" + full[s.stop:]
    return full


@pytest.mark.parametrize("text, hidden", [
    ("Прошу ответить: КБР, г. Нальчик, ул. Мечникова, д. 5, кв. 12.", ["КБР", "Нальчик", "Мечникова"]),
    ("Адрес: Чеченская Республика, г. Грозный, ул. Шейха Али Митаева, д. 3.", ["Чеченская", "Грозный", "Митаева"]),
    ("В банк на ул. Южной, 41, г. Краснодар, от клиента", ["Южной", "Краснодар"]),
    ("Участок тот же, Хасавюрт ул Абубакарова 19", ["Хасавюрт", "Абубакарова"]),
    ("лицевой счет 5500 1177 3020", ["5500 1177"]),
    ("коммуналка, л/с 550013958", ["550013958"]),
    ("паспорт Узбекистана а бэ три миллиона двести сорок одна тысяча сто семь", ["миллиона", "бэ"]),
    ("Кандидат: шестое марта двухтысячного", ["шестое", "двухтысячного"]),
    ("сорок девятого года восьмого июня", ["сорок", "июня"]),
    ("это фаридун из агентства", ["фаридун"]),
    ("дооформить, фамилия бжахов", ["бжахов"]),
    ("Dear Aigul, thank you", ["Aigul"]),
    ("сертификат на латинице: Nana Megrelidze", ["Nana", "Megrelidze"]),
    ("гость Pieter van der Linden приедет", ["Pieter", "Linden"]),
])
def test_hidden(text, hidden):
    out = left(text)
    assert not [w for w in hidden if w in out], out


@pytest.mark.parametrize("cell, head", [("МР3184417", "паспорт"), ("C8823115", "документ"), ("SYS2088417063", "КАСКО"), ("550013958", "Лицевой счёт"), ("Таалай", "Guide"), ("С.", "Клиент")])
def test_column(cell, head):
    assert left(cell, head) == "_"


def test_chat_author():
    chat = "\n".join(f"12.03.2026, 10:0{i} - {w}: хорошо" for i, w in enumerate(["Милана Клин", "Гена 56кв", "Тёма", "Zalina_05", "Яна (мама Савы)", "Ҳусниддин"]))
    out = left(chat)
    assert not [w for w in ("Милана", "Клин", "56кв", "Тёма", "Zalina", "Савы", "усниддин") if w in out], out


def test_role_stays_in_chat_author():
    assert "цех" in left("12.03.2026, 10:01 - Кирилл цех: принял\n12.03.2026, 10:02 - Кирилл цех: готово\n12.03.2026, 10:03 - Кирилл цех: да")


def test_birthday_without_header():
    _, _, spans = engine.detect([("Асанов Эрлан", None), ("03.05.2014", None), ("2500", None)])
    assert [s.type for s in spans] == ["ФИО", "ДАТА_РОЖД"]


@pytest.mark.parametrize("text", ["Итого 9 104 556 781 рублей", "Тема: отчёт за март", "Логин выдадут позже", "Республика и область участвуют в программе", "Заказ 2026-00871543 отправлен", "Гарантия 12 месяцев, этаж любой"])
def test_ordinary_text(text):
    assert left(text) == text


def test_speaker_label_is_not_a_person():
    t = "**SPEAKER_00:** так давайте по надоям\n**SPEAKER_01:** номер у меня есть\n**SPEAKER_00:** хорошо\n**SPEAKER_01:** да"
    assert left(t) == t


def test_lender_is_a_role():
    t = "Займодавец передаёт деньги. Счёт Займодавца указан ниже."
    assert left(t) == t
