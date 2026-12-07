import type { ChatRequest, ChatResponse, ChatProgressEvent } from './types'
import type { Detail, Level } from './components/Activity'
export type Profile = { id:string; name:string; origin:string; stars:number|null; budget:number|null; direct:boolean; interests:string; revision:number }
export type SavedEvent = { type:string; message?:string; stage?:ChatProgressEvent['stage']; status?:Level; summary?:string; detail?:Detail }
export type SavedTurn = { id:string; request:ChatRequest; status:string; response:ChatResponse|null; error:string|null; events:SavedEvent[] }
export type SavedSession = { id:string; profile_id:string|null; defaults:Profile|null; use_defaults:boolean; turns:SavedTurn[] }
export type Snapshot = { profiles:Profile[]; session:SavedSession }
export async function conversationApi<T>(path:string, method='GET', data?:unknown):Promise<T> {
  const response=await fetch('/api/conversations'+path,{method,headers:{'Content-Type':'application/json'},body:data===undefined?undefined:JSON.stringify(data)})
  const body=await response.json()
  if(!response.ok) throw Error(typeof body.detail==='string'?body.detail:'保存失败，请检查输入或刷新后重试。')
  return body as T
}
export async function waitTurn(id:string, onEvent:(event:SavedEvent)=>void, initialCount=0):Promise<ChatResponse> {
  let count=initialCount
  for(;;) {
    const turn=await conversationApi<SavedTurn>('/turns/'+id)
    for(const event of turn.events.slice(count)) onEvent(event)
    count=turn.events.length
    if(turn.status!=='running') {
      if(turn.response) return turn.response
      throw Error(turn.error || '任务未完成，可手动重试。')
    }
    await new Promise(resolve=>setTimeout(resolve,900))
  }
}

export async function sendDurableMessage(payload:ChatRequest & {use_defaults:boolean}, handlers:{onStarted:(id:string)=>void;onActivity:(event:SavedEvent & {message:string})=>void;onProgress:(event:ChatProgressEvent)=>void}) {
  const task=await conversationApi<{id:string}>('/turns','POST',payload)
  handlers.onStarted(task.id)
  return waitTurn(task.id,event=>{
    if(event.type==='activity' && event.message)handlers.onActivity({...event,message:event.message})
    if(event.type==='progress' && event.stage && event.message)handlers.onProgress({type:'progress',stage:event.stage,message:event.message})
  })
}
