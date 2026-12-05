"""Upload-only form limits. Other routes retain Starlette's normal limits."""
from fastapi import HTTPException
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException


def too_large(limit):
    return HTTPException(413,{'code':'upload_too_large','message':f'单篇原文最多 {limit/(1024*1024):g}MB','maxBytes':limit})


class KbUploadRoute(APIRoute):
    def get_route_handler(self):
        handler=super().get_route_handler()
        if self.endpoint.__name__!='create_doc' or 'POST' not in self.methods:
            return handler
        async def upload(request):
            from .routers.kb import MAX_UPLOAD_BYTES
            # URL encoding can expand each UTF-8 byte to %XX. The handler still
            # validates decoded content, rather than allowing 3x larger text.
            urlencoded=request.headers.get('content-type','').lower().startswith('application/x-www-form-urlencoded')
            envelope=MAX_UPLOAD_BYTES*(3 if urlencoded else 1)+64*1024
            length=request.headers.get('content-length')
            if length is not None:
                try:claimed=int(length)
                except ValueError:raise HTTPException(400,'Invalid Content-Length')
                if claimed<0:raise HTTPException(400,'Invalid Content-Length')
                if claimed>envelope:raise too_large(MAX_UPLOAD_BYTES)
            receive=request._receive
            received=0
            async def bounded_receive():
                nonlocal received
                message=await receive()
                if message['type']=='http.request':
                    received+=len(message.get('body',b''))
                    if received>envelope:raise too_large(MAX_UPLOAD_BYTES)
                return message
            request._receive=bounded_receive
            try:
                async with request.form(max_files=1,max_fields=8,max_part_size=envelope) as form:
                    if len(form.getlist('content'))>1 or len(form.getlist('file'))>1:
                        raise HTTPException(422,'请只提交一份原文或一个文件')
                    return await handler(request)
            except StarletteHTTPException as error:
                if error.status_code==400 and isinstance(error.detail,str) and 'exceeded maximum size' in error.detail:
                    raise too_large(MAX_UPLOAD_BYTES) from error
                raise
            finally:
                request._receive=receive
        return upload
