import { useEffect, useRef, useState, type FormEvent } from 'react'
import { HttpError, requestJson } from './http'
import { useNavigationGuard } from './navigationGuard'
import { formatBeijingDateTime } from './time'
import './qq-bot-settings.css'

type TargetKind = 'group' | 'private'
type Settings = {
  app_id: string | null
  has_secret: boolean
  recipient_kind: TargetKind | null
  recipient_hint: string | null
  weekly_todo_enabled: boolean
  commands_enabled: boolean
  natural_queries_enabled: boolean
  last_push?: { slot: string; detail: string } | null
  next_push_at: string | null
}
type Binding = {
  id: string
  code: string
  kind: TargetKind
  status: 'connecting' | 'waiting' | 'found' | 'expired' | 'failed'
  expires_at: string
  recipient_hint: string | null
  detail: string | null
}
type Section = 'credentials' | 'binding' | 'weekly' | 'commands' | 'natural-queries'

const endpoint = '/qq-bot'
const targetLabel: Record<TargetKind, string> = { group: 'QQ群', private: 'QQ 私聊' }

function explain(error: unknown): string {
  if (error instanceof HttpError) {
    return typeof error.detail === 'string' ? error.detail : error.message
  }
  return '无法连接软件服务，请检查网络后重试。'
}

function change<T>(path: string, method: 'PUT' | 'POST' | 'DELETE', body?: object) {
  return requestJson<T>(endpoint + path, { method, body: body && JSON.stringify(body) })
}

