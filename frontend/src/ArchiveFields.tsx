import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { createEntity, createSpace, updateEntity, updateSpace, type EntityType } from './domainApi'
import { DropdownChevron } from './DropdownChevron'
import { HttpError } from './http'
import { useDropdown } from './useDropdown'
import { useDropdownPosition } from './useDropdownPosition'
import { useModalFocus } from './useModalFocus'
import './ArchiveFields.css'

export type ArchiveType = EntityType | 'spaces'
export interface ArchiveItem { id: string; name: string; [key: string]: unknown }

export const archiveLabels: Record<ArchiveType, string> = {
  vendors: '商家', materials: '材料', participants: '参与人', spaces: '空间', stages: '装修阶段',
}

const spaceKinds = { house: '房屋', room: '房间', component: '局部构件', surface: '表面' }
const materialFields = { brand: '品牌', model: '型号', color: '颜色', finish: '表面处理' }
const archiveCreated = 'homebuild:archive-created'

export function subscribeArchiveCreated(listener: (type: ArchiveType, item: ArchiveItem) => void) {
  const receive = (event: Event) => {
    const { type, item } = (event as CustomEvent<{ type: ArchiveType; item: ArchiveItem }>).detail
    listener(type, item)
  }
  window.addEventListener(archiveCreated, receive)
  return () => window.removeEventListener(archiveCreated, receive)
}

export function normalizeArchiveText(value: unknown) {
  return typeof value === 'string' ? value.normalize('NFKC').trim().replace(/\s+/gu, ' ').toLowerCase() : ''
}

function spacePath(item: ArchiveItem, spaces: ArchiveItem[]) {
  const names = [item.name]
  const visited = new Set([item.id])
  let parent = spaces.find(space => space.id === item.parent_id)
  while (parent && !visited.has(parent.id)) {
    names.unshift(parent.name)
    visited.add(parent.id)
    const parentId = parent.parent_id
    parent = spaces.find(space => space.id === parentId)
  }
  return names.join(' / ')
}

export function archiveItemLabel(type: ArchiveType, item: ArchiveItem, spaces: ArchiveItem[] = []) {
  if (type === 'spaces') return spacePath(item, spaces)
  const fields = type === 'materials' ? Object.keys(materialFields) : type === 'participants' ? ['role', 'contact'] : type === 'vendors' ? ['contact'] : []
  return [item.name, ...fields.map(key => item[key]).filter(Boolean)].join(' · ')
}

export function archiveSearchText(type: ArchiveType, item: ArchiveItem, spaces: ArchiveItem[] = []) {
  return normalizeArchiveText(archiveItemLabel(type, item, spaces))
}

function conflictItems(reason: unknown): ArchiveItem[] {
  if (!(reason instanceof HttpError) || reason.code !== 'archive_duplicate') return []
  const matches = (reason.detail as { matches?: ArchiveItem[] } | undefined)?.matches
  return Array.isArray(matches) ? matches : []
}

