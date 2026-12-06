import {Directory} from './Directory'
import { useEffect, useState } from 'react'
import './Activity.css'
import {UserIntent} from './UserIntent'
import { TurnSummary } from './TurnSummary'
import { ReActPanel, describeRun } from './ReActPanel'
import type { ChatResponse } from '../types'

export type Level = 'info'|'ok'|'warn'|'error'
export type Detail = {id:string;parent?:string;start?:number;kind:string;name:string;input:Record<string,unknown>;output?:Record<string,unknown>;ms?:number}
export type Entry = {at:number; message:string; status:Level; summary?:string; detail?:Detail}
export type Run = {id:string; question?:string; events:Entry[]; done:boolean; result?:ChatResponse}
type Tool = {name:string;transport:string;description:string;parameters:string[]}
const clock = new Intl.DateTimeFormat('zh-CN',{hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})
const filters=['ReAct','调用链','模型对照','执行图','工具与参数','异常']

function JsonView({title,value}:{title:string;value:unknown}) {
  const [label,setLabel]=useState('复制')
  const text=JSON.stringify(value,null,2)
  return <div className="jsonView">
    <div className="traceTop"><b>{title}</b><button onClick={async()=>{
      try {await navigator.clipboard.writeText(text);setLabel('已复制')}
      catch {setLabel('请手动选取')}
    }}>{label}</button></div>
    <pre tabIndex={0}>{text}</pre>
  </div>
}

type Step=Detail & {status:Level;at:number}
const names:Record<string,string>={
  Trip:'识别旅行需求',RouteDays:'结合景点修订行程',IntentClassification:'判定意图',
  FlightQueryExtraction:'提取航班条件',FlightPreferenceExtraction:'提取偏好',
  recommendation:'组织推荐说明','graph.invoke':'航班工作流','chat.completed':'组装最终回复',
  intent_guardrail:'意图检查',dispatch_extractions:'分发任务',extract_query:'航班条件',
  extract_preference:'旅行偏好',join_extractions:'合并状态',search_flights:'查询航班',filter_flights:'筛选排序',
  route_after_guardrail:'意图分支',route_after_extraction:'条件分支'
}
const graph=[['intent_guardrail'],['route_after_guardrail'],['dispatch_extractions'],['extract_query','extract_preference'],['join_extractions'],['route_after_extraction'],['search_flights'],['filter_flights']]
function elapsed(d:Step,done:boolean){return d.ms===undefined?(done?'中断':'执行中'):d.ms+' ms'}
function Inspector({d,steps,pick,done}:{d:Step;steps:Step[];pick:(id:string)=>void;done:boolean}){
  const parent=steps.find(x=>x.id===d.parent)
  const children=steps.filter(x=>x.parent===d.id)
  const messages=d.input.messages as {role:string;content:unknown}[]|undefined
  const {messages:unused,output_schema,...options}=d.input
  const {content,validated,changes,writes,...rest}=d.output??{}
  const model=d.kind==='LLM'
  const changed=changes as Record<string,{before:unknown;after:unknown}>|undefined
  return <section className="inspector">
    <div className="traceTop"><h3>{names[d.name]||d.name}</h3><small>{elapsed(d,done)}</small></div>
    <code>{d.kind} / {d.name} · +{d.start??0} ms</code>
    {parent && <button className="jump" onClick={()=>pick(parent.id)}>↑ 上层 {parent.name}</button>}
    {!!children.length && <div className="children">{children.map(c=><button key={c.id} onClick={()=>pick(c.id)}>↳ {c.name}</button>)}</div>}
    {changed && <section className="diff"><h4>状态变化 · {Object.keys(changed).length} 个字段</h4>
      {Object.entries(changed).map(([key,v])=><details key={key} open={Object.keys(changed).length<3}><summary>{key}</summary>
        <div className="pair"><JsonView title="进入节点" value={v.before}/><JsonView title="写回状态" value={v.after}/></div></details>)}</section>}
    <div className="pair">
      <div>{model ? <>
        <h4>请求 · 按发送顺序</h4>
        <small>{String(d.input.model)} · {messages?.length??0} 条消息 · {d.input.native_tools_sent?'已发送原生工具列表':'未发送原生工具列表'}</small>
        {messages?.map((m,i)=><details className="msgPart" key={i} open={m.role==='user' && i===messages.length-1}>
          <summary>{i+1}　{m.role} · {m.role==='system'?'应用模板或上下文':m.role==='assistant'?'上轮结构化结果':'输入内容'}</summary>
          <JsonView title="content" value={m.content}/></details>)}
        <details><summary>模型参数及输出约束</summary><JsonView title="参数" value={options}/>
          {output_schema!=null && <JsonView title="JSON Schema" value={output_schema}/>}</details>
      </> : <JsonView title={d.kind==='参数'?'组装前':changed?'输入状态':'输入参数'} value={d.input}/>}</div>
      <div>{!d.output?<p>{done?'调用未返回':'等待返回…'}</p>:model?<><h4>响应 · 模型业务输出</h4>
        {content!==undefined && <JsonView title={d.input.native_tools_sent?"tool_calls":"message.content"} value={content}/>}
        <JsonView title="模型、结束原因与 Token" value={rest}/>
        {validated!=null && <details><summary>查看校验和默认值填充后的对象</summary><JsonView title="Pydantic" value={validated}/></details>}
      </>:<JsonView title={d.status==='error'?'调用失败':changed?'节点写入':d.kind==='参数'?'组装后':'返回结果'} value={writes??d.output}/>}</div>
    </div>
    <details><summary>查看本步完整可导出记录</summary><JsonView title="脱敏 JSON" value={d}/></details>
  </section>
}

