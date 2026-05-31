FROM python:3.12-slim

# ---- System deps: Qt6 runtime for ODA File Converter, xvfb for headless GUI ----
# ODA File Converter is a Qt GUI app; it must run under a virtual X server.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl ca-certificates \
        xvfb xauth \
        libqt6gui6 libqt6widgets6 libqt6core6 libqt6printsupport6 \
        libqt6dbus6 libqt6network6 libqt6opengl6 libqt6openglwidgets6 \
        libegl1 libgl1 libglx-mesa0 libxkbcommon0 libfontconfig1 \
        libdbus-1-3 libxcb-cursor0 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# ---- ODA File Converter (proprietary, EULA accepted by operator) ----
# v27.1 QT6 Linux x64 .deb. URL verified resolving 2026-05-30.
ARG ODA_DEB=ODAFileConverter_QT6_lnxX64_8.3dll_27.1.deb
RUN curl -fSL "https://www.opendesign.com/guestfiles/get?filename=${ODA_DEB}" -o /tmp/oda.deb \
    && (dpkg -i /tmp/oda.deb || apt-get update && apt-get install -y -f --no-install-recommends) \
    && rm -f /tmp/oda.deb \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf "$(find /usr/bin /opt -iname 'ODAFileConverter' -type f 2>/dev/null | head -1)" /usr/local/bin/ODAFileConverter

# ---- Python deps ----
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

ENV CAD_DATA_DIR=/data \
    MPLBACKEND=Agg \
    PYTHONUNBUFFERED=1
EXPOSE 8000
VOLUME ["/data"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
