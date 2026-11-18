const fs=require('node:fs');const path=require('node:path');const os=require('node:os');const assert=require('node:assert/strict');
(async()=>{
 const {demoAssets}=await import('../scripts/demo-assets.mjs');
 const root=path.join(__dirname,'..');const assets=demoAssets(root);
 assert(assets.length>50);assert(assets.every(a=>a.name.startsWith('demo/')&&a.name.endsWith('.json')));
 const temporary=fs.mkdtempSync(path.join(os.tmpdir(),'chamchuri-demo-assets-'));
 try{
  fs.cpSync(path.join(root,'demo-data'),path.join(temporary,'demo-data'),{recursive:true});
  const data=path.join(temporary,'demo-data/demo');
  fs.writeFileSync(path.join(data,'private.sqlite3'),'PRIVATE DATABASE FIXTURE');
  fs.writeFileSync(path.join(data,'unapproved.json'),'PRIVATE NOTES FIXTURE');
  assert(!demoAssets(temporary).some(a=>a.name.includes('private')||a.name.includes('unapproved')));
  const target=path.join(data,'economics/S0.json');fs.appendFileSync(target,' ');
  assert.throws(()=>demoAssets(temporary),/hash mismatch/);
  fs.copyFileSync(path.join(root,'demo-data/demo/economics/S0.json'),target);
  const manifestPath=path.join(data,'manifest.json');const manifest=JSON.parse(fs.readFileSync(manifestPath));
  manifest.files['../private.sqlite3']='a'.repeat(64);fs.writeFileSync(manifestPath,JSON.stringify(manifest));
  assert.throws(()=>demoAssets(temporary),/Unapproved/);
  fs.writeFileSync(manifestPath,'{}');assert.throws(()=>demoAssets(temporary),/unsupported/);
  console.log('Demo build assets PASS: complete checked export, allowlist excludes private/stale files, tamper/path/manifest failures');
 }finally{
  const resolved=fs.realpathSync(temporary),tempParent=fs.realpathSync(os.tmpdir());
  if(path.dirname(resolved)!==tempParent||!path.basename(resolved).startsWith('chamchuri-demo-assets-'))throw Error('Unsafe temporary cleanup target');
  fs.rmSync(resolved,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
