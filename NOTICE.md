# Чужие данные и модели

| Что | Откуда | Лицензия |
|---|---|---|
| Списки имён и фамилий (`pdgate/data/names.txt.gz`, `surnames.txt.gz`) | [datacoon/russiannames](https://github.com/datacoon/russiannames) | BSD-3, текст в `pdgate/data/LICENSE-russiannames.txt` |
| Имена латиницей (`pdgate/data/latin_names.txt.gz`) | [popular-names-by-country-dataset](https://github.com/sigpwned/popular-names-by-country-dataset) и [Wikidata](https://www.wikidata.org) | CC0, подробности в `pdgate/data/LICENSE-latin_names.txt` |
| Частые английские слова (`pdgate/data/en_common.txt.gz`) | [wordfreq](https://github.com/rspeer/wordfreq), Robyn Speer | CC BY-SA 4.0, подробности в `pdgate/data/LICENSE-wordfreq.txt` |
| Модель для PDF, скачивается отдельно | [openai/privacy-filter](https://huggingface.co/openai/privacy-filter) | Apache 2.0 |
| Модели распознавания, скачиваются отдельно | [PP-OCRv5](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_rec) в сборке [RapidOCR](https://github.com/RapidAI/RapidOCR) | Apache 2.0 |

Библиотеки из `requirements.txt` ставятся через pip, у каждой своя лицензия.

Документы в `bench/` и `tests/` написаны специально для проверки. Настоящих документов и клиентских данных в репозитории нет, совпадения имён, номеров и адресов случайны.
