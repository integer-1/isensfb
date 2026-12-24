import { Link, useParams } from 'react-router-dom'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi } from '../api/client.js'
import {
  areaName, change, EXTRA_KPIS, GROWTH_KPIS, KPI_COLUMNS, manwon, won,
} from '../components/format.js'
import { Badge, Card, Note, PageHead, Status, Table } from '../components/ui.jsx'

export default function StoreDetail() {
  const { storeId } = useParams()
  const { data, error } = useApi(`/stores/${encodeURIComponent(storeId)}`)
  if (!data) return <Status error={error} />

  const latest = [...data.history].reverse().find((w) => w.status === 'complete') ?? data.history.at(-1)
  const compare = [...KPI_COLUMNS, ...EXTRA_KPIS].map((c) => ({
    ...c,
    store: c.format(latest.kpis[c.key]),
    // Area totals are not comparable to one store, so only ratios and per-unit values are shown.
    area: ['total_sales', 'customer_count', 'total_cost', 'operating_profit', 'food_gross_profit'].includes(c.key)
      ? '-' : c.format(latest.area_kpis[c.key]),
  }))

  return (
    <>
      <PageHead title={`${data.store_name} (${areaName(data.area_id)})`}>
        <Link to="/stores">← 목록</Link>
      </PageHead>

      <Card title={`${latest.week_start} 주 KPI 성적표`}>
        <p><Badge level={latest.alert.level} /> {latest.status === 'incomplete' && '(미완료 주차, 잠정)'}</p>
        {latest.alert.reasons.map((r) => (
          <Note key={r.metric} tone={r.level === 'critical' ? 'error' : 'note'}>{r.message}</Note>
        ))}
        {latest.alert.unavailable.length > 0 && <Note>일부 지표는 데이터가 없어 판정하지 못했습니다.</Note>}
        <Table rowKey="key" rows={compare} columns={[
          { key: 'label', label: '지표' },
          { key: 'store', label: '이 점포', num: true },
          { key: 'area', label: '같은 권역', num: true },
        ]} />
      </Card>

      <Card title="일별 매출">
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={data.daily}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} />
            <YAxis tickFormatter={manwon} width={60} />
            <Tooltip formatter={won} />
            <Legend />
            <Line isAnimationActive={false} dataKey="total_sales" name="매출" stroke="var(--main-strong)" strokeWidth={2} dot={false} />
            <Line isAnimationActive={false} dataKey="target_sales" name="목표" stroke="#8c8c86" strokeDasharray="4 4" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </Card>

      <Card title="주차별 추이">
        <Table rowKey="week_start" rows={[...data.history].reverse()} columns={[
          { key: 'week_start', label: '주차', render: (w) => `${w.week_start}${w.status === 'incomplete' ? ' (미완료)' : ''}` },
          { key: 'level', label: '등급', render: (w) => <Badge level={w.alert.level} /> },
          { key: 'sales', label: '총매출', num: true, render: (w) => won(w.kpis.total_sales) },
          ...GROWTH_KPIS.map((g) => ({ key: g.key, label: g.label, num: true, render: (w) => change(w.kpis[g.key]) })),
        ]} />
      </Card>
    </>
  )
}
