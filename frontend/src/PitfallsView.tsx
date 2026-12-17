import { VoiceField } from './VoiceField'
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type FormEvent, type KeyboardEvent } from 'react'

import { useTopicDraft } from './useTopicDraft'
import { TopicSelect } from './TopicSelect'
import pitfallRegretDiorama from './assets/pitfall-regret-diorama.webp'
import {
  analyzePitfalls,
  createPitfall,
  createPitfallResolution,
  deletePitfall,
  deletePitfallResolution,
  listPitfalls,
  updatePitfall,
  updatePitfallResolution,
  type PitfallAIAnalysis,
  type PitfallEntry,
  type PitfallResolution,
} from './domainApi'
import { beijingToday, formatCalendarDate } from './time'

type Filter = 'all' | 'unresolved' | 'resolved'
const filters: Filter[] = ['all', 'unresolved', 'resolved']

function filterLabel(value: Filter): string {
  return value === 'all' ? '全部' : value === 'unresolved' ? '未处理' : '已处理'
}

function PitfallRegretTheme() {
  return <div className="pitfall-capture__theme">
    <img src={pitfallRegretDiorama} alt="" aria-hidden="true" />
    <h3 id="pitfall-capture-title" aria-label="如果在装修之前就知道这些">
      {'如果在装修之前就知道这些'.split('').map((character, index) => <span aria-hidden="true" key={`${character}-${index}`}>{character}</span>)}
    </h3>
  </div>
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : '操作失败，请稍后重试。'
}

// 会话草稿按表单与记录隔离，输入时立即持久化，避免切导航后丢失。
function useFormDraft(key: string, initial: { date: string; text: string }) {
  const [draft, setDraft] = useState(() => {
    try {
      const value = JSON.parse(sessionStorage.getItem(key) ?? 'null') as { date?: unknown; text?: unknown } | null
      if (value && typeof value.date === 'string' && typeof value.text === 'string') return { date: value.date, text: value.text }
    } catch { /* 存储不可用或旧草稿损坏时仍可正常输入。 */ }
    return initial
  })
  const change = (next: { date: string; text: string }) => {
    setDraft(next)
    try { sessionStorage.setItem(key, JSON.stringify(next)) } catch { /* 保留本页输入。 */ }
  }
  const clear = () => {
    try { sessionStorage.removeItem(key) } catch { /* 本页仍可正常取消或保存。 */ }
    setDraft(initial)
  }
  return { draft, change, clear }
}

function PitfallForm({ item, onSaved, onCancel, initialTopicId }: {
  initialTopicId?: string
  item?: PitfallEntry
  onSaved: () => void
  onCancel?: () => void
}) {
  const { draft, change, clear } = useFormDraft(`homebuild:pitfall:${item?.id ?? 'new'}`, { date: item?.occurred_date ?? beijingToday(), text: item?.description ?? '' })
  const { date: occurredDate, text: description } = draft
  const [saving, setSaving] = useState(false)
  const { value: topicIds, change: setTopicIds, clear: clearTopics } = useTopicDraft(`pitfall:${item?.id ?? `new:${initialTopicId ?? 'none'}`}:topics`, item?.topic_ids ?? (initialTopicId ? [initialTopicId] : []), saving)
  const [error, setError] = useState('')

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!description.trim()) {
      setError('请填写踩坑经过。')
      return
    }
    setSaving(true)
    setError('')
    try {
      const payload = { occurred_date: occurredDate, description: description.trim(), topic_ids: topicIds }
      if (item) await updatePitfall(item.id, payload)
      else await createPitfall(payload)
      clear()
      clearTopics()
      onSaved()
    } catch (reason) {
      setError(messageOf(reason))
    } finally {
      setSaving(false)
    }
  }

  return <form className={`pitfall-form${item ? ' pitfall-form--edit' : ''}`} onSubmit={submit}>
    <div className="pitfall-form__meta">
      <label><span>发生日期</span><input type="date" value={occurredDate} required onChange={(event) => change({ ...draft, date: event.target.value })} /></label>
    </div>
    <label className="pitfall-form__content"><span>踩坑经过</span><VoiceField><textarea value={description} maxLength={10000} rows={item ? 4 : 3} placeholder="发生了什么？" onChange={(event) => change({ ...draft, text: event.target.value })} /></VoiceField></label>
    <TopicSelect value={topicIds} onChange={setTopicIds} disabled={saving} />
    <div className="pitfall-form__actions">
      {error && <p className="error-text" role="alert">{error}</p>}
      {onCancel && <button type="button" className="secondary-button" onClick={() => { clear(); clearTopics(); onCancel() }}>放弃修改</button>}
      <button type="submit" disabled={saving}>{saving ? '保存中…' : item ? '保存修改' : '记下这次踩坑'}</button>
    </div>
  </form>
}

