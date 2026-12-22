import { useState } from 'react'
import { Select } from './Select'
import { VoiceField } from './VoiceField'
import { TopicSelect } from './TopicSelect'
import { RecordAssociations } from './RecordAssociations'
import { ArchivePicker } from './ArchiveFields'
import type { DomainRecord, EntityType, NamedEntity, SpaceEntry } from './domainApi'
import { recordStatusLabel } from './recordLabels'
import { completedStatusForLedgerKind, recordConfig, statusesForRecord, type RecordType } from './recordConfig'
import { measurementRoleLabels, normalizeMeasurementRole } from './recordFields'
import { MeasurementFields } from './MeasurementFields'

interface TypeFieldConfig {
  detailALabel: string
  detailAPlaceholder: string
  detailBLabel: string
  detailBPlaceholder: string
  detailCLabel?: string
  detailCPlaceholder?: string
  detailBType?: 'number' | 'text'
  detailCType?: 'number' | 'text'
  showVendor?: boolean
}

export const typeFieldConfig: Record<RecordType, TypeFieldConfig> = {
  event: {
    detailALabel: '事件类型',
    detailAPlaceholder: '例如：现场查看、施工完成或验收',
    detailBLabel: '补充内容',
    detailBPlaceholder: '例如：已完成铺贴并现场验收',
  },
  ledger: {
    detailALabel: '款项性质',
    detailAPlaceholder: '例如：预付款、尾款或退款',
    detailBLabel: '金额（元）',
    detailBPlaceholder: '例如：500',
    detailBType: 'number',
    showVendor: true,
  },
  issue: {
    detailALabel: '问题现象',
    detailAPlaceholder: '例如：门口地砖边角有一处破裂',
    detailBLabel: '处理计划',
    detailBPlaceholder: '例如：安装门套后复核遮挡效果',
  },
  measurement: {
    detailALabel: '测量对象',
    detailAPlaceholder: '例如：厨房门洞',
    detailBLabel: '宽度（mm）',
    detailBPlaceholder: '未知可不填',
    detailCLabel: '高度（mm）',
    detailCPlaceholder: '未知可不填',
    detailBType: 'number',
    detailCType: 'number',
  },
  decision: {
    detailALabel: '决策主题',
    detailAPlaceholder: '例如：卫生间花砖铺贴方案',
    detailBLabel: '选项（逗号分隔）',
    detailBPlaceholder: '例如：横贴，竖贴',
    detailCLabel: '最终选择',
    detailCPlaceholder: '例如：竖贴',
  },
  research: {
    detailALabel: '调研问题',
    detailAPlaceholder: '例如：卫生间墙砖选哪种？',
    detailBLabel: '调研对象（逗号分隔）',
    detailBPlaceholder: '例如：柔光砖，亮面砖',
  },
}

export const titlePlaceholder: Record<RecordType, string> = {
  event: '例如：主卧地砖铺贴完成',
  ledger: '例如：支付花砖预付款',
  issue: '例如：主卧门口地砖破裂',
  measurement: '例如：厨房门洞尺寸',
  decision: '例如：确定卫生间花砖方案',
  research: '例如：比较卫生间墙砖方案',
}

function normalizeOptions(value: unknown): string[] {
  if (Array.isArray(value)) return value.map(String).filter(Boolean)
  if (typeof value === 'string' && value.trim()) return value.split(/[,，]/).map((item) => item.trim()).filter(Boolean)
  return []
}

export function payloadForSave(recordType: string, payload: Record<string, unknown>) {
  const next = { ...payload }
  delete next.related_candidate_keys
  if (recordType === 'research') {
    // 旧候选只带入调研过程，不再提交独立结论字段。
    delete next.conclusion
    delete next.conclusion_reason
    delete next.conclusion_entry_id
    if (next.status === 'concluded') next.status = 'comparing'
  }
  if (recordType === 'measurement') {
    next.measurement_role = normalizeMeasurementRole(next.measurement_role)
    // 只省略未填写的数值；非法值必须报错，不能静默丢掉用户填写的尺寸。
    next.values = normalizeMeasurementValues(next.values).filter(item => item.value !== null && item.value !== '' && item.value !== undefined).map((item, index) => {
      if (!Number.isFinite(Number(item.value)) || Number(item.value) <= 0) throw new Error(`第 ${index + 1} 项尺寸数值必须大于 0。`)
      if (item.unit !== 'mm') throw new Error(`第 ${index + 1} 项尺寸单位请选择毫米、厘米或米。`)
      return { ...item, axis: String(item.axis ?? '').trim() || null }
    })
  }
  return next
}

