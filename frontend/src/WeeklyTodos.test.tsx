import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { confirmNavigation } from './navigationGuard'
import WeeklyTodos from './WeeklyTodos'

const fetchWeek = vi.fn()
const row = { id: 'a', date: '2027-01-01', text: '问木工到货时间', done: false, version: 1, completed_at: null }
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const change = (name: string, value: string) => fireEvent.change(screen.getByLabelText(name), { target: { value } })

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-12-31T16:01:00Z'))
  vi.stubGlobal('fetch', fetchWeek.mockReset())
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it('按北京日期跨年，从周一加载，输入一句话即可添加、完成和撤销', async () => {
  fetchWeek.mockResolvedValueOnce(Response.json([])).mockResolvedValueOnce(Response.json(row))
    .mockResolvedValueOnce(Response.json({ ...row, done: true, version: 2, completed_at: '2026-12-31T16:01:00Z' }))
    .mockResolvedValueOnce(Response.json({ ...row, version: 3 }))
  render(<WeeklyTodos />)
  await screen.findByText('这天还没有待办')
  expect(fetchWeek.mock.calls[0][0]).toBe('/api/v1/weekly-todos?start=2026-12-28')
  expect(screen.getByRole('button', { name: '开始语音输入' })).toBeTruthy()
  change('新增待办', ` ${row.text} `)
  click('添加')
  const checkbox = await screen.findByRole('checkbox', { name: row.text })
  expect(JSON.parse(fetchWeek.mock.calls[1][1].body)).toEqual({ date: row.date, text: row.text })
  expect(screen.getByLabelText('新增待办')).toHaveProperty('value', '')
  fireEvent.click(checkbox)
  await waitFor(() => expect(checkbox).toHaveProperty('checked', true))
  expect(screen.getByText('完成于 2027-01-01')).toBeTruthy()
  fireEvent.click(checkbox)
  await waitFor(() => expect(checkbox).toHaveProperty('checked', false))
  expect(JSON.parse(fetchWeek.mock.calls[2][1].body)).toEqual({ version: 1, done: true })
  expect(JSON.parse(fetchWeek.mock.calls[3][1].body)).toEqual({ version: 2, done: false })
})

it('在所选行下方编辑历史完成日期，保留计划日期和完成状态', async () => {
  const legacy = { ...row, id: 'legacy', text: '已验收', done: true }
  fetchWeek.mockResolvedValueOnce(Response.json([row, legacy]))
    .mockResolvedValueOnce(Response.json({ ...legacy, version: 2, completed_at: '2026-12-30T16:00:00Z' }))
  render(<WeeklyTodos />)
  await screen.findByText('完成日期未记录')
  click('编辑 已验收')
  const field = screen.getByLabelText('完成日期')
  expect(field.closest('li')).toBe(screen.getByText(legacy.text).closest('li'))
  expect(field.closest('form')?.previousElementSibling).toContain(screen.getByText(legacy.text))
  change('完成日期', '2026-12-31')
  click('保存')
  await screen.findByText('完成于 2026-12-31')
  expect(JSON.parse(fetchWeek.mock.calls[1][1].body)).toEqual({
    version: 1, date: legacy.date, text: legacy.text, completed_date: '2026-12-31',
  })
})

it('改天跟随新日期，删除需要确认，保留正在新增的草稿', async () => {
  const moved = { ...row, date: '2027-01-03', text: '约送货', version: 2 }
  fetchWeek.mockResolvedValueOnce(Response.json([row])).mockResolvedValueOnce(Response.json(moved))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
  const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
  render(<WeeklyTodos />)
  await screen.findByText(row.text)
  change('新增待办', '量门宽')
  click(/编辑/)
  change('修改待办', moved.text)
  change('计划日期', moved.date)
  click('保存')
  await screen.findByText(moved.text)
  expect(screen.getByText('2027年1月3日')).toBeTruthy()
  expect(JSON.parse(fetchWeek.mock.calls[1][1].body)).toEqual({ version: 1, date: moved.date, text: moved.text })
  click(/编辑/)
  click('删除')
  expect(fetchWeek).toHaveBeenCalledTimes(2)
  click('删除')
  await screen.findByText('这天还没有待办')
  expect(confirm).toHaveBeenCalledTimes(2)
  expect(fetchWeek.mock.calls[2][0]).toBe('/api/v1/weekly-todos/a?version=2')
  expect(screen.getByLabelText('新增待办')).toHaveProperty('value', '量门宽')
})

it('加载失败可重试，切周时忽略迟到的返回', async () => {
  let finish!: (response: Response) => void
  fetchWeek.mockRejectedValueOnce(new Error('断开连接'))
    .mockReturnValueOnce(new Promise<Response>(resolve => { finish = resolve }))
    .mockResolvedValueOnce(Response.json([{ ...row, date: '2027-01-08', text: '下一周' }]))
  render(<WeeklyTodos />)
  await screen.findByText('断开连接')
  click('重试')
  click('下周')
  await screen.findByText('下一周')
  await act(async () => finish(Response.json([row])))
  expect(screen.getByText('下一周')).toBeTruthy()
  expect(fetchWeek.mock.calls[2][0]).toBe('/api/v1/weekly-todos?start=2027-01-04')
})

it('冲突保留编辑内容，刷新前不覆盖其他设备的更改', async () => {
  fetchWeek.mockResolvedValueOnce(Response.json([row])).mockResolvedValueOnce(Response.json({}, { status: 409 }))
    .mockResolvedValueOnce(Response.json([{ ...row, version: 2, text: '另一台设备的修改' }]))
  vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
  render(<WeeklyTodos />)
  await screen.findByText(row.text)
  click(/编辑/)
  change('修改待办', '本机草稿')
  click('保存')
  await screen.findByRole('alert')
  expect(screen.getByLabelText('修改待办')).toHaveProperty('value', '本机草稿')
  expect(screen.getByRole('button', { name: '保存' })).toHaveProperty('disabled', true)
  expect(confirmNavigation()).toBe(false)
  click('重新加载')
  await screen.findByText('另一台设备的修改')
})
