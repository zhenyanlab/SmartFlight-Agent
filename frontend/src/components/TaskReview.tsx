import type {Detail,Level} from './Activity'
import './TaskReview.css'

type Step=Detail & {status:Level}
type Key='flights'|'hotels'|'sights'|'route'
type Task={service:Key;ready:boolean;action:string;criterion:string;source:string}
type Review={reviewed?:boolean;service:Key;state:string;count:number;finding:string;next_action:string;source:string}
const names={flights:'机票',hotels:'酒店',sights:'景点',route:'行程'}
const units={flights:'个方案',hotels:'份报价',sights:'条候选',route:'天路线'}
const entry={flights:'flight.search',hotels:'POST /api/hotels',sights:'sights.search',route:'visit.invoke'}
export function taskReport(steps:Step[],done=false){
  const tasks=(steps.find(s=>s.name==='plan.publish')?.output?.tasks??[]) as Task[]
  const reviews=(steps.find(s=>s.name==='review.publish')?.output?.reviews??[]) as Review[]
  const calls=steps.filter(s=>['HTTP','MCP'].includes(s.kind)&&!['five_a','tools/list'].includes(s.name))
  const plans=steps.filter(s=>s.name==='todos.publish'&&s.output?.todos)
  const rows=tasks.map(t=>{
    const key=t.service
    const start=steps.find(s=>s.name===entry[key] || (key==='hotels' && ['模拟 POST /api/mock/hotels','测试供应商 POST /hotels'].includes(s.name)))
    const review=reviews.find(r=>r.service===key)
    const attempts=calls.filter(s=>{
      if(s.kind==='MCP'||['模拟 search_flights','模拟 search_return_flights'].includes(s.name))return key==='flights'
      if(['POST /api/hotels','模拟 POST /api/mock/hotels','测试供应商 POST /hotels'].includes(s.name))return key==='hotels'
      return key==='sights'
    })
    const failed=attempts.filter(s=>s.status==='error').length
    const skipped=steps.find(s=>s.name==='dispatch.choose'&&s.output?.action==='skip'&&s.output.skip_service===key)?.output
    const status=skipped?'已跳过':!t.ready?'待补充':!start?(done?'未启动':'等待执行'):start.status==='error'?'执行异常':start.ms==null?(done?'未完成':'执行中'):review?.state||'已执行'
    const action=key==='route'?steps.filter(s=>s.name==='visit.invoke').length+' 次模型路线提交':
      attempts.length+' 次接口调用'+(failed?'，其中 '+failed+' 次报错':'')
    const hasObservation=key==='route'||attempts.some(s=>s.ms!=null&&s.status!=='error')
    const result=review&&t.ready&&hasObservation&&review.state!=='查询失败'?'，'+review.count+' '+units[key]:''
    const lines=[...(t.ready&&!t.criterion?[]:['计划 · '+t.action+'\n'+(t.ready?'筛选':'等待')+' · '+t.criterion]),
      '执行 · '+action+result,
      skipped?'跳过依据 · '+String(skipped.reason):'反思 · '+(review?review.finding:done?'未收到复核记录':'等待复核')+(review?.next_action?'\n下一步 · '+review.next_action:'')]
    return {key,title:names[key],status,started:!!start,lines,source:(plans.length?'模型计划':'条件检查')+(skipped?' / 条件未满足':review?' / '+(review.reviewed===false?'模型复核未完成':review.source+'复核'):''),warn:!t.ready||review?.state==='待补充'||!!failed||start?.status==='error'||['未返回结果','查询失败','部分失败'].includes(review?.state||'')}
  })
  const labels:Record<string,string>={...names,alternate_flight:'同城机场补查',directory:'查官方名录',nearby:'查附近景点',screen:'筛选候选',review:'整体复核',skip:'跳过',expand:'关键词补查',ask:'追问',finish:'结束',stop:'停止'}
  const decisions=steps.flatMap(s=>{
    const o=s.output
    if(!o)return []
    if(s.name==='todos.publish'&&Array.isArray(o.todos))return [(s===plans[0]?'初始计划':'更新计划')+' · '+o.todos.map((t:{content:string;status:string})=>(t.status==='completed'?'✓ ':t.status==='in_progress'?(done?'当时执行 · ':'进行中 · '):'')+t.content).join(' → ')]
    if(s.name==='dispatch.choose'&&o.action)return [(labels[String(o.action)]||String(o.action))+(o.airport?' '+o.airport:'')+(o.skip_service?labels[String(o.skip_service)]:'')+(o.keyword?'「'+o.keyword+'」':'')+' · '+o.reason+(o.question?' '+o.question:'')]
    if(s.name==='dispatch.observe'&&o.summary)return ['返回 · '+o.summary+(o.detail?' · '+String(o.detail).slice(0,90):'')]
    return []
  })
  const count=rows.length
  const skippedCount=rows.filter(r=>r.status==='已跳过').length
  const summary='计划 '+count+' 项 · 已启动 '+rows.filter(r=>r.started).length+' 项'+(skippedCount?' · 已跳过 '+skippedCount+' 项':'')+' · 已复核 '+reviews.filter(r=>r.reviewed!==false).length+'/'+(count-skippedCount)+' 项'
  const questions=steps.find(s=>s.name==='review.publish')?.output?.questions
  const waiting=Array.isArray(questions)?questions.length:tasks.filter(t=>!t.ready||reviews.some(r=>r.service===t.service&&r.state==='待补充')).length
  const stats='接口 '+calls.length+' 次（含重试） · 模型 '+steps.filter(s=>s.kind==='LLM').length+' 次 · 待回答 '+waiting+' 个问题'
  const text=count?[summary,stats,...decisions,...rows.map(r=>[r.title+' · '+r.status,...r.lines,r.source].join('\n'))].join('\n\n'):''
  return {rows,summary,stats,text,decisions}
}
export function TaskReview({steps,done}:{steps:Step[];done?:boolean}){
  const {rows,summary,stats,decisions}=taskReport(steps,done)
  const freshness=steps.filter(s=>s.name==='supplier.freshness'&&s.output?.request_id)
  if(!rows.length)return null
  return <div className="taskReview" aria-label="逐项计划、执行和反思">
    <strong>{summary}</strong><div>{stats}</div>
    {!!freshness.length&&<article aria-label="供应商数据版本"><b>本轮实际取得的数据</b>{freshness.map((s,i)=><p key={i}>{String(s.input?.path)} · 请求 #{String(s.output?.request_id)} · {s.output?.mode==='increment'?'递增版本 '+String(s.output?.sequence):'固定样本'} · {String(s.output?.generated_at)}</p>)}<small>同一查询的新请求产生新编号。递增模式下，机票报价和酒店每晚价格每次加 1；景点以版本号区分。</small></article>}
    {!!decisions.length&&<article><b>逐步调度</b>{decisions.map((line,i)=><p key={i}>{line}</p>)}</article>}
    {rows.map(r=><article key={r.key} className={r.warn?'needsAttention':''}>
      <b>{r.title} · {r.status}</b>
      {r.lines.map((line,i)=><p key={i}>{line}</p>)}
      <small>{r.source}</small>
    </article>)}
    <small>按本轮请求统计。仅统计实际收到模型复核的任务。接口按可见 HTTP 或 MCP 调用计，排除目录发现和重复包装层。</small>
  </div>
}
