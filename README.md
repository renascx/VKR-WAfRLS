# Веб-приложение для организации удалённого обучения

Веб-приложение для организации дистанционного обучения: курсы, материалы, задания, тесты с автопроверкой, оценки, статистика, уведомления.

Стек: React · Nginx · Python / FastAPI / PostgreSQL · Docker Compose.

## Запуск

```bash
cp .env.example .env        # Задать пароли и параметры в .env
docker compose up -d --build
```

Приложение откроется на http://localhost. Документация API: http://localhost/api/docs.

При первом запуске создаётся администратор с `ADMIN_EMAIL` / `ADMIN_PASSWORD` из `.env`. Миграции Alembic применяются автоматически при старте контейнера `backend`.

## Роли

- **Студент** регистрируется сам или создаётся администратором. Видит свои курсы, сдаёт задания, проходит тесты, смотрит оценки и уведомления.
- **Преподаватель** создаётся администратором. Ведёт курсы, составляет задания и тесты, проверяет работы, видит статистику.
- **Администратор** управляет пользователями, группами и ролями, задаёт новый пароль (восстановление доступа), смотрит сводную статистику.

## Запуск без Docker

```bash
# бэкенд (нужен запущенный PostgreSQL, строка подключения в DATABASE_URL)
cd backend
pip install -r requirements.txt
export DATABASE_URL=postgresql+psycopg://app:app@localhost:5432/learning
export ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD=adminpass1
alembic upgrade head
uvicorn app.main:app --reload

# фронтенд (проксирует /api на localhost:8000)
cd frontend
npm install
npm run dev        # http://localhost:5173
```

## Тесты API

```bash
cd backend
pytest -v
```

Тесты используют SQLite в памяти и проходят по основным сценариям: аутентификация и роли, изоляция данных между пользователями, запись на курс, сдача и оценка задания (с уведомлением), автопроверка тестов, статистика.

## Резервное копирование

```bash
docker compose exec db pg_dump -U $DB_USER $DB_NAME > backup.sql
docker run --rm -v remote-learning_uploads:/data -v "$PWD":/backup alpine tar czf /backup/uploads.tgz -C /data .
```

## Структура

```
backend/app/        main.py, models.py, schemas.py, services.py, api/, core/, db/
backend/alembic/    миграции
backend/tests/      pytest
frontend/src/       App.jsx, api.js, auth.jsx, pages/
docker-compose.yml  nginx + backend + db
```

## Ограничения

- Видеосвязь не встроена: преподаватель добавляет в урок материал типа «ссылка» на внешнюю конференцию.

## Подтверждение работоспособности системы

В каталоге screenshots содержатся изображения подтверждающие работоспособность системы и успешность выполнения процессов обучения.
