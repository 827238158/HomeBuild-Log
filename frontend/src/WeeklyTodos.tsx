import { useEffect, useState, type FormEvent } from 'react'
import { HttpError, requestJson } from './http'
import { useNavigationGuard } from './navigationGuard'
import { beijingToday, formatCalendarDate } from './time'
import { VoiceField } from './VoiceField'
import './WeeklyTodos.css'

type Todo = { id: string; date: string; text: string; done: boolean; version: number }
const endpoint = '/weekly-todos'
const weekdays = ['一', '二', '三', '四', '五', '六', '日']

// 北京时间决定今天，纯日期的跨周、跨年运算独立于设备时区。
function shift(date: string, days: number) {
  const next = new Date(date)
  next.setUTCDate(next.getUTCDate() + days)
  return next.toISOString().slice(0, 10)
}

export default function WeeklyTodos() {
  const [day, setDay] = useState(beijingToday)
  const [rows, setRows] = useState<Todo[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [retry, setRetry] = useState(0)
  const [draft, setDraft] = useState('')
  const [edit, setEdit] = useState<Todo | null>(null)
  const [busy, setBusy] = useState(false)
  const [voiceBusy, setVoiceBusy] = useState(false)
  const [error, setError] = useState('')
  const [stale, setStale] = useState(false)
  const today = beijingToday()
  const start = shift(day, -((new Date(day).getUTCDay() + 6) % 7))
  const items = rows.filter(row => row.date === day)
  const text = edit?.text ?? draft
  const locked = busy || voiceBusy || !!edit
  useNavigationGuard(locked || !!draft)

  useEffect(() => {
    let active = true
    setLoading(true)
    setLoadError('')
    setRows([])
    requestJson<Todo[]>(`${endpoint}?start=${start}`)
      .then(data => { if (active) setRows(data) })
      .catch(reason => { if (active) setLoadError(reason instanceof Error ? reason.message : '周待办加载失败') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [start, retry])

  function select(date: string) {
    if (stale) setRetry(value => value + 1)
    setDay(date)
    setError('')
    setStale(false)
  }

  async function save(row: Todo | null, change: Partial<Pick<Todo, 'date' | 'text' | 'done'>> | null) {
    if (busy || voiceBusy || stale) return
    setBusy(true)
    setError('')
    try {
      if (!row) {
        const added = await requestJson<Todo>(endpoint, { method: 'POST', body: JSON.stringify(change) })
        setRows(current => [...current, added])
        setDraft('')
      } else {
        const path = `${endpoint}/${encodeURIComponent(row.id)}`
        if (!change) {
          await requestJson(`${path}?version=${row.version}`, { method: 'DELETE' })
          setRows(current => current.filter(item => item.id !== row.id))
        } else {
          const updated = await requestJson<Todo>(path, { method: 'PATCH', body: JSON.stringify({ ...change, version: row.version }) })
          setRows(current => current.map(item => item.id === row.id ? updated : item))
          select(updated.date)
        }
        setEdit(null)
      }
    } catch (reason) {
      // 旧版本不能直接重试覆盖，保留输入，等用户核对后再刷新。
      if (row && reason instanceof HttpError && [404, 409].includes(reason.status)) {
        setStale(true)
        setError('这条待办已变更，请重新加载后核对。')
      } else setError(reason instanceof Error ? reason.message : '操作失败，请重试')
    } finally { setBusy(false) }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (text.trim() && !loading && !loadError) void save(edit, { text: text.trim(), date: edit?.date ?? day })
  }

  return <section className="weekly" aria-label="每周待办">
    <div className="weekly-nav">
      <h3 aria-live="polite">{formatCalendarDate(day)}{day === today && ' · 今天'}</h3>
      <div>
        <button type="button" disabled={locked} onClick={() => select(shift(day, -7))}>上周</button>
        <button type="button" disabled={locked} onClick={() => select(beijingToday())}>今天</button>
        <button type="button" disabled={locked} onClick={() => select(shift(day, 7))}>下周</button>
      </div>
    </div>
    <div className="weekly-days" role="group" aria-label="选择日期">
      {weekdays.map((name, index) => {
        const date = shift(start, index)
        const todos = rows.filter(row => row.date === date)
        const count = todos.filter(row => !row.done).length
        const summary = todos.length ? count ? `${count}项未完成` : '全部完成' : ''
        return <button type="button" key={date} disabled={locked} aria-pressed={date === day} aria-current={date === today ? 'date' : undefined}
          aria-label={`${formatCalendarDate(date)} 周${name} ${summary}`} onClick={() => select(date)}>
          <span>周{name}</span><strong>{Number(date.slice(-2))}</strong>
          <small>{count ? `待${count}` : todos.length ? '完成' : ''}</small>
        </button>
      })}
    </div>
    <form className={edit ? 'weekly-form weekly-form--edit' : 'weekly-form'} onSubmit={submit}>
      <VoiceField key={edit?.id ?? 'new'} active={!busy} onBusyChange={setVoiceBusy}>
        <input aria-label={edit ? '修改待办' : '新增待办'} autoFocus={!!edit} maxLength={500} required readOnly={busy}
          placeholder="写一件要做的事" value={text}
          onChange={event => edit ? setEdit({ ...edit, text: event.target.value }) : setDraft(event.target.value)} />
      </VoiceField>
      <div className="weekly-actions">
        {edit && <label>计划日期<input type="date" min="0001-01-01" max="9999-12-31" required value={edit.date} disabled={busy}
          onChange={event => setEdit({ ...edit, date: event.target.value })} /></label>}
        <button className="primary-button" type="submit" disabled={busy || loading || !!loadError || voiceBusy || !text.trim() || stale}>{edit ? '保存' : '添加'}</button>
        {edit && <>
          <button className="secondary-button" type="button" disabled={busy} onClick={() => { setEdit(null); if (!stale) setError('') }}>取消</button>
          <button className="danger-button" type="button" disabled={busy || voiceBusy || stale} onClick={() => {
            if (window.confirm('确定删除这条待办吗？')) void save(edit, null)
          }}>删除</button>
        </>}
      </div>
    </form>
    {error && <p role="alert">{error}{stale && <button type="button" className="secondary-button" onClick={() => {
      if (edit && !window.confirm('重新加载会放弃本次修改，确定继续吗？')) return
      setEdit(null)
      select(day)
    }}>重新加载</button>}</p>}
    {loading ? <p role="status">正在加载…</p> : loadError ? <p role="alert">{loadError} <button type="button" className="secondary-button" onClick={() => setRetry(value => value + 1)}>重试</button></p>
      : !items.length ? <p role="status">这天还没有待办</p>
      : <ul className="weekly-list">{items.map(row => <li key={row.id}>
        <label>
          <input type="checkbox" checked={row.done} disabled={locked || stale} onChange={() => void save(row, { done: !row.done })} />
          <span>{row.text}</span>
        </label>
        <button type="button" disabled={locked || stale} aria-label={`编辑 ${row.text}`} onClick={() => { setEdit(row); setError('') }}>编辑</button>
      </li>)}</ul>}
  </section>
}