function Workbench({run,history,suggest,tools,unavailable,intent}:{intent:boolean;run?:Run;history:Run[];suggest?:(s:string)=>void;tools:Tool[];unavailable:boolean}){
  const [technical,setTechnical]=useState(false)
  const [filter,setFilter]=useState('ReAct')
  const [selected,setSelected]=useState('')
  const [query,setQuery]=useState('')
  const entries=run?.events??[]
  const grouped=new Map<string,Step>()
  for(const e of entries)if(e.detail)grouped.set(e.detail.id,{...e.detail,status:e.status,at:grouped.get(e.detail.id)?.at??e.at})
  const steps=Array.from(grouped.values()).sort((a,b)=>(a.start??0)-(b.start??0))
  const done=!!run?.done
  const models=steps.filter(d=>d.kind==='LLM')
  const tokens=models.reduce((n,d)=>n+Number((d.output?.usage as {total_tokens?:number})?.total_tokens??0),0)
  const total=Math.max(1,...steps.map(d=>(d.start??0)+(d.ms??0)))
  const nodes=steps.filter(d=>d.kind==='节点'||d.kind==='分支')
  const route=steps.find(d=>d.name==='Trip → Python 路由')
  const routes=route?.output?.routes as {tool:string;selected:boolean;rule:string}[]|undefined
  const plain=entries.filter(e=>!e.detail)
  const visible=steps.filter(d=>(filter==='模型对照'?d.kind==='LLM':filter==='执行图'?nodes.includes(d):
    filter==='工具与参数'?['参数','MCP','HTTP','Python','名录','LangGraph'].includes(d.kind):
    filter==='异常'?d.status==='error':true)&&
    (!query||[d.name,d.kind,names[d.name],JSON.stringify(d.input),JSON.stringify(d.output)].join(' ').toLowerCase().includes(query.toLowerCase())))
  const chosen=steps.find(d=>d.id===selected)??visible[0]
  function pick(id:string){
    setSelected(id)
    requestAnimationFrame(()=>{const target=document.querySelector<HTMLElement>('.inspector')
      if(target&&(!target.closest('.wideTrace')||window.innerWidth<960))target.scrollIntoView({block:'nearest'})})
  }
  function download(){
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([JSON.stringify({tools,steps,react:describeRun(run&&{
      ...run,result:steps.find(s=>s.name==='chat.completed')?.output?.response as ChatResponse|undefined
    },steps)},null,2)],{type:'application/json'}))
    a.download='SmartFlight-'+run?.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)
  }
  const depth=(d:Step)=>{let n=0,p=d.parent;while(p&&n<5){n++;p=grouped.get(p)?.parent}return n}
  if(intent)return <UserIntent run={run} steps={steps}/>
  if(!technical)return <TurnSummary run={run} history={history} previous={history[history.length-1]} steps={steps} suggest={suggest} more={()=>setTechnical(true)}/>
  return <>
    <button onClick={()=>setTechnical(false)}>← 返回本轮复盘</button>
    <div className="metrics"><div><b>{steps.length}</b>执行步骤</div><div><b>{models.length}</b>模型调用</div><div><b>{tokens.toLocaleString()}</b>已报告 Token</div><div><b>{(total/1000).toFixed(2)}s</b>调用跨度</div></div>
    <div className="traceFilters">{filters.map(f=><button key={f} aria-pressed={filter===f} onClick={()=>{setFilter(f);setSelected('');setQuery('')}}>{f}</button>)}</div>
    {filter==='ReAct'?<ReActPanel run={run} steps={steps} inspect={id=>{setFilter('调用链');setQuery('');pick(id)}}/>:
    <div className="bench"><section className="navigator">
      {filter==='工具与参数'&&<>
        <h3>路由条件</h3>
        {routes?.map(r=><div className="rule" key={r.tool}><b>{r.tool}</b> · {r.selected?'进入候选':'条件不满足'}<br/>{r.rule}</div>)}
        {!routes&&<p>本轮暂无旅行路由记录。</p>}
        <h3>项目工具 · {tools.length}</h3>
        {unavailable&&<p>目录读取失败</p>}
        {tools.map(t=>{const hits=steps.filter(d=>d.name===t.name&&d.kind===t.transport)
          return <details key={t.name}><summary>{t.name} · {hits.length?'调用 '+hits.length+' 次':'未观察到调用'}</summary>
            <p>{t.transport} · {t.description}</p><code>{t.parameters.join(', ')}</code>
            {hits.map((h,i)=><button className="jump" key={h.id} onClick={()=>pick(h.id)}>查看调用 {i+1}</button>)}</details>})}
        <small>清单表示项目配置。实际 MCP 声明见航班请求的 tools/list。机票、酒店和景点每次重新查询，参数不足时先补充条件。</small>
      </>}
      {filter==='执行图'?<>
        <h3>LangGraph · 航班子图</h3>
        <p>{nodes.length?'点击已运行节点查看状态变化。两列表示并行分支。':'本轮尚未进入航班子图。灰色节点没有执行记录。'}</p>
        <div className="flow">{graph.map((row,i)=><div className="layer" key={i}>{row.map(name=>{
          const d=nodes.find(x=>x.name===name)
          return <button key={name} disabled={!d} className={d?.status} aria-pressed={!!d&&d.id===chosen?.id} onClick={()=>d&&pick(d.id)}>
            <b>{names[name]}</b><code>{name}</code>{d?elapsed(d,done):done?'未执行':'未观察到'} {String(d?.output?.next??'')}</button>
        })}</div>)}</div>
        <small>酒店和景点由 Python 调度，可在调用链查看。</small>
      </>:<>
        <input className="findStep" placeholder="搜索步骤、参数名或返回值" aria-label="搜索执行记录" value={query} onChange={e=>{setSelected('');setQuery(e.target.value)}}/>
        {!visible.length&&<p>{!run?'在左侧发送旅行需求，执行记录会实时出现。':'没有匹配的调用。'}</p>}
        {visible.map(d=><button className={'stepRow '+d.status} key={d.id} aria-pressed={chosen?.id===d.id} onClick={()=>pick(d.id)} style={{paddingLeft:10+(filter==='调用链'?depth(d)*12:0)}}>
          <span className="traceTop"><small>{d.kind} · +{d.start??0} ms</small><small>{d.status==='error'?'失败 · ':''}{elapsed(d,done)}</small></span>
          <b>{depth(d)&&filter==='调用链'?'↳ ':''}{names[d.name]??d.name}</b>
          {names[d.name]&&<code>{d.name}</code>}
          <span className="rail"><i style={{left:(d.start??0)/total*100+'%',width:(d.ms??0)/total*100+'%'}}/></span>
        </button>)}
      </>}
      {plain.filter(e=>['warn','error'].includes(e.status)).map((e,i)=><p key={i} className="traceWarning">{e.message}</p>)}
      {run&&<details><summary>进度与决策摘要</summary>{plain.map((e,i)=><p key={i}><time>{clock.format(e.at)}</time>　{e.summary||e.message}</p>)}</details>}
    </section>
    {chosen&&<Inspector key={chosen.id} d={chosen} steps={steps} pick={pick} done={done}/>}
    </div>}
    <div className="traceFoot"><button disabled={!steps.length} onClick={download}>导出本轮 JSON</button>
    <small>只保留在当前页。应用消息与结果经过脱敏和长度限制，导出前请核对个人行程信息。未包含私有推理或认证头。</small></div>
  </>
}

