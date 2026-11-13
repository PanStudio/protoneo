import { describe, expect, it } from 'vitest'
import { renderRich } from './index'

describe('renderRich', () => {
  it('escapes raw HTML tags, inline event handlers, and javascript: links', async () => {
    const malicious = [
      'Hello <script>window.pwn = 1</script> world',
      '<img src="x" onerror="alert(1)">',
      '[click me](javascript:alert(1))',
      '[safe link](https://example.org/doc)',
    ].join('\n\n')

    const html = await renderRich(malicious)
    expect(html).not.toContain('<script')
    expect(html).toContain('&lt;script&gt;')
    expect(html).not.toContain('<img')
    expect(html).not.toContain('href="javascript:')
    expect(html).toContain('href="https://example.org/doc"')
    expect(html).toContain('rel="noopener noreferrer"')
  })

  it('renders inline and display math with KaTeX and blocks unsafe KaTeX commands', async () => {
    const out = await renderRich('Bound is $\\alpha_i + \\beta_i \\le 1$ and:\n\n$$\n\\sum_{k=1}^{n} x_k = N\n$$')
    expect(out).toContain('class="katex"')
    expect(out).toContain('class="katex-display"')

    const untrusted = await renderRich('$\\href{javascript:alert(1)}{bad}$')
    expect(untrusted).not.toContain('<a ')
    expect(untrusted).not.toContain('href="javascript:')
  })

  it('highlights fenced code blocks with Shiki loading languages on demand', async () => {
    const out = await renderRich('```python\ndef bound(x: int) -> int:\n    return x + 1\n```')
    expect(out).toContain('shiki')
    expect(out).toContain('def')
  })
})
