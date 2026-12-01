import type { CreditApplicant, CreditCategoricalField, CreditNumericField } from '../types'

/** Exact field order of the Phase 8 credit scoring contract (src/api/validators.py CREDIT_FIELDS). */
export const CREDIT_FIELDS = [
  'person_age', 'person_income', 'person_home_ownership', 'person_emp_length',
  'loan_intent', 'loan_grade', 'loan_amnt', 'loan_int_rate', 'loan_percent_income',
  'cb_person_default_on_file', 'cb_person_cred_hist_length',
] as const
export const NUMERIC_FIELDS: CreditNumericField[] = ['person_age', 'person_income', 'person_emp_length', 'loan_amnt', 'loan_int_rate', 'loan_percent_income', 'cb_person_cred_hist_length']
export const CATEGORICAL_FIELDS: CreditCategoricalField[] = ['person_home_ownership', 'loan_intent', 'loan_grade', 'cb_person_default_on_file']
/** Fields with missing values in the source data; blanks are sent as null for the fitted imputers. */
export const OPTIONAL_FIELDS: CreditNumericField[] = ['person_emp_length', 'loan_int_rate']

export type ApplicantForm = Record<(typeof CREDIT_FIELDS)[number], string>
export type FormErrors = Partial<Record<keyof ApplicantForm, string>>
export const emptyApplicantForm = (): ApplicantForm => Object.fromEntries(CREDIT_FIELDS.map(f => [f, ''])) as ApplicantForm

const parse = (raw: string): number | null => {
  const text = raw.trim()
  if (text === '') return null
  const value = Number(text)
  return Number.isFinite(value) ? value : NaN
}

/**
 * Suggested loan_percent_income: loan_amnt / person_income, rounded to 2 decimals like the
 * source data. Returns null when income is blank or not positive (manual entry is then required).
 */
export function suggestLoanPercentIncome(amount: string, income: string): number | null {
  const a = parse(amount), i = parse(income)
  if (a === null || i === null || Number.isNaN(a) || Number.isNaN(i) || i <= 0 || a < 0) return null
  return Math.round((a / i) * 100) / 100
}

type Rule = { min?: number; max?: number; minExclusive?: boolean; label: string }
const rules: Record<CreditNumericField, Rule> = {
  person_age: { min: 18, max: 100, label: 'Age must be between 18 and 100' },
  person_income: { min: 0, minExclusive: true, label: 'Income must be greater than 0' },
  person_emp_length: { min: 0, label: 'Employment length cannot be negative' },
  loan_amnt: { min: 0, minExclusive: true, label: 'Loan amount must be greater than 0' },
  loan_int_rate: { min: 0, max: 100, minExclusive: true, label: 'Interest rate must be above 0 and at most 100' },
  loan_percent_income: { min: 0, label: 'Loan-to-income ratio cannot be negative' },
  cb_person_cred_hist_length: { min: 0, label: 'Credit history length cannot be negative' },
}

/** Validates form text and builds the exact 11-field payload. UI guards only; the API contract is unchanged. */
export function buildApplicant(form: ApplicantForm, options: Record<CreditCategoricalField, string[]>): { applicant: CreditApplicant | null; errors: FormErrors } {
  const errors: FormErrors = {}
  const numbers = {} as Record<CreditNumericField, number | null>
  for (const field of NUMERIC_FIELDS) {
    const value = parse(form[field])
    numbers[field] = value
    if (value === null) {
      if (!OPTIONAL_FIELDS.includes(field)) errors[field] = field === 'loan_percent_income' ? 'Enter the loan-to-income ratio' : 'Required'
      continue
    }
    if (Number.isNaN(value)) { errors[field] = 'Enter a valid number'; continue }
    const rule = rules[field]
    const belowMin = rule.min !== undefined && (rule.minExclusive ? value <= rule.min : value < rule.min)
    if (belowMin || (rule.max !== undefined && value > rule.max)) errors[field] = rule.label
  }
  const age = numbers.person_age, emp = numbers.person_emp_length
  if (!errors.person_emp_length && !errors.person_age && age !== null && emp !== null && emp > age) errors.person_emp_length = 'Employment length cannot exceed age'
  const categories = {} as Record<CreditCategoricalField, string>
  for (const field of CATEGORICAL_FIELDS) {
    const value = form[field]
    if (!value) errors[field] = 'Select a value'
    else if (!options[field]?.includes(value)) errors[field] = 'Select a value the model was trained on'
    categories[field] = value
  }
  if (Object.keys(errors).length) return { applicant: null, errors }
  const applicant = Object.fromEntries(CREDIT_FIELDS.map(field => [field, field in categories ? categories[field as CreditCategoricalField] : numbers[field as CreditNumericField]])) as CreditApplicant
  return { applicant, errors }
}
