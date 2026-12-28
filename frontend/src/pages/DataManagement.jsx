import { useState } from 'react'
import { request, useApi } from '../api/client.js'
import { issueCount, number, won } from '../components/format.js'
import { Card, Kpi, Note, PageHead, Status, Table } from '../components/ui.jsx'
import styles from '../components/ui.module.css'

const SEVERITY = { error: '오류(제외)', conflict: '충돌', duplicate: '중복', warning: '주의' }
const SOURCE = { upload: '업로드', folder: '폴더', cli: '명령행' }

export default function DataManagement() {
  const { data, error, reload } = useApi('/data')
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)

  async function upload(event) {
    event.preventDefault()
    const form = event.currentTarget
    const body = new FormData()
    body.append('file', file)
    setBusy(true)
    try {
      const batch = await request('/upload', { method: 'POST', body })
      setResult(batch.status === 'rejected'
        ? { tone: 'error', text: `처리 거부: ${batch.message}` }
        : {
          tone: 'success',
          text: `${batch.file_name}: 입력 ${batch.source_rows}행, 저장 ${batch.accepted_rows}, 중복 ${batch.duplicate_rows}, 충돌 ${batch.conflict_rows}, 제외 ${batch.rejected_rows} (${batch.duration_ms}ms)`,
        })
      form.reset()
      setFile(null)
      reload()
    } catch (e) {
      setResult({ tone: 'error', text: e.message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHead title="Data Management" />
      <Card title="CSV 업로드">
        {result && <Note tone={result.tone}>{result.text}</Note>}
        <form onSubmit={upload} className={styles.toolbar}>
          <input type="file" accept=".csv" onChange={(e) => setFile(e.target.files[0] ?? null)} />
          <button disabled={!file || busy}>{busy ? '처리 중…' : '업로드'}</button>
        </form>
      </Card>
      {!data ? <Status error={error} /> : (
        <>
          <div className={styles.cards}>
            <Kpi label="저장 행 수" value={number(data.range.rows)} />
            <Kpi label="점포 수" value={data.store_count} />
            <Kpi label="데이터 기간" value={data.range.last_date ?? '-'} sub={data.range.first_date ? `${data.range.first_date}부터` : ''} />
            <Kpi label="점포·전체 합계 차이" value={won(data.store_reconciliation.difference)} />
          </div>
          <Card title="수집 이력과 합계 대조">
            <Table rowKey="id" rows={data.batches} columns={[
              { key: 'file_name', label: '파일' },
              { key: 'source', label: '경로', render: (b) => SOURCE[b.source] },
              { key: 'status', label: '상태', render: (b) => (b.status === 'processed' ? '완료' : `거부: ${b.message}`) },
              { key: 'rows', label: '입력/저장/중복/충돌/제외', num: true, render: (b) => `${b.source_rows} / ${b.accepted_rows} / ${b.duplicate_rows} / ${b.conflict_rows} / ${b.rejected_rows}` },
              { key: 'src', label: '원본 합계', num: true, render: (b) => won(b.reconciliation.source_sales) },
              { key: 'dup', label: '중복 금액', num: true, render: (b) => won(b.reconciliation.duplicate_sales) },
              { key: 'con', label: '충돌 금액', num: true, render: (b) => won(b.reconciliation.conflict_sales) },
              { key: 'rej', label: '제외 금액', num: true, render: (b) => won(b.reconciliation.rejected_sales) },
              { key: 'sto', label: '저장 합계', num: true, render: (b) => won(b.reconciliation.stored_sales) },
              { key: 'dif', label: '차이', num: true, render: (b) => won(b.reconciliation.difference) },
              { key: 'unk', label: '금액 불명', num: true, render: (b) => b.reconciliation.unknown_sales_rows },
              { key: 'duration_ms', label: '처리 시간', num: true, render: (b) => `${b.duration_ms}ms` },
              { key: 'started_at', label: '처리 시각', render: (b) => b.started_at.replace('T', ' ').slice(0, 19) },
            ]} />
          </Card>
          <Card title={`검증 결과 · 오류 및 중복 이력 (${issueCount(data)})`}>
            <Table rowKey="id" rows={data.issues} empty="기록된 오류가 없습니다." columns={[
              { key: 'file_name', label: '파일' },
              { key: 'line_no', label: '행', num: true },
              { key: 'severity', label: '구분', render: (i) => SEVERITY[i.severity] },
              { key: 'store_id', label: '점포' },
              { key: 'date', label: '일자' },
              { key: 'message', label: '사유' },
            ]} />
          </Card>
          <Card title="AI 호출 이력 (최근 100건)">
            <Table rowKey="id" rows={data.ai_runs} empty="AI 호출 이력이 없습니다." columns={[
              { key: 'started_at', label: '시각', render: (r) => r.started_at.replace('T', ' ').slice(0, 19) },
              { key: 'week_start', label: '주차' },
              { key: 'scope', label: '대상', render: (r) => (r.scope === 'week' ? '주차 전체' : r.store_name) },
              { key: 'status', label: '결과', render: (r) => (r.status === 'success' ? '성공' : '실패') },
              { key: 'attempts', label: '시도', num: true, render: (r) => r.attempts.length },
              { key: 'tokens', label: '입력/출력 토큰', num: true, render: (r) => `${number(r.input_tokens)} / ${number(r.output_tokens)}` },
              { key: 'duration_ms', label: '소요 시간', num: true, render: (r) => `${number(r.duration_ms / 1000, 1)}초` },
              { key: 'error', label: '실패 원인' },
            ]} />
          </Card>
        </>
      )}
    </>
  )
}