export function OptionsTextInput({
  label, placeholder, value, onCommit,
}: {
  label: string
  placeholder: string
  value: unknown
  onCommit: (options: string[]) => void
}) {
  const normalized = normalizeOptions(value).join('，')
  const [draft, setDraft] = useState(normalized)
  return <label className="field-stack record-form-grid__wide"><span>{label}</span><input value={draft} placeholder={placeholder} onChange={(event) => {
    // 保留用户正在输入的标点原文，同时即时同步解析结果，避免点击确认时丢失最后一次输入。
    setDraft(event.target.value)
    onCommit(normalizeOptions(event.target.value))
  }} /></label>
}

export function normalizeMeasurementValues(values: unknown): Array<Record<string, unknown>> {
  if (!Array.isArray(values)) return []
  // 按原顺序保留任意名称、重复测点和无轴项，禁止以三维槽位重写事实。
  return values.map((entry) => {
    if (typeof entry !== 'object' || entry === null) return {}
    const next = { ...(entry as Record<string, unknown>) }
    const unit = String(next.unit ?? 'mm').toLowerCase()
    const hasValue = next.value !== null && next.value !== '' && next.value !== undefined
    const numeric = hasValue ? Number(next.value) : Number.NaN
    if (hasValue && Number.isFinite(numeric)) {
      if (unit === 'cm') next.value = numeric * 10
      else if (unit === 'm') next.value = numeric * 1000
      else next.value = numeric
    } else if (!hasValue) {
      next.value = null
    }
    next.unit = ['mm', 'cm', 'm'].includes(unit) ? 'mm' : unit
    return next
  })
}

export function defaultPayload(recordType: RecordType, base: Record<string, unknown> = {}): Record<string, unknown> {
  const ledgerKind = String(base.ledger_kind ?? 'payment')
  const allowedStatuses = statusesForRecord(recordType, ledgerKind)
  const requestedStatus = recordType === 'research' && base.status === 'concluded' ? 'comparing' : String(base.status ?? '')
  const common: Record<string, unknown> = {
    record_type: recordType,
    title: base.title ?? '',
    description: base.description ?? null,
    status: allowedStatuses.includes(requestedStatus) ? requestedStatus : allowedStatuses[0],
    occurred_date: base.occurred_date ?? null,
    original_time_text: base.original_time_text ?? null,
    timezone: base.timezone ?? 'Asia/Shanghai',
    source_refs: base.source_refs ?? [],
    space_ids: base.space_ids ?? [],
    material_ids: base.material_ids ?? [],
    participant_ids: base.participant_ids ?? [],
    related_record_ids: base.related_record_ids ?? [],
    topic_ids: base.topic_ids ?? [],
    stage_id: base.stage_id ?? null,
  }
  if (recordType === 'event') {
    return { ...common, event_kind: base.event_kind ?? '', result: base.result ?? null }
  }
  if (recordType === 'ledger') {
    return {
      ...common,
      ledger_kind: base.ledger_kind ?? 'payment',
      direction: base.direction ?? 'expense',
      payment_kind: base.payment_kind ?? '',
      amount_minor: base.amount_minor ?? null,
      vendor_id: base.vendor_id ?? null,
    }
  }
  if (recordType === 'issue') {
    return {
      ...common,
      phenomenon: base.phenomenon ?? '',
      handling_plan: base.handling_plan ?? null,
      due_date: base.due_date ?? null,
      severity: base.severity ?? '',
      completed_at: base.completed_at ?? null,
      actual_result: base.actual_result ?? null,
    }
  }
  if (recordType === 'measurement') {
    const values = normalizeMeasurementValues(base.values)
    return {
      ...common,
      object_name: base.object_name ?? '',
      measurement_role: normalizeMeasurementRole(base.measurement_role),
      approximate: base.approximate ?? false,
      tolerance_text: base.tolerance_text ?? null,
      measured_at: base.measured_at ?? null,
      method: base.method ?? null,
      values: values.length
        ? values
        : [
            { axis: null, value: null, unit: 'mm' },
          ],
    }
  }
  if (recordType === 'decision') {
    return {
      ...common,
      topic: base.topic ?? '',
      options: normalizeOptions(base.options),
      selected_option: base.selected_option ?? null,
    }
  }
  if (recordType === 'research') {
    return { ...common, question: base.question ?? '', options: normalizeOptions(base.options) }
  }
  return common
}

