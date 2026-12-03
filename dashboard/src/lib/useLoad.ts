import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '../api/client'

export type Load<T> = { status: 'loading' } | { status: 'ready'; data: T } | { status: 'error'; error: ApiError }
export const asApiError = (e: unknown) => e instanceof ApiError ? e : new ApiError(e instanceof Error ? e.message : 'Unexpected error')

/** Loads one data source and exposes loading / ready / error states plus a reload callback. */
export function useLoad<T>(loader: () => Promise<T>) {
  const [state, setState] = useState<Load<T>>({ status: 'loading' })
  const reload = useCallback(() => {
    setState({ status: 'loading' })
    loader().then(data => setState({ status: 'ready', data })).catch(e => setState({ status: 'error', error: asApiError(e) }))
  }, [loader])
  useEffect(reload, [reload])
  return [state, reload] as const
}