function ResolutionForm({ pitfallId, item, onSaved, onCancel }: {
  pitfallId: string
  item?: PitfallResolution
  onSaved: () => void
  onCancel: () => void
}) {
  const { draft, change, clear } = useFormDraft(`homebuild:pitfall:${pitfallId}:resolution:${item?.id ?? 'new'}`, { date: item?.resolved_date ?? beijingToday(), text: item?.content ?? '' })
  const { date: resolvedDate, text: content } = draft
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!content.trim()) {
      setError('请填写处理内容。')
      return
    }
    setSaving(true)
    setError('')
    try {
      const payload = { resolved_date: resolvedDate, content: content.trim() }
      if (item) await updatePitfallResolution(item.id, payload)
      else await createPitfallResolution(pitfallId, payload)
      clear()
      onSaved()
    } catch (reason) {
      setError(messageOf(reason))
    } finally {
      setSaving(false)
    }
  }
  return <form className="resolution-form" onSubmit={submit}>
    <label className="resolution-form__date"><span>处理日期</span><input type="date" value={resolvedDate} required onChange={(event) => change({ ...draft, date: event.target.value })} /></label>
    <label className="resolution-form__content"><span>处理内容</span><VoiceField><textarea rows={3} maxLength={10000} value={content} placeholder="这次做了什么、结果怎样？" onChange={(event) => change({ ...draft, text: event.target.value })} /></VoiceField></label>
    <div className="resolution-form__actions"><button type="button" className="secondary-button" onClick={() => { clear(); onCancel() }}>{item ? '放弃修改' : '放弃本次处理'}</button><button type="submit" disabled={saving}>{saving ? '保存中…' : item ? '保存修改' : '追加处理记录'}</button></div>
    {error && <p className="error-text" role="alert">{error}</p>}
  </form>
}

