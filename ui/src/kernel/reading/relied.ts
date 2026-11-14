// What the review in hand rests on: each span it cites, with how often. A desk
// provides it; the reading log says which of those sections are still unread.
import type { InjectionKey, Ref } from 'vue'

export const RELIED_ON: InjectionKey<Ref<ReadonlyMap<string, number>>> = Symbol('relied-on')
