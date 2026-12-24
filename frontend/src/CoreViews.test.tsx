import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as api from './domainApi'
import { CoreViews } from './CoreViews'
import type { LedgerQueryResponse, ProjectionRecord } from './domainApi'

vi.mock('./WeeklyTodos', () => ({ default: () => <p>本周清单</p> }))

vi.mock('./domainApi', () => ({
  createDirectRecord: vi.fn(),
  createEntity: vi.fn(),
  getOverview: vi.fn(),
  getRecordsAnalytics: vi.fn(),
  getAiAnalyticsOverview: vi.fn(),
  getAiAnalyticsRuns: vi.fn(),
  getTimeline: vi.fn(),
  getLedgerSummary: vi.fn(),
  queryLedger: vi.fn(),
  getIssueBoard: vi.fn(),
  getSpaceArchive: vi.fn(),
  searchRecords: vi.fn(),
  listSpaces: vi.fn(),
  listRecords: vi.fn(),
  listEntities: vi.fn(),
  updateRecord: vi.fn(),
  deleteRecord: vi.fn(),
  getRecord: vi.fn(),
  getSource: vi.fn(),
  listRelations: vi.fn(),
  listRecordAudit: vi.fn(),
  listLedgerRefunds: vi.fn(),
  registerLedgerRefund: vi.fn(),
  reviewRecordSource: vi.fn(),
  listPitfalls: vi.fn(),
  createPitfall: vi.fn(),
  updatePitfall: vi.fn(),
  deletePitfall: vi.fn(),
  createPitfallResolution: vi.fn(),
  updatePitfallResolution: vi.fn(),
  deletePitfallResolution: vi.fn(),
  analyzePitfalls: vi.fn(),
}))
vi.mock('./EChart', () => ({
  EChart: ({ summary, title, kind, onDataHover, onDataLeave, onDataClick, interactionHint, selectedKey, hasActiveFilter, onClear, scrollableContentHeight, scrollableMaxHeight }: {
    interactionHint?: string
    selectedKey?: string
    hasActiveFilter?: boolean
    onClear?: () => void
    summary: string
    title: string
    kind: string
    onDataHover?: (event: { key: string; clientX: number; clientY: number; anchorRect: { left: number; top: number; right: number; bottom: number; width: number; height: number } }) => void
    onDataLeave?: () => void
    onDataClick?: (key: string) => void
    scrollableContentHeight?: number
    scrollableMaxHeight?: number
  }) => {
    const key = title === '主要支出金额' ? '砖世界'
      : title === '记录类型分布' ? 'issue'
        : title === '记录时间趋势' ? '2026-06' : title === '问题状态分布' ? 'pending' : title === '问题严重程度' ? 'high' : title === '资金构成' ? 'expense' : 'paid'
    return <figure data-chart-kind={kind} data-scroll-content-height={scrollableContentHeight} data-scroll-max-height={scrollableMaxHeight}><h3>{title}</h3>{(hasActiveFilter ?? Boolean(selectedKey)) && <button type="button" aria-label={`清除${title}筛选`} onClick={() => onClear ? onClear() : onDataClick?.('')}>×</button>}{interactionHint && <span>{interactionHint}</span>}<span data-selected-key={selectedKey}>{summary}</span><button type="button" aria-label={`${title}测试数据项`} onMouseEnter={() => onDataHover?.({ key, clientX: 100, clientY: 100, anchorRect: { left: 96, top: 96, right: 104, bottom: 104, width: 8, height: 8 } })} onMouseLeave={onDataLeave} onClick={() => onDataClick?.(selectedKey !== undefined && selectedKey === key ? '' : key)}>数据项</button></figure>
  },
}))

const analytics = {
  total: 1, unknown_date_count: 0,
  status_distribution: [{ key: 'occurred', label: '已发生', value: 1 }],
  type_distribution: [{ key: 'event', label: '事件', value: 1 }],
  time_trend: [{ key: '2026-06', label: '2026年6月', value: 1 }],
}

const record: ProjectionRecord = {
  version: 1,
  id: 'event-1',
  record_type: 'event',
  title: '现场查看',
  status: 'occurred',
  description: null,
  archived_at: null,
  source_refs: [{
    source_id: 'source-1', evidence_excerpt: '现场查看', source_revision: 1, needs_review: false,
  }],
  occurred_date: '2026-06-28',
  original_time_text: '6月27日',
  created_at: '2026-06-28T10:00:00+08:00',
  space_ids: [],
  spaces: [],
  material_ids: [],
  materials: [],
  participant_ids: [],
  participants: [],
  attachment_ids: [],
}

beforeEach(() => {
  vi.unstubAllGlobals()
  vi.mocked(api.listSpaces).mockResolvedValue([])
  vi.mocked(api.listRecords).mockResolvedValue([record])
  vi.mocked(api.listEntities).mockResolvedValue([])
  vi.mocked(api.getOverview).mockResolvedValue({
    as_of_date: '2026-07-01', horizon_date: '2026-07-08',
    summary: { open_issue_count: 0, open_research_count: 0, overdue_count: 0, upcoming_count: 0 },
    open_issues: [], open_research: [], overdue: [], upcoming: [], recent_records: [record], stage_distribution: [],
  })
  vi.mocked(api.getRecordsAnalytics).mockResolvedValue({
    summary: analytics, specific: {}, records: [record],
  })
  vi.mocked(api.getAiAnalyticsOverview).mockResolvedValue({
    range: '30d',
    summary: {
      request_count: 1, success_rate: 1, fallback_rate: 0,
      average_duration_ms: 20, p95_duration_ms: 20, total_tokens: 30, token_request_count: 1,
    },
    trend: [{ key: '2026-07-01', label: '07月01日', requests: 1, successes: 1, fallbacks: 0, average_duration_ms: 20, total_tokens: 30 }],
    engine_distribution: [{ key: 'local-rule-v1', label: '本地规则', value: 1 }],
    error_distribution: [],
  })
  vi.mocked(api.getAiAnalyticsRuns).mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
  vi.mocked(api.getTimeline).mockResolvedValue({
    total: 1,
    groups: [{ date_key: '2026-06', label: '2026年6月', items: [{ record, related_records: [] }] }],
    analytics,
  })
  vi.mocked(api.getLedgerSummary).mockResolvedValue({
    totals: {
      expense_minor: 50000, refund_minor: 10000, income_minor: 0, net_expense_minor: 40000,
    },
    ledger_entries: [],
    analytics: {
      money_trend: [],
      payment_composition: [
        { key: 'expense', label: '付款', value: 50000 },
        { key: 'refund', label: '退款', value: 10000 },
        { key: 'income', label: '收入', value: 0 },
      ],
      vendor_distribution: [],
    },
  })
  vi.mocked(api.getIssueBoard).mockResolvedValue({
    total: 1,
    columns: [
      { status: 'pending', label: '待处理', items: [{ ...record, id: 'issue-1', record_type: 'issue', title: '地砖破裂', status: 'pending', phenomenon: '小破裂' }] },
      { status: 'in_progress', label: '处理中', items: [] },


      { status: 'done', label: '已完成', items: [] },
    ],
    analytics: {
      status_distribution: [{ key: 'pending', label: '待处理', value: 1 }],
      space_distribution: [], severity_distribution: [],
    },
  })
  vi.mocked(api.updateRecord).mockResolvedValue({ ...record, record_type: 'issue', status: 'in_progress' })
  vi.mocked(api.deleteRecord).mockResolvedValue(undefined)
  vi.mocked(api.searchRecords).mockResolvedValue({
    query: '现场', counts: { sources: 1, records: 1, materials: 0, vendors: 0, spaces: 0 },
    groups: {
      sources: [{ id: 'source-1', original_text: '现场查看', captured_at: '2026-06-28T10:00:00+08:00' }],
      records: [record], materials: [], vendors: [], spaces: [],
    },
    limit: 20, offset: 0,
  })
  vi.mocked(api.getRecord).mockResolvedValue(record)
  vi.mocked(api.listLedgerRefunds).mockImplementation(async id => ({
    payment: await api.getRecord(id), items: [], excluded_topic_names: [],
  }))
  vi.mocked(api.listRelations).mockResolvedValue([])
  vi.mocked(api.listRecordAudit).mockResolvedValue([])
  vi.mocked(api.getSource).mockResolvedValue({
    id: 'source-1', project_id: 'project-1', input_type: 'text', original_text: '现场查看',
    captured_at: '2026-06-28T10:00:00+08:00', reported_time_text: null,
    updated_at: '2026-06-28T10:00:00+08:00', revision: 1, attachments: [],
  })
})

