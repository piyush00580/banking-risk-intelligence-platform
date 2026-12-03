import { useState, type FormEvent } from 'react'
import type { FraudHeldoutSnapshot, FraudTransaction } from '../../types'
import { PCA_FIELDS, buildTransaction, emptyTransactionForm, outsideReference, parsePastedTransaction, type TransactionErrors, type TransactionForm as FormState } from '../../lib/transaction'

type Reference = FraudHeldoutSnapshot['feature_reference']
type Props = { reference: Reference | null; submitting: boolean; disabled?: boolean; onSubmit: (t: FraudTransaction) => void; onReset?: () => void }

const short = (v: number) => Math.abs(v) >= 1000 ? Math.round(v).toLocaleString('en-US') : v.toFixed(2)

export default function TransactionForm({ reference, submitting, disabled = false, onSubmit, onReset }: Props) {
  const [form, setForm] = useState<FormState>(emptyTransactionForm)
  const [errors, setErrors] = useState<TransactionErrors>({})
  const [paste, setPaste] = useState('')
  const [pasteError, setPasteError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const ref = Object.fromEntries((reference ?? []).map(r => [r.feature, r]))

  const update = (field: string, value: string) => {
    setForm(current => ({ ...current, [field]: value }))
    if (errors[field]) setErrors(current => ({ ...current, [field]: undefined }))
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    const result = buildTransaction(form)
    setErrors(result.errors)
    if (result.transaction) onSubmit(result.transaction)
  }
  const applyPaste = () => {
    const parsed = parsePastedTransaction(paste)
    setPasteError(parsed.error)
    if (parsed.form) { setForm(parsed.form); setErrors({}); setNotice('All 30 fields filled from the pasted values. Review them, then assess.') }
  }
  const fillMedians = () => {
    if (!reference || PCA_FIELDS.some(f => !ref[f])) return
    setForm(current => ({ ...current, ...Object.fromEntries(PCA_FIELDS.map(f => [f, String(Number(ref[f].median.toPrecision(6)))])) }))
    setErrors(current => Object.fromEntries(Object.entries(current).filter(([k]) => !PCA_FIELDS.includes(k))))
    setNotice('V1–V28 set to held-out medians: a reference baseline, not a real transaction. Time and Amount are unchanged.')
  }
  const reset = () => { setForm(emptyTransactionForm()); setErrors({}); setPaste(''); setPasteError(null); setNotice(null); onReset?.() }
  const errorCount = Object.values(errors).filter(Boolean).length

  const rangeText = (field: string) => ref[field] ? `Held-out 1st–99th percentile: ${short(ref[field].p01)} to ${short(ref[field].p99)}` : ''
  const hint = (field: string) => outsideReference(form[field], ref[field]) ? `Outside the held-out 1st–99th percentile (${short(ref[field].p01)} to ${short(ref[field].p99)}). Allowed, but unusual.` : null

  const wideField = (field: 'Time' | 'Amount', label: string, unit: string, help: string) => {
    const warn = hint(field)
    return <div className={`field${errors[field] ? ' has-error' : warn ? ' has-warning' : ''}`}>
      <label htmlFor={`fx-${field}`}>{label}</label>
      <div className="input-wrap"><input id={`fx-${field}`} name={field} type="text" inputMode="decimal" autoComplete="off" value={form[field]} onChange={e => update(field, e.target.value)}
        aria-invalid={Boolean(errors[field])} aria-describedby={`fx-${field}-help`}/><span className="input-unit">{unit}</span></div>
      <small id={`fx-${field}-help`} className={errors[field] ? 'field-error' : warn ? 'field-warning' : 'field-hint'}>{errors[field] ?? warn ?? `${help}${ref[field] ? ` ${rangeText(field)}.` : ''}`}</small>
    </div>
  }

  return <form className="applicant-form transaction-form" onSubmit={submit} noValidate aria-label="Transaction features">
    <details className="paste-box">
      <summary>Paste a transaction</summary>
      <p>Paste 30 numbers in the order <code>Time, V1 … V28, Amount</code> (comma, tab or space separated), or a JSON object with exactly those keys. The observed label <code>Class</code> is never accepted.</p>
      <label className="sr-only" htmlFor="fx-paste">Pasted transaction values</label>
      <textarea id="fx-paste" rows={3} value={paste} onChange={e => setPaste(e.target.value)} spellCheck={false}/>
      <div className="paste-actions"><button type="button" className="ghost-button" onClick={applyPaste} disabled={disabled}>Fill form</button>{pasteError && <span className="field-error" role="alert">{pasteError}</span>}</div>
    </details>
    {notice && <p className="form-notice" role="status">{notice}</p>}
    <fieldset disabled={disabled}>
      <legend><span>01</span> Transaction context</legend>
      <div className="field-grid">
        {wideField('Time', 'Time', 'seconds', 'Seconds since the first transaction in the recording — not a clock time.')}
        {wideField('Amount', 'Amount', 'EUR', 'Original transaction amount, 0 or greater.')}
      </div>
    </fieldset>
    <fieldset disabled={disabled}>
      <legend><span>02</span> Anonymized PCA components
        {reference && <button type="button" className="link-button legend-action" onClick={fillMedians}>Fill with held-out medians</button>}
      </legend>
      <p className="pca-note">V1–V28 are principal components released without business definitions. Enter them exactly as they appear in the source data.</p>
      <div className="pca-grid">
        {PCA_FIELDS.map(field => {
          const warn = hint(field)
          return <div key={field} className={`pca-field${errors[field] ? ' has-error' : warn ? ' has-warning' : ''}`} title={rangeText(field) || undefined}>
            <label htmlFor={`fx-${field}`}>{field}{warn && !errors[field] && <span className="range-flag" aria-hidden="true">!</span>}</label>
            <input id={`fx-${field}`} name={field} type="text" inputMode="decimal" autoComplete="off" value={form[field]} onChange={e => update(field, e.target.value)}
              aria-invalid={Boolean(errors[field])} aria-describedby={errors[field] || warn ? `fx-${field}-help` : undefined}/>
            {(errors[field] || warn) && <small id={`fx-${field}-help`} className={errors[field] ? 'field-error' : 'field-warning sr-only'}>{errors[field] ?? warn}</small>}
          </div>
        })}
      </div>
    </fieldset>
    {errorCount > 0 && <p className="form-summary-error" role="alert">{errorCount} field{errorCount === 1 ? '' : 's'} need{errorCount === 1 ? 's' : ''} attention before scoring.</p>}
    <div className="form-actions">
      <button type="submit" className="primary-button" disabled={disabled || submitting}>{submitting ? 'Scoring…' : 'Assess transaction'}</button>
      <button type="button" className="ghost-button" onClick={reset} disabled={submitting}>Reset</button>
      <span className="form-note">Values go only to the scoring API and are not stored.</span>
    </div>
  </form>
}
