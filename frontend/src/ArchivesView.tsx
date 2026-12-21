import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  ArchiveCreate, ArchivePicker, archiveItemLabel, archiveLabels, archiveSearchText, normalizeArchiveText,
  type ArchiveItem, type ArchiveType,
} from './ArchiveFields'
import { deleteEntity, deleteSpace, listEntities, listSpaces, mergeArchive } from './domainApi'
import { ArchiveSplit } from './ArchiveSplit'
import { HttpError } from './http'
import { useNavigationGuard } from './navigationGuard'
import './archives-view.css'

const categories: ArchiveType[] = ['vendors', 'materials', 'participants', 'spaces', 'stages']

function shareDuplicateGroup(source: ArchiveItem, target: ArchiveItem) {
  return typeof source.duplicate_group === 'string' && source.duplicate_group === target.duplicate_group
}

function recordCountLabel(item: ArchiveItem) {
  return typeof item.record_count === 'number' ? `${item.record_count} 条关联记录` : undefined
}

export function ArchivesView({ initialType }: { initialType: ArchiveType }) {
  const [type, setType] = useState(initialType)
  const [items, setItems] = useState<ArchiveItem[]>([])
  const [query, setQuery] = useState('')
  const [creating, setCreating] = useState(false)
  const [rowAction, setRowAction] = useState<{ id: string; kind: 'edit' | 'split' } | null>(null)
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
  const rowActionArea = useRef<HTMLDivElement>(null)
  const rowActionTrigger = useRef<HTMLButtonElement>(null)
  const mergeForm = useRef<HTMLFormElement>(null)
  const mergeTrigger = useRef<HTMLButtonElement>(null)
  const label = archiveLabels[type]
  const pendingAction = deleting || merging
  useNavigationGuard(creating || !!rowAction)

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
    if (rowAction) rowActionArea.current?.querySelector('input')?.focus({ preventScroll: true })
  }, [creating, rowAction])

  useEffect(() => {
    if (mergeSourceId) mergeForm.current?.querySelector<HTMLElement>('[role="combobox"]')?.focus()
  }, [mergeSourceId])

  const spaces = type === 'spaces' ? items : undefined
  const rootCount = spaces?.filter(item => item.kind === 'house' && item.parent_id == null).length ?? 0
  const parentIds = new Set(spaces?.map(item => item.parent_id))
  const spacesById = new Map(spaces?.map(item => [item.id, item]))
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
    setItems(current => current.some(row => row.id === item.id) ? current.map(row => row.id === item.id ? { ...row, ...item } : row) : [...current, item])
    setRevision(value => value + 1)
    setCreating(false)
    setRowAction(null)
    setQuery('')
    setLocatedId(item.id)
    setFeedback(message)
  }

  function openRowAction(item: ArchiveItem, kind: 'edit' | 'split', button: HTMLButtonElement) {
    rowActionTrigger.current = button
    setRowAction({ id: item.id, kind })
    setActionError('')
    setFeedback('')
    setLocatedId('')
  }

  function cancelRowAction() {
    setRowAction(null)
    requestAnimationFrame(() => rowActionTrigger.current?.focus({ preventScroll: true }))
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

  function canMergeInto(source: ArchiveItem, target: ArchiveItem) {
    if (source.id === target.id) return false
    if (type !== 'spaces') return true
    if (source.kind !== target.kind || (rootCount === 1 && source.kind === 'house' && source.parent_id == null)) return false
    const visited = new Set([target.id])
    let parentId = target.parent_id
    while (typeof parentId === 'string') {
      if (parentId === source.id || visited.has(parentId)) return false
      visited.add(parentId)
      parentId = spacesById.get(parentId)?.parent_id
    }
    return true
  }

  function closeMerge(restoreFocus = false) {
    setMergeSourceId('')
    setMergeTargetId('')
    if (restoreFocus) requestAnimationFrame(() => mergeTrigger.current?.focus({ preventScroll: true }))
  }

  async function merge(event: FormEvent<HTMLFormElement>, source: ArchiveItem, target: ArchiveItem | undefined) {
    event.preventDefault()
    if (pendingAction || loading || loadError || !target || !canMergeInto(source, target)) return
    setMerging(true)
    setActionError('')
    setFeedback('')
    try {
      const { item, moved_record_count } = await mergeArchive(type, source.id, target.id, !shareDuplicateGroup(source, target))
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
      <button ref={addButton} type="button" className="primary-button" disabled={creating || loading || !!loadError || pendingAction || !!mergeSourceId || !!rowAction} onClick={() => {
        setCreating(true)
        setActionError('')
        setFeedback('')
        setLocatedId('')
      }}>新增{label}</button>
    </header>
    <div className="archives-view__categories" role="group" aria-label="档案分类">
      {categories.map(category => <button key={category} type="button" className="secondary-button" aria-pressed={category === type}
        disabled={creating || pendingAction || !!rowAction} onClick={() => switchType(category)}>{archiveLabels[category]}</button>)}
    </div>
    {creating && <div ref={createArea}><ArchiveCreate type={type} options={items} spaces={spaces} initialName={query.trim()}
      onCreated={item => locate(item, `${label}“${item.name}”已新增。`)}
      onMatch={item => locate(item, `已定位到现有${label}“${item.name}”。`)}
      onCancel={() => { setCreating(false); requestAnimationFrame(() => addButton.current?.focus({ preventScroll: true })) }} /></div>}
    <div className="archives-view__tools">
      <label className="field-stack">
        <span>搜索{label}</span>
        <input type="search" value={query} disabled={creating || !!mergeSourceId || !!rowAction} onChange={event => { setQuery(event.target.value); setLocatedId('') }} />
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
        const mergeOpen = mergeSourceId === item.id
        // 页面搜索只筛选展示行，保留档案可从完整列表中搜索。
        const targets = mergeOpen ? items.filter(target => canMergeInto(item, target)) : []
        const selectedTarget = mergeOpen ? targets.find(target => target.id === mergeTargetId) : undefined
        const rowMode = rowAction?.id === item.id ? rowAction.kind : null
        const actionsDisabled = pendingAction || creating || loading || !!loadError || !!mergeSourceId || !!rowAction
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
            <button type="button" className="secondary-button" aria-expanded={rowMode === 'edit'} aria-label={`修改${label} ${itemLabel}`}
              disabled={actionsDisabled} onClick={event => openRowAction(item, 'edit', event.currentTarget)}>修改</button>
            {item.record_count !== 0 && <button type="button" className="secondary-button" aria-expanded={rowMode === 'split'} aria-label={`拆分${label} ${itemLabel}`}
              disabled={actionsDisabled} onClick={event => openRowAction(item, 'split', event.currentTarget)}>拆分</button>}
            {items.some(target => canMergeInto(item, target)) && <button type="button" className="secondary-button" aria-expanded={mergeOpen}
              aria-label={`合并${label} ${itemLabel}`} disabled={actionsDisabled} onClick={event => {
                const duplicates = items.filter(target => canMergeInto(item, target) && shareDuplicateGroup(item, target))
                mergeTrigger.current = event.currentTarget
                setMergeSourceId(item.id)
                setMergeTargetId(duplicates.length === 1 ? duplicates[0].id : '')
                setActionError('')
                setFeedback('')
              }}>合并</button>}
            {systemRoot ? <small className="muted">系统根空间不可删除</small> : hasChildren ? <small className="muted">含下级空间，无法删除</small>
              : <button type="button" className="danger-button" aria-label={`删除${itemLabel}`} disabled={actionsDisabled} onClick={() => void remove(item)}>删除</button>}
          </div>
          {rowMode && <div ref={rowActionArea} className="archives-view__merge" role="region" aria-label={rowMode === 'edit' ? '修改档案' : '拆分档案'}>
            {rowMode === 'edit'
              ? <ArchiveCreate type={type} options={items} spaces={spaces} editing={item} onCancel={cancelRowAction}
                onCreated={saved => locate(saved, `${label}“${saved.name}”已修改。`)} />
              : <ArchiveSplit type={type} source={item} options={items} onCancel={cancelRowAction}
                onSaved={(saved, count) => locate(saved, `已将 ${count} 条记录移到${label}“${saved.name}”。`)} />}
          </div>}
          {mergeOpen && <form ref={mergeForm} className="archives-view__merge" aria-label="合并档案" onSubmit={event => void merge(event, item, selectedTarget)}>
            <ArchivePicker type={type} label="保留档案" options={targets} spaces={spaces} value={mergeTargetId}
              required disabled={pendingAction} allowCreate={false} describeOption={recordCountLabel} onChange={ids => {
                setMergeTargetId(ids[0] ?? '')
                setActionError('')
              }} />
            {selectedTarget && recordCountLabel(selectedTarget) && <small className="muted">{recordCountLabel(selectedTarget)}</small>}
            {typeof selectedTarget?.notes === 'string' && selectedTarget.notes.trim() && <p className="muted">{selectedTarget.notes}</p>}
            <p>合并会移除「{itemLabel}」，原有引用{hasChildren ? '和下级空间' : ''}会转到{selectedTarget ? `「${archiveItemLabel(type, selectedTarget, spaces)}」` : '保留档案'}。</p>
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
