import { describe, expect, it } from 'vitest'
import { CREDIT_FIELDS, buildApplicant, emptyApplicantForm, suggestLoanPercentIncome } from './applicant'

const options = {
  person_home_ownership: ['MORTGAGE', 'OTHER', 'OWN', 'RENT'],
  loan_intent: ['DEBTCONSOLIDATION', 'EDUCATION', 'HOMEIMPROVEMENT', 'MEDICAL', 'PERSONAL', 'VENTURE'],
  loan_grade: ['A', 'B', 'C', 'D', 'E', 'F', 'G'],
  cb_person_default_on_file: ['N', 'Y'],
}
const complete = () => ({
  ...emptyApplicantForm(), person_age: '38', person_income: '110000', person_home_ownership: 'OWN', person_emp_length: '12',
  loan_intent: 'HOMEIMPROVEMENT', loan_grade: 'A', loan_amnt: '5000', loan_int_rate: '7.25', loan_percent_income: '0.05',
  cb_person_default_on_file: 'N', cb_person_cred_hist_length: '10',
})

describe('loan-to-income suggestion', () => {
  it('divides amount by income and rounds to 2 decimals', () => {
    expect(suggestLoanPercentIncome('5000', '110000')).toBe(0.05)
    expect(suggestLoanPercentIncome('35000', '59000')).toBe(0.59)
  })
  it('requires manual entry when income is blank, zero or negative', () => {
    expect(suggestLoanPercentIncome('5000', '')).toBeNull()
    expect(suggestLoanPercentIncome('5000', '0')).toBeNull()
    expect(suggestLoanPercentIncome('5000', '-1')).toBeNull()
    expect(suggestLoanPercentIncome('', '50000')).toBeNull()
  })
})

describe('applicant payload', () => {
  it('contains exactly the 11 contract fields with numeric and text types', () => {
    const { applicant, errors } = buildApplicant(complete(), options)
    expect(errors).toEqual({})
    expect(Object.keys(applicant!)).toEqual([...CREDIT_FIELDS])
    expect(applicant).toEqual({
      person_age: 38, person_income: 110000, person_home_ownership: 'OWN', person_emp_length: 12,
      loan_intent: 'HOMEIMPROVEMENT', loan_grade: 'A', loan_amnt: 5000, loan_int_rate: 7.25, loan_percent_income: 0.05,
      cb_person_default_on_file: 'N', cb_person_cred_hist_length: 10,
    })
  })
  it('sends null for blank optional fields so the fitted imputers apply', () => {
    const { applicant } = buildApplicant({ ...complete(), person_emp_length: '', loan_int_rate: '' }, options)
    expect(applicant!.person_emp_length).toBeNull()
    expect(applicant!.loan_int_rate).toBeNull()
  })
  it('rejects missing required values, out-of-range values and untrained categories', () => {
    const { applicant, errors } = buildApplicant({ ...complete(), person_age: '', person_income: '0', loan_percent_income: '', person_emp_length: '50', loan_grade: 'Z' }, options)
    expect(applicant).toBeNull()
    expect(errors.person_age).toBe('Required')
    expect(errors.person_income).toMatch(/greater than 0/)
    expect(errors.loan_percent_income).toMatch(/loan-to-income/)
    expect(errors.loan_grade).toMatch(/trained on/)
    const emp = buildApplicant({ ...complete(), person_emp_length: '50' }, options)
    expect(emp.errors.person_emp_length).toMatch(/exceed age/)
  })
})
