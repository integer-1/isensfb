import styles from './ui.module.css'
import { LEVELS, won } from './format.js'

export function PageHead({ title, children }) {
  return (
    <header className={styles.pageHead}>
      <h1>{title}</h1>
      <div className={styles.toolbar}>{children}</div>
    </header>
  )
}

export function Card({ title, children }) {
  return (
    <section className={styles.card}>
      {title && <h2>{title}</h2>}
      {children}
    </section>
  )
}

export function Kpi({ label, value, sub, color }) {
  return (
    <div className={styles.kpi}>
      <div className={styles.kpiLabel}>{label}</div>
      <div className={styles.kpiValue} style={color && { color }}>{value}</div>
      {sub && <div className={styles.kpiSub}>{sub}</div>}
    </div>
  )
}

export const Badge = ({ level }) => (
  <span className={`${styles.badge} ${styles[level]}`}>{LEVELS[level]}</span>
)

export const Note = ({ children, tone = 'note' }) => <div className={styles[tone]}>{children}</div>

/** columns: [{ key, label, num, render(row) }] */
export function Table({ columns, rows, rowKey, empty = '데이터가 없습니다.' }) {
  if (!rows.length) return <Note>{empty}</Note>
  return (
    <div className={styles.tableWrap}>
      <table className={styles.table}>
        <thead>
          <tr>
            {columns.map((c) => <th key={c.key} className={c.num ? styles.num : undefined}>{c.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row[rowKey]}>
              {columns.map((c) => (
                <td key={c.key} className={c.num ? styles.num : undefined}>
                  {c.render ? c.render(row) : row[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Status({ error }) {
  return error ? <Note tone="error">{error}</Note> : <Note>불러오는 중…</Note>
}

export function ReferenceProfit({ value }) {
  if (!value) return null
  return (
    <Note>
      비용이 누락된 점포가 있어 전체 손익은 산출 불가입니다. 참고값(비용이 완전한{' '}
      {value.included_stores}/{value.total_stores}개 점포): 운영손익 {won(value.operating_profit)}
    </Note>
  )
}
