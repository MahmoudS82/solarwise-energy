// The full Services deployment must not inherit an old demo build override.
import {spawnSync} from 'node:child_process';
for (const [program,args] of [
  ['node_modules/typescript/bin/tsc',['--noEmit']],
  ['node_modules/vite/bin/vite.js',['build']],
]) {
  const result=spawnSync(process.execPath,[program,...args],{stdio:'inherit',env:{...process.env,VITE_DEMO_MODE:'false'}});
  if(result.error)throw result.error;
  if(result.status!==0)process.exit(result.status??1);
}
