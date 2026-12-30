# Minimal agent sandbox image: unprivileged user, no sudo, no package manager cache.
# Pin the digest for your architecture before production use:
#   docker buildx imagetools inspect python:3.12-slim
FROM python:3.12-slim

RUN groupadd --gid 10001 agent \
 && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin agent \
 && mkdir -p /workspace && chown 10001:10001 /workspace

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    HTTP_PROXY=http://egress-proxy:3128 \
    HTTPS_PROXY=http://egress-proxy:3128 \
    NO_PROXY=localhost,127.0.0.1

WORKDIR /workspace
USER 10001:10001

# Replace with your tool-execution server / agent runner.
CMD ["python", "-c", "print('sandbox ready')"]
