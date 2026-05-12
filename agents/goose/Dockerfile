# Goose CLI baked into a small image so it can run as a pod alongside Holmes.
# Build (OrbStack picks it up via local Docker daemon):
#   docker build -t goose:local mcp-trustcheck/agents/goose/
#
# Then deploy via mcp-trustcheck/agents/goose/manifest.yaml.
FROM debian:stable-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      curl ca-certificates bash bzip2 xz-utils \
      libgomp1 libxcb1 libdbus-1-3 \
 && rm -rf /var/lib/apt/lists/*

ENV CONFIGURE=false \
    GOOSE_BIN_DIR=/usr/local/bin

# Install goose to /usr/local/bin/goose (CONFIGURE=false skips the interactive
# `goose configure` step the install script runs by default).
RUN curl -fsSL https://github.com/block/goose/releases/download/stable/download_cli.sh \
    | bash

# Config file is mounted at runtime via Secret (see mcp-trustcheck/agents/goose/manifest.yaml).
RUN mkdir -p /root/.config/goose

CMD ["sleep", "infinity"]
