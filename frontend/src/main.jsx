import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout.jsx'
import Overview from './pages/Overview.jsx'
import Board from './pages/Board.jsx'
import StorePerformance from './pages/StorePerformance.jsx'
import StoreDetail from './pages/StoreDetail.jsx'
import Alerts from './pages/Alerts.jsx'
import WeeklyReport from './pages/WeeklyReport.jsx'
import DataManagement from './pages/DataManagement.jsx'
import Settings from './pages/Settings.jsx'
import './styles/global.css'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Overview />} />
          <Route path="board" element={<Board />} />
          <Route path="stores" element={<StorePerformance />} />
          <Route path="stores/:storeId" element={<StoreDetail />} />
          <Route path="alerts" element={<Alerts />} />
          <Route path="report" element={<WeeklyReport />} />
          <Route path="data" element={<DataManagement />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<Overview />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
