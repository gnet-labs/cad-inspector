FROM python:3.12-slim

LABEL org.opencontainers.image.source="https://github.com/gnet-labs/cad-inspector"
LABEL org.opencontainers.image.description="Find open entities (gaps, dangling ends, unclosed polylines, self-intersections) in DXF/DWG files"
LABEL org.opencontainers.image.licenses="MIT"

# ---- System deps: Qt6 runtime for ODA File Converter, xvfb for headless GUI ----
# ODA File Converter is a Qt GUI app; it must run under a virtual X server.
# Note: ODA itself is NOT installed at build time — it is fetched on first run
# by entrypoint.sh so we never redistribute the proprietary binary in this image.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl ca-certificates \
        xvfb xauth \
        libqt6gui6 libqt6widgets6 libqt6core6 libqt6printsupport6 \
        libqt6dbus6 libqt6network6 libqt6opengl6 libqt6openglwidgets6 \
        libegl1 libgl1 libglx-mesa0 libxkbcommon0 libfontconfig1 \
        libdbus-1-3 libxcb-cursor0 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# ---- Python deps ----
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# ODA File Converter is downloaded on first DWG upload (see app/converter.py),
# never bundled into this image.
ENV CAD_DATA_DIR=/data \
    MPLBACKEND=Agg \
    PYTHONUNBUFFERED=1 \
    ODA_DEB=ODAFileConverter_QT6_lnxX64_8.3dll_27.1.deb
EXPOSE 8000
VOLUME ["/data"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
