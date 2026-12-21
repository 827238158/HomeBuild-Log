import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ArchivesView } from './ArchivesView'
import * as api from './domainApi'
import { HttpError } from './http'
import { confirmNavigation } from './navigationGuard'

vi.mock('./domainApi', () => ({
  createEntity: vi.fn(),
  createSpace: vi.fn(),
  deleteEntity: vi.fn(),
  deleteSpace: vi.fn(),
  listEntities: vi.fn(),
  listSpaces: vi.fn(),
  mergeArchive: vi.fn(),
  updateEntity: vi.fn(),
  updateSpace: vi.fn(),
  listArchiveSplitRecords: vi.fn(),
  splitArchive: vi.fn(),
}))

beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(api.listEntities).mockResolvedValue([])
  vi.mocked(api.listSpaces).mockResolvedValue([])
})

afterEach(() => vi.restoreAllMocks())

it('修改档案时预填原有值，重名后保留草稿，只提交变更字段', async () => {
  const item = { id: 'old', name: '原商家', contact: '市场店', notes: '旧备注' }
  vi.mocked(api.listEntities).mockResolvedValue([item])
  vi.mocked(api.updateEntity).mockRejectedValueOnce(new HttpError('已有相同档案', 409, 'archive_duplicate', {
    matches: [{ id: 'other', name: '重名商家' }],
  })).mockImplementation(async () => {
    const saved = { ...item, name: '新名字', contact: null }
    vi.mocked(api.listEntities).mockResolvedValue([saved])
    return saved
  })
  render(<ArchivesView initialType="vendors" />)
  fireEvent.click(await screen.findByRole('button', { name: '修改商家 原商家 · 市场店' }))
  const panel = screen.getByRole('region', { name: '修改档案' })
  const name = within(panel).getByLabelText('商家名称')
  expect(name).toHaveProperty('value', '原商家')
  fireEvent.change(name, { target: { value: '重名商家' } })
  fireEvent.click(within(panel).getByRole('button', { name: '保存修改' }))
  expect((await within(panel).findByRole('alert')).textContent).toContain('已存在相同档案')
  expect(name).toHaveProperty('value', '重名商家')
  fireEvent.change(name, { target: { value: '新名字' } })
  fireEvent.change(within(panel).getByLabelText('联系方式（可选）'), { target: { value: '' } })
  fireEvent.click(within(panel).getByRole('button', { name: '保存修改' }))
  await screen.findByText('商家“新名字”已修改。')
  expect(api.updateEntity).toHaveBeenLastCalledWith('vendors', 'old', { name: '新名字', contact: null })
  expect(api.createEntity).not.toHaveBeenCalled()
})

it('拆分须勾选关联记录，并提交其当前版本', async () => {
  const source = { id: 'old', name: '原商家' }
  const item = { id: 'new', name: '新商家' }
  vi.mocked(api.listEntities).mockResolvedValue([source])
  vi.mocked(api.listArchiveSplitRecords).mockResolvedValue([
    { id: 'one', title: '送货付款', record_type: 'ledger', occurred_date: '2026-12-10', version: 2, required_record_ids: ['two'] },
    { id: 'two', title: '送货退款', record_type: 'ledger', occurred_date: '2026-12-11', version: 3, required_record_ids: ['one'] },
    { id: 'three', title: '其他付款', record_type: 'ledger', occurred_date: null, version: 1 },
  ])
  vi.mocked(api.splitArchive).mockImplementation(async () => {
    vi.mocked(api.listEntities).mockResolvedValue([source, item])
    return { item, moved_record_count: 2 }
  })
  render(<ArchivesView initialType="vendors" />)
  fireEvent.click(await screen.findByRole('button', { name: '拆分商家 原商家' }))
  const panel = screen.getByRole('region', { name: '拆分档案' })
  fireEvent.change(within(panel).getByLabelText('商家名称'), { target: { value: '新商家' } })
  const submit = within(panel).getByRole('button', { name: '拆分并移动记录' })
  expect(submit).toHaveProperty('disabled', true)
  fireEvent.click(await within(panel).findByRole('checkbox', { name: /送货付款/ }))
  expect(submit).toHaveProperty('disabled', true)
  fireEvent.click(within(panel).getByRole('checkbox', { name: /送货退款/ }))
  fireEvent.click(submit)
  await screen.findByText('已将 2 条记录移到商家“新商家”。')
  expect(api.splitArchive).toHaveBeenCalledWith('vendors', 'old', { name: '新商家' }, [
    { id: 'one', version: 2 }, { id: 'two', version: 3 },
  ])
  expect(screen.getByText('原商家')).toBeTruthy()
})

