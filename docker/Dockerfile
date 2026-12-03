# Host-side development image: upstream host tests, simulation, repository checks.
# The DM-32UV firmware compiler is not here: it comes from upstream's pinned image
# (ghcr.io/radiofoundry/rfoundry-csky-gcc14, see docs/DEV-ENVIRONMENT.md).
FROM ubuntu:24.04
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential make git python3 python3-venv zlib1g-dev ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory '*'
WORKDIR /work
CMD ["make", "help"]
