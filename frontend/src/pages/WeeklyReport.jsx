import { useEffect, useState } from 'react'
import { useApi } from '../api/client.js'
import { AiControls, useAnalysis } from '../components/ai.jsx'
import { Card, Note, PageHead, Status } from '../components/ui.jsx'
import styles from '../components/ui.module.css'
import page from './WeeklyReport.module.css'

export default function WeeklyReport() {
  const { data, error, reload } = useApi('/reports')
  const [week, setWeek] = useState('')
  const [reportId, setReportId] = useState(null)

  const reports = data?.reports ?? []
  const weeks = [...new Set(reports.map((r) => r.week_start))]
  const selectedWeek = weeks.includes(week) ? week : weeks[0]
  const versions = reports.filter((r) => r.week_start === selectedWeek)
  const report = versions.find((r) => r.id === reportId) ?? versions[0]

  const ai = useAnalysis(selectedWeek)
  const running = ai.data?.ai.running
  // Reports are regenerated on the server; refresh the list while AI is working.
  useEffect(() => {
    reload()
  }, [running, reload])

  if (!data) return <Status error={error} />

  return (
    <>
      <PageHead title="Weekly Report">
        {report && (
          <>
            <select aria-label="주차" value={selectedWeek} onChange={(e) => { setWeek(e.target.value); setReportId(null) }}>
              {weeks.map((w) => <option key={w} value={w}>{w} 주</option>)}
            </select>
            <select aria-label="버전" value={report.id} onChange={(e) => setReportId(Number(e.target.value))}>
              {versions.map((r, i) => (
                <option key={r.id} value={r.id}>버전 {r.version}{i === 0 ? ' (최신)' : ''}</option>
              ))}
            </select>
            <a className={page.download} href={`/api/reports/${report.id}/html?download=1`}>다운로드</a>
          </>
        )}
      </PageHead>

      {!report && <Note>완료된 주차(월~일)가 없어 생성된 보고서가 없습니다.</Note>}
      {report && (
        <>
          <div className={styles.note}>
            생성 {report.created_at.replace('T', ' ').slice(0, 19)} · AI 분석 {report.ai_analyzed}/{report.ai_expected}건 반영
          </div>
          {report.ai_analyzed < report.ai_expected && <AiControls {...ai} />}
          <Card>
            <iframe className={page.frame} sandbox="" title="주간 경영 보고서" src={`/api/reports/${report.id}/html`} />
          </Card>
          <Note>PDF가 필요하면 내려받은 파일을 브라우저에서 열어 인쇄(PDF로 저장)하세요.</Note>
        </>
      )}
    </>
  )
}
