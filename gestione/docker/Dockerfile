FROM debian:bookworm-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MTG_DATA_DIR=/data
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv python3-tk ca-certificates fonts-dejavu-core && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv /opt/venv
WORKDIR /app
COPY requirements.txt requirements-web.txt ./
RUN /opt/venv/bin/pip install --no-cache-dir --only-binary=:all: -r requirements.txt -r requirements-web.txt
COPY . .
RUN test -s web_dist/index.html
RUN groupadd -g 10001 mtgstudio && useradd -u 10001 -g 10001 -d /data -M -s /usr/sbin/nologin mtgstudio && install -d -o mtgstudio -g mtgstudio -m 0700 /data
USER 10001:10001
EXPOSE 8000
ENTRYPOINT ["/opt/venv/bin/python","web_server.py","--listen-host","0.0.0.0","--data-dir","/data"]
CMD ["--profile","server-lite"]
