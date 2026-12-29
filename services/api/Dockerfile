FROM node:22-bookworm-slim AS gate-node
FROM python:3.12-slim-bookworm
COPY --from=gate-node /usr/local/bin/node /usr/local/bin/node
WORKDIR /workspace/services/api
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk libstdc++6 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv
COPY services/api/pyproject.toml services/api/uv.lock ./
RUN uv sync --locked --no-dev
ENV PATH="/workspace/services/api/.venv/bin:$PATH" \
    PYTHONPATH=/workspace/services/api:/workspace/services/job-worker
COPY services/api ./
COPY services/job-worker ../job-worker
COPY services/scheduler ../scheduler
COPY services/feishu ../feishu
COPY packages /workspace/packages
COPY knowledge /workspace/knowledge
RUN python -c 'from app.acceptance_environment import _sources; assert _sources(); import lark_oapi'
RUN printf '%s\n' '{"version":1,"id":1,"function":"checkLogicAck","args":[false]}' \
    | node --experimental-strip-types gate-engine/server.mjs \
    | python -c 'import json,sys; result=json.load(sys.stdin); assert result["ok"] and result["result"]["result"] == "fail"'
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--no-proxy-headers", "--port", "8000"]
