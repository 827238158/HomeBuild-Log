import { formatMoney } from './currency'
import type { ProjectionRecord } from './domainApi'

export function ledgerRecordSummary(record: ProjectionRecord) {
  const direction = record.direction === 'expense' ? '支出'
    : record.direction === 'refund' ? '退款'
      : record.direction === 'income' ? '收入' : '流水'
  return `${direction} ${formatMoney(record.amount_minor ?? 0)}`
}

export function LedgerRows({ records, label, onOpen, showCounterpartyRole = false }: {
  records: ProjectionRecord[]; label: string; onOpen: (id: string) => void; showCounterpartyRole?: boolean
}) {
  return <div className="business-ledger-list__rows" tabIndex={0} role="region" aria-label={label}>
    {records.map(record => {
      const refund = record.direction === 'refund' || record.ledger_kind === 'refund'
      const title = refund ? record.title.replace(/\s*(?:（退款）|\(退款\))\s*$/u, '') || record.title : record.title
      const counterparty = record.vendor?.name
      const counterpartyRole = record.direction === 'expense' ? '付款给 ' : '交易对象 '
      return <button type="button" key={record.id} onClick={() => onOpen(record.id)}>
        <span className="business-ledger-list__description">
          <span className="business-ledger-list__heading">
            {refund && <span className="business-ledger-list__refund">退款</span>}
            <strong title={title}>{title}</strong>
          </span>
          <small>{record.occurred_date || '日期待补充'} · {counterparty ? `${showCounterpartyRole ? counterpartyRole : ''}${counterparty}` : '未填写收付款对象'}</small>
        </span>
        <span className="business-ledger-list__amount">{refund ? formatMoney(record.amount_minor ?? 0) : ledgerRecordSummary(record)}</span>
      </button>
    })}
  </div>
}
