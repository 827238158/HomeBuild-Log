import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createPortal } from 'react-dom'
import { ReferenceCreateDialog } from './ArchiveFields'
import { HttpError } from './http'
import { createTopic, listTopics, type Topic } from './topicsApi'
import { useDropdown } from './useDropdown'
import { useDropdownPosition } from './useDropdownPosition'
import { DropdownChevron } from './DropdownChevron'

function QuickTopicForm({ onPick, onCancel, onBusyChange }: {
  onPick: (topic: Topic) => void; onCancel: () => void; onBusyChange: (busy: boolean) => void
}) {
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [matches, setMatches] = useState<Topic[]>([])
  const submitting = useRef(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    // 弹窗通过 Portal 打开，阻止提交事件继续传到外层的记录表单。
    event.preventDefault()
    event.stopPropagation()
    if (submitting.current) return
    const trimmed = name.trim()
    if (!trimmed) { setError('请输入主题名称。'); return }
    setError('')
    setMatches([])
    setBusy(true)
    onBusyChange(true)
    submitting.current = true
    let topic: Topic
    try {
      topic = await createTopic({ name: trimmed })
    } catch (reason) {
      if (reason instanceof HttpError && reason.code === 'topic_duplicate') {
        const duplicates = (reason.detail as { matches?: Topic[] } | undefined)?.matches
        setMatches(Array.isArray(duplicates) ? duplicates : [])
        setError('已有同名主题，请选用已有主题或修改名称。')
      } else {
        setError(reason instanceof HttpError ? reason.message : '保存主题失败，请重试。')
      }
      return
    } finally {
      submitting.current = false
      setBusy(false)
      onBusyChange(false)
    }
    onPick(topic)
  }

  return <form className="archive-create" onSubmit={submit}>
    <label className="field-stack"><span>主题名称</span><input required maxLength={200} value={name} disabled={busy} onChange={event => {
      setName(event.target.value)
      setError('')
      setMatches([])
    }} /></label>
    {error && <p role="alert">{error}</p>}
    {matches.length > 0 && <div className="archive-create__matches"><ul>{matches.map(topic => <li key={topic.id}>
      {topic.status === 'archived' ? <span>{topic.name}（已归档，恢复后可选）</span>
        : <button type="button" className="secondary-button" disabled={busy} onClick={() => onPick(topic)}>{topic.name}</button>}
    </li>)}</ul></div>}
    <div className="archive-create__actions">
      <button type="submit" className="primary-button" disabled={busy}>{busy ? '保存中…' : '新增主题'}</button>
      <button type="button" className="secondary-button" disabled={busy} onClick={onCancel}>取消</button>
    </div>
  </form>
}

export function TopicSelect({ value, onChange, disabled = false, label = '所属主题（可选）' }: {
  value: string[]; onChange: (ids: string[]) => void; disabled?: boolean; label?: string
}) {
  const [topics, setTopics] = useState<Topic[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const [creating, setCreating] = useState(false)
  const rootRef = useRef<HTMLFieldSetElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const addRef = useRef<HTMLButtonElement>(null)
  const { id, open, toggleMenu, closeMenu } = useDropdown({ rootRef, triggerRef, menuRef, disabled })
  const style = useDropdownPosition(triggerRef, open)
  useEffect(() => {
    let active = true
    setLoading(true); setError('')
    listTopics().then(result => { if (active) setTopics(result.items) })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : '主题读取失败，请重试。') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [retry])
  const selected = topics.filter(topic => value.includes(topic.id))
  const missing = value.some(id => !topics.some(topic => topic.id === id))
  const summary = value.length === 0 ? '请选择（可多选）' : missing ? `已选择 ${value.length} 个主题` : selected.length <= 2 ? selected.map(topic => topic.name).join('、') : `已选择 ${value.length} 个主题`
  const pick = (topic: Topic) => {
    setTopics(current => current.some(item => item.id === topic.id) ? current.map(item => item.id === topic.id ? topic : item) : [topic, ...current])
    if (!value.includes(topic.id)) onChange([...value, topic.id])
    setCreating(false)
  }
  return <fieldset ref={rootRef} className="multi-select-field" disabled={disabled}>
    <legend>{label}</legend>
    <div className="multi-select-control">
      <button ref={triggerRef} className="multi-select-summary" type="button" disabled={disabled} aria-label={`${label}：${summary}`} aria-haspopup="listbox" aria-expanded={open} aria-controls={open ? `${id}-topics` : undefined} onPointerDown={event => event.preventDefault()} onClick={toggleMenu} onKeyDown={event => {
        if (event.key === 'Tab' && !event.shiftKey && open && !loading) {
          event.preventDefault()
          addRef.current?.focus({ preventScroll: true })
        }
      }}>
        <span>{summary}</span><DropdownChevron open={open} />
      </button>
      {open && createPortal(<div ref={menuRef} className="multi-select-options dropdown-portal archive-picker__menu" style={style}>
        <button ref={addRef} className="secondary-button archive-picker__add" type="button" disabled={loading} onClick={() => { closeMenu(true); setCreating(true) }}>新增主题</button>
        {loading ? <span role="status">正在读取主题…</span> : error ? <div><p role="alert">{error}</p><button className="dropdown-retry" type="button" onClick={() => setRetry(value => value + 1)}>重试</button></div> : null}
        <div id={`${id}-topics`} role="listbox" aria-multiselectable="true" aria-label={label}>{!loading && !error && (topics.length === 0 ? <p>暂无可选主题</p> : topics.map(topic => {
          const checked = value.includes(topic.id)
          // 已归档的已有归属可以移除，但恢复前不可新增归属。
          return <label key={topic.id} role="option" aria-selected={checked} aria-disabled={topic.status === 'archived' && !checked}>
            <input type="checkbox" aria-label={topic.name} checked={checked} disabled={disabled || (topic.status === 'archived' && !checked)} onChange={() => onChange(checked ? value.filter(id => id !== topic.id) : [...value, topic.id])} />
            <span className="multi-select-option__name">{topic.name}</span>{topic.status === 'archived' && <span className="multi-select-option__meta">已归档</span>}
          </label>
        }))}</div>
      </div>, document.body)}
    </div>
    {creating && <ReferenceCreateDialog title="新增主题" onClose={() => setCreating(false)}>
      {setBusy => <QuickTopicForm onPick={pick} onCancel={() => setCreating(false)} onBusyChange={setBusy} />}
    </ReferenceCreateDialog>}
  </fieldset>
}
