import {TaskReview} from './TaskReview'
import { useState } from 'react'
import type { Detail, Level, Run } from './Activity'
import './ReActPanel.css'

type Step=Detail & {status:Level;at:number}
type Row={label:string;state:string;tone:Level;id?:string;note?:string}
type Route={tool:string;selected:boolean;rule:string}
const titles:Record<string,string>={
  'graph.invoke':'处理航班需求','sights.search':'查询景点','POST /api/hotels':'查询酒店',
  TripPlan:'制定全局计划',TripReflection:'逐项反思',VisitReview:'核对路线与用户限制',VisitPlan:'制定查询计划',RouteDays:'结合景点编排行程',Trip:'解析旅行需求',search_flights:'查询航班',
  search_return_flights:'匹配返程',resolve_booking_urls:'获取预订链接',
  'Nominatim /search':'定位城市','Wikipedia geosearch':'查询附近景点',
  '文旅部 POST /scenicspot':'读取文旅部名录',recommendation:'生成推荐说明',
  IntentClassification:'识别意图',FlightQueryExtraction:'提取航线',FlightPreferenceExtraction:'提取航班偏好',
  route_after_guardrail:'意图检查后',route_after_extraction:'提取条件后',
  dispatch_extractions:'提取查询条件',end:'结束航班流程'
}
const title=(name:string)=>titles[name]??name
const array=(x:unknown):unknown[]=>Array.isArray(x)?x:[]
const string=(x:unknown)=>typeof x==='string'?x:''
const stages=['执行计划','决策依据','执行动作','观察结果','反思与检查','最终总结']
const english=['PLAN','REASON','ACT','OBSERVE','REFLECT','SUMMARY']
const empty=['等待生成计划','暂无决策记录','暂无调用','暂无返回','等待结果','等待本轮回复']
const ended=['没有收到计划事件','没有收到决策事件','没有观察到外部调用','没有可展示的返回','没有可检查的结果','没有收到最终回复']

