import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useApi } from '../api/client.js'
import { areaName, KPI_COLUMNS } from '../components/format.js'
import { Badge, Card, Note, PageHead, Status, Table } from '../components/ui.jsx'
import { useWeek, WeekNotice, WeekSelect } from '../components/week.jsx'

// Metrics that have an alert threshold get a coloured value in the weekly scorecard.
const toColumns = (withLevels) => KPI_COLUMNS.map((c) => ({
  key: c.key,
  label: c.label,
  num: true,
  render: (r) => {
    const level = withLevels ? r.alert?.metrics[c.key] : undefined
    const text = c.format(r.kpis[c.key])
    return level && level !== 'normal' ? <span style={{ color: `var(--${level})`, fontWeight: 700 }}>{text}</span> : text
  },
}))

export default function StorePerformance() {
  const week = useWeek()
  const [mode, setMode] = useState('week')
  const [area, setArea] = useState('')
  const [range, setRange] = useState({ start: '', end: '' })
  const custom = mode === 'period' && range.start && range.end
  const period = useApi(custom ? `/period?start=${range.start}&end=${range.end}` : null)

  const source = mode === 'week' ? week.data : period.data
  const stores = (source?.stores ?? []).filter((s) => !area || s.area_id === area)
  const areaRows = Object.entries(source?.areas ?? {})
    .filter(([id]) => !area || id === area)
    .map(([id, kpis]) => ({ id, kpis }))
  const areaIds = Object.keys((week.data ?? {}).areas ?? {})

  const nameColumns = [
    { key: 'name', label: '점포', render: (r) => <Link to={`/stores/${r.store_id}`}>{r.store_name}</Link> },
    { key: 'area', label: '권역', render: (r) => areaName(r.area_id) },
    ...(mode === 'week' ? [{ key: 'level', label: '등급', render: (r) => <Badge level={r.alert.level} /> }] : []),
  ]

  return (
    <>
      <PageHead title="Store Performance">
        <select aria-label="조회 방식" value={mode} onChange={(e) => setMode(e.target.value)}>
          <option value="week">주차별</option>
          <option value="period">기간 지정</option>
        </select>
        {mode === 'week' ? <WeekSelect {...week} /> : (
          <>
            <input type="date" aria-label="시작일" value={range.start} onChange={(e) => setRange({ ...range, start: e.target.value })} />
            <input type="date" aria-label="종료일" value={range.end} onChange={(e) => setRange({ ...range, end: e.target.value })} />
          </>
        )}
        <select aria-label="권역" value={area} onChange={(e) => setArea(e.target.value)}>
          <option value="">전체 권역</option>
          {areaIds.map((id) => <option key={id} value={id}>{areaName(id)}</option>)}
        </select>
      </PageHead>

      {mode === 'period' && <Note>기간 지정 조회는 KPI만 표시합니다. 등급 판정은 주차별 기준입니다.</Note>}
      {mode === 'period' && !custom && <Note>시작일과 종료일을 선택하세요.</Note>}
      {mode === 'week' && week.data && <WeekNotice data={week.data} />}
      {week.empty && <Note>저장된 데이터가 없습니다.</Note>}
      {(mode === 'week' || custom) && !source && !week.empty && <Status error={mode === 'week' ? week.error : period.error} />}

      {source && (
        <>
          <Card title="지역별 실적">
            <Table rowKey="id" rows={areaRows} columns={[
              { key: 'area', label: '권역', render: (r) => areaName(r.id) },
              ...toColumns(false),
            ]} />
          </Card>
          <Card title="점포별 KPI 성적표">
            <Table rowKey="store_id" rows={stores} columns={[...nameColumns, ...toColumns(mode === 'week')]} />
          </Card>
        </>
      )}
    </>
  )
}
