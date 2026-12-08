import { simulation } from './simulation'
import { Activity, type Run, type Level, type Detail } from './components/Activity'
import type { Itinerary } from './types'
import { useState, useRef, useEffect } from 'react'
import { ChatMessage } from './components/ChatMessage'
import './App.css'
import { Profiles } from './components/PersistentProfiles'
import { conversationApi, sendDurableMessage, waitTurn, type SavedSession } from './conversations'
import type { ReactNode } from 'react'
import type { ChatProgressStage, FlightOption, FilterTag } from './types'
import { fetchBookingUrl } from './api'
import { getFlightRouteLabel } from './utils/flightRoute'

function formatLoadingTitle(message: string | null) {
  const base = (message || 'Searching flights').trim()
  return base.replace(/(\.\.\.|…)+\s*$/, '')
}

const STAGE_SUBTEXT: Record<ChatProgressStage, string> = {
  starting_pipeline: '正在整理查询条件',
  checking_intent: '识别航班相关需求',
  extracting_query: '提取出发地、目的地、日期和人数',
  extracting_preferences: '提取预算、中转和航司偏好',
  searching_flights: simulation ? '查询模拟航班' : '查询 Google Flights 航班',
  ranking_results: '筛选航班并按偏好排序',
  preparing_results: '整理查询结果',
  writing_recommendation: '生成推荐说明',
}

interface MessageRecord {
  trip?: Itinerary
  id: string
  role: 'user' | 'assistant'
  content: string
  flights?: FlightOption[]
  resultSetId?: string
  descriptionOfRecommendation?: string
}

function createMessageId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }

  return `msg-${Date.now()}-${Math.random().toString(36).slice(2)}`
}

function getLoadingSubtext(stage: ChatProgressStage | null, elapsedSeconds: number) {
  if (elapsedSeconds >= 12) {
    return '正在核对行程和查询结果，请稍候。'
  }

  if (elapsedSeconds >= 6) {
    return '还在处理中，请稍候。'
  }

  if (stage && STAGE_SUBTEXT[stage]) {
    return '可在操作日志中查看进度。'
  }

  return '可在操作日志中查看进度。'
}

export default function App() {
  return <Profiles>{(bar,preferences,profile,initial,switching)=><Chat initial={initial} profile={profile} bar={bar} preferences={preferences} switching={switching}/>}</Profiles>
}

