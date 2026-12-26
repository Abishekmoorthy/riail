FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home riail && mkdir /data && chown riail /data
USER riail
ENV RIAIL_LOG=/data/riail.db
EXPOSE 8000
CMD ["sh", "-c", "uvicorn riail.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