export function QQBotSettings() {
  const [settings, setSettings] = useState<Settings | null>(null)
  const [loadError, setLoadError] = useState('')
  const [loadAttempt, setLoadAttempt] = useState(0)
  const [appId, setAppId] = useState('')
  const [secret, setSecret] = useState('')
  const [kind, setKind] = useState<TargetKind>('group')
  const [binding, setBinding] = useState<Binding | null>(null)
  const [pollError, setPollError] = useState('')
  const [copied, setCopied] = useState(false)
  const [busy, setBusy] = useState<Section | null>(null)
  const actionInFlight = useRef(false)
  const [notice, setNotice] = useState<{ section: Section; message: string; error?: boolean } | null>(null)
  const dirty = Boolean(settings && (appId.trim() !== (settings.app_id ?? '') || secret))
  useNavigationGuard(dirty, 'QQ Bot 凭据尚未保存，离开后需要重新填写。确定离开吗？')

  useEffect(() => {
    const controller = new AbortController()
    setLoadError('')
    requestJson<Settings>(endpoint, { signal: controller.signal }).then(value => {
      if (controller.signal.aborted) return
      setSettings(value)
      setAppId(value.app_id ?? '')
      setKind(value.recipient_kind ?? 'group')
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setLoadError(explain(error))
    })
    return () => controller.abort()
  }, [loadAttempt])

  const bindingId = binding?.id
  const bindingStatus = binding?.status
  useEffect(() => {
    if (!bindingId || bindingStatus === 'expired' || bindingStatus === 'failed') return
    const controller = new AbortController()
    let timer: number
    async function poll() {
      try {
        const value = await requestJson<Binding>(`${endpoint}/binding/${bindingId}`, {
          signal: controller.signal,
        })
        if (controller.signal.aborted) return
        setBinding(current => current?.id === value.id ? value : current)
        setPollError('')
        if (value.status === bindingStatus) timer = window.setTimeout(poll, 1200)
      } catch (error) {
        if (controller.signal.aborted) return
        if (error instanceof HttpError && error.status === 404) {
          setBinding(current => current?.id === bindingId ? null : current)
          setPollError(explain(error))
          return
        }
        setPollError(explain(error))
        timer = window.setTimeout(poll, 1800)
      }
    }
    timer = window.setTimeout(poll, 1000)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [bindingId, bindingStatus])

  async function run(section: Section, action: () => Promise<string>) {
    if (actionInFlight.current) return
    actionInFlight.current = true
    setBusy(section)
    setNotice(null)
    try {
      const message = await action()
      if (message) setNotice({ section, message })
    } catch (error) {
      setNotice({ section, message: explain(error), error: true })
    } finally {
      setBusy(null)
      actionInFlight.current = false
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void run('credentials', async () => {
      const updated = await change<Settings>('/credentials', 'PUT', {
        app_id: appId.trim(), ...(secret ? { app_secret: secret } : {}),
      })
      setSettings(updated)
      setAppId(updated.app_id ?? '')
      setSecret('')
      setBinding(null)
      setPollError('')
      return '凭据已保存。'
    })
  }

  function beginBinding() {
    void run('binding', async () => {
      const value = await change<Binding>('/binding', 'POST', { kind })
      setCopied(false)
      setPollError('')
      setBinding(value)
      return ''
    })
  }

  function finishBinding(confirm: boolean) {
    if (!binding) return
    const path = `/binding/${binding.id}`
    void run('binding', async () => {
      if (confirm) setSettings(await change<Settings>(`${path}/confirm`, 'POST'))
      else await change<void>(path, 'DELETE')
      setBinding(null)
      setPollError('')
      return confirm ? '接收目标已绑定。' : ''
    })
  }

  async function copyCode(code: string) {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
    } catch {
      setNotice({ section: 'binding', message: '无法自动复制，请选择绑定码手动复制。', error: true })
    }
  }

  function feedback(section: Section) {
    if (notice?.section !== section) return null
    return <p className={notice.error ? 'qq-bot-error' : 'qq-bot-muted'} role={notice.error ? 'alert' : 'status'}>
      {notice.message}
    </p>
  }

  const activeBinding = binding?.status === 'connecting' || binding?.status === 'waiting' || binding?.status === 'found'
  const bound = Boolean(settings?.recipient_kind)
  const needsSecret = !settings?.has_secret || appId.trim() !== settings.app_id

  return <section className="view-panel qq-bot-settings" aria-labelledby="qq-bot-title">
    <header><h2 id="qq-bot-title">QQ Bot</h2></header>
    {loadError && <div role="alert" className="qq-bot-surface">
      <p className="qq-bot-error">{loadError}</p>
      <button type="button" onClick={() => setLoadAttempt(value => value + 1)}>重试加载</button>
    </div>}
    {!settings && !loadError && <p role="status" className="view-state">正在加载…</p>}
    {settings && <div className="qq-bot-surface">
      <section aria-labelledby="qq-bot-credentials">
        <h3 id="qq-bot-credentials">Bot 凭据</h3>
        <p className="qq-bot-muted">从 QQ 机器人开放平台的开发设置获取 App ID 和密钥。</p>
        <form onSubmit={save}>
          <div className="qq-bot-fields">
            <label>App ID<input value={appId} onChange={event => setAppId(event.target.value)}
              inputMode="numeric" autoComplete="off" required maxLength={32} disabled={busy !== null} /></label>
            <label>密钥<input type="password" value={secret} onChange={event => setSecret(event.target.value)}
              placeholder={needsSecret ? undefined : '已保存，填写后可替换'}
              autoComplete="new-password" required={needsSecret} maxLength={512} disabled={busy !== null} /></label>
          </div>
          {bound && appId.trim() !== settings.app_id && <p className="qq-bot-muted">更换 App ID 后需要重新绑定，周待办推送和 QQ 指令都会关闭。</p>}
          <button type="submit" className="primary-button" disabled={busy !== null || !dirty}>
            {busy === 'credentials' ? '正在保存…' : '保存凭据'}
          </button>
        </form>
        {feedback('credentials')}
      </section>

      <section aria-labelledby="qq-bot-target">
        <h3 id="qq-bot-target">接收目标</h3>
        <p className="qq-bot-muted">{settings.recipient_kind
          ? `已绑定${targetLabel[settings.recipient_kind]} ${settings.recipient_hint ?? ''}`
          : '尚未绑定'}</p>
        {settings.has_secret && !activeBinding && <div className="qq-bot-actions">
          <label className="qq-bot-target-kind">目标类型<select value={kind}
            onChange={event => setKind(event.target.value === 'private' ? 'private' : 'group')}
            disabled={busy !== null}>
            <option value="group">QQ群</option><option value="private">QQ 私聊</option>
          </select></label>
          <button type="button" onClick={beginBinding} disabled={busy !== null || dirty}>
            {busy === 'binding' ? '正在处理…' : bound ? '重新绑定' : '开始绑定'}
          </button>
        </div>}
        {!settings.has_secret && <p className="qq-bot-muted">保存 Bot 凭据后即可绑定。</p>}
        {binding && activeBinding && <div className="qq-bot-binding">
          {binding.status === 'connecting' && <p className="qq-bot-muted" role="status">正在连接 QQ…</p>}
          {binding.status === 'waiting' && <>
            <p>打开 QQ，{binding.kind === 'group' ? '在目标群里 @ Bot 并发送下方绑定码' : '在私聊中把下方绑定码发给 Bot'}。</p>
            <div className="qq-bot-code">
              <code aria-label="绑定码">{binding.code}</code>
              {navigator.clipboard && <button type="button" onClick={() => void copyCode(binding.code)}>
                {copied ? '已复制' : '复制绑定码'}
              </button>}
            </div>
            <p className="qq-bot-muted" role="status">等待 QQ 消息 · {formatBeijingDateTime(binding.expires_at)} 失效</p>
          </>}
          {binding.status === 'found' && <p role="status">已收到来自{targetLabel[binding.kind]} {binding.recipient_hint} 的绑定消息，更换目标后将自动关闭推送和指令，请测试后重新开启。</p>}
          <div className="qq-bot-actions">
            {binding.status === 'found' && <button type="button" className="primary-button"
              disabled={busy !== null} onClick={() => finishBinding(true)}>确认绑定</button>}
            <button type="button" disabled={busy !== null} onClick={() => finishBinding(false)}>取消绑定</button>
          </div>
        </div>}
        {binding?.status === 'expired' && <p role="status" className="qq-bot-muted">绑定码已过期，请重新开始。</p>}
        {binding?.status === 'failed' && <p role="alert" className="qq-bot-error">{binding.detail}</p>}
        {pollError && <p role="alert" className="qq-bot-error">{pollError}</p>}
        {bound && !activeBinding && <div className="qq-bot-test">
          <button type="button" disabled={busy !== null || dirty} onClick={() => void run('binding', async () => (
            await change<{ message: string }>('/test-message', 'POST')
          ).message)}>发送测试消息</button>
        </div>}
        {feedback('binding')}
      </section>

      <section aria-labelledby="qq-bot-weekly">
        <h3 id="qq-bot-weekly">周待办推送</h3>
        <p className="qq-bot-muted">每天北京时间 09:30 和 19:30 发送本周未办及今日已办。</p>
        <label className="qq-bot-toggle">
          <input type="checkbox" role="switch" checked={settings.weekly_todo_enabled}
            disabled={busy !== null || !bound} onChange={event => {
              const enabled = event.target.checked
              void run('weekly', async () => {
                setSettings(await change<Settings>('/weekly-todo', 'PUT', { enabled }))
                return enabled ? '周待办推送已开启。' : '周待办推送已关闭。'
              })
            }} />
          <span>开启周待办推送</span>
        </label>
        {settings.last_push && <p className="qq-bot-muted">上次推送 {formatBeijingDateTime(settings.last_push.slot)} · {settings.last_push.detail}</p>}
        {settings.next_push_at && <p className="qq-bot-muted">下次推送 {formatBeijingDateTime(settings.next_push_at)}</p>}
        {!bound && <p className="qq-bot-muted">绑定接收目标后即可开启。</p>}
        {feedback('weekly')}
      </section>

      <section aria-labelledby="qq-bot-commands">
        <h3 id="qq-bot-commands">QQ 指令</h3>
        <p className="qq-bot-muted">
          {settings.recipient_kind === 'group'
            ? '群成员可 @Bot 后用 /代办 或 /查账 提问，回复在群内可见。用 /代办 也可新增或修改周待办。'
            : settings.recipient_kind === 'private'
              ? '在已绑定的私聊里用 /代办 或 /查账 提问。用 /代办 也可新增或修改周待办。'
              : '绑定接收目标后即可开启。'}
        </p>
        <label className="qq-bot-toggle">
          <input type="checkbox" role="switch" checked={settings.commands_enabled}
            disabled={busy !== null || !bound || dirty || activeBinding} onChange={event => {
              const enabled = event.target.checked
              void run('commands', async () => {
                setSettings(await change<Settings>('/commands', 'PUT', { enabled }))
                return enabled ? 'QQ 指令已开启。' : 'QQ 指令已关闭。'
              })
            }} />
          <span>开启 QQ 指令</span>
        </label>
        {feedback('commands')}
        <div>
          <label className="qq-bot-toggle">
            <input type="checkbox" role="switch" checked={settings.natural_queries_enabled}
              aria-describedby="qq-bot-natural-queries-help"
              disabled={busy !== null || !bound || dirty || activeBinding || !settings.commands_enabled}
              onChange={event => {
                const enabled = event.target.checked
                void run('natural-queries', async () => {
                  setSettings(await change<Settings>('/natural-queries', 'PUT', { enabled }))
                  return enabled ? '自然对话查询已开启。' : '自然对话查询已关闭。'
                })
              }} />
            <span>开启自然对话查询</span>
          </label>
        </div>
        <p className="qq-bot-muted" id="qq-bot-natural-queries-help">
          {settings.recipient_kind === 'private'
            ? '开启后，直接在私聊发问题，就能查待办和账目。'
            : '开启后，在群里 @Bot 就能直接提问，例如「明天有什么安排？」或「瓷砖付了多少钱？」。'}
          通过自然提问可查询记录，需要修改时会提示可用入口。
        </p>
        {feedback('natural-queries')}
        <p className="qq-bot-muted">智能问答会将当前问题、近期问答和部分查询摘要发送给已配置的 MiMo。</p>
        <p className="qq-bot-muted">QQ 指令是总开关，关闭后暂停指令和自然对话查询。周待办推送由上方单独设置。</p>
      </section>
    </div>}
  </section>
}
