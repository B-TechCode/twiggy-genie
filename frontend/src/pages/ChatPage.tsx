import { useEffect, useRef, useState } from 'react'
import { ArrowUp, Bot, Check, CircleAlert, LoaderCircle, MessageCircle, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ApprovalCard } from '../components/ApprovalCard'
import { AssistantMarkdown } from '../components/AssistantMarkdown'
import { PersistedToolSummary } from '../components/PersistedToolSummary'
import { ToolTrace } from '../components/ToolTrace'
import { ApiError, errorMessage } from '../api/client'
import { sendChatMessage, parseSseStream } from '../api/sse'
import { useAuth } from '../contexts/useAuth'
import type { ApprovalPreview, ChatMessage, Conversation, SseEvent, ToolTrace as ToolTraceModel } from '../types'
import { localTime } from '../utils/format'
import { applyToolEvent, canSubmitApproval, claimSingleFlight } from '../utils/state'

const suggestions = [
  'Find vegetarian food under ₹500.',
  'Show me Jain food options.',
  'Find food without declared peanuts.',
  'Show my cart.',
  'Track my latest order.',
]

interface ConversationDetail {
  id: string
  messages: ChatMessage[]
  pending_approval: {
    approval_id: string
    status: string
    preview: Record<string, unknown>
    expires_at: string
  } | null
}

interface ChatPageProps {
  conversationId: string | null
  conversations: Conversation[]
  onSelectConversation: (id: string) => void
  onConversationCreated: (conversation: Conversation) => void
  onCartChanged: (invalidateApproval?: boolean) => void
}

