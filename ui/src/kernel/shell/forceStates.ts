/* The /design gallery draws every state of a part at once, but a browser
   holds :hover or :focus on one element at a time. So each rule that names
   one of those states gets a twin keyed on a class (`.pn-force-hover`, ...),
   inserted right after it in the same layer, so the cascade is unchanged and
   the gallery shows exactly what the live rule draws. */
const PSEUDO = /:(focus-visible|focus-within|focus|hover|active)(?![\w-])/g

export function forceSelector(selector: string): string | null {
  const forced = selector.replace(PSEUDO, '.pn-force-$1')
  return forced === selector ? null : forced
}

const seen = new WeakSet<CSSStyleSheet>()

export function forceStates(doc: Document = document): void {
  for (const sheet of Array.from(doc.styleSheets)) {
    if (seen.has(sheet)) continue
    seen.add(sheet)
    try {
      twin(sheet)
    } catch {
      // A sheet from another origin cannot be read; it holds no kit rules.
    }
  }
}

function twin(parent: CSSStyleSheet | CSSGroupingRule): void {
  const rules = parent.cssRules
  // Backwards, so an inserted twin never shifts a rule still to visit.
  for (let i = rules.length - 1; i >= 0; i--) {
    const rule = rules[i]
    if (rule instanceof CSSStyleRule) {
      const forced = forceSelector(rule.selectorText)
      if (forced) parent.insertRule(`${forced}{${rule.style.cssText}}`, i + 1)
    } else if (rule instanceof CSSGroupingRule) {
      twin(rule)
    }
  }
}
