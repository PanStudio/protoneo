// Lazy rich-text renderer for notes and grounded conversations.
// Keeps markdown-it, KaTeX, and Shiki out of the initial entry bundle.

export interface RenderRichOptions {
  /** Render inline $...$ and display $$...$$ math with KaTeX (default true). */
  math?: boolean
  /** Highlight fenced code blocks with Shiki, loading languages on demand (default true). */
  code?: boolean
}

export async function renderRich(markdown: string, options?: RenderRichOptions): Promise<string> {
  if (!markdown) return ''
  const { renderRichInternal } = await import('./engine')
  return renderRichInternal(markdown, options)
}
