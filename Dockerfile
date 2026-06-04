FROM python:3.11-slim

WORKDIR /app

COPY . /app

EXPOSE 8000

CMD ["python", "-m", "ambitio", "serve", "--host", "0.0.0.0", "--port", "8000"]

