// Run offline with Node 24 via node --test.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {test} from 'node:test';
import worker from '../observer.mjs';

const config = JSON.parse(readFileSync(new URL('../wrangler.jsonc',import.meta.url)));
const [cron] = config.triggers.crons;
const minute = Date.UTC(2026, 11, 29, 15, 4);
function local(t) {
  const db = new DatabaseSync(':memory:');
  const dbBinding = {
    prepare(sql) {
      // D1 prepares statements on execution, in the order of the batch.
      let params = [];
      return {
        bind(...args) { params=args; return this; },
        first(col) { const result=db.prepare(sql).get(...params); return col?result?.[col]:result; },
        run() { return db.prepare(sql).run(...params); }
      };
    },
    batch(prepared) {
      db.exec('BEGIN');
      try { for(const p of prepared) p.run(); db.exec('COMMIT'); }
      catch (e) { db.exec('ROLLBACK'); throw e; }
    }
  };
  t.after(()=>db.close());
  const clock=t.mock.method(Date, 'now', ()=>minute+125000);
  const network=t.mock.method(globalThis, 'fetch', async ()=>new Response('', {status:503}));
  t.mock.method(console,'log',()=>{});
  return {
    db, clock, network,
    run:(scheduledTime,expr=cron)=>worker.scheduled({cron:expr,scheduledTime},{DB:dbBinding})
  };
}

test('the first sub-minute event creates the archive even during a GitHub outage',async t=>{
  const {db,run,network}=local(t);
  await run(minute+1);
  const first=db.prepare('SELECT * FROM mesures').get();
  assert.equal(first.slot,minute);
  assert.equal(first.reveil,minute+125000);
  assert.equal(first.etat,'unreachable');
  assert.equal(network.mock.callCount(),3);
  assert.ok(network.mock.calls.every(({arguments:[u,o]}) =>
    u.startsWith('https://raw.githubusercontent.com/Ritchy-jpg/NFL-Desk-Snapshots/') &&
    o.method==='GET' && o.redirect==='manual' && !o.body && !new Headers(o.headers).has('authorization')));
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM simulations').get().n,0);
});
test('retries within the same nominal minute preserve the first record',async t=>{
  const {db,run,clock}=local(t);
  await run(minute+1000);
  clock.mock.mockImplementation(()=>minute+128000);
  await run(minute+59999);
  assert.deepEqual(db.prepare('SELECT slot,reveil,doublons FROM mesures').all().map(r=>({...r})),
    [{slot:minute,reveil:minute+125000,doublons:1}]);
});
test('wrong minute, future time and unrelated schedule do not bootstrap or fetch',async t=>{
  const {db,run,network}=local(t);
  await assert.rejects(run(minute-1),/cron_minute/);
  await assert.rejects(run(minute+60000),/cron_minute/);
  await assert.rejects(run(minute+600000),/cron_timestamp/);
  await assert.rejects(run(minute,'*/10 * * * *'),/cron_expression/);
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM sqlite_master').get().n,0);
  assert.equal(network.mock.callCount(),0);
});
test('a different database remains intact',async t=>{
  const {db,run,network}=local(t);
  db.exec('CREATE TABLE other(v INTEGER); INSERT INTO other VALUES (1)');
  await assert.rejects(run(minute),/nouvelle base vide/);
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM sqlite_master').get().n,1);
  assert.equal(db.prepare('SELECT v FROM other').get().v,1);
  assert.equal(network.mock.callCount(),0);
});
test('failed initialization reports its stage without disclosing provider data',async()=>{
  const DB={prepare(){throw new Error('test-payload')}};
  await assert.rejects(worker.scheduled({scheduledTime:minute,cron},{DB}),
    e=>e.message==='NFL observation: d1_initialisation');
});