it('拆分版本冲突后可重新读取，保留新档案名称并重新选择记录', async () => {
  const row = { id: 'one', title: '送货款', record_type: 'ledger', occurred_date: null, version: 2 }
  vi.mocked(api.listEntities).mockResolvedValue([{ id: 'old', name: '原商家' }])
  vi.mocked(api.listArchiveSplitRecords).mockResolvedValueOnce([row]).mockResolvedValueOnce([{ ...row, version: 3 }])
  vi.mocked(api.splitArchive)
    .mockRejectedValueOnce(new HttpError('所选记录已更新', 409, 'archive_split_changed'))
    .mockResolvedValueOnce({ item: { id: 'new', name: '新商家' }, moved_record_count: 1 })
  render(<ArchivesView initialType="vendors" />)
  fireEvent.click(await screen.findByRole('button', { name: '拆分商家 原商家' }))
  const panel = screen.getByRole('region', { name: '拆分档案' })
  const name = within(panel).getByLabelText('商家名称')
  fireEvent.change(name, { target: { value: '新商家' } })
  fireEvent.click(await within(panel).findByRole('checkbox', { name: /送货款/ }))
  fireEvent.click(within(panel).getByRole('button', { name: '拆分并移动记录' }))
  await within(panel).findByText('所选记录已更新')
  fireEvent.click(within(panel).getByRole('button', { name: '重新读取关联记录' }))
  const refreshed = await within(panel).findByRole('checkbox', { name: /送货款/ })
  expect(refreshed).toHaveProperty('checked', false)
  expect(name).toHaveProperty('value', '新商家')
  fireEvent.click(refreshed)
  fireEvent.click(within(panel).getByRole('button', { name: '拆分并移动记录' }))
  await screen.findByText('已将 1 条记录移到商家“新商家”。')
  expect(api.splitArchive).toHaveBeenLastCalledWith('vendors', 'old', { name: '新商家' }, [{ id: 'one', version: 3 }])
})

it('按类型搜索档案，并区分历史重复和规格不同的同名材料', async () => {
  vi.mocked(api.listEntities).mockImplementation(async type => type === 'materials' ? [
    { id: 'one', name: '花砖', brand: 'ＡＢＣ', model: '01', duplicate: true },
    { id: 'two', name: '花砖', brand: 'abc', model: '01', duplicate: true },
    { id: 'three', name: '花砖', brand: 'ABC', model: '02' },
  ] : [])
  render(<ArchivesView initialType="vendors" />)
  fireEvent.click(screen.getByRole('button', { name: '材料' }))
  await screen.findByRole('list', { name: '已有材料' })
  expect(screen.getAllByText('历史重复')).toHaveLength(2)
  fireEvent.change(screen.getByRole('searchbox', { name: '搜索材料' }), { target: { value: 'ＡＢＣ 02' } })
  const list = screen.getByRole('list', { name: '已有材料' })
  expect(within(list).getAllByRole('listitem')).toHaveLength(1)
  expect(within(list).queryByText('历史重复')).toBeNull()
})

