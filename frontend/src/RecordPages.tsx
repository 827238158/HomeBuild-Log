import { useEffect, useState } from 'react'
import { listRecords, type DomainRecord } from './domainApi'

const pageSize = 100

export async function recordsById(ids: string[]) {
  const result: DomainRecord[] = []
  // 限制每次请求的 URL 长度，同时避免超过接口的默认页大小。
  for (let start = 0; start < ids.length; start += 40) {
    result.push(...await listRecords(undefined, true, { ids: ids.slice(start, start + 40) }))
  }
  return result
}

export function useRecordPages(initial: DomainRecord[], query: string, recordType = '') {
  const [rows, setRows] = useState(initial)
  const [next, setNext] = useState<number | null>(null)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(false)
  const [retry, setRetry] = useState(0)
  const q = query.trim()
  // 首屏已含全部记录时沿用本地筛选，满页时才请求服务端。
  const remote = initial.length >= pageSize && recordType !== 'pitfall'

  useEffect(() => {
    setOffset(0)
    setRows(initial)
    setNext(null)
  }, [initial, q, recordType])

  useEffect(() => {
    setError(false)
    if (!remote || (!q && !recordType && !offset)) {
      setLoading(false)
      setNext(remote ? initial.length : null)
      return
    }
    let active = true
    setLoading(true)
    const timer = window.setTimeout(async () => {
      try {
        const page = await listRecords(undefined, true, { q, recordType, offset })
        if (!active) return
        setRows(previous => offset ? [...new Map([...previous, ...page].map(row => [row.id, row])).values()] : page)
        setNext(page.length === pageSize ? offset + page.length : null)
      } catch {
        if (active) setError(true)
      } finally {
        if (active) setLoading(false)
      }
    }, offset ? 0 : 180)
    return () => { active = false; window.clearTimeout(timer) }
  }, [initial, q, recordType, remote, offset, retry])

  const controls = loading ? <span role="status">正在读取记录…</span>
    : error ? <button type="button" onClick={() => setRetry(n => n + 1)}>读取记录失败，重试</button>
    : next !== null ? <button type="button" onClick={() => setOffset(next)}>加载更多记录</button>
    : null
  return { rows, controls, loading, error }
}
