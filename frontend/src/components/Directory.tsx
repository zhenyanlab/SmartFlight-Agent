import {useEffect,useState} from 'react'
import './Directory.css'

type Folder={key:string;date:string}
type Listing={path:string;files:string[]}
type Props={profile:string;active:string;enable:(key:string)=>void;turn:number;route?:string[];insert?:(text:string)=>void}
async function request<T>(key:string,action:string,args:Record<string,string>={}):Promise<T>{
  const response=await fetch((import.meta.env.VITE_API_URL||'')+'/api/workspace/'+action,{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({workspace_key:key,...args})
  })
  const data=await response.json()
  if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'目录操作失败')
  return data
}
function label(name:string){
  const kind=name.endsWith('-conditions.md')?'确认条件':name.endsWith('-note.md')?'笔记':'行程'
  const date=new Date(Date.UTC(+name.slice(0,4),+name.slice(4,6)-1,+name.slice(6,8),+name.slice(9,11),+name.slice(11,13),+name.slice(13,15)))
  return kind+' · '+date.toLocaleString()
}
export function Directory({profile,active,enable,turn,route,insert}:Props){
  const index='smartflight.folders.v1.'+(profile||'guest')
  const history=():Folder[]=>JSON.parse(localStorage.getItem(index)||'[]')
  const [past,setPast]=useState<Folder[]>(()=>{try{return history()}catch{return []}})
  const [older,select]=useState('')
  const key=older||active
  const [list,setList]=useState<Listing>()
  const [name,pick]=useState('')
  const [content,show]=useState('')
  const [note,edit]=useState('')
  const [error,warn]=useState('')
  const [busy,wait]=useState(false)
  const [revision,refresh]=useState(0)
  useEffect(()=>{
    let live=true
    setList(undefined);warn('');show('')
    if(key)request<Listing>(key,'list').then(data=>{
      if(live){setList(data);pick(data.files[0]||'')}
    }).catch(()=>{if(live)warn('无法打开本地目录，请检查服务和目录权限。')})
    return ()=>{live=false}
  },[key,turn,revision])
  useEffect(()=>{
    let live=true
    show('')
    if(list&&name)request<{content:string}>(key,'read',{name}).then(data=>{
      if(live)show(data.content)
    }).catch(()=>{if(live)warn('文件不可读，请刷新目录。')})
    return ()=>{live=false}
  },[key,name,list])
  async function create(){
    wait(true);warn('')
    try{
      const id=crypto.randomUUID()
      await request(id,'list')
      const rows=[{key:id,date:new Date().toLocaleString()},...history()]
      localStorage.setItem(index,JSON.stringify(rows))
      setPast(rows);enable(id)
    }catch{warn('未能开启目录。请检查本地服务、浏览器存储和安全连接。')}
    finally{wait(false)}
  }
  async function save(kind:string,text:string){
    wait(true);warn('')
    try{
      await request(active,'save',{kind,content:text})
      if(kind==='note')edit('')
      refresh(n=>n+1)
    }catch{warn('保存失败，请检查目录权限和文件长度。')}
    finally{wait(false)}
  }
  return <section className="localDir">
    <select aria-label="选择工作目录" disabled={busy} value={older} onChange={e=>{select(e.target.value);setList(undefined);show('')}}>
      <option value="">当前对话</option>
      {past.filter(p=>p.key!==active).map(p=><option key={p.key} value={p.key}>历史 · {p.date}</option>)}
    </select>
    {!key?<><h3>为这次旅行建一个目录</h3>
      <p>开启后，从下一条消息起，每次成功解析都会在服务所在电脑保存一份确认条件。笔记和行程由你手动保存。</p>
      <button disabled={busy} onClick={create}>开启本地工作目录</button></>:<>
      <div className="traceTop"><strong>{older?'历史目录 · 只读':'当前目录 · 自动保存确认条件'}</strong><button onClick={()=>refresh(n=>n+1)}>刷新</button></div>
      {list&&<><details><summary>查看本地路径</summary><code>{list.path}</code></details>
      {!older&&<>
        {!!route?.length&&<button disabled={busy} onClick={()=>save('itinerary',route.join('\n\n'))}>保存所选轮次的行程</button>}
        <textarea aria-label="旅行笔记" placeholder="记录同行要求、待办或想法" maxLength={16000} value={note} onChange={e=>edit(e.target.value)} disabled={busy}/>
        <button disabled={busy||!note.trim()} onClick={()=>save('note',note)}>另存为新笔记</button>
      </>}
      <h3>文件 · {list.files.length}</h3>
      {!list.files.length?<p>目录还是空的。</p>:<>
        <select aria-label="预览文件" value={name} onChange={e=>{show('');warn('');pick(e.target.value)}}>
          {list.files.map(n=><option key={n} value={n}>{label(n)}</option>)}
        </select>
        {content&&<><pre>{content}</pre>
          {!name.endsWith('-itinerary.md')&&<button disabled={!insert} onClick={()=>insert?.(content)}>填入聊天框</button>}
          <a download={name} href={'data:text/plain;charset=utf-8,'+encodeURIComponent(content)}>下载文件</a>
        </>}
      </>}</>}
    </>}
    {error&&<p role="alert">{error}</p>}
    <small>文件不会自动发给模型。填入后可编辑，点击发送才生效。机票、酒店和景点每轮重新查。请勿写入密钥。历史入口仅保存在当前浏览器，清除浏览器数据后磁盘文件仍在。</small>
  </section>
}
