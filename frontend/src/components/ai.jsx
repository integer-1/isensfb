import { useEffect, useState } from 'react'
import { request, useApi } from '../api/client.js'
import { Link } from 'react-router-dom'
import { achievementColor, areaName, change, number, percent, won } from './format.js'
import { Badge, Note } from './ui.jsx'
import styles from './ai.module.css'

const PRIORITY = { high: '높음', medium: '보통', low: '낮음' }
const FORMAT = { won, percent, count: (v) => number(v, 2) }

/** Analysis of one week. Polls while the server is still working. */
export function useAnalysis(week) {
  const { data, error, reload } = useApi(week ? `/weeks/${week}/analysis` : null)
  const [requestError, setRequestError] = useState(null)
  const running = data?.ai.running

  useEffect(() => {
    if (!running) return undefined
    const timer = setInterval(reload, 4000)
    return () => clearInterval(timer)
  }, [running, reload])

  async function run() {
    try {
      await request(`/weeks/${week}/analysis`, { method: 'POST' })
      setRequestError(null)
      reload()
    } catch (e) {
      setRequestError(e.message)
    }
  }
  return { data, error: error ?? requestError, run }
}

export function AiControls({ data, error, run }) {
  if (error) return <Note tone="error">{error}</Note>
  if (!data) return <Note>AI 상태 확인 중…</Note>
  if (!data.ai.key_configured) {
    return <Note>AI 미연결: ANTHROPIC_API_KEY가 설정되지 않았습니다. 새 AI 분석은 생성되지 않습니다.</Note>
  }
  if (data.ai.running) return <Note>AI 분석 실행 중…</Note>
  return <p><button onClick={run}>AI 분석 실행</button> <small>결과가 없거나 입력이 바뀐 항목만 호출합니다.</small></p>
}

/** Show the first few items and fold the rest. */
function Folded({ items, limit, className, render }) {
  const rest = items.slice(limit)
  return (
    <>
      <div className={className}>{items.slice(0, limit).map(render)}</div>
      {rest.length > 0 && (
        <details className={styles.more}>
          <summary>{rest.length}개 더 보기</summary>
          <div className={className}>{rest.map(render)}</div>
        </details>
      )}
    </>
  )
}

const evidenceOf = (o) => o.evidence.filter((e) => e.subject)
const subjectOf = (o) => evidenceOf(o)[0]?.subject

function Values({ evidence }) {
  return (
    <div className={styles.values}>
      {evidence.map((e) => (
        <div key={e.metric} className={styles.value}>
          <span>{e.label}</span>
          <strong>{FORMAT[e.unit](e.value)}</strong>
          {e.previous !== null && <small>전주 {FORMAT[e.unit](e.previous)}</small>}
        </div>
      ))}
    </div>
  )
}

function StoreNotes({ notes }) {
  if (notes.length === 0) return null
  return (
    <details className={styles.storeNote}>
      <summary>AI 관찰 내용 {notes.length}건</summary>
      {notes.map((o, i) => (
        <div key={i}>
          <Values evidence={evidenceOf(o)} />
          <p>{o.description}</p>
        </div>
      ))}
    </details>
  )
}

/** Stores of one area, each with what the analysis observed about it. */
function AreaStores({ stores, observations }) {
  return (
    <ul className={styles.stores}>
      {stores.map((s) => (
        <li key={s.store_id}>
          <Link to={`/stores/${s.store_id}`}>{s.store_name}</Link>
          <Badge level={s.alert.level} />
          <span>{won(s.kpis.total_sales)}</span>
          <span style={{ color: achievementColor(s.kpis.target_achievement) }}>
            달성 {percent(s.kpis.target_achievement)}
          </span>
          <span>전주 {change(s.kpis.sales_growth)}</span>
          <StoreNotes notes={observations.filter((o) => subjectOf(o) === s.store_name)} />
        </li>
      ))}
    </ul>
  )
}

const AREA_METRICS = [
  ['target_achievement', '목표 달성률', percent],
  ['sales_growth', '전주 대비 매출', change],
  ['customer_growth', '전주 대비 고객 수', change],
  ['operating_margin', '운영이익률', percent],
]

function ObservationCard({ observation }) {
  return (
    <div className={styles.card}>
      <div className={styles.cardTitle}>{subjectOf(observation) ?? '관찰'}</div>
      <Values evidence={evidenceOf(observation)} />
      <p>{observation.description}</p>
    </div>
  )
}

