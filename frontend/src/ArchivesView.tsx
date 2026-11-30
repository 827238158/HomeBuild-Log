import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  ArchiveCreate, archiveItemLabel, archiveLabels, archiveSearchText, normalizeArchiveText,
  type ArchiveItem, type ArchiveType,
} from './ArchiveFields'
import { deleteEntity, deleteSpace, listEntities, listSpaces, mergeArchive } from './domainApi'
import { HttpError } from './http'
import { useNavigationGuard } from './navigationGuard'
import './archives-view.css'

const categories: ArchiveType[] = ['vendors', 'materials', 'participants', 'spaces', 'stages']

export function ArchivesView({ initialType }: { initialType: ArchiveType }) {
  const [type, setType] = useState(initialType)
  const [items, setItems] = useState<ArchiveItem[]>([])
  const [query, setQuery] = useState('')
  const [creating, setCreating] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [merging, setMerging] = useState(false)
  const [mergeSourceId, setMergeSourceId] = useState('')
  const [mergeTargetId, setMergeTargetId] = useState('')
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [actionError, setActionError] = useState('')
  const [feedback, setFeedback] = useState('')
  const [revision, setRevision] = useState(0)
  const [locatedId, setLocatedId] = useState('')
  const locatedRow = useRef<HTMLLIElement>(null)
  const addButton = useRef<HTMLButtonElement>(null)
  const createArea = useRef<HTMLDivElement>(null)
  const mergeForm = useRef<HTMLFormElement>(null)
  const mergeSelect = useRef<HTMLSelectElement>(null)
  const mergeTrigger = useRef<HTMLButtonElement>(null)
  const label = archiveLabels[type]
  const pendingAction = deleting || merging
  useNavigationGuard(creating)

  useEffect(() => {
    let active = true
    setLoading(true)
    setLoadError('')
    const load = type === 'spaces' ? listSpaces() : listEntities(type)
    load.then((rows) => { if (active) setItems(rows ?? []) })
      .catch((reason: unknown) => {
        if (active) setLoadError(reason instanceof Error ? reason.message : `${label}加载失败。`)
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [type, label, revision])

  useEffect(() => {
    if (locatedId && !loading) locatedRow.current?.focus()
  }, [locatedId, loading])

  useEffect(() => {
    if (creating) createArea.current?.querySelector('input')?.focus()
  }, [creating])

  useEffect(() => {
    if (mergeSourceId) (mergeSelect.current ?? mergeForm.current)?.focus({ preventScroll: true })
  }, [mergeSourceId])

  const spaces = type === 'spaces' ? items : undefined
  const rootCount = spaces?.filter(item => item.kind === 'house' && item.parent_id == null).length ?? 0
  const parentIds = new Set(spaces?.map(item => item.parent_id))
  const search = normalizeArchiveText(query).split(' ').filter(Boolean)
  const visible = items.filter(item => {
    const searchable = archiveSearchText(type, item, spaces)
    return search.every(word => searchable.includes(word))
  })

  function switchType(next: ArchiveType) {
    if (next === type) return
    setType(next)
    setItems([])
    setQuery('')
    setMergeSourceId('')
    setMergeTargetId('')
    setLocatedId('')
    setFeedback('')
    setActionError('')
    setLoading(true)
  }

  function locate(item: ArchiveItem, message: string) {
    // 立即定位档案，再重新读取列表与重复标记。
    setItems(current => current.some(row => row.id === item.id) ? current : [...current, item])
    setRevision(value => value + 1)
    setCreating(false)
    setQuery('')
    setLocatedId(item.id)
    setFeedback(message)
  }

  async function remove(item: ArchiveItem) {
    if (deleting || !window.confirm(`确认永久删除${label}“${item.name}”吗？此操作无法恢复。`)) return
    setDeleting(true)
    setActionError('')
    setFeedback('')
    try {
      if (type === 'spaces') await deleteSpace(item.id)
      else await deleteEntity(type, item.id)
      setItems(current => current.filter(row => row.id !== item.id))
      setRevision(value => value + 1)
      setLocatedId('')
      setFeedback(`${label}“${item.name}”已删除。`)
    } catch (reason: unknown) {
      setActionError(reason instanceof Error ? reason.message : `删除${label}失败。`)
    } finally {
      setDeleting(false)
    }
  }

  function mergeTargets(source: ArchiveItem) {
    if (typeof source.duplicate_group !== 'string') return []
    // 搜索只筛选展示行，同组保留项仍从完整档案列表选择。
    return items.filter(item => item.id !== source.id && item.duplicate_group === source.duplicate_group
      && (type !== 'spaces' || item.kind === source.kind))
  }

  function closeMerge(restoreFocus = false) {
    setMergeSourceId('')
    setMergeTargetId('')
    if (restoreFocus) requestAnimationFrame(() => mergeTrigger.current?.focus({ preventScroll: true }))
  }

  async function merge(event: FormEvent<HTMLFormElement>, source: ArchiveItem) {
    event.preventDefault()
    if (pendingAction || loading || loadError || !mergeTargets(source).some(item => item.id === mergeTargetId)) return
    setMerging(true)
    setActionError('')
    setFeedback('')
    try {
      const { item, moved_record_count } = await mergeArchive(type, source.id, mergeTargetId)
      setItems(current => current.filter(row => row.id !== source.id).map(row => row.id === item.id ? item : row))
      closeMerge()
      locate(item, `已保留${label}“${item.name}”，已迁移 ${moved_record_count} 条记录的引用。`)
    } catch (reason: unknown) {
      setActionError(reason instanceof Error ? reason.message : `合并${label}失败。`)
      if (reason instanceof HttpError && (reason.status === 404 || reason.code === 'archive_merge_changed')) {
        closeMerge()
        setRevision(value => value + 1)
      }
    } finally {
      setMerging(false)
    }
  }

  return <section className="view-panel archives-view" aria-labelledby="archives-title">
    <header>
      <h2 id="archives-title">装修档案</h2>
      <button ref={addButton} type="button" className="primary-button" disabled={creating || loading || !!loadError || pendingAction || !!mergeSourceId} onClick={() => {
        setCreating(true)
        setActionError('')
        setFeedback('')
        setLocatedId('')
      }}>新增{label}</button>
    </header>
    <div className="archives-view__categories" role="group" aria-label="档案分类">
      {categories.map(category => <button key={category} type="button" className="secondary-button" aria-pressed={category === type}
        disabled={creating || pendingAction} onClick={() => switchType(category)}>{archiveLabels[category]}</button>)}
    </div>
    {creating && <div ref={createArea}><ArchiveCreate type={type} options={items} spaces={spaces} initialName={query.trim()}
      onCreated={item => locate(item, `${label}“${item.name}”已新增。`)}
      onMatch={item => locate(item, `已定位到现有${label}“${item.name}”。`)}
      onCancel={() => { setCreating(false); requestAnimationFrame(() => addButton.current?.focus({ preventScroll: true })) }} /></div>}
    <div className="archives-view__tools">
      <label className="field-stack">
        <span>搜索{label}</span>
        <input type="search" value={query} disabled={creating || !!mergeSourceId} onChange={event => { setQuery(event.target.value); setLocatedId('') }} />
      </label>
      {!loading && !loadError && <span className="muted">{visible.length} 项</span>}
    </div>
    {feedback && <p role="status">{feedback}</p>}
    {actionError && !mergeSourceId && <p role="alert">{actionError}</p>}
    {loading && <p role="status">正在加载{label}…</p>}
    {loadError && <div role="alert"><p>{loadError}</p><button type="button" className="secondary-button" onClick={() => setRevision(value => value + 1)}>重试</button></div>}
    {(items.length > 0 || (!loading && !loadError)) && (visible.length ? <ul className="archives-view__list" aria-label={`已有${label}`}>
      {visible.map(item => {
        const systemRoot = rootCount === 1 && item.kind === 'house' && item.parent_id == null
        const hasChildren = parentIds.has(item.id)
        const itemLabel = archiveItemLabel(type, item, spaces)
        const located = item.id === locatedId
        const targets = mergeTargets(item)
        const mergeOpen = mergeSourceId === item.id
        const selectedTarget = mergeOpen ? targets.find(target => target.id === mergeTargetId) : undefined
        const actionsDisabled = pendingAction || creating || loading || !!loadError || !!mergeSourceId
        return <li key={item.id} ref={located ? locatedRow : undefined} tabIndex={located ? -1 : undefined}
          className={located ? 'archives-view__located' : undefined}>
          <div className="archives-view__item">
            <strong>{itemLabel}</strong>
            {item.duplicate === true && <div className="archives-view__metadata">
              <small className="archives-view__duplicate">历史重复</small>
              {typeof item.record_count === 'number' && <small className="muted">{item.record_count} 条关联记录</small>}
            </div>}
            {item.duplicate === true && typeof item.notes === 'string' && item.notes.trim() && <small className="muted">{item.notes}</small>}
          </div>
          <div className="archives-view__actions">
            {targets.length > 0 && <button type="button" className="secondary-button" aria-expanded={mergeOpen}
              aria-label={`合并重复${label} ${itemLabel}`} disabled={actionsDisabled} onClick={event => {
                mergeTrigger.current = event.currentTarget
                setMergeSourceId(item.id)
                setMergeTargetId(targets.length === 1 ? targets[0].id : '')
                setActionError('')
                setFeedback('')
              }}>合并重复</button>}
            {systemRoot ? <small className="muted">系统根空间不可删除</small> : hasChildren ? <small className="muted">含下级空间，无法删除</small>
              : <button type="button" className="danger-button" aria-label={`删除${itemLabel}`} disabled={actionsDisabled} onClick={() => void remove(item)}>删除</button>}
          </div>
          {mergeOpen && <form ref={mergeForm} tabIndex={-1} className="archives-view__merge" aria-label="合并重复档案" onSubmit={event => void merge(event, item)}>
            {targets.length === 1 ? <p className="archives-view__retained">
              <strong>保留档案</strong>
              <span>{archiveItemLabel(type, targets[0], spaces)}</span>
              <small className="muted">{String(targets[0].record_count)} 条关联记录</small>
            </p> : <label className="field-stack">
              <span>保留档案</span>
              <select ref={mergeSelect} value={mergeTargetId} disabled={pendingAction} required onChange={event => setMergeTargetId(event.target.value)}>
                <option value="">选择要保留的档案</option>
                {targets.map(target => <option key={target.id} value={target.id}>
                  {archiveItemLabel(type, target, spaces)} · {String(target.record_count)} 条关联记录
                </option>)}
              </select>
            </label>}
            {typeof selectedTarget?.notes === 'string' && selectedTarget.notes.trim() && <p className="muted">{selectedTarget.notes}</p>}
            <p>合并后，上方档案将被移除，原有引用{hasChildren ? '和下级空间' : ''}会转到保留档案。</p>
            {actionError && <p role="alert">{actionError}</p>}
            <div className="archives-view__actions">
              <button type="button" className="secondary-button" disabled={pendingAction} onClick={() => { closeMerge(true); setActionError('') }}>取消</button>
              <button type="submit" className="danger-button" disabled={!selectedTarget || pendingAction || loading || !!loadError}>{merging ? '正在合并…' : '确认合并'}</button>
            </div>
          </form>}
        </li>
      })}
    </ul> : <p className="muted">{search.length ? `没有找到匹配的${label}。` : `还没有${label}。`}</p>)}
  </section>
}
