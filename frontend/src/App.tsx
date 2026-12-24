import { useEffect, useState } from 'react'
import { BrowserRouter, Link, NavLink, Outlet, Route, Routes, useLocation, useNavigate, useOutletContext } from 'react-router-dom'
import { Bot, ChevronDown, ClipboardList, LogOut, Menu, MessageSquarePlus, PanelRightClose, Settings2, ShoppingBag, Sparkles, X } from 'lucide-react'
import { errorMessage } from './api/client'
import { CartPanel } from './components/CartPanel'
import { ProtectedRoute } from './components/ProtectedRoute'
import { useAuth } from './contexts/useAuth'
import { AuthPage } from './pages/AuthPage'
import { ChatPage } from './pages/ChatPage'
import { OrdersPage } from './pages/OrdersPage'
import { ProfilePage } from './pages/ProfilePage'
import type { Conversation, Profile } from './types'

function AppShell() {
  const { request, user, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [selectedConversationId, setSelectedConversationId] = useState<string | null>(null)
  const [profile, setProfile] = useState<Profile | null>(null)
  const [cartRefreshKey, setCartRefreshKey] = useState(0)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [mobileCartOpen, setMobileCartOpen] = useState(false)
  const [shellError, setShellError] = useState('')
  const isChat = location.pathname === '/'

  useEffect(() => {
    let active = true
    Promise.all([
      request<{ items: Conversation[] }>('/chat/conversations'),
      request<Profile>('/users/me/profile'),
    ]).then(([chatList, userProfile]) => {
      if (!active) return
      setConversations(chatList.items)
      setProfile(userProfile)
    }).catch((cause) => {
      if (active) setShellError(errorMessage(cause))
    })
    return () => { active = false }
  }, [request])

  useEffect(() => {
    const refreshProfile = () => {
      request<Profile>('/users/me/profile')
        .then(setProfile)
        .catch((cause) => setShellError(errorMessage(cause)))
    }
    window.addEventListener('twiggy-profile-changed', refreshProfile)
    return () => window.removeEventListener('twiggy-profile-changed', refreshProfile)
  }, [request])

  const addConversation = (conversation: Conversation) => {
    setConversations((current) => [
      conversation,
      ...current.filter((item) => item.id !== conversation.id),
    ])
  }

  const onCartChanged = (invalidateApproval = true) => {
    setCartRefreshKey((value) => value + 1)
    if (invalidateApproval) window.dispatchEvent(new CustomEvent('twiggy-cart-changed'))
  }

  const newConversation = async () => {
    setShellError('')
    try {
      const conversation = await request<Conversation>('/chat/conversations', {
        method: 'POST',
        body: JSON.stringify({ title: 'New Genie chat' }),
      })
      addConversation(conversation)
      setSelectedConversationId(conversation.id)
      navigate('/')
      setMobileNavOpen(false)
    } catch (cause) {
      setShellError(errorMessage(cause))
    }
  }

  const signOut = () => {
    logout()
    navigate('/login', { replace: true })
  }

  const chatHref = (id: string) => {
    setSelectedConversationId(id)
    navigate('/')
    setMobileNavOpen(false)
  }

  return (
    <div className="app-frame">
      <button className="mobile-menu-button" aria-label="Open navigation" onClick={() => setMobileNavOpen(true)}><Menu /></button>
      <div className={`sidebar-backdrop ${mobileNavOpen ? 'visible' : ''}`} onClick={() => setMobileNavOpen(false)} />
      <aside className={`sidebar ${mobileNavOpen ? 'sidebar-open' : ''}`}>
        <Link className="brand" to="/" onClick={() => setMobileNavOpen(false)}><span className="brand-mark"><Sparkles size={18} /></span><span>Twiggy <b>Genie</b></span></Link>
        <button className="new-chat-button" onClick={() => void newConversation()}><MessageSquarePlus size={17} /> New chat</button>
        <div className="sidebar-label">YOUR SPACE</div>
        <nav className="main-nav" aria-label="Main navigation">
          <NavLink to="/" end onClick={() => setMobileNavOpen(false)}><Bot size={17} /> Genie chat</NavLink>
          <NavLink to="/orders" onClick={() => setMobileNavOpen(false)}><ClipboardList size={17} /> Orders</NavLink>
          <NavLink to="/profile" onClick={() => setMobileNavOpen(false)}><Settings2 size={17} /> Preferences</NavLink>
        </nav>
        <div className="sidebar-label recent-label">RECENT CONVERSATIONS</div>
        <div className="conversation-list">
          {conversations.map((conversation) => (
            <button className={`conversation-link ${selectedConversationId === conversation.id && isChat ? 'active' : ''}`} key={conversation.id} onClick={() => chatHref(conversation.id)}>
              <span className="conversation-dot" />{conversation.title || 'Food conversation'}
            </button>
          ))}
          {!conversations.length && <p className="sidebar-empty">Your chats will show up here.</p>}
        </div>
        <div className="sidebar-bottom">
          <Link to="/profile" className="user-chip" onClick={() => setMobileNavOpen(false)}>
            <span className="user-initial">{(profile?.name ?? user?.email ?? 'G').slice(0, 1).toUpperCase()}</span>
            <span><strong>{profile?.name || user?.email || 'Your profile'}</strong><small>{profile?.city || 'Set your preferences'}</small></span>
            <ChevronDown size={15} />
          </Link>
          <button className="logout-button" onClick={signOut}><LogOut size={15} /> Sign out</button>
        </div>
      </aside>

      <main className={`main-content ${isChat ? 'main-chat' : ''}`}>
        {shellError && <div className="shell-error" role="alert">{shellError}<button onClick={() => setShellError('')} aria-label="Dismiss error"><X size={15} /></button></div>}
        <Outlet context={{
          conversations,
          selectedConversationId,
          setSelectedConversationId,
          addConversation,
          onCartChanged,
        }} />
      </main>

      {isChat && (
        <div className={`cart-column ${mobileCartOpen ? 'cart-column-open' : ''}`}>
          <button className="cart-close mobile-only" aria-label="Close cart" onClick={() => setMobileCartOpen(false)}><PanelRightClose size={18} /></button>
          <CartPanel
            profile={profile}
            refreshKey={cartRefreshKey}
            onMutation={() => window.dispatchEvent(new CustomEvent('twiggy-cart-changed'))}
          />
        </div>
      )}
      {isChat && <button className="mobile-cart-button" onClick={() => setMobileCartOpen(true)}><ShoppingBag size={17} /> Cart <span>{cartRefreshKey > 0 ? 'Updated' : ''}</span></button>}
    </div>
  )
}

function RoutedChat() {
  const context = useOutletContext<{
    conversations: Conversation[]
    selectedConversationId: string | null
    setSelectedConversationId: (id: string) => void
    addConversation: (conversation: Conversation) => void
    onCartChanged: (invalidateApproval?: boolean) => void
  }>()
  return <ChatPage
    conversationId={context.selectedConversationId}
    conversations={context.conversations}
    onSelectConversation={context.setSelectedConversationId}
    onConversationCreated={context.addConversation}
    onCartChanged={context.onCartChanged}
  />
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/register" element={<AuthPage mode="register" />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route index element={<RoutedChat />} />
          <Route path="orders" element={<OrdersPage />} />
          <Route path="profile" element={<ProfilePage />} />
        </Route>
      </Route>
      <Route path="*" element={<AuthPage mode="login" />} />
    </Routes>
  )
}

export default function App() {
  return <BrowserRouter><AppRoutes /></BrowserRouter>
}
