import { Link } from 'react-router-dom'
import { useApi } from '../api/client.js'
import { achievementColor, areaName, issueCount, LEVEL_ORDER, number, percent, won } from '../components/format.js'
import { AiControls, AiResult, useAnalysis } from '../components/ai.jsx'
import { Badge, Card, Kpi, Note, PageHead, Status, Table } from '../components/ui.jsx'
import { useWeek, WeekNotice, WeekSelect } from '../components/week.jsx'
import styles from '../components/ui.module.css'
import page from './Board.module.css'

const SEVERITY = { error: '오류(제외)', conflict: '충돌', duplicate: '중복', warning: '주의' }
const SECTIONS = [
  ['input', '① 입력 현황'],
  ['scores', '② 점포별 성적표'],
  ['alerts', '③ 경고 목록'],
  ['ai', '④ AI 보고서와 근거'],
  ['history', '⑤ 오류·처리 이력'],
]
// The demo cases run on their own servers so that they never mix with the real data.
const VIEWS = [
  { label: '실제 데이터', port: '8000', path: '/board' },
  { label: '시연 1·3 정상 입력·조건 변경', port: '8001', path: '/board?week=2027-01-18' },
  { label: '시연 2 오류·중복', port: '8001', path: '/board?week=2027-01-25' },
  { label: '시연 4 AI 실패', port: '8002', path: '/board' },
]

function ViewSwitch({ week }) {
  const { protocol, hostname, port } = window.location
  const isCurrent = (view) => view.port === port
    && (port !== '8001' || view.path.endsWith(week ?? ''))
  return (
    <div className={page.views}>
      {VIEWS.map((view) => (
        <a key={view.label} className={isCurrent(view) ? page.current : undefined}
          href={`${protocol}//${hostname}:${view.port}${view.path}`}>
          {view.label}
        </a>
      ))}
      <small>시연 화면은 8001·8002 서버가 켜져 있어야 열립니다.</small>
    </div>
  )
}

// What the server does with each problem (ingest/validator.py, kpi/metrics.py).
const RULES = [
  ['고객 수 0', '점포 객단가는 N/A입니다. 매출은 저장하고 합산하므로 권역·전체 객단가에도 포함됩니다.'],
  ['비용 누락', '0으로 채우지 않습니다. 해당 비용 비율, 총비용, 운영손익, 이익률이 N/A입니다. 매출은 유지합니다.'],
  ['인건비 불일치', '근무시간 × 시급과 다르면 인건비율과 손익을 N/A로 처리합니다.'],
  ['동일한 행 반복', '한 번만 저장하고 중복으로 기록합니다.'],
  ['같은 점포·일자, 다른 값', '기존 값을 유지하고 충돌로 기록합니다.'],
  ['총매출 ≠ 이용 + 식음료', '저장하지 않고 오류로 기록합니다.'],
]