export function ArchiveCreate({ type, options, spaces = options, initialName = '', onCreated, onMatch, onCancel, onBusyChange,
  editing, saveNew, children, submitLabel, submitDisabled = false }: {
  type: ArchiveType; options: ArchiveItem[]; spaces?: ArchiveItem[]; initialName?: string
  onCreated: (item: ArchiveItem) => void; onMatch?: (item: ArchiveItem) => void; onCancel: () => void
  onBusyChange?: (busy: boolean) => void
  editing?: ArchiveItem
  saveNew?: (payload: Record<string, unknown>) => Promise<ArchiveItem>
  children?: (busy: boolean) => ReactNode
  submitLabel?: string
  submitDisabled?: boolean
}) {
  const [name, setName] = useState(editing?.name ?? initialName)
  const [kind, setKind] = useState((editing?.kind ?? 'room') as keyof typeof spaceKinds)
  const [parentId, setParentId] = useState(typeof editing?.parent_id === 'string' ? editing.parent_id : '')
  const [details, setDetails] = useState<Record<string, string>>(() => editing ? Object.fromEntries(
    Object.entries(editing).filter((entry): entry is [string, string] => typeof entry[1] === 'string')
  ) : {})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [matches, setMatches] = useState<ArchiveItem[]>([])
  const submitting = useRef(false)
  const fields = type === 'materials' ? materialFields : type === 'participants' ? { role: '角色', contact: '联系方式' } : type === 'vendors' ? { contact: '联系方式' } : {}
  const sameName = normalizeArchiveText(name) ? options.filter(item => item.id !== editing?.id && normalizeArchiveText(item.name) === normalizeArchiveText(name)) : []
  const existing = matches.length ? matches : sameName
  const label = archiveLabels[type]
  const onlyRoot = editing?.kind === 'house' && editing.parent_id == null &&
    !spaces.some(space => space.id !== editing.id && space.kind === 'house' && space.parent_id == null)
  const parentOptions = editing ? spaces.filter(space => {
    const seen = new Set([editing.id])
    let ancestor: ArchiveItem | undefined = space
    while (ancestor) {
      if (seen.has(ancestor.id)) return false
      seen.add(ancestor.id)
      const parent: unknown = ancestor.parent_id
      ancestor = spaces.find(option => option.id === parent)
    }
    return true
  }) : spaces

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    event.stopPropagation()
    if (submitting.current || submitDisabled) return
    if (!normalizeArchiveText(name)) { setError('请输入档案名称。'); return }
    submitting.current = true
    setBusy(true)
    onBusyChange?.(true)
    setError('')
    setMatches([])
    let item: ArchiveItem
    try {
      const detailValues = Object.fromEntries(Object.keys(fields)
        .filter(key => !editing || (details[key] ?? '') !== (editing[key] ?? ''))
        .filter(key => editing || key in details)
        .map(key => [key, details[key] || null]))
      const payload = type === 'spaces' ? { name, kind,
        parent_id: kind === 'house' ? (editing?.kind === 'house' ? editing.parent_id ?? null : null) : parentId }
        : { name, ...detailValues, ...(editing && (details.notes ?? '') !== (editing.notes ?? '') ? { notes: details.notes || null } : {}) }
      if (editing) {
        const changed = Object.fromEntries(Object.entries(payload).filter(([key, value]) => value !== editing[key]))
        item = Object.keys(changed).length === 0 ? editing
          : type === 'spaces' ? { ...await updateSpace(editing.id, changed) } : await updateEntity(type, editing.id, changed)
      } else {
        item = saveNew ? await saveNew(payload)
          : type === 'spaces' ? { ...await createSpace(payload) } : await createEntity(type, payload)
      }
    } catch (reason) {
      const duplicates = conflictItems(reason)
      setMatches(duplicates)
      setError(duplicates.length ? (onMatch ? '已存在相同档案，请选用已有项或修改输入。' : '已存在相同档案，请修改输入。')
        : reason instanceof HttpError ? reason.message : '保存档案失败，请重试。')
      return
    } finally {
      submitting.current = false
      setBusy(false)
      onBusyChange?.(false)
    }
    // 档案独立保存，通知当前页面已挂载的同类选择器更新选项。
    window.dispatchEvent(new CustomEvent(archiveCreated, { detail: { type, item } }))
    onCreated(item)
  }

  const revise = () => { setError(''); setMatches([]) }
  return <form className="archive-create" onSubmit={submit}>
    <label className="field-stack"><span>{label}名称</span><input required maxLength={200} value={name} disabled={busy} onChange={event => { setName(event.target.value); revise() }} /></label>
    {type === 'spaces' && <div className="archive-create__details">
      <label className="field-stack"><span>空间类型</span><select value={kind} disabled={busy || onlyRoot} onChange={event => { setKind(event.target.value as keyof typeof spaceKinds); revise() }}>{Object.entries(spaceKinds).map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></label>
      {kind !== 'house' && <label className="field-stack"><span>上级空间</span><select required value={parentId} disabled={busy} onChange={event => { setParentId(event.target.value); revise() }}><option value="">请选择上级空间</option>{parentOptions.map(space => <option key={space.id} value={space.id}>{spacePath(space, spaces)}</option>)}</select></label>}
    </div>}
    {Object.keys(fields).length > 0 && <div className="archive-create__details">{Object.entries(fields).map(([key, text]) => <label className="field-stack" key={key}><span>{text}（可选）</span><input value={details[key] ?? ''} disabled={busy} onChange={event => { setDetails({ ...details, [key]: event.target.value }); revise() }} /></label>)}</div>}
    {editing && type !== 'spaces' && <label className="field-stack"><span>备注（可选）</span><textarea rows={2} value={details.notes ?? ''} disabled={busy} onChange={event => { setDetails({ ...details, notes: event.target.value }); revise() }} /></label>}
    {children?.(busy)}
    {error && <p role="alert">{error}</p>}
    {existing.length > 0 && <div className="archive-create__matches">
      <p>{matches.length ? '匹配的档案' : '已有同名档案'}</p>
      <ul>{existing.map(item => <li key={item.id}>{onMatch
        ? <button type="button" className="secondary-button" disabled={busy} onClick={() => onMatch(item)}>{archiveItemLabel(type, item, spaces)}</button>
        : archiveItemLabel(type, item, spaces)}</li>)}</ul>
    </div>}
    <div className="archive-create__actions">
      <button className="primary-button" type="submit" disabled={busy || submitDisabled}>{busy ? '保存中…' : submitLabel ?? (editing ? '保存修改' : `新增${label}`)}</button>
      <button className="secondary-button" type="button" disabled={busy} onClick={onCancel}>取消</button>
    </div>
  </form>
}

