import { useState } from 'react'
import { Link } from 'react-router-dom'
import { areaName, LEVEL_ORDER, LEVELS, percent } from '../components/format.js'
import { AiControls, AiResult, useAnalysis } from '../components/ai.jsx'
import { Badge, Card, Note, PageHead, Status, Table } from '../components/ui.jsx'
import { useWeek, WeekNotice, WeekSelect } from '../components/week.jsx'

export default function Alerts() {
  const week = useWeek()
  const [level, setLevel] = useState('alerted')
  const { data } = week
  const ai = useAnalysis(week.selected)

  const stores = (data?.stores ?? [])
    .filter((s) => (level === 'all' ? true : level === 'alerted' ? s.alert.level !== 'normal' : s.alert.level === level))
    .sort((a, b) => LEVEL_ORDER[a.alert.level] - LEVEL_ORDER[b.alert.level] || a.store_id.localeCompare(b.store_id))

  return (
    <>
      <PageHead title="Alerts">
        <select aria-label="등급" value={level} onChange={(e) => setLevel(e.target.value)}>
          <option value="alerted">이상 점포</option>
          <option value="all">전체 점포</option>
          {Object.entries(LEVELS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <WeekSelect {...week} />
      </PageHead>
      {week.empty && <Note>저장된 데이터가 없습니다.</Note>}
      {!data && !week.empty && <Status error={week.error} />}
      {data && (
        <>
          <WeekNotice data={data} />
          <AiControls {...ai} />
          {stores.length === 0 && <Note>해당하는 점포가 없습니다.</Note>}
          {stores.map((s) => (
            <Card key={s.store_id}>
              <h2>
                <Badge level={s.alert.level} />{' '}
                <Link to={`/stores/${s.store_id}`}>{s.store_name}</Link> · {areaName(s.area_id)}
              </h2>
              <Table rowKey="metric" rows={s.alert.reasons} empty="경고 사유가 없습니다." columns={[
                { key: 'label', label: '지표' },
                { key: 'level', label: '등급', render: (r) => <Badge level={r.level} /> },
                { key: 'value', label: '점포 값', num: true, render: (r) => percent(r.value) },
                { key: 'bound', label: '기준', num: true, render: (r) => percent(r.bound) },
                { key: 'region', label: '같은 권역', num: true, render: (r) => percent(r.region_value) },
              ]} />
              {ai.data?.stores[s.store_id] && (
                <details>
                  <summary>AI 원인 가설 및 개선과제</summary>
                  <AiResult item={ai.data.stores[s.store_id]} />
                </details>
              )}
            </Card>
          ))}
        </>
      )}
    </>
  )
}
