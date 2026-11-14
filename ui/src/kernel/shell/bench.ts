import type { RunInfo } from '../run/adapters'

type Row = Pick<RunInfo, 'app' | 'title' | 'status' | 'createdAt'>

const STOPPED = ['failed', 'interrupted']

/** The stopped runs still worth a footnote on Home: a later run of the same app on the
 *  same title means you already started that paper again, so the old stop is history
 *  (it stays on the runs page). Runs without a title cannot be matched and all show. */
export function stillStopped<T extends Row>(items: readonly T[]): T[] {
  const superseded = (r: T) =>
    !!r.title && items.some((o) => o !== r && o.app === r.app && o.title === r.title && (o.createdAt ?? '') > (r.createdAt ?? ''))
  return items.filter((r) => STOPPED.includes(r.status) && !superseded(r))
}