export function ReferenceCreateDialog({ title, onClose, children }: {
  title: string; onClose: () => void; children: (setBusy: (busy: boolean) => void) => React.ReactNode
}) {
  const ref = useRef<HTMLDivElement>(null)
  const id = useId()
  const [busy, setBusy] = useState(false)
  useModalFocus(ref, true, () => { if (!busy) onClose() })
  return createPortal(<div className="archive-dialog-backdrop" data-modal-backdrop>
    <div ref={ref} className="archive-dialog" role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1}>
      <h3 id={id}>{title}</h3>
      {children(setBusy)}
    </div>
  </div>, document.body)
}

export function ArchivePicker({ type, label, options, spaces, value, onChange, disabled = false, required = false, allowCreate = true, describeOption }: {
  type: ArchiveType; label: string; options: ArchiveItem[]; spaces?: ArchiveItem[]
  value: string | string[]; onChange: (ids: string[]) => void; disabled?: boolean; required?: boolean
  allowCreate?: boolean; describeOption?: (item: ArchiveItem) => string | undefined
}) {
  const multi = Array.isArray(value)
  const selectedIds = Array.isArray(value) ? value : value ? [value] : []
  const rootRef = useRef<HTMLFieldSetElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const searchRef = useRef<HTMLInputElement>(null)
  const [query, setQuery] = useState('')
  const [newName, setNewName] = useState<string | null>(null)
  const [added, setAdded] = useState<ArchiveItem[]>([])
  const [invalid, setInvalid] = useState(false)
  const { id, open, toggleMenu, openMenu, closeMenu, focusTrigger } = useDropdown({ rootRef, triggerRef, menuRef, disabled })
  const style = useDropdownPosition(triggerRef, open, 320, 240)
  const all = allowCreate ? [...options, ...added.filter(item => !options.some(option => option.id === item.id))] : options
  const hierarchy = spaces ?? (type === 'spaces' ? all : undefined)
  const selected = all.filter(item => selectedIds.includes(item.id))
  const summary = selectedIds.length === 0 ? (multi ? '请选择（可多选）' : type === 'stages' ? '未选择' : '请选择') :
    selected.length === selectedIds.length && selected.length <= 2 ? selected.map(item => archiveItemLabel(type, item, hierarchy)).join('、') :
      multi ? `已选择 ${selectedIds.length} 项` : '已选档案'
  const filtered = all.filter(item => archiveSearchText(type, item, hierarchy).includes(normalizeArchiveText(query)))

  useEffect(() => {
    if (!allowCreate) return
    return subscribeArchiveCreated((category, item) => {
      if (category === type) setAdded(items => [...items.filter(option => option.id !== item.id), item])
    })
  }, [allowCreate, type])
  useEffect(() => { if (open) searchRef.current?.focus({ preventScroll: true }); else setQuery('') }, [open])
  useEffect(() => { if (selectedIds.length) setInvalid(false) }, [selectedIds.length])

  const pick = (item: ArchiveItem) => {
    if (!options.some(option => option.id === item.id)) {
      setAdded(items => items.some(option => option.id === item.id) ? items : [...items, item])
    }
    onChange(multi ? [...new Set([...selectedIds, item.id])] : [item.id])
    setNewName(null)
    closeMenu(true)
  }
  const onMenuKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const controls = Array.from(menuRef.current?.querySelectorAll<HTMLElement>('input, button') ?? [])
    if (event.key === 'Enter' && event.target === searchRef.current) {
      event.preventDefault()
      return
    }
    // 抽屉已有完整 Tab 顺序。普通页面则从菜单末端回到触发器所在的表单顺序。
    if (event.key === 'Tab' && !triggerRef.current?.closest('[aria-modal="true"]')) {
      if (event.shiftKey && event.target === controls[0]) {
        event.preventDefault()
        closeMenu(true)
      } else if (!event.shiftKey && event.target === controls.at(-1)) {
        closeMenu(true)
      }
      return
    }
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
    const index = controls.indexOf(document.activeElement as HTMLElement)
    const next = Math.max(0, Math.min(controls.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1)))
    event.preventDefault()
    controls[next]?.focus()
  }

  return <fieldset ref={rootRef} className="multi-select-field archive-picker" disabled={disabled}>
    <legend>{label}{required && <span className="record-associations__required">（必填）</span>}</legend>
    <div className="multi-select-control">
      {!multi && <select className="select-native-proxy" tabIndex={-1} aria-hidden="true" aria-label={label} disabled={disabled} required={required} value={value as string} onFocus={focusTrigger} onChange={event => onChange(event.target.value ? [event.target.value] : [])} onInvalid={event => { event.preventDefault(); setInvalid(true); focusTrigger() }}>
        <option value="">请选择</option>
        {all.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        {value && selected.length === 0 && <option value={value as string}>已选档案</option>}
      </select>}
      <button ref={triggerRef} type="button" role={multi ? undefined : 'combobox'} className={multi ? 'multi-select-summary' : 'select-trigger'} disabled={disabled} aria-label={`${label}：${summary}`} aria-haspopup="listbox" aria-expanded={open} aria-controls={open ? `${id}-options` : undefined} aria-disabled={disabled} aria-required={multi ? undefined : required} aria-invalid={invalid || undefined} onClick={toggleMenu} onKeyDown={event => {
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); openMenu() }
      }}><span>{summary}</span><DropdownChevron open={open} /></button>
      {invalid && <small role="alert">请选择{label}。</small>}
    </div>
    {open && createPortal(<div ref={menuRef} className="multi-select-options dropdown-portal association-options archive-picker__menu" style={style} onKeyDown={onMenuKeyDown}>
      <input ref={searchRef} type="search" aria-label={`搜索${label}`} placeholder={`搜索${label}`} value={query} onChange={event => setQuery(event.target.value)} />
      {allowCreate && <button className="secondary-button archive-picker__add" type="button" onClick={() => { setNewName(query); closeMenu(true) }}>新增{archiveLabels[type]}</button>}
      <div id={`${id}-options`} role="listbox" aria-label={label} aria-multiselectable={multi || undefined} aria-required={required || undefined} className="archive-picker__list">
        {!multi && (type === 'stages' || (!required && value)) && <button type="button" role="option" aria-selected={false} onClick={() => { onChange([]); closeMenu(true) }}>{type === 'stages' ? '未选择' : '清除选择'}</button>}
        {filtered.map(item => multi
          ? <label key={item.id} role="option" aria-selected={selectedIds.includes(item.id)}><input type="checkbox" aria-label={item.name} aria-description={archiveItemLabel(type, item, hierarchy)} checked={selectedIds.includes(item.id)} onChange={() => selectedIds.includes(item.id) ? onChange(selectedIds.filter(value => value !== item.id)) : onChange([...selectedIds, item.id])} /><span className="multi-select-option__name">{archiveItemLabel(type, item, hierarchy)}</span></label>
          : <button key={item.id} type="button" role="option" aria-selected={selectedIds.includes(item.id)} onClick={() => pick(item)}>{[archiveItemLabel(type, item, hierarchy), describeOption?.(item)].filter(Boolean).join(' · ')}</button>)}
      </div>
      {!filtered.length && <p>{query ? '没有匹配的档案' : '暂无可选档案'}</p>}
    </div>, document.body)}
    {newName !== null && <ReferenceCreateDialog title={`新增${archiveLabels[type]}`} onClose={() => setNewName(null)}>
      {setBusy => <ArchiveCreate type={type} initialName={newName} options={all} spaces={hierarchy} onCreated={pick} onMatch={item => {
        if (!all.some(option => option.id === item.id)) {
          window.dispatchEvent(new CustomEvent(archiveCreated, { detail: { type, item } }))
        }
        pick(item)
      }} onCancel={() => setNewName(null)} onBusyChange={setBusy} />}
    </ReferenceCreateDialog>}
  </fieldset>
}
