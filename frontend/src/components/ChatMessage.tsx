import { Attractions } from './Attractions'
import { FlightFilters } from './FlightFilters'
import { Hotels } from "./Hotels"
import type { FlightOption, FilterTag, Itinerary } from '../types'

interface ChatMessageProps {
  answer?: (value:string)=>void
  trip?: Itinerary
  answerRef?: React.Ref<HTMLDivElement>
  messageId?: string
  role: 'user' | 'assistant'
  content: string
  flights?: FlightOption[]
  resultSetId?: string
  descriptionOfRecommendation?: string
  filtersRef?: React.Ref<HTMLDivElement>
  onToggleTag?: (tag: FilterTag, isActive: boolean) => void
  onBookFlight?: (messageId: string, resultSetId: string | undefined, flight: FlightOption) => void
  bookingState?: Record<string, boolean>
}

export function ChatMessage({
  trip, answer, answerRef,
  messageId,
  role,
  content,
  flights,
  resultSetId,
  descriptionOfRecommendation,
  filtersRef,
  onToggleTag,
  onBookFlight,
  bookingState,
}: ChatMessageProps) {
  const hasFlights = Boolean(flights && flights.length > 0)
  const finalAnswer = trip?.final_answer

  return (
    <div ref={answerRef} className={`message ${role}`}>
      {finalAnswer && <section className="bubble" aria-label="最终答复">
        <p>{content}</p>
        {!!finalAnswer.rows.length && <div style={{overflowX:'auto'}}><table aria-label="最终行程表">
          <thead><tr>{finalAnswer.columns.map((column,i)=><th key={i} scope="col" style={{padding:'12px',textAlign:'left'}}>{column}</th>)}</tr></thead>
          <tbody>{finalAnswer.rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j} style={{padding:'12px',verticalAlign:'top',borderTop:'1px solid #ddd',whiteSpace:'pre-wrap'}}>{cell}</td>)}</tr>)}</tbody>
        </table></div>}
        {finalAnswer.notes.map((note,i)=><p key={i}><small>{note}</small></p>)}
      </section>}
      {trip?.overview && <div className="bubble">{trip.overview}</div>}
      {!finalAnswer?.rows.length && Boolean(trip?.itinerary?.length) && <section className="journey"><h3>建议行程</h3>
        {trip!.itinerary.map((day,i)=><article key={i}><b>第 {i+1} 天</b><p>{day.replace(/^(第\s*\d+\s*天|Day\s*\d+)\s*[：:·—-]?\s*/i,'')}</p></article>)}
        <small>景点开放时间和预约要求请在出发前核对。</small></section>}
      {trip?.attractions && <Attractions data={trip.attractions}/>}
      {(trip?.hotel_summary || !!trip?.hotels?.length) && <Hotels trip={trip!}/>}
      {hasFlights && trip?.hotel_summary && <h3>航班选择</h3>}
      {hasFlights ? (
        <>
          <div className="message-flights-block" ref={filtersRef}>
            <FlightFilters
              flights={flights!}
              content={finalAnswer ? undefined : content}
              onToggleTag={onToggleTag}
              bookingState={bookingState}
              onBookFlight={messageId ? (flight) => onBookFlight?.(messageId, flight.resultSetId ?? resultSetId, flight) : undefined}
            />
          </div>
          {!finalAnswer && descriptionOfRecommendation ? (
            <div className="bubble">
              <p>{descriptionOfRecommendation}</p>
            </div>
          ) : null}
        </>
      ) : !finalAnswer && content && (
        <div className="bubble">
          <p>{content}</p>
        </div>
      )}
      {!!trip?.query_results?.length && <details className="bubble" aria-label="查询依据">
        <summary>查看查询依据（{trip.query_results.length} 次，含历史记录）</summary>
        {trip.query_results.map(query=><section key={query.query_id}>
          <h4>{query.parameters.city ?? query.parameters.flight_query?.from_airport}
            {query.parameters.flight_query && <> → {query.parameters.flight_query.to_airports.join(' / ')}</>}
            {' · '}{query.summary}</h4>
          <p>{query.parameters.arrival ?? query.parameters.flight_query?.departure_date}
            {(query.parameters.departure ?? query.parameters.flight_query?.return_date) && <> 至 {query.parameters.departure ?? query.parameters.flight_query?.return_date}</>}</p>
          <small>{query.reused?'历史查询，未重新核价':'本轮查询'} · {new Date(query.observed_at).toLocaleString()}</small>
          {query.options?.map(option=><p key={option.option}>
            {option.legs.map((leg,i)=><span key={i}>{leg.departure} → {leg.arrival}；</span>)}
            {query.currency} {option.total_price}
          </p>)}
          {query.results?.map((row,i)=><p key={i}>{row.name}{row.price!==undefined && <> · {row.currency} {row.price} / 晚</>}</p>)}
        </section>)}
      </details>}
      {answer && !!trip?.questions?.length && <section className="questionCard" aria-label="补充旅行条件">
        <strong>等待你补充 · {trip.questions.length} 个问题</strong>
        {trip.questions.filter(q=>q!==content).map(q=><p key={q}>{q}</p>)}
        <div>{trip.choices?.map(choice=><button key={choice} onClick={()=>answer(choice)}>{choice}</button>)}
          <button onClick={()=>answer('')}>自己填写</button>
        </div>
        <small>选项只会填入聊天框。可以直接修改，发送后继续。</small>
      </section>}
    </div>
  )
}