export function toDateInput(value: unknown): string {
  return value ? String(value).slice(0, 10) : ''
}

export function RecordEditFields({
  recordType, payload, spaces, entities, records = [], currentRecordId, onChange, error, active = true, onVoiceBusyChange, requireContext = false, lockLedgerIdentity = false,
}: {
  recordType: RecordType
  active?: boolean
  requireContext?: boolean
  lockLedgerIdentity?: boolean
  onVoiceBusyChange?: (busy: boolean) => void
  payload: Record<string, unknown>
  spaces: SpaceEntry[]
  entities: Record<EntityType, NamedEntity[]>
  records?: DomainRecord[]
  currentRecordId?: string
  error?: string
  onChange: (field: string, value: unknown) => void
}) {
  const ledgerKind = String(payload.ledger_kind ?? 'payment')
  const cfg = typeFieldConfig[recordType]
  const status = String(payload.status ?? recordConfig[recordType].statuses[0])
  const visibleStatuses = lockLedgerIdentity ? ['posted', 'voided'] : statusesForRecord(recordType, ledgerKind)
  const detailA = recordType === 'event' ? String(payload.event_kind ?? '')
    : recordType === 'ledger' ? String(payload.payment_kind ?? '')
    : recordType === 'issue' ? String(payload.phenomenon ?? '')
    : recordType === 'measurement' ? String(payload.object_name ?? '')
    : recordType === 'decision' ? String(payload.topic ?? '')
    : String(payload.question ?? '')
  const detailB = recordType === 'ledger' ? (payload.amount_minor ? String(Number(payload.amount_minor) / 100) : '')
    : recordType === 'decision' || recordType === 'research' ? normalizeOptions(payload.options).join('，')
    : recordType === 'event' ? String(payload.result ?? '')
    : String(payload.handling_plan ?? '')
  const detailC = recordType === 'decision' ? String(payload.selected_option ?? '')
    : ''

  const setDetailA = (value: string) => onChange({
    event: 'event_kind', ledger: 'payment_kind', issue: 'phenomenon', measurement: 'object_name',
    decision: 'topic', research: 'question',
  }[recordType], value)
  const setDetailB = (value: string) => {
    if (recordType === 'ledger') onChange('amount_minor', value.trim() ? Math.round(Number(value) * 100) : null)
    else if (recordType === 'decision' || recordType === 'research') onChange('options', normalizeOptions(value))
    else if (recordType === 'event') onChange('result', value)
    else if (recordType === 'issue') onChange('handling_plan', value)
  }
  const setDetailC = (value: string) => {
    if (recordType === 'decision') onChange('selected_option', value)
  }

  return <div className="record-form-grid">
    <label className="field-stack record-form-grid__wide"><span>标题</span><VoiceField active={active} onBusyChange={onVoiceBusyChange}><input aria-label="标题" maxLength={300} value={String(payload.title ?? '')} placeholder={titlePlaceholder[recordType]} onChange={(event) => onChange('title', event.target.value)} /></VoiceField></label>
    <label className="field-stack"><span>状态</span><Select value={status} onChange={(event) => onChange('status', event.target.value)}>{visibleStatuses.map((item) => <option key={item} value={item}>{recordStatusLabel(recordType, item, ledgerKind)}</option>)}</Select></label>
    {recordType === 'issue' && <label className="field-stack"><span>发生日期</span><input type="date" value={String(payload.occurred_date ?? '')} onChange={(event) => onChange('occurred_date', event.target.value || null)} /></label>}
    {recordType === 'measurement' && <label className="field-stack"><span>尺寸用途</span><Select value={normalizeMeasurementRole(payload.measurement_role)} onChange={(event) => onChange('measurement_role', event.target.value)}>{Object.entries(measurementRoleLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select></label>}
    {recordType === 'ledger' && <label className="field-stack"><span>账目类型</span><Select disabled={lockLedgerIdentity} value={ledgerKind} onChange={(event) => {
      const kind = event.target.value
      onChange('ledger_kind', kind)
      onChange('status', completedStatusForLedgerKind(kind))
      onChange('direction', kind === 'refund' ? 'refund' : kind === 'income' ? 'income' : 'expense')
    }}><option value="payment">付款</option><option value="refund">退款</option><option value="income">收入</option></Select></label>}
    <label className={`field-stack${recordType === 'issue' ? ' record-form-grid__wide' : ''}`}><span>{cfg.detailALabel}</span>{recordType === 'issue' ? <VoiceField active={active} onBusyChange={onVoiceBusyChange}><textarea rows={3} maxLength={10000} value={detailA} placeholder={cfg.detailAPlaceholder} onChange={event => setDetailA(event.target.value)} /></VoiceField> : <input value={detailA} placeholder={cfg.detailAPlaceholder} onChange={(event) => setDetailA(event.target.value)} />}</label>
    {recordType === 'measurement'
      ? <MeasurementFields active={active} onVoiceBusyChange={onVoiceBusyChange} payload={payload} onChange={onChange} />
      : recordType === 'decision' || recordType === 'research'
      ? <OptionsTextInput label={cfg.detailBLabel} placeholder={cfg.detailBPlaceholder} value={payload.options} onCommit={(options) => onChange('options', options)} />
      : recordType === 'issue' || recordType === 'event' ? <label className="field-stack record-form-grid__wide"><span>{cfg.detailBLabel}</span><VoiceField active={active} onBusyChange={onVoiceBusyChange}><textarea rows={3} maxLength={10000} value={detailB} placeholder={cfg.detailBPlaceholder} onChange={event => setDetailB(event.target.value)} /></VoiceField></label>
      : <label className="field-stack"><span>{cfg.detailBLabel}</span><input type={cfg.detailBType || 'text'} min={cfg.detailBType === 'number' ? '0' : undefined} step="any" value={detailB} placeholder={cfg.detailBPlaceholder} onChange={(event) => setDetailB(event.target.value)} /></label>}
    {recordType !== 'measurement' && cfg.detailCLabel && <label className="field-stack"><span>{cfg.detailCLabel}</span><input type={cfg.detailCType || 'text'} min={cfg.detailCType === 'number' ? '0' : undefined} step="any" value={detailC} placeholder={cfg.detailCPlaceholder} onChange={(event) => setDetailC(event.target.value)} /></label>}
    {cfg.showVendor && <ArchivePicker type="vendors" label={recordType === 'ledger' ? '交易对象（商家）' : '商家'} disabled={lockLedgerIdentity || !active} required={recordType === 'ledger'} value={String(payload.vendor_id ?? '')} options={entities.vendors} onChange={ids => onChange('vendor_id', ids[0] ?? null)} />}
    {recordType !== 'issue' && <label className="field-stack"><span>发生日期</span><input type="date" value={String(payload.occurred_date ?? '')} onChange={(event) => onChange('occurred_date', event.target.value || null)} /></label>}
    <label className="field-stack record-form-grid__wide"><span>{recordType === 'ledger' ? '备注（可选）' : '补充说明'}</span><VoiceField active={active} onBusyChange={onVoiceBusyChange}><textarea rows={3} maxLength={10000} value={String(payload.description ?? '')} onChange={(event) => onChange('description', event.target.value || null)} /></VoiceField></label>
    {recordType === 'issue' && <>
      <label className="field-stack"><span>截止日期（可选）</span><input type="date" value={toDateInput(payload.due_date)} onChange={(event) => onChange('due_date', event.target.value || null)} /></label>
      <label className="field-stack"><span>严重程度</span><Select required value={String(payload.severity ?? '')} onChange={(event) => onChange('severity', event.target.value || null)}><option value="">请选择</option><option value="low">低</option><option value="medium">中</option><option value="high">高</option></Select></label>
      {status === 'done' && <><label className="field-stack"><span>实际完成日期</span><input type="date" value={toDateInput(payload.completed_at)} onChange={(event) => onChange('completed_at', event.target.value || null)} /></label><label className="field-stack record-form-grid__wide"><span>实际处理结果</span><VoiceField active={active} onBusyChange={onVoiceBusyChange}><textarea required rows={2} maxLength={10000} value={String(payload.actual_result ?? '')} onChange={(event) => onChange('actual_result', event.target.value || null)} /></VoiceField></label></>}
    </>}
    <div className="record-form-grid__wide"><TopicSelect value={Array.isArray(payload.topic_ids) ? payload.topic_ids.map(String) : []} onChange={ids => onChange('topic_ids', ids)} /></div>
    <RecordAssociations requireContext={requireContext} payload={payload} onChange={onChange} entities={{ ...entities, spaces }} records={records} currentRecordId={currentRecordId} participantLabel={recordType === 'issue' ? '处理人' : '参与者'} disabled={!active} error={error} />
  </div>
}
