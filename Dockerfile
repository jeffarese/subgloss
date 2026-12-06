FROM mwader/static-ffmpeg:7.1 AS ffmpeg

FROM python:3.12-slim

# static ffmpeg/ffprobe: Debian's ffmpeg package pulls ~450 MB of display libraries
COPY --from=ffmpeg /ffmpeg /ffprobe /usr/local/bin/
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE DATA_LICENSES.md ./
COPY src ./src
# opencv (a pgsrip dependency) without its GUI libraries
RUN pip install --no-cache-dir . \
 && pip uninstall -y opencv-python \
 && pip install --no-cache-dir opencv-python-headless \
 && pip install --no-cache-dir \
    https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl

ENV SUBGLOSS_CONFIG=/config/subgloss.yml \
    SUBGLOSS_DATA_DIR=/config \
    HOME=/tmp \
    PYTHONUNBUFFERED=1
VOLUME /config
EXPOSE 8686
HEALTHCHECK --interval=1m --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8686/api/status')" || exit 1
ENTRYPOINT ["subgloss"]
CMD ["serve"]