describe('CoreViews', () => {
  it('从侧栏打开装修档案，空间页的管理入口直接切到空间分类', async () => {
    try {
      render(<CoreViews><p>录入</p></CoreViews>)
      const nav = screen.getByRole('navigation', { name: '核心功能' })
      fireEvent.click(within(nav).getByRole('button', { name: '装修档案' }))
      expect(await screen.findByRole('searchbox', { name: '搜索商家' })).toBeTruthy()
      fireEvent.click(within(nav).getByRole('button', { name: '空间' }))
      fireEvent.click(await screen.findByRole('button', { name: '建立第一个空间' }))
      expect(await screen.findByRole('searchbox', { name: '搜索空间' })).toBeTruthy()
      expect(within(nav).getByRole('button', { name: '装修档案' }).getAttribute('aria-current')).toBe('page')
    } finally {
      vi.mocked(api.listEntities).mockClear()
    }
  })

  const refundNavigationDraftKey = 'ledger:refund-payment-nav:refund'
  const openRefundNavigationDraft = async () => {
    sessionStorage.removeItem(refundNavigationDraftKey)
    const payment: ProjectionRecord = { ...record, id: 'refund-payment-nav', title: '退款导航测试付款', record_type: 'ledger', ledger_kind: 'payment', direction: 'expense', status: 'paid', amount_minor: 10000, source_refs: [], refunded_minor: 1000, refundable_minor: 9000, refund_state: 'partial' }
    const refund: ProjectionRecord = { ...payment, id: 'refund-nav-child', title: '已有退款流水', ledger_kind: 'refund', direction: 'refund', status: 'posted', amount_minor: 1000, refund_of_record_id: payment.id }
    vi.mocked(api.getLedgerSummary).mockResolvedValue({ totals: { expense_minor: 10000, refund_minor: 1000, income_minor: 0, net_expense_minor: 9000 }, ledger_entries: [payment, refund], analytics: { money_trend: [], payment_composition: [], vendor_distribution: [] } })
    vi.mocked(api.getRecord).mockImplementation(async id => id === refund.id ? refund : payment)
    vi.mocked(api.listLedgerRefunds).mockResolvedValue({ payment, items: [refund], excluded_topic_names: [] })
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))
    fireEvent.click(await screen.findByRole('button', { name: /付款总额/ }))
    fireEvent.click(within(await screen.findByRole('dialog', { name: '付款总额' })).getByRole('button', { name: /退款导航测试付款/ }))
    const detail = await screen.findByRole('dialog', { name: '记录详情' })
    fireEvent.click(await within(detail).findByRole('button', { name: '登记退款' }))
    fireEvent.change(within(detail).getByLabelText('退款金额（元）'), { target: { value: '20.00' } })
    fireEvent.change(within(detail).getByLabelText('退款备注（可选）'), { target: { value: '尚未提交的退款备注' } })
    return detail
  }

  it.each([true, false])('退款草稿跳转历史在完整导航链只确认一次（接受：%s）', async accept => {
    const detail = await openRefundNavigationDraft()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(accept)
    try {
      fireEvent.click(within(within(detail).getByRole('list', { name: '退款历史' })).getByRole('button'))
      if (accept) {
        expect(await screen.findByRole('button', { name: '返回原付款' })).toBeTruthy()
      } else {
        expect(within(detail).getByLabelText('退款金额（元）')).toHaveProperty('value', '20.00')
        expect(within(detail).getByLabelText('退款备注（可选）')).toHaveProperty('value', '尚未提交的退款备注')
        expect(screen.queryByRole('button', { name: '返回原付款' })).toBeNull()
      }
      expect(confirm).toHaveBeenCalledTimes(1)
      expect(JSON.parse(sessionStorage.getItem(refundNavigationDraftKey)!).amount).toBe('20.00')
    } finally {
      confirm.mockRestore(); sessionStorage.removeItem(refundNavigationDraftKey)
    }
  })

  it('展开退款表单时Escape经过一次草稿确认，取消保留内容，接受后返回账本明细', async () => {
    const detail = await openRefundNavigationDraft()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    try {
      within(detail).getByLabelText('退款金额（元）').focus()
      fireEvent.keyDown(document.activeElement!, { key: 'Escape' })
      expect(confirm).toHaveBeenCalledTimes(1)
      expect(within(detail).getByLabelText('退款金额（元）')).toHaveProperty('value', '20.00')
      fireEvent.keyDown(document.activeElement!, { key: 'Escape' })
      await waitFor(() => expect(screen.queryByRole('dialog', { name: '记录详情' })).toBeNull())
      expect(screen.getByRole('dialog', { name: '付款总额' })).toBeTruthy()
      expect(confirm).toHaveBeenCalledTimes(2)
      expect(JSON.parse(sessionStorage.getItem(refundNavigationDraftKey)!).description).toBe('尚未提交的退款备注')
    } finally {
      confirm.mockRestore(); sessionStorage.removeItem(refundNavigationDraftKey)
    }
  })

  it('时间线默认收起，开关保留未应用草稿且不额外查询，图表条件可在收起时清除', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    await screen.findByText('现场查看')
    const toggle = screen.getByRole('button', { name: '筛选' })
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    expect(screen.queryByRole('textbox', { name: '关键词' })).toBeNull()
    const count = vi.mocked(api.getTimeline).mock.calls.length
    fireEvent.click(toggle)
    fireEvent.change(screen.getByLabelText('关键词'), { target: { value: '未应用草稿' } })
    fireEvent.click(toggle)
    expect(api.getTimeline).toHaveBeenCalledTimes(count)
    fireEvent.click(screen.getByRole('button', { name: '记录类型分布测试数据项' }))
    await waitFor(() => expect(api.getTimeline).toHaveBeenLastCalledWith(expect.objectContaining({ q: '', record_type: 'issue' })))
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(toggle)
    expect(screen.getByLabelText('关键词')).toHaveProperty('value', '未应用草稿')
    fireEvent.click(toggle)
    fireEvent.click(screen.getByRole('button', { name: '清除筛选' }))
    await waitFor(() => expect(api.getTimeline).toHaveBeenLastCalledWith(expect.objectContaining({ q: '', record_type: '' })))
    expect(document.activeElement).toBe(toggle)
  })

  it('搜索常显关键词，折叠条件仅在搜索时应用，收起重开保留选择', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '搜索' }))
    const content = document.querySelector('.workspace-content') as HTMLElement
    const toggle = within(content).getByRole('button', { name: '筛选' })
    expect(within(content).getByRole('textbox', { name: '关键词' })).toBeTruthy()
    expect(within(content).queryByRole('combobox')).toBeNull()
    const count = vi.mocked(api.searchRecords).mock.calls.length
    fireEvent.click(toggle)
    fireEvent.change(screen.getByLabelText('记录类型'), { target: { value: 'ledger' } })
    fireEvent.click(toggle)
    expect(api.searchRecords).toHaveBeenCalledTimes(count)
    fireEvent.change(screen.getByLabelText('关键词'), { target: { value: '尾款' } })
    fireEvent.keyDown(screen.getByLabelText('关键词'), { key: 'Enter' })
    await waitFor(() => expect(api.searchRecords).toHaveBeenLastCalledWith(expect.objectContaining({ q: '尾款', record_type: 'ledger', offset: '0' })))
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(toggle)
    expect(screen.getByLabelText('记录类型')).toHaveProperty('value', 'ledger')
    fireEvent.click(toggle)
    fireEvent.click(screen.getByRole('button', { name: '清除筛选' }))
    expect(screen.getByLabelText('关键词')).toHaveProperty('value', '')
    expect(screen.queryByText('共找到 2 项')).toBeNull()
  })

  it('首页直达业务，统一录入位于辅助工具，账本可就地新增', async () => {
    render(<CoreViews><p>辅助整理内容</p></CoreViews>)
    const entry = screen.getByRole('region', { name: '日常记录入口' })
    expect(within(entry).getAllByRole('button')).toHaveLength(4)
    fireEvent.click(within(entry).getByRole('button', { name: /记账与查看流水/ }))
    expect(await screen.findByRole('heading', { name: '装修账本' })).toBeTruthy()
    expect(screen.getByRole('button', { name: '记一笔账' })).toBeTruthy()
    expect(screen.queryByText('辅助整理内容')).toBeNull()
    const nav = screen.getByRole('navigation', { name: '核心功能' })
    expect(within(nav).getAllByRole('button').slice(0, 5).map(item => item.textContent)).toEqual(['主题', '账本', '待办与问题', '调研笔记', '踩坑记录'])
    expect(within(nav).getByRole('button', { name: '随手记与整理' }).closest('section')?.textContent).toContain('辅助工具')
  })
  it('主导航保护未保存处理结果，取消导航保持草稿，确认后切换', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '待办与问题' }))
    expect(screen.getByText('本周清单')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: '正式待办与问题' }))
    fireEvent.change(await screen.findByLabelText('处理状态'), { target: { value: 'done' } })
    fireEvent.change(screen.getByLabelText('实际处理结果'), { target: { value: '未提交的处理经过' } })
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    fireEvent.click(screen.getByRole('button', { name: '概览' }))
    expect(screen.getByLabelText('实际处理结果')).toHaveProperty('value', '未提交的处理经过')
    fireEvent.click(screen.getByRole('button', { name: '概览' }))
    expect(await screen.findByRole('heading', { name: '装修概览' })).toBeTruthy()
    expect(screen.queryByLabelText('实际处理结果')).toBeNull()
    expect(api.updateRecord).not.toHaveBeenCalled()
    expect(confirm).toHaveBeenCalledTimes(2)
    confirm.mockRestore()
  })
  it('附件经鉴权读取可预览原件，关闭详情释放blob地址', async () => {
    const source = await vi.mocked(api.getSource).mock.results.at(-1)?.value
    vi.mocked(api.getSource).mockResolvedValue({ ...(source ?? { id: 'source-1', project_id: 'project-1', input_type: 'text', original_text: '附件来源', captured_at: '2026-06-28T10:00:00Z', reported_time_text: null, updated_at: '2026-06-28T10:00:00Z', revision: 1 }), attachments: [{ id: 'attachment-1', source_id: 'source-1', original_filename: '现场照片.png', media_type: 'image/png', size_bytes: 1024, sha256_hex: 'test', created_at: '2026-06-28T10:00:00Z' }] })
    const revoke = vi.fn()
    const OriginalURL = URL
    vi.stubGlobal('URL', class extends OriginalURL { static createObjectURL = vi.fn(() => 'blob:attachment-test'); static revokeObjectURL = revoke })
    sessionStorage.setItem('homebuild-log-token', 'test-token')
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, blob: async () => new Blob(['image']) })
    vi.stubGlobal('fetch', fetchMock)
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))
    fireEvent.click(await screen.findByRole('button', { name: '查看附件' }))
    expect(await screen.findByRole('img', { name: '现场照片.png' })).toHaveProperty('src', 'blob:attachment-test')
    expect(screen.getByRole('link', { name: '下载原件' }).getAttribute('download')).toBe('现场照片.png')
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/attachments/attachment-1/content'), expect.objectContaining({ headers: expect.objectContaining({ Authorization: 'Bearer test-token' }) }))
    fireEvent.click(screen.getByRole('button', { name: '关闭详情' }))
    await waitFor(() => expect(revoke).toHaveBeenCalledWith('blob:attachment-test'))
    sessionStorage.clear()
  })

  it('时间线与搜索可一键恢复筛选', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    await screen.findByText('现场查看')
    fireEvent.click(screen.getByRole('button', { name: '筛选' }))
    fireEvent.change(screen.getByLabelText('关键词'), { target: { value: '花砖' } })
    fireEvent.change(screen.getByLabelText('记录类型'), { target: { value: 'ledger' } })
    fireEvent.click(within(document.querySelector('.workspace-content') as HTMLElement).getByRole('button', { name: '搜索' }))
    fireEvent.click(screen.getByRole('button', { name: '清除筛选' }))
    await waitFor(() => expect(api.getTimeline).toHaveBeenLastCalledWith(expect.objectContaining({ q: '', record_type: '', date_from: '', date_to: '' })))
    expect(screen.getByLabelText('关键词')).toHaveProperty('value', '')
    fireEvent.click(within(screen.getByRole('navigation', { name: '核心功能' })).getByRole('button', { name: '搜索' }))
    fireEvent.click(screen.getByRole('button', { name: '筛选' }))
    fireEvent.change(screen.getByLabelText('关键词'), { target: { value: '现场' } })
    fireEvent.change(screen.getByLabelText('记录类型'), { target: { value: 'ledger' } })
    fireEvent.click(screen.getAllByRole('button', { name: '搜索' }).at(-1)!)
    await screen.findByText('原始来源 · 1')
    fireEvent.click(screen.getByRole('button', { name: '清除筛选' }))
    expect(screen.queryByText('原始来源 · 1')).toBeNull()
    expect(screen.getByLabelText('关键词')).toHaveProperty('value', '')
    expect(screen.getByLabelText('记录类型')).toHaveProperty('value', '')
  })
  it.each([
    [{ record_type: 'ledger', amount_minor: 12345, direction: 'expense', vendor: { id: 'vendor-1', name: '事实商家' } }, ['¥123.45', '事实商家']],
    [{ record_type: 'measurement', object_name: '门洞', values: [{ axis: 'width', value: 90, unit: 'cm' }] }, ['门洞', '90 cm']],
    [{ record_type: 'decision', topic: '铺贴方向', options: ['横贴', '竖贴'], selected_option: '横贴' }, ['铺贴方向', '横贴、竖贴', '横贴']],
  ])('只读详情直接展示类型核心事实：%j', async (fields, facts) => {
    vi.mocked(api.getRecord).mockResolvedValue({ ...record, ...fields } as ProjectionRecord)
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))
    const dialog = await screen.findByRole('dialog', { name: '记录详情' })
    for (const fact of facts) expect(await within(dialog).findByText(fact)).toBeTruthy()
    expect(vi.mocked(api.listEntities).mock.calls.filter(([type]) => type !== 'stages')).toHaveLength(0)
  })

  it('详情主体不依赖编辑档案或来源成功，并可独立重试来源', async () => {
    vi.mocked(api.listEntities).mockImplementation(async type => { if (type === 'materials') throw new Error('编辑档案不可用'); return [] })
    vi.mocked(api.getSource).mockRejectedValueOnce(new Error('来源暂不可用'))
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))
    const dialog = await screen.findByRole('dialog', { name: '记录详情' })
    expect(await within(dialog).findByRole('heading', { name: '现场查看' })).toBeTruthy()
    expect(await within(dialog).findByRole('alert')).toHaveProperty('textContent', expect.stringContaining('来源暂不可用'))
    expect(vi.mocked(api.listEntities).mock.calls.filter(([type]) => type === 'materials')).toHaveLength(0)
    fireEvent.click(within(dialog).getByRole('button', { name: '重试读取' }))
    expect(await within(dialog).findByText('来源与附件')).toBeTruthy()
    await waitFor(() => expect(within(dialog).queryByText('来源暂不可用')).toBeNull())
    fireEvent.click(within(dialog).getByRole('button', { name: '修改记录' }))
    expect(await within(dialog).findByRole('alert')).toHaveProperty('textContent', expect.stringContaining('编辑档案不可用'))
    expect(within(dialog).getByRole('button', { name: '保存修改' })).toHaveProperty('disabled', true)
  })

  it('详情就地阅读来源，搜索来源仍可直达整理', async () => {
    const openSource = vi.fn()
    render(<CoreViews onOpenSource={openSource}><p>录入工作台</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))
    const detail = await screen.findByRole('dialog', { name: '记录详情' })
    await within(detail).findByText('来源与附件')
    expect(within(detail).queryByRole('button', { name: '打开原始来源' })).toBeNull()
    expect(openSource).not.toHaveBeenCalled()
    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    fireEvent.click(within(screen.getByRole('navigation', { name: '核心功能' })).getByRole('button', { name: '搜索' }))
    fireEvent.change(screen.getByLabelText('关键词'), { target: { value: '现场' } })
    fireEvent.click(screen.getAllByRole('button', { name: '搜索' }).at(-1)!)
    fireEvent.click(await screen.findByRole('button', { name: '打开原始来源' }))
    expect(openSource).toHaveBeenCalledOnce()
    expect(openSource).toHaveBeenLastCalledWith('source-1')
    expect(screen.getByText('录入工作台')).toBeTruthy()
  })

  it('详情隔离背景、Tab循环且Esc关闭后恢复记录焦点', async () => {
    const { container } = render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    const opener = await screen.findByRole('button', { name: /现场查看/ })
    opener.focus(); fireEvent.click(opener)
    const dialog = await screen.findByRole('dialog', { name: '记录详情' })
    await within(dialog).findByText('来源与附件')
    expect(container.inert).toBe(true)
    const buttons = within(dialog).getAllByRole('button')
    const first = buttons[0]; const last = buttons.at(-1)!
    last.focus(); fireEvent.keyDown(document, { key: 'Tab' })
    expect(document.activeElement).toBe(first)
    first.focus(); fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    expect(document.activeElement).toBe(last)
    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(Boolean(container.inert)).toBe(false)
    expect(document.activeElement).toBe(opener)
  })

  it('详情脏输入取消离开保留，确认后关闭且不提交', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))
    const dialog = await screen.findByRole('dialog', { name: '记录详情' })
    fireEvent.click(within(dialog).getByRole('button', { name: '修改记录' }))
    fireEvent.change(await within(dialog).findByLabelText('标题'), { target: { value: '未保存编辑' } })
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(within(dialog).getByLabelText('标题')).toHaveProperty('value', '未保存编辑')
    fireEvent.click(within(dialog).getByRole('button', { name: '关闭详情' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(api.updateRecord).not.toHaveBeenCalled()
    confirm.mockRestore()
  })

  it('完成问题使用多行表单，空结果提示且保存失败保留内容', async () => {
    vi.mocked(api.updateRecord).mockRejectedValueOnce(new Error('完成保存失败'))
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '待办与问题' }))
    fireEvent.click(screen.getByRole('tab', { name: '正式待办与问题' }))
    fireEvent.change(await screen.findByLabelText('处理状态'), { target: { value: 'done' } })
    const result = screen.getByLabelText('实际处理结果')
    expect(result.tagName).toBe('TEXTAREA')
    fireEvent.click(screen.getByRole('button', { name: '登记完成' }))
    expect(screen.getByRole('alert')).toHaveProperty('textContent', expect.stringContaining('请填写'))
    expect(api.updateRecord).not.toHaveBeenCalled()
    fireEvent.change(result, { target: { value: '复核完成\n现场已处理' } })
    fireEvent.click(screen.getByRole('button', { name: '登记完成' }))
    expect(await screen.findByText('完成保存失败')).toBeTruthy()
    expect(result).toHaveProperty('value', '复核完成\n现场已处理')
    expect(api.updateRecord).toHaveBeenCalledWith('issue-1', expect.objectContaining({ record_type: 'issue', status: 'done', actual_result: '复核完成\n现场已处理' }))
  })

  it('手机关闭导航时隔离侧栏，打开后隔离工作区并用Esc返回菜单焦点', async () => {
    vi.stubGlobal('matchMedia', vi.fn((media: string) => ({ matches: media.includes('max-width: 900px'), media, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
    const { container } = render(<CoreViews><p>录入</p></CoreViews>)
    const sidebar = container.querySelector<HTMLElement>('.workspace-sidebar')!
    const main = container.querySelector<HTMLElement>('.workspace-main')!
    expect(sidebar.hasAttribute('inert')).toBe(true)
    expect(screen.queryByRole('button', { name: '时间线' })).toBeNull()
    const menu = screen.getByRole('button', { name: '打开导航' })
    menu.focus(); fireEvent.click(menu)
    expect(await screen.findByRole('dialog', { name: '核心功能导航' })).toBe(sidebar)
    expect(sidebar.hasAttribute('inert')).toBe(false)
    expect(main.inert).toBe(true)
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(sidebar.hasAttribute('inert')).toBe(true)
    expect(Boolean(main.inert)).toBe(false)
    expect(document.activeElement).toBe(menu)
  })
  it('编辑中切换记录不会将上一条草稿提交到新记录', async () => {
    const second = { ...record, id: 'event-2', title: '复核尺寸' }
    vi.mocked(api.getTimeline).mockResolvedValue({ total: 2, analytics, groups: [{ date_key: '2026-06', label: '2026年6月', items: [record, second].map((entry) => ({ record: entry, related_records: [] })) }] })
    vi.mocked(api.getRecord).mockImplementation(async (id) => id === second.id ? second : record)
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))
    const firstDetail = await screen.findByLabelText('记录详情')
    fireEvent.click(await within(firstDetail).findByRole('button', { name: '修改记录' }))
    fireEvent.change(await within(firstDetail).findByLabelText('标题'), { target: { value: '不能覆盖其他记录的草稿' } })
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    fireEvent.click(within(firstDetail).getByRole('button', { name: '关闭详情' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    confirm.mockRestore()
    fireEvent.click(screen.getByRole('button', { name: /复核尺寸/ }))
    const secondDetail = await screen.findByLabelText('记录详情')
    fireEvent.click(await within(secondDetail).findByRole('button', { name: '修改记录' }))
    expect((await within(secondDetail).findByLabelText('标题') as HTMLInputElement).value).toBe(second.title)
    fireEvent.click(within(secondDetail).getByRole('button', { name: '保存修改' }))
    await waitFor(() => expect(api.updateRecord).toHaveBeenLastCalledWith(second.id, expect.objectContaining({ title: second.title })))
  })

  it.each(['编辑', '删除'] as const)('账本完整明细在%s后展示新金额和记录', async (operation) => {
    const ledger = { ...record, id: 'payment-1', record_type: 'ledger', ledger_kind: 'payment', direction: 'expense' as const, status: 'paid', title: '材料付款', amount_minor: 50000 }
    const changed = { ...ledger, title: '付款已更新', amount_minor: 70000 }
    const summary = (entries: ProjectionRecord[], amount: number) => ({ totals: { expense_minor: amount, refund_minor: 0, income_minor: 0, net_expense_minor: amount }, ledger_entries: entries, analytics: { money_trend: [], payment_composition: [{ key: 'expense', label: '付款', value: amount }], vendor_distribution: [] } })
    vi.mocked(api.getLedgerSummary).mockResolvedValueOnce(summary([ledger], 50000)).mockResolvedValue(summary(operation === '编辑' ? [changed] : [], operation === '编辑' ? 70000 : 0))
    vi.mocked(api.getRecord).mockResolvedValue(ledger)
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))
    fireEvent.click(await screen.findByRole('button', { name: /付款总额/ }))
    const dialog = await screen.findByRole('dialog', { name: '付款总额' })
    fireEvent.click(within(dialog).getByRole('button', { name: /材料付款/ }))
    const detail = screen.getByLabelText('记录详情')
    await within(detail).findByRole('button', { name: '修改记录' })
    if (operation === '编辑') {
      fireEvent.click(within(detail).getByRole('button', { name: '修改记录' }))
      fireEvent.change(await within(detail).findByLabelText('标题'), { target: { value: changed.title } })
      await waitFor(() => expect(within(detail).getByRole('button', { name: '保存修改' })).toHaveProperty('disabled', false))
    fireEvent.click(within(detail).getByRole('button', { name: '保存修改' }))
      fireEvent.click(await within(detail).findByRole('button', { name: '关闭详情' }))
    } else {
      const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
      fireEvent.click(within(detail).getByRole('button', { name: '删除记录' }))
      await waitFor(() => expect(screen.queryByLabelText('记录详情')).toBeNull())
      confirm.mockRestore()
    }
    const refreshed = await screen.findByRole('dialog', { name: '付款总额' })
    await waitFor(() => expect(within(refreshed).queryByRole('button', { name: /材料付款/ })).toBeNull())
    expect(within(refreshed).getByText(operation === '编辑' ? '¥700.00' : '¥0.00')).toBeTruthy()
    if (operation === '编辑') expect(within(refreshed).getByRole('button', { name: /付款已更新/ })).toBeTruthy()
    else expect(within(refreshed).getByText('暂无对应记录。')).toBeTruthy()
  })

  it.each(['成功', '失败'] as const)('较早搜索%s响应不会覆盖较新的搜索结果', async (outcome) => {
    type Result = Awaited<ReturnType<typeof api.searchRecords>>
    let resolveOld!: (value: Result) => void
    let rejectOld!: (reason: Error) => void
    const oldRequest = new Promise<Result>((resolve, reject) => { resolveOld = resolve; rejectOld = reject })
    const result = (title: string): Result => ({ query: title, counts: { sources: 0, records: 1, materials: 0, vendors: 0, spaces: 0 }, groups: { sources: [], records: [{ ...record, title }], materials: [], vendors: [], spaces: [] }, limit: 20, offset: 0 })
    vi.mocked(api.searchRecords).mockReturnValueOnce(oldRequest).mockResolvedValueOnce(result('最新搜索结果'))
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '搜索' }))
    const input = screen.getByLabelText('关键词')
    fireEvent.change(input, { target: { value: '旧查询' } })
    fireEvent.keyDown(input, { key: 'Enter' })
    fireEvent.change(input, { target: { value: '新查询' } })
    fireEvent.keyDown(input, { key: 'Enter' })
    await screen.findByRole('button', { name: /最新搜索结果/ })
    await act(async () => { if (outcome === '成功') resolveOld(result('旧查询结果')); else rejectOld(new Error('旧请求失败')) })
    expect(screen.getByRole('button', { name: /最新搜索结果/ })).toBeTruthy()
    expect(screen.queryByText('旧请求失败')).toBeNull()
    expect(screen.queryByRole('button', { name: /旧查询结果/ })).toBeNull()
  })

  it('问题移除空间筛选后仍按状态和程度交集筛选并可清除', async () => {
    vi.mocked(api.listSpaces).mockResolvedValue([{ id: 'room-1', name: '主卧', kind: 'room', parent_id: null }])
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '待办与问题' }))
    fireEvent.click(screen.getByRole('tab', { name: '正式待办与问题' }))
    await screen.findByText('地砖破裂')
    expect(screen.queryByLabelText('空间')).toBeNull()
    expect(within(document.querySelector('.workspace-content') as HTMLElement).queryByRole('button', { name: '搜索' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: '问题状态分布测试数据项' }))
    await waitFor(() => expect(api.getIssueBoard).toHaveBeenLastCalledWith({ status: 'pending', severity: '' }))
    fireEvent.click(screen.getByRole('button', { name: '问题严重程度测试数据项' }))
    await waitFor(() => expect(api.getIssueBoard).toHaveBeenLastCalledWith({ status: 'pending', severity: 'high' }))
    await waitFor(() => expect(api.getIssueBoard).toHaveBeenLastCalledWith({ status: 'pending', severity: 'high' }))
    const select = screen.getByLabelText('处理状态')
    expect(within(select).getAllByRole('option', { hidden: true })).toHaveLength(3)
    fireEvent.change(select, { target: { value: 'in_progress' } })
    await waitFor(() => expect(api.updateRecord).toHaveBeenCalledWith('issue-1', { record_type: 'issue', status: 'in_progress', expected_version: 1 }))
    await waitFor(() => expect(api.getIssueBoard).toHaveBeenLastCalledWith({ status: 'pending', severity: 'high' }))
    fireEvent.click(screen.getByRole('button', { name: '清除问题状态分布筛选' }))
    await waitFor(() => expect(api.getIssueBoard).toHaveBeenLastCalledWith({ status: '', severity: 'high' }))
    fireEvent.click(screen.getByRole('button', { name: '清除问题严重程度筛选' }))
    await waitFor(() => expect(api.getIssueBoard).toHaveBeenLastCalledWith({ status: '', severity: '' }))
    fireEvent.click(screen.getByRole('button', { name: '问题严重程度测试数据项' }))
    fireEvent.click(screen.getByRole('button', { name: '清除问题严重程度筛选' }))
    await waitFor(() => expect(api.getIssueBoard).toHaveBeenLastCalledWith({ status: '', severity: '' }))
  })

  it('问题筛选空结果仍可清除，迟到的旧响应不能覆盖最新结果', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '待办与问题' }))
    fireEvent.click(screen.getByRole('tab', { name: '正式待办与问题' }))
    await screen.findByText('地砖破裂')
    const initial = await vi.mocked(api.getIssueBoard).mock.results.at(-1)!.value
    let resolveOld!: (value: api.IssueBoardResponse) => void
    vi.mocked(api.getIssueBoard).mockImplementationOnce(() => new Promise((resolve) => { resolveOld = resolve }))
    fireEvent.click(screen.getByRole('button', { name: '问题状态分布测试数据项' }))
    const empty = { total: 0, columns: initial.columns.map((column: api.IssueBoardResponse['columns'][number]) => ({ ...column, items: [] })), analytics: { status_distribution: [], space_distribution: [], severity_distribution: [] } }
    vi.mocked(api.getIssueBoard).mockResolvedValueOnce(empty)
    fireEvent.click(screen.getByRole('button', { name: '问题严重程度测试数据项' }))
    await waitFor(() => expect(screen.queryByText('地砖破裂')).toBeNull())
    await act(async () => resolveOld(initial))
    expect(screen.queryByText('地砖破裂')).toBeNull()
    expect(screen.getByRole('button', { name: '清除问题严重程度筛选' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '清除问题严重程度筛选' }))
    await waitFor(() => expect(api.getIssueBoard).toHaveBeenLastCalledWith({ status: 'pending', severity: '' }))
    expect(await screen.findByText('地砖破裂')).toBeTruthy()
  })

  it('月份与类型组合使用已应用条件，手动日期替换并可独立清除', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    await screen.findByText('现场查看')
    fireEvent.click(screen.getByRole('button', { name: '筛选' }))
    fireEvent.change(screen.getByLabelText('关键词'), { target: { value: '草稿' } })
    fireEvent.change(screen.getByLabelText('记录类型'), { target: { value: 'ledger' } })
    fireEvent.change(screen.getByLabelText('开始日期'), { target: { value: '2025-01-01' } })
    expect(screen.queryByRole('button', { name: '清除记录时间趋势筛选' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: '记录时间趋势测试数据项' }))
    await waitFor(() => expect(api.getTimeline).toHaveBeenLastCalledWith(expect.objectContaining({ q: '', record_type: '', date_from: '2026-06-01', date_to: '2026-06-30' })))
    fireEvent.click(screen.getByRole('button', { name: '记录类型分布测试数据项' }))
    await waitFor(() => expect(api.getTimeline).toHaveBeenLastCalledWith(expect.objectContaining({ q: '', record_type: 'issue', date_from: '2026-06-01', date_to: '2026-06-30' })))
    fireEvent.change(screen.getByLabelText('开始日期'), { target: { value: '2024-02-02' } })
    fireEvent.change(screen.getByLabelText('结束日期'), { target: { value: '2024-02-29' } })
    expect(screen.getByRole('button', { name: '清除记录时间趋势筛选' })).toBeTruthy()
    fireEvent.click(within(document.querySelector('.workspace-content') as HTMLElement).getByRole('button', { name: '搜索' }))
    await waitFor(() => expect(api.getTimeline).toHaveBeenLastCalledWith(expect.objectContaining({ q: '草稿', record_type: 'issue', date_from: '2024-02-02', date_to: '2024-02-29' })))
    expect(screen.getByRole('heading', { name: '记录时间趋势' }).closest('figure')!.querySelector('[data-selected-key]')?.getAttribute('data-selected-key')).toBe('')
    fireEvent.click(screen.getByRole('button', { name: '清除记录时间趋势筛选' }))
    await waitFor(() => expect(api.getTimeline).toHaveBeenLastCalledWith(expect.objectContaining({ q: '草稿', record_type: 'issue', date_from: '', date_to: '' })))
  })

  it('时间线应用月份后恢复首批十条，旧请求不能覆盖新结果', async () => {
    const many = { total: 12, groups: [{ date_key: '2026-06', label: '2026年6月', items: Array.from({ length: 12 }, (_, index) => ({ record: { ...record, id: `batch-${index}`, title: `批次记录${index + 1}` }, related_records: [] })) }], analytics }
    vi.mocked(api.getTimeline).mockResolvedValue(many)
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    await screen.findByText('批次记录10')
    fireEvent.click(screen.getByRole('button', { name: '查看更多' }))
    expect(screen.getByText('批次记录12')).toBeTruthy()
    let resolveOld!: (value: api.TimelineResponse) => void
    vi.mocked(api.getTimeline).mockImplementationOnce(() => new Promise((resolve) => { resolveOld = resolve }))
    fireEvent.click(screen.getByRole('button', { name: '记录时间趋势测试数据项' }))
    expect(screen.queryByText('批次记录12')).toBeNull()
    vi.mocked(api.getTimeline).mockResolvedValueOnce({ total: 0, groups: [], analytics: { ...analytics, total: 0 } })
    fireEvent.click(screen.getByRole('button', { name: '记录类型分布测试数据项' }))
    await waitFor(() => expect(screen.queryByText('批次记录1')).toBeNull())
    await act(async () => resolveOld(many))
    expect(screen.queryByText('批次记录1')).toBeNull()
    expect(screen.getByRole('button', { name: '清除记录时间趋势筛选' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '清除记录时间趋势筛选' }))
    await waitFor(() => expect(api.getTimeline).toHaveBeenLastCalledWith(expect.objectContaining({ record_type: 'issue', date_from: '', date_to: '' })))
  })

  it('无需加载更多即可回顶，减少动态效果时直接定位页面零点', async () => {
    const scrollYSpy = vi.spyOn(window, 'scrollY', 'get').mockReturnValue(321)
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    vi.stubGlobal('matchMedia', vi.fn((media: string) => ({ matches: media.includes('prefers-reduced-motion'), media, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: '回到顶部' }))
    expect(scrollTo).toHaveBeenCalledWith({ top: 0, left: 0, behavior: 'instant' })
    scrollYSpy.mockReturnValue(320)
    fireEvent.scroll(window)
    expect(screen.queryByRole('button', { name: '回到顶部' })).toBeNull()
    scrollYSpy.mockRestore(); scrollTo.mockRestore()
  })

  it('概览阶段分布同时展示图表和阶段明细', async () => {
    vi.mocked(api.getOverview).mockResolvedValueOnce({
      as_of_date: '2026-07-01', horizon_date: '2026-07-08',
      summary: { open_issue_count: 0, open_research_count: 0, overdue_count: 0, upcoming_count: 0 },
      open_issues: [], open_research: [], overdue: [], upcoming: [], recent_records: [],
      stage_distribution: [
        { key: 'demolition', label: '拆改', value: 2 },
        { key: 'tiling', label: '瓦工', value: 1 },
      ],
    })
    const { container } = render(<CoreViews><p>录入</p></CoreViews>)

    expect(await screen.findByRole('heading', { name: '阶段明细' })).toBeTruthy()
    expect(container.querySelector('.overview-stage-panel')).toBeTruthy()
    expect(screen.getByText('共 3 项')).toBeTruthy()
    expect(screen.getByText('66.7%')).toBeTruthy()
    expect(screen.getByText('33.3%')).toBeTruthy()
  })

  it('使用分组侧栏导航并可展开移动端导航', async () => {
    const { container } = render(<CoreViews><p>录入工作台</p></CoreViews>)
    expect(screen.getByRole('heading', { name: '日常记录' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: '查看与回顾' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: '辅助工具' })).toBeTruthy()
    const menu = screen.getByRole('button', { name: '打开导航' })
    expect(menu.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(menu)
    expect(menu.getAttribute('aria-expanded')).toBe('true')
    expect(container.querySelector('.workspace-sidebar.is-open')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '关闭导航' }))
    expect(menu.getAttribute('aria-expanded')).toBe('false')
  })

  it('时间趋势使用折线图，类型构成使用环形图', async () => {
    const { container } = render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    await screen.findByRole('heading', { name: '装修时间线' })
    expect(container.querySelector('[data-chart-kind="line"]')).toBeTruthy()
    expect(container.querySelector('[data-chart-kind="donut"]')).toBeTruthy()
  })

  it('在录入与时间线之间导航，并能打开可追溯详情', async () => {
    render(<CoreViews><p>录入工作台</p></CoreViews>)
    expect(await screen.findByText('装修概览')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '随手记与整理' }))
    expect(screen.getByText('录入工作台')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    expect(await screen.findByText('装修时间线')).toBeTruthy()
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))

    expect(await screen.findByRole('heading', { name: '记录详情' })).toBeTruthy()
    expect(screen.getByText('来源与附件')).toBeTruthy()
    expect(api.getSource).toHaveBeenCalledWith('source-1')
  })

  it('记录详情统一展示相关记录标题', async () => {
    const procurement = { ...record, id: 'procurement-1', record_type: 'procurement', title: '花砖采购' }
    vi.mocked(api.listRelations).mockResolvedValue([{
      id: 'relation-1', from_record_id: record.id, to_record_id: procurement.id, relation_type: 'relates_to',
    }])
    vi.mocked(api.getRecord).mockImplementation(async (id) => id === procurement.id ? procurement : record)

    render(<CoreViews><p>录入工作台</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))

    expect(await screen.findByText('花砖采购')).toBeTruthy()
    expect(screen.getByRole('heading', { name: '相关记录' })).toBeTruthy()
  })

  it('关闭详情时先进入退出状态，动画结束后再卸载', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))
    const detail = await screen.findByLabelText('记录详情')

    fireEvent.click(within(detail).getByRole('button', { name: '关闭详情' }))
    expect(detail.getAttribute('data-state')).toBe('closing')
    expect(detail.classList.contains('is-closing')).toBe(true)
    expect(screen.getByLabelText('记录详情')).toBe(detail)

    await waitFor(() => expect(screen.queryByLabelText('记录详情')).toBeNull())
  })

  it('账本明确展示付款、退款、收入和净支出', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))

    expect(await screen.findByText('¥500.00')).toBeTruthy()
    expect(screen.getByText('¥400.00')).toBeTruthy()
    expect(screen.getByText('¥100.00')).toBeTruthy()
    expect(screen.getAllByText(/付款总额/).length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText(/净支出/).length).toBeGreaterThanOrEqual(1)
    expect(screen.queryByText(/待付/)).toBeNull()
    expect(api.getLedgerSummary).toHaveBeenLastCalledWith()
    expect(screen.queryByLabelText('开始日期')).toBeNull()
    expect(within(document.querySelector('.workspace-content') as HTMLElement).queryByRole('button', { name: '搜索' })).toBeNull()
    const help = screen.getByText('净支出怎么算？')
    fireEvent.click(help)
    expect(help.parentElement?.hasAttribute('open')).toBe(true)
  })

  it('查账按识别范围展示账本金额，并能打开对应流水', async () => {
    const payment: ProjectionRecord = {
      ...record, id: 'lookup-payment', record_type: 'ledger', title: '购买厨房灯带', ledger_kind: 'payment',
      status: 'paid', direction: 'expense', amount_minor: 78400, vendor: { id: 'vendor-lights', name: '灯具店' },
    }
    vi.mocked(api.getRecord).mockResolvedValueOnce(payment)
    vi.mocked(api.queryLedger).mockReset().mockResolvedValueOnce({
      metric: 'expense', sort: 'date_desc', limit: null, matched_count: 1, scope: {
        date_from: '2026-06-01', date_to: '2026-06-30', vendor_name: '灯具店',
        space_name: '厨房', stage_name: '安装', keyword: '灯带',
        amount_min_minor: null, amount_max_minor: null,
      }, totals: { expense_minor: 78400, refund_minor: 6400, income_minor: 1000, net_expense_minor: 71000 },
      ledger_entries: [payment],
    })

    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))
    expect(screen.queryByRole('textbox', { name: '账本问题' })).toBeNull()
    expect(api.queryLedger).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: '查账' }))
    const input = screen.getByRole('textbox', { name: '账本问题' }) as HTMLInputElement
    expect(document.activeElement).toBe(input)
    fireEvent.change(input, { target: { value: ' 上个月灯具店厨房装灯带付了多少钱？ ' } })
    fireEvent.click(screen.getByRole('button', { name: '查询' }))
    expect(api.queryLedger).toHaveBeenCalledWith('上个月灯具店厨房装灯带付了多少钱？', expect.any(AbortSignal))

    const panel = within(screen.getByRole('region', { name: '查账' }))
    expect(await panel.findByText(/2026年6月1日至2026年6月30日 · 交易对象 灯具店 · 空间 厨房 · 装修阶段 安装 · 标题含 灯带/)).toBeTruthy()
    expect(panel.getAllByRole('term').map(term => term.textContent)).toEqual(['净支出', '付款总额'])
    expect(panel.getAllByRole('definition').map(definition => definition.textContent)).toEqual(['¥710.00', '¥784.00'])
    const details = within(panel.getByRole('region', { name: '付款流水' }))
    expect(details.getByText(/付款给 灯具店/)).toBeTruthy()

    fireEvent.click(details.getByRole('button', { name: /购买厨房灯带/ }))
    expect(await screen.findByRole('dialog', { name: '记录详情' })).toBeTruthy()
    expect(api.getRecord).toHaveBeenLastCalledWith('lookup-payment')
  })

  it('查账展示金额范围、排序和前N笔提示', async () => {
    const payment: ProjectionRecord = {
      ...record, id: 'lookup-small-payment', record_type: 'ledger', title: '购买一颗螺丝',
      ledger_kind: 'payment', status: 'paid', direction: 'expense', amount_minor: 1999,
    }
    vi.mocked(api.queryLedger).mockReset().mockResolvedValueOnce({
      metric: 'all', sort: 'amount_desc', limit: 2, matched_count: 5,
      scope: {
        date_from: null, date_to: null, vendor_name: null, space_name: null,
        stage_name: null, keyword: null, amount_min_minor: null, amount_max_minor: 1999,
      },
      totals: { expense_minor: 1999, refund_minor: 0, income_minor: 0, net_expense_minor: 1999 },
      ledger_entries: [payment],
    })

    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))
    fireEvent.click(screen.getByRole('button', { name: '查账' }))
    const panel = within(screen.getByRole('region', { name: '查账' }))
    fireEvent.change(panel.getByRole('textbox', { name: '账本问题' }), {
      target: { value: '所有账单中低于20元的账单有哪些' },
    })
    fireEvent.click(panel.getByRole('button', { name: '查询' }))

    expect(await panel.findByText('查询范围 · 金额 ≤ ¥19.99')).toBeTruthy()
    expect(panel.getByText('结果顺序 · 金额从高到低 · 取前 2 笔')).toBeTruthy()
    expect(panel.getByRole('heading', { name: '流水明细 · 显示前 1 笔，共 5 笔' })).toBeTruthy()
  })

  it.each([
    ['2026年6月18日账目', '2026-06-18', '2026-06-18', '2026年6月18日'],
    ['总账', null, null, '全部装修账目'],
  ])('查账用净支出和流水构成说明%s', async (question, from, to, scope) => {
    const refund: ProjectionRecord = {
      ...record, id: 'lookup-refund', record_type: 'ledger', title: '退还橱柜定金', ledger_kind: 'refund',
      status: 'posted', direction: 'refund', occurred_date: '2026-06-18', amount_minor: 12000,
      vendor: { id: 'vendor-cabinets', name: '橱柜店' },
    }
    vi.mocked(api.queryLedger).mockReset().mockResolvedValueOnce({
      metric: 'all', sort: 'date_desc', limit: null, matched_count: 1, scope: {
        date_from: from, date_to: to, vendor_name: null, space_name: null,
        stage_name: null, keyword: null, amount_min_minor: null, amount_max_minor: null,
      },
      totals: { expense_minor: 0, refund_minor: 12000, income_minor: 0, net_expense_minor: -12000 },
      ledger_entries: [refund],
    })

    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))
    fireEvent.click(screen.getByRole('button', { name: '查账' }))
    const panel = within(screen.getByRole('region', { name: '查账' }))
    fireEvent.change(panel.getByRole('textbox', { name: '账本问题' }), { target: { value: question } })
    fireEvent.click(panel.getByRole('button', { name: '查询' }))

    expect(await panel.findByText(`查询范围 · ${scope}`)).toBeTruthy()
    expect(panel.getAllByRole('term').map(term => term.textContent)).toEqual(['净支出', '付款总额', '退款总额', '收入总额'])
    expect(panel.getAllByRole('definition')[0].textContent).toBe('-¥120.00')
    const details = within(panel.getByRole('region', { name: '流水明细' }))
    expect(details.getByRole('button', { name: /退款.*退还橱柜定金/ })).toBeTruthy()
    expect(details.getByText(/交易对象 橱柜店/)).toBeTruthy()
  })

  it('查账忽略迟到的旧问题结果，失败时保留问题，刷新账本后清除旧金额', async () => {
    let finishFirst!: (result: LedgerQueryResponse) => void
    const empty: LedgerQueryResponse = {
      metric: 'all', sort: 'date_desc', limit: null, matched_count: 0, scope: {
        date_from: null, date_to: null, vendor_name: null, space_name: null,
        stage_name: null, keyword: null, amount_min_minor: null, amount_max_minor: null,
      },
      totals: { expense_minor: 0, refund_minor: 0, income_minor: 0, net_expense_minor: 0 }, ledger_entries: [],
    }
    vi.mocked(api.queryLedger).mockReset()
      .mockImplementationOnce(() => new Promise(resolve => { finishFirst = resolve }))
      .mockRejectedValueOnce(new Error('找不到这家交易对象，请确认名称。'))
      .mockResolvedValueOnce(empty)

    render(<CoreViews><p>录入</p></CoreViews>)
    const ledger = screen.getByRole('button', { name: '账本' })
    fireEvent.click(ledger)
    fireEvent.click(screen.getByRole('button', { name: '查账' }))
    const panel = within(screen.getByRole('region', { name: '查账' }))
    const input = panel.getByRole('textbox', { name: '账本问题' }) as HTMLInputElement
    fireEvent.change(input, { target: { value: '一共收了多少？' } })
    fireEvent.click(panel.getByRole('button', { name: '查询' }))
    const [, firstSignal] = vi.mocked(api.queryLedger).mock.calls[0]
    expect(panel.getByRole('status').textContent).toBe('正在查询账本。')

    fireEvent.change(input, { target: { value: '查账本流水' } })
    expect(firstSignal.aborted).toBe(true)
    fireEvent.click(panel.getByRole('button', { name: '查询' }))
    expect((await panel.findByRole('alert')).textContent).toBe('找不到这家交易对象，请确认名称。')
    expect(input.value).toBe('查账本流水')
    await act(async () => finishFirst(empty))
    expect(panel.queryByText('付款总额')).toBeNull()

    fireEvent.click(panel.getByRole('button', { name: '查询' }))
    expect(await panel.findByText('此范围内没有匹配的流水。')).toBeTruthy()
    expect(panel.getByText('查询范围 · 全部装修账目')).toBeTruthy()
    expect(panel.getByText('净支出')).toBeTruthy()
    fireEvent.click(ledger)
    expect(panel.queryByText('净支出')).toBeNull()
    expect(input.value).toBe('查账本流水')
  })

  it('账本同时展示可操作明细与服务端每月净支出趋势', async () => {
    vi.mocked(api.getLedgerSummary).mockResolvedValueOnce({
      totals: { expense_minor: 90000, refund_minor: 10000, income_minor: 5000, net_expense_minor: 75000 },
      ledger_entries: [{ ...record, id: 'ledger-trend', record_type: 'ledger', title: '可查看的账目明细', ledger_kind: 'payment', direction: 'expense', status: 'paid', amount_minor: 90000 }],
      analytics: {
        money_trend: [
          { key: '2026-05', label: '2026年5月', expense_minor: 50000, refund_minor: 10000, income_minor: 0 },
          { key: '2026-06', label: '2026年6月', expense_minor: 40000, refund_minor: 0, income_minor: 5000 },
        ],
        payment_composition: [], vendor_distribution: [],
      },
    })
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))

    expect(await screen.findByRole('heading', { name: '每月净支出趋势' })).toBeTruthy()
    expect(screen.getByText(/2026年5月400元/)).toBeTruthy()
    expect(screen.getByText(/2026年6月350元/)).toBeTruthy()
    expect(screen.getByText('可查看的账目明细')).toBeTruthy()
    expect(screen.getByRole('heading', { name: '账目明细' })).toBeTruthy()
    expect(screen.queryByRole('heading', { name: '资金流水' })).toBeNull()
    const ledgerGrid = screen.getByRole('heading', { name: '账目明细' }).closest('.chart-grid')!
    expect(ledgerGrid).toBeTruthy()
    expect(within(ledgerGrid as HTMLElement).getAllByRole('heading').map(item => item.textContent)).toEqual(['账目明细', '资金构成', '主要支出金额', '每月净支出趋势'])
    fireEvent.click(screen.getByRole('button', { name: /可查看的账目明细/ }))
    expect(await screen.findByLabelText('记录详情')).toBeTruthy()
    expect(api.getRecord).toHaveBeenLastCalledWith('ledger-trend')
  })

  it('主要商家超过八项后启用共享图表纵向滚动参数', async () => {
    vi.mocked(api.getLedgerSummary).mockResolvedValueOnce({
      totals: { expense_minor: 90000, refund_minor: 0, income_minor: 0, net_expense_minor: 90000 },
      ledger_entries: [{ ...record, id: 'ledger-vendor', record_type: 'ledger', ledger_kind: 'payment', direction: 'expense', status: 'paid', amount_minor: 90000 }],
      analytics: {
        money_trend: [], payment_composition: [],
        vendor_distribution: Array.from({ length: 9 }, (_, index) => ({ key: `商家${index + 1}`, label: `商家${index + 1}`, value: 10000 })),
      },
    })
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))

    const chart = (await screen.findByRole('heading', { name: '主要支出金额' })).closest('figure')!
    expect(chart.getAttribute('data-scroll-content-height')).toBe('378')
    expect(chart.getAttribute('data-scroll-max-height')).toBe('360')
  })

  it('账目明细在标题前标记退款，保留完整标题供悬停及详情查看', async () => {
    const title = '购买吊灯和灯罩后退回其中一笔需要在账本查看的长标题'
    const refund: ProjectionRecord = {
      ...record, id: 'ledger-refund-label', record_type: 'ledger', ledger_kind: 'refund',
      direction: 'refund', status: 'posted', title: `${title}（退款）`, amount_minor: 28439,
    }
    vi.mocked(api.getRecord).mockResolvedValueOnce(refund)
    vi.mocked(api.getLedgerSummary).mockResolvedValueOnce({
      totals: { expense_minor: 0, refund_minor: 28439, income_minor: 0, net_expense_minor: -28439 },
      ledger_entries: [refund], analytics: { money_trend: [], payment_composition: [], vendor_distribution: [] },
    })
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))

    const list = await screen.findByRole('region', { name: '账目明细列表' })
    const row = within(list).getByRole('button', { name: /^退款.*购买吊灯/ })
    const fullTitle = within(row).getByText(title)
    expect(fullTitle.getAttribute('title')).toBe(title)
    expect(within(row).getAllByText('退款')).toHaveLength(1)
    expect(within(row).getByText('¥284.39')).toBeTruthy()
    expect(within(row).queryByText(refund.title)).toBeNull()

    fireEvent.click(row)
    const detail = await screen.findByRole('dialog', { name: '记录详情' })
    expect(await within(detail).findByRole('heading', { name: refund.title })).toBeTruthy()
  })

  it('账本完整明细栏可渲染并打开长列表中的记录', async () => {
    const ledgerEntries = Array.from({ length: 24 }, (_, index) => ({
      ...record,
      id: `ledger-long-${index + 1}`,
      record_type: 'ledger',
      ledger_kind: 'payment',
      direction: 'expense' as const,
      status: 'paid',
      title: index === 23
        ? '超长标题的第二十四条装修付款记录用于验证卡片换行和排版'
        : `装修付款记录 ${index + 1}`,
      amount_minor: 10000,
    }))
    vi.mocked(api.getLedgerSummary).mockResolvedValueOnce({
      totals: { expense_minor: 240000, refund_minor: 0, income_minor: 0, net_expense_minor: 240000 },
      ledger_entries: ledgerEntries,
      analytics: {
        money_trend: [],
        payment_composition: [{ key: 'expense', label: '付款', value: 240000 }],
        vendor_distribution: [],
      },
    })

    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))
    fireEvent.click(await screen.findByRole('button', { name: /付款总额/ }))

    const dialog = await screen.findByRole('dialog', { name: '付款总额' })
    const records = dialog.querySelectorAll('.ledger-detail-record')
    expect(records).toHaveLength(24)
    const lastRecord = within(dialog).getByRole('button', { name: /超长标题的第二十四条/ })
    expect(lastRecord.textContent).toContain('验证卡片换行和排版')
    fireEvent.click(lastRecord)
    await waitFor(() => expect(api.getRecord).toHaveBeenCalledWith('ledger-long-24'))
  })

  it('时间线按十条分批展示并可继续加载和回到顶部', async () => {
    const records = Array.from({ length: 12 }, (_, index) => ({
      ...record,
      id: `event-${index + 1}`,
      title: `时间线记录 ${index + 1}`,
    }))
    vi.mocked(api.getTimeline).mockResolvedValueOnce({
      total: 12,
      groups: [{
        date_key: '2026-06', label: '2026年6月',
        items: records.map((item) => ({ record: item, related_records: [] })),
      }],
      analytics: { ...analytics, total: 12 },
    })
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))

    expect(await screen.findByText('时间线记录 10')).toBeTruthy()
    expect(screen.queryByText('时间线记录 11')).toBeNull()
    expect(screen.getByText('时间线记录 1').closest('.timeline-motion-item')?.getAttribute('data-motion-index')).toBe('0')
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    const scrollYSpy = vi.spyOn(window, 'scrollY', 'get').mockReturnValue(500)
    fireEvent.click(screen.getByRole('button', { name: '查看更多' }))
    expect(await screen.findByText('时间线记录 12')).toBeTruthy()
    expect(screen.getByText('时间线记录 11').closest('.timeline-motion-item')?.getAttribute('data-motion-index')).toBe('10')
    expect(screen.queryByRole('button', { name: '查看更多' })).toBeNull()
    fireEvent.scroll(window)
    const backToTop = await screen.findByRole('button', { name: '回到顶部' })
    fireEvent.click(backToTop)
    expect(scrollTo).toHaveBeenCalledWith({ top: 0, left: 0, behavior: 'smooth' })
    scrollYSpy.mockRestore()
    scrollTo.mockRestore()
  })

  it('保存时间线记录后刷新数据但保留已加载批次', async () => {
    const records = Array.from({ length: 12 }, (_, index) => ({
      ...record,
      id: `event-${index + 1}`,
      title: `编辑刷新记录 ${index + 1}`,
    }))
    vi.mocked(api.getTimeline).mockResolvedValue({
      total: 12,
      groups: [{
        date_key: '2026-06', label: '2026年6月',
        items: records.map((item) => ({ record: item, related_records: [] })),
      }],
      analytics: { ...analytics, total: 12 },
    })
    const callsBeforeOpen = vi.mocked(api.getTimeline).mock.calls.length
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    await screen.findByText('编辑刷新记录 10')
    fireEvent.click(screen.getByRole('button', { name: '查看更多' }))
    expect(await screen.findByText('编辑刷新记录 12')).toBeTruthy()

    fireEvent.click(screen.getByText('编辑刷新记录 1').closest('button')!)
    const detail = await screen.findByLabelText('记录详情')
    fireEvent.click(within(detail).getByRole('button', { name: '修改记录' }))
    await waitFor(() => expect(within(detail).getByRole('button', { name: '保存修改' })).toHaveProperty('disabled', false))
    fireEvent.click(within(detail).getByRole('button', { name: '保存修改' }))

    await waitFor(() => expect(vi.mocked(api.getTimeline).mock.calls.length).toBeGreaterThan(callsBeforeOpen + 1))
    expect(screen.getByText('编辑刷新记录 12')).toBeTruthy()
    expect(screen.queryByRole('button', { name: '查看更多' })).toBeNull()
  })

  it('点击记录类型分布后立即筛选时间线，取消后恢复全部记录', async () => {
    const issueRecord = {
      ...record,
      id: 'issue-timeline-1',
      record_type: 'issue',
      title: '筛选后的施工问题',
      status: 'open',
    }
    const allTimeline = {
      total: 1,
      groups: [{ date_key: '2026-06', label: '2026年6月', items: [{ record, related_records: [] }] }],
      analytics: { ...analytics, type_distribution: [{ key: 'issue', label: '施工问题', value: 1 }] },
    }
    const filteredTimeline = {
      total: 1,
      groups: [{ date_key: '2026-06', label: '2026年6月', items: [{ record: issueRecord, related_records: [] }] }],
      analytics: { ...analytics, type_distribution: [{ key: 'issue', label: '施工问题', value: 1 }] },
    }
    vi.mocked(api.getTimeline)
      .mockResolvedValueOnce(allTimeline)
      .mockResolvedValueOnce(filteredTimeline)
      .mockResolvedValueOnce(allTimeline)

    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))

    expect(await screen.findByText('现场查看')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '记录类型分布测试数据项' }))

    expect(await screen.findByText('筛选后的施工问题')).toBeTruthy()
    expect(screen.queryByText('现场查看')).toBeNull()
    await waitFor(() => expect(api.getTimeline).toHaveBeenLastCalledWith(expect.objectContaining({ record_type: 'issue' })))

    fireEvent.click(screen.getByRole('button', { name: '清除记录类型分布筛选' }))
    expect(await screen.findByText('现场查看')).toBeTruthy()
    expect(screen.queryByText('筛选后的施工问题')).toBeNull()
    await waitFor(() => expect(api.getTimeline).toHaveBeenLastCalledWith(expect.objectContaining({ record_type: '' })))
  })

  it('账本统计卡片悬停预览并可进入完整明细', async () => {
    const domRect = (left: number, top: number, width: number, height: number) => ({
      left, top, right: left + width, bottom: top + height, width, height, x: left, y: top,
      toJSON: () => ({}),
    } as DOMRect)
    const rectSpy = vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
      if (this.classList.contains('ledger-detail-preview')) return domRect(0, 0, 300, 200)
      if (this.textContent?.includes('付款总额')) return domRect(100, 100, 200, 80)
      if (this.textContent?.includes('退款总额')) return domRect(650, 700, 200, 60)
      return domRect(0, 0, 0, 0)
    })
    const ledger = {
      ...record, id: 'ledger-1', record_type: 'ledger', ledger_kind: 'payment', title: '瓷砖付款', status: 'paid',
      direction: 'expense' as const, amount_minor: 50000, vendor: { id: 'vendor-1', name: '砖世界' },
    }
    vi.mocked(api.getLedgerSummary).mockResolvedValueOnce({
      totals: {
        expense_minor: 50000, refund_minor: 0, income_minor: 0, net_expense_minor: 50000,
      },
      ledger_entries: [ledger],
      analytics: {
        money_trend: [],
        payment_composition: [{ key: 'expense', label: '付款', value: 50000 }, { key: 'refund', label: '退款', value: 0 }, { key: 'income', label: '收入', value: 0 }],
        vendor_distribution: [{ key: '砖世界', label: '砖世界', value: 50000 }],
      },
    })
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))

    const paymentCard = await screen.findByRole('button', { name: /付款总额/ })
    fireEvent.mouseEnter(paymentCard)
    const preview = await screen.findByLabelText('付款总额明细预览')
    expect(within(preview).getByText('共 1 条记录')).toBeTruthy()
    expect(within(preview).getByText('瓷砖付款')).toBeTruthy()
    expect(preview.parentElement).toBe(document.body)
    expect(preview.getAttribute('data-placement')).toBe('bottom-start')
    expect(preview.getAttribute('style')).toContain('--preview-left: 100px')
    expect(preview.getAttribute('style')).toContain('--preview-top: 188px')

    fireEvent.mouseEnter(screen.getByText('退款总额').closest('button')!)
    const flippedPreview = await screen.findByLabelText('退款总额明细预览')
    expect(flippedPreview.getAttribute('data-placement')).toBe('top-start')
    expect(flippedPreview.getAttribute('style')).toContain('--preview-top: 492px')

    fireEvent.mouseEnter(paymentCard)
    const returnedPreview = await screen.findByLabelText('付款总额明细预览')
    fireEvent.click(within(returnedPreview).getByRole('button', { name: '查看全部明细' }))
    const dialog = await screen.findByRole('dialog', { name: '付款总额' })
    expect(dialog.parentElement).toBe(document.body)
    expect(screen.getByRole('button', { name: '点击遮罩关闭明细' }).parentElement).toBe(document.body)
    expect(within(dialog).getByText('1 条记录')).toBeTruthy()
    const ledgerRecordButton = within(dialog).getByRole('button', { name: /瓷砖付款/ })
    ledgerRecordButton.focus()
    fireEvent.click(ledgerRecordButton)
    await waitFor(() => expect(api.getRecord).toHaveBeenCalledWith('ledger-1'))
    fireEvent.click(await screen.findByRole('button', { name: '关闭详情' }))
    expect(await screen.findByRole('dialog', { name: '付款总额' })).toBeTruthy()
    await waitFor(() => expect(document.activeElement).toBe(ledgerRecordButton))
    rectSpy.mockRestore()
  })

  it('从收入完整明细进入编辑后所有单选和多选下拉均显示在顶层', async () => {
    const income = {
      ...record,
      id: 'income-1',
      record_type: 'ledger',
      ledger_kind: 'income',
      direction: 'income' as const,
      status: 'posted',
      title: '装修补贴到账',
      amount_minor: 80000,
      vendor_id: 'vendor-1',
      vendor: { id: 'vendor-1', name: '补贴发放方' },
    }
    const related = {
      ...record,
      id: 'event-related',
      title: '补贴申请完成',
      created_at: '2026-06-30T18:00:00+00:00',
    }
    vi.mocked(api.getLedgerSummary).mockResolvedValueOnce({
      totals: { expense_minor: 0, refund_minor: 0, income_minor: 80000, net_expense_minor: -80000 },
      ledger_entries: [income],
      analytics: {
        money_trend: [],
        payment_composition: [{ key: 'income', label: '收入', value: 80000 }],
        vendor_distribution: [],
      },
    })
    vi.mocked(api.getRecord).mockImplementation(async (id) => id === income.id ? income : related)
    vi.mocked(api.listRecords).mockResolvedValue([income, related])
    vi.mocked(api.listSpaces).mockResolvedValue([{ id: 'room-1', name: '整套房屋', kind: 'house', parent_id: null }])
    vi.mocked(api.listEntities).mockImplementation(async (type) => ({
      materials: [{ id: 'material-1', name: '补贴材料' }],
      vendors: [{ id: 'vendor-1', name: '补贴发放方' }],
      participants: [{ id: 'person-1', name: '经办人' }],
      stages: [{ id: 'stage-1', name: '竣工' }],
    }[type] ?? []))

    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))
    fireEvent.click(await screen.findByRole('button', { name: /收入总额/ }))
    const ledgerDialog = await screen.findByRole('dialog', { name: '收入总额' })
    fireEvent.click(within(ledgerDialog).getByRole('button', { name: /装修补贴到账/ }))

    const detail = await screen.findByLabelText('记录详情')
    expect(detail.classList.contains('record-detail-panel')).toBe(true)
    expect(document.querySelector('.ledger-detail-panel')?.classList.contains('is-obscured')).toBe(true)
    fireEvent.click(within(detail).getByRole('button', { name: '修改记录' }))
    await within(detail).findByLabelText('标题')

    const openSingleSelect = (label: string, option: string) => {
      fireEvent.click(within(detail).getByRole('combobox', { name: name => name.startsWith(`${label}：`) }))
      const menu = screen.getByRole('listbox')
      expect(menu.closest('.dropdown-portal')?.parentElement).toBe(document.body)
      expect(within(menu).getByRole('option', { name: option })).toBeTruthy()
    }

    openSingleSelect('状态', '已入账')
    openSingleSelect('账目类型', '收入')
    fireEvent.click(within(detail).getByRole('button', { name: /更多信息与关联/ }))
    openSingleSelect('装修阶段', '竣工')
    openSingleSelect('交易对象（商家）', '补贴发放方')

    for (const [groupName, optionName] of [
      ['空间', '整套房屋'],
      ['材料', '补贴材料'],
      ['参与者', '经办人'],
      ['关联记录（可选）', '事件 · 补贴申请完成'],
    ]) {
      const group = within(detail).getByRole('group', { name: groupName })
      fireEvent.click(within(group).getByRole('button'))
      const menu = screen.getByRole('listbox')
      expect(menu.closest('.dropdown-portal')?.parentElement).toBe(document.body)
      expect(screen.getByLabelText(optionName)).toBeTruthy()
    }
    expect(screen.getByText('2026-07-01').classList.contains('multi-select-option__meta')).toBe(true)
    expect(within(detail).queryByText('2026-07-01')).toBeNull()
  })

  it('账本图表悬停展示对应摘要且点击打开完整明细', async () => {
    const ledger = {
      ...record, id: 'ledger-1', record_type: 'ledger', ledger_kind: 'payment', title: '商家付款', status: 'paid',
      direction: 'expense' as const, amount_minor: 50000, vendor: { id: 'vendor-1', name: '砖世界' },
    }
    vi.mocked(api.getLedgerSummary).mockResolvedValueOnce({
      totals: {
        expense_minor: 50000, refund_minor: 0, income_minor: 0, net_expense_minor: 50000,
      },
      ledger_entries: [ledger],
      analytics: {
        money_trend: [], payment_composition: [{ key: 'expense', label: '付款', value: 50000 }, { key: 'refund', label: '退款', value: 0 }, { key: 'income', label: '收入', value: 0 }],
        vendor_distribution: [{ key: '砖世界', label: '砖世界', value: 50000 }],
      },
    })
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))

    const vendorBar = await screen.findByRole('button', { name: '主要支出金额测试数据项' })
    expect(screen.queryByText('点击图形查看明细记录')).toBeNull()
    fireEvent.mouseEnter(vendorBar)
    const preview = await screen.findByLabelText('砖世界明细预览')
    expect(within(preview).getByText('占比：100.0%')).toBeTruthy()
    expect(within(preview).getByText('商家付款')).toBeTruthy()
    for (const deltaY of [-120, 120]) {
      expect(fireEvent.wheel(preview, { deltaY, cancelable: true })).toBe(false)
    }
    fireEvent.click(vendorBar)
    expect(await screen.findByRole('dialog', { name: '砖世界' })).toBeTruthy()
  })

  it('移动端点击统计卡片直接打开底部明细而不显示 hover 预览', async () => {
    vi.stubGlobal('matchMedia', vi.fn((media: string) => ({ matches: media.includes('hover: none'), media, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
    const ledger = {
      ...record, id: 'ledger-mobile', record_type: 'ledger', ledger_kind: 'payment', title: '移动端付款', status: 'paid',
      direction: 'expense' as const, amount_minor: 50000, vendor: { id: 'vendor-1', name: '砖世界' },
    }
    vi.mocked(api.getLedgerSummary).mockResolvedValueOnce({
      totals: {
        expense_minor: 50000, refund_minor: 0, income_minor: 0, net_expense_minor: 50000,
      },
      ledger_entries: [ledger],
      analytics: {
        money_trend: [], payment_composition: [{ key: 'expense', label: '付款', value: 50000 }, { key: 'refund', label: '退款', value: 0 }, { key: 'income', label: '收入', value: 0 }],
        vendor_distribution: [{ key: '砖世界', label: '砖世界', value: 50000 }],
      },
    })
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '账本' }))
    const card = await screen.findByRole('button', { name: /^净支出/ })
    fireEvent.mouseEnter(card)
    expect(screen.queryByLabelText('净支出明细预览')).toBeNull()
    fireEvent.click(card)
    expect((await screen.findByRole('dialog', { name: '净支出' })).className).toContain('ledger-detail-panel')
    fireEvent.click(screen.getByRole('button', { name: '关闭明细' }))
    fireEvent.click(screen.getByRole('button', { name: '资金构成测试数据项' }))
    expect(await screen.findByRole('dialog', { name: '付款' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '关闭明细' }))
    fireEvent.click(screen.getByRole('button', { name: '主要支出金额测试数据项' }))
    expect(await screen.findByRole('dialog', { name: '砖世界' })).toBeTruthy()
  })

  it('问题状态更新只提交问题记录类型和新状态', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '待办与问题' }))
    fireEvent.click(screen.getByRole('tab', { name: '正式待办与问题' }))
    const statusSelect = await screen.findByLabelText('处理状态')
    expect(document.querySelector('.issue-filter-bar')).toBeNull()
    expect(document.querySelector('.business-page-header h2')?.textContent).toBe('待办与问题')
    fireEvent.change(statusSelect, { target: { value: 'in_progress' } })

    await waitFor(() => expect(api.updateRecord).toHaveBeenCalledWith(
      'issue-1', { record_type: 'issue', status: 'in_progress', expected_version: 1 },
    ))
    const columns = document.querySelectorAll('.issue-column')
    expect(columns).toHaveLength(3)
    columns.forEach((column) => expect(column.querySelector('.issue-column__body')).toBeTruthy())
  })

  it('基础搜索返回正式记录和原始来源', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '搜索' }))
    fireEvent.change(screen.getByPlaceholderText('例如：花砖、主卧、门套'), {
      target: { value: '现场' },
    })
    fireEvent.click(screen.getAllByRole('button', { name: '搜索' }).at(-1)!)

    expect(await screen.findByText('正式记录 · 1')).toBeTruthy()
    expect(screen.getByText('原始来源 · 1')).toBeTruthy()
    expect(api.searchRecords).toHaveBeenCalledWith(expect.objectContaining({ q: '现场' }))
  })

  it('搜索来源使用创建快照摘要并保留来源跳转', async () => {
    const original = '历史待办快照\n录入字段：\n' + JSON.stringify({ record_type: 'issue', title: '历史待办快照', status: 'pending', phenomenon: '核对现场接线', severity: 'medium' })
    vi.mocked(api.searchRecords).mockResolvedValue({ query: '接线', counts: { sources: 1, records: 0, materials: 0, vendors: 0, spaces: 0 }, groups: { sources: [{ id: 'source-1', original_text: original, captured_at: '2026-10-18T00:00:00Z' }], records: [], materials: [], vendors: [], spaces: [] }, limit: 20, offset: 0 })
    const onReview = vi.fn()
    render(<CoreViews onOpenSource={onReview}><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '搜索' }))
    fireEvent.change(screen.getByPlaceholderText('例如：花砖、主卧、门套'), { target: { value: '接线' } })
    fireEvent.click(screen.getAllByRole('button', { name: '搜索' }).at(-1)!)
    expect(await screen.findByText('历史待办快照 核对现场接线')).toBeTruthy()
    expect(document.body.textContent).not.toContain('录入字段')
    fireEvent.click(screen.getByRole('button', { name: '打开原始来源' }))
    expect(onReview).toHaveBeenCalledWith('source-1')
  })

  it('记录分析和AI 运行记录使用中文导航与摘要', async () => {
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '记录分析' }))
    expect(await screen.findByRole('heading', { name: '记录分析' })).toBeTruthy()
    expect(screen.getByText('符合条件的记录')).toBeTruthy()
    const typeTabs = screen.getByRole('tablist', { name: '记录类型' })
    const allTypes = within(typeTabs).getByRole('tab', { name: '全部' })
    const issueType = within(typeTabs).getByRole('tab', { name: '待办与问题' })
    expect(allTypes.getAttribute('aria-selected')).toBe('true')
    fireEvent.keyDown(allTypes, { key: 'End' })
    expect(within(typeTabs).getAllByRole('tab').at(-1)?.getAttribute('aria-selected')).toBe('true')
    fireEvent.click(issueType)
    expect(issueType.getAttribute('aria-selected')).toBe('true')
    expect(typeTabs.style.getPropertyValue('--tab-indicator-left')).not.toBe('')

    fireEvent.click(screen.getByRole('button', { name: 'AI 运行记录' }))
    expect(await screen.findByRole('heading', { name: 'AI 运行记录' })).toBeTruthy()
    expect(screen.getByText('分析请求')).toBeTruthy()
    expect(screen.getByText('已使用 token')).toBeTruthy()
    expect(screen.getByText('P95 耗时')).toBeTruthy()
    expect(screen.queryByText('succeeded')).toBeNull()
  })

  it('记录分析筛选项失败后可以重试', async () => {
    vi.mocked(api.listSpaces).mockRejectedValueOnce(new Error('空间服务暂不可用'))
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '记录分析' }))
    fireEvent.click(screen.getByRole('button', { name: '筛选' }))
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', expect.stringContaining('空间服务暂不可用'))
    const callsBeforeRetry = vi.mocked(api.listSpaces).mock.calls.length
    fireEvent.click(screen.getByRole('button', { name: '重试' }))
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
    expect(vi.mocked(api.listSpaces).mock.calls.length).toBeGreaterThan(callsBeforeRetry)
  })

  it('AI 运行记录为空时可直接进入待整理', async () => {
    vi.mocked(api.getAiAnalyticsOverview).mockResolvedValueOnce({
      range: '30d',
      summary: {
        request_count: 0, success_rate: 0, fallback_rate: 0,
        average_duration_ms: 0, p95_duration_ms: 0, total_tokens: 0, token_request_count: 0,
      },
      trend: [], engine_distribution: [], error_distribution: [],
    })
    const openReview = vi.fn()
    render(<CoreViews onOpenSource={openReview}><p>录入工作台</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: 'AI 运行记录' }))
    fireEvent.click(await screen.findByRole('button', { name: '前往智能拆分' }))
    expect(screen.getByText('录入工作台')).toBeTruthy()
    expect(openReview).toHaveBeenCalledWith(undefined)
  })

  it('记录详情可修改状态、日期、空间和参与者', async () => {
    vi.mocked(api.listSpaces).mockResolvedValue([
      { id: 'room-1', name: '主卧', kind: 'room', parent_id: null },
      { id: 'room-2', name: '次卧', kind: 'room', parent_id: null },
    ])
    vi.mocked(api.listEntities).mockImplementation(async (type) => type === 'participants'
      ? [{ id: 'person-1', name: '张师傅' }, { id: 'person-2', name: '李师傅' }]
      : [])
    vi.mocked(api.updateRecord).mockResolvedValue({ ...record, status: 'completed' })
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))
    const detail = await screen.findByLabelText('记录详情')
    const updateCallsBeforeEdit = vi.mocked(api.updateRecord).mock.calls.length
    fireEvent.click(within(detail).getByRole('button', { name: '修改记录' }))
    expect(within(detail).getByRole('button', { name: '关闭详情' })).toBeTruthy()
    expect(within(detail).queryByRole('button', { name: '删除记录' })).toBeNull()
    expect(within(detail).queryByText('来源与附件')).toBeNull()
    fireEvent.click(within(detail).getByRole('button', { name: '取消' }))
    expect(within(detail).getByRole('button', { name: '关闭详情' })).toBeTruthy()
    expect(within(detail).getByText('来源与附件')).toBeTruthy()
    expect(vi.mocked(api.updateRecord).mock.calls).toHaveLength(updateCallsBeforeEdit)

    fireEvent.click(within(detail).getByRole('button', { name: '修改记录' }))
    fireEvent.change(await within(detail).findByLabelText('状态'), { target: { value: 'completed' } })
    fireEvent.change(within(detail).getByLabelText('发生日期'), { target: { value: '2026-07-01' } })
    fireEvent.click(within(detail).getByRole('button', { name: /更多信息与关联/ }))
    const spaces = within(detail).getByRole('group', { name: '空间' })
    fireEvent.click(within(spaces).getByText('请选择（可多选）'))
    fireEvent.click(screen.getByLabelText('主卧'))
    fireEvent.click(screen.getByLabelText('次卧'))
    expect(within(spaces).getByRole('button', { name: '空间：主卧、次卧' })).toBeTruthy()
    // 已选项只保留在输入框摘要中，通过下拉选项取消选择。
    fireEvent.click(screen.getByLabelText('次卧'))
    const participants = within(detail).getByRole('group', { name: '参与者' })
    fireEvent.click(within(participants).getByText('请选择（可多选）'))
    fireEvent.click(screen.getByLabelText('张师傅'))
    fireEvent.click(screen.getByLabelText('李师傅'))
    await waitFor(() => expect(within(detail).getByRole('button', { name: '保存修改' })).toHaveProperty('disabled', false))
    fireEvent.click(within(detail).getByRole('button', { name: '保存修改' }))

    await waitFor(() => expect(api.updateRecord).toHaveBeenCalledWith('event-1', expect.objectContaining({
      record_type: 'event', status: 'completed', occurred_date: '2026-07-01',
      space_ids: ['room-1'], participant_ids: ['person-1', 'person-2'],
    })))
    expect(vi.mocked(api.updateRecord).mock.calls.at(-1)?.[1]).not.toHaveProperty('source_refs')
    await waitFor(() => expect(within(detail).getByRole('button', { name: '关闭详情' })).toBeTruthy())
  })

  it('记录修改失败时停留在编辑界面', async () => {
    vi.mocked(api.updateRecord).mockRejectedValueOnce(new Error('保存失败测试'))
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))
    const detail = await screen.findByLabelText('记录详情')
    fireEvent.click(within(detail).getByRole('button', { name: '修改记录' }))
    await waitFor(() => expect(within(detail).getByRole('button', { name: '保存修改' })).toHaveProperty('disabled', false))
    fireEvent.click(within(detail).getByRole('button', { name: '保存修改' }))

    expect((await within(detail).findByRole('alert')).textContent).toContain('保存失败测试')
    expect(within(detail).getByRole('button', { name: '保存修改' })).toBeTruthy()
    expect(within(detail).getByRole('button', { name: '关闭详情' })).toBeTruthy()
  })

  it('记录详情二次确认后删除记录', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    render(<CoreViews><p>录入</p></CoreViews>)
    fireEvent.click(screen.getByRole('button', { name: '时间线' }))
    fireEvent.click(await screen.findByRole('button', { name: /现场查看/ }))
    const detail = await screen.findByLabelText('记录详情')
    fireEvent.click(within(detail).getByRole('button', { name: '删除记录' }))
    await waitFor(() => expect(api.deleteRecord).toHaveBeenCalledWith('event-1', 1))
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining('原始来源和审计历史会保留'))
    confirm.mockRestore()
  })
})

