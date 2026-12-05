from fastapi import APIRouter
from starlette.responses import JSONResponse
from ..acceptance_environment import acceptance_environment,AcceptanceEnvironmentError

router=APIRouter(prefix='/acceptance',tags=['acceptance'])


@router.get('/environment')
def environment():
    try:return acceptance_environment()
    except AcceptanceEnvironmentError as error:
        return JSONResponse(status_code=503,content={'code':error.code,'message':str(error)})
