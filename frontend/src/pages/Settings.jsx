import { useState } from 'react'
import { sendJson, useApi } from '../api/client.js'
import { won } from '../components/format.js'
import { Card, Note, PageHead, Status, Table } from '../components/ui.jsx'
import styles from '../components/ui.module.css'

function ThresholdRow({ item, onSave }) {
  const [normal, setNormal] = useState(String(item.normal))
  const [warning, setWarning] = useState(String(item.warning))
  const sign = item.higher_is_better ? '이상' : '이하'
  const submit = (e) => {
    e.preventDefault()
    onSave(() => sendJson(`/settings/thresholds/${item.metric}`, 'PUT', {
      normal: Number(normal), warning: Number(warning),
    }), `${item.label} 기준을 저장했습니다.`)
  }
  return (
    <form onSubmit={submit} className={styles.toolbar} style={{ marginBottom: 8 }}>
      <strong style={{ width: 170 }}>{item.label}</strong>
      <label>정상 <input type="number" step="any" required value={normal} onChange={(e) => setNormal(e.target.value)} style={{ width: 80 }} />% {sign}</label>
      <label>주의 <input type="number" step="any" required value={warning} onChange={(e) => setWarning(e.target.value)} style={{ width: 80 }} />% {sign}</label>
      <button>저장</button>
    </form>
  )
}

export default function Settings() {
  const { data, error, reload } = useApi('/settings')
  const [message, setMessage] = useState(null)
  const [target, setTarget] = useState({ store_id: '', daily_target: '', effective_from: '' })

  async function save(action, success) {
    try {
      await action()
      setMessage({ tone: 'success', text: success })
      reload()
    } catch (e) {
      setMessage({ tone: 'error', text: e.message })
    }
  }

  if (!data) return <Status error={error} />

  const submitTarget = (restore) => {
    if (!target.store_id || !target.effective_from || (!restore && target.daily_target === '')) {
      setMessage({ tone: 'error', text: '점포, 적용 시작일, 일 목표를 입력하세요.' })
      return
    }
    save(() => sendJson('/settings/targets', 'POST', {
      ...target, daily_target: restore ? null : Number(target.daily_target),
    }), restore ? '원본 목표로 복원했습니다.' : '목표를 저장했습니다.')
  }
  const update = (key) => (e) => setTarget({ ...target, [key]: e.target.value })

  return (
    <>
      <PageHead title="Settings" />
      {message && <Note tone={message.tone}>{message.text}</Note>}
      <Card title="KPI 경고 기준 (가상 설정)">
        {data.thresholds.map((t) => (
          <ThresholdRow key={`${t.metric}-${t.normal}-${t.warning}`} item={t} onSave={save} />
        ))}
        <Note>저장하면 모든 주차의 판정이 새 기준으로 다시 계산됩니다.</Note>
      </Card>
      <Card title="점포별 일 목표 매출">
        <form className={styles.toolbar} onSubmit={(e) => { e.preventDefault(); submitTarget(false) }}>
          <select aria-label="점포" value={target.store_id} onChange={update('store_id')}>
            <option value="">점포 선택</option>
            {data.stores.map((s) => <option key={s.store_id} value={s.store_id}>{s.store_name}</option>)}
          </select>
          <label>적용 시작일 <input type="date" value={target.effective_from} onChange={update('effective_from')} /></label>
          <label>일 목표 <input type="number" min="0" step="1" value={target.daily_target} onChange={update('daily_target')} />원</label>
          <button>저장</button>
          <button type="button" className="secondary" onClick={() => submitTarget(true)}>원본 목표 복원</button>
        </form>
        <p>CSV의 원본 목표는 보존됩니다. 같은 날짜에는 가장 최근에 저장한 변경이 적용됩니다.</p>
        <Table rowKey="id" rows={data.target_changes} empty="변경 이력이 없습니다." columns={[
          { key: 'store_name', label: '점포' },
          { key: 'effective_from', label: '적용 시작일' },
          { key: 'daily_target', label: '일 목표', num: true, render: (c) => (c.daily_target === null ? '원본 복원' : won(c.daily_target)) },
          { key: 'changed_at', label: '변경 시각', render: (c) => c.changed_at.replace('T', ' ').slice(0, 19) },
        ]} />
      </Card>
      <Card title="AI 연결 및 실행 상태">
        <p>API 키(ANTHROPIC_API_KEY): {data.ai.key_configured ? '설정됨' : '없음 (AI 미연결)'}</p>
        <p>모델: {data.ai.model}</p>
        <p>실행 이력은 Data Management에서 확인합니다.</p>
      </Card>
    </>
  )
}
