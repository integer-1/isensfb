const isMissing = (v) => v === null || v === undefined

export const number = (v, digits = 0) =>
  isMissing(v) ? 'N/A' : v.toLocaleString('ko-KR', { maximumFractionDigits: digits })
export const won = (v) => (isMissing(v) ? 'N/A' : `${number(v)}원`)
export const percent = (v) => (isMissing(v) ? 'N/A' : `${v.toFixed(1)}%`)
export const change = (v) => (isMissing(v) ? '비교 불가' : `${v > 0 ? '+' : ''}${v.toFixed(1)}%`)
export const manwon = (v) => `${Math.round(v / 10000).toLocaleString('ko-KR')}만`

export const AREA_NAMES = {
  SEOUL: '서울', INCHEON: '인천', GYEONGGI: '경기',
  CHUNGCHEONG: '충청', JEOLLA: '전라', GYEONGSANG: '경상',
}
export const areaName = (id) => AREA_NAMES[id] ?? id

// Blue when the target is met (100% or more), red when it is not.
export const achievementColor = (v) => (v === null ? undefined : v >= 100 ? 'var(--met)' : 'var(--missed)')

export const LEVELS = { critical: '위험', warning: '주의', normal: '정상', unavailable: '산출 불가' }
export const LEVEL_ORDER = { critical: 0, warning: 1, unavailable: 2, normal: 3 }

/** Columns shared by the KPI tables. */
export const KPI_COLUMNS = [
  { key: 'total_sales', label: '총매출', format: won },
  { key: 'target_achievement', label: '목표 달성률', format: percent },
  { key: 'customer_count', label: '고객 수', format: number },
  { key: 'average_ticket', label: '객단가', format: won },
  { key: 'total_cost', label: '총비용', format: won },
  { key: 'operating_profit', label: '운영손익', format: won },
  { key: 'operating_margin', label: '운영이익률', format: percent },
  { key: 'labor_cost_rate', label: '인건비율', format: percent },
  { key: 'food_cost_rate', label: '식음료 원가율', format: percent },
  { key: 'sales_per_work_hour', label: '시간당 매출', format: won },
]

export const EXTRA_KPIS = [
  { key: 'usage_sales_share', label: '이용료 매출 비중', format: percent },
  { key: 'food_sales_share', label: '식음료 매출 비중', format: percent },
  { key: 'food_sales_per_customer', label: '고객당 식음료 매출', format: won },
  { key: 'food_gross_profit', label: '식음료 매출총이익', format: won },
  { key: 'food_gross_margin', label: '식음료 매출총이익률', format: percent },
  { key: 'customers_per_work_hour', label: '시간당 고객 수', format: (v) => number(v, 2) },
  { key: 'other_cost_rate', label: '기타 비용률', format: percent },
]

export const GROWTH_KPIS = [
  { key: 'sales_growth', label: '매출 증감' },
  { key: 'customer_growth', label: '고객 수 증감' },
  { key: 'labor_cost_growth', label: '인건비 증감' },
  { key: 'work_hours_growth', label: '근무시간 증감' },
]

/** The server lists only the newest issues, so say so when some are left out. */
export function issueCount({ issues, issue_counts }) {
  const total = Object.values(issue_counts).reduce((sum, n) => sum + n, 0)
  return total > issues.length ? `전체 ${number(total)}건 중 최근 ${number(issues.length)}건` : `${number(total)}건`
}
