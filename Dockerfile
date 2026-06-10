FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py .

ENV CLOUD_IIIF_SOURCE=/data/cloud
ENV CLOUD_IIIF_HOST=0.0.0.0
ENV CLOUD_IIIF_PORT=8182

EXPOSE 8182
CMD ["python", "server.py"]
