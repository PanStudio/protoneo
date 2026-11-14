// Matching a reader's words against the source's own, loaded the first time
// words are looked for rather than with the first paint: the find bar's matcher
// and the quote matcher for the PDF's pages travel together.
export { excerpt, findIn } from './find'
export { quoteNear } from './quote'