export function ChatPage({
  conversationId,
  conversations,
  onSelectConversation,
  onConversationCreated,
  onCartChanged,
}: ChatPageProps) {
  const { token, request, logout } = useAuth()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [loadedConversationId, setLoadedConversationId] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [streamNotice, setStreamNotice] = useState('')
  const [pendingApproval, setPendingApproval] = useState<ApprovalPreview | null>(null)
  const [approvalBusy, setApprovalBusy] = useState(false)
  const [approvalNotice, setApprovalNotice] = useState('')
  const [traces, setTraces] = useState<ToolTraceModel[]>([])
  const [activeOrder, setActiveOrder] = useState<Record<string, unknown> | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const controllerRef = useRef<AbortController | null>(null)
  const sendLock = useRef(false)
  const approvalLock = useRef(false)

  useEffect(() => {
    if (!conversationId) {
      return
    }
    if (sending) return
    const controller = new AbortController()
    request<ConversationDetail>(`/chat/conversations/${encodeURIComponent(conversationId)}`, {
      signal: controller.signal,
    }).then((detail) => {
      setMessages(detail.messages)
      setLoadedConversationId(conversationId)
      const pending = detail.pending_approval
      setPendingApproval(pending ? {
        ...(pending.preview as unknown as ApprovalPreview),
        approval_id: pending.approval_id,
        confirmation_expires_at: pending.expires_at,
        requires_second_approval: pending.status === 'WAITING_SECOND_APPROVAL'
          || Boolean((pending.preview as unknown as ApprovalPreview)?.requires_second_approval),
        second_approval_pending: pending.status === 'WAITING_SECOND_APPROVAL',
      } : null)
    }).catch((cause) => {
      if (!controller.signal.aborted) {
        setError(errorMessage(cause))
        setLoadedConversationId(conversationId)
      }
    })
    return () => controller.abort()
  }, [conversationId, request, sending])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, traces, pendingApproval])

  useEffect(() => () => controllerRef.current?.abort(), [])
  useEffect(() => {
    const invalidatePreview = () => {
      setPendingApproval(null)
      setApprovalNotice('Your cart changed. Request a new preview before approving an order.')
    }
    window.addEventListener('twiggy-cart-changed', invalidatePreview)
    return () => window.removeEventListener('twiggy-cart-changed', invalidatePreview)
  }, [])
  useEffect(() => {
    const invalidatePreview = () => {
      setPendingApproval(null)
      setApprovalNotice('Your delivery preferences changed. Request a fresh preview before approving.')
    }
    window.addEventListener('twiggy-profile-changed', invalidatePreview)
    return () => window.removeEventListener('twiggy-profile-changed', invalidatePreview)
  }, [])

  const createConversation = async (firstMessage: string) => {
    const created = await request<Conversation>('/chat/conversations', {
      method: 'POST',
      body: JSON.stringify({ title: firstMessage.slice(0, 80) }),
    })
    onConversationCreated(created)
    onSelectConversation(created.id)
    return created.id
  }

  const consumeEvent = (item: SseEvent, assistantId: string) => {
    const data = item.data as Record<string, unknown>
    switch (item.event) {
      case 'message_start':
        break
      case 'message_delta': {
        const delta = typeof data.delta === 'string' ? data.delta : ''
        setMessages((current) => current.map((message) =>
          message.id === assistantId ? { ...message, content: message.content + delta } : message))
        break
      }
      case 'tool_call_started':
        setTraces((current) => applyToolEvent(current, 'started', data))
        break
      case 'tool_call_completed':
        setTraces((current) => applyToolEvent(current, 'completed', data))
        break
      case 'tool_call_failed':
        setTraces((current) => applyToolEvent(current, 'failed', data))
        break
      case 'approval_required':
        setPendingApproval(data as unknown as ApprovalPreview)
        setApprovalNotice('')
        break
      case 'clarification_required':
        if (typeof data.question === 'string') {
          setMessages((current) => current.map((message) =>
            message.id === assistantId && !message.content
              ? { ...message, content: data.question as string }
              : message))
        }
        break
      case 'cart_updated':
        setPendingApproval(null)
        setApprovalNotice('Your cart changed. Review a fresh order preview before approving.')
        onCartChanged()
        break
      case 'order_placed':
        setActiveOrder((data.order ?? null) as Record<string, unknown> | null)
        setPendingApproval(null)
        onCartChanged(false)
        break
      case 'error':
        setStreamNotice(typeof data.message === 'string' ? data.message : 'Genie could not complete this request.')
        break
      case 'done':
        if (data.status === 'error') setStreamNotice((current) => current || 'This response ended with an error.')
        break
      default:
        break
    }
  }

  const send = async (messageText = draft) => {
    const content = messageText.trim()
    if (!content || !token || !claimSingleFlight(sendLock, sending)) return
    setSending(true)
    setError('')
    setStreamNotice('')
    setApprovalNotice('')
    setActiveOrder(null)
    setTraces([])
    setDraft('')
    const userId = `user-${Date.now()}`
    const assistantId = `assistant-${Date.now()}`
    setMessages((current) => [
      ...current,
      { id: userId, role: 'user', content },
      { id: assistantId, role: 'assistant', content: '' },
    ])
    const controller = new AbortController()
    controllerRef.current = controller
    try {
      let currentId = conversationId
      if (!currentId) currentId = await createConversation(content)
      const response = await sendChatMessage(currentId, content, token, controller.signal)
      let sawDone = false
      for await (const event of parseSseStream(response.body!)) {
        consumeEvent(event, assistantId)
        if (event.event === 'done') sawDone = true
      }
      if (!sawDone) setStreamNotice('The connection ended before Genie confirmed completion. Check your chat before sending again.')
    } catch (cause) {
      if (controller.signal.aborted) return
      if (cause && typeof cause === 'object' && 'status' in cause && cause.status === 401) {
        logout()
        setError('Your session expired. Sign in again to continue.')
      } else setError(errorMessage(cause))
    } finally {
      if (controllerRef.current === controller) controllerRef.current = null
      sendLock.current = false
      setSending(false)
    }
  }

  const decideApproval = async (approved: boolean) => {
    if (!pendingApproval || !claimSingleFlight(approvalLock, approvalBusy)) return
    if (approved && !canSubmitApproval(false, pendingApproval.confirmation_expires_at)) {
      approvalLock.current = false
      return
    }
    setApprovalBusy(true)
    setApprovalNotice('')
    setError('')
    try {
      const result = await request<{
        status: string
        message?: string
        approval_id?: string
        order?: Record<string, unknown>
      }>(`/chat/conversations/${encodeURIComponent(conversationId ?? '')}/approve`, {
        method: 'POST',
        body: JSON.stringify({ approval_id: pendingApproval.approval_id, approved }),
      })
      if (result.status === 'WAITING_SECOND_APPROVAL') {
        setPendingApproval((current) => current ? {
          ...current,
          requires_second_approval: true,
          second_approval_pending: true,
        } : null)
        setApprovalNotice(result.message ?? 'A separate second approval is required. Review the same order and confirm again.')
      } else if (result.status === 'PLACED') {
        setPendingApproval(null)
        setActiveOrder(result.order ?? null)
        setApprovalNotice('Order placed successfully.')
        onCartChanged(false)
      } else if (result.status === 'UNKNOWN') {
        setPendingApproval(null)
        setApprovalNotice(result.message ?? 'The order result is being reconciled. Do not submit another order yet.')
      } else {
        setPendingApproval(null)
        setApprovalNotice(approved ? 'Approval is no longer active. Refresh the conversation before continuing.' : 'Order rejected. Your cart has not been placed.')
      }
    } catch (cause) {
      if (cause instanceof ApiError && ['APPROVAL_EXPIRED', 'APPROVAL_INVALIDATED', 'APPROVAL_REPLAYED', 'APPROVAL_NOT_PENDING'].includes(cause.code ?? '')) {
        setPendingApproval(null)
        setApprovalNotice(cause.message)
        return
      }
      setError(errorMessage(cause))
    } finally {
      approvalLock.current = false
      setApprovalBusy(false)
    }
  }

  const activeConversation = conversations.find((item) => item.id === conversationId)
  const orderId = activeOrder?.id
  const loadingHistory = Boolean(conversationId && loadedConversationId !== conversationId)

  return (
    <section className="chat-panel">
      <header className="chat-header">
        <div className="genie-avatar"><Sparkles size={18} /></div>
        <div><h1>{activeConversation?.title || 'Your food, your way'}</h1><p>Genie checks your saved preferences as it searches.</p></div>
        <span className="secure-indicator"><span /> Preferences active</span>
      </header>
      <div className="chat-scroll" ref={scrollRef}>
        {loadingHistory ? <div className="empty-chat"><LoaderCircle className="spin" /> Loading conversation…</div> : messages.length === 0 ? (
          <div className="welcome-state">
            <div className="welcome-icon"><Sparkles size={27} /></div>
            <span className="eyebrow">Your personal food companion</span>
            <h2>What sounds good today?</h2>
            <p>Tell me what you’re craving, and I’ll find options that fit your preferences.</p>
            <div className="suggestion-grid">
              {suggestions.map((suggestion) => <button key={suggestion} onClick={() => void send(suggestion)} disabled={sending}>{suggestion}</button>)}
            </div>
            <p className="allergen-note centered">I use the catalogue’s declared allergen data to filter foods. Cross-contact information is unavailable.</p>
          </div>
        ) : (
          <div className="message-list">
            {messages.map((message) => message.role === 'tool' ? (
              <PersistedToolSummary
                key={message.id}
                toolName={message.tool_name}
                content={message.content}
                data={message.tool_data}
              />
            ) : (
              <article className={`message message-${message.role}`} key={message.id}>
                {message.role === 'assistant' && <div className="message-avatar"><Bot size={16} /></div>}
                <div className="message-body">
                  {message.content ? (
                    message.role === 'assistant'
                      ? <AssistantMarkdown content={message.content} />
                      : <p>{message.content}</p>
                  ) : message.role === 'assistant' && sending && <span className="typing"><i /><i /><i /></span>}
                  {message.role === 'assistant' && traces.length > 0 && message.id === messages[messages.length - 1]?.id && (
                    <div className="trace-list">{traces.map((trace) => <ToolTrace trace={trace} key={trace.key} />)}</div>
                  )}
                </div>
              </article>
            ))}
            {pendingApproval && <ApprovalCard preview={pendingApproval} busy={approvalBusy} onDecide={(approved) => void decideApproval(approved)} />}
            {approvalNotice && <div className="notice" role="status">{approvalNotice}</div>}
            {activeOrder && (
              <div className="order-success" role="status"><Check size={18} /><span>Order {String(orderId ?? '')} · {String(activeOrder.status ?? 'PLACED')}<small>Track it from <Link to="/orders">Order history</Link>.</small></span></div>
            )}
            {streamNotice && <div className="notice" role="status">{streamNotice} Review your conversation before manually retrying; an interrupted request is never replayed automatically.</div>}
            {messages.at(-1)?.created_at && <div className="message-time">{localTime(messages.at(-1)?.created_at)}</div>}
          </div>
        )}
        {error && <div className="inline-error" role="alert"><CircleAlert size={15} /> {error}</div>}
      </div>
      {messages.length > 0 && !sending && !pendingApproval && (
        <div className="quick-prompts">{suggestions.slice(0, 3).map((item) => <button key={item} onClick={() => void send(item)}>{item}</button>)}</div>
      )}
      <form className="composer" onSubmit={(event) => { event.preventDefault(); void send() }}>
        <label className="sr-only" htmlFor="genie-message">Message Genie</label>
        <textarea id="genie-message" value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); void send() }
        }} maxLength={4000} rows={1} placeholder="Ask Genie to find your next meal…" disabled={sending} />
        <button type="submit" className="send-button" aria-label="Send message" disabled={sending || !draft.trim()}>
          {sending ? <LoaderCircle className="spin" size={18} /> : <ArrowUp size={19} />}
        </button>
      </form>
      <p className="composer-footnote"><MessageCircle size={13} /> Genie uses catalogue information. Always verify allergy details directly with the restaurant.</p>
    </section>
  )
}
