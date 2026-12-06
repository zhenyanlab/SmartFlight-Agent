import type {Detail,Run} from './Activity'
import './UserIntent.css'

type Data=Record<string,unknown>
const labels:Record<string,string>={
  origin:'出发地',city:'目的地',stay_nights:'住宿晚数',duration_days:'行程天数',arrival:'出发 / 抵达日',
  visit_start:'开始游览',departure:'返程 / 退房日',adults:'成人',one_way:'航程',
  stars:'酒店星级',nightly_budget:'每晚预算',currency:'住宿币种',only_5a:'景点范围',preferences:'偏好与限制'
}
function display(k:string,v:unknown){
  if(v==null||v==='')return ''
  switch(k){
    case 'stay_nights':return v+' 晚'
    case 'duration_days':return v+' 天'
    case 'adults':return v+' 人'
    case 'stars':return v?v+' 星':''
    case 'one_way':return v?'单程':'往返'
    case 'only_5a':return v?'仅国家 5A':'不限 5A'
    default:return String(v)
  }
}
const list=(v:unknown):string[]=>Array.isArray(v)?v.filter(x=>typeof x==='string'):[]
export function UserIntent({run,steps}:{run?:Run;steps:Detail[]}){
  if(!run)return <p>发一条旅行需求后，这里会列出已确认的信息和还需要补充的条件。</p>
  const raw=steps.filter(s=>s.name==='Trip'&&s.output?.validated).slice(-1)[0]?.output?.validated as Data|undefined
  const route=steps.find(s=>s.name==='Trip → Python 路由')?.output
  const merge=steps.find(s=>s.name==='intent.merge')?.output
  const previous=(merge?.previous??{}) as Data
  const resolved=(route?.resolved??merge?.retained??{}) as Data
  const confirmed=new Set(list(resolved.confirmed_fields??raw?.confirmed_fields))
  const asked=steps.find(s=>s.name==='dispatch.choose'&&s.output?.action==='ask')?.output?.question
  const prompts=[route?.clarification,asked].filter(Boolean).map(String)
  const published=steps.find(s=>s.name==='review.publish')?.output?.questions
  const questions=Array.isArray(published)?list(published):[...new Set(prompts.length?prompts:list(raw?.pending_details))]
  const stopped=raw?.stop_lookup===true
  const rows=Object.keys(labels).flatMap(k=>{
    if(k==='duration_days'&&!resolved.planning&&resolved.hotels&&!confirmed.has(k))return []
    if(k==='stay_nights'&&!resolved.hotels)return []
    if(k==='one_way'&&(!resolved.flights||!confirmed.has(k)))return []
    if(k==='only_5a'&&!confirmed.has(k))return []
    if(['currency','stars','nightly_budget'].includes(k)&&!resolved.hotels)return []
    if(k==='adults'&&!confirmed.has(k)&&!resolved.flights&&!resolved.hotels)return []
    if(resolved.pending_arrival&&['arrival','departure','visit_start'].includes(k))return []
    const value=display(k,resolved[k])
    if(!value)return []
    const before=display(k,previous[k])
    return [{k,value,before,confirmed:confirmed.has(k)&&!(k==="duration_days"&&resolved.stay_nights&&!resolved.planning)}]
  })
  const facts=rows.filter(x=>x.confirmed),other=rows.filter(x=>!x.confirmed)
  const fields=(items:typeof rows)=><dl>{items.map(({k,value,before,confirmed})=>
    <div key={k}><dt>{k==='arrival'&&resolved.hotels&&!resolved.flights?'入住日期':k==='departure'&&resolved.hotels&&!resolved.flights?'退房日期':labels[k]}</dt><dd>{value}{confirmed&&before&&<small>{before===value?'与上轮一致':'原为 '+before}</small>}</dd></div>)}</dl>
  const calls=steps.filter(s=>['POST /api/hotels','sights.search','search_flights','search_return_flights'].includes(s.name))
  return <section className="userIntent" aria-label="本轮用户意图">
    <small>本轮原话</small><blockquote>{run.question}</blockquote>
    {!raw?<p>{run.done?'本轮没有可用的意图解析结果。':'正在识别本轮需求…'}</p>:<>
      {stopped&&<p>本轮已停止查询。下方显示会话中保留的条件。</p>}
      {Boolean(raw.summary)&&<p className="intentGoal">{String(raw.summary)}</p>}
      <section className="known"><h3>已确认 <span>{facts.length}</span></h3>
        {facts.length?fields(facts):<p>{route||stopped?'暂无明确确认的条件。':'正在合并本轮条件…'}</p>}
      </section>
      {questions.length>0&&<section className="pending"><h3>待确认</h3>{questions.map(q=><p key={q}>{q}</p>)}</section>}
      {!!other.length&&<section><h3>推算、默认或未明确确认</h3>{fields(other)}</section>}
      {Boolean(merge?.profile_defaults)&&<p>个人默认偏好 · {String(merge?.profile_defaults)}</p>}
      <details><summary>实际查询参数 · {calls.length} 条记录</summary>
        {calls.length?calls.map(s=><div key={s.id}><b>{s.name}</b><pre>{JSON.stringify(s.input,null,2)}</pre></div>):<p>本轮还没有旅行查询参数。</p>}
      </details>
      <details><summary>模型解析与合并结果</summary><pre>{JSON.stringify({模型解析:raw,合并后:resolved},null,2)}</pre></details>
      <small>确认状态由模型根据对话标注。价格和景点查询结果不作为个人条件。</small>
    </>}
  </section>
}
