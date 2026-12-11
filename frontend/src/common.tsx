import { AlertCircle, ArrowUpRight, Coffee, CookingPot, Croissant, CupSoda, LoaderCircle, Salad, Soup, Store, Utensils } from 'lucide-react'
import { ApiError, dateTime } from './api'

export function Loading({ label = 'Loading cases…' }: {label?: string}) {
  return <div className="empty" role="status"><LoaderCircle size={22} className="animate-spin"/>{label}</div>
}

export function Problem({error, retry}: {error: Error; retry: () => void}) {
  const conflict = error instanceof ApiError && error.code === 'conflict' && error.changedAt
  const reload = conflict || (error instanceof ApiError && ['write_unconfirmed','already_claimed'].includes(error.code))
  return <div className="notice" role="alert">
    <AlertCircle size={18}/>
    <div className="flex-1">{conflict ? `Changed by ${error.changedBy} at ${dateTime(conflict)}.` : error.message}</div>
    <button onClick={retry} className="link">{reload ? 'Reload' : 'Retry'}</button>
  </div>
}

export function RestaurantIcon({name}: {name: string}) {
  const [Icon, color] =
    /coffee|cafe|tea house/i.test(name) ? [Coffee, 'sand'] :
    /bakery/i.test(name) ? [Croissant, 'sand'] :
    /sushi|pho|ramen|noodles/i.test(name) ? [Soup, 'lilac'] :
    /pizza|dumplings|hot pot/i.test(name) ? [CookingPot, 'peach'] :
    /boba/i.test(name) ? [CupSoda, 'aqua'] :
    /bistro|kitchen/i.test(name) ? [Salad, 'mint'] :
    /bbq|grill/i.test(name) ? [Utensils, 'blue'] : [Store, 'mint']
  return <span className={'restaurant-icon ' + color}><Icon size={19} strokeWidth={1.8}/></span>
}

export function Initials({ name }: { name: string }) {
  return <span className="avatar" aria-hidden="true">{name.split(' ').slice(0,2).map(n => n[0]).join('')}</span>
}

export function CaseShortcut({href}: {href: string}) {
  return <a className="link inline-flex items-center gap-1" href={href}>Open case <ArrowUpRight size={15}/></a>
}
