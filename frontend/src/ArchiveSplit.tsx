import { useEffect, useState } from 'react'
import { ArchiveCreate, archiveLabels, type ArchiveItem, type ArchiveType } from './ArchiveFields'
import { listArchiveSplitRecords, splitArchive, type ArchiveSplitRecord } from './domainApi'
import { HttpError } from './http'
import { recordTypeLabels } from './recordLabels'
import { formatCalendarDate } from './time'

export function ArchiveSplit({ type, source, options, onSaved, onCancel }: {
  type: ArchiveType
  source: ArchiveItem
  options: ArchiveItem[]
  onSaved: (item: ArchiveItem, count: number) => void
  onCancel: () => void
}) {
  const [records, setRecords] = useState<ArchiveSplitRecord[]>([])
  const [selected, setSelected] = useState<string[]>([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [stale, setStale] = useState(false)
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let active = true
    listArchiveSplitRecords(type, source.id)
      .then(rows => { if (active) setRecords(rows) })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : '关联记录加载失败。') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [type, source.id, revision])

  const included = records.filter(row => selected.includes(row.id))
  const missingLinked = included.some(row => row.required_record_ids?.some(id => !selected.includes(id)))
  const visible = records.filter(row => [row.title, row.occurred_date, recordTypeLabels[row.record_type]].some(
    value => value?.toLowerCase().includes(search.trim().toLowerCase())
  ))
  function reload() {
    setSelected([])
    setError('')
    setStale(false)
    setLoading(true)
    setRevision(value => value + 1)
  }

  return <ArchiveCreate type={type} options={options} onCancel={onCancel}
    submitLabel="拆分并移动记录" submitDisabled={loading || !!error || stale || !included.length || missingLinked}
    saveNew={async payload => {
      try {
        const { item } = await splitArchive(type, source.id, payload,
          included.map(({ id, version }) => ({ id, version })))
        return item
      } catch (reason) {
        if (reason instanceof HttpError && (reason.status === 404 || (reason.status === 409 && reason.code !== 'archive_duplicate'))) {
          setStale(true)
        }
        throw reason
      }
    }} onCreated={item => onSaved(item, included.length)}>
    {busy => <fieldset className="archive-split__records" disabled={busy || loading}>
      <legend>移到新{archiveLabels[type]}的记录</legend>
      {loading ? <p role="status">正在读取关联记录…</p>
        : error ? <p role="alert">{error}</p>
          : records.length === 0 ? <p>这个档案没有可拆分的关联记录。</p>
            : <>
              <p className="muted">原档案保留，只有勾选的正式记录会移到新档案。</p>
              <label className="field-stack"><span>搜索关联记录</span>
                <input type="search" value={search} onChange={event => setSearch(event.target.value)} />
              </label>
              <p aria-live="polite">已选 {selected.length} 条</p>
              {missingLinked && <p role="status">关联的付款和退款需要一起勾选。</p>}
              {visible.length === 0 ? <p>没有匹配的记录。</p> : <ul>{visible.map(row => <li key={row.id}>
                <label>
                  <input type="checkbox" checked={selected.includes(row.id)} disabled={!!row.blocked_reason || stale}
                    onChange={event => {
                      const checked = event.target.checked
                      setSelected(current => checked ? [...current, row.id] : current.filter(id => id !== row.id))
                    }} />
                  <span><strong>{row.title}</strong>
                    <small className="muted">{[recordTypeLabels[row.record_type], row.occurred_date && formatCalendarDate(row.occurred_date), row.blocked_reason ||
                      (row.required_record_ids?.length ? '关联付款或退款' : '')].filter(Boolean).join(' · ')}</small>
                  </span>
                </label>
              </li>)}</ul>}
            </>}
      {(error || stale) && <button type="button" className="secondary-button" onClick={reload}>重新读取关联记录</button>}
    </fieldset>}
  </ArchiveCreate>
}
