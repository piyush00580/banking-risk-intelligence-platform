import { useState } from 'react'
import AppShell from './components/AppShell'
import Overview from './pages/Overview'
import CreditIntelligence from './pages/CreditIntelligence'
import FraudIntelligence from './pages/FraudIntelligence'
import IntegratedRisk from './pages/IntegratedRisk'
import Placeholder from './pages/Placeholder'

const titles: Record<string, string> = { models: 'Model Intelligence', portfolio: 'Portfolio Analytics' }
export default function App() {
  const [page, setPage] = useState('overview')
  const content = page === 'overview' ? <Overview/> : page === 'integrated' ? <IntegratedRisk onNavigate={setPage}/> : page === 'credit' ? <CreditIntelligence/> : page === 'fraud' ? <FraudIntelligence/> : <Placeholder title={titles[page] ?? 'Overview'}/>
  return <AppShell page={page} onNavigate={setPage}>{content}</AppShell>
}