it('扩展搜索按父记录展示过程摘要且支持分组分页', async () => {
  const result: api.SearchResponse = {query:'进展',counts:{records:21,sources:0,materials:0,vendors:0,spaces:0,topics:1,pitfalls:1},groups:{records:[{...record,record_type:'issue',search_matches:[{kind:'issue_activity',id:'note1',excerpt:'追加进展命中'}]}],sources:[],materials:[],vendors:[],spaces:[],topics:[{id:'t',name:'主题命中',status:'active'}],pitfalls:[{id:'p',description:'踩坑命中',occurred_date:'2026-10-14',status:'resolved',resolutions:[],created_at:'2026-10-14',updated_at:'2026-10-14',search_matches:[{kind:'pitfall_resolution',id:'res1',excerpt:'处理过程命中'}]}]},offset:0,limit:20}
  vi.mocked(api.searchRecords).mockResolvedValueOnce(result).mockResolvedValueOnce({...result,offset:20,groups:{...result.groups,records:[],topics:[],pitfalls:[]}})
  render(<CoreViews><p>录入</p></CoreViews>)
  fireEvent.click(screen.getAllByRole('button',{name:'搜索'}).at(-1)!)
  fireEvent.change(screen.getByLabelText('关键词'),{target:{value:'进展'}})
  fireEvent.click(screen.getAllByRole('button',{name:'搜索'}).at(-1)!)
  await screen.findByText('主题命中')
  expect(screen.getByText('踩坑命中')).toBeTruthy()
  expect(screen.getByRole('button',{name:'事项进展：追加进展命中'})).toBeTruthy()
  fireEvent.click(screen.getByRole('button',{name:'下一页'}))
  await waitFor(()=>expect(api.searchRecords).toHaveBeenLastCalledWith(expect.objectContaining({q:'进展',offset:'20'})))
  await waitFor(()=>expect(screen.getByRole('button',{name:'下一页'})).toHaveProperty('disabled',true))
})
