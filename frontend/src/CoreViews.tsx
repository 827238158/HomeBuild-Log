import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { ArchivesView } from './ArchivesView'
import { BusinessEntryForm } from './BusinessEntryForm'
import './business-workspace.css'
import { Select } from './Select'
import { FilterDisclosure } from './FilterDisclosure'
import { RecordDetail } from './RecordDetail'
import { RecordConflict, conflictRecord } from './RecordConflict'
import { VoiceField } from './VoiceField'
import { useModalFocus } from './useModalFocus'
import { confirmNavigation, useNavigationGuard } from './navigationGuard'
import './ui-hardening.css'
import { monthDateRange } from './time'

import { AiAnalyticsView, OverviewView, RecordsAnalyticsView, handleTablistKeyDown, useSlidingTabIndicator } from './AnalyticsViews'
import WeeklyTodos from './WeeklyTodos'
import { LazyEChart as EChart } from './LazyEChart'
import { PitfallsView } from './PitfallsView'
import { ResearchView } from './ResearchView'
import { RecentReview } from './RecentReview'
import { QQBotSettings } from './QQBotSettings'
import { TopicsView } from './TopicsView'
import { WorkspaceAtmosphere } from './WorkspaceAtmosphere'
import { chartPalette, chartSummary, donutOption, horizontalBarOption, lineOption } from './chartConfig'
import {
  getIssueBoard,
  getLedgerSummary,
  getSpaceArchive,
  getTimeline,
  listEntities,
  listSpaces,
  searchRecords,
  updateRecord,
  type IssueBoardResponse,
  type LedgerResponse,
  type NamedEntity,
  type ProjectionRecord,
  type SearchResponse,
  type SpaceArchiveResponse,
  type SpaceEntry,
  type TimelineResponse,
  type DistributionItem,
} from './domainApi'
import { formatMoney } from './currency'
import { presentSourceText } from './sourcePresentation'
import { recordStatusLabel, recordTypeLabels } from './recordLabels'
import { recordConfig, statusesForRecordType } from './recordConfig'
import { formatBeijingDateTime, formatCalendarDate } from './time'

type ViewName = 'recent' | 'overview' | 'topics' | 'capture' | 'timeline' | 'ledger' | 'issues' | 'pitfalls' | 'research' | 'spaces' | 'archives' | 'records' | 'ai' | 'qq-bot' | 'search'

const viewLabels: Array<{ key: ViewName; label: string }> = [
  { key: 'recent', label: '近期回顾' },
  { key: 'topics', label: '主题' },
  { key: 'overview', label: '概览' },
  { key: 'capture', label: '随手记与整理' },
  { key: 'timeline', label: '时间线' },
  { key: 'ledger', label: '账本' },
  { key: 'issues', label: '待办与问题' },
  { key: 'pitfalls', label: '踩坑记录' },
  { key: 'research', label: '调研笔记' },
  { key: 'spaces', label: '空间' },
  { key: 'archives', label: '装修档案' },
  { key: 'records', label: '记录分析' },
  { key: 'ai', label: 'AI 运行记录' },
  { key: 'qq-bot', label: 'QQ Bot' },
  { key: 'search', label: '搜索' },
]

const viewGroups: Array<{ label: string; items: ViewName[] }> = [
  { label: '日常记录', items: ['topics', 'ledger', 'issues', 'research', 'pitfalls'] },
  { label: '查看与回顾', items: ['recent', 'overview', 'timeline', 'spaces', 'records', 'search'] },
  { label: '辅助工具', items: ['capture'] },
  { label: '维护', items: ['archives', 'ai', 'qq-bot'] },
]

