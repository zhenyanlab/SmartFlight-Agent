import { useEffect, useRef, useState, type ReactNode } from 'react'
import './Profiles.css'

type Profile = { id:string; name:string; origin:string; stars:string; budget:string; direct:boolean; interests:string }
const blank:Profile = {id:'',name:'',origin:'',stars:'',budget:'',direct:false,interests:''}
const storageKey = 'smartflight.profiles.v1'
function read():Profile[] {
  const rows:unknown = JSON.parse(localStorage.getItem(storageKey) || '[]')
  if (!Array.isArray(rows) || !rows.every(p => p && typeof p.direct==='boolean' &&
    ['id','name','origin','stars','budget','interests'].every(k=>typeof p[k]==='string'))) throw Error()
  return rows
}
function defaults(p:Profile) {
  return [p.origin && '通常从'+p.origin+'出发',p.direct && '机票只看直飞',
    p.stars && '酒店'+p.stars+'星',p.budget && '住宿每晚不超过'+p.budget+'元人民币',
    p.interests && '旅行偏好'+p.interests].filter(Boolean).join('，')
}
export function Profiles({children}:{children:(bar:ReactNode,preferences:string,profile:string)=>ReactNode}) {
  const [rows,setRows]=useState<Profile[]>([])
  const [id,setId]=useState('')
  const [revision,reset]=useState(0)
  const [draft,edit]=useState(blank)
  const [error,warn]=useState('')
  const [unavailable,block]=useState(false)
  const [remove,confirmRemove]=useState(false)
  const dialog=useRef<HTMLDialogElement>(null)
  const current=rows.find(p=>p.id===id) || blank
  function enter(next:string) {
    setId(next)
    reset(n=>n+1)
  }
  useEffect(()=>{
    function refresh(){
      try {
        const saved=read()
        setRows(saved)
        block(false)
        if(id && JSON.stringify(saved.find(p=>p.id===id))!==JSON.stringify(current)) {
          setId('');reset(n=>n+1)
        }
      } catch {block(true);setRows([]);setId('')}
    }
    refresh()
    const sync=(e:StorageEvent)=>{if(!e.key || e.key===storageKey) refresh()}
    window.addEventListener('storage',sync)
    return ()=>window.removeEventListener('storage',sync)
  },[id])
  function open(p:Profile){
    edit(p);warn('');confirmRemove(false);dialog.current?.showModal()
  }
  function save(deleting=false){
    try {
      const saved=read()
      if(draft.id && !saved.some(p=>p.id===draft.id)) return warn('该用户已被删除，请重新选择。')
      const name=draft.name.trim()
      if(!deleting && !name) return warn('请填写昵称。')
      if(!deleting && saved.some(p=>p.id!==draft.id && p.name.toLowerCase()===name.toLowerCase()))
        return warn('已有同名用户，请换一个昵称或直接选择老用户。')
      const next={...draft,name,id:draft.id || crypto.randomUUID(),origin:draft.origin.trim(),interests:draft.interests.trim()}
      const list=deleting?saved.filter(p=>p.id!==draft.id):draft.id?saved.map(p=>p.id===draft.id?next:p):[...saved,next]
      localStorage.setItem(storageKey,JSON.stringify(list))
      setRows(list);enter(deleting?'':next.id);dialog.current?.close()
    } catch {warn('保存失败，请检查浏览器是否允许本地存储。')}
  }
  const bar=<div className="people">
    <label>当前用户 <select value={current.id} onChange={e=>enter(e.target.value)}>
      <option value="">访客</option>
      {rows.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}
    </select></label>
    <button disabled={unavailable} onClick={()=>open(blank)}>＋ 新用户</button>
    {id && <button onClick={()=>open(current)}>个人偏好</button>}
    <button onClick={()=>enter(id)}>新对话</button>
    <small>{unavailable?'无法读取本机用户，请检查浏览器存储。': '切换用户会开始新对话。档案仅保存在此浏览器，共用设备的人可查看。'}</small>
    <dialog ref={dialog} aria-labelledby="profileTitle">
      <form onSubmit={e=>{e.preventDefault();if(!remove)save()}}>
        <h2 id="profileTitle">{remove?'删除本机档案？':draft.id?'个人偏好':'新建用户'}</h2>
        {remove?<p>将删除「{current.name}」的昵称和已保存偏好，并返回访客。此操作无法撤销。</p>:<>
          <label>昵称<input required autoFocus maxLength={32} placeholder="输入昵称即可开始" value={draft.name} onChange={e=>edit({...draft,name:e.target.value})}/></label>
          <p>以下可留空。只填写愿意随旅行问题发送给助手的偏好。保存后开始新对话。</p>
          <label>常用出发城市<input maxLength={40} placeholder="例如北京" value={draft.origin} onChange={e=>edit({...draft,origin:e.target.value})}/></label>
          <div className="pair"><label>酒店星级<select value={draft.stars} onChange={e=>edit({...draft,stars:e.target.value})}><option value="">不限</option>{[5,4,3,2,1].map(n=><option key={n} value={n}>{n} 星</option>)}</select></label>
          <label>每晚上限（元）<input type="number" min="1" max="999999" placeholder="不限" value={draft.budget} onChange={e=>edit({...draft,budget:e.target.value})}/></label></div>
          <label className="direct"><input type="checkbox" checked={draft.direct} onChange={e=>edit({...draft,direct:e.target.checked})}/>机票只看直飞</label>
          <label>旅行偏好<input maxLength={100} placeholder="例如自然风光、节奏轻松" value={draft.interests} onChange={e=>edit({...draft,interests:e.target.value})}/></label>
        </>}
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          {draft.id && !remove && <button type="button" className="danger" onClick={()=>{warn('');confirmRemove(true)}}>删除用户</button>}
          <button type="button" onClick={()=>dialog.current?.close()}>取消</button>
          {remove?<button type="button" className="danger" onClick={()=>save(true)}>确认删除</button>:<button className="primary" type="submit">{draft.id?'保存偏好':'创建并进入'}</button>}
        </div>
      </form>
    </dialog>
  </div>
  return <div key={revision} className="profile-session">{children(bar,defaults(current),current.id)}</div>
}
