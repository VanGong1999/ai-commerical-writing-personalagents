"""Restore historical facts without granting current execution authority."""
from copy import deepcopy
from .errors import fail
TERMINAL = {'succeeded','failed','cancelled','stopped','completed','done'}

def _expire_action(action):
    if isinstance(action,dict) and (str(action.get('type')or'').startswith('confirm_') or action.get('type')=='paused_for_confirm'):
        return {**action,'type':'confirm_expired','historicalType':action.get('historicalType',action.get('type')),'reason':'restored_from_backup'}
    return action

def _inert(name, row, package_hash):
    if name=='appsetting' and row['key'].startswith('personal_agent.approval.'):
        row['value_json']={**row['value_json'],'mode':'manual','grantId':None}
    elif name == 'project':
        progress = dict(row['progress'] or {})
        keys = ('logicAck', 'logicAckAt', 'logic_ack', 'logic_ack_at', 'logicAckVersions', 'pipelineQaApprovals')
        if progress.get('logicAck') or progress.get('logic_ack') or progress.get('pipelineQaApprovals'):
            progress['backupReviewHistory'] = [*progress.get('backupReviewHistory', []),
                {key: deepcopy(progress[key]) for key in keys if key in progress}]
        progress.update(logicAck=False, logicAckAt=None, logic_ack=0, logic_ack_at=None,
                        logicAckVersions={}, pipelineQaApprovals={})
        row['progress'] = progress
    elif name == 'agentrun':
        old = row['exec_checkpoint'] or {}
        historical = old.get('backupHistoricalState') if old.get('backupRestored') else None
        row['exec_checkpoint'] = {'backupRestored': package_hash, 'backupHistoricalState': historical or {
            'status': row['status'], 'receiptId': row['receipt_id'], 'gateResults': row['gate_results'],
            'approvalState': row['approval_state'], 'checkpoint': old}}
        if row['status'] not in TERMINAL:
            row['status'] = 'stopped'
        row.update(receipt_id=None, gate_results=[], approval_state='none', lease_owner=None, lease_until=None,
                   heartbeat_at=None, operator_resumed_at_s=None, control_signal='stop', lease_version=row['lease_version'] + 1)
    elif name in ('job', 'evalrun') and row['status'] not in TERMINAL:
        row['status'] = 'cancelled'
    elif name == 'asynctaskgroup' and row['status'] not in TERMINAL:
        row['status'] = 'paused'
    elif name == 'dreamjob' and row['status'] in {'pending', 'running', 'merging'}:
        row.update(status='failed', error='恢复自备份，需要人工重新运行')
    elif name == 'agentevent':
        if row['status'] in {'pending', 'processing'}:
            row['status'] = 'dropped'
        row.update(owner_token=None, claimed_at=None, execution_started=False, reply_delivery=None)
    elif name == 'conversation':
        row.update(external_chat_id=None, external_open_id=None, scratchpad={})
    elif name == 'message':
        row['actions'] = [_expire_action(a) for a in row['actions']]
        row['reply_delivery'] = None
    elif name == 'runstep':
        if row['kind'] == 'confirm':
            row.update(kind='confirm_expired', payload={**row['payload'], 'reason': 'restored_from_backup'})
        elif row['kind'] == 'message':
            row['payload'] = {**row['payload'], 'actions': [_expire_action(a) for a in row['payload'].get('actions', [])], 'confirm': False}
    elif name == 'scheduledtask':
        row.update(enabled=False, next_run_at=None)
    elif name == 'crawlersource':
        if row['cookie']:
            fail('backup_unsafe_configuration')
        row.update(enabled=False, cookie=None, status='idle')
    elif name == 'threadsubscription':
        row['status'] = 'released'
    elif name == 'bot':
        row.update(trust_level=0, status='paused', execution={**row['execution'], 'enabled': False})
    elif name == 'taskproposal' and row['status'] == 'pending':
        row['status'] = 'dismissed'
