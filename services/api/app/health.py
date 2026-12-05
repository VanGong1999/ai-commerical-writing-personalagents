"""Read-only capability diagnostics. Never sends prompts or calls a provider."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlmodel import SQLModel, Session, select

from .crypto import decrypt_secret
from .gate_bridge import GateEngineError, call_gate
from .llm_service import _has_real_key, _selected_model
from .models import AgentRun, ProviderConfig
from .settings import Settings

# Tables needed to persist drafts, their history, and durable agent execution.
_REQUIRED_TABLES = ('project', 'artifact', 'artifactversion', 'job', 'agentrun',
                    'runstep', 'memoryfile', 'providerconfig')


def _check(status: str, message: str, **extra: Any) -> dict[str, Any]:
    return {'status': status, 'message': message, **extra}


def _model_configuration(session: Session, settings: Settings) -> bool:
    rows = session.exec(select(ProviderConfig)).all()
    seen = {row.base_url.rstrip('/') for row in rows}
    if any(row.enabled and row.base_url and _selected_model(row)
           and _has_real_key(decrypt_secret(row.api_key_enc)) for row in rows):
        return True
    return any(base and model and _has_real_key(key) and base.rstrip('/') not in seen
               for base, key, model in (
                   (settings.effective_minimax_base_url, settings.effective_minimax_api_key, settings.effective_minimax_model),
                   (settings.deepseek_base_url, settings.deepseek_api_key, settings.deepseek_model),
                   (settings.openai_compat_base_url, settings.openai_compat_api_key, settings.openai_compat_model),
               ))


def readiness_report(engine: Engine, settings: Settings) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    database_ok = schema_ok = gate_ok = worker_observed = model_configured = False
    try:
        with engine.connect() as connection:
            connection.execute(text('SELECT 1')).scalar_one()
            database_ok = True
            checks['database'] = _check('ready', '数据库连接正常。')
            inspector = inspect(connection)
            tables = set(inspector.get_table_names())
            missing = [name for name in _REQUIRED_TABLES if name not in tables]
            incomplete = [name for name in _REQUIRED_TABLES if name in tables and
                          not set(SQLModel.metadata.tables[name].columns.keys()).issubset(
                              {column['name'] for column in inspector.get_columns(name)})]
            schema_ok = not missing and not incomplete
            checks['schema'] = _check('ready' if schema_ok else 'unavailable',
                '稿件与执行记录结构正常。' if schema_ok else '数据结构不完整，请先完成数据库升级并重新检查。',
                missingTables=missing, incompleteTables=incomplete)
    except Exception:  # Do not return database URLs, paths, credentials or driver errors.
        checks['database'] = _check('ready' if database_ok else 'unavailable',
            '数据库连接正常。' if database_ok else '数据库连接失败，请检查本机服务和数据目录。')
        checks['schema'] = _check('unknown', '暂时无法确认数据结构。')

    try:
        # A real round trip checks the same Node transport/rules used by approvals.
        gate_ok = call_gate('checkLogicAck', False).get('result') == 'fail'
    except Exception:
        pass
    checks['gateEngine'] = _check('ready' if gate_ok else 'unavailable',
        '质量规则引擎可响应。' if gate_ok else '质量规则引擎不可用，请检查 Node.js 22.6+ 与规则文件。')

    checks['model'] = _check('unknown', '暂时无法读取 AI 服务配置。', connectivity='unknown')
    checks['worker'] = _check('unknown', '尚未观察到有效执行心跳；空闲执行器是否在线无法确认。',
        required=settings.readiness_require_worker, idleAvailability='unknown')
    if database_ok and schema_ok:
        try:
            with Session(engine) as session:
                model_configured = _model_configuration(session, settings)
                checks['model'] = _check('configured' if model_configured else 'missing',
                    'AI 服务已配置，尚未测试供应商连接。' if model_configured else '尚未配置可用的 AI 服务；仍可手动编辑稿件。',
                    connectivity='unknown')
                now = datetime.now(timezone.utc)
                recent = session.exec(select(AgentRun.id).where(
                    AgentRun.status == 'running', AgentRun.lease_owner.is_not(None),
                    AgentRun.lease_until > now,
                    AgentRun.heartbeat_at >= now - timedelta(seconds=settings.readiness_worker_max_age_s),
                    AgentRun.heartbeat_at <= now,
                ).limit(1)).first()
                worker_observed = recent is not None
                if worker_observed:
                    checks['worker'] = _check('observed_recently', '近期任务有有效执行心跳；不代表空闲容量或后续任务一定可执行。',
                        required=settings.readiness_require_worker, idleAvailability='unknown')
        except Exception:
            # Keep unverified capabilities unknown, even if the connection probe passed.
            pass

    local_ready = database_ok and schema_ok
    ready = local_ready and gate_ok and (worker_observed or not settings.readiness_require_worker)
    return {'status': 'ready' if ready else 'not_ready', 'checks': checks,
        'capabilities': {'localEditing': local_ready, 'qualityChecks': local_ready and gate_ok,
            # Configuration and a recent heartbeat do not establish live provider/idle capacity.
            'agentExecution': 'unknown' if local_ready and gate_ok and model_configured else 'unavailable'},
        'message': '可按下方能力状态使用；AI 连接和空闲执行容量尚未实测。',
        'checkedAt': datetime.now(timezone.utc).isoformat()}