function NavIcon({ view }: { view: ViewName }) {
  const common = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const }
  return <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false" {...common}>
    {view === 'topics' && <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M3 9h18M8 13h8M8 16h5" /></>}
    {view === 'overview' && <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>}
    {view === 'capture' && <><path d="M12 5v14M5 12h14" /><circle cx="12" cy="12" r="9" /></>}
    {(view === 'timeline' || view === 'recent') && <><path d="M7 3v18M7 7h8M7 12h11M7 17h6" /><circle cx="7" cy="7" r="1.5" /><circle cx="7" cy="12" r="1.5" /><circle cx="7" cy="17" r="1.5" /></>}
    {view === 'ledger' && <><path d="M4 7.5h14.5A1.5 1.5 0 0 1 20 9v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h11" /><path d="M15 12h5v4h-5a2 2 0 0 1 0-4Z" /></>}
    {view === 'issues' && <><path d="m12 3 9 16H3L12 3Z" /><path d="M12 9v4" /><path d="M12 16h.01" /></>}
    {view === 'pitfalls' && <><path d="M9 3h6l1 3h3v15H5V6h3l1-3Z" /><path d="M9 11h6M9 15h4" /><path d="m16.5 14.5 1 1 2-2" /></>}
    {view === 'research' && <><path d="M4 4h16v16H4zM8 8h8M8 12h8M8 16h4" /></>}
    {view === 'spaces' && <><path d="m3 11 9-8 9 8" /><path d="M5 10v10h14V10M9 20v-6h6v6" /></>}
    {view === 'archives' && <><rect x="3" y="4" width="18" height="5" rx="1" /><path d="M5 9v11h14V9M10 13h4" /></>}
    {view === 'records' && <><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" /></>}
    {view === 'ai' && <><path d="m12 3 1.3 4.2L17.5 8.5l-4.2 1.3L12 14l-1.3-4.2-4.2-1.3 4.2-1.3L12 3Z" /><path d="m18 14 .7 2.3L21 17l-2.3.7L18 20l-.7-2.3L15 17l2.3-.7L18 14Z" /></>}
    {view === 'qq-bot' && <><path d="M12 7V4m-7 15v2l3-2h11a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2Z" /><path d="M9 13h.01m6 0h.01" /></>}
    {view === 'search' && <><circle cx="11" cy="11" r="7" /><path d="m16.2 16.2 4 4" /></>}
  </svg>
}


const spaceKindLabels: Record<string, string> = { house: '房屋', room: '房间', component: '构件', surface: '表面' }

function AnalyticsChart({
  title, rows, onClick, unit = '项', kind, description, selectedKey, onHover, onLeave, disableTooltip = false,
  verticalScrollAfter,
  itemColors,
  hasActiveFilter, onClear,
}: {
  title: string
  rows: DistributionItem[]
  onClick?: (key: string) => void
  unit?: string
  kind: 'line' | 'bar' | 'donut'
  description?: string
  selectedKey?: string
  onHover?: (event: { key: string; clientX: number; clientY: number; anchorRect: FloatingAnchorRect }) => void
  onLeave?: () => void
  disableTooltip?: boolean
  verticalScrollAfter?: number
  itemColors?: Record<string, string>
  hasActiveFilter?: boolean
  onClear?: () => void
}) {
  const option = kind === 'line' ? lineOption(rows, unit)
    : kind === 'donut' ? donutOption(rows, unit, !disableTooltip)
    : horizontalBarOption(rows, unit, false, !disableTooltip, itemColors)
  // 类目超过可读阈值后增加真实画布高度，由共享图表容器负责限高滚动。
  const scrollable = verticalScrollAfter !== undefined && rows.length > verticalScrollAfter
  return <EChart title={title} description={description} kind={kind} option={option} summary={chartSummary(title, rows, unit)} onDataClick={onClick} accessibleItems={rows.map(item => ({ key: item.key, label: item.label }))} onDataHover={onHover} onDataLeave={onLeave} selectedKey={selectedKey} hasActiveFilter={hasActiveFilter} onClear={onClear} scrollableContentHeight={scrollable ? Math.max(290, rows.length * 42) : undefined} scrollableMaxHeight={scrollable ? 360 : undefined} />
}

function LoadState({ loading, error, empty, onRetry }: { loading: boolean; error: string; empty?: boolean; onRetry?: () => void }) {
  if (loading) return <p className="view-state" role="status">正在加载…</p>
  if (error) return <p className="view-state view-state--error" role="alert">{error} {onRetry && <button type="button" onClick={onRetry}>重试加载</button>}</p>
  if (empty) return <p className="view-state">暂无符合条件的记录。</p>
  return null
}

/** 时间线阅读卡片保持平面，避免滚动时残留指针倾斜。 */
function RecordButton({ record, onOpen, stable = false }: { record: ProjectionRecord; onOpen: (id: string) => void; stable?: boolean }) {
  return (
    <button className={`projection-card immersive-glass${stable ? '' : ' immersive-tilt'}`} type="button" onClick={() => onOpen(record.id)}>
      <span className="record-type-tag">{recordTypeLabels[record.record_type] || '未知类型'}</span>
      <strong>{record.title}</strong>
      <span>{recordStatusLabel(record.record_type, record.status, record.ledger_kind)}</span>
      {record.spaces.length > 0 && <small>{record.spaces.map((item) => item.name).join(' · ')}</small>}
    </button>
  )
}

function ReferenceFilters({
  spaces, stages, spaceId, stageId, onSpace, onStage,
}: {
  spaces: SpaceEntry[]; stages: NamedEntity[]; spaceId: string; stageId: string
  onSpace: (value: string) => void; onStage: (value: string) => void
}) {
  return <>
    <label className="field-stack"><span>空间</span><Select value={spaceId} onChange={(event) => onSpace(event.target.value)}><option value="">全部空间</option>{spaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</Select></label>
    <label className="field-stack"><span>装修阶段</span><Select value={stageId} onChange={(event) => onStage(event.target.value)}><option value="">全部阶段</option>{stages.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</Select></label>
  </>
}

function TimelineView({ onOpen, refreshRevision }: { onOpen: (id: string) => void; refreshRevision: number }) {
  const timelineBatchSize = 10
  const [data, setData] = useState<TimelineResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [q, setQ] = useState('')
  const [recordType, setRecordType] = useState('')
  const [spaceId, setSpaceId] = useState('')
  const [stageId, setStageId] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [reload, setReload] = useState(0)
  const [spaces, setSpaces] = useState<SpaceEntry[]>([])
  const [stages, setStages] = useState<NamedEntity[]>([])
  const [visibleCount, setVisibleCount] = useState(timelineBatchSize)
  const [showBackToTop, setShowBackToTop] = useState(false)
  // 输入框只编辑草稿；请求和图表标签始终使用已应用条件。
  const [applied, setApplied] = useState({ q: '', record_type: '', space_id: '', stage_id: '', date_from: '', date_to: '' })
  const [selectedMonth, setSelectedMonth] = useState('')

  useEffect(() => {
    let active = true
    setLoading(true)
    Promise.all([
      getTimeline(applied),
      listSpaces(), listEntities('stages'),
    ]).then(([result, spaceRows, stageRows]) => {
      if (!active) return
      setData(result); setSpaces(spaceRows); setStages(stageRows); setError('')
    }).catch((reason: unknown) => active && setError(reason instanceof Error ? reason.message : '时间线加载失败'))
      .finally(() => active && setLoading(false))
    return () => { active = false }
  }, [reload, applied, refreshRevision])

  const applyRecordTypeImmediately = (nextRecordType: string) => {
    // 图表筛选和取消操作需要立即重新请求，不再等待“搜索”按钮。
    setRecordType(nextRecordType)
    setVisibleCount(timelineBatchSize)
    setApplied((current) => ({ ...current, record_type: nextRecordType }))
  }

  const applyMonth = (month: string) => {
    if (month && !/^\d{4}-(0[1-9]|1[0-2])$/.test(month)) return
    const range = month ? monthDateRange(month) : { date_from: '', date_to: '' }
    setDateFrom(range.date_from); setDateTo(range.date_to); setSelectedMonth(month)
    setVisibleCount(timelineBatchSize)
    setApplied((current) => ({ ...current, ...range }))
  }

  const applyForm = () => {
    setSelectedMonth('')
    setVisibleCount(timelineBatchSize)
    setApplied({ q, record_type: recordType, space_id: spaceId, stage_id: stageId, date_from: dateFrom, date_to: dateTo })
    setReload((value) => value + 1)
  }
  const clearFilters = () => {
    setQ(''); setRecordType(''); setSpaceId(''); setStageId(''); setDateFrom(''); setDateTo(''); setSelectedMonth('')
    setApplied({ q: '', record_type: '', space_id: '', stage_id: '', date_from: '', date_to: '' }); setVisibleCount(timelineBatchSize)
  }

  const totalTimelineItems = useMemo(
    () => data?.groups.reduce((total, group) => total + group.items.length, 0) ?? 0,
    [data],
  )
  const visibleGroups = useMemo(() => {
    let remaining = visibleCount
    return (data?.groups ?? []).map((group) => {
      const items = group.items.slice(0, Math.max(0, remaining))
      remaining -= items.length
      return { ...group, items }
    }).filter((group) => group.items.length > 0)
  }, [data, visibleCount])
  const motionGroups = useMemo(() => {
    let motionIndex = 0
    return visibleGroups.map((group) => ({
      ...group,
      items: group.items.map((item) => ({ item, motionIndex: motionIndex++ })),
    }))
  }, [visibleGroups])
  useEffect(() => {
    const update = () => setShowBackToTop(window.scrollY > 320)
    update()
    window.addEventListener('scroll', update, { passive: true })
    window.addEventListener('resize', update)
    return () => {
      window.removeEventListener('scroll', update)
      window.removeEventListener('resize', update)
    }
  }, [])

  const activeFilterCount = Object.values(applied).filter(Boolean).length
  return <section className="view-panel">
    <FilterDisclosure title="装修时间线" activeCount={activeFilterCount} canClear={Boolean(q || recordType || spaceId || stageId || dateFrom || dateTo)} onClear={clearFilters}>
    <div className="filter-grid"><label className="field-stack"><span>关键词</span><input value={q} onChange={(event) => setQ(event.target.value)} /></label><label className="field-stack"><span>记录类型</span><Select value={recordType} onChange={(event) => setRecordType(event.target.value)}><option value="">全部类型</option>{Object.entries(recordTypeLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select></label><ReferenceFilters spaces={spaces} stages={stages} spaceId={spaceId} stageId={stageId} onSpace={setSpaceId} onStage={setStageId} /><label className="field-stack"><span>开始日期</span><input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} /></label><label className="field-stack"><span>结束日期</span><input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} /></label><button className="filter-button" type="button" onClick={applyForm}>搜索</button></div>
    </FilterDisclosure>
    <LoadState loading={loading} error={error} empty={data?.total === 0} onRetry={() => setReload(value => value + 1)} />
    {data && (data.total > 0 || applied.record_type || applied.date_from || applied.date_to) && <div className="chart-grid"><AnalyticsChart title="记录时间趋势" description="" kind="line" rows={data.analytics.time_trend} onClick={applyMonth} selectedKey={selectedMonth} hasActiveFilter={Boolean(applied.date_from || applied.date_to)} onClear={() => applyMonth('')} /><AnalyticsChart title="记录类型分布" description="" kind="donut" rows={data.analytics.type_distribution} onClick={applyRecordTypeImmediately} selectedKey={applied.record_type} /></div>}
    <div className="timeline-list">{motionGroups.map((group) => <section className="timeline-group" key={group.date_key}><h3>{group.label}</h3><div className="timeline-day-items">{group.items.map(({ item, motionIndex }) => <article className="timeline-item timeline-motion-item" data-motion-index={motionIndex} style={{ '--motion-index': motionIndex } as CSSProperties} key={item.record.id}><RecordButton record={item.record} onOpen={onOpen} stable />{item.related_records.length > 0 && <div className="related-strip"><span>关联事实</span>{item.related_records.map((record) => <RecordButton key={record.id} record={record} onOpen={onOpen} stable />)}</div>}</article>)}</div></section>)}</div>
    {visibleCount < totalTimelineItems && <button type="button" className="timeline-load-more" onClick={() => setVisibleCount((count) => Math.min(count + timelineBatchSize, totalTimelineItems))}>查看更多</button>}
    {showBackToTop && <button type="button" className="timeline-back-to-top" aria-label="回到顶部" onClick={() => window.scrollTo({ top: 0, left: 0, behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })}><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6" /></svg></button>}
  </section>
}

type LedgerDetailGroup = {
  id: string
  title: string
  amountMinor: number
  percentage?: number | null
  records: ProjectionRecord[]
  previewLimit: number
}

type LedgerPreviewState = {
  group: LedgerDetailGroup
  anchorRect: FloatingAnchorRect
}

type FloatingAnchorRect = {
  left: number
  top: number
  right: number
  bottom: number
  width: number
  height: number
}

function calculatePreviewPosition(
  anchor: FloatingAnchorRect,
  floatingWidth: number,
  floatingHeight: number,
  viewportWidth: number,
  viewportHeight: number,
) {
  const offset = 8
  const boundary = 8
  const candidates = [
    { placement: 'bottom-start', left: anchor.left, top: anchor.bottom + offset },
    { placement: 'right-start', left: anchor.right + offset, top: anchor.top },
    { placement: 'top-start', left: anchor.left, top: anchor.top - floatingHeight - offset },
    { placement: 'left-start', left: anchor.left - floatingWidth - offset, top: anchor.top },
  ]
  const fitting = candidates.find(({ left, top }) => (
    left >= boundary && top >= boundary
    && left + floatingWidth <= viewportWidth - boundary
    && top + floatingHeight <= viewportHeight - boundary
  )) ?? candidates[0]
  return {
    placement: fitting.placement,
    left: Math.max(boundary, Math.min(fitting.left, viewportWidth - floatingWidth - boundary)),
    top: Math.max(boundary, Math.min(fitting.top, viewportHeight - floatingHeight - boundary)),
  }
}

function useCompactLedgerInteraction() {
  const [compact, setCompact] = useState(false)
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const query = window.matchMedia('(hover: none), (pointer: coarse), (max-width: 720px)')
    const update = () => setCompact(query.matches)
    update()
    query.addEventListener?.('change', update)
    return () => query.removeEventListener?.('change', update)
  }, [])
  return compact
}

function ledgerRecordSummary(record: ProjectionRecord) {
  const direction = record.direction === 'expense' ? '支出'
    : record.direction === 'refund' ? '退款'
      : record.direction === 'income' ? '收入' : '流水'
  return `${direction} ${formatMoney(record.amount_minor ?? 0)}`
}

function isEffectiveLedger(record: ProjectionRecord) {
  return (record.ledger_kind === 'payment' && record.direction === 'expense' && record.status === 'paid')
    || (record.ledger_kind === 'refund' && record.direction === 'refund' && record.status === 'posted')
    || (record.ledger_kind === 'income' && record.direction === 'income' && record.status === 'posted')
}

function LedgerDetailPreview({
  state, onEnter, onLeave, onViewAll,
}: {
  state: LedgerPreviewState
  onEnter: () => void
  onLeave: () => void
  onViewAll: () => void
}) {
  const { group } = state
  const previewRef = useRef<HTMLElement>(null)
  const isVendorPreview = group.id.startsWith('vendor:')
  const [position, setPosition] = useState(() => ({ left: state.anchorRect.left, top: state.anchorRect.bottom + 8, placement: 'bottom-start' }))
  useEffect(() => {
    const node = previewRef.current
    if (!isVendorPreview || !node) return
    // 预览上的滚轮既不移动浮层，也不把滚动传给页面。
    const preventScroll = (event: WheelEvent) => event.preventDefault()
    node.addEventListener('wheel', preventScroll, { passive: false })
    return () => node.removeEventListener('wheel', preventScroll)
  }, [isVendorPreview])
  useLayoutEffect(() => {
    const node = previewRef.current
    if (!node) return
    const rect = node.getBoundingClientRect()
    const width = rect.width || Math.min(340, window.innerWidth - 16)
    const height = rect.height || Math.min(360, window.innerHeight - 16)
    setPosition(calculatePreviewPosition(state.anchorRect, width, height, window.innerWidth, window.innerHeight))
  }, [state.anchorRect, group.id])
  const style = { '--preview-left': `${position.left}px`, '--preview-top': `${position.top}px` } as CSSProperties
  // Portal 到 body，确保 fixed 定位与 getBoundingClientRect 都使用视口坐标系。
  return createPortal(<aside ref={previewRef} className="ledger-detail-preview" data-placement={position.placement} style={style} onMouseEnter={onEnter} onMouseLeave={onLeave} aria-label={`${group.title}明细预览`}>
    <header><div><strong>{group.title}</strong><span>{formatMoney(group.amountMinor)}</span></div>{group.percentage !== undefined && <small>占比：{group.percentage === null ? '无法计算' : `${group.percentage.toFixed(1)}%`}</small>}</header>
    <p>共 {group.records.length} 条记录</p>
    <ul>{group.records.slice(0, group.previewLimit).map((record) => <li key={record.id}><strong>{record.title}</strong><span>{ledgerRecordSummary(record)}</span></li>)}</ul>
    {group.records.length === 0 && <p className="muted">暂无对应记录</p>}
    <button type="button" onClick={onViewAll}>查看全部明细</button>
  </aside>, document.body)
}

function LedgerDetailPanel({
  group, obscured, onClose, onOpenRecord,
}: {
  group: LedgerDetailGroup
  obscured: boolean
  onClose: () => void
  onOpenRecord: (id: string) => void
}) {
  const panel = useRef<HTMLElement>(null)
  useModalFocus(panel, true, onClose)
  // 挂载到 body，避免看板祖先的 transform/overflow 改变 fixed 定位参照。
  return createPortal(<>
    {!obscured && <button type="button" data-modal-backdrop tabIndex={-1} className="ledger-detail-backdrop" aria-label="点击遮罩关闭明细" onClick={onClose} />}
    <aside ref={panel} tabIndex={-1} className={`detail-panel ledger-detail-panel immersive-glass immersive-glass--strong${obscured ? ' is-obscured' : ''}`} role="dialog" aria-modal={!obscured} aria-hidden={obscured} aria-labelledby="ledger-detail-title">
      <header className="detail-panel__header ledger-detail-panel__header"><div><h2 id="ledger-detail-title">{group.title}</h2></div><button type="button" onClick={onClose} aria-label="关闭明细">关闭</button></header>
      <div className="ledger-detail-panel__summary"><strong>{formatMoney(group.amountMinor)}</strong><span>{group.records.length} 条记录</span>{group.percentage !== undefined && <span>占比 {group.percentage === null ? '无法计算' : `${group.percentage.toFixed(1)}%`}</span>}</div>
      <div className="ledger-detail-panel__records">
        {group.records.length === 0 && <p className="muted">暂无对应记录。</p>}
        {group.records.map((record) => <button type="button" className="ledger-detail-record" key={record.id} onClick={() => onOpenRecord(record.id)}><strong>{record.title}</strong><span>{ledgerRecordSummary(record)}</span><small>{record.occurred_date || recordStatusLabel(record.record_type, record.status, record.ledger_kind)}</small></button>)}
      </div>
    </aside>
  </>, document.body)
}

function LedgerView({ onOpen, detailOpen, refreshRevision, initialTopicId }: { onOpen: (id: string) => void; detailOpen: boolean; refreshRevision: number; initialTopicId?: string }) {
  const [data, setData] = useState<LedgerResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const [preview, setPreview] = useState<LedgerPreviewState | null>(null)
  const [selectedGroupId, setSelectedGroupId] = useState<string | null>(null)
  const closeTimer = useRef<number | null>(null)
  const compactInteraction = useCompactLedgerInteraction()
  useEffect(() => {
    let active = true
    setLoading(true)
    getLedgerSummary()
      .then((result) => { if (active) { setData(result); setError('') } })
      .catch((reason: unknown) => active && setError(reason instanceof Error ? reason.message : '账本加载失败'))
      .finally(() => active && setLoading(false))
    return () => { active = false }
  }, [refreshRevision, reload])

  const groups = useMemo(() => {
    if (!data) return new Map<string, LedgerDetailGroup>()
    const posted = data.ledger_entries.filter(isEffectiveLedger)
    const payments = posted.filter((record) => record.direction === 'expense')
    const refunds = posted.filter((record) => record.direction === 'refund')
    const incomes = posted.filter((record) => record.direction === 'income')
    const result = new Map<string, LedgerDetailGroup>()
    const add = (group: LedgerDetailGroup) => result.set(group.id, group)
    add({ id: 'card:expense', title: '付款总额', amountMinor: data.totals.expense_minor, records: payments, previewLimit: 5 })
    add({ id: 'card:refund', title: '退款总额', amountMinor: data.totals.refund_minor, records: refunds, previewLimit: 5 })
    add({ id: 'card:income', title: '收入总额', amountMinor: data.totals.income_minor, records: incomes, previewLimit: 5 })
    add({ id: 'card:net-expense', title: '净支出', amountMinor: data.totals.net_expense_minor, records: posted, previewLimit: 5 })
    const compositionTotal = data.analytics.payment_composition.reduce((sum, item) => sum + item.value, 0)
    data.analytics.payment_composition.forEach((item) => add({
      id: `composition:${item.key}`, title: item.label, amountMinor: item.value,
      percentage: compositionTotal === 0 ? null : item.value / compositionTotal * 100,
      records: item.key === 'refund' ? refunds : item.key === 'income' ? incomes : payments, previewLimit: 3,
    }))
    data.analytics.vendor_distribution.forEach((item) => add({
      id: `vendor:${item.key}`, title: item.label, amountMinor: item.value,
      percentage: data.totals.expense_minor === 0 ? null : item.value / data.totals.expense_minor * 100,
      records: posted.filter((record) => record.vendor?.name === item.key), previewLimit: 3,
    }))
    return result
  }, [data])
  // 明细只保留分组标识，编辑或删除后的内容始终来自最新账本数据。
  const selectedGroup = selectedGroupId ? groups.get(selectedGroupId) : undefined
  const previewGroupId = preview?.group.id
  const previewVendorKey = previewGroupId?.startsWith('vendor:') ? previewGroupId.slice('vendor:'.length) : undefined
  useEffect(() => {
    if (selectedGroupId && !loading && !groups.has(selectedGroupId)) setSelectedGroupId(null)
  }, [selectedGroupId, loading, groups])
  const monthlyNetExpense = useMemo(() => (data?.analytics.money_trend ?? []).map((item) => ({
    key: item.key,
    label: item.label,
    // 后端金额单位为分，折线图统一展示人民币元。
    value: (item.expense_minor - item.refund_minor - item.income_minor) / 100,
  })), [data])

  const cancelClose = () => {
    if (closeTimer.current !== null) window.clearTimeout(closeTimer.current)
    closeTimer.current = null
  }
  const scheduleClose = () => {
    cancelClose()
    closeTimer.current = window.setTimeout(() => setPreview(null), 160)
  }
  const openGroup = (group: LedgerDetailGroup) => {
    cancelClose(); setPreview(null); setSelectedGroupId(group.id)
  }
  const showPreview = (group: LedgerDetailGroup, anchorRect: FloatingAnchorRect) => {
    if (compactInteraction) return
    cancelClose()
    setPreview({ group, anchorRect })
  }
  const cardHandlers = (group: LedgerDetailGroup) => ({
    onMouseEnter: (event: React.MouseEvent<HTMLButtonElement>) => {
      const rect = event.currentTarget.getBoundingClientRect()
      showPreview(group, rect)
    },
    onMouseLeave: scheduleClose,
    onFocus: (event: React.FocusEvent<HTMLButtonElement>) => {
      const rect = event.currentTarget.getBoundingClientRect()
      showPreview(group, rect)
    },
    onBlur: scheduleClose,
    onClick: () => openGroup(group),
  })
  const chartHover = (prefix: 'composition' | 'vendor') => (event: { key: string; clientX: number; clientY: number; anchorRect: FloatingAnchorRect }) => {
    const group = groups.get(`${prefix}:${event.key}`)
    if (group) showPreview(group, event.anchorRect)
  }
  const chartClick = (prefix: 'composition' | 'vendor') => (key: string) => {
    const group = groups.get(`${prefix}:${key}`)
    if (group) openGroup(group)
  }

  return <section className="view-panel ledger-view"><BusinessEntryForm title="装修账本" kind="ledger" initialTopicId={initialTopicId} onSaved={() => setReload(value => value + 1)} />
    <LoadState loading={loading} error={error} empty={data ? data.ledger_entries.length === 0 : false} onRetry={() => setReload(value => value + 1)} />
    {data && <><div className="summary-grid summary-grid--money">{[
      ['card:expense', 'summary-card--info'],
      ['card:refund', 'summary-card--success'],
      ['card:income', 'summary-card--success'],
      ['card:net-expense', ''],
    ].map(([id, variant]) => { const group = groups.get(id)!; return <button className={`summary-card summary-card--interactive immersive-glass immersive-tilt ${variant}`} type="button" key={id} {...cardHandlers(group)}><span>{group.title}</span><strong>{formatMoney(group.amountMinor)}</strong></button> })}</div><details className="ledger-calculation-help"><summary>净支出怎么算？</summary><p>净支出 = 付款 − 退款 − 收入。</p></details></>}
    {data && data.ledger_entries.length > 0 && <div className="chart-grid ledger-dashboard">
      <section className="chart-card business-ledger-list" aria-labelledby="ledger-list-title">
        <header className="chart-card__header"><h3 id="ledger-list-title">账目明细</h3></header>
        <div className="business-ledger-list__rows" tabIndex={0} role="region" aria-label="账目明细列表">
          {data.ledger_entries.map(record => {
            const refund = record.direction === 'refund' || record.ledger_kind === 'refund'
            const title = refund ? record.title.replace(/\s*(?:（退款）|\(退款\))\s*$/u, '') || record.title : record.title
            return <button type="button" key={record.id} onClick={() => onOpen(record.id)}>
              <span className="business-ledger-list__description">
                <span className="business-ledger-list__heading">
                  {refund && <span className="business-ledger-list__refund">退款</span>}
                  <strong title={title}>{title}</strong>
                </span>
                <small>{record.occurred_date || '日期待补充'} · {record.vendor?.name || '未填写收付款对象'}</small>
              </span>
              <span className="business-ledger-list__amount">{refund ? formatMoney(record.amount_minor ?? 0) : ledgerRecordSummary(record)}</span>
            </button>
          })}
        </div>
      </section>
      <AnalyticsChart title="资金构成" description="" kind="donut" unit="元" rows={data.analytics.payment_composition.map((item) => ({ ...item, value: item.value / 100 }))} onHover={chartHover('composition')} onLeave={scheduleClose} onClick={chartClick('composition')} disableTooltip />
      <AnalyticsChart title="主要支出金额" kind="bar" unit="元" rows={data.analytics.vendor_distribution.map((item) => ({ ...item, value: item.value / 100 }))} itemColors={previewVendorKey === undefined ? undefined : { [previewVendorKey]: chartPalette.accent }} onHover={chartHover('vendor')} onLeave={scheduleClose} onClick={chartClick('vendor')} disableTooltip verticalScrollAfter={8} />
      <AnalyticsChart title="每月净支出趋势" description="" kind="line" unit="元" rows={monthlyNetExpense} />
    </div>}
    {preview && <LedgerDetailPreview state={preview} onEnter={cancelClose} onLeave={scheduleClose} onViewAll={() => openGroup(preview.group)} />}
    {selectedGroup && <LedgerDetailPanel group={selectedGroup} obscured={detailOpen} onClose={() => setSelectedGroupId(null)} onOpenRecord={onOpen} />}
  </section>
}

type IssueViewProps = { onOpen: (id: string) => void; refreshRevision: number; initialTopicId?: string }

function IssuesView(props: IssueViewProps) {
  const [mode, setMode] = useState(props.initialTopicId ? 'formal' : 'weekly')
  const tabs = useSlidingTabIndicator(mode)
  return <>
    <div ref={tabs.ref} className="type-tabs" role="tablist" aria-label="待办视图"
      data-indicator-ready={tabs.ready} style={tabs.style} onKeyDown={handleTablistKeyDown}>
      {([['weekly', '周待办'], ['formal', '正式待办与问题']] as const).map(([key, label]) =>
        <button key={key} type="button" role="tab" aria-selected={mode === key}
          className={mode === key ? 'is-active' : ''} tabIndex={mode === key ? 0 : -1}
          onClick={() => {
            if (mode === key) return
            if (confirmNavigation()) setMode(key)
            else tabs.ref.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]')?.focus()
          }}>{label}</button>)}
    </div>
    {mode === 'weekly' ? <section className="view-panel" aria-label="周待办"><WeeklyTodos /></section> : <FormalIssues {...props} />}
  </>
}

function FormalIssues({ onOpen, refreshRevision, initialTopicId }: IssueViewProps) {
  const [data, setData] = useState<IssueBoardResponse | null>(null)
  const [reload, setReload] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [applied, setApplied] = useState({ status: '', severity: '' })
  const [completion, setCompletion] = useState<ProjectionRecord | null>(null)
  const [completionResult, setCompletionResult] = useState('')
  const [completionError, setCompletionError] = useState('')
  const [pendingId, setPendingId] = useState('')
  const [completionVoiceBusy, setCompletionVoiceBusy] = useState(false)
  const [resolvedStatus, setResolvedStatus] = useState<{record:ProjectionRecord; status:string} | null>(null)
  const [statusConflict, setStatusConflict] = useState<{ latest: ProjectionRecord; draft: Record<string, unknown> } | null>(null)
  useNavigationGuard(Boolean(completion && completionResult.trim()) || Boolean(pendingId))
  const statusLabels: Record<string, string> = { pending: '待处理', in_progress: '处理中', done: '已完成' }
  const severityLabels: Record<string, string> = { low: '低', medium: '中', high: '高' }
  const applyChart = (field: 'status' | 'severity', value: string) => setApplied((current) => ({ ...current, [field]: value }))
  useEffect(() => {
    let active = true
    setLoading(true)
    getIssueBoard(applied)
      .then(result => { if (active) { setData(result); setError('') } })
      .catch((reason: unknown) => active && setError(reason instanceof Error ? reason.message : '问题看板加载失败'))
      .finally(() => active && setLoading(false))
    return () => { active = false }
  }, [reload, applied, refreshRevision])
  const changeStatus = async (record: ProjectionRecord, status: string) => {
    if (pendingId) return
    if (status === 'done') { setCompletion(record); setCompletionResult(String(record.actual_result ?? '')); setCompletionError(''); return }
    setPendingId(record.id)
    try {
      const payload: Record<string, unknown> = { record_type: 'issue', status, expected_version: record.version }
      await updateRecord(record.id, payload)
      setReload((value) => value + 1)
    } catch (reason: unknown) {
      const latest = conflictRecord(reason)
      if (latest) setStatusConflict({ latest, draft: { record_type: 'issue', status } })
      setError(reason instanceof Error ? reason.message : '状态更新失败')
    } finally { setPendingId('') }
  }
  const finishIssue = async () => {
    if (!completion || pendingId || completionVoiceBusy || statusConflict) return
    if (!completionResult.trim()) { setCompletionError('请填写实际处理结果，再登记为已完成。'); return }
    setPendingId(completion.id); setCompletionError('')
    try {
      await updateRecord(completion.id, { record_type: 'issue', status: 'done', actual_result: completionResult.trim(), expected_version: completion.version })
      setCompletion(null); setCompletionResult(''); setReload(value => value + 1)
    } catch (failure) {
      const latest = conflictRecord(failure)
      if (latest) setStatusConflict({ latest, draft: { record_type: 'issue', status: 'done', actual_result: completionResult.trim() } })
      setCompletionError(failure instanceof Error ? failure.message : '保存失败，请重试。')
    }
    finally { setPendingId('') }
  }
  return <section className="view-panel">    <BusinessEntryForm title="待办与问题" kind="issue" initialTopicId={initialTopicId} onSaved={() => { setApplied({ status: '', severity: '' }); setReload(value => value + 1) }} />
    <div className="filter-grid issue-keyboard-filters"><label className="field-stack"><span>问题状态</span><Select value={applied.status} onChange={event => applyChart('status', event.target.value)}><option value="">全部状态</option>{Object.entries(statusLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select></label><label className="field-stack"><span>严重程度</span><Select value={applied.severity} onChange={event => applyChart('severity', event.target.value)}><option value="">全部程度</option>{Object.entries(severityLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select></label></div>
    <LoadState loading={loading} error={error} empty={data?.total === 0} onRetry={() => setReload(value => value + 1)} />
    {statusConflict && <RecordConflict key={statusConflict.latest.version} latest={statusConflict.latest} draft={statusConflict.draft} onCancel={() => setStatusConflict(null)} onResolve={(draft, version) => {
      const current = {...statusConflict.latest, version}
      if (draft.status === 'done') { setCompletion(current); setCompletionResult(String(draft.actual_result ?? '')); setCompletionError('') }
      else { setCompletion(null); setResolvedStatus({record:current, status:String(draft.status)}); setError('') }
      setStatusConflict(null)
    }} />}
    {resolvedStatus && <button className="primary-button" type="button" disabled={!!pendingId} onClick={() => { void changeStatus(resolvedStatus.record, resolvedStatus.status); setResolvedStatus(null) }}>保存已选择的状态</button>}
    <div className="issue-board">{data?.columns.filter((column) => !applied.status || column.status === applied.status).map((column) => <section className="issue-column" key={column.status}><h3>{column.label}<span>{column.items.length}</span></h3><div className="issue-column__body">{column.items.length === 0 && <p className="muted">暂无</p>}{column.items.map((record) => <article className="issue-card" key={record.id} data-severity={record.severity}><button type="button" className="title-button" onClick={() => onOpen(record.id)}><strong>{record.title}</strong></button><p>{record.phenomenon}</p>{record.due_date && <small>截止日期：{formatCalendarDate(record.due_date)}</small>}{record.spaces.length > 0 && <small>{record.spaces.map((item) => item.name).join(' · ')}</small>}<label className="field-stack"><span>处理状态</span><Select disabled={Boolean(pendingId)} value={record.status} onChange={(event) => void changeStatus(record, event.target.value)}>{data.columns.map((item) => <option key={item.status} value={item.status}>{item.label}</option>)}</Select></label>{completion?.id === record.id && <form className="issue-completion-form" onSubmit={event => { event.preventDefault(); void finishIssue() }}><label className="field-stack"><span>实际处理结果</span><VoiceField onBusyChange={setCompletionVoiceBusy}><textarea autoFocus rows={3} value={completionResult} onChange={event => setCompletionResult(event.target.value)} /></VoiceField></label>{completionError && <p role="alert">{completionError}</p>}<div className="record-actions"><button className="primary-button" type="submit" disabled={Boolean(pendingId) || completionVoiceBusy || !!statusConflict}>{pendingId ? '保存中…' : '登记完成'}</button><button type="button" disabled={Boolean(pendingId)} onClick={() => { if (!completionResult.trim() || window.confirm('取消会放弃本次未保存的处理结果，确定取消吗？')) { setCompletion(null); setCompletionResult('') } }}>取消</button></div></form>}</article>)}</div></section>)}</div>
    {data && (data.total > 0 || applied.status || applied.severity) && <div className="chart-grid"><AnalyticsChart title="问题状态分布" description="" kind="donut" rows={data.analytics.status_distribution} onClick={(key) => applyChart('status', key)} selectedKey={applied.status} /><AnalyticsChart title="问题严重程度" description="" kind="bar" rows={data.analytics.severity_distribution} onClick={(key) => applyChart('severity', key)} selectedKey={applied.severity} itemColors={{ high: chartPalette.risk }} /></div>}
  </section>
}

function SpacesView({ onOpen, refreshRevision, onManage }: { onOpen: (id: string) => void; refreshRevision: number; onManage: () => void }) {
  const [spaces, setSpaces] = useState<SpaceEntry[]>([])
  const [spaceId, setSpaceId] = useState('')
  const [data, setData] = useState<SpaceArchiveResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [reload, setReload] = useState(0)
  useEffect(() => {
    let active = true
    listSpaces().then((rows) => {
      if (!active) return
      setSpaces(rows)
      if (!spaceId && rows[0]) setSpaceId(rows[0].id)
      if (!rows[0]) setLoading(false)
    }).catch((reason: unknown) => { if (active) { setError(reason instanceof Error ? reason.message : '空间加载失败'); setLoading(false) } })
    return () => { active = false }
  }, [reload])
  useEffect(() => {
    if (!spaceId) { setData(null); setLoading(false); return }
    let active = true
    setLoading(true)
    getSpaceArchive(spaceId).then((result) => { if (active) { setData(result); setError('') } })
      .catch((reason: unknown) => active && setError(reason instanceof Error ? reason.message : '空间档案加载失败'))
      .finally(() => active && setLoading(false))
    return () => { active = false }
  }, [spaceId, refreshRevision, reload])
  return <section className="view-panel"><header><h2>空间档案</h2>{spaces.length > 0 && <button type="button" className="secondary-button" onClick={onManage}>管理空间</button>}</header>
    <label className="field-stack space-picker"><span>选择空间</span><Select value={spaceId} onChange={(event) => setSpaceId(event.target.value)}><option value="">请选择空间</option>{spaces.map((item) => <option key={item.id} value={item.id}>{item.name} · {spaceKindLabels[item.kind] || '其他空间'}</option>)}</Select></label>
    <LoadState loading={loading} error={error} onRetry={() => setReload(value => value + 1)} />
    {!loading && !error && spaces.length === 0 && <div className="empty-guidance"><strong>还没有空间档案</strong><button type="button" onClick={onManage}>建立第一个空间</button></div>}
    {data && <><label className="field-stack space-picker"><span>记录类型</span><Select value={typeFilter} onChange={event => setTypeFilter(event.target.value)}><option value="">全部类型</option>{Object.keys(data.records_by_type).map(type => <option key={type} value={type}>{recordTypeLabels[type] || type}</option>)}</Select></label><p className="breadcrumbs">{data.breadcrumbs.map((item) => item.name).join(' / ')}</p><div className="space-overview"><div><h3>{data.space.name}</h3></div><dl><div><dt>记录</dt><dd>{data.summary.record_count}</dd></div><div><dt>未关闭问题</dt><dd>{data.summary.unclosed_issue_count}</dd></div><div><dt>尺寸</dt><dd>{data.summary.measurement_count}</dd></div><div><dt>材料</dt><dd>{data.summary.material_count}</dd></div><div><dt>净支出</dt><dd>{formatMoney(data.analytics.net_expense_minor)}</dd></div></dl></div>{(data.analytics.type_distribution.length > 0 || typeFilter) && <div className="chart-grid"><AnalyticsChart title="空间记录类型" description="" kind="donut" rows={data.analytics.type_distribution} onClick={setTypeFilter} selectedKey={typeFilter} /><AnalyticsChart title="空间问题状态" description="" kind="bar" rows={data.analytics.issue_status_distribution} /></div>}{Object.entries(data.records_by_type).filter(([type]) => !typeFilter || type === typeFilter).map(([type, records]) => <section className="projection-section" key={type}><h3>{recordTypeLabels[type] || '未知类型'}</h3><div className="card-grid">{records.map((record) => <RecordButton key={record.id} record={record} onOpen={onOpen} />)}</div></section>)}</>}
  </section>
}

function SearchView({ onOpen, refreshRevision, onOpenSource, onOpenTopic, onOpenPitfall, onOpenMatch }: {
  onOpen: (id: string) => void; refreshRevision: number; onOpenSource: (id: string) => void
  onOpenTopic: (id: string) => void; onOpenPitfall: (id: string, matchId?: string) => void
  onOpenMatch: (record: ProjectionRecord, match: {kind:string; id:string}) => void
}) {
  const [q, setQ] = useState('')
  const [recordType, setRecordType] = useState('')
  const [status, setStatus] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [data, setData] = useState<SearchResponse | null>(null)
  const submittedParams = useRef<Record<string, string> | null>(null)
  const searchRevision = useRef(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const requestSearch = async (params: Record<string, string>) => {
    const revision = ++searchRevision.current
    setLoading(true)
    try {
      const result = await searchRecords(params)
      if (revision !== searchRevision.current) return
      setData(result); setError('')
    } catch (reason) { if (revision === searchRevision.current) setError(reason instanceof Error ? reason.message : '搜索失败') }
    finally { if (revision === searchRevision.current) setLoading(false) }
  }
  const runSearch = () => {
    const params = { q, record_type: recordType, status, date_from: dateFrom, date_to: dateTo, offset:'0', limit:'20' }
    submittedParams.current = params; return requestSearch(params)
  }
  const page = (offset: number) => {
    if (!submittedParams.current || loading) return
    const params = {...submittedParams.current, offset:String(offset)}
    submittedParams.current = params; void requestSearch(params)
  }
  useEffect(() => () => { searchRevision.current += 1 }, [])
  useEffect(() => { if (submittedParams.current && refreshRevision !== 0) void requestSearch(submittedParams.current) }, [refreshRevision])
  const total = data ? Object.values(data.counts).reduce((sum, count) => sum + count, 0) : null
  const offset = data?.offset ?? 0, limit = data?.limit ?? 20
  const maxCount = data ? Math.max(0, ...Object.values(data.counts)) : 0
  const clear = () => {
    searchRevision.current += 1; submittedParams.current = null
    setQ(''); setRecordType(''); setStatus(''); setDateFrom(''); setDateTo(''); setData(null); setError(''); setLoading(false)
  }
  const statusLabel = (value: string) => recordType ? recordStatusLabel(recordType, value)
    : Object.entries(recordConfig).filter(([, config]) => (config.statuses as readonly string[]).includes(value)).map(([type, config]) => config.label+'：'+recordStatusLabel(type, value)).join(' / ')
  return <section className="view-panel">
    <FilterDisclosure title="搜索" activeCount={['record_type', 'status', 'date_from', 'date_to'].filter(key => Boolean(submittedParams.current?.[key])).length} canClear={Boolean(q || recordType || status || dateFrom || dateTo || data)} onClear={clear} toolbar={
      <div className="search-primary-row"><label className="field-stack"><span>关键词</span><input value={q} onChange={event => setQ(event.target.value)} onKeyDown={event => { if(event.key==='Enter') void runSearch() }} placeholder="例如：花砖、主卧、门套" /></label><button type="button" className="filter-button" onClick={()=>void runSearch()}>搜索</button></div>
    }>
      <div className="filter-grid"><label className="field-stack"><span>记录类型</span><Select value={recordType} onChange={event => {setRecordType(event.target.value);setStatus('')}}><option value="">全部类型</option>{Object.entries(recordTypeLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}</Select></label><label className="field-stack"><span>状态</span><Select value={status} onChange={event=>setStatus(event.target.value)}><option value="">全部状态</option>{statusesForRecordType(recordType).map(value=><option key={value} value={value}>{statusLabel(value)}</option>)}</Select></label><label className="field-stack"><span>开始日期</span><input type="date" value={dateFrom} onChange={event=>setDateFrom(event.target.value)} /></label><label className="field-stack"><span>结束日期</span><input type="date" value={dateTo} onChange={event=>setDateTo(event.target.value)} /></label></div>
    <details className="muted"><summary>筛选范围</summary><p>类型、状态和日期仅筛选正式记录；主题、踩坑、来源和资料仅按关键词匹配。</p></details>
    </FilterDisclosure>
    <LoadState loading={loading} error={error} empty={total===0} onRetry={()=>{if(submittedParams.current)void requestSearch(submittedParams.current)}} />
    {total===0 && <button className="secondary-button" type="button" onClick={clear}>清除条件，重新搜索</button>}
    {data && <><p className="result-count">共找到 {total} 项</p>
      {data.groups.records.length>0 && <section className="projection-section"><h3>正式记录 · {data.counts.records}</h3><div className="card-grid">{data.groups.records.map(record=><article key={record.id}><RecordButton record={record} onOpen={onOpen} />{record.search_matches?.map(match=><button className="search-match" type="button" key={match.kind+match.id} onClick={()=>onOpenMatch(record,match)}>{match.kind==='research_entry'?'调研过程':'事项进展'}：{match.excerpt}</button>)}</article>)}</div></section>}
      {!!data.groups.topics?.length && <section className="projection-section"><h3>主题 · {data.counts.topics}</h3>{data.groups.topics.map(topic=><article className="source-result" key={topic.id}><button type="button" onClick={()=>onOpenTopic(topic.id)}>{topic.name}</button><p>{topic.goal || topic.current_situation}</p></article>)}</section>}
      {!!data.groups.pitfalls?.length && <section className="projection-section"><h3>踩坑 · {data.counts.pitfalls}</h3>{data.groups.pitfalls.map(item=><article className="source-result" key={item.id}><button type="button" onClick={()=>onOpenPitfall(item.id)}>{item.description}</button>{item.search_matches?.map(match=><button className="search-match" type="button" key={match.id} onClick={()=>onOpenPitfall(item.id,match.id)}>处理记录：{match.excerpt}</button>)}</article>)}</section>}
      {data.groups.sources.length>0 && <section className="projection-section"><h3>原始来源 · {data.counts.sources}</h3>{data.groups.sources.map(source=><article className="source-result" key={source.id}><p className="source-display-text">{presentSourceText(source.original_text).text || '仅附件来源'}</p><time>{formatBeijingDateTime(source.captured_at)}</time><button className="secondary-button" type="button" onClick={()=>onOpenSource(source.id)}>打开原始来源</button></article>)}</section>}
      {(['materials','vendors','spaces'] as const).map(group=>data.groups[group].length>0 && <section className="projection-section" key={group}><h3>{{materials:'材料',vendors:'商家',spaces:'空间'}[group]} · {data.counts[group]}</h3><div className="tag-list">{data.groups[group].map(item=><span key={item.id}>{item.name}</span>)}</div></section>)}
      {maxCount>limit && <nav className="search-pagination" aria-label="搜索结果分页"><button type="button" disabled={loading || offset===0} onClick={()=>page(Math.max(0,offset-limit))}>上一页</button><span>第 {Math.floor(offset/limit)+1} / {Math.ceil(maxCount/limit)} 页（各组每页{limit}项）</span><button type="button" disabled={loading || offset+limit>=maxCount} onClick={()=>page(offset+limit)}>下一页</button></nav>}
    </>}
  </section>
}

export function CoreViews({ children, onLogout, onOpenSource, onCaptureActiveChange }: { children: ReactNode; onLogout?: () => void; onOpenSource?: (id?: string) => void; onCaptureActiveChange?: (active: boolean) => void }) {
  const [view, setView] = useState<ViewName>('overview')
  useEffect(() => { onCaptureActiveChange?.(view === 'capture') }, [view, onCaptureActiveChange])
  const [archivesOpenSpaces, setArchivesOpenSpaces] = useState(false)
  const [detailId, setDetailId] = useState('')
  const [detailClosing, setDetailClosing] = useState(false)
  const [viewRevision, setViewRevision] = useState(0)
  const [navOpen, setNavOpen] = useState(false)
  const [compactNav, setCompactNav] = useState(() => window.matchMedia?.('(max-width: 900px)').matches ?? false)
  const [researchId, setResearchId] = useState('')
  const [pitfallId, setPitfallId] = useState('')
  const [searchMatchId, setSearchMatchId] = useState('')
  const [reviewTopicId, setReviewTopicId] = useState('')
  const [creationTopicId, setCreationTopicId] = useState('')
  const [topicsVisited, setTopicsVisited] = useState(false)
  const [reviewVisited, setReviewVisited] = useState(false)
  const [selectedTopicId, setSelectedTopicId] = useState('')
  const [returnToTopics, setReturnToTopics] = useState(false)
  const sidebar = useRef<HTMLElement>(null)
  const menuButton = useRef<HTMLButtonElement>(null)
  useModalFocus(sidebar, compactNav && navOpen, () => setNavOpen(false))
  useEffect(() => {
    const media = window.matchMedia?.('(max-width: 900px)')
    if (!media) return
    const update = () => { setCompactNav(media.matches); if (!media.matches) setNavOpen(false) }
    media.addEventListener?.('change', update)
    return () => media.removeEventListener?.('change', update)
  }, [])
  const detailCloseTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const currentLabel = viewLabels.find((item) => item.key === view)?.label ?? '工作台'
  const finishDetailClose = () => {
    if (detailCloseTimer.current) clearTimeout(detailCloseTimer.current)
    detailCloseTimer.current = null
    setDetailId('')
    setDetailClosing(false)
  }
  const closeDetail = () => {
    if (!detailId || detailClosing) return
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
      finishDetailClose()
      return
    }
    setDetailClosing(true)
    // CSS 动画结束会立即卸载；定时器只在 animationend 丢失时兜底。
    detailCloseTimer.current = setTimeout(finishDetailClose, 220)
  }
  const openDetail = (recordId: string) => {
    if (!confirmNavigation()) return
    if (detailCloseTimer.current) clearTimeout(detailCloseTimer.current)
    detailCloseTimer.current = null
    setDetailClosing(false)
    setSearchMatchId(''); setDetailId(recordId)
  }
  useEffect(() => () => {
    if (detailCloseTimer.current) clearTimeout(detailCloseTimer.current)
  }, [])
  const selectView = (next: ViewName) => {
    if ((next !== view || detailId) && !confirmNavigation()) return false
    setView(next); finishDetailClose(); setNavOpen(false)
    if (next === 'archives' && view !== 'archives') setArchivesOpenSpaces(false)
    setCreationTopicId(''); setPitfallId(''); setResearchId(''); setSearchMatchId('')
    setReturnToTopics(false)
    if (next === 'topics') setTopicsVisited(true)
    if (next === 'recent') setReviewVisited(true)
    setViewRevision(value => value + 1)
    if (compactNav) requestAnimationFrame(() => menuButton.current?.focus())
    return true
  }
  const openSource = (id?: string) => { if (selectView('capture')) onOpenSource?.(id) }
  const manageSpaces = () => { if (selectView('archives')) setArchivesOpenSpaces(true) }
  const openResearch = (id: string, matchId = '') => { if (selectView('research')) { setResearchId(id); setSearchMatchId(matchId); setReturnToTopics(view === 'topics') } }
  const openPitfall = (id: string, matchId = '') => { if (selectView('pitfalls')) { setPitfallId(id); setSearchMatchId(matchId); setReturnToTopics(view === 'topics') } }
  const createInTopic = (kind: 'ledger' | 'issue' | 'research' | 'pitfall', topicId: string) => {
    const next = kind === 'issue' ? 'issues' : kind === 'pitfall' ? 'pitfalls' : kind
    if (selectView(next)) { setCreationTopicId(topicId); setReturnToTopics(true) }
  }
  return <div className="workspace-shell">
    <aside ref={sidebar} inert={compactNav && !navOpen} aria-hidden={compactNav && !navOpen ? true : undefined} role={compactNav && navOpen ? 'dialog' : undefined} aria-modal={compactNav && navOpen ? true : undefined} aria-label={compactNav && navOpen ? '核心功能导航' : undefined} tabIndex={-1} className={`workspace-sidebar${navOpen ? ' is-open' : ''}`}>
      <div className="workspace-brand"><span className="workspace-brand__mark">H</span><div><strong>HomeBuild Log</strong></div></div>
      <nav className="workspace-nav" aria-label="核心功能">{viewGroups.map((group) => <section key={group.label}><h2>{group.label}</h2>{group.items.map((key) => { const item = viewLabels.find((entry) => entry.key === key)!; return <button key={key} type="button" className={view === key ? 'is-active' : ''} aria-current={view === key ? 'page' : undefined} onClick={() => selectView(key)}><span aria-hidden="true"><NavIcon view={key} /></span>{item.label}</button> })}</section>)}</nav>
      <footer className="workspace-sidebar__footer">{onLogout && <button type="button" onClick={() => { if (confirmNavigation()) onLogout() }}>退出登录</button>}</footer>
    </aside>
    {navOpen && <button type="button" data-modal-backdrop tabIndex={-1} className="nav-backdrop" aria-label="关闭导航" onClick={() => setNavOpen(false)} />}
    <div className="workspace-main">
      <WorkspaceAtmosphere />
      <header className="workspace-topbar immersive-glass"><button ref={menuButton} type="button" className="menu-button" aria-label="打开导航" aria-expanded={navOpen} onClick={() => setNavOpen((value) => !value)}>☰</button><div><small>HomeBuild Log</small><strong>{currentLabel}</strong></div></header>
      <main className="workspace-content">{returnToTopics && view !== 'topics' && <button type="button" className="topics-return" onClick={() => selectView('topics')}>返回主题</button>}{topicsVisited && <div hidden={view !== 'topics'}>{/* 保留主题选择，跨业务页面返回时继续查看同一事项。 */}<TopicsView initialTopicId={selectedTopicId} active={view === 'topics'} revision={viewRevision} onOpenRecord={openDetail} onOpenResearch={openResearch} onOpenPitfall={openPitfall} onCreate={createInTopic} onReview={id => { if(selectView('recent')) setReviewTopicId(id) }} /></div>}{view === 'overview' && <><section className="business-home" aria-label="日常记录入口"><div>{([{ key: 'ledger', title: '记账与查看流水' }, { key: 'issues', title: '记录待办与问题' }, { key: 'research', title: '打开调研笔记' }, { key: 'pitfalls', title: '记录踩坑与处理' }] as const).map(item => <button type="button" key={item.key} onClick={() => selectView(item.key)}><NavIcon view={item.key} /><strong>{item.title}</strong></button>)}</div></section><OverviewView onOpen={openDetail} onOpenResearch={openResearch} refreshRevision={viewRevision} /></>}{reviewVisited && <div hidden={view !== 'recent'}>{/* 保留回顾结果，查看引用后返回无需重新生成。 */}<RecentReview key={reviewTopicId} initialTopicId={reviewTopicId} revision={viewRevision} onOpen={(id, type) => type === 'pitfall' ? openPitfall(id) : type === 'research' ? openResearch(id) : openDetail(id)} /></div>}{view === 'capture' && children}{view === 'timeline' && <TimelineView onOpen={openDetail} refreshRevision={viewRevision} />}{view === 'ledger' && <LedgerView onOpen={openDetail} detailOpen={Boolean(detailId)} refreshRevision={viewRevision} initialTopicId={creationTopicId} />}{view === 'issues' && <IssuesView onOpen={openDetail} refreshRevision={viewRevision} initialTopicId={creationTopicId} />}{view === 'pitfalls' && <PitfallsView initialMatchId={searchMatchId} initialPitfallId={pitfallId} initialTopicId={creationTopicId} />}{view === 'research' && <ResearchView initialMatchId={searchMatchId} initialResearchId={researchId} initialTopicId={creationTopicId} />}{view === 'spaces' && <SpacesView onOpen={openDetail} refreshRevision={viewRevision} onManage={manageSpaces} />}{view === 'archives' && <ArchivesView initialType={archivesOpenSpaces ? 'spaces' : 'vendors'} />}{view === 'records' && <RecordsAnalyticsView onOpen={openDetail} refreshRevision={viewRevision} onCapture={() => selectView('capture')} />}{view === 'qq-bot' && <QQBotSettings />}{view === 'ai' && <AiAnalyticsView onAnalyze={onOpenSource ? () => openSource() : undefined} />}{view === 'search' && <SearchView onOpen={openDetail} refreshRevision={viewRevision} onOpenSource={openSource} onOpenTopic={id => {if(selectView('topics')) setSelectedTopicId(id)}} onOpenPitfall={openPitfall} onOpenMatch={(record,match)=>{if(match.kind==='research_entry') openResearch(record.id,match.id);else {openDetail(record.id);setSearchMatchId(match.id)}}} />}</main>
    </div>
    {/* 切换记录时重新建立详情状态，避免沿用上一条记录的编辑草稿。 */}
    {detailId && <RecordDetail key={detailId} recordId={detailId} initialMatchId={searchMatchId} closing={detailClosing} onClose={closeDetail} onExitComplete={finishDetailClose} onChanged={() => setViewRevision((value) => value + 1)} onOpen={openDetail} onOpenResearch={openResearch} />}
  </div>
}