/** One card per area, opening the list of its stores. Areas the analysis skipped show computed values only. */
function AreaCard({ label, kpis, stores, observations }) {
  const [open, setOpen] = useState(false)
  const own = observations.filter((o) => subjectOf(o) === label)
  return (
    <div className={styles.card}>
      <button type="button" className={styles.areaButton} aria-expanded={open} onClick={() => setOpen(!open)}>
        {label} <span>점포 {stores.length}개 {open ? '▲' : '▼'}</span>
      </button>
      {open && <AreaStores stores={stores} observations={observations} />}
      {own.map((o, i) => (
        <div key={i}>
          <Values evidence={evidenceOf(o)} />
          <p>{o.description}</p>
        </div>
      ))}
      {own.length === 0 && (
        <>
          <div className={styles.values}>
            {AREA_METRICS.map(([key, name, format]) => (
              <div key={key} className={styles.value}>
                <span>{name}</span>
                <strong>{format(kpis[key])}</strong>
              </div>
            ))}
          </div>
          <p className={styles.meta}>AI가 이 권역에 대해 따로 관찰한 내용은 없습니다. 위 숫자는 시스템 계산값입니다.</p>
        </>
      )}
    </div>
  )
}

function ActionCard({ action }) {
  return (
    <div className={`${styles.card} ${styles[action.priority]}`}>
      <span className={styles.priority}>우선순위 {PRIORITY[action.priority]}</span>
      <div className={styles.cardTitle}>{action.title}</div>
      <div className={styles.meta}>담당: {action.owner}</div>
      <p className={styles.goal}>🎯 효과 측정: {action.success_criterion}</p>
      <details>
        <summary>상세 내용</summary>
        <p>{action.detail}</p>
      </details>
    </div>
  )
}

function ListCard({ title, tag, items }) {
  return (
    <div className={styles.card}>
      <div className={styles.cardTitle}>{title} {tag && <span className={styles.tag}>{tag}</span>}</div>
      <Folded items={items} limit={3} render={(item, i) => <p key={i} className={styles.bullet}>{item}</p>} />
    </div>
  )
}

export function AiResult({ item, stores = [], areas = {} }) {
  if (!item) return null
  const { analysis, error, stale } = item
  const order = Object.keys(PRIORITY)
  const actions = analysis
    ? [...analysis.actions].sort((a, b) => order.indexOf(a.priority) - order.indexOf(b.priority))
    : []
  // Areas and their stores are shown in the area cards, everything else gets its own card.
  const areaCards = Object.entries(areas).map(([id, kpis]) => ({
    id, kpis, label: `${areaName(id)} 권역`, stores: stores.filter((s) => s.area_id === id),
  }))
  const listed = new Set(areaCards.flatMap((a) => [a.label, ...a.stores.map((s) => s.store_name)]))
  const cards = analysis?.observations.filter((o) => !listed.has(subjectOf(o))) ?? []
  return (
    <>
      {error && <Note tone="error">최근 AI 호출 실패: {error}</Note>}
      {!analysis && !error && <Note>AI 분석 결과가 없습니다.</Note>}
      {analysis && (
        <div className={styles.analysis}>
          {stale && <Note>분석 이후 데이터나 기준이 바뀌었습니다. 아래는 이전 결과입니다.</Note>}
          <div className={styles.summary}>{analysis.summary}</div>

          <h3>개선과제</h3>
          <Folded items={actions} limit={3} className={styles.grid}
            render={(a, i) => <ActionCard key={i} action={a} />} />

          <h3>관찰된 이상 징후와 근거</h3>
          <Folded items={cards} limit={3} className={styles.grid}
            render={(o, i) => <ObservationCard key={i} observation={o} />} />
          {areaCards.length > 0 && (
            <div className={`${styles.grid} ${styles.areas}`}>
              {areaCards.map((a) => (
                <AreaCard key={a.id} label={a.label} kpis={a.kpis} stores={a.stores}
                  observations={analysis.observations} />
              ))}
            </div>
          )}

          <h3>해석과 확인 사항</h3>
          <div className={styles.grid}>
            <ListCard title="전주 대비 변화" items={[analysis.week_over_week]} />
            <ListCard title="원인 가설" tag="AI 추론, 미확인" items={analysis.hypotheses} />
            <ListCard title="추가 확인이 필요한 정보" items={analysis.checks_needed} />
          </div>
          <div className={styles.meta}>{item.model} · {item.created_at.replace('T', ' ').slice(0, 19)}</div>
        </div>
      )}
    </>
  )
}
