// A venue's form repeats itself: the question carries "(required)" beside the
// form's own flag, and the instructions open by saying the question again.

/** The question without a trailing "(required)" or "(optional)"; the card says which beside it. */
export function questionTitle(question: string): string {
  return question.replace(/\s*\((?:required|optional)\)\s*$/i, '').trim() || question
}

/** The instructions without the question said again at their start. */
export function questionHint(question: string, instructions: string | null | undefined): string {
  const text = (instructions ?? '').trim()
  const title = questionTitle(question)
  if (!title || text.length <= title.length || text.slice(0, title.length).toLowerCase() !== title.toLowerCase()) return text
  const rest = text.slice(title.length)
  // "Reasons to Accepted papers…" is not a repeat: the title must end on a word boundary.
  if (/^\w/.test(rest)) return text
  return rest.replace(/^\s*(?:\((?:required|optional)\))?[\s:.–—-]*/i, '')
}
