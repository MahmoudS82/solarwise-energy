import {useEffect,useState} from 'react';

type Theme='light'|'dark';
const KEY='solarwise-theme';

// index.html applies the saved/system theme before first paint; this keeps it in sync.
function initial():Theme{
  const current=document.documentElement.dataset.theme;
  if(current==='light'||current==='dark')return current;
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches?'dark':'light';
}

export function ThemeToggle(){
  const [theme,setTheme]=useState<Theme>(initial);
  useEffect(()=>{
    document.documentElement.dataset.theme=theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content',theme==='dark'?'#0a1320':'#0f2b46');
  },[theme]);
  const next=theme==='dark'?'light':'dark';
  return <button type="button" className="theme-toggle" aria-label={`Switch to ${next} theme`} title={`Switch to ${next} theme`}
    onClick={()=>{setTheme(next);try{localStorage.setItem(KEY,next);}catch{/* private mode: keep for this visit */}}}>
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {theme==='dark'
        ?<><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></>
        :<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z"/>}
    </svg>
    <span>{theme==='dark'?'Light':'Dark'}</span>
  </button>;
}