it.each([
  ['vendors', '商家'],
  ['materials', '材料'],
  ['participants', '参与人'],
  ['spaces', '空间'],
  ['stages', '装修阶段'],
] as const)('从管理页新增%s并定位到保存的档案', async (type, label) => {
  const house = { id: 'house', name: '整套房屋', kind: 'house', parent_id: null }
  const item = { id: 'new-item', name: `新${label}` }
  const space = { ...item, kind: 'room', parent_id: house.id }
  vi.mocked(api.listSpaces).mockResolvedValue([house])
  vi.mocked(api.createSpace).mockImplementation(async () => {
    vi.mocked(api.listSpaces).mockResolvedValue([house, space])
    return space
  })
  vi.mocked(api.createEntity).mockImplementation(async () => {
    vi.mocked(api.listEntities).mockResolvedValue([item])
    return item
  })
  render(<ArchivesView initialType={type} />)
  const add = screen.getByRole('button', { name: `新增${label}` })
  await waitFor(() => expect(add).toHaveProperty('disabled', false))
  fireEvent.click(add)
  const name = screen.getByLabelText(`${label}名称`)
  fireEvent.change(name, { target: { value: item.name } })
  if (type === 'spaces') fireEvent.change(screen.getByLabelText('上级空间'), { target: { value: house.id } })
  fireEvent.submit(name.closest('form')!)
  expect(await screen.findByText(`${label}“${item.name}”已新增。`)).toBeTruthy()
  if (type === 'spaces') expect(api.createSpace).toHaveBeenCalledWith({ name: item.name, kind: 'room', parent_id: house.id })
  else expect(api.createEntity).toHaveBeenCalledWith(type, { name: item.name })
})

it('冲突后保留新增表单，选用现有档案时清除筛选并聚焦对应列表行', async () => {
  const match = { id: 'vendor-race', name: '砖世界', contact: '市场店' }
  vi.mocked(api.createEntity).mockRejectedValue(new HttpError('已有相同档案', 409, 'archive_duplicate', { matches: [match] }))
  render(<ArchivesView initialType="vendors" />)
  const add = screen.getByRole('button', { name: '新增商家' })
  await waitFor(() => expect(add).toHaveProperty('disabled', false))
  fireEvent.change(screen.getByRole('searchbox', { name: '搜索商家' }), { target: { value: '砖世界' } })
  fireEvent.click(add)
  const name = screen.getByLabelText('商家名称')
  expect(name).toHaveProperty('value', '砖世界')
  expect(document.activeElement).toBe(name)
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
  expect(confirmNavigation()).toBe(false)
  fireEvent.submit(name.closest('form')!)
  expect(await screen.findByRole('alert')).toHaveProperty('textContent', expect.stringContaining('已存在相同档案'))
  expect(name).toHaveProperty('value', '砖世界')
  vi.mocked(api.listEntities).mockResolvedValue([match])
  fireEvent.click(screen.getByRole('button', { name: '砖世界 · 市场店' }))
  expect(await screen.findByText('已定位到现有商家“砖世界”。')).toBeTruthy()
  expect(screen.getByRole('searchbox', { name: '搜索商家' })).toHaveProperty('value', '')
  const located = await screen.findByRole('listitem')
  expect(document.activeElement).toBe(located)
  expect(confirmNavigation()).toBe(true)
  expect(confirm).toHaveBeenCalledTimes(1)
})