function AnalysisList({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  return <section><h4>{title}</h4>{items.length > 0 ? <ul>{items.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul> : <p className="muted">{empty}</p>}</section>
}

export function PitfallsView({ initialPitfallId, initialTopicId, initialMatchId }: { initialPitfallId?: string; initialTopicId?: string; initialMatchId?: string } = {}) {
  const openedInitialPitfall = useRef('')
  const [filter, setFilter] = useState<Filter>('all')
  const [items, setItems] = useState<PitfallEntry[]>([])
  const [summary, setSummary] = useState({ total: 0, unresolved: 0, resolved: 0 })
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [editingId, setEditingId] = useState(initialPitfallId ?? '')
  const [addingToId, setAddingToId] = useState('')
  const [editingResolutionId, setEditingResolutionId] = useState('')
  const focusedMatch = useRef('')
  useEffect(() => { if (!initialMatchId || focusedMatch.current === initialMatchId) return; const frame = requestAnimationFrame(() => { const node = Array.from(document.querySelectorAll<HTMLElement>('[data-search-match]')).find(element => element.dataset.searchMatch === initialMatchId); if (node) focusedMatch.current = initialMatchId; node?.focus({ preventScroll: true }); node?.scrollIntoView?.({ block: 'center' }) }); return () => cancelAnimationFrame(frame) }, [initialMatchId, items])
  const [analysis, setAnalysis] = useState<PitfallAIAnalysis | null>(null)
  const [analyzing, setAnalyzing] = useState(false)
  const [analysisError, setAnalysisError] = useState('')
  const [revision, setRevision] = useState(0)
  const analysisGeneration = useRef(0)
  useEffect(() => () => { analysisGeneration.current += 1 }, [])
  const filterTabsRef = useRef<HTMLDivElement>(null)
  const allTabRef = useRef<HTMLButtonElement>(null)
  const [filterIndicatorStyle, setFilterIndicatorStyle] = useState<CSSProperties>({})

  useLayoutEffect(() => {
    const update = () => {
      const activeTab = filterTabsRef.current?.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]')
      if (!activeTab) return
      setFilterIndicatorStyle({
        '--tab-indicator-left': `${activeTab.offsetLeft}px`,
        '--tab-indicator-width': `${activeTab.offsetWidth}px`,
      } as CSSProperties)
    }
    update()
    window.addEventListener('resize', update)
    return () => window.removeEventListener('resize', update)
  }, [filter])

  const handleFilterKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
    const tabs = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]'))
    const currentIndex = tabs.indexOf(event.target as HTMLButtonElement)
    if (currentIndex < 0 || tabs.length === 0) return
    event.preventDefault()
    const nextIndex = event.key === 'Home' ? 0
      : event.key === 'End' ? tabs.length - 1
        : (currentIndex + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length
    tabs[nextIndex].focus()
    tabs[nextIndex].click()
  }

  useEffect(() => {
    let active = true
    setLoading(true)
    setLoadError('')
    listPitfalls(filter).then((data) => {
      if (!active) return
      setItems(data.items)
      setSummary(data.summary)
    }).catch((error: unknown) => {
      if (active) setLoadError(messageOf(error))
    }).finally(() => {
      if (active) setLoading(false)
    })
    return () => { active = false }
  }, [filter, revision])

  useEffect(() => {
    if (!initialPitfallId || loading || openedInitialPitfall.current === initialPitfallId) return
    openedInitialPitfall.current = initialPitfallId
    setEditingId(initialPitfallId)
    requestAnimationFrame(() => {
      const entry = document.getElementById(`pitfall-${initialPitfallId}`)
      // 深链接先稳定键盘焦点，再明确把目标事项带到可视区域。
      entry?.focus({ preventScroll: true }); entry?.scrollIntoView?.({ block: 'start' })
    })
  }, [initialPitfallId, loading])

  const refresh = () => {
    analysisGeneration.current += 1
    setAnalyzing(false)
    if (analysis || analyzing) setAnalysisError('数据已变化，请重新分析。')
    setEditingId('')
    setAddingToId('')
    setEditingResolutionId('')
    setAnalysis(null)
    setRevision((value) => value + 1)
  }

  const removePitfall = async (item: PitfallEntry) => {
    if (!window.confirm(`确认永久删除这条踩坑记录吗？\n\n其 ${item.resolutions.length} 条处理记录也会一并删除，此操作无法恢复。`)) return
    try {
      await deletePitfall(item.id)
      refresh()
    } catch (error) {
      setLoadError(messageOf(error))
    }
  }

  const removeResolution = async (item: PitfallResolution) => {
    if (!window.confirm('确认永久删除这条处理记录吗？此操作无法恢复。')) return
    try {
      await deletePitfallResolution(item.id)
      refresh()
    } catch (error) {
      setLoadError(messageOf(error))
    }
  }

  const runAnalysis = async () => {
    const generation = ++analysisGeneration.current
    setAnalyzing(true)
    setAnalysisError('')
    setAnalysis(null)
    try {
      const result = await analyzePitfalls()
      if (generation === analysisGeneration.current) setAnalysis(result)
    } catch (error) {
      if (generation === analysisGeneration.current) setAnalysisError(messageOf(error))
    } finally {
      if (generation === analysisGeneration.current) setAnalyzing(false)
    }
  }

  return <section className="view-panel pitfalls-page">
    <header className="pitfalls-page__header"><div><h2>踩坑记录</h2></div><details className="pitfall-more-actions"><summary>更多操作</summary><button type="button" className="secondary-button" disabled={analyzing || summary.total === 0} onClick={runAnalysis}>{analyzing ? 'AI 分析中…' : '一键分析全部'}</button></details></header>

    <section className="pitfall-capture" aria-labelledby="pitfall-capture-title"><PitfallRegretTheme /><PitfallForm initialTopicId={initialTopicId} onSaved={refresh} /></section>

    <div className="pitfall-toolbar">
      <div className="pitfall-summary" aria-label="踩坑记录摘要"><span><strong>{summary.total}</strong> 全部</span><span><strong>{summary.unresolved}</strong> 未处理</span><span><strong>{summary.resolved}</strong> 已处理</span></div>
      <div ref={filterTabsRef} className="segmented-control" role="tablist" aria-label="筛选踩坑记录" style={filterIndicatorStyle} onKeyDown={handleFilterKeyDown}>{filters.map((value) => <button key={value} ref={value === 'all' ? allTabRef : undefined} type="button" role="tab" aria-selected={filter === value} tabIndex={filter === value ? 0 : -1} className={filter === value ? 'is-active' : ''} onClick={() => setFilter(value)}>{filterLabel(value)}</button>)}</div>
    </div>

    {analysisError && <div className="analysis-message analysis-message--error" role="alert"><strong>分析未完成</strong><p>{analysisError}</p><button type="button" className="secondary-button" onClick={runAnalysis}>重试</button></div>}
    {analyzing && <div className="analysis-message" role="status"><strong>正在回顾全部踩坑与处理过程…</strong></div>}
    {analysis && <article className="pitfall-analysis"><header><div><span className="record-type-tag">AI 复盘</span><h3>全部踩坑分析</h3></div><small>{analysis.provider} · {analysis.model}</small></header><p className="pitfall-analysis__summary">{analysis.summary}</p><div className="pitfall-analysis__grid"><AnalysisList title="重复出现的问题" items={analysis.recurring_patterns} empty="未发现明确的重复模式。" /><AnalysisList title="采取过的处理方式" items={analysis.approaches} empty="暂无可归纳的处理方式。" /><AnalysisList title="尚未处理" items={analysis.unresolved_items} empty="没有识别到未处理事项。" /><AnalysisList title="后续避免建议" items={analysis.prevention_advice} empty="暂无额外建议。" /></div><p className="muted">AI 建议仅供参考，请核实。</p></article>}

    {loadError && <div className="empty-state" role="alert"><h3>加载失败</h3><p>{loadError}</p><button type="button" onClick={() => setRevision((value) => value + 1)}>重新加载</button></div>}
    {loading && <div className="empty-state" role="status"><h3>正在加载踩坑记录…</h3></div>}
    {!loading && !loadError && items.length === 0 && <div className="empty-state">
      <h3>{summary.total === 0 ? '还没有踩坑记录' : '当前筛选下没有记录'}</h3>
      {summary.total > 0 && filter !== 'all' && <button type="button" onClick={() => { setFilter('all'); allTabRef.current?.focus({ preventScroll: true }) }}>清除筛选</button>}
    </div>}

    {!loading && !loadError && items.length > 0 && <div className="pitfall-timeline">{items.map((item, motionIndex) => <article id={`pitfall-${item.id}`} tabIndex={-1} className="pitfall-entry timeline-motion-item" data-motion-index={motionIndex} style={{ '--motion-index': motionIndex } as CSSProperties} key={item.id}>
      <div className="pitfall-entry__date"><time dateTime={item.occurred_date}>{formatCalendarDate(item.occurred_date)}</time></div>
      <div className="pitfall-entry__body">
        <header><span className={`status-tag status-tag--${item.status === 'resolved' ? 'success' : 'warning'}`}>{item.status === 'resolved' ? '已处理' : '未处理'}</span><div className="inline-actions"><button type="button" className="text-button" onClick={() => { setEditingId(item.id); setAddingToId('') }}>修改</button><button type="button" className="text-button text-button--danger" onClick={() => void removePitfall(item)}>删除</button></div></header>
        {editingId === item.id ? <PitfallForm item={item} onSaved={refresh} onCancel={() => setEditingId('')} /> : <p className="pitfall-entry__description">{item.description}</p>}
        <section className="resolution-history"><header><div><h4>处理过程</h4><span>{item.resolutions.length} 条</span></div><button type="button" className="secondary-button" onClick={() => { setAddingToId(item.id); setEditingResolutionId(''); setEditingId('') }}>+ 追加处理</button></header>
          {item.resolutions.map((resolution) => <div className="resolution-item" key={resolution.id} data-search-match={resolution.id} tabIndex={-1}><div className="resolution-item__marker" aria-hidden="true" /><div className="resolution-item__content">{editingResolutionId === resolution.id ? <ResolutionForm pitfallId={item.id} item={resolution} onSaved={refresh} onCancel={() => setEditingResolutionId('')} /> : <><header><time dateTime={resolution.resolved_date}>{formatCalendarDate(resolution.resolved_date)}</time><div className="inline-actions"><button type="button" className="text-button" onClick={() => { setEditingResolutionId(resolution.id); setAddingToId('') }}>修改</button><button type="button" className="text-button text-button--danger" onClick={() => void removeResolution(resolution)}>删除</button></div></header><p>{resolution.content}</p></>}</div></div>)}
          {addingToId === item.id && <ResolutionForm pitfallId={item.id} onSaved={refresh} onCancel={() => setAddingToId('')} />}
        </section>
      </div>
    </article>)}</div>}
  </section>
}
