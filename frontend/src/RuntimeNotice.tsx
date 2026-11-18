import {useEffect,useState} from 'react';
import {DEMO_MODE} from './dataSource';

export default function RuntimeNotice(){
  const [runtime,setRuntime]=useState<any>(null),[failed,setFailed]=useState(false),[retry,setRetry]=useState(0);
  useEffect(()=>{
    if(DEMO_MODE)return;
    let disposed=false;
    const controller=new AbortController();
    setFailed(false);
    const timer=window.setTimeout(()=>controller.abort(),10000);
    fetch('/api/runtime',{signal:controller.signal}).then(async r=>{
      if(!r.ok)throw Error('Runtime status unavailable');
      return r.json();
    }).then(v=>{if(!disposed)setRuntime(v);}).catch(()=>{if(!disposed)setFailed(true);})
      .finally(()=>clearTimeout(timer));
    return()=>{disposed=true;controller.abort();clearTimeout(timer);};
  },[retry]);
  if(DEMO_MODE)return null;
  if(failed)return <div className="notice warning" role="status">Storage status unavailable. Durable saves have not been confirmed. <button className="text-button" onClick={()=>setRetry(x=>x+1)}>Retry storage status</button></div>;
  if(!runtime)return <div className="notice loading" role="status">Checking server storage status…</div>;
  if(runtime.hosting!=='vercel_functions')return null;
  return <div className="notice warning" role="status" data-testid="hosting-storage-notice"><strong>{runtime.interactive_storage_enabled?'Temporary interactive deployment — saves are not durable':'Persistent storage required'}</strong><p>{runtime.message}</p><p>Live Loads is unavailable on this host. Historical analysis and simulation results are not physical device controls.</p></div>;
}
