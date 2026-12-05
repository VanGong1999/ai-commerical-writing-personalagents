"""Silence is never manual consent; only a current, explicit tier-3 veto is due."""
from copy import deepcopy
from datetime import timedelta
import pytest
from sqlmodel import SQLModel,Session,create_engine
from app import models as m
from app.seed import DEMO_USER
from app.personal_agent.confirmations.contracts import prepare_confirmation
from app.confirm_autoresponder import due_confirmations
from app.personal_agent.confirmations.policy import save_policy,read_policy,ApprovalPolicyIn


@pytest.fixture
def approval(tmp_path):
    engine=create_engine('sqlite:///'+str(tmp_path/'timeout.db'))
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project=m.Project(user_id=DEMO_USER,title='超时',format='male_long',stage='S0_SETUP')
        bot=m.Bot(owner_user_id=DEMO_USER,name='有否决窗口',trust_level=3,veto_window_min=1,tool_allowlist=['routine_create'])
        conv=m.Conversation(user_id=DEMO_USER,project_id=project.id,bot_id=bot.id)
        session.add_all([project,bot,conv]);session.commit()
        save_policy(session,conv.user_id,ApprovalPolicyIn(mode='veto',timeoutMinutes=10))
        yield session,conv,bot
    engine.dispose()


def card(approval,*,veto=False):
    session,conv,bot=approval
    action=prepare_confirmation(session,conv,{'type':'confirm_required','tool':'routine_create',
        'args':{'name':'检查','cron':'1h','prompt':'核对'},'veto_window':veto,'veto_window_min':1},bot_id=bot.id)
    action['confirmation']['createdAt']=(m.utcnow()-timedelta(minutes=5)).isoformat()
    msg=m.Message(conversation_id=conv.id,role='assistant',bot_id=bot.id,
        created_at=m.utcnow()-timedelta(minutes=5),actions=[action])
    session.add(msg);session.commit()
    return msg


def test_manual_timeout_never_approves_even_for_trusted_bot(approval):
    msg=card(approval)
    assert msg.actions[0]['confirmation']['decisionMode']=='manual'
    assert due_confirmations(approval[0],m.utcnow())==[]


def test_only_explicit_current_veto_is_due_and_revocation_stops_it(approval):
    session,conv,bot=approval
    msg=card(approval,veto=True)
    assert msg.actions[0]['confirmation']['decisionMode']=='veto'
    assert due_confirmations(session,m.utcnow())==[(conv.id,msg.id)]
    bot.trust_level=1;session.add(bot);session.commit()
    assert due_confirmations(session,m.utcnow())==[]


def test_veto_flag_does_not_turn_lower_trust_into_automatic_authority(approval):
    session,_,bot=approval
    bot.trust_level=1;session.add(bot);session.commit()
    msg=card(approval,veto=True)
    assert msg.actions[0]['confirmation']['decisionMode']=='manual'
    assert due_confirmations(session,m.utcnow())==[]


def test_legacy_and_expired_veto_cards_never_approve(approval):
    session,_,_=approval
    msg=card(approval,veto=True)
    action=deepcopy(msg.actions[0]);action['confirmation']['expiresAt']=(m.utcnow()-timedelta(seconds=1)).isoformat()
    msg.actions=[action];session.add(msg);session.commit()
    assert due_confirmations(session,m.utcnow())==[]
    action.pop('confirmation');msg.actions=[action];session.add(msg);session.commit()
    assert due_confirmations(session,m.utcnow())==[]


def test_backup_invalidates_executing_and_completed_approval_authority():
    from app.backups.inert import _expire_action
    for state in ('confirm_required','confirm_executing','confirm_completed','confirm_stale'):
        historical={'type':state,'tool':'routine_create','confirmation':{'version':1},'receipt':{'status':'completed'}}
        inert=_expire_action(historical)
        assert inert['type']=='confirm_expired' and inert['historicalType']==state
        assert inert['receipt']==historical['receipt']


def test_user_can_choose_timeout_for_ordinary_cards_and_revoke_it(approval):
    session,conv,bot=approval
    bot.trust_level=1;session.add(bot);session.commit()
    save_policy(session,conv.user_id,ApprovalPolicyIn(mode='timeout',timeoutMinutes=2))
    msg=card(approval)
    proof=msg.actions[0]['confirmation']
    assert proof['decisionMode']=='timeout' and proof['timeoutMinutes']==2
    assert due_confirmations(session,m.utcnow())==[(conv.id,msg.id)]
    grant=read_policy(session,conv.user_id)['grantId']
    save_policy(session,conv.user_id,ApprovalPolicyIn(mode='manual',timeoutMinutes=2))
    assert due_confirmations(session,m.utcnow())==[]
    save_policy(session,conv.user_id,ApprovalPolicyIn(mode='timeout',timeoutMinutes=2))
    assert read_policy(session,conv.user_id)['grantId']!=grant
    assert due_confirmations(session,m.utcnow())==[]


def test_new_owner_defaults_manual_and_invalid_delay_is_rejected(approval):
    from pydantic import ValidationError
    session,_,_=approval
    assert read_policy(session,'new-owner')['mode']=='manual'
    for delay in (0,1441,True,'10'):
        with pytest.raises(ValidationError):ApprovalPolicyIn(mode='timeout',timeoutMinutes=delay)
