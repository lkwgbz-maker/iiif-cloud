FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py dcriis_core.py dcriis_view.py dcriis_graph.py dcriis_graph_view.py dcriis_sources.py ./
COPY dcriis_reviews.py dcriis_source_naming.py dcriis_source_npm.py ./
COPY scripts ./scripts
COPY refresh-npm-source.ps1 ./
COPY data ./data
COPY profiles ./profiles

ENV CLOUD_IIIF_SOURCE=/data/cloud
ENV CLOUD_IIIF_HOST=0.0.0.0
ENV CLOUD_IIIF_PORT=8182

EXPOSE 8182
CMD ["python", "server.py"]
