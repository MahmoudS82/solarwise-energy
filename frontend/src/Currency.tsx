import {createContext, useContext, useEffect, useRef, useState, type ReactNode} from 'react';
import {DEMO_MODE} from './dataSource';
import {ThemeToggle} from './Theme';

type Display = {currency:string; requested_currency:string; thb_rate:number; status:string; message:string; snapshot:any};
type Context = {display:Display; requested:string; busy:boolean; online:boolean; select:(v:string)=>void; refresh:()=>void; money:(v:number|null|undefined)=>string};
const native:Display={currency:'THB',requested_currency:'THB',thb_rate:1,status:'native',message:'Authoritative project currency. Input editors always remain THB.',snapshot:null};
const CurrencyContext=createContext<Context>(null!);
export const useCurrency=()=>useContext(CurrencyContext);

export function CurrencyProvider({children}:{children:ReactNode}) {
  const [requested,setRequested]=useState('THB'),[display,setDisplay]=useState<Display>(native),[busy,setBusy]=useState(false),[reload,setReload]=useState(0),[online,setOnline]=useState(navigator.onLine);
  const snapshot=useRef<string|null>(null);
  useEffect(()=>{const update=()=>setOnline(navigator.onLine);window.addEventListener('online',update);window.addEventListener('offline',update);return()=>{window.removeEventListener('online',update);window.removeEventListener('offline',update);};},[]);
  useEffect(()=>{
    if(DEMO_MODE){setDisplay(native);setBusy(false);return;}
    if(requested==='THB'){setDisplay(native);setBusy(false);return;}
    if(!online){setBusy(false);setDisplay(old=>old.snapshot?.thb_display_rates?.[requested] ? {...old,currency:requested,requested_currency:requested,thb_rate:old.snapshot.thb_display_rates[requested],status:'stale',message:'Offline. Cached snapshot retained; current-rate refresh unavailable.'}:{...native,requested_currency:requested,status:'unavailable',message:'Offline. No usable currency snapshot; display retained in THB.'});return;}
    const controller=new AbortController();let disposed=false;setBusy(true);
    const timer=window.setTimeout(()=>controller.abort(),22000);
    fetch(`/api/fx/display?currency=${requested}${snapshot.current ? `&snapshot_id=${snapshot.current}`:''}`,{signal:controller.signal})
      .then(async r=>{const value=await r.json();if(!r.ok)throw new Error(value.detail?.message||'FX request failed');return value;})
      .then(value=>{if(!disposed){setDisplay(value);if(value.snapshot?.id)snapshot.current=value.snapshot.id;}})
      .catch(e=>{if(!disposed)setDisplay(old=>old.snapshot?.thb_display_rates?.[requested]?{...old,currency:requested,requested_currency:requested,thb_rate:old.snapshot.thb_display_rates[requested],status:'stale',message:`FX request failed; cached snapshot retained. ${e.message}`}:{...native,requested_currency:requested,status:'unavailable',message:`Conversion unavailable; display retained in THB. ${e.name==='AbortError'?'Request timed out.':e.message}`});})
      .finally(()=>{window.clearTimeout(timer);if(!disposed)setBusy(false);});
    return()=>{disposed=true;controller.abort();window.clearTimeout(timer);};
  },[requested,reload,online]);
  const money=(v:number|null|undefined)=>v==null?'Unavailable / missing':`${display.currency} ${new Intl.NumberFormat('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}).format(v*display.thb_rate)}`;
  return <CurrencyContext.Provider value={{display,requested,busy,online,select:setRequested,refresh:()=>{snapshot.current=null;setReload(v=>v+1);},money}}>{children}</CurrencyContext.Provider>;
}

export function CurrencyToolbar(){
  const {display,requested,busy,online,select,refresh}=useCurrency();
  if(DEMO_MODE)return <section className="currency-bar demo-banner" aria-label="Precomputed demo"><strong>Demo — precomputed results</strong><span>Read only · THB · no live FX. Editing and calculations remain in the local application.</span><ThemeToggle/></section>;
  return <section className="currency-bar" aria-label="Shared currency display"><div className="currency-controls"><label>Display currency<select aria-label="Display currency" value={requested} disabled={busy} onChange={e=>select(e.target.value)}>{['THB','EGP','USD'].map(c=><option key={c}>{c}</option>)}</select></label><span>Showing <strong>{display.currency}</strong> · input editors and calculations stay THB</span>{requested!=='THB'&&<button disabled={busy||!online} onClick={refresh}>Refresh rates</button>}<ThemeToggle/></div>
    {busy&&<p role="status">Loading currency snapshot… figures retain their labelled prior currency.</p>}
    {(display.status==='stale'||display.status==='unavailable')&&<p role="alert" className="fx-warning">{display.status==='stale'?'Stale FX snapshot. Using cached conversion rates.':'Currency conversion unavailable. Showing THB.'} {!online?'Offline — reconnect to refresh.':'Use Refresh rates to retry.'}</p>}
  </section>;
}