export default function Board() {
  const week = useWeek()
  const status = useApi('/data')
  const { data } = week
  const ai = useAnalysis(week.selected)

  if (week.empty) {
    return (
      <>
        <PageHead title="필수 구현 한눈에 보기" />
        <ViewSwitch />
        <Note>저장된 데이터가 없습니다. <Link to="/data">Data Management</Link>에서 CSV를 업로드하세요.</Note>
      </>
    )
  }
  if (!data || !status.data) return <Status error={week.error ?? status.error} />

  const input = status.data
  const difference = input.store_reconciliation.difference
  const stores = [...data.stores]
    .sort((a, b) => LEVEL_ORDER[a.alert.level] - LEVEL_ORDER[b.alert.level] || a.store_id.localeCompare(b.store_id))
  const alerted = stores.filter((s) => s.alert.level === 'critical' || s.alert.level === 'warning')

  return (
    <>
      <PageHead title="필수 구현 한눈에 보기"><WeekSelect {...week} /></PageHead>
      <ViewSwitch week={week.selected} />
      <nav className={page.jump}>
        {SECTIONS.map(([id, label]) => <a key={id} href={`#${id}`}>{label}</a>)}
      </nav>
      <WeekNotice data={data} />

      <section id="input">
        <h2 className={page.heading}>① 입력 현황</h2>
        <div className={styles.cards}>
          <Kpi label="저장 행 수" value={number(input.range.rows)} />
          <Kpi label="점포 수" value={input.store_count} />
          <Kpi label="마지막 데이터" value={input.range.last_date ?? '-'} sub={input.range.first_date ? `${input.range.first_date}부터` : ''} />
          <Kpi label="점포·전체 합계 차이" value={won(difference)} sub={difference === 0 ? '일치' : '불일치, 확인 필요'}
            color={difference === 0 ? undefined : 'var(--critical)'} />
        </div>
        <Card title="처리 기준">
          <dl className={page.rules}>
            {RULES.map(([name, rule]) => <div key={name}><dt>{name}</dt><dd>{rule}</dd></div>)}
          </dl>
        </Card>
      </section>

      <section id="scores">
        <h2 className={page.heading}>② 점포별 성적표</h2>
        <Card>
          <div className={page.scroll}>
            <Table rowKey="store_id" rows={stores} columns={[
              { key: 'store_name', label: '점포', render: (s) => <Link to={`/stores/${s.store_id}`}>{s.store_name}</Link> },
              { key: 'level', label: '등급', render: (s) => <Badge level={s.alert.level} /> },
              { key: 'sales', label: '매출', num: true, render: (s) => won(s.kpis.total_sales) },
              {
                key: 'target', label: '목표 달성률', num: true,
                render: (s) => <span style={{ color: achievementColor(s.kpis.target_achievement) }}>{percent(s.kpis.target_achievement)}</span>,
              },
              { key: 'ticket', label: '객단가', num: true, render: (s) => won(s.kpis.average_ticket) },
              { key: 'labor', label: '인건비율', num: true, render: (s) => percent(s.kpis.labor_cost_rate) },
              { key: 'profit', label: '운영손익', num: true, render: (s) => won(s.kpis.operating_profit) },
            ]} />
          </div>
        </Card>
      </section>

      <section id="alerts">
        <h2 className={page.heading}>③ 경고 목록 ({alerted.length}곳)</h2>
        <Card>
          {alerted.length === 0 && <Note>경고 점포가 없습니다.</Note>}
          <div className={page.scroll}>
            {alerted.map((s) => (
              <div key={s.store_id} className={page.alert}>
                <Badge level={s.alert.level} />
                <Link to={`/stores/${s.store_id}`}>{s.store_name}</Link>
                <span>{areaName(s.area_id)}</span>
                <span className={page.reason}>{s.alert.reasons.map((r) => r.message).join(' · ')}</span>
              </div>
            ))}
          </div>
        </Card>
      </section>

      <section id="ai">
        <h2 className={page.heading}>④ AI 보고서와 근거</h2>
        <Card title="주간 요약">
          <AiControls {...ai} />
          <AiResult item={ai.data?.summary} stores={data.stores} areas={data.areas} />
        </Card>
        {alerted.some((s) => ai.data?.stores[s.store_id]) && (
          <Card title="점포별 원인 가설·개선과제·근거">
            {alerted.filter((s) => ai.data.stores[s.store_id]).map((s) => (
              <details key={s.store_id} className={page.store}>
                <summary><Badge level={s.alert.level} /> {s.store_name}</summary>
                <AiResult item={ai.data.stores[s.store_id]} />
              </details>
            ))}
          </Card>
        )}
      </section>

      <section id="history">
        <h2 className={page.heading}>⑤ 오류·처리 이력</h2>
        <Card title={`오류·중복·주의 (${issueCount(input)})`}>
          <div className={page.scroll}>
            <Table rowKey="id" rows={input.issues} empty="기록된 오류가 없습니다." columns={[
              { key: 'severity', label: '구분', render: (i) => SEVERITY[i.severity] },
              { key: 'store_id', label: '점포' },
              { key: 'date', label: '일자' },
              { key: 'message', label: '사유' },
              { key: 'file_name', label: '파일' },
              { key: 'line_no', label: '행', num: true },
            ]} />
          </div>
        </Card>
        <Card title="AI 호출 이력 (실패·재시도 확인)">
          <div className={page.scroll}>
            <Table rowKey="id" rows={input.ai_runs} empty="AI 호출 이력이 없습니다." columns={[
              { key: 'status', label: '결과', render: (r) => (r.status === 'success' ? '성공' : '실패') },
              { key: 'attempts', label: '시도', num: true, render: (r) => r.attempts.length },
              { key: 'error', label: '실패 원인' },
              { key: 'week_start', label: '주차' },
              { key: 'scope', label: '대상', render: (r) => (r.scope === 'week' ? '주차 전체' : r.store_name) },
              { key: 'started_at', label: '시각', render: (r) => r.started_at.replace('T', ' ').slice(0, 19) },
            ]} />
          </div>
        </Card>
        <Card title="파일 처리 이력">
          <div className={page.scroll}>
            <Table rowKey="id" rows={input.batches} columns={[
              { key: 'file_name', label: '파일' },
              { key: 'status', label: '상태', render: (b) => (b.status === 'processed' ? '완료' : `거부: ${b.message}`) },
              { key: 'rows', label: '입력/저장/중복/충돌/제외', num: true, render: (b) => `${b.source_rows} / ${b.accepted_rows} / ${b.duplicate_rows} / ${b.conflict_rows} / ${b.rejected_rows}` },
              { key: 'dif', label: '합계 차이', num: true, render: (b) => won(b.reconciliation.difference) },
              { key: 'started_at', label: '처리 시각', render: (b) => b.started_at.replace('T', ' ').slice(0, 19) },
            ]} />
          </div>
        </Card>
      </section>
    </>
  )
}
