"""A timer consumes an explicit proposal-time user grant, not silence itself."""
from datetime import datetime,timedelta,timezone
from .contracts import reject
from .policy import read_policy
from ...trust_policy import requires_confirm


def _aware(value):
    value=datetime.fromisoformat(value) if isinstance(value,str) else value
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def automatic_due(session,conv,checked,now):
    proof=checked['contract']
    current=read_policy(session,conv.user_id)
    if proof.get('decisionMode') not in {'timeout','veto'} or proof.get('approvalGrant')!=current:return False
    actor=checked['actor']
    if proof['decisionMode']=='timeout':
        if current['mode']!='timeout':return False
        delay=proof.get('timeoutMinutes')
    else:
        if current['mode']!='veto' or actor is None or actor.trust_level<3:return False
        need,reason=requires_confirm(tool_name=checked['tool'],trust_level=actor.trust_level,
            args=checked['args'],restate_before_act=actor.restate_before_act)
        if not need or reason!='veto_window' or not checked['action'].get('veto_window'):return False
        delay=proof.get('vetoWindowMinutes')
        if delay!=actor.veto_window_min:return False
    if type(delay) is not int or not 1<=delay<=1440:return False
    try:return _aware(proof['createdAt'])+timedelta(minutes=delay)<=_aware(now)<_aware(proof['expiresAt'])
    except (KeyError,TypeError,ValueError,AttributeError):return False


def require_automatic(session,conv,checked,now):
    if not automatic_due(session,conv,checked,now):reject('confirmation_automatic_not_authorized')
