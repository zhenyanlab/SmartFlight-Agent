import { useEffect, useRef, useState, type ReactNode } from 'react'
import { conversationApi, type Profile, type Snapshot, type SavedSession } from '../conversations'
import './Profiles.css'
const blank:Profile={id:'',name:'',origin:'',stars:null,budget:null,direct:false,interests:'',revision:1}
export function Profiles({children}:{children:(bar:ReactNode,preferences:ReactNode,profile:string,session:SavedSession,switching:boolean)=>ReactNode}) {
  const [snapshot,setSnapshot]=useState<Snapshot|null>(null)
  const [draft,edit]=useState(blank)
  const [error,warn]=useState('')
  const [busy,setBusy]=useState(false)
  const [remove,confirmRemove]=useState(false)
  const [history,setHistory]=useState<{id:string;created_at:string}[]>([])
  const dialog=useRef<HTMLDialogElement>(null)
  const current=snapshot?.profiles.find(p=>p.id===snapshot.session.profile_id) || blank
  function accept(next:Snapshot) {
    const url=new URL(window.location.href)
    url.searchParams.set('session',next.session.id)
    window.history.replaceState(null,'',url)
    setSnapshot(next);warn('')
  }
  useEffect(()=>{
    let live=true
    async function load(){
      const id=new URL(window.location.href).searchParams.get('session')
      let next=await conversationApi<Snapshot>('/bootstrap'+(id?'?session_id='+id:''))
      // Import only; leave the legacy copy untouched for recovery.
      const legacy=JSON.parse(localStorage.getItem('smartflight.profiles.v1') || '[]')
      if(Array.isArray(legacy) && legacy.length) {
        const profiles=await conversationApi<Profile[]>('/profiles/import','POST',legacy.map(p=>({...p,stars:p.stars?Number(p.stars):null,budget:p.budget?Number(p.budget):null})))
        next={...next,profiles}
      }
      if(live)accept(next)
    }
    load().catch(e=>{if(live)warn(e.message)})
    return()=>{live=false}
  },[])
  useEffect(()=>{
    if(snapshot)conversationApi<{id:string;created_at:string}[]>('/sessions'+(current.id?'?profile_id='+current.id:'')).then(setHistory).catch(e=>warn(e.message))
  },[snapshot?.session.id])
  async function enter(profile:string){
    if(busy)return
    setBusy(true)
    try{accept(await conversationApi<Snapshot>('/sessions','POST',{profile_id:profile || null}))}
    catch(e){warn(e instanceof Error?e.message:'读取失败。')}finally{setBusy(false)}
  }
  function open(p:Profile){edit(p);warn('');confirmRemove(false);dialog.current?.showModal()}
  async function save(deleting=false){
    if(busy)return
    setBusy(true)
    try {
      const next=deleting
        ?await conversationApi<Snapshot>('/profiles/'+draft.id+'?revision='+draft.revision,'DELETE')
        :await conversationApi<Snapshot>('/profiles','POST',{...draft,id:draft.id || null,name:draft.name})
      accept(next);dialog.current?.close()
    }catch(e){warn(e instanceof Error?e.message:'保存失败。')}finally{setBusy(false)}
  }
  if(!snapshot)return <main><p role="status">{error || '正在恢复会话…'}</p><button onClick={()=>window.location.assign(window.location.pathname)}>返回用户入口</button></main>
  const bar=<div className="people">
    <label>当前用户 <select disabled={busy} value={current.id} onChange={e=>enter(e.target.value)}><option value="">访客</option>{snapshot.profiles.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
    <button disabled={busy} onClick={()=>open(blank)}>＋ 新用户</button>
    {current.id && <button onClick={()=>open(current)}>个人偏好</button>}
    <button disabled={busy} onClick={()=>enter(current.id)}>新对话</button>
    <label>历史会话 <select disabled={busy} value={snapshot.session.id} onChange={async e=>{
      setBusy(true)
      try{accept({...snapshot,session:await conversationApi<SavedSession>('/sessions/'+e.target.value)})}catch(e){warn(e instanceof Error?e.message:'读取失败。')}finally{setBusy(false)}
    }}>{history.map(s=><option key={s.id} value={s.id}>{new Date(s.created_at).toLocaleString()}</option>)}</select></label>
    <small>会话和档案已保存到服务端。切换用户开始新对话；原任务继续运行，可在历史会话查看。</small>
    {error && <p role="alert">{error}</p>}
    <dialog ref={dialog} aria-labelledby="profileTitle"><form onSubmit={e=>{e.preventDefault();if(!remove)save()}}>
      <h2 id="profileTitle">{remove?'删除用户档案？':draft.id?'个人偏好':'新建用户'}</h2>
      {remove?<p>将移除「{current.name}」并返回访客。历史数据保留在服务端，不再列入用户入口。</p>:<>
        <label>昵称<input required autoFocus maxLength={32} placeholder="输入昵称即可开始" value={draft.name} onChange={e=>edit({...draft,name:e.target.value})}/></label>
        <p>以下可留空。只填写愿意随旅行问题发送给助手的偏好。保存后开始新对话。</p>
        <label>常用出发城市<input maxLength={40} placeholder="例如北京" value={draft.origin} onChange={e=>edit({...draft,origin:e.target.value})}/></label>
        <div className="pair"><label>酒店星级<select value={draft.stars || ''} onChange={e=>edit({...draft,stars:e.target.value?Number(e.target.value):null})}><option value="">不限</option>{[5,4,3,2,1].map(n=><option key={n} value={n}>{n} 星</option>)}</select></label>
        <label>每晚上限（元）<input type="number" min="1" max="999999" step="1" placeholder="不限" value={draft.budget ?? ''} onChange={e=>edit({...draft,budget:e.target.value?Number(e.target.value):null})}/></label></div>
        <label className="direct"><input type="checkbox" checked={draft.direct} onChange={e=>edit({...draft,direct:e.target.checked})}/>机票只看直飞</label>
        <label>旅行偏好<input maxLength={100} placeholder="例如自然风光、节奏轻松" value={draft.interests} onChange={e=>edit({...draft,interests:e.target.value})}/></label>
      </>}
      {error && <p role="alert">{error}</p>}
      <div className="actions">{draft.id && !remove && <button type="button" className="danger" onClick={()=>confirmRemove(true)}>删除用户</button>}
      <button type="button" onClick={()=>dialog.current?.close()}>取消</button>
      {remove?<button disabled={busy} type="button" onClick={()=>save(true)}>确认删除</button>:<button disabled={busy} type="submit">{draft.id?'保存偏好':'创建并进入'}</button>}</div>
    </form></dialog>
  </div>
  const label=current.id?<>{current.origin && <>通常从{current.origin}出发 · </>}{current.direct && <>只直飞 · </>}{current.stars && <>酒店{current.stars}星 · </>}{current.budget && <>每晚不超过{current.budget}元 · </>}{current.interests}</>:null
  return <div key={snapshot.session.id} className="profile-session">{children(bar,label,current.id,snapshot.session,busy)}</div>
}
