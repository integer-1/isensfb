import { NavLink, Outlet } from 'react-router-dom'
import styles from './Layout.module.css'

const MENU = [
  ['/', 'Overview'],
  ['/board', '필수 구현 한눈에 보기'],
  ['/stores', 'Store Performance'],
  ['/alerts', 'Alerts'],
  ['/report', 'Weekly Report'],
  ['/data', 'Data Management'],
  ['/settings', 'Settings'],
]

export default function Layout() {
  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar}>
        <div className={styles.brand}>벌툰 프랜차이즈<br />AI 경영관리</div>
        <nav className={styles.nav}>
          {MENU.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === '/'}
              className={({ isActive }) => (isActive ? styles.active : styles.link)}>
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className={styles.main}>
        <Outlet />
      </main>
    </div>
  )
}
