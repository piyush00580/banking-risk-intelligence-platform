import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render } from '@testing-library/react'
import { CurveChart } from './FraudCharts'

afterEach(cleanup)

type P = { x: number; y: number }
// Chart geometry from FraudCharts.tsx (viewBox 420×260, margins L44 R14 T14 B36).
const toData = (px: number, py: number): P => ({ x: +((px - 44) / 362).toFixed(4), y: +(1 - (py - 14) / 210).toFixed(4) })

function plotted(points: P[]) {
  const { container } = render(<CurveChart id="t" points={points} xLabel="False-positive rate" yLabel="True-positive rate"
    operating={{ x: 0.5, y: 0.5, label: 'Threshold 0.35' }} describe={p => `${p.x},${p.y}`} summary="test curve"/>)
  const d = container.querySelector('path.curve-line')!.getAttribute('d')!
  return [...d.matchAll(/[ML]([-\d.]+),([-\d.]+)/g)].map(m => toData(Number(m[1]), Number(m[2])))
}

describe('CurveChart point order', () => {
  it('keeps repeated-x ROC vertices with increasing y in their supplied order', () => {
    const roc = [{ x: 0, y: 0 }, { x: 0, y: 0.25 }, { x: 0, y: 0.5 }, { x: 0.25, y: 0.5 }, { x: 0.25, y: 0.75 }, { x: 0.25, y: 1 }, { x: 1, y: 1 }]
    expect(plotted(roc)).toEqual(roc)
  })

  it('never re-sorts points, even when sorting by x then y would reorder them', () => {
    // A path that must be drawn in supplied order: repeated x with decreasing y, and a backward x step.
    const path = [{ x: 0, y: 1 }, { x: 0.5, y: 0.75 }, { x: 0.5, y: 0.25 }, { x: 0.25, y: 0.5 }, { x: 1, y: 0 }]
    expect(plotted(path)).toEqual(path)
  })
})