export function describeRun(run:Run|undefined,steps:Step[]){
  const groups:Row[][]=stages.map(()=>[])
  const [plan,reason,act,observe,reflect,summary]=groups
  const route=steps.find(s=>s.name==='Trip → Python 路由')
  const output=route?.output
  const resolved=(output?.resolved??{}) as Record<string,unknown>
  const routes=array(output?.routes) as Route[]
  const question=string(output?.clarification)
  const result=run?.result
  const done=!!run?.done
  const requests=steps.filter(s=>['HTTP','MCP'].includes(s.kind)&&s.name!=='five_a'&&s.name!=='tools/list')
  const models=steps.filter(s=>s.kind==='LLM')
  const retries=(run?.events??[]).filter(e=>!e.detail&&/由服务端重试|已自动重试|本轮停止重试|次重试已收到/.test(e.message))
  const stopped=run?.events.some(e=>e.message.includes('用户已拒绝继续查询'))
  const calls=steps.filter(s=>requests.includes(s)||models.includes(s))
  const fields=[['origin','出发'],['city','目的地'],['arrival','开始'],['departure','结束'],['adults','人数'],['duration_days','天数'],['stars','酒店星级'],['nightly_budget','每晚上限'],['preferences','偏好']]
  const destination=string(resolved.city)
  const dates=[resolved.arrival,resolved.departure].filter(Boolean).join(' 至 ')
  const actions:Record<string,string>={
    'graph.invoke':[resolved.origin,destination].filter(Boolean).join(' → ')+(dates?' · '+dates:'')+' · 核对航班条件后查票',
    'sights.search':(destination||'目的地')+(route?.input.only_5a?' · 只查文旅部 5A 名录':' · 按需求选择名录、附近或关键词检索'),
    'POST /api/hotels':[destination,dates,resolved.stars?resolved.stars+' 星':'',resolved.nightly_budget?'每晚最多 '+resolved.nightly_budget+' '+resolved.currency:''].filter(Boolean).join(' · ')||'补齐住宿城市和日期后查价',
    RouteDays:'取得景点后，按行程天数安排每日路线'
  }
  const conditions=fields.filter(([k])=>k!=='adults'||route?.input.hotels||route?.input.flights).flatMap(([k,label])=>resolved[k]?[label+' '+String(resolved[k])+(k==='nightly_budget'?' '+String(resolved.currency??''):'')]:[])
  if(stopped)plan.push({label:'停止本轮查询',state:'已停止',tone:'ok'})
  if(question)plan.push({label:'补充或确认条件',state:'待回答',tone:'warn',note:question,id:route?.id})
  const wanted:Record<string,boolean>={'graph.invoke':!!route?.input.flights,'sights.search':!!route?.input.sights,'POST /api/hotels':!!route?.input.hotels,RouteDays:!!route?.input.days}
  for(const r of routes){
    if(!r.selected&&!wanted[r.tool])continue
    const hits=steps.filter(s=>s.name===r.tool)
    const last=hits[hits.length-1]
    const state=!r.selected?'待补条件':!last?(done?'未执行':'已计划'):last.ms==null?(done?'中断':'执行中'):last.status==='error'?'调用失败':'已返回'
    plan.push({label:title(r.tool),state,tone:state==='调用失败'?'error':['未执行','中断','待补条件'].includes(state)?'warn':'info',note:actions[r.tool]||r.rule,id:route?.id})
  }
  if(plan.length&&!stopped)plan.push({label:'汇总结果与待确认项',state:result?'已返回':done?'中断':'待汇总',tone:result?'ok':done?'error':'info'})
  if(!plan.length&&models.length&&!done)plan.push({label:'识别需求，确定要查询的项目',state:'处理中',tone:'info',id:models[0].id})
  if(output)reason.push({label:'按本轮解析条件选择服务',state:'路由',tone:'info',note:conditions.join(' · ')||'未提取到可展示的旅行条件',id:route?.id})
  for(const s of steps.filter(s=>s.kind==='分支'&&s.output?.next)){
    reason.push({label:title(s.name),state:'分支',tone:'info',note:'下一步 · '+title(string(s.output?.next)),id:s.id})
  }
  for(const s of calls){
    const state=s.ms==null?(done?'中断':'执行中'):s.status==='error'?'失败':'已返回'
    const count=s.output?.count
    const note=[s.kind,s.name,s.input.pageNum?'第 '+s.input.pageNum+' 页':'',s.ms==null?'':s.ms+' ms',typeof count==='number'?count+' 项':'',string(s.output?.error)].filter(Boolean).join(' · ')
    act.push({label:title(s.name),state,tone:s.ms==null?(done?'warn':'info'):s.status,id:s.id,note})
  }
  const problems=(run?.events??[]).filter(e=>!e.detail&&['warn','error'].includes(e.status)&&!retries.includes(e))
  for(const e of problems)if(!observe.some(r=>r.note===e.message))observe.push({label:'执行提示',state:e.status==='error'?'异常':'注意',tone:e.status,note:e.message})
  if(result){
    const hotels=Array.isArray(result.hotels)?result.hotels:[],flights=Array.isArray(result.flights)?result.flights:[],days=Array.isArray(result.itinerary)?result.itinerary:[],places=result.attractions
    const final=steps.find(s=>s.name==='chat.completed')
    const findings:string[]=[]
    function found(label:string,count:number,unit:string,note=''){
      observe.push({label,state:count+unit,tone:count?'ok':'warn',note,id:final?.id})
      findings.push(label+' '+count+unit)
    }
    if(flights.length||requests.some(s=>s.kind==='MCP'&&s.name.includes('search')))found('航班',flights.length,' 个方案',result.reply)
    if(result.hotel_summary||hotels.length)found('住宿',hotels.length,' 家',result.hotel_summary)
    if(places){
      found('官方 5A',places.total,' 项',places.note)
      if(!route?.input.only_5a)found('附近景点',places.nearby?.length??0,' 项')
    }
    if(days.length)found('行程',days.length,' 天')
    function check(label:string,pass:boolean,note:string){
      reflect.push({label,state:pass?'符合':'不符合',tone:pass?'ok':'error',note,id:final?.id})
    }
    if(hotels.length&&Number(resolved.stars)>0){
      const bad=hotels.filter(h=>h.stars!==Number(resolved.stars)).length
      check('酒店星级',!bad,'要求 '+resolved.stars+' 星，'+bad+' 家不符或未标明')
    }
    if(hotels.length&&Number(resolved.nightly_budget)>0){
      const bad=hotels.filter(h=>h.currency!==resolved.currency||!Number.isFinite(h.price)||h.price>Number(resolved.nightly_budget)).length
      check('单晚预算',!bad,'上限 '+resolved.nightly_budget+' '+resolved.currency+'，'+bad+' 家超限或无法同币种核对')
    }
    if(wanted['POST /api/hotels']&&!hotels.length)reflect.push({label:'房价与星级',state:'无法核对',tone:'warn',note:result.hotel_summary||question||'本轮没有酒店报价'})
    if(wanted.RouteDays&&Number(resolved.duration_days)>0)check('行程天数',days.length===Number(resolved.duration_days),'要求 '+resolved.duration_days+' 天，展示 '+days.length+' 天')
    if(Array.isArray(places?.official)&&places.official.length){
      const missing=places.official.filter(place=>!place?.url||!place?.year).length
      check('官方景区来源字段',!missing,'检查 '+places.official.length+' 条记录的详情链接和评定年份，缺失 '+missing+' 条。未自动核验外部页面内容。')
    }
    const failures=retries.filter(e=>e.message.includes('仍未完成'))
    for(const e of failures)reflect.push({label:'重试用尽',state:'未恢复',tone:'error',note:e.message})
    const text=[result.reply,result.overview,result.description_of_recommendation].filter(Boolean).join('\n')
    const missing=!text&&!findings.length
    const issues=reflect.some(r=>r.tone==='error')||observe.some(r=>r.tone==='error')||plan.some(r=>r.tone==='error')
    summary.push({label:findings.join(' · ')||'本轮回复',state:missing?'空回复':issues?'有未完成项':question?'待补充':'已返回',tone:missing||issues?'error':question?'warn':'info',note:text||(missing?'没有可展示的回答。':'详见左侧结果卡片。'),id:final?.id})
  }else if(done)summary.push({label:'未收到完整回复',state:'中断',tone:'error'})
  const reviews=steps.filter(s=>s.name==='VisitReview'&&s.output?.validated)
  for(const s of reviews){
    const review=s.output!.validated as {status:string;finding:string}
    reflect.push({label:'模型路线复核',state:review.status==='conflict'?'冲突':review.status==='uncertain'?'待核实':'未发现冲突',tone:review.status==='conflict'?'error':review.status==='uncertain'?'warn':'ok',note:review.finding,id:s.id})
  }
  const elapsed=steps.reduce((max,s)=>Math.max(max,(s.start??0)+(s.ms??0)),0)
  return {reflectionSource:reviews.length?'模型路线复核及页面规则检查':'页面规则检查',elapsed,stages:groups.map((rows,i)=>({name:stages[i],rows})),retries:retries.map(e=>e.message),
    counts:{models:models.length,requests:requests.length,retries:retries.filter(e=>e.message.includes('由服务端重试')).length}}
}

