import { useEffect, useState } from 'react'
import { request, useApi } from '../api/client.js'
import { number, percent, won } from './format.js'
import { Note } from './ui.jsx'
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

export function AiResult({ item }) {
  if (!item) return null
  const { analysis, error, stale } = item
  return (
    <>
      {error && <Note tone="error">최근 AI 호출 실패: {error}</Note>}
      {!analysis && !error && <Note>AI 분석 결과가 없습니다.</Note>}
      {analysis && (
        <div className={styles.analysis}>
          {stale && <Note>분석 이후 데이터나 기준이 바뀌었습니다. 아래는 이전 결과입니다.</Note>}
          <p>{analysis.summary}</p>

          <h3>관찰된 이상 징후와 근거</h3>
          <ul>
            {analysis.observations.map((o, i) => (
              <li key={i}>
                {o.description}
                <div className={styles.evidence}>
                  {o.evidence.filter((e) => e.subject).map((e) => (
                    <span key={e.metric}>
                      {e.subject} · {e.label} {FORMAT[e.unit](e.value)}
                      {e.previous !== null && ` (전주 ${FORMAT[e.unit](e.previous)})`}
                    </span>
                  ))}
                </div>
              </li>
            ))}
          </ul>

          <h3>전주 대비 변화</h3>
          <p>{analysis.week_over_week}</p>

          <h3>원인 가설 <span className={styles.tag}>AI 추론, 미확인</span></h3>
          <ul>{analysis.hypotheses.map((h, i) => <li key={i}>{h}</li>)}</ul>

          <h3>추가 확인이 필요한 정보</h3>
          <ul>{analysis.checks_needed.map((c, i) => <li key={i}>{c}</li>)}</ul>

          <h3>개선과제</h3>
          <ol>
            {[...analysis.actions]
              .sort((a, b) => Object.keys(PRIORITY).indexOf(a.priority) - Object.keys(PRIORITY).indexOf(b.priority))
              .map((a, i) => (
                <li key={i}>
                  <strong>[{PRIORITY[a.priority]}] {a.title}</strong> · 담당: {a.owner}
                  <div>{a.detail}</div>
                  <div className={styles.meta}>효과 측정: {a.success_criterion}</div>
                </li>
              ))}
          </ol>
          <div className={styles.meta}>{item.model} · {item.created_at.replace('T', ' ').slice(0, 19)}</div>
        </div>
      )}
    </>
  )
}
