FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY insaf insaf
COPY static static
COPY data/samples data/samples
RUN useradd -m app && mkdir -p /data && chown app /data
USER app
ENV INSAF_DATA_DIR=/data
VOLUME /data
EXPOSE 8100
CMD ["uvicorn", "insaf.server:app", "--host", "0.0.0.0", "--port", "8100"]
