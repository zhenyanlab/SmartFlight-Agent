"""Local browser workspace API with server-managed tasks and MySQL records."""
import logging
from threading import Thread
from typing import Annotated
from uuid import UUID, uuid4
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints
from smartflight.services import persistence as db, trace
from smartflight.services.progress import register_progress_queue, unregister_progress_queue, cancel_progress, ProgressCancelledError
from smartflight.routers.chat import ChatRequest, _run_chat_request_sync

router=APIRouter(prefix='/conversations')
logger=logging.getLogger(__name__)


def owner(response: Response, sf_workspace: UUID | None = Cookie(default=None)):
    identity=sf_workspace or uuid4()
    if sf_workspace is None:
        response.set_cookie('sf_workspace',str(identity),httponly=True,samesite='strict',max_age=31536000)
    return str(identity)


class Profile(BaseModel):
    id: UUID | None = None
    name: Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=32)]
    origin: str = Field(default='',max_length=40)
    stars: int | None = Field(default=None,ge=1,le=5)
    budget: int | None = Field(default=None,gt=0,le=999999)
    direct: bool = False
    interests: str = Field(default='',max_length=100)
    revision: int = 1


class NewSession(BaseModel):
    profile_id: UUID | None = None


class StartTurn(ChatRequest):
    use_defaults: bool = True


@router.get('/bootstrap')
def bootstrap(response:Response, session_id:UUID|None=None, identity=Depends(owner)):
    sid=str(session_id) if session_id else db.new_session(identity)
    return dict(profiles=db.profiles(identity),session=db.session(identity,sid))


@router.get('/sessions')
def list_sessions(profile_id:UUID|None=None,identity=Depends(owner)):
    return db.sessions(identity,str(profile_id) if profile_id else None)


@router.post('/sessions')
def new_session(payload:NewSession,identity=Depends(owner)):
    sid=db.new_session(identity,str(payload.profile_id) if payload.profile_id else None)
    return dict(profiles=db.profiles(identity),session=db.session(identity,sid))


@router.post('/profiles')
def save_profile(payload:Profile,identity=Depends(owner)):
    pid=db.save_profile(identity,payload)
    return dict(profiles=db.profiles(identity),session=db.session(identity,db.new_session(identity,pid)))


@router.post('/profiles/import')
def import_profiles(payload:list[Profile],identity=Depends(owner)):
    if len(payload)>100: raise HTTPException(422,'最多导入100个档案。')
    for profile in payload: db.save_profile(identity,profile,importing=True)
    return db.profiles(identity)


@router.delete('/profiles/{profile_id}')
def delete_profile(profile_id:UUID,revision:int,identity=Depends(owner)):
    db.delete_profile(identity,str(profile_id),revision)
    return dict(profiles=db.profiles(identity),session=db.session(identity,db.new_session(identity)))


@router.get('/sessions/{session_id}')
def get_session(session_id:UUID,identity=Depends(owner)):
    return db.session(identity,str(session_id))


@router.get('/turns/{turn_id}')
def get_turn(turn_id:UUID,identity=Depends(owner)):
    return db.turn(identity,str(turn_id))


@router.post('/turns/{turn_id}/cancel')
def cancel(turn_id:UUID,identity=Depends(owner)):
    db.turn(identity,str(turn_id))
    db.finish(str(turn_id),'cancelled',error='任务已取消，已保存输入和执行记录。')
    cancel_progress(str(turn_id))
    return db.turn(identity,str(turn_id))


@router.post('/turns',status_code=202)
def start_turn(payload:StartTurn,identity=Depends(owner)):
    if not payload.message.strip(): raise HTTPException(422,'请输入旅行需求。')
    tid,request=db.create_turn(identity,payload.model_dump(mode='json'),payload.use_defaults)
    # Persist progress before the response is delivered; browser disconnection has no ownership of this worker.
    register_progress_queue(tid,sink=lambda event:db.event(tid,event))
    def work():
        try:
            with trace.bind(tid):
                answer=_run_chat_request_sync(request['message'],request['context'],request['session_id'],tid,
                    directory=payload.workspace)
            status='incomplete' if answer.execution_status=='incomplete' else 'completed'
            db.finish(tid,status,answer.model_dump(mode='json'))
        except ProgressCancelledError:
            db.finish(tid,'cancelled',error='任务已取消。')
        except Exception as error:
            logger.error('Durable task failed: turn=%s type=%s',tid,type(error).__name__)
            db.finish(tid,'failed',error='本轮任务未完成；输入和执行记录已保存，可手动重试。')
        finally:
            unregister_progress_queue(tid)
    Thread(target=work,daemon=True).start()
    return dict(id=tid)
