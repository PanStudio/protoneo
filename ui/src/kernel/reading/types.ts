// The reading room's wire types, named once from the generated schema.
import type { components } from '../api/schema'

type S = components['schemas']

export type Note = S['Note']
export type Anchor = S['Anchor']
export type Conversation = S['Conversation']
export type ConversationDetail = S['ConversationDetail']
export type ReaderExchange = S['ReaderExchange']
export type ReaderAnswer = S['ReaderAnswer']
export type ReaderParagraph = S['ReaderParagraph']
export type ReaderInfo = S['ReaderInfo']
export type ReaderEvent = S['ReaderStarted'] | S['ReaderStatus'] | S['ReaderDelta'] | S['ReaderRestart'] | S['ReaderDone'] | S['ReaderError']
export type ReaderPhase = S['ReaderStatus']['phase']
export type Citation = S['Citation']

export type AidsPage = S['AidsPage']
export type DefinitionAid = S['DefinitionAid']
export type AidCitation = S['AidCitation']

/** What a note or a question is about: spans, and the exact words when the reader selected some. */
export interface Passage {
  spanIds: string[]
  quote: string | null
  page: number | null
}

/** 501 from a route that is declared but not built yet, so the room says so calmly. */
export type LoadStatus = 'idle' | 'loading' | 'ready' | 'unavailable' | 'error'
