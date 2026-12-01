/** Loading / unavailable placeholder for a data panel. Never renders numbers. */
export default function DataState({ title, message, hint, onRetry, loading = false, compact = false }: { title: string; message?: string; hint?: string; onRetry?: () => void; loading?: boolean; compact?: boolean }) {
  if (loading) return <div className={`empty-state loading-state${compact ? ' compact-state' : ''}`} aria-live="polite"><span>◫</span><b>{title}</b><div className="skeleton-lines"><i/><i/><i/></div></div>
  return <div className={`empty-state error-state${compact ? ' compact-state' : ''}`} role="alert">
    <span>!</span><b>{title}</b>{message && <p>{message}</p>}{hint && <p className="state-hint">{hint}</p>}
    {onRetry && <button type="button" className="ghost-button" onClick={onRetry}>Retry</button>}
  </div>
}
