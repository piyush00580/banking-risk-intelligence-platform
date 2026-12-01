import { useState } from 'react'
import AppShell from './components/AppShell'
import Overview from './pages/Overview'
import CreditIntelligence from './pages/CreditIntelligence'
import Placeholder from './pages/Placeholder'

const titles: Record<string, string> = { fraud: 'Fraud Intelligence', models: 'Model Intelligence', portfolio: 'Portfolio Analytics' }
export default function App() {
  const [page, setPage] = useState('overview')
  const content = page === 'overview' ? <Overview/> : page === 'credit' ? <CreditIntelligence/> : <Placeholder title={titles[page] ?? 'Overview'}/>
  return <AppShell page={page} onNavigate={setPage}>{content}</AppShell>
}
