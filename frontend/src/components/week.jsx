import { useSearchParams } from 'react-router-dom'
import { useApi } from '../api/client.js'
import { Note } from './ui.jsx'

/** The selected week (from ?week=), defaulting to the latest complete one. */
export function useWeek() {
  const [params, setParams] = useSearchParams()
  const weeks = useApi('/weeks')
  const list = weeks.data ?? []
  const fallback = [...list].reverse().find((w) => w.status === 'complete') ?? list.at(-1)
  const requested = params.get('week')
  const selected = list.some((w) => w.week_start === requested) ? requested : fallback?.week_start
  const week = useApi(selected ? `/weeks/${selected}` : null)
  const setSelected = (value) => setParams({ week: value })
  return {
    weeks: list,
    selected,
    setSelected,
    data: week.data,
    error: weeks.error ?? week.error,
    empty: weeks.data !== null && list.length === 0,
  }
}

export function WeekSelect({ weeks, selected, setSelected }) {
  if (!weeks.length) return null
  return (
    <select aria-label="주차 선택" value={selected} onChange={(e) => setSelected(e.target.value)}>
      {[...weeks].reverse().map((w) => (
        <option key={w.week_start} value={w.week_start}>
          {w.week_start} 주{w.status === 'incomplete' ? ' (미완료)' : ''}
        </option>
      ))}
    </select>
  )
}

export function WeekNotice({ data }) {
  return (
    <>
      {data.provisional && (
        <Note>미완료 주차입니다({data.overall.days}일치). 판정은 잠정이며 전주 같은 요일과 비교합니다.</Note>
      )}
      {data.has_gaps && <Note>일부 점포에 결측 일자가 있습니다.</Note>}
    </>
  )
}
