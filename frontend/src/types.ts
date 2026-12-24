export interface User {
  id: number
  email: string | null
  is_evaluation_user: boolean
}

export interface Profile {
  name: string | null
  delivery_address: string | null
  city: string | null
  latitude: string | number | null
  longitude: string | number | null
  diet: 'veg' | 'jain' | 'eggetarian' | 'nonveg'
  allergens: string[]
  default_budget: string | number | null
}

export interface Conversation {
  id: string
  title: string | null
  version: number
  created_at: string
  updated_at: string
}

export interface ChatMessage {
  id: number | string
  role: 'user' | 'assistant' | 'tool'
  content: string
  tool_name?: string | null
  tool_data?: Record<string, unknown> | null
  created_at?: string
}

export interface CartItem {
  dish_id: string
  restaurant_id: string
  restaurant_name?: string
  name: string
  quantity: number
  unit_price: string | number
  line_total: string | number
  dietary_category?: string
  jain_friendly?: boolean
  allergens: string[]
  spice_level?: number
}

export interface Cart {
  cart_id: number
  version: number
  items: CartItem[]
  subtotal: string | number
  delivery_fee: string | number
  total: string | number
}

export interface ApprovalPreview {
  approval_id: string
  items: Array<{
    dish_id?: string
    dish_name?: string
    name?: string
    restaurant_id?: string
    restaurant_name?: string
    quantity: number
    unit_price?: string | number
    line_total?: string | number
  }>
  subtotal?: string | number
  delivery_fee?: string | number
  total: string | number
  delivery_address: string
  estimated_delivery_minutes: number
  estimated_delivery_at?: string
  estimated_delivery_at_local?: string | null
  confirmation_expires_at?: string
  requires_second_approval: boolean
  second_approval_pending?: boolean
  allergen_note?: string | null
}

export interface OrderItem {
  dish_id: string
  dish_name: string
  restaurant_id: string | null
  restaurant_name: string | null
  quantity: number
  unit_price: string | number
  line_total: string | number
}

export type OrderStatus =
  | 'PLACED'
  | 'ACCEPTED'
  | 'PREPARING'
  | 'OUT_FOR_DELIVERY'
  | 'DELIVERED'
  | 'CANCELLED'

export interface Order {
  id: number
  status: OrderStatus
  subtotal: string | number
  delivery_fee: string | number
  total: string | number
  delivery_address: string
  expected_delivery_at: string | null
  status_updated_at: string | null
  items: OrderItem[]
}

export interface SseEvent<T = Record<string, unknown>> {
  event: string
  data: T
}

export interface ToolTrace {
  key: string
  tool: string
  status: 'running' | 'completed' | 'failed'
  startedAt: number
  latencyMs?: number
  summary?: string
}