export function Activity({profile,directory,enable,runs,selected,choose,suggest}:{profile:string;directory:string;enable:(key:string)=>void;runs:Run[];selected:string;choose:(id:string)=>void;suggest?:(s:string)=>void}) {
  const [open,setOpen]=useState(false)
  const [wide,setWide]=useState(false)
  const [tab,setTab]=useState(0)
  const tabs=['本轮复盘','用户意图','工作目录']
  const ids=['reviewTab','intentTab','directoryTab']
  const [tools,setTools]=useState<Tool[]>([])
  const [unavailable,setUnavailable]=useState(false)
  useEffect(()=>{
    fetch((import.meta.env.VITE_API_URL||'')+'/api/tools').then(r=>r.json()).then(v=>setTools(v.tools)).catch(()=>setUnavailable(true))
  },[])
  useEffect(()=>{
    if(!wide)return
    const leave=(e:KeyboardEvent)=>{if(e.key==='Escape')setWide(false)}
    document.addEventListener('keydown',leave)
    return ()=>document.removeEventListener('keydown',leave)
  },[wide])
  const run=runs.find(r=>r.id===selected)??runs[runs.length-1]
  const entries=run?.events??[]
  const state=!run?'等待提问':!run.done?'处理中':entries.some(e=>e.status==='error')?'有失败':entries.some(e=>e.status==='warn')?'有提示':'已完成'
  return <aside className={'trace '+(open?'expanded ':'')+(wide?'wideTrace':'')} aria-label="调用检查器">
    <button className="traceToggle" aria-expanded={open} onClick={()=>{setOpen(!open);setWide(false)}}>{tabs[tab]} · {state} {open?'收起 ↑':'展开 ↓'}</button>
    <div id="traceBody">
      <div className="traceTop"><h2>本轮分析</h2><small>{!run?"等待提问":run.done?"已结束":"执行中"}</small><button onClick={()=>setWide(!wide)}>{wide?'返回侧栏':'全屏查看'}</button></div>
      {!!runs.length&&<select aria-label="查看对话轮次" value={run?.id} onChange={e=>choose(e.target.value)}>
        {runs.map((r,i)=><option key={r.id} value={r.id}>第 {i+1} 轮　{r.question?.slice(0,24)||clock.format(r.events[0].at)}</option>)}
      </select>}
      <div className="intentTabs" role="tablist" aria-label="本轮分析" onKeyDown={e=>{
        if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
          e.preventDefault()
          const next=(tab+(e.key==='ArrowRight'?1:tabs.length-1))%tabs.length
          setTab(next)
          e.currentTarget.querySelectorAll('button')[Number(next)]?.focus()
        }
      }}>
        {tabs.map((title,i)=><button key={ids[i]} role="tab" id={ids[i]} aria-controls="turnPanel" aria-selected={tab===i} tabIndex={tab===i?0:-1} onClick={()=>setTab(i)}>{title}</button>)}
      </div>
      <div id="turnPanel" role="tabpanel" aria-labelledby={ids[tab]}>
      <div hidden={tab!==2}><Directory profile={profile} active={directory} enable={enable} turn={runs.filter(r=>r.done).length} route={run?.result?.itinerary} insert={suggest}/></div>
      {tab!==2&&<Workbench intent={tab===1} key={run?.id} run={run} history={run?runs.slice(0,runs.indexOf(run)):[]} suggest={run===runs[runs.length-1]?suggest:undefined} tools={tools} unavailable={unavailable}/>}
      </div>
    </div>
  </aside>
}
