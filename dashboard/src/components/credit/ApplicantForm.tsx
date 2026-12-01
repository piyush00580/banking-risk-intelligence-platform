import { useState, type FormEvent, type ReactNode } from 'react'
import type { CreditApplicant, CreditCategoricalField } from '../../types'
import { buildApplicant, emptyApplicantForm, suggestLoanPercentIncome, type ApplicantForm as FormState, type FormErrors } from '../../lib/applicant'
import { categoryLabel } from '../../lib/format'

type Props = { options: Record<CreditCategoricalField, string[]>; submitting: boolean; disabled?: boolean; onSubmit: (applicant: CreditApplicant) => void; onReset?: () => void }
type FieldName = keyof FormState

const gradeLabel = (v: string) => `Grade ${v}`
const defaultLabel = (v: string) => v === 'Y' ? 'Yes — prior default (Y)' : v === 'N' ? 'No prior default (N)' : v
const blank = ' '

export default function ApplicantForm({ options, submitting, disabled = false, onSubmit, onReset }: Props) {
  const [form, setForm] = useState<FormState>(emptyApplicantForm)
  const [errors, setErrors] = useState<FormErrors>({})
  const [ratioMode, setRatioMode] = useState<'suggested' | 'manual'>('suggested')
  const suggestion = suggestLoanPercentIncome(form.loan_amnt, form.person_income)

  const update = (field: FieldName, value: string) => {
    setForm(current => {
      const next = { ...current, [field]: value }
      if ((field === 'loan_amnt' || field === 'person_income') && ratioMode === 'suggested') {
        const suggested = suggestLoanPercentIncome(next.loan_amnt, next.person_income)
        next.loan_percent_income = suggested === null ? '' : suggested.toFixed(2)
      }
      return next
    })
    if (field === 'loan_percent_income') setRatioMode('manual')
    if (errors[field]) setErrors(current => ({ ...current, [field]: undefined }))
  }
  const applySuggestion = () => {
    if (suggestion === null) return
    setRatioMode('suggested')
    setForm(current => ({ ...current, loan_percent_income: suggestion.toFixed(2) }))
    setErrors(current => ({ ...current, loan_percent_income: undefined }))
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    const result = buildApplicant(form, options)
    setErrors(result.errors)
    if (result.applicant) onSubmit(result.applicant)
  }
  const reset = () => { setForm(emptyApplicantForm()); setErrors({}); setRatioMode('suggested'); onReset?.() }

  const numberField = (field: FieldName, label: string, unit: string, extra: { optional?: boolean; step?: string; hint?: ReactNode } = {}) => (
    <div className={`field${errors[field] ? ' has-error' : ''}`}>
      <label htmlFor={field}>{label}{extra.optional && <em>Optional</em>}</label>
      <div className="input-wrap">
        <input id={field} name={field} type="number" inputMode="decimal" step={extra.step ?? 'any'} value={form[field]} onChange={e => update(field, e.target.value)}
          aria-invalid={Boolean(errors[field])} aria-describedby={`${field}-help`}/>
        <span className="input-unit">{unit}</span>
      </div>
      <small id={`${field}-help`} className={errors[field] ? 'field-error' : 'field-hint'}>{errors[field] ?? extra.hint ?? blank}</small>
    </div>
  )
  const selectField = (field: CreditCategoricalField, label: string, display: (v: string) => string = categoryLabel) => (
    <div className={`field${errors[field] ? ' has-error' : ''}`}>
      <label htmlFor={field}>{label}</label>
      <select id={field} name={field} value={form[field]} onChange={e => update(field, e.target.value)} aria-invalid={Boolean(errors[field])} aria-describedby={`${field}-help`}>
        <option value="">Select…</option>
        {options[field].map(value => <option key={value} value={value}>{display(value)}</option>)}
      </select>
      <small id={`${field}-help`} className={errors[field] ? 'field-error' : 'field-hint'}>{errors[field] ?? blank}</small>
    </div>
  )

  const suggestedActive = ratioMode === 'suggested' && suggestion !== null
  let ratioHint: ReactNode
  if (ratioMode === 'suggested') {
    ratioHint = suggestion === null
      ? 'Manual entry required: annual income is blank or zero.'
      : 'Suggestion: loan amount ÷ annual income, rounded to 2 dp. Editable.'
  } else if (suggestion !== null && form.loan_percent_income !== suggestion.toFixed(2)) {
    ratioHint = <>Manually entered. <button type="button" className="link-button" onClick={applySuggestion}>Use suggestion {suggestion.toFixed(2)}</button></>
  } else {
    ratioHint = 'Manually entered; this value is submitted to the model.'
  }

  return <form className="applicant-form" onSubmit={submit} noValidate aria-label="Applicant details">
    <fieldset disabled={disabled}>
      <legend><span>01</span> Borrower profile</legend>
      <div className="field-grid">
        {numberField('person_age', 'Age', 'years', { step: '1' })}
        {numberField('person_income', 'Annual income', 'source units')}
        {selectField('person_home_ownership', 'Home ownership')}
        {numberField('person_emp_length', 'Employment length', 'years', { optional: true, hint: 'Blank is imputed by the model pipeline.' })}
      </div>
    </fieldset>
    <fieldset disabled={disabled}>
      <legend><span>02</span> Loan request</legend>
      <div className="field-grid">
        {selectField('loan_intent', 'Loan intent')}
        {selectField('loan_grade', 'Loan grade', gradeLabel)}
        {numberField('loan_amnt', 'Loan amount', 'source units')}
        {numberField('loan_int_rate', 'Interest rate', '%', { optional: true, hint: 'Percentage points, e.g. 11.25. Blank is imputed.' })}
        <div className={`field field-wide${errors.loan_percent_income ? ' has-error' : ''}`}>
          <label htmlFor="loan_percent_income">Loan-to-income ratio
            <span className={`ratio-mode ${suggestedActive ? 'suggested' : 'manual'}`}>{suggestedActive ? 'Suggested' : 'Manual'}</span>
          </label>
          <div className="input-wrap">
            <input id="loan_percent_income" name="loan_percent_income" type="number" inputMode="decimal" step="any" value={form.loan_percent_income}
              onChange={e => update('loan_percent_income', e.target.value)} aria-invalid={Boolean(errors.loan_percent_income)} aria-describedby="loan_percent_income-help"/>
            <span className="input-unit">fraction</span>
          </div>
          <small id="loan_percent_income-help" className={errors.loan_percent_income ? 'field-error' : 'field-hint'}>{errors.loan_percent_income ?? ratioHint}</small>
        </div>
      </div>
    </fieldset>
    <fieldset disabled={disabled}>
      <legend><span>03</span> Credit bureau</legend>
      <div className="field-grid">
        {selectField('cb_person_default_on_file', 'Prior default on file', defaultLabel)}
        {numberField('cb_person_cred_hist_length', 'Credit history length', 'years', { step: '1' })}
      </div>
    </fieldset>
    <div className="form-actions">
      <button type="submit" className="primary-button" disabled={disabled || submitting}>{submitting ? 'Assessing…' : 'Assess applicant'}</button>
      <button type="button" className="ghost-button" onClick={reset} disabled={submitting}>Reset</button>
      <span className="form-note">Inputs go only to the scoring API and are not stored.</span>
    </div>
  </form>
}
