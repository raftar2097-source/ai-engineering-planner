FROM python:3.12-slim

WORKDIR /app

# System deps for psycopg2-binary wheels / building on some platforms are not
# needed (binary wheel), but libpq runtime is — slim base already has it via
# the wheel's bundled libpq, so no apt-get needed here.

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY cli.py .
COPY tests/ ./tests/
COPY evals/ ./evals/
COPY scripts/ ./scripts/

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
