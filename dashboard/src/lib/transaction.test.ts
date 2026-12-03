import { describe, expect, it } from 'vitest'
import { FRAUD_FIELDS, buildTransaction, emptyTransactionForm, outsideReference, parsePastedTransaction, parseStrictNumber } from './transaction'

const filled = () => Object.fromEntries(FRAUD_FIELDS.map((f, i) => [f, f === 'Time' ? '406' : f === 'Amount' ? '0' : String(i / 10 - 1)]))

describe('fraud transaction form logic', () => {
  it('uses the exact 30-feature API order', () => {
    expect(FRAUD_FIELDS).toHaveLength(30)
    expect(FRAUD_FIELDS[0]).toBe('Time'); expect(FRAUD_FIELDS[1]).toBe('V1'); expect(FRAUD_FIELDS[28]).toBe('V28'); expect(FRAUD_FIELDS[29]).toBe('Amount')
  })

  it('parses numbers strictly', () => {
    expect(parseStrictNumber(' -1.359807 ')).toBe(-1.359807)
    expect(parseStrictNumber('2.5e-3')).toBe(0.0025)
    expect(parseStrictNumber('.5')).toBe(0.5)
    for (const bad of ['', 'abc', '1,5', '0x10', 'NaN', 'Infinity', '1e999', '--1', '1.2.3']) expect(parseStrictNumber(bad)).toBeNull()
  })

  it('reports missing, non-numeric and negative values per field', () => {
    const form = { ...emptyTransactionForm(), ...filled(), V3: '', V7: 'twelve', Time: '-1', Amount: '-0.01' }
    const { transaction, errors } = buildTransaction(form)
    expect(transaction).toBeNull()
    expect(errors).toEqual({ V3: 'Required', V7: 'Enter a finite number', Time: 'Must be 0 or greater', Amount: 'Must be 0 or greater' })
    expect(Object.keys(buildTransaction(emptyTransactionForm()).errors)).toHaveLength(30)
  })

  it('builds the exact payload with numbers only and no target column', () => {
    const { transaction, errors } = buildTransaction(filled())
    expect(errors).toEqual({})
    expect(Object.keys(transaction!)).toEqual([...FRAUD_FIELDS])
    expect(transaction!.Time).toBe(406); expect(transaction!.Amount).toBe(0); expect(transaction!.V1).toBeCloseTo(-0.9)
    expect(transaction).not.toHaveProperty('Class')
  })

  it('accepts 30 pasted values or an exact JSON object, and rejects everything else', () => {
    const values = FRAUD_FIELDS.map((_, i) => (i * 0.5).toString())
    expect(parsePastedTransaction(values.join(', ')).form?.Amount).toBe('14.5')
    expect(parsePastedTransaction(values.join('\t')).form?.V1).toBe('0.5')
    expect(parsePastedTransaction(values.slice(1).join(',')).error).toMatch(/Expected 30 values.*found 29/)
    expect(parsePastedTransaction([...values.slice(0, 29), 'x'].join(',')).error).toMatch(/Amount/)
    const object = Object.fromEntries(FRAUD_FIELDS.map(f => [f, 1]))
    expect(parsePastedTransaction(JSON.stringify(object)).form?.V28).toBe('1')
    expect(parsePastedTransaction(JSON.stringify({ ...object, Class: 1 })).error).toMatch(/Class/)
    const { V4: _omit, ...missing } = object
    expect(parsePastedTransaction(JSON.stringify(missing)).error).toMatch(/missing V4/)
    expect(parsePastedTransaction(JSON.stringify({ ...object, V9: 'x' })).error).toMatch(/V9/)
    expect(parsePastedTransaction('{oops').error).toMatch(/could not be parsed/)
    expect(parsePastedTransaction('   ').error).toMatch(/Paste/)
  })

  it('rejects negative Time or Amount at paste time in both formats, but accepts negative PCA values', () => {
    const values = FRAUD_FIELDS.map((f, i) => f === 'Time' ? '406' : f === 'Amount' ? '12.5' : String(-(i + 0.5)))
    const withValue = (field: string, value: string) => values.map((v, i) => FRAUD_FIELDS[i] === field ? value : v)
    const asObject = (list: string[]) => JSON.stringify(Object.fromEntries(FRAUD_FIELDS.map((f, i) => [f, Number(list[i])])))

    for (const [text, kind] of [[withValue('Time', '-1').join(','), 'delimited'], [asObject(withValue('Time', '-1')), 'JSON']] as const) {
      const result = parsePastedTransaction(text)
      expect(result.form, kind).toBeNull()
      expect(result.error, kind).toMatch(/^Time must be 0 or greater/)
    }
    for (const [text, kind] of [[withValue('Amount', '-0.01').join('\t'), 'delimited'], [asObject(withValue('Amount', '-0.01')), 'JSON']] as const) {
      const result = parsePastedTransaction(text)
      expect(result.form, kind).toBeNull()
      expect(result.error, kind).toMatch(/^Amount must be 0 or greater/)
      expect(result.error, kind).not.toMatch(/Time/)
    }
    for (const text of [values.join(', '), asObject(values)]) {
      const result = parsePastedTransaction(text)
      expect(result.error).toBeNull()
      expect(Number(result.form!.V1)).toBe(-1.5)
      expect(Number(result.form!.V28)).toBe(-28.5)
    }
    // Submission validation remains a second layer for values typed or edited after pasting.
    expect(buildTransaction({ ...parsePastedTransaction(values.join(',')).form!, Time: '-3' }).errors).toEqual({ Time: 'Must be 0 or greater' })
  })

  it('flags values outside the held-out reference range without blocking them', () => {
    const ref = { p01: -2, p99: 2 }
    expect(outsideReference('2.5', ref)).toBe(true)
    expect(outsideReference('1', ref)).toBe(false)
    expect(outsideReference('abc', ref)).toBe(false)
    expect(outsideReference('9', undefined)).toBe(false)
  })
})
