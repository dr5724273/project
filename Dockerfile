FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 cloudrescue && mkdir /data && chown cloudrescue /data
COPY service/ ./service/
USER cloudrescue
ENV DATA_DIR=/data
EXPOSE 8000
CMD ["uvicorn","service.api:app","--host","0.0.0.0","--port","8000"]
