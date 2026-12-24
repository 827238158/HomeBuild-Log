import { useEffect, useRef, useState, type FormEvent } from 'react'
import { formatMoney } from './currency'
import { queryLedger, type LedgerQueryResponse } from './domainApi'
import { LedgerRows } from './LedgerRows'
import { formatCalendarDate } from './time'

const amountLabels = {
  expense: '付款总额', refund: '退款总额', income: '收入总额',
} as const
const flows = ['expense', 'refund', 'income'] as const
const flowNames = { expense: '付款', refund: '退款', income: '收入' } as const
const sortLabels: Record<LedgerQueryResponse['sort'], string> = {
  date_desc: '最新优先', date_asc: '最早优先', amount_desc: '金额从高到低', amount_asc: '金额从低到高',
}

function scopeText(scope: LedgerQueryResponse['scope']) {
  const { date_from: from, date_to: to } = scope
  const date = from && to ? (from === to ? formatCalendarDate(from) : `${formatCalendarDate(from)}至${formatCalendarDate(to)}`)
    : from ? `${formatCalendarDate(from)}起` : to ? `截至${formatCalendarDate(to)}` : ''
  const min = scope.amount_min_minor
  const max = scope.amount_max_minor
  const amount = min != null && max != null
    ? (min === max ? `金额 ${formatMoney(min)}` : `金额 ${formatMoney(min)} 至 ${formatMoney(max)}`)
    : min != null ? `金额 ≥ ${formatMoney(min)}` : max != null ? `金额 ≤ ${formatMoney(max)}` : ''
  const filters = [
    date, scope.vendor_name && `交易对象 ${scope.vendor_name}`, scope.space_name && `空间 ${scope.space_name}`,
    scope.stage_name && `装修阶段 ${scope.stage_name}`, scope.keyword && `标题含 ${scope.keyword}`, amount,
  ].filter(Boolean)
  return filters.length ? filters.join(' · ') : '全部装修账目'
}

type QueryState = { revision: string } & (
  { status: 'pending' } | { status: 'error'; message: string } | { status: 'success'; result: LedgerQueryResponse }
)

export function LedgerLookup({ open, revision, onOpenRecord }: {
  open: boolean; revision: string; onOpenRecord: (id: string) => void
}) {
  const [question, setQuestion] = useState('')
  const [state, setState] = useState<QueryState | null>(null)
  const request = useRef<AbortController | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const current = state?.revision === revision ? state : null
  const result = current?.status === 'success' ? current.result : null
  const busy = current?.status === 'pending'
  const metric = result?.metric
  const flow = metric === 'expense' || metric === 'refund' || metric === 'income' ? metric : null
  const detailLabel = flow ? `${flowNames[flow]}流水` : '流水明细'

  useEffect(() => () => {
    request.current?.abort()
    request.current = null
  }, [revision])
  useEffect(() => { if (open) input.current?.focus() }, [open])

  async function submit(event: FormEvent) {
    event.preventDefault()
    const text = question.trim()
    if (!text || request.current) return
    const controller = new AbortController()
    request.current = controller
    setState({ revision, status: 'pending' })
    try {
      const result = await queryLedger(text, controller.signal)
      // 输入变化、账本更新和页面离开时，忽略先前的查询结果。
      if (!controller.signal.aborted) setState({ revision, status: 'success', result })
    } catch (error) {
      if (!controller.signal.aborted) setState({ revision, status: 'error', message: error instanceof Error ? error.message : '查账失败，请重试。' })
    } finally {
      if (request.current === controller) request.current = null
    }
  }

  return <section id="ledger-lookup" className="ledger-lookup" aria-label="查账" hidden={!open}>
    <form className="ledger-lookup__form" onSubmit={submit}>
      <label className="field-stack">
        <span>账本问题</span>
        <input ref={input} maxLength={300} required autoComplete="off" aria-describedby="ledger-lookup-examples ledger-lookup-note"
          value={question} onChange={event => {
            request.current?.abort()
            request.current = null
            setQuestion(event.target.value)
            setState(null)
          }} />
      </label>
      <button className="primary-button" type="submit" disabled={busy || !question.trim()}>{busy ? '查询中…' : '查询'}</button>
    </form>
    <p id="ledger-lookup-examples" className="muted">试试「2026年6月账目」「低于20元的账单」「金额最高的5笔」或「退款最多的3笔」。</p>
    <p id="ledger-lookup-note" className="muted">支持日期、交易对象、空间、阶段、标题关键词、金额范围、排序和笔数限制；仅将问题发给 MiMo 解析，金额和明细由本地账本查询。</p>
    <span className="sr-only" role="status">{busy ? '正在查询账本。' : ''}</span>
    {current?.status === 'error' && <p className="error-text" role="alert">{current.message}</p>}
    {result && <div className="ledger-lookup__result">
      <div aria-live="polite">
        <p className="muted">查询范围 · {scopeText(result.scope)}</p>
        <p className="muted">结果顺序 · {sortLabels[result.sort]}{result.limit !== null ? ` · 取前 ${result.limit} 笔` : ''}</p>
        <dl className="ledger-lookup__totals">
          <div className="ledger-lookup__net">
            <dt>净支出</dt>
            <dd>{formatMoney(result.totals.net_expense_minor)}</dd>
          </div>
          {(flow ? [flow] : flows).map(direction => <div key={direction}>
            <dt>{amountLabels[direction]}</dt>
            <dd>{formatMoney(result.totals[`${direction}_minor`])}</dd>
          </div>)}
        </dl>
        {!result.ledger_entries.length && <p className="muted">{flow ? `此范围内没有${detailLabel}。` : '此范围内没有匹配的流水。'}</p>}
      </div>
      {!!result.ledger_entries.length && <div className="business-ledger-list">
        <h3 className="ledger-lookup__details-title">
          {detailLabel} · {result.matched_count > result.ledger_entries.length
            ? `显示前 ${result.ledger_entries.length} 笔，共 ${result.matched_count} 笔`
            : `${result.matched_count} 笔`}
        </h3>
        <LedgerRows records={result.ledger_entries} label={detailLabel} showCounterpartyRole onOpen={onOpenRecord} />
      </div>}
    </div>}
  </section>
}
