export type SourceKind = 'live' | 'heldout' | 'postgres'
const tone: Record<SourceKind, string> = { live: 'source-live', heldout: 'source-heldout', postgres: 'source-postgres' }
/** Small uppercase label naming the population a panel is drawn from. */
export default function SourceTag({ kind, children }: { kind: SourceKind; children: string }) {
  return <span className={`source-tag ${tone[kind]}`}><i/>{children}</span>
}
