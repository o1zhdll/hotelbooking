# Hotel Booking API

Курсовой проект по дисциплине «Паттерны проектирования ПО»: система бронирования отеля (REST API и сайт) с 11 паттернами GoF.

**Авторы:** Oleinik Roman, Suiindik Olzhas

| Папка | Что внутри |
|---|---|
| [`project/`](project) | Код, тесты и документация. Подробное описание — в [`project/README.md`](project/README.md) |
| [`presentation/`](presentation) | [Презентация (PDF)](presentation/Hotel%20Booking%20API.pdf) |
| [`video/`](video) | [Видео на YouTube](https://youtu.be/oHGOZSz49hM) |
| [`report/`](report) | [Отчёт (DOCX)](report/Report.docx) |

## Быстрый запуск

Нужен Python 3.11 или новее.

```bash
git clone https://github.com/o1zhdll/hotelbooking
cd hotelbooking/project
pip install -r requirements.txt
uvicorn app.main:app
```

Сайт откроется на http://127.0.0.1:8000/, админка — на http://127.0.0.1:8000/admin.
