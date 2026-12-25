import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Save, ShieldCheck } from 'lucide-react'
import { errorMessage } from '../api/client'
import { useAuth } from '../contexts/useAuth'
import type { Profile } from '../types'

const dietOptions = [
  { value: 'veg', label: 'Vegetarian' },
  { value: 'jain', label: 'Jain' },
  { value: 'eggetarian', label: 'Eggetarian' },
  { value: 'nonveg', label: 'Non-vegetarian' },
] as const
const cityOptions = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']

export function ProfilePage() {
  const { request } = useAuth()
  const navigate = useNavigate()
  const [profile, setProfile] = useState<Profile | null>(null)
  const [form, setForm] = useState({
    name: '',
    delivery_address: '',
    city: '',
    latitude: '',
    longitude: '',
    diet: 'veg',
    allergens: '',
    default_budget: '',
  })
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    request<Profile>('/users/me/profile').then((value) => {
      setProfile(value)
      setForm({
        name: value.name ?? '',
        delivery_address: value.delivery_address ?? '',
        city: value.city ?? '',
        latitude: value.latitude == null ? '' : String(value.latitude),
        longitude: value.longitude == null ? '' : String(value.longitude),
        diet: value.diet,
        allergens: value.allergens.join(', '),
        default_budget: value.default_budget == null ? '' : String(value.default_budget),
      })
    }).catch((cause) => setError(errorMessage(cause)))
  }, [request])

  const update = (key: keyof typeof form, value: string) => {
    setSaved(false)
    setForm((current) => ({ ...current, [key]: value }))
  }


  const save = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError('')
    setSaved(false)

    if (Boolean(form.latitude) !== Boolean(form.longitude)) {
      setError('Enter both location coordinates, or leave both blank.')
      return
    }

    setBusy(true)

    const isFirstSetup =
      profile !== null &&
      (!profile.city || !profile.delivery_address)

    try {
      const payload = {
        name: form.name.trim() || null,
        delivery_address: form.delivery_address.trim() || null,
        city: form.city || null,
        latitude: form.latitude ? Number(form.latitude) : null,
        longitude: form.longitude ? Number(form.longitude) : null,
        diet: form.diet,
        allergens: form.allergens.split(',').map((value) => value.trim()).filter(Boolean),
        default_budget: form.default_budget ? Number(form.default_budget) : null,
      }

      const updated = await request<Profile>('/users/me/profile', {
        method: 'PATCH',
        body: JSON.stringify(payload),
      })

      setProfile(updated)
      window.dispatchEvent(new CustomEvent('twiggy-profile-changed'))
      setSaved(true)

      if (isFirstSetup && updated.city && updated.delivery_address) {
        navigate('/', { replace: true })
      }
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }


  return (
    <section className="content-page">
      <div className="page-heading"><span className="eyebrow">Make it yours</span><h1>Profile & preferences</h1><p>Genie uses these saved details to guide food suggestions and checkout.</p></div>
      <div className="profile-security"><ShieldCheck size={18} /><span>Your dietary preferences and declared allergens are enforced again by the backend.</span></div>
      <form className="profile-form" onSubmit={(event) => void save(event)}>
        <div className="form-section"><h2>About you</h2>
          <label>Full name<input maxLength={200} value={form.name} onChange={(event) => update('name', event.target.value)} /></label>
          <label>Delivery address<textarea maxLength={2000} rows={3} value={form.delivery_address} onChange={(event) => update('delivery_address', event.target.value)} placeholder="House, street and area" /></label>
          <label>City<select value={form.city} onChange={(event) => update('city', event.target.value)}><option value="">Choose a city</option>{cityOptions.map((city) => <option key={city}>{city}</option>)}</select></label>
          <div className="form-grid">
            <label>Latitude<input type="number" min="-90" max="90" step="any" value={form.latitude} onChange={(event) => update('latitude', event.target.value)} placeholder="Optional" /></label>
            <label>Longitude<input type="number" min="-180" max="180" step="any" value={form.longitude} onChange={(event) => update('longitude', event.target.value)} placeholder="Optional" /></label>
          </div>
        </div>
        <div className="form-section"><h2>Food preferences</h2>
          <label>Dietary preference<select value={form.diet} onChange={(event) => update('diet', event.target.value)}>{dietOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
          <label>Allergens to avoid<input value={form.allergens} onChange={(event) => update('allergens', event.target.value)} placeholder="e.g. peanuts, dairy (comma separated)" /><small>Catalogue allergen declarations can filter results but cannot provide cross-contact information.</small></label>
          <label>Default budget (₹)<input type="number" min="0" step="0.01" value={form.default_budget} onChange={(event) => update('default_budget', event.target.value)} placeholder="Optional" /></label>
        </div>
        {error && <p className="inline-error" role="alert">{error}</p>}
        {saved && <p className="save-success" role="status">Preferences saved.</p>}
        <button className="button-primary" type="submit" disabled={busy || !profile}><Save size={16} /> {busy ? 'Saving…' : 'Save preferences'}</button>
      </form>
    </section>
  )
}