it('保护系统根空间和含下级空间，并显示引用冲突及确认删除结果', async () => {
  vi.mocked(api.listSpaces).mockResolvedValue([
    { id: 'house', name: '整套房屋', kind: 'house', parent_id: null },
    { id: 'room', name: '主卧', kind: 'room', parent_id: 'house' },
    { id: 'surface', name: '墙面', kind: 'surface', parent_id: 'room' },
  ])
  vi.mocked(api.deleteSpace).mockRejectedValueOnce(new Error('该空间已被正式记录使用。')).mockResolvedValueOnce(undefined)
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
  render(<ArchivesView initialType="spaces" />)
  const list = await screen.findByRole('list', { name: '已有空间' })
  expect(within(list).getByText('系统根空间不可删除')).toBeTruthy()
  expect(within(list).getByText('含下级空间，无法删除')).toBeTruthy()
  const remove = within(list).getByRole('button', { name: '删除整套房屋 / 主卧 / 墙面' })
  fireEvent.click(remove)
  expect(await screen.findByRole('alert')).toHaveProperty('textContent', '该空间已被正式记录使用。')
  vi.mocked(api.listSpaces).mockResolvedValue([
    { id: 'house', name: '整套房屋', kind: 'house', parent_id: null },
    { id: 'room', name: '主卧', kind: 'room', parent_id: 'house' },
  ])
  fireEvent.click(remove)
  expect(await screen.findByText('空间“墙面”已删除。')).toBeTruthy()
  expect(within(await screen.findByRole('list', { name: '已有空间' })).queryByText('整套房屋 / 主卧 / 墙面')).toBeNull()
  expect(api.deleteSpace).toHaveBeenLastCalledWith('surface')
  expect(confirm).toHaveBeenCalledTimes(2)
})

it('合并已引用的重复商家，搜索仍可选择同组档案，取消时保留原有列表', async () => {
  const source = { id: 'source', name: '宁华石膏线', contact: '旧联系方式', duplicate: true, duplicate_group: 'source', record_count: 2 }
  const target = { id: 'target', name: '宁华石膏线', contact: '新联系方式', duplicate: true, duplicate_group: 'source', record_count: 4 }
  const unrelated = { id: 'different', name: '小米店', duplicate: true, duplicate_group: 'different', record_count: 1 }
  const retained = { id: target.id, name: target.name, contact: target.contact }
  vi.mocked(api.listEntities).mockResolvedValue([source, target, unrelated])
  vi.mocked(api.mergeArchive).mockRejectedValueOnce(new Error('档案暂时无法合并。'))
  vi.mocked(api.mergeArchive).mockImplementationOnce(async () => {
    vi.mocked(api.listEntities).mockResolvedValue([retained, unrelated])
    return { item: retained, moved_record_count: 2 }
  })
  render(<ArchivesView initialType="vendors" />)
  await screen.findByText('2 条关联记录')
  fireEvent.change(screen.getByRole('searchbox', { name: '搜索商家' }), { target: { value: '旧联系方式' } })
  const openMerge = screen.getByRole('button', { name: /合并商家.*旧联系方式/ })
  fireEvent.click(openMerge)
  let form = screen.getByRole('form', { name: '合并档案' })
  expect(document.activeElement).toBe(within(form).getByRole('combobox'))
  expect(within(form).getByText('宁华石膏线 · 新联系方式')).toBeTruthy()
  expect(within(form).getByText('4 条关联记录')).toBeTruthy()
  fireEvent.click(within(form).getByRole('button', { name: '取消' }))
  await waitFor(() => expect(document.activeElement).toBe(openMerge))
  expect(api.mergeArchive).not.toHaveBeenCalled()

  fireEvent.click(openMerge)
  form = screen.getByRole('form', { name: '合并档案' })
  const confirm = within(form).getByRole('button', { name: '确认合并' })
  fireEvent.click(confirm)
  expect(await within(form).findByRole('alert')).toHaveProperty('textContent', '档案暂时无法合并。')
  expect(within(form).getByText('宁华石膏线 · 新联系方式')).toBeTruthy()
  fireEvent.click(confirm)
  expect(await screen.findByText('已保留商家“宁华石膏线”，已迁移 2 条记录的引用。')).toBeTruthy()
  expect(api.mergeArchive).toHaveBeenLastCalledWith('vendors', 'source', 'target', false)
  expect(screen.queryByText('宁华石膏线 · 旧联系方式')).toBeNull()
  const retainedRow = (await screen.findByText('宁华石膏线 · 新联系方式')).closest('li')
  await waitFor(() => expect(document.activeElement).toBe(retainedRow))
})