export function ReActPanel({run,steps,inspect}:{run?:Run;steps:Step[];inspect:(id:string)=>void}){
  const [showCalls,setExpanded]=useState<boolean|undefined>(undefined)
  const expanded=showCalls??!run?.done
  const view=describeRun(run,steps)
  return <section className="reactFlow" aria-label="ReAct 执行链">
    <div className="reactHead"><b>ReAct 执行链</b><span>{!run?'等待提问':run.done?'本轮结束':'实时更新'}</span></div>
    <TaskReview steps={steps} done={run?.done}/>
    <small>下方按阶段列出原始记录，每次选择和实际返回可在调用链中查看。</small>
    <div className="reactCounts">模型 {view.counts.models}　接口 {view.counts.requests}　重试提示 {view.counts.retries}　调用跨度 {(view.elapsed/1000).toFixed(1)} 秒</div>
    {view.stages.map(({name,rows},i)=><section key={name} className={'phase phase'+i}>
      <h3><span>0{i+1}</span>{name}<small>{english[i]}</small></h3>
      {!rows.length&&<p>{run?.done?ended[i]:empty[i]}</p>}
      {i===2&&rows.length>3&&<p>共 {rows.length} 条调用。展开下方列表可逐项查看。</p>}
      <div className="phaseRows" hidden={i===2&&rows.length>3&&!expanded}>
      {rows.map((r,j)=><div className={'fact '+r.tone} key={j}>
        <div><b>{r.label}</b><span>{r.state}</span></div>
        {r.note&&<p>{r.note}</p>}
        {r.id&&<button onClick={()=>inspect(r.id!)}>查看原始记录 ↗</button>}
      </div>)}
      </div>
      {i===2&&rows.length>3&&<button aria-expanded={expanded} onClick={()=>setExpanded(!expanded)}>{expanded?'收起调用列表':'展开 '+rows.length+' 条调用'}</button>}
      {i===2&&view.retries.length>0&&<details open><summary>服务端重试记录</summary>{view.retries.map((x,j)=><p key={j}>{x}</p>)}</details>}
      {i===4&&<small>{steps.some(s=>s.name==='VisitReview'&&s.output?.validated)?'已收到模型路线复核。':'本轮没有单独的路线复核记录。'}接口重试单独统计。</small>}
    </section>)}
  </section>
}
