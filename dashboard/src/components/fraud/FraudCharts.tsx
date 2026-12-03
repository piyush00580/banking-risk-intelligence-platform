import { useState, type MouseEvent } from 'react'
import { formatInteger, formatPercent } from '../../lib/format'

type Point = { x: number; y: number }
type CurveProps = {
  id: string; points: Point[]; xLabel: string; yLabel: string
  operating: Point & { label: string }
  baseline?: { kind: 'diagonal' } | { kind: 'horizontal'; y: number; label: string }
  describe: (p: Point) => string
  zoomOptions?: { label: string; xMax: number }[]
  summary: string
}

const W = 420, H = 260, L = 44, R = 14, T = 14, B = 36
const pw = W - L - R, ph = H - T - B

/** Single-series step/line chart on a 0–1 y-axis with a hover crosshair, operating point and optional x-zoom. */
export function CurveChart({ id, points, xLabel, yLabel, operating, baseline, describe, zoomOptions, summary }: CurveProps) {
  const zooms = zoomOptions ?? [{ label: 'Full range', xMax: 1 }]
  const [zoom, setZoom] = useState(0)
  const [hover, setHover] = useState<Point | null>(null)
  const xMax = zooms[zoom].xMax
  const sx = (x: number) => L + (x / xMax) * pw
  const sy = (y: number) => T + (1 - y) * ph
  // Points are drawn in the order supplied by the verified snapshot (ROC vertices from roc_curve,
  // PR points by ascending recall). They are never re-sorted: points can share an x value, and
  // reordering them would change the curve's path.
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${sx(p.x).toFixed(2)},${sy(p.y).toFixed(2)}`).join('')
  const ticks = [0, 0.25, 0.5, 0.75, 1]
  const xFmt = (v: number) => xMax < 1 ? `${(v * 100).toFixed(v * 100 < 1 ? 2 : 1)}%` : `${Math.round(v * 100)}%`

  const onMove = (event: MouseEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const x = ((event.clientX - box.left) / box.width * W - L) / pw * xMax
    if (x < 0 || x > xMax) { setHover(null); return }
    let best = points[0]
    for (const p of points) if (Math.abs(p.x - x) < Math.abs(best.x - x)) best = p
    setHover(best)
  }

  return <div className="curve-wrap">
    {zooms.length > 1 && <div className="segment-tabs curve-zoom" role="tablist" aria-label={`${yLabel} chart x-axis range`}>
      {zooms.map((z, i) => <button key={z.label} type="button" role="tab" aria-selected={zoom === i} className={zoom === i ? 'active' : ''} onClick={() => setZoom(i)}>{z.label}</button>)}
    </div>}
    <div className="curve-figure">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={summary} onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        <defs><clipPath id={`${id}-clip`}><rect x={L} y={T - 6} width={pw + 6} height={ph + 12}/></clipPath></defs>
        {ticks.map(t => <g key={`y${t}`}><line className="curve-grid" x1={L} x2={L + pw} y1={sy(t)} y2={sy(t)}/><text className="curve-tick" x={L - 7} y={sy(t) + 3} textAnchor="end">{Math.round(t * 100)}%</text></g>)}
        {ticks.map(t => <text key={`x${t}`} className="curve-tick" x={sx(t * xMax)} y={T + ph + 14} textAnchor="middle">{xFmt(t * xMax)}</text>)}
        <line className="curve-axis" x1={L} x2={L + pw} y1={T + ph} y2={T + ph}/>
        <text className="curve-axis-label" x={L + pw / 2} y={H - 4} textAnchor="middle">{xLabel}</text>
        <text className="curve-axis-label" transform={`translate(11 ${T + ph / 2}) rotate(-90)`} textAnchor="middle">{yLabel}</text>
        <g clipPath={`url(#${id}-clip)`}>
          {baseline?.kind === 'diagonal' && <line className="curve-baseline" x1={sx(0)} y1={sy(0)} x2={sx(1)} y2={sy(1)}/>}
          {baseline?.kind === 'horizontal' && <line className="curve-baseline" x1={L} x2={L + pw} y1={sy(baseline.y)} y2={sy(baseline.y)}/>}
          <path className="curve-line" d={path}/>
          {hover && <><line className="curve-cross" x1={sx(hover.x)} x2={sx(hover.x)} y1={T} y2={T + ph}/><circle className="curve-hover" cx={sx(hover.x)} cy={sy(hover.y)} r={4}/></>}
          {operating.x <= xMax && <g className="curve-op"><circle cx={sx(operating.x)} cy={sy(operating.y)} r={5}/>
            <text x={sx(operating.x) + 9} y={sy(operating.y) + (operating.y > 0.85 ? 16 : -8)}>{operating.label}</text></g>}
        </g>
      </svg>
      {hover && <div className="curve-tooltip" style={{ left: `${(sx(hover.x) / W) * 100}%`, top: `${(sy(hover.y) / H) * 100}%` }}>{describe(hover)}</div>}
    </div>
    <div className="legend"><span><i className="legend-line"/>{yLabel} vs {xLabel.toLowerCase()}</span><span><i className="legend-op"/>{operating.label}</span>
      {baseline && <span><i className="legend-dash"/>{baseline.kind === 'diagonal' ? 'Random ranking' : baseline.label}</span>}</div>
  </div>
}

export type ShareRow = { key: string; label: string; fraud: number; legitimate: number; fraudShare: number | null; legitimateShare: number | null; note?: string }

/** Two series per row - each class's share of its own total - on one absolute 0–100% scale. */
export function PairedShareBars({ rows, caption, fraudTotal, legitimateTotal }: { rows: ShareRow[]; caption: string; fraudTotal: number; legitimateTotal: number }) {
  const width = (v: number | null) => v ? `${Math.max(v * 100, 0.6)}%` : '0%'
  return <>
    <div className="paired-bars" role="group" aria-label={caption}>
      <div className="paired-head" aria-hidden="true"><span/><span>Legitimate · share of {formatInteger(legitimateTotal)}</span><span>Fraud · share of {formatInteger(fraudTotal)}</span></div>
      {rows.map(row => {
        const context = `${row.label}: ${formatInteger(row.legitimate)} legitimate (${formatPercent(row.legitimateShare, 2)} of legitimate); ${formatInteger(row.fraud)} fraud (${formatPercent(row.fraudShare, 1)} of fraud)${row.note ? `; ${row.note}` : ''}.`
        return <div className="paired-row" key={row.key} title={context} aria-label={context} tabIndex={0}>
          <span className="paired-label">{row.label}</span>
          <div className="paired-cell"><div className="share-track"><div className="pbar pbar-legit" style={{ width: width(row.legitimateShare) }}/></div><span>{formatPercent(row.legitimateShare, row.legitimateShare !== null && row.legitimateShare < 0.001 && row.legitimateShare > 0 ? 3 : 1)} <em>({formatInteger(row.legitimate)})</em></span></div>
          <div className="paired-cell"><div className="share-track"><div className="pbar pbar-fraud" style={{ width: width(row.fraudShare) }}/></div><span>{formatPercent(row.fraudShare, 1)} <em>({formatInteger(row.fraud)})</em></span></div>
        </div>
      })}
    </div>
    <div className="legend"><span><i className="legend-legit"/>Legitimate (observed label)</span><span><i className="legend-fraud"/>Fraud (observed label)</span></div>
  </>
}