it('有多份可保留的档案时要求明确选择', async () => {
  vi.mocked(api.listEntities).mockResolvedValue(['甲', '乙', '丙'].map((contact, index) => ({
    id: String(index), name: '商家', contact, duplicate: true, duplicate_group: 'same', record_count: index,
  })))
  render(<ArchivesView initialType="vendors" />)
  fireEvent.click(await screen.findByRole('button', { name: '合并商家 商家 · 甲' }))
  const form = screen.getByRole('form', { name: '合并档案' })
  const confirm = within(form).getByRole('button', { name: '确认合并' })
  expect(confirm).toHaveProperty('disabled', true)
  fireEvent.click(within(form).getByRole('combobox'))
  fireEvent.click(screen.getByRole('option', { name: '商家 · 丙 · 2 条关联记录' }))
  expect(confirm).toHaveProperty('disabled', false)
  expect(api.mergeArchive).not.toHaveBeenCalled()
})

it('搜索到绿联后，可从完整商家档案中搜索网购商家并明确确认合并', async () => {
  const source = { id: 'ugreen', name: '绿联' }
  const target = { id: 'online', name: '网购商家' }
  vi.mocked(api.listEntities).mockResolvedValue([source, target])
  vi.mocked(api.mergeArchive).mockImplementationOnce(async () => {
    vi.mocked(api.listEntities).mockResolvedValue([target])
    return { item: target, moved_record_count: 3 }
  })
  render(<ArchivesView initialType="vendors" />)
  await screen.findByText('绿联')
  fireEvent.change(screen.getByRole('searchbox', { name: '搜索商家' }), { target: { value: '绿联' } })
  expect(screen.queryByText('网购商家')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: '合并商家 绿联' }))
  const form = screen.getByRole('form', { name: '合并档案' })
  const confirm = within(form).getByRole('button', { name: '确认合并' })
  expect(confirm).toHaveProperty('disabled', true)
  fireEvent.click(within(form).getByRole('combobox'))
  expect(screen.queryByRole('option', { name: '绿联' })).toBeNull()
  expect(screen.queryByRole('button', { name: '新增商家' })).toHaveProperty('disabled', true)
  fireEvent.change(screen.getByRole('searchbox', { name: '搜索保留档案' }), { target: { value: '网购' } })
  fireEvent.click(screen.getByRole('option', { name: '网购商家' }))
  expect(within(form).getByText(/合并会移除「绿联」/)).toBeTruthy()
  expect(api.mergeArchive).not.toHaveBeenCalled()
  fireEvent.click(confirm)
  expect(await screen.findByText('已保留商家“网购商家”，已迁移 3 条记录的引用。')).toBeTruthy()
  expect(api.mergeArchive).toHaveBeenCalledWith('vendors', 'ugreen', 'online', true)
  expect(screen.queryByText('绿联')).toBeNull()
})

it('空间的保留档案排除不同类型和下级空间，并显示完整空间路径', async () => {
  vi.mocked(api.listSpaces).mockResolvedValue([
    { id: 'house', name: '全屋', kind: 'house', parent_id: null },
    { id: 'source', name: '客厅', kind: 'room', parent_id: 'house' },
    { id: 'child', name: '儿童区', kind: 'room', parent_id: 'source' },
    { id: 'surface', name: '墙面', kind: 'surface', parent_id: 'source' },
    { id: 'target', name: '起居室', kind: 'room', parent_id: 'house' },
  ])
  render(<ArchivesView initialType="spaces" />)
  fireEvent.click(await screen.findByRole('button', { name: '合并空间 全屋 / 客厅' }))
  fireEvent.click(screen.getByRole('combobox'))
  expect(within(screen.getByRole('listbox')).getAllByRole('option').map(option => option.textContent)).toEqual(['全屋 / 起居室'])
})
