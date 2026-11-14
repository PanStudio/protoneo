// Static registry of app UIs, compiled into the build. The kernel shell merges
// it with the manifests the server returns from GET /api/v1/apps; an app shows
// in navigation only when the server serves it. Route components are lazy.
import type { AppRegistry, AppRunPage, AppRunRef } from '../kernel/shell/registry'

const text = (value: unknown): string | null => (typeof value === 'string' && value ? value : null)

/** A review run opens its job's page; a run started from a paper without a job opens the paper. */
export function reviewRunPage({ meta }: AppRunRef): AppRunPage | null {
  const job = text(meta.job_id)
  if (job) return { to: `/review/jobs/${encodeURIComponent(job)}`, label: 'Open the review' }
  const paper = text(meta.submission_id)
  return paper ? { to: `/review/submissions/${encodeURIComponent(paper)}`, label: 'Open the paper' } : null
}

export const apps: AppRegistry = [
  {
    name: 'review',
    navLabel: 'Review',
    icon: 'document',
    links: [
      {
        label: 'Papers',
        to: '/review',
        icon: 'document',
        badge: async () => (await (await import('./review/queue/store')).useQueueStore().papers()).filter((p) => p.needs_you).length,
      },
      { label: 'Programs', to: '/review/programs', icon: 'program' },
      { label: 'Batches', to: '/review/batches', icon: 'copy' },
    ],
    sourceNoun: 'paper',
    home: () => import('./review/ReviewHomePanel.vue'),
    runPage: reviewRunPage,
    waiting: async () => {
      const [{ useQueueStore }, { paperAction, paperWhy }, { useReviewStore }] = await Promise.all([
        import('./review/queue/store'), import('./review/queue/papers'), import('./review/store'),
      ])
      return async () => {
        const queue = useQueueStore()
        const [read, papers] = await Promise.all([queue.overview(), queue.papers()])
        const waiting = papers.filter((p) => p.needs_you)
        // Rows carry the program's id; the drive bar says its name, as the overview lists it.
        const names = new Map(read.programs.map((p) => [p.program.program_id, p.program.name]))
        if (waiting.some((p) => !names.has(p.program_id))) {
          const review = useReviewStore()
          if (!review.programs.length) await review.loadPrograms()
          for (const p of review.programs) names.set(p.programId, p.name)
        }
        return waiting.map((item) => {
          const next = paperAction(item)
          return {
            id: item.submission_id,
            title: item.title,
            action: next.label,
            say: paperWhy(item),
            to: next.href ?? `/review/submissions/${item.submission_id}`,
            sourceTitle: true,
            where: [names.get(item.program_id) ?? item.program_id, item.track].filter(Boolean).join(' · '),
            since: item.updated_at,
          }
        })
      }
    },
    // After the panel, the report writer works outside the run; the same shared read says so.
    working: async () => {
      const [{ useQueueStore }, { paperAction }] = await Promise.all([import('./review/queue/store'), import('./review/queue/papers')])
      const papers = await useQueueStore().papers()
      return papers
        .filter((p) => p.stage === 'drafting')
        .map((item) => ({
          id: `report:${item.submission_id}`,
          title: `Writing the report on ${item.title}`,
          to: paperAction(item).href ?? `/review/submissions/${item.submission_id}`,
          // No row says when the writing began; a time from the launch would overstate it.
          since: null,
        }))
    },
    commands: async () => {
      const [{ useQueueStore }, { useReviewStore }, { jobWords }, { mergePapers }] = await Promise.all([
        import('./review/queue/store'),
        import('./review/store'),
        import('./review/format'),
        import('./review/queue/papers'),
      ])
      const review = useReviewStore()
      const queue = useQueueStore()
      if (!review.programs.length) await review.loadPrograms().catch(() => undefined)
      const all = await queue.jobs().catch(() => [])
      // One entry per paper, its latest job, as the Papers ledger keeps it.
      const byId = new Map(all.map((j) => [j.jobId, j]))
      const jobs = mergePapers([], all).flatMap((r) => byId.get(r.job_id ?? '') ?? [])
      const names = new Map(review.programs.map((p) => [p.programId, p.name]))
      return [
        { id: 'rev:add', label: 'Add papers', group: 'Actions', detail: 'Review', icon: 'plus', to: '/review/new' },
        { id: 'rev:import', label: 'Import review form', group: 'Actions', detail: 'Review', icon: 'upload', to: '/review/programs/import' },
        { id: 'rev:batch', label: 'Start a batch', group: 'Actions', detail: 'Review', icon: 'copy', to: '/review/batches/new' },
        { id: 'rev:compare', label: 'Compare papers', group: 'Places', detail: 'Review', icon: 'scale', to: '/review/compare' },
        ...review.programs.map((p) => ({
          id: `rev:prog:${p.programId}`,
          label: p.name,
          detail: p.programId,
          group: 'Programs',
          icon: 'program',
          keywords: [p.programId, p.kind],
          to: `/review/programs/${p.programId}`,
        })),
        ...jobs.slice(0, 30).map((j) => ({
          id: `rev:job:${j.jobId}`,
          label: j.title || j.jobId,
          detail: `${names.get(j.programId) ?? j.programId} · ${jobWords(j).label}`,
          group: 'Papers',
          icon: 'document',
          keywords: [j.jobId, j.submissionId, j.programId, j.runId],
          to: `/review/jobs/${j.jobId}`,
        })),
      ]
    },
    routes: [
      { path: '/review', name: 'review-queue', component: () => import('./review/queue/QueuePage.vue') },
      { path: '/review/all', name: 'review-list', component: () => import('./review/ReviewList.vue') },
      { path: '/review/compare', name: 'review-compare', component: () => import('./review/CompareView.vue') },
      { path: '/review/new', name: 'review-new', component: () => import('./review/launch/LaunchView.vue') },
      { path: '/review/batches', name: 'review-batches', component: () => import('./review/cohort/BatchList.vue') },
      { path: '/review/batches/new', name: 'review-batch-new', component: () => import('./review/cohort/BatchLaunch.vue') },
      {
        path: '/review/batches/:batchId',
        name: 'review-batch',
        component: () => import('./review/cohort/CohortPage.vue'),
        props: (route) => ({ batchId: String(route.params.batchId) }),
      },
      {
        path: '/review/programs',
        name: 'review-programs',
        component: () => import('./review/programs/ProgramList.vue'),
      },
      {
        path: '/review/programs/import',
        name: 'review-program-import',
        component: () => import('./review/programs/ImportView.vue'),
      },
      {
        path: '/review/programs/:programId',
        name: 'review-program',
        component: () => import('./review/programs/ProgramPage.vue'),
        props: (route) => ({ programId: String(route.params.programId) }),
      },
      {
        path: '/review/jobs/:jobId',
        name: 'review-job',
        component: () => import('./review/JobPage.vue'),
        props: (route) => ({ jobId: String(route.params.jobId) }),
        meta: { workspace: true },
      },
      { path: '/review/submissions/:submissionId', name: 'review-submission', component: () => import('./review/desk/SubmissionPage.vue'), props: (route) => ({ submissionId: String(route.params.submissionId) }), meta: { workspace: true } },
    ],
  },
  {
    name: 'write',
    navLabel: 'Write',
    icon: 'edit',
    links: [
      { label: 'Sessions', to: '/write', icon: 'edit' },
    ],
    home: () => import('./write/WriteHomePanel.vue'),
    waiting: async () => {
      const [{ useWriteStore }, { sessionsWaiting }] = await Promise.all([import('./write/store'), import('./write/progress')])
      return async () => sessionsWaiting(await useWriteStore().summaries())
    },
    commands: () => [
      { id: 'write:new', label: 'Start a Write session', group: 'Actions', detail: 'Write', icon: 'edit', to: '/write/new' },
    ],
    routes: [
      { path: '/write', name: 'write-list', component: () => import('./write/WriteList.vue') },
      { path: '/write/new', name: 'write-new', component: () => import('./write/WriteNew.vue') },
      {
        path: '/write/sessions/:sessionId',
        name: 'write-session',
        component: () => import('./write/SessionPage.vue'),
        props: (route) => ({ sessionId: String(route.params.sessionId) }),
      },
    ],
  },
  {
    name: 'decision',
    navLabel: 'Decide',
    icon: 'scale',
    links: [
      { label: 'Decisions', to: '/decision', icon: 'scale' },
    ],
    home: () => import('./decision/DecisionHomePanel.vue'),
    waiting: async () => {
      const [{ useDecisionStore }, { decisionsWaiting }] = await Promise.all([import('./decision/store'), import('./decision/lanes')])
      return async () => {
        const decisions = useDecisionStore()
        await decisions.refresh()
        return decisionsWaiting(decisions.runs, decisions.choiceOf)
      }
    },
    runPage: ({ id }) => ({ to: `/decision/runs/${encodeURIComponent(id)}`, label: 'Open the decision' }),
    commands: () => [
      { id: 'dec:new', label: 'Start a decision', group: 'Actions', detail: 'Decide', icon: 'scale', to: '/decision/new' },
    ],
    routes: [
      { path: '/decision', name: 'decision-list', component: () => import('./decision/DecisionList.vue') },
      { path: '/decision/new', name: 'decision-new', component: () => import('./decision/DecisionNew.vue') },
      {
        path: '/decision/runs/:runId',
        name: 'decision-run',
        component: () => import('./decision/DecisionRunPage.vue'),
        props: (route) => ({ runId: String(route.params.runId) }),
      },
    ],
  },
]
