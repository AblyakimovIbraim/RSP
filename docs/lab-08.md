# Лабораторная работа №8. Валидация входных данных и обработка ошибок

**Дисциплина:** Разработка серверных приложений.  
**Студент:** Аблякимов Ибраим Серверович, группа И-2-23.  
**Проект:** StayRent, вариант №4.  
**Репозиторий:** [AblyakimovIbraim/RSP](https://github.com/AblyakimovIbraim/RSP).  
**Тег для оформления:** `lab8`. Тег в Git не создавался.

## Цель

Разделить входную и бизнес-валидацию, унифицировать HTTP-ответы об ошибках и связать их с записями журнала по UUID запроса.

## Правила валидации

| Запрос и поля | Правило DTO или HTTP-параметра | Ограничение PostgreSQL |
|---|---|---|
| POST и PUT недвижимости, `property_type_id` | Целое JSON-число от 1 до максимума `bigint` | Обязательный FK на `property_types` |
| `title`, `city`, `address` | Строки после удаления крайних пробелов, от 1 до 200, 120 и 300 символов соответственно. NUL запрещён | `text NOT NULL`, проверка непустого значения. Верхние пределы заданы контрактом API |
| `max_guests`, `guest_count` | Целые JSON-числа от 1 до 2 147 483 647 | `integer NOT NULL`, значение больше нуля |
| `base_nightly_price`, `weekend_markup_percent` | JSON-числа с точностью до двух знаков. Цена 0,01–9 999 999 999,99, наценка 0–999,99 | `numeric(12,2)` и `numeric(5,2)` с проверками диапазона и обязательностью |
| `is_active` | Только JSON `true` или `false` | `boolean NOT NULL` |
| POST бронирования, `property_id`, `check_in`, `check_out` | Положительный целочисленный ID. Даты в формате YYYY-MM-DD. `check_out > check_in` | Обязательные FK и даты, `CHECK (check_in < check_out)` |
| PATCH бронирования, `status` | Строка `confirmed`, `rejected` или `cancelled` | `CHECK` ограничивает статусы. Переход проверяет сервис |
| Тела запросов | Все объявленные поля обязательны, неизвестные поля запрещены | Проверки относятся к HTTP-контракту |
| Параметры `id`, `limit`, `offset` | Положительный целочисленный ID, `limit` от 1 до 100, `offset` от 0 до максимума `bigint` | Параметры выборки и адресации строк |

Текущая дата, вместимость конкретного жилья, занятость и допустимость смены статуса проверяются в сервисном слое.

## Коды ошибок

| Код | HTTP | Ситуация |
|---|---:|---|
| `VALIDATION_ERROR` | 400 | Нарушены ограничения полей или параметры пути и запроса |
| `MALFORMED_JSON` | 400 | Некорректный синтаксис, неизвестные поля или неверные типы JSON |
| `INVALID_INPUT` | 400 | Нарушено бизнес-правило |
| `UNAUTHENTICATED` / `FORBIDDEN` | 401 / 403 | Нет допустимой идентификации или необходимых прав |
| `NOT_FOUND` | 404 | Ресурс или маршрут отсутствует |
| `CONFLICT` | 409 | Операция конфликтует с состоянием данных |
| `INTERNAL_ERROR` | 500 | Внутренний сбой. Клиенту возвращается общее сообщение |

## Ключевые фрагменты

Middleware в [app/controller/errors.py](../app/controller/errors.py) присваивает запросу UUID и добавляет его в каждый ответ:

```python
request.state.request_id = uuid4()
try:
    response = await call_next(request)
except Exception as error:
    response = internal_error(request, error)
response.headers[REQUEST_ID_HEADER] = str(request.state.request_id)
```

Обработчик валидации различает ошибки структуры JSON и ограничения DTO:

```python
code = "MALFORMED_JSON" if malformed else "VALIDATION_ERROR"
message = "malformed JSON request" if malformed else "request validation failed"
return error_response(request, 400, code, message, details)
```

Для 500 трассировка и причина записываются с тем же UUID после удаления известных секретов и учётных данных. [Спецификация](../openapi.yaml) описывает оболочку `ErrorResponse`, объект `Error` и заголовок `X-Request-ID`.

## Результаты тестов

**54 проверки прошли:** 12 новых TestClient без БД, 33 прежних теста и 9 приёмочных HTTP-проверок. TestClient подтвердил соответствие UUID заголовку, телу и журналу, а также удаление тестового секрета из трассировки. Приёмка выполнена через отдельный экземпляр API и `stayrent_test`.

| Проверка | Фактический результат |
|---|---|
| П1. Несколько недопустимых полей | 400 `VALIDATION_ERROR`. В `details` указаны `title`, `max_guests` и `base_nightly_price` |
| П2. Выезд раньше заезда | 400 `VALIDATION_ERROR`, поле `check_out` |
| П3. Неизвестное поле `role` | 400 `MALFORMED_JSON`, поле `role` |
| П4. Нарушен синтаксис JSON | 400 `MALFORMED_JSON`, поле `body` |
| П5. `limit=1000` | 400 `VALIDATION_ERROR`, поле `limit` |
| П6. `id=abc` | 400 `VALIDATION_ERROR`, поле `id` |
| П7. Прошедшие даты | 400 `INVALID_INPUT` |
| П8. Отсутствующий объект | 404 `NOT_FOUND` |
| П9. Остановлена PostgreSQL | 500 `INTERNAL_ERROR` и сообщение `internal server error`. UUID `7fe18b8a-8e37-49ac-88ae-37d7eb6da2e1` совпал в заголовке, теле и журнале. После запуска БД health вернул 200, `db: up` |

**Места для снимков:** вывод pytest с результатом `54 passed`, ответ П1 со всеми полями в `details`, ответ П3 с полем `role`, ответ П9 и строка `P9 log` с тем же UUID. Команды запуска и вывода приведены в [README.md](../README.md).

## Вывод

Строгие DTO отклоняют ошибочный JSON и сохраняют бизнес-проверки в сервисном слое. Централизованный обработчик формирует единый ответ и связывает его с журналом. Проверка с отключением PostgreSQL подтвердила безопасный ответ 500 и восстановление работоспособности после запуска БД.
