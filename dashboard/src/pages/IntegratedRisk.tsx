import type { ReactNode } from 'react'
import { getCreditHeldoutSnapshot, getCreditModel, getFraudHeldoutSnapshot, getFraudModel } from '../api/client'
import { useLoad } from '../lib/useLoad'
import { verifyCreditRules, verifyFraudRules } from '../lib/integrated'
import SourceTag from '../components/credit/SourceTag'
import { CreditDistribution, CreditDomainPanel, CreditPerformance, FraudDistribution, FraudDomainPanel, FraudPerformance } from '../components/integrated/DomainPanels'
import { DomainComparison, DrillThrough, Methodology, Provenance } from '../components/integrated/Framework'

function SectionTitle({ title, text, children }: { title: string; text: string; children?: ReactNode }) {
  return <div className="section-title-row"><div><h2>{title}</h2><p>{text}</p></div>{children}</div>
}

/**
 * Integrated Risk Intelligence: a presentation and navigation layer over the two independent
 * models. It reads only the two verified held-out snapshots and the two read-only model-metadata
 * endpoints. It never calls a scoring endpoint and never combines credit and fraud figures.
 */
export default function IntegratedRisk({ onNavigate }: { onNavigate: (page: string) => void }) {
  const [creditSnapshot] = useLoad(getCreditHeldoutSnapshot)
  const [fraudSnapshot] = useLoad(getFraudHeldoutSnapshot)
  const [creditModel] = useLoad(getCreditModel)
  const [fraudModel] = useLoad(getFraudModel)

  const credit = creditSnapshot.status === 'ready' ? creditSnapshot.data : null
  const fraud = fraudSnapshot.status === 'ready' ? fraudSnapshot.data : null
  const metadataSettled = (s: { status: string }) => s.status !== 'loading'
  const creditCheck = credit && metadataSettled(creditModel) ? verifyCreditRules(credit, creditModel.status === 'ready' ? creditModel.data : null) : null
  const fraudCheck = fraud && metadataSettled(fraudModel) ? verifyFraudRules(fraud, fraudModel.status === 'ready' ? fraudModel.data : null) : null

  const go = (page: string) => {
    onNavigate(page)
    if (typeof window !== 'undefined' && !navigator.userAgent.includes('jsdom')) window.scrollTo({ top: 0 })
  }

  return <div className="content integrated-workspace">
    <div className="page-heading">
      <div><div className="eyebrow"><span/> ENTERPRISE RISK</div><h1>Integrated Risk Intelligence</h1>
        <p>Two independent risk models — credit default and transaction fraud — presented side by side. Each keeps its own data, threshold, categories and metrics; nothing is combined into a single score.</p></div>
      <span className="date-button model-chip"><span>◎</span>2 independent models · no composite score</span>
    </div>

    <SectionTitle title="Executive risk overview" text="Held-out benchmark results for each domain, with the source and population of every figure."><SourceTag kind="heldout">HELD-OUT TEST · PER DOMAIN</SourceTag></SectionTitle>
    <div className="domain-grid">
      <CreditDomainPanel snapshot={creditSnapshot} model={creditModel} check={creditCheck} onOpen={() => go('credit')}/>
      <FraudDomainPanel snapshot={fraudSnapshot} check={fraudCheck} onOpen={() => go('fraud')}/>
    </div>

    <SectionTitle title="Risk-domain comparison" text="What each model predicts, for whom, and how it is evaluated."/>
    <DomainComparison credit={credit} fraud={fraud}/>

    <SectionTitle title="Risk framework and methodology" text="How a request moves through the platform, from input to dashboard."/>
    <Methodology credit={credit} fraud={fraud}/>

    <SectionTitle title="Risk distribution" text="Each model’s own score categories on its own held-out population — two separate charts on separate scales."><SourceTag kind="heldout">HELD-OUT TEST · PER DOMAIN</SourceTag></SectionTitle>
    <div className="dashboard-grid"><CreditDistribution snapshot={creditSnapshot}/><FraudDistribution snapshot={fraudSnapshot}/></div>

    <SectionTitle title="Model performance overview" text="Historical held-out evaluation at each model’s own decision threshold. Individual scoring lives in the detailed workspaces."><SourceTag kind="heldout">HELD-OUT TEST · PER DOMAIN</SourceTag></SectionTitle>
    <div className="dashboard-grid"><CreditPerformance snapshot={creditSnapshot} model={creditModel}/><FraudPerformance snapshot={fraudSnapshot}/></div>
    <p className="scoring-note"><SourceTag kind="live">LIVE MODEL API</SourceTag><span>Individual scoring is not part of this view. Score one applicant in Credit Intelligence or one transaction in Fraud Intelligence; those results are model estimates without observed outcomes and are not stored.</span></p>

    <SectionTitle title="Detailed workspaces" text="Drill through to each domain’s full analytics and scoring."/>
    <DrillThrough onNavigate={go}/>

    <SectionTitle title="Data provenance and limitations" text="Why the two domains are presented together but never combined."/>
    <Provenance credit={credit} fraud={fraud}/>
  </div>
}
