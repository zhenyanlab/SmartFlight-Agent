import { simulation } from '../simulation'
import type { SightResults } from '../types'

export function Attractions({data}: {data: SightResults}) {
  if (simulation) {
    return <section className="journey sights">
      <h3>{data.place} · 模拟景点</h3>
      {data.source && <p>模拟 5A 名录匹配 {data.total} 条</p>}
      {data.official.map(p => <p key={p.url}>{p.name} · 模拟 5A</p>)}
      {[...data.nearby, ...(data.extra ?? [])].map(p => <p key={p.name}>{p.name}</p>)}
      {data.note && <p>{data.note}</p>}
    </section>
  }
  const official = data.official.map(p => <article key={p.url}>
    <strong>{p.name}</strong>
    <small>国家 5A · {p.region} · {p.year}评定</small>
    <a href={p.url} target="_blank" rel="noreferrer">文旅部详情</a>
    <a href={p.map} target="_blank" rel="noreferrer">地图搜索</a>
  </article>)
  return <section className="journey sights">
    <h3>{data.place || '目的地'} · 景点</h3>
    {data.source && <>
      <p><a href={data.source} target="_blank" rel="noreferrer">文化和旅游部 5A 名录</a> · {data.as_of}</p>
      <p>{data.total ? '匹配到 '+data.total+' 个国家 5A 景区' : '按景区名称和所属地区未匹配到 5A 条目，可尝试省名或景区全名。'}</p>
      {official.slice(0,4)}
      {official.length>4 && <details><summary>其余 {official.length-4} 个 5A 景区</summary>{official.slice(4)}</details>}
    </>}
    {data.nearby.length>0 && <>
      <h4>附近景点 · 维基百科地理条目</h4>
      <small>以查询地点为中心约 10 公里，未据此认定景区等级。</small>
      {data.nearby.map(p=><article key={p.url}><strong>{p.name}</strong>
        <a href={p.url} target="_blank" rel="noreferrer">百科介绍</a>
        <a href={p.map} target="_blank" rel="noreferrer">地图位置</a>
      </article>)}
    </>}
    {!!data.extra?.length && <><h4>关键词补查 · 维基百科候选，位置与适用性待核对</h4>
      {data.extra.map(p=><article key={p.url}><strong>{p.name}</strong><a href={p.url} target="_blank" rel="noreferrer">百科介绍</a><a href={p.map} target="_blank" rel="noreferrer">地图位置</a></article>)}</>}
    {data.note && <p>{data.note}</p>}
    {data.source && <small>未查询实时开放时间、门票或余票，请以景区公告为准。地图数据 © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap 贡献者</a></small>}
  </section>
}
