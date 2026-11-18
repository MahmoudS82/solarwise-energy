// Only transport and lookup: every power/energy/bill/comparison value is Python output.
export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true';
const cache = new Map<string, any>();

async function jsonFile(path: string, signal?: AbortSignal) {
  if (cache.has(path)) return cache.get(path);
  const response = await fetch(`/demo/${path}`, {signal});
  if (!response.ok) throw new Error(`Precomputed demo file unavailable (${response.status}). Retry or regenerate the demo export.`);
  const text = await response.text();
  if(path!=='manifest.json') {
    const expected=cache.get('manifest.json')?.files?.[path];
    const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
    const actual=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
    if(!expected||actual!==expected)throw new Error('Precomputed demo data changed or is corrupt. Reload the page to use one export snapshot.');
  }
  let value;
  try {value=JSON.parse(text);} catch {throw new Error('Precomputed demo file is missing or invalid JSON.');}
  if (!signal?.aborted) cache.set(path, value);
  return value;
}

export const demoManifest = (signal?: AbortSignal) => jsonFile('manifest.json',signal);

export async function dataFetch(path: string, options?: RequestInit): Promise<Response> {
  if (!DEMO_MODE) return fetch(path, options);
  const signal = options?.signal || undefined;
  const method = options?.method || 'GET';
  const respond = (value: unknown, status=200) => new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}});
  if (method !== 'GET') return respond({detail:{message:'Demo is read-only; use the local application to edit or calculate.'}},403);
  const [route,query=''] = path.split('?');
  const parameters = new URLSearchParams(query);
  const manifest = await demoManifest(signal);
  if (manifest.schema_version !== 1 || manifest.mode !== 'precomputed_demo') throw new Error('Unsupported precomputed demo manifest.');
  if (route === '/api/economics/options') return respond({scenarios:manifest.scenarios});
  const scenario = parameters.get('scenario') || (route === '/api/overview'?'S0':'S1');
  if (!manifest.scenarios.some((s:any)=>s.id===scenario)) return respond({detail:{message:'This scenario is not included in the demo export.'}},404);
  if (route === '/api/overview') {
    const date = parameters.get('date') || '2019-04-29';
    if (!/^2019-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/.test(date) || date<manifest.period.from || date>manifest.period.to) {
      return respond({detail:{message:'No precomputed records for this date. Available period: 2019.'}},404);
    }
    const chunk = await jsonFile(`overview/${scenario}/${date.slice(0,7)}.json`,signal);
    const day = chunk.days?.[date];
    if (!day) return respond({detail:{message:'No precomputed records for this date.'}},404);
    return respond({...chunk.overview,...day,period:{...chunk.overview.period,selected_date:date}});
  }
  if (route === '/api/economics') {
    const baseline = parameters.get('baseline') || 'S0';
    if (!manifest.scenarios.some((s:any)=>s.id===baseline)) return respond({detail:{message:'Comparison baseline not exported.'}},404);
    const [a,b,comparisons] = await Promise.all([
      jsonFile(`economics/${baseline}.json`,signal), jsonFile(`economics/${scenario}.json`,signal),jsonFile('comparisons.json',signal),
    ]);
    return respond({baseline:a,scenario:b,comparison:comparisons[baseline][scenario],authoritative_currency:'THB',display_note:'Precomputed THB only; no live currency rates.'});
  }
  return respond({detail:{message:'This feature requires the local FastAPI application and is unavailable in the static demo.'}},403);
}
