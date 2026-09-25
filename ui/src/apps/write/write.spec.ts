import { describe, expect, it, vi } from 'vitest'
import { createApiClient } from '../../kernel/api/client'
import { matchingScores } from './comparison'
import { parseDiff } from './diff'
import type { ReviewJob } from './store'

describe('Write presentation contracts', () => {
  it('replays split SSE frames through the authenticated typed client', async () => {
    const fetcher = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => new Response(new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode('id: 4\r'))
        controller.enqueue(new TextEncoder().encode('\nevent: update\r\ndata: {"event_id":4}\r\n\r\n'))
        controller.close()
      },
    }), { status: 200, headers: { 'content-type': 'text/event-stream' } }))
    const client = createApiClient({
      baseUrl: 'http://localhost:5002', fetch: fetcher,
      auth: { bearer: () => 'test', confirmed: () => undefined },
    })
    const messages = []
    for await (const message of client.stream('/api/v1/apps/write/turns/{turn_id}/stream', {
      path: { turn_id: 'wt_1' }, query: { after: 3 },
    })) messages.push(message)
    expect(messages).toEqual([{ id: '4', event: 'update', data: '{"event_id":4}' }])
    expect(fetcher.mock.calls[0]?.[0]).toBe('http://localhost:5002/api/v1/apps/write/turns/wt_1/stream?after=3')
    expect((fetcher.mock.calls[0]?.[1]?.headers as Headers).get('Authorization')).toBe('Bearer test')
  })

  it('shows only Review criteria present before and after revision', () => {
    const origin = { decisions: [
      { criterion_id: 'soundness', title: 'Soundness', value: 2 },
      { criterion_id: 'novelty', title: 'Novelty', value: 4 },
    ] } as ReviewJob
    const revised = { decisions: [
      { criterion_id: 'soundness', title: 'Soundness', value: 3 },
      { criterion_id: 'presentation', title: 'Presentation', value: 5 },
    ] } as ReviewJob
    expect(matchingScores(origin, revised)).toEqual([
      { criterionId: 'soundness', title: 'Soundness', before: 2, after: 3 },
    ])
  })

  it('keeps manuscript content as text while classifying diff lines', () => {
    const files = parseDiff('--- a/paper.md\n+++ b/paper.md\n@@ -1 +1 @@\n-<script>old</script>\n+new\n')
    expect(files[0]?.path).toBe('paper.md')
    expect(files[0]?.lines.map((line) => line.kind).slice(0, 5)).toEqual([
      'header', 'header', 'hunk', 'remove', 'add',
    ])
    expect(files[0]?.lines[3]?.text).toBe('-<script>old</script>')
  })
})
