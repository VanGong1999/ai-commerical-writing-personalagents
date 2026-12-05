"""Current admission for explicit controls that may coexist with inference."""
from sqlalchemy import update
from ...models import Conversation
from ...bot_registry import CHIEF_BOT_ID
from .catalog import actor_and_tools
from .contracts import _validated_call
from .targets import admit_mutation_targets


def admit_control(session,conv,name,args):
    # Serialize policy reads with the subsequent local effect, independently of
    # the inference owner. This path cannot write inference messages or results.
    session.execute(update(Conversation).where(Conversation.id==conv.id).values(id=conv.id))
    from .dispatch import current_scope
    scope=current_scope()
    identity=scope['actor'].id if scope and scope['actor'] is not None else conv.bot_id or CHIEF_BOT_ID
    actor,_,_,_=_validated_call(session,conv,identity,name,args)
    admit_mutation_targets(session,conv,name,args,actor=actor)
    return actor


def inspection_actor(session,conv):
    from .dispatch import current_scope
    scope=current_scope()
    if scope:return scope['actor']
    return actor_and_tools(session,conv,conv.bot_id or CHIEF_BOT_ID)[0]
