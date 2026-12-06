"""Request-local, bounded public call records for the streaming inspector."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
import json
import re
from threading import Event
from time import perf_counter
from uuid import uuid4

from .progress import emit_activity

_current = ContextVar("public_trace", default=None)
_parent = ContextVar("trace_parent", default=None)
_hidden = re.compile(r"secret|password|api.?key|authorization|cookie|handle|booking.?url|email|phone|session.?id|access.?token|refresh.?token|^token$",re.I)
_private = re.compile(r"reasoning|chain.of.thought|^analysis$|^thinking$|system.prompt",re.I)

TOOLS = [
    ("trip.invoke", "LangGraph", "统一旅行查询", ["ready","pending"]),
    ("visit.invoke", "LangGraph", "景点筛选与路线复核", ["city"]),
    ("Wikipedia keyword", "HTTP", "城市关键词补查", ["gsrsearch"]),
    ("sights.search", "Python", "查询景点", ["place","only_5a"]),
    ("five_a", "HTTP", "核对国家 5A 等级", ["place"]),
    ("文旅部 POST /scenicspot", "HTTP", "实时读取国家 5A 名录", ["pageSize","pageNum","ssName","province","ssYear"]),
    ("Nominatim /search", "HTTP", "目的地定位", ["q","format","limit"]),
    ("Wikipedia geosearch", "HTTP", "附近百科地点", ["gscoord","gsradius","gslimit"]),
    ("POST /api/hotels", "HTTP", "酒店服务 · 本机 8002", ["city","arrival","departure","adults","currency","budget","stars"]),
    ("graph.invoke", "LangGraph", "航班工作流", ["user_input","user_context"]),
    ("flight.alternate", "LangGraph", "同城出发机场补查，仅限本轮允许且未查过的机场", ["flight_query","flight_preference"]),
    ("search_flights", "MCP", "航班初查", ["legs","trip_type","passengers","seat","language","currency"]),
    ("search_return_flights", "MCP", "往返匹配", ["outbound_selection_handle","legs","trip_type","passengers","seat","language","currency"]),
    ("resolve_booking_urls", "MCP", "解析预订链接", ["itinerary","legs","trip_type","passengers","seat","language","currency"]),
]

def catalog():
    return [dict(name=n,transport=t,description=d,parameters=p) for n,t,d,p in TOOLS]


def clean(value, depth=0):
    if depth>9:
        return "…层级已截断"
    if hasattr(value,"model_dump"):
        value=value.model_dump(mode="json")
    if isinstance(value,dict):
        return {str(k):("已隐藏" if _hidden.search(str(k)) else clean(v,depth+1))
                for k,v in list(value.items())[:80] if not _private.search(str(k))}
    if isinstance(value,(list,tuple)):
        return [clean(v,depth+1) for v in value[:32]] + ([f"…另有 {len(value)-32} 项"] if len(value)>32 else [])
    if isinstance(value,date):
        return value.isoformat()
    if isinstance(value,str):
        value=re.sub(r"""(?i)(["']?(?:authorization|password|cookie|api[_-]?key|secret|access_token|outbound_selection_handle)["']?\s*[:=]\s*["']?)(?:Bearer\s+)?[^\s"',&}]+""",r"\1已隐藏",value)
        value=re.sub(r"(?is)<(?:think|analysis|reasoning)\b[^>]*>.*?(?:</(?:think|analysis|reasoning)>|$)", "已隐藏",value)
        value=re.sub(r"(?i)\bsk-[\w-]+|Bearer\s+\S+|[\w.+-]+@[\w.-]+\.[a-z]+|(?<!\d)1[3-9]\d{9}(?!\d)", "已隐藏",value)
        value=re.sub(r"(?i)((?:api[_-]?key|password|token|secret)\s*[:=]\s*)[^\s&,]+",r"\1已隐藏",value)
        return value[:24000]+("…已截断" if len(value)>24000 else "")
    return value if value is None or isinstance(value,(bool,float,int)) else "[对象]"


def bounded(value):
    obj=clean(value)
    text=json.dumps(obj,ensure_ascii=False)
    return obj if len(text)<=120000 else {"截断预览":text[:120000]}


@contextmanager
def bind(pid):
    root=_parent.set(None)
    token=_current.set((pid,Event(),perf_counter()) if pid else None)
    try:
        yield
    finally:
        _current.reset(token)
        _parent.reset(root)


def need_discovery():
    ctx=_current.get()
    if not ctx or ctx[1].is_set():
        return False
    ctx[1].set()
    return True


@contextmanager
def call(kind,name,args):
    ctx=_current.get()
    output={}
    if not ctx:
        yield output
        return
    pid=ctx[0]
    start=perf_counter()
    detail=dict(id=uuid4().hex[:12],kind=kind,name=name,input=bounded(args),
                parent=_parent.get(),start=round((start-ctx[2])*1000))
    parent=_parent.set(detail["id"])
    emit_activity(pid,name,detail=detail)
    status="ok"
    try:
        yield output
    except Exception as exc:
        status="error"
        output["error"]=type(exc).__name__
        code=getattr(exc,"status_code",None) or getattr(exc,"code",None)
        if code:
            output["code"]=code
        raise
    finally:
        _parent.reset(parent)
        detail=dict(detail,ms=round((perf_counter()-start)*1000),output=bounded(output))
        emit_activity(pid,name,status=status,detail=detail)


def model_args(model,messages,schema=None,*,app_messages=False):
    # Only explicitly marked application templates can appear in the local inspector.
    visible=[]
    for m in messages:
        role=m.get("role")
        if role=="system" and not app_messages:
            continue
        content=m.get("content","")
        try:
            content=json.loads(content)
        except (ValueError,TypeError):
            pass
        if isinstance(content, dict) and "official" in content and "nearby" in content:
            content = {**content, "official": preview(content["official"]), "nearby": preview(content["nearby"])}
        visible.append({"role":role,"content":content,"format":"JSON text" if not isinstance(content,str) else "text"})
    return dict(model=model,native_tools_sent=False,messages=visible,output_schema=schema)


def model_result(out,result):
    choice=result.choices[0]
    out.update(model=getattr(result,"model",None),finish_reason=getattr(choice,"finish_reason",None),role=getattr(choice.message,"role",None))
    usage=getattr(result,"usage",None)
    if usage:
        out["usage"]={k:getattr(usage,k,None) for k in ("prompt_tokens","completion_tokens","total_tokens")}


def preview(rows):
    return {"count":len(rows)}


def graph_state(state):
    snapshot = {k:v for k,v in state.items() if k not in ("session_id","progress_id")}
    if snapshot.get("flight_choices"):
        snapshot["flight_choices"]=preview(snapshot["flight_choices"])
    return bounded(snapshot)


def node(name,fn):
    from functools import wraps
    @wraps(fn)
    def run(state):
        if not _current.get():
            return fn(state)
        before=graph_state(state)
        with call("节点",name,before) as out:
            result=fn(state)
            patch=graph_state(result)
            out["writes"]=patch
            out["changes"]={key:{"before":before.get(key),"after":value}
                            for key,value in patch.items() if key not in before or before[key]!=value}
            return result
    return run


def branch(name,fn):
    from functools import wraps
    @wraps(fn)
    def route(state):
        with call("分支",name,{"error_message":state.get("error_message"),
                               "clarification":state.get("clarification")}) as out:
            target=fn(state)
            out["next"]=target
            return target
    return route


def progress_id():
    ctx = _current.get()
    return ctx[0] if ctx else None
