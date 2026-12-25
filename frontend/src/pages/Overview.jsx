import { Link } from 'react-router-dom'
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { useApi } from '../api/client.js'
import { achievementColor, areaName, change, LEVEL_ORDER, manwon, number, percent, won } from '../components/format.js'
import { AiControls, AiResult, useAnalysis } from '../components/ai.jsx'
import { Badge, Card, Kpi, Note, PageHead, ReferenceProfit, Status, Table } from '../components/ui.jsx'
import { useWeek, WeekNotice, WeekSelect } from '../components/week.jsx'
import styles from '../components/ui.module.css'

const SALES = 'var(--main-strong)'
const TARGET = '#8c8c86'

function SalesChart({ type, rows }) {
  const Chart = type === 'line' ? LineChart : BarChart
  return (
    <ResponsiveContainer width="100%" height={260}>
      <Chart data={rows}>
        <CartesianGrid strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="label" tickFormatter={(v) => v.slice(5)} />
        <YAxis tickFormatter={manwon} width={70} />
        <Tooltip formatter={won} />
        <Legend />
        {type === 'line' ? (
          <>
            <Line isAnimationActive={false} dataKey="total_sales" name="매출" stroke={SALES} strokeWidth={2} dot={false} />
            <Line isAnimationActive={false} dataKey="target_sales" name="목표" stroke={TARGET} strokeDasharray="4 4" dot={false} />
          </>
        ) : (
          <>
            <Bar isAnimationActive={false} dataKey="total_sales" name="매출" fill={SALES} />
            <Bar isAnimationActive={false} dataKey="target_sales" name="목표" fill="#d6d6cf" />
          </>
        )}
      </Chart>
    </ResponsiveContainer>
  )
}

export default function Overview() {
  const week = useWeek()
  const trend = useApi('/trend')
  const status = useApi('/data')
  const { data } = week
  const ai = useAnalysis(week.selected)

  if (week.empty) {
    return (
      <>
        <PageHead title="Overview" />
        <Note>저장된 데이터가 없습니다. <Link to="/data">Data Management</Link>에서 CSV를 업로드하세요.</Note>
      </>
    )
  }
  if (!data || !trend.data || !status.data) {
    return <Status error={week.error ?? trend.error ?? status.error} />
  }

  const total = data.overall
  const alerted = data.stores
    .filter((s) => s.alert.level !== 'normal')
    .sort((a, b) => LEVEL_ORDER[a.alert.level] - LEVEL_ORDER[b.alert.level])
  const count = (level) => data.stores.filter((s) => s.alert.level === level).length
  const areas = Object.entries(data.areas).map(([id, k]) => ({ id, ...k }))
  const last = status.data.batches[0]

  return (
    <>
      <PageHead title="Overview"><WeekSelect {...week} /></PageHead>
      <WeekNotice data={data} />
      <div className={styles.cards}>
        <Kpi label="가맹점 합산 매출" value={won(total.total_sales)} sub={`전주 대비 ${change(total.sales_growth)}`} />
        <Kpi label="목표 달성률" color={achievementColor(total.target_achievement)} value={percent(total.target_achievement)} />
        <Kpi label="이용 고객 수" value={number(total.customer_count)} sub={`전주 대비 ${change(total.customer_growth)}`} />
        <Kpi label="객단가" value={won(total.average_ticket)} />
        <Kpi label="운영손익" value={won(total.operating_profit)} sub={`이익률 ${percent(total.operating_margin)}`} />
        <Kpi label="인건비율" value={percent(total.labor_cost_rate)} />
        <Kpi label="식음료 원가율" value={percent(total.food_cost_rate)} />
        <Kpi label="근무시간당 매출" value={won(total.sales_per_work_hour)} />
        <Kpi label="총 점포 수" value={`${data.stores.length}개`} />
      </div>
      <ReferenceProfit value={total.reference_profit} />

      <div className={styles.columns}>
        <Card title="일별 매출 추이"><SalesChart type="line" rows={trend.data.daily} /></Card>
        <Card title="주별 매출 추이 (미완료 주차는 일부 일자만 합산)">
          <SalesChart type="bar" rows={trend.data.weekly} />
        </Card>
      </div>

      <Card title="지역별 실적">
        <Table rowKey="id" rows={areas} columns={[
          { key: 'id', label: '권역', render: (r) => areaName(r.id) },
          { key: 's', label: '매출', num: true, render: (r) => won(r.total_sales) },
          { key: 'a', label: '목표 달성률', num: true, render: (r) => <span style={{ color: achievementColor(r.target_achievement), fontWeight: 700 }}>{percent(r.target_achievement)}</span> },
          { key: 'g', label: '전주 대비', num: true, render: (r) => change(r.sales_growth) },
          { key: 'm', label: '운영이익률', num: true, render: (r) => percent(r.operating_margin) },
          { key: 'l', label: '인건비율', num: true, render: (r) => percent(r.labor_cost_rate) },
        ]} />
      </Card>

      <div className={styles.columns}>
        <Card title={`이상 점포 현황: 위험 ${count('critical')} · 주의 ${count('warning')} · 정상 ${count('normal')}`}>
          <Table rowKey="store_id" rows={alerted.slice(0, 8)} empty="이상 점포가 없습니다." columns={[
            { key: 'n', label: '점포', render: (r) => <Link to={`/stores/${r.store_id}`}>{r.store_name}</Link> },
            { key: 'l', label: '등급', render: (r) => <Badge level={r.alert.level} /> },
            { key: 'r', label: '사유', render: (r) => r.alert.reasons.map((x) => x.label).join(', ') },
          ]} />
          <p><Link to={`/alerts?week=${data.week_start}`}>전체 경고 보기 ({alerted.length})</Link></p>
        </Card>
        <Card title="데이터 처리 상태">
          <p>저장 {number(status.data.range.rows)}행 · 점포 {status.data.store_count}개 · {status.data.range.first_date} ~ {status.data.range.last_date}</p>
          <p>오류 {status.data.issue_counts.error ?? 0} · 충돌 {status.data.issue_counts.conflict ?? 0} · 중복 {status.data.issue_counts.duplicate ?? 0} · 주의 {status.data.issue_counts.warning ?? 0}</p>
          {last && <p>최근 처리: {last.file_name} ({last.status === 'processed' ? '완료' : '거부'}, {last.started_at.replace('T', ' ').slice(0, 19)})</p>}
          <p>점포 합계와 전체 합계 차이: {won(status.data.store_reconciliation.difference)}</p>
          <p>AI 실행 상태: {!ai.data?.ai.key_configured ? '미연결' : ai.data.ai.running ? '실행 중' : '연결됨 (대기)'}</p>
        </Card>
      </div>

      <Card title={`AI 경영 분석 요약 (${data.week_start} 주)`}>
        <AiControls {...ai} />
        <AiResult item={ai.data?.summary} stores={data.stores} areas={data.areas} />
      </Card>
    </>
  )
}
