// Moving through the source a step at a time: to the next section, figure or
// table, or marked passage, as the room's single keys ask.
import type { Ref } from 'vue'
import type { HeadingEntry, ObjectEntry, Span } from '../source/adapters'
import type { SpanMark } from '../source/layers'
import type { PdfPosition } from '../source/PdfPane.vue'
import type { RoomAction } from './keys'
import { readingPlace, stepHeading, stepMarked, stepObject } from './room'

interface Steps {
  structure: () => { outline: readonly HeadingEntry[]; objects: readonly ObjectEntry[] }
  spans: () => readonly Span[]
  order: () => ReadonlyMap<string, number>
  surface: () => { goHeading: (spanId: string) => void; goObject: (entry: ObjectEntry) => void } | null | undefined
  section: Ref<string | null>
  position: Ref<PdfPosition | null>
  /** Every mark a step may stop at, the margin's notes too. */
  stops: () => readonly SpanMark[]
  held: () => string | undefined
  showSpan: (spanId: string, quote: string | null) => void
}

export function useRoomSteps(o: Steps) {
  let lastObject = -1

  function step(action: RoomAction): boolean {
    const dir = action.startsWith('next') ? 1 : -1
    if (action.endsWith('section')) {
      const heading = stepHeading(o.structure().outline, o.section.value, dir)
      if (heading) o.surface()?.goHeading(heading.span_id)
      return !!heading
    }
    const objects = o.structure().objects
    const at = stepObject(objects, o.position.value?.page ?? 1, lastObject, dir)
    const entry = at === null ? undefined : objects[at]
    if (entry) o.surface()?.goObject(entry)
    lastObject = entry ? at! : lastObject
    return !!entry
  }

  /** j and k on the page: the next marked passage, in hand and painted, or the next section where nothing is marked. */
  function stepPassage(dir: 1 | -1): boolean {
    const stops = o.stops()
    if (!stops.length) return step(dir > 0 ? 'next-section' : 'previous-section')
    const order = o.order()
    const next = stepMarked(stops, order, readingPlace(order, o.spans(), o.held(), o.position.value?.page ?? null, dir), dir)
    if (next) o.showSpan(next.spanId, next.quote ?? null)
    return !!next
  }

  return { step, stepPassage }
}
