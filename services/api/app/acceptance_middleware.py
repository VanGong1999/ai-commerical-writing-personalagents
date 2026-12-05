"""Reject stale worker validation preconditions before routing or mutation."""
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from .acceptance_environment import acceptance_environment,AcceptanceEnvironmentError


class AcceptanceVersionMiddleware:
    def __init__(self,app):self.app=app

    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        expected=next((value for key,value in scope.get('headers',[]) if key==b'x-xzm-acceptance-hash'),None)
        if expected is not None and scope.get('path','').removeprefix(scope.get('root_path',''))!='/acceptance/environment':
            try:
                current=await run_in_threadpool(acceptance_environment)
            except AcceptanceEnvironmentError as error:
                response=JSONResponse(status_code=503,content={'code':error.code,'message':str(error)})
                return await response(scope,receive,send)
            if expected!=current['hash'].encode('ascii'):
                response=JSONResponse(status_code=409,content={'detail':{
                    'code':'API_ACCEPTANCE_CHANGED','message':'API 验收版本已变化；本次操作未执行，请保留成果并按当前规则核对。',
                    'currentHash':current['hash']}})
                return await response(scope,receive,send)
        return await self.app(scope,receive,send)
