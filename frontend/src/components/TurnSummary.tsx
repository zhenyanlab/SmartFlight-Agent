import {TaskReview,taskReport} from './TaskReview'
import type {Detail,Level,Run} from './Activity'
import {describeRun} from './ReActPanel'
import './TurnSummary.css'

type Step=Detail & {status:Level;at:number}
type Audit={status:'consistent'|'uncertain'|'conflict';route:string;decisions:string[];finding:string;next_action:string}
type Props={run?:Run;previous?:Run;history:Run[];steps:Step[];suggest?:(text:string)=>void;more:()=>void}
const brief=(s:string,n=92)=>s.length>n?s.slice(0,n)+'…':s
function place(run:Run){
  return run.result?.attractions?.place?.trim()
}
function comparison(old:Run|undefined,run:Run){
  if(!old?.result||!run.result)return ''
  if(!place(run)||place(old)!==place(run))return '两轮缺少相同的目的地依据，暂不评价优劣。'
  const before=old.result.itinerary||[],after=run.result.itinerary||[]
  if(!before.length&&after.length)return '上轮没有逐日路线，本轮已给出 '+after.length+' 天安排。'
  if(!after.length)return before.length?'上轮有路线，本轮没有返回路线。请结合本轮要求判断。':'两轮都没有逐日路线可比较。'
  return before.join('')===after.join('')?'两轮路线文字相同。':'路线文字有变化，具体取舍以本轮模型复核为准。'
}
export function TurnSummary({run,previous,steps,suggest,more}:Props){
  if(!run)return <section className="recap"><p>发一条旅行需求，这里会显示计划、执行、结果和复盘。</p><button onClick={more}>查看技术详情</button></section>
  const r=run.result
  const view=describeRun(run,steps)
  const route=steps.find(s=>s.name==='Trip → Python 路由')
  const info=route?.output?.resolved as Record<string,unknown>|undefined
  const visit=steps.filter(s=>s.name==='visit.invoke').slice(-1)[0]?.output
  const ask=[route?.output?.clarification,steps.find(s=>s.name==='dispatch.choose'&&s.output?.action==='ask')?.output?.question,visit?.question].filter(Boolean).join(' ')
  const paused=Boolean(info?.pending_arrival)
  const days=r?.itinerary||[],hotels=r?.hotels||[],flights=r?.flights||[]
  const city=String(info?.city||place(run)||'')
  const has=(name:string)=>steps.some(s=>s.name===name)
  const proposal=steps.find(s=>s.name==='VisitPlan')
  const draft=proposal?.output?.validated as {priority?:string;tradeoff?:string;steps?:string[];anchors?:string[]}|undefined
  const audits=steps.filter(s=>s.name==='VisitReview'&&s.output?.validated).map(s=>s.output!.validated as Audit)
  const latest=audits[audits.length-1]
  const reviewing=steps.some(s=>s.name==='VisitReview'&&s.ms===undefined)
  const repaired=steps.filter(s=>s.name==='RouteDays').length>1
  const reviewFailed=steps.some(s=>s.name==='VisitReview'&&s.status==='error')
  const audit=reviewFailed||reviewing?undefined:latest
  const planned=draft?.steps?.filter(Boolean)??[]
  const stopped=run.events.some(e=>e.message.includes('用户已拒绝继续查询'))
  const routes=(route?.output?.routes??[]) as {tool:string;selected:boolean}[]
  const selected=(tool:string)=>routes.some(x=>x.tool===tool&&x.selected)
  const dates=[info?.arrival,info?.departure].filter(Boolean).join(' 至 ')
  const direct=[
    selected('flight.search')&&'核对'+[info?.origin,city].filter(Boolean).join('到')+'的航班条件'+(dates?'，按 '+dates+' 查票':'，缺少必要条件时先询问')+'。',
    selected('POST /api/hotels')&&'按 '+dates+' 查'+city+'住宿'+(info?.stars?'，只看'+info.stars+'星':'')+(info?.nightly_budget?'，每晚不超过 '+info.nightly_budget+' '+info.currency:'')+'。',
    selected('sights.search')&&!route?.input.days&&('在文旅部名录中匹配'+city+'，列出评定年份和来源。'+(route?.input.only_5a?'':'另列附近普通景点。'))
  ].filter(Boolean)
  const waiting=!paused&&!!route?.input.days&&!!city&&!planned.length
  const lines=[...(route?.output?.clarification?['需补充条件。'+route.output.clarification]:[]),...planned,...direct,
    ...(waiting?[proposal?.status==='error'?'查询计划生成失败，本轮直接依据景点结果编排。':run.done?'没有收到查询计划。':'正在确定查询来源和筛选条件。']:[])]
  const plan=(draft?.priority?draft.priority+'\n':'')+(stopped?'停止本轮查询。':lines.length?lines.map((x,i)=>lines.length>1?(i+1)+'. '+x:x).join('\n'):
    run.done?'本轮没有可核对的计划记录。':'正在识别目的地和你的要求。')+(draft?.tradeoff?'\n筛选规则 · '+draft.tradeoff:'')
  const actions=[has('Trip')?'解析需求':'',planned.length?'制定查询计划':'',has('文旅部 POST /scenicspot')?'查文旅部名录':'',has('Nominatim /search')?'定位目的地':'',has('Wikipedia geosearch')?'查周边景点':'',has('POST /api/hotels')?'查房价':'',steps.some(s=>s.kind==='MCP'&&s.name.includes('search'))?'查航班':'',has('RouteDays')?'根据景点编排路线':''].filter(Boolean)
  const names=(rows:{name:string}[])=>rows.slice(0,3).map(x=>x.name).join('、')
  const places=r?.attractions
  const sources=places?[
    has('文旅部 POST /scenicspot')&&places.official.length?'文旅部名录匹配 '+places.total+' 项，包括'+names(places.official)+'。':'',
    has('Wikipedia geosearch')&&places.nearby.length?'Wikipedia 返回 '+places.nearby.length+' 条附近记录，如'+names(places.nearby)+'。':'',
    steps.some(s=>s.name==='dispatch.observe'&&s.output?.tool==='expand')&&places.extra?'关键词补查返回 '+places.extra.length+' 项。':'',
    places.note&&!places.official.length&&!places.nearby.length?places.note:'',
  ].filter(Boolean):[]
  const retryNames=[...new Set(view.retries.filter(x=>x.includes('由服务端重试')).map(x=>x.split('暂时失败')[0]))]
  const liveAction=reviewing?'正在逐项核对路线和你的限制。':repaired&&!run.done?'发现冲突，正在重排。':has('RouteDays')&&!run.done?'正在根据候选地点编排路线。':''
  const execution=paused?'等待确认日期，本轮没有调用供应商接口。':(sources.length?sources.join('\n')+(hotels.length?'\n取得 '+hotels.length+' 份房价。':'')+(flights.length?'取得 '+flights.length+' 个航班方案。':''):liveAction||(actions.join('、')||(stopped?'已停止':run.done?'没有观察到旅行查询':'等待执行')))+(retryNames.length?'\n'+retryNames.join('、')+'触发自动重试。':'')
  const results=[days.length?days.length+' 天路线':'',hotels.length?hotels.length+' 家酒店':'',flights.length?flights.length+' 个航班方案':'',r?.attractions?.total?r.attractions.total+' 处官方 5A 匹配':'',r?.attractions?.nearby?.length?r.attractions.nearby.length+' 处附近景点':''].filter(Boolean)
  const result=r?[results.join(' · '),days.length?brief(days[0].replace(/\s+/g,' '),72):'',r.reply&&r.reply!==ask?brief(r.reply,70):'',!results.length&&!r.reply?brief(r.hotel_summary||r.attractions?.note||r.overview||'没有可见答复。'):ask&&!results.length?'正在等你补充条件。':''].filter(Boolean).join('\n'):run.done?'没有收到完整回复。':'正在等待结果。'
  const checks=view.stages[4].rows
  const issues=[...new Set([...checks.filter(x=>x.tone==='error').map(x=>x.note||x.label),...view.stages[3].rows.filter(x=>x.tone==='error').map(x=>x.note||x.label)])]
  const reflection=!run.done?'等本轮完成后再核对。':stopped?'已停止查询。':issues.length?brief(issues.join('。'),110):checks.length?checks.map(x=>x.label+' '+x.state).join(' · '):'未收到模型复核。'
  const fallbackNext=''
  const suggestions=(steps.find(s=>s.name==='review.publish')?.output?.reviews??[]) as {next_action?:string}[]
  const next=ask||suggestions.find(x=>x.next_action)?.next_action||run.done&&audit?.next_action||(run.done&&selected('flight.search')&&!flights.length?'保留其他条件，重新查询航班。如果仍没有方案，请说明是接口异常、缺少条件，还是没有匹配结果。':fallbackNext)
  const previousAudit=previous?.events.filter(e=>e.detail?.name==='VisitReview'&&e.detail.output?.validated).pop()?.detail?.output?.validated as Audit|undefined
  const change=paused?'本轮只确认抵达和游览日期，未重新选点。':previousAudit&&audit&&place(run)&&place(previous!)===place(run)?
    (previousAudit.route===audit.route?'主要路线未变。':'上轮 · '+previousAudit.route+'\n本轮 · '+audit.route+'\n')+
    (audit.status==='conflict'?'本轮仍有冲突。':audit.status==='uncertain'?'仍有条件待核实，不能确认全面改进。':previousAudit.status==='conflict'?'上轮存在冲突，本轮复核未发现同类问题。':'本轮未发现明确冲突，是否更合适还取决于你的偏好。'):
    comparison(previous,run)
  const verdict=audit?({consistent:'未发现明确冲突',uncertain:'仍需核实',conflict:'存在冲突'}[audit.status]+' · '+audit.finding):''
  const adjustment=repaired?'首次发现 · '+audits[0]?.finding+'\n已发起一次重排。\n':''
  const incomplete=[
    selected('flight.search')&&!flights.length?'航班未返回方案。'+brief(r?.reply||'',90):'',
    selected('POST /api/hotels')&&!hotels.length?'住宿未返回报价。'+brief(r?.hotel_summary||'',90):'',
    selected('sights.search')&&places&&!places.official.length&&!places.nearby.length&&!places.extra?.length?'景点没有可展示的条目。'+(places.note||''):''
  ].filter(Boolean)
  const finalReview=ask?'等待答复。'+ask:reviewFailed?adjustment+'路线复核失败，不能确认满足要求。':audit?adjustment+verdict:reflection
  const outcome=ask&&!days.length?'等待补充条件。'+(flights.length||hotels.length?results.join(' · '):''):audit&&r?(days.length?audit.route:'未发布路线，仍有冲突。')+
    ([hotels.length?hotels.length+' 份酒店报价，预订状态待确认。':r.hotel_summary,flights.length?flights.length+' 个航班方案。':'',r.reply].filter(Boolean).map(x=>'\n'+brief(x,80)).join('')):result
  const labels:Record<string,string>={ReAct:'选择下一步','todos.publish':'更新任务清单',Trip:'解析本轮要求',TripPlan:'制定全局计划','plan.publish':'确认任务与分支',TripReflection:'逐项反思','review.publish':'汇总复核','trip.invoke':'统一调度','flight.search':'航班流程','POST /api/hotels':'查询酒店','visit.invoke':'景点决策',Screening:'逐项筛选','Wikipedia keyword':'关键词补查',VisitPlan:'制定查询计划','文旅部 POST /scenicspot':'查询文旅部名录','Nominatim /search':'定位查询中心','Wikipedia geosearch':'检索附近条目',RouteDays:'按名单编排行程',VisitReview:'对照要求复核'}
  const timeline=steps.filter(s=>Object.prototype.hasOwnProperty.call(labels,s.name)).map((s,i)=>
    (i+1)+'. '+labels[s.name]+' · '+(s.status==='error'?'失败':s.ms!=null?s.ms+' ms':run.done?'未记录耗时':'等待返回'))
  // Use the actual structured stop keys. Do not infer visits or aliases from prose.
  const stops=days.length&&Array.isArray(visit?.scheduled)?visit.scheduled as string[]:[]
  const evidence=places?[...new Set(stops)].map(name=>{
    const sources=[places.official.some(x=>x.name===name)&&'官方名录',
      places.nearby.some(x=>x.name===name)&&'附近检索',
      places.extra?.some(x=>x.name===name)&&'关键词检索'].filter(Boolean)
    return name+' · '+(sources.join('、')||'未记录来源')
  }):[]
  const details=[...timeline,...evidence].join('\n')
  const screening=steps.filter(s=>s.name==='Screening'&&s.output?.validated).slice(-1).flatMap(s=>{
    const choices=(s.output!.validated as {choices?:{name:string;decision:string;reason:string}[]}).choices||[]
    return choices.map(x=>(x.decision==='keep'?'保留':x.decision==='exclude'?'排除':'证据不足，暂不安排')+' · '+x.name+' · '+x.reason)
  }).join('\n')
  const report=taskReport(steps,run.done)
  const blocks=[['计划',plan],['执行',execution],...(screening?[['筛选',screening]]:[]),...(audit?[['取舍复核',audit.decisions.join('\n')]]:[]),['结果',outcome],['复盘',[...(run.done?incomplete:[]),finalReview].filter(Boolean).join('\n')]]
  const visible=(report.planManaged||report.rows.length)?blocks.filter(([name])=>name!=='计划'&&name!=='复盘'&&name!=='取舍复核')
    .map(([name,text])=>name==='执行'?['依据',sources.join('\n')||'可展开核对实际调用。']: [name,text]):blocks
  function save(){
    const text=['本轮提问',run?.question,report.text,...visible.flat(),...(audit?[audit.decisions.join("\n"),finalReview]:[]),details,change?'与上轮相比\n'+change:'',next?'下次建议\n'+next:'','根据本轮页面记录整理，未写入长期记忆。'].filter(Boolean).join('\n\n')
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}))
    a.download='SmartFlight-本轮复盘.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  }
  return <section className="recap" aria-label="本轮摘要">
    <blockquote>{brief(run.question||'',120)}</blockquote>
    <TaskReview steps={steps} done={run.done}/>
    {visible.map(([name,text],i)=>name==='筛选'?<details key={name}><summary>查看逐项筛选依据</summary><p>{text}</p></details>:<section key={name} className={name==='复盘'&&(reviewFailed||incomplete.length||issues.length||(audit?audit.status!=='consistent':false))?'attention':''}><h3>{name}</h3><div><p>{text}</p>{(name==='执行'||name==='依据')&&details&&<details><summary>展开调用顺序{evidence.length?'和逐站来源':''}</summary><p>{details}</p></details>}{i===0&&!report.rows.length&&planned.length>0&&<small>此时尚未选点。</small>}</div></section>)}
    {report.rows.length>0&&audit&&<details><summary>查看路线取舍与冲突检查</summary><p>{audit.decisions.join('\n')+'\n'+finalReview}</p></details>}
    {change&&<section className="change"><h3>和上轮相比</h3><p>{change}</p></section>}
    {next&&<section className="next"><h3>下次怎么改</h3><p>{ask?'回复上面的追问后继续，已确认的条件会保留。':next}</p>
      {!ask&&suggest&&<button onClick={()=>suggest(next)}>填入下一条消息</button>}</section>}
    <small>{audit?'模型对照本轮资料复核，未独立验证地理边界。':''}建议发送后才生效，不会自动写入个人偏好。</small>
    <footer><button onClick={more}>查看技术详情</button><button onClick={save}>保存本轮复盘</button></footer>
  </section>
}
