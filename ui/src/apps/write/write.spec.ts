import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import { createApiClient, type ApiClient } from '../../kernel/api/client'
import { ApiError } from '../../kernel/api/problem'
import { kernelServicesKey } from '../../kernel/services'
import { matchingScores } from './comparison'
import { parseDiff } from './diff'
import { outcomeNote, sessionStanding, sessionsWaiting, stoppedSay, turnTrouble } from './progress'
import { useWriteStore, type ReviewJob, type TurnBrief, type WriteSessionSummary } from './store'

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

  it('reads whose move a listed session is from the server summary', () => {
    const brief = (status: TurnBrief['status'], changed = 0): TurnBrief => ({ turn_id: 't', status, changed, created_at: '2025-01-01T00:00:00Z' })
    const summary = (part: Partial<WriteSessionSummary>): WriteSessionSummary => ({
      session_id: 's', workspace_path: '/w', active_file: 'paper.tex', created_at: '', updated_at: '',
      turns: 0, edits: 0, waiting: 0, latest: null, active: null, ...part,
    })
    expect(sessionStanding(summary({})).lane).toBe('yours')
    expect(sessionStanding(summary({ turns: 2, edits: 2, waiting: 1, latest: brief('completed', 1) })).lane).toBe('yours')
    expect(sessionStanding(summary({ turns: 2, edits: 1, latest: brief('running'), active: brief('running') })).lane).toBe('work')
    expect(sessionStanding(summary({ turns: 1, latest: brief('failed') })).stopped?.status).toBe('failed')
    expect(sessionStanding(summary({ turns: 1, edits: 1, latest: brief('failed', 1) })).lane).toBe('done')
    expect(sessionStanding(summary({ turns: 3, edits: 2, latest: brief('completed', 1) }))).toMatchObject({ lane: 'done', edits: 2, waiting: 0 })

    // The drive bar lists only the sessions waiting on you, edits to review first.
    const waiting = sessionsWaiting([
      summary({ session_id: 'new', workspace_path: '/home/me/thesis/', updated_at: '2025-01-01' }),
      summary({ session_id: 'busy', turns: 1, latest: brief('running'), active: brief('running') }),
      summary({ session_id: 'edits', turns: 1, edits: 1, waiting: 1, latest: brief('completed', 1), updated_at: '2025-01-02' }),
    ])
    expect(waiting.map((w) => [w.id, w.action, w.say])).toEqual([
      ['edits', 'Review edits', '1 edit waits for you'],
      ['new', 'Ask for an edit', 'Waiting for your first instruction'],
    ])
    expect(waiting[1]).toMatchObject({ to: '/write/sessions/new', where: 'thesis', title: 'paper.tex' })
  })

  it('says what a turn without an edit reported, never its bare status', () => {
    expect(outcomeNote('completed')).toBeNull()
    expect(outcomeNote(null)).toBeNull()
    expect(outcomeNote('nothing_to_change')).toBe('The writer reported: Nothing to change.')
    expect(outcomeNote('The abstract is already two sentences.')).toBe('The writer reported: The abstract is already two sentences.')
  })

  it('says why a turn stopped in one sentence, keeping the whole print aside', () => {
    const esc = String.fromCharCode(27)
    const said = 'error: model target refused the request'
    const stderr = `Traceback (most recent call last):\n  File "agent.py", line 9\n${esc}[31m${said}${esc}[0m\n`
    expect(turnTrouble(stderr)).toEqual({ say: 'Model target refused the request.', full: `Traceback (most recent call last):\n  File "agent.py", line 9\n${said}` })
    expect(turnTrouble('server restarted during this turn')).toEqual({ say: 'The server restarted during this turn.', full: null })
    expect(turnTrouble('No such file')).toEqual({ say: 'No such file.', full: null })
    expect(turnTrouble("agent.errors.TargetRefused: model target 'q' refused: 429").say).toBe("Model target 'q' refused: 429.")
    const long = `x ${'word '.repeat(60)}`
    expect(turnTrouble(long).say).toMatch(/^X word.*word…$/)
    expect(turnTrouble(long).say.length).toBeLessThanOrEqual(141)
    expect(turnTrouble(long).full).toBe(long.trim())
    expect(stoppedSay({ status: 'cancelled', error: null })).toBe('You stopped the last turn before it changed anything.')
    expect(stoppedSay({ status: 'failed', error: '' })).toBe('The last turn ended without an edit.')
  })
})

describe('Write store', () => {
  it('keeps a failed verdict on its turn and leaves the session error to the session', async () => {
    const put = vi.fn(async () => {
      throw new Error('the server is busy')
    })
    const get = vi.fn(async () => [])
    const app = createApp(defineComponent({ render: () => null }))
    app.provide(kernelServicesKey, { api: { get, put } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const write = app.runWithContext(() => useWriteStore())
    write.error = 'This session did not load'

    await write.setVerdict('t1', 'kept')
    expect(write.verdictError).toEqual({ t1: 'the server is busy' })
    expect(write.error).toBe('This session did not load')

    await write.summaries()
    expect(get).toHaveBeenCalledWith('/api/v1/apps/write/sessions/summary')
    expect([write.error, write.loading]).toEqual(['This session did not load', false])

    put.mockResolvedValueOnce({ turn_id: 't1', verdict: 'kept' } as never)
    await write.setVerdict('t1', 'kept')
    expect(write.verdictError).toEqual({})
  })

  it('tells a session the server does not have from one that failed to load', async () => {
    const gone = new ApiError({ type: 'about:blank', title: 'Not found', status: 404, detail: "no write session 'ws_x'" })
    const get = vi.fn(async () => {
      throw gone
    })
    const app = createApp(defineComponent({ render: () => null }))
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const write = app.runWithContext(() => useWriteStore())

    await write.loadSession('ws_x')
    expect([write.missing, write.error]).toEqual([true, gone.message])

    get.mockRejectedValue(new ApiError({ type: 'about:blank', title: 'Server error', status: 500 }))
    await write.loadSession('ws_x')
    expect(write.missing).toBe(false)
  })

  it('shares one summaries read between the drive bar and the list, until a write', async () => {
    const get = vi.fn(async () => [])
    const post = vi.fn(async () => ({ turn_id: 't1' }))
    const app = createApp(defineComponent({ render: () => null }))
    app.provide(kernelServicesKey, { api: { get, post } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const write = app.runWithContext(() => useWriteStore())

    await write.summaries()
    await write.loadSessions()
    expect(get).toHaveBeenCalledTimes(1)

    await write.launchTask('s1', 'Tighten the abstract')
    await write.loadSessions()
    expect(get).toHaveBeenCalledTimes(2)
  })

  it('drops the shared summaries read once it hears a turn has finished', async () => {
    const reads: string[] = []
    const get = vi.fn(async (path: string) => {
      reads.push(path)
      if (path.endsWith('/sessions/summary')) return []
      if (path.endsWith('/turns/{turn_id}')) return { turn_id: 't1', status: 'completed' }
      return path.endsWith('/events') ? [] : {}
    })
    const app = createApp(defineComponent({ render: () => null }))
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const write = app.runWithContext(() => useWriteStore())

    await write.loadSessions()
    await write.follow('t1')
    await write.loadSessions()
    expect(reads.filter((p) => p.endsWith('/sessions/summary'))).toHaveLength(2)
  })
})