function Chat({bar,preferences,profile,initial,switching}:{bar:ReactNode;preferences:ReactNode;profile:string;initial:SavedSession;switching:boolean}) {
  const [directory,enable]=useState('')
  const [useDefaults,setUseDefaults]=useState(Boolean(initial.use_defaults))
  const [activeTurn,setActiveTurn]=useState('')
  const [retryMessage,setRetryMessage]=useState('')
  const [runs,setRuns] = useState<Run[]>([])
  const [selected,setSelected] = useState('')
  const [messages, setMessages] = useState<MessageRecord[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [loadingMessage, setLoadingMessage] = useState<string | null>(null)
  const [loadingStage, setLoadingStage] = useState<ChatProgressStage | null>(null)
  const [loadingElapsedSeconds, setLoadingElapsedSeconds] = useState(0)
  const [activeTags, setActiveTags] = useState<FilterTag[]>([])
  const [userLocation, setUserLocation] = useState<string | undefined>(undefined)
  const [bookingFlightIds, setBookingFlightIds] = useState<Record<string, boolean>>({})

  const answerRef = useRef<HTMLDivElement>(null)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const sessionIdRef = useRef(initial.id)

  const filtersRef = useRef<HTMLDivElement>(null)
  const scrollToBottom = () => messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  const scrollToFilters = () => filtersRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })

  useEffect(()=>{
    let live=true
    const restored:MessageRecord[]=[]
    for(const turn of initial.turns) {
      restored.push({id:turn.id,role:'user',content:turn.request.message})
      if(turn.response)restored.push({id:turn.id+'-answer',role:'assistant',content:turn.response.reply,trip:turn.response,flights:turn.response.flights || undefined,resultSetId:turn.response.resultSetId || undefined})
      else if(turn.error)restored.push({id:turn.id+'-error',role:'assistant',content:turn.error})
    }
    setMessages(restored)
    const last=initial.turns[initial.turns.length-1]
    if(last){setSelected(last.id);if(last.status!=='completed' && last.status!=='running')setRetryMessage(last.request.message)}
    setRuns(initial.turns.map(turn=>({id:turn.id,question:turn.request.message,done:turn.status!=='running',result:turn.response || undefined,
      events:turn.events.filter(e=>e.message).map(e=>({at:Date.now(),message:e.message!,status:e.status || 'info',summary:e.summary,detail:e.detail}))})))
    const pending=initial.turns.find(t=>t.status==='running')
    if(pending){
      setLoading(true);setActiveTurn(pending.id);setSelected(pending.id)
      waitTurn(pending.id,event=>{
        if(!live)return
        if(event.message){setLoadingMessage(event.message);setRuns(old=>old.map(r=>r.id===pending.id?{...r,events:[...r.events,{at:Date.now(),message:event.message!,status:event.status || 'info',summary:event.summary,detail:event.detail}]}:r))}
      },pending.events.length).then(data=>{
        if(live){setMessages(old=>[...old,{id:pending.id+'-answer',role:'assistant',content:data.reply,trip:data,flights:data.flights || undefined,resultSetId:data.resultSetId || undefined}]);setRuns(old=>old.map(r=>r.id===pending.id?{...r,result:data,done:true}:r))}
      }).catch(e=>{if(live){setRetryMessage(pending.request.message);setMessages(old=>[...old,{id:pending.id+'-error',role:'assistant',content:e.message}]);setRuns(old=>old.map(r=>r.id===pending.id?{...r,done:true}:r))}})
      .finally(()=>{if(live){setLoading(false);setActiveTurn('');setLoadingMessage(null)}})
    }
    return()=>{live=false}
  },[initial.id])

  useEffect(() => {
    fetch('https://get.geojs.io/v1/ip/geo.json')
      .then(res => res.json())
      .then(data => {
        if (data.city && data.country) {
          setUserLocation(`${data.city}, ${data.country}`)
        }
      })
      .catch(() => {
        // Fail silently; we still have timezone as a fallback.
      })
  }, [])

  useEffect(() => {
    const last = messages[messages.length - 1]
    if (last?.trip?.attractions || last?.trip?.overview || last?.trip?.hotel_summary) {
      answerRef.current?.scrollIntoView({block:'start'})
    } else if (last?.role === 'assistant' && last?.flights?.length) {
      scrollToFilters()
    } else {
      scrollToBottom()
    }
  }, [messages])

  useEffect(() => {
    if (!loading) {
      setLoadingElapsedSeconds(0)
      return
    }

    setLoadingElapsedSeconds(0)
    const t1 = window.setTimeout(() => setLoadingElapsedSeconds(6), 6_000)
    const t2 = window.setTimeout(() => setLoadingElapsedSeconds(12), 12_000)

    return () => {
      window.clearTimeout(t1)
      window.clearTimeout(t2)
    }
  }, [loading])

  const handleToggleTag = (tag: FilterTag, isActive: boolean) => {
    setActiveTags(prev => {
      if (!isActive) {
        return prev.filter(t => t.id !== tag.id)
      }

      const idx = prev.findIndex(t => t.id === tag.id)
      if (idx >= 0) {
        const copy = [...prev]
        copy[idx] = tag
        return copy
      }

      return [...prev, tag]
    })
  }

  const appendAssistantMessage = (content: string) => {
    setMessages(prev => [...prev, { id: createMessageId(), role: 'assistant', content }])
  }

  const handleBookFlight = async (messageId: string, resultSetId: string | undefined, flight: FlightOption) => {
    const bookingKey = `${messageId}:${flight.id}`
    const routeLabel = getFlightRouteLabel(flight)

    if (!resultSetId) {
      appendAssistantMessage(`Error fetching booking URL for flight ${routeLabel}: missing result set reference`)
      return
    }

    appendAssistantMessage(
      `Fetching booking URL for flight ${routeLabel}. You will be automatically redirected to the booking page shortly.`,
    )
    setBookingFlightIds(prev => ({ ...prev, [bookingKey]: true }))

    try {
      const result = await fetchBookingUrl({
        session_id: sessionIdRef.current,
        result_set_id: resultSetId,
        flight_id: flight.id,
      })

      window.open(result.bookingUrl, '_blank', 'noopener,noreferrer')
    } catch (err) {
      appendAssistantMessage(
        `Error fetching booking URL for flight ${routeLabel}: ${err instanceof Error ? err.message : 'Request failed'}`,
      )
    } finally {
      setBookingFlightIds(prev => {
        const next = { ...prev }
        delete next[bookingKey]
        return next
      })
    }
  }

  const sendMessage = async () => {
    const text = input.trim()
    if (!text || loading || switching) return

    const finalMessageText = text
    const id=createMessageId()
    setSelected(id)
    setRuns(prev=>[...prev,{id,question:text,done:false,events:[{at:Date.now(),status:'info',message:'已提交本轮请求'}]}])
    const record=(message:string,status:Level='info',summary?:string,done=false,detail?:Detail)=>{
      const entry={at:Date.now(),message,status,summary,detail}
      setRuns(prev=>prev.map(run=>run.id!==id?run:{...run,done,events:[...run.events,entry]}))
    }

    setInput('')
    setRetryMessage('')
    setActiveTags([])

    setMessages(prev => [...prev, { id: createMessageId(), role: 'user', content: finalMessageText }])
    setLoading(true)
    setLoadingMessage('正在整理旅行需求…')

    try {
      const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
      const data = await sendDurableMessage({
        message: finalMessageText,
        workspace: directory ? {workspace_key:directory} : undefined,
        session_id: sessionIdRef.current,
        use_defaults: useDefaults,
        context: {
          timeZone,
          location: userLocation,
          filters: activeTags,
        },
      }, {
        onStarted:setActiveTurn,
        onActivity: event => {
          record(event.message,event.status || 'info',event.summary,false,event.detail)
          if(event.detail) return
          setLoadingMessage(event.message)
          setLoadingStage(null)
        },
        onProgress: (event) => {
          const label=event.stage==='starting_pipeline' ? event.message : STAGE_SUBTEXT[event.stage] || '处理查询'
          record(label)
          setLoadingMessage(label)
          setLoadingStage(event.stage)
        },
      })

      setRuns(prev=>prev.map(run=>run.id===id?{...run,result:data}:run))
      if(data.execution_status==='incomplete')setRetryMessage(finalMessageText)
      record(data.execution_status==='incomplete'?'本轮尚未完成，已保存进度':'已收到本轮回复',data.execution_status==='incomplete'?'warn':'ok',undefined,true)
      setMessages(prev => [
        ...prev,
        {
          id: createMessageId(),
          role: 'assistant',
          content: data.reply,
          trip: data,
          flights: data.flights ?? undefined,
          resultSetId: data.resultSetId ?? undefined,
          descriptionOfRecommendation: data.description_of_recommendation ?? undefined,
        },
      ])
    } catch (err) {
      setRetryMessage(finalMessageText)
      record('请求未完成，请检查服务或重试。','error',undefined,true)
      setMessages(prev => [
        ...prev,
        {
          id: createMessageId(),
          role: 'assistant',
          content: `Error: ${err instanceof Error ? err.message : 'Request failed'}`,
        },
      ])
    } finally {
      setActiveTurn('')
      setLoading(false)
      setLoadingMessage(null)
      setLoadingStage(null)
    }
  }

  return (
    <div className="workspace">
    <div className="app">
      <header className="header">
        <h1>SmartFlight</h1>
        <p className="subtitle">{simulation ? <strong style={{color:'#a33709'}}>模拟数据 · {simulation} · 仅供测试，无法预订</strong> : '旅行助手 · 景点、行程、机票与住宿'}</p>
        {bar}
      </header>
      {preferences && <label className="saved-defaults">
        <input type="checkbox" checked={useDefaults} disabled={messages.length>0} onChange={e=>setUseDefaults(e.target.checked)}/>
        <span>{messages.length ? (useDefaults?'首条消息已附带':'本次未使用') : '首条消息附带偏好（可取消）'} · {preferences}</span>
      </label>}

      <main className="chat-container">
        <div className="messages">
          {messages.length === 0 && (
            <div className="welcome">
              <p>想去哪儿？可以只查景点，也可以一起规划行程。</p>
              <p className="hint">例如，丽江有哪些国家 5A 景区？围绕这些景点安排三天行程。</p>
            </div>
          )}
          {messages.map((m, i) => (
            <ChatMessage
              key={m.id}
              messageId={m.id}
              role={m.role}
              content={m.content}
              answerRef={i === messages.length - 1 ? answerRef : undefined}
              trip={m.trip}
              answer={i===messages.length-1&&!loading?(value)=>{
                setInput(old=>value ? [old.trim(),value].filter(Boolean).join(' ') : old)
                requestAnimationFrame(()=>document.querySelector<HTMLInputElement>('.input-area input')?.focus())
              }:undefined}
              flights={m.flights}
              resultSetId={m.resultSetId}
              descriptionOfRecommendation={m.descriptionOfRecommendation}
              filtersRef={i === messages.length - 1 ? filtersRef : undefined}
              onToggleTag={handleToggleTag}
              onBookFlight={handleBookFlight}
              bookingState={
                Object.fromEntries(
                  Object.entries(bookingFlightIds)
                    .filter(([key]) => key.startsWith(`${m.id}:`))
                    .map(([key, value]) => [key.slice(m.id.length + 1), value]),
                )
              }
            />
          ))}
          {loading && (
            <div className="message assistant">
              <div className="bubble loading-bubble" aria-live="polite">
                <div className="loading-line">
                  <span className="loading-text">{formatLoadingTitle(loadingMessage)}</span>
                  <span className="loading-dots" aria-hidden="true">
                    <span></span>
                    <span></span>
                    <span></span>
                  </span>
                </div>
                <div className="loading-subtext">
                  {getLoadingSubtext(loadingStage, loadingElapsedSeconds)}
                </div>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        <div className="input-container">
          {!loading && retryMessage && <button onClick={()=>setInput(retryMessage)}>重新填入上次请求</button>}
          <div className="input-area">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && !e.nativeEvent.isComposing && sendMessage()}
              placeholder={'说说你的旅行计划…'}
              disabled={loading || switching}
            />
            <button onClick={sendMessage} disabled={loading || switching || !input.trim()}>
              发送
            </button>
            {activeTurn && <button onClick={()=>conversationApi('/turns/'+activeTurn+'/cancel','POST').catch(e=>appendAssistantMessage(e.message))}>取消任务</button>}
          </div>
        </div>
      </main>
    </div>
    <Activity profile={profile} directory={directory} enable={enable} runs={runs} selected={selected} choose={setSelected}
      suggest={loading?undefined:(suggestion)=>{
        setInput(old=>old.trim()?old+' '+suggestion:suggestion)
        requestAnimationFrame(()=>document.querySelector<HTMLInputElement>('.input-area input')?.focus())
      }}/>
    </div>
  )
}
