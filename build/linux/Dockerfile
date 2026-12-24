# Old glibc baseline: binaries built here also run on newer distributions.
FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1 LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-dev python3-pip python3-tk binutils perl libimage-exiftool-perl git rsync \
    xvfb xauth xdg-utils fonts-dejavu-core fonts-noto-cjk imagemagick x11-apps xdotool openbox \
    libgl1 libegl1 libopengl0 libglib2.0-0 libdbus-1-3 libfontconfig1 libxkbcommon0 libxkbcommon-x11-0 \
    libwayland-cursor0 libwayland-egl1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 \
    libxcb-shape0 libxcb-sync1 libxcb-xfixes0 libxcb-xinerama0 libxcb-xkb1 libnss3 libasound2 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.lock /tmp/requirements.lock
RUN python3 -m pip install --upgrade pip && python3 -m pip install -r /tmp/requirements.lock "pyinstaller==6.11.1"
WORKDIR /work
