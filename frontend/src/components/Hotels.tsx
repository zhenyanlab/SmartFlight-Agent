import { simulation } from '../simulation'
import type { Itinerary } from '../types'
import './Hotels.css'

export function Hotels({trip}:{trip:Itinerary}) {
  const rows = trip.hotels.map((h,i)=><article key={i}>
    <div><strong>{h.name}</strong><small>{h.stars ? h.stars+' 星 · ' : ''}{h.rating ? '住客评分 '+h.rating+' / 5':'暂无评分'}</small>
      {h.stay && <p>{h.stay.city} · {h.stay.arrival} 入住，{h.stay.departure} 退房</p>}
      {h.hourly_window && <p>钟点房 · {h.hourly_window.start}–{h.hourly_window.end}</p>}
      {h.rooms && <small>{h.rooms} 间房{h.price_unit==='room_night' && h.stay_nights!==undefined && <> · {h.stay_nights} 晚</>}</small>}
      {h.quoted_at && <small>报价取得于 {new Date(h.quoted_at).toLocaleString()}</small>}</div>
    <div><b>{h.currency} {h.price.toLocaleString()}</b> {h.price_unit==='room_5_hour_block' ? '/ 间 · 5小时' : '/ 间 · 晚'}
      {h.total_price!==undefined && <small>本次合计 {h.currency} {h.total_price.toLocaleString()}</small>}
      {!simulation && <a href={h.url} target="_blank" rel="noreferrer">查看酒店 ↗</a>}</div>
  </article>)
  return <section className="journey stays"><h3>住宿选择</h3><p>{trip.hotel_summary}</p>
    {rows.slice(0,3)}
    {rows.length>3 && <details><summary>另有 {rows.length-3} 家酒店</summary>{rows.slice(3)}</details>}
    {!simulation && rows.length>0 && <small>Google Hotels 每晚参考价。请核对日期、税费和空房。</small>}
  </section>
}
