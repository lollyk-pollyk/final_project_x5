# Бронирование переговорных комнат

FastAPI, SQLAlchemy 2, asyncpg и PostgreSQL 17. Сотрудник выбирает комнату и свободный интервал, создаёт бронь и подтверждает её в течение 15 минут. Администратор создаёт комнаты и добавляет оборудование.

## Запуск

Нужны Docker и Docker Compose. В ветке `implementation` или на теге `final` создайте файл `.env` по образцу `.env.example`. Задайте уникальный непустой POSTGRES_PASSWORD до первого запуска. Сгенерировать файл в новом клоне можно одной командой.

```sh
python -c "import secrets; open('.env','x').write('POSTGRES_PASSWORD='+secrets.token_hex(32)+'\n')"
docker compose up -d --build --wait
```

API применяет `alembic upgrade head` при старте. Данные хранятся в томе data. Для остановки выполните `docker compose down`.

- [Swagger UI](http://localhost:8000/docs)
- [Проверка API](http://localhost:8000/api/v1/health)
- [Контракт](openapi.yaml) и [решения](DECISIONS.md)

По умолчанию CALENDAR_BASE_URL равен `http://calendar:9000`. Заглушка считает будни рабочими. Для внешнего календаря вне тестов укажите `https://isdayoff.ru`. CALENDAR_CACHE_SECONDS задаёт срок хранения успешного ответа в секундах, по умолчанию 86400.

## Работа с API

Все пути ниже указаны относительно `http://localhost:8000/api/v1`. Учебные учётные записи alice, bob и admin создаёт первая миграция. Данные для входа приведены в [задании](ЗАДАНИЕ.md). Используйте стенд только локально.

1. Вызовите POST /auth/token с полями username и password. В Swagger UI вставьте полученный access_token в Authorize. Токен действует сутки.
2. От имени admin создайте комнату через POST /resources с телом `{"name":"Нева","capacity":8}`. Используйте полученный id вместо 1 в примерах.
3. Добавьте оборудование через POST /resources/1/equipment с телом `{"name":"Проектор"}`. Повтор или установка в отключённой комнате вернёт 409. Список доступен через GET /resources/1/equipment.
4. От имени сотрудника найдите комнату через GET /resources?equipment=проектор и запросите GET /resources/1/availability?date=2030-04-01.
5. Отправьте POST /bookings с заголовком Idempotency-Key в формате UUID и телом `{"resource_id":1,"starts_at":"2030-04-01T10:00:00+03:00","ends_at":"2030-04-01T11:00:00+03:00"}`. Выберите будущий рабочий день. При повторе запроса сохраните ключ.
6. Подтвердите бронь через POST /bookings/{booking_id}/confirm или отмените через POST /bookings/{booking_id}/cancel.

## Тесты

Проверки календаря можно запустить без Docker и базы данных после установки зависимостей из requirements-test.txt командой `python -m pytest tests/test_calendar.py -q`. Ответы календаря имитируются локально.

Используйте отдельный локальный стенд с заглушкой и без активных броней тестовых пользователей. Запускайте тесты последовательно из корня проекта в окружении Python 3.13 или 3.14.

```sh
python -m pip install -r requirements-test.txt
python -m pytest tests/acceptance -v
python -m pytest tests -v
```

Если 9000 занят, добавьте CALENDAR_PORT=19000 в .env перед запуском Compose и задайте переменную окружения CALENDAR_STUB_URL=http://127.0.0.1:19000 в терминале с pytest. Внутренний адрес заглушки остаётся прежним.

Исходные проверки сохранены. Файл tests/acceptance/conftest.py обеспечивает относительные импорты и выбирает отдельную дату для проверок отказа календаря, чтобы ответ не оказался в кэше. Фикстура tests/isolation.py отменяет через API брони Alice, созданные в текущем тесте. Иначе последующие тесты упираются в общий лимит.
