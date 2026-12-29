FROM python:3.13.15-slim AS build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.13.15-slim
COPY --from=build /install /usr/local
WORKDIR /srv
COPY app app
COPY stub_calendar stub_calendar
COPY migrations migrations
COPY alembic.ini openapi.yaml ./
USER 10001
CMD ["sh","-c","alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0"]
