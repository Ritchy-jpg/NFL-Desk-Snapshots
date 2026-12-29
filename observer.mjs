// Read-only public NFL observation. No HTTP handler, secrets or GitHub credentials.
const MIN = 60000;
const GAP = 45 * MIN;
const DAY = 1440 * MIN;
const PERIOD = 10 * MIN;
const CRON = '4,14,24,34,44,54 * * * *';
const ROOT = 'https://raw.githubusercontent.com/Ritchy-jpg/NFL-Desk-Snapshots/';
const FILES = ['main/output/gp_nfl_manifest.json','astra-live/live-status.json','astra-live/market-index.json'];

class Stop extends Error {}
function check(value, code = 'inconsistent') {
  if (!value) throw new Stop(code);
}

function utc(s) {
  check(typeof s === 'string' && /^\d{4}-\d\d-\d\dT[0-2]\d:[0-5]\d:[0-5]\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(s));
  const n = Date.parse(s);
  check(Number.isFinite(n) && new Date(n).toISOString().slice(0, 19) === s.slice(0, 19));
  return n;
}

function inspect([manifest, status, index], now) {
  const {gp, poly, processed, run_id} = index.timing;
  const digest = s => typeof s === 'string' && /^[a-f0-9]{64}$/.test(s);
  const count = n => Number.isSafeInteger(n) && n >= 0;
  check(index.league === 'NFL' && index.schema === 1 && status.schema === 1);
  check(count(status.sequence) && status.sequence > 0 && status.sequence === index.sequence);
  check(digest(status.head) && status.head === index.head &&
    status.at === index.as_of && processed === status.at && index.published_from === run_id &&
    typeof run_id === 'string' && /^[1-9]\d{0,18}$/.test(run_id));
  const liveTime = utc(processed);
  check(liveTime <= utc(index.timing.completed) && utc(index.timing.completed) <= now);
  if (gp.generated !== manifest.generated_at) {
    // During publication lag the public GP manifest can be newer than LIVE.
    // Keep the independently verifiable LIVE heartbeat, never simulate on it.
    return {reason:'unlinked',decision:liveTime,head:status.head,sequence:status.sequence};
  }
  check(index.limits.gp === 300 && index.limits.poly === 120);
  check(gp.status === 'ok' && gp.complete === true && index.source.gp.coverage === 'COMPLETE');
  check(gp.generated === manifest.generated_at && digest(manifest.coverage_sha256) &&
    ['gp_native_nfl_latest.csv','gp_main_nfl_latest.csv'].every(k => digest(manifest.files[k])));
  const [oldest, observed, generated, decision, done] =
    [gp.oldest, gp.latest, gp.generated, processed, index.timing.completed].map(utc);
  check(oldest <= observed && observed <= generated && generated <= decision && decision <= done && done <= now);
  // live-status.fresh counts distinct games in LIVE. The market index counts
  // open selections. These counters have different units, even on the same head.
  const fresh = index.source.gp.fresh;
  check(count(status.fresh) && status.fresh <= 48 && count(fresh) &&
    fresh === (index.source.gp.counts.OPEN ?? 0) &&
    (decision - observed <= 5 * MIN || (fresh === 0 && status.fresh === 0)));
  const gap = now - observed;
  const referenceOK = poly.status === 'ok' && utc(poly.started) <= utc(poly.ended) &&
    utc(poly.ended) <= decision && decision - utc(poly.started) <= 2 * MIN &&
    count(index.source.poly.fresh) && index.source.poly.fresh > 0 &&
    index.source.poly.coverage === 'COMPLETE';
  const staleOnly = decision - observed > 5 * MIN && fresh === 0 &&
    count(index.source.gp.counts.STALE) && index.source.gp.counts.STALE > 0;
  // A new LIVE commit is not a new GP observation. A missing LIVE publication
  // with a new manifest is an inconsistent snapshot, not another GP request.
  let reason = 'current';
  if (!referenceOK || (!staleOnly && !fresh)) reason = 'source_fault';
  else if (gap > GAP && now - generated > GAP) reason = 'missed';
  else if (gap > 5 * MIN) reason = 'aged';
  return {reason, observed, generated, decision, staleOnly, run: run_id,
    fresh, sequence: status.sequence, head: status.head};
}

// Fixed destinations only. Never follow a redirect or propagate credentials.
async function read(path) {
  const response = await fetch(ROOT+path, {method:'GET', redirect:'manual',
    cache:'no-store', signal:AbortSignal.timeout(8000), headers:{Accept:'application/json'}});
  check(response.status === 200, 'unreachable');
  const reader = response.body.getReader();
  const utf8 = new TextDecoder('utf-8', {fatal:true});
  let text = '', size = 0;
  while (true) {
    const {value, done} = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > 131072) {await reader.cancel(); throw new Stop('oversize');}
    text += utf8.decode(value, {stream:true});
  }
  return JSON.parse(text + utf8.decode());
}

// Only the first measurement per slot counts. All eligibility checks use
// information actually observed before the hypothetical start time.
const SAMPLE = `INSERT INTO mesures(slot,reveil,fin,etat,gp,manifeste,traitement,cycle,empreinte,prix_frais_au_traitement)
  VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(slot) DO UPDATE SET doublons=doublons+1`;
const SIMULATE = `INSERT OR IGNORE INTO simulations(gp,slot,instant)
 SELECT gp,slot,fin FROM mesures m
 WHERE slot=? AND etat='missed' AND reveil>=slot AND fin-slot<120000
 AND NOT EXISTS (SELECT 1 FROM simulations WHERE instant>=m.fin-2700000 OR gp>=m.gp)
 AND (SELECT count(*) FROM simulations WHERE instant>m.fin-86400000)<16
 AND NOT EXISTS (SELECT 1 FROM mesures WHERE slot<m.slot AND gp>m.gp)
 AND NOT EXISTS (SELECT 1 FROM mesures WHERE slot>m.slot)`;

// Materialized once per horizon. Only samples inside that window may be used
// to assess a simulation. A gap in observation cannot count as a recovery.
const REPORT = `INSERT OR IGNORE INTO bilans
 WITH windowed AS (
  SELECT *,reveil-slot AS retard FROM mesures
  WHERE slot>=?1 AND slot<?2 AND reveil<?2
 ), arrivals AS (
  SELECT *,row_number() OVER (ORDER BY retard) AS rang,
    count(*) OVER () AS n FROM windowed
 ), readable AS (
  SELECT * FROM windowed WHERE fin<?2 AND gp IS NOT NULL
 ), next_tick AS (
  SELECT s.*, (SELECT min(r.slot) FROM readable r WHERE r.slot>s.slot AND r.gp>s.gp) AS retour
  FROM simulations s WHERE s.slot>=?1 AND s.slot<?2 AND s.instant<?2
 ), scenario AS (
  SELECT x.*,
   CASE WHEN retour IS NOT NULL
     AND (SELECT count(*) FROM readable r WHERE r.slot>x.slot AND r.slot<=x.retour
      AND r.fin-r.slot<120000 AND r.gp>=x.gp)=(retour-x.slot)/600000
   THEN (SELECT gp FROM readable WHERE slot=x.retour)-instant END AS avance
  FROM next_tick x
 )
 SELECT ?3,?1,?2,?4,?3*6,count(*),?3*6-count(*),coalesce(sum(doublons),0),
   CAST(round(avg(CASE WHEN rang IN ((n+1)/2,(n+2)/2) THEN retard END)) AS INTEGER),
   max(CASE WHEN rang=(95*n+99)/100 THEN retard END),max(retard),
   count(*) FILTER(WHERE retard<60000),count(*) FILTER(WHERE retard>=120000),
   (SELECT count(*) FROM readable),
   (SELECT count(DISTINCT gp) FROM readable WHERE reveil-gp>2700000),
   (SELECT count(DISTINCT traitement) FROM windowed WHERE fin<?2 AND reveil-traitement>2700000),
   (SELECT round(max(reveil-gp)/60000.0,1) FROM readable),
   (SELECT count(DISTINCT gp) FROM readable WHERE etat='missed'),
   (SELECT count(*) FROM scenario),
   (SELECT count(*) FROM scenario WHERE avance IS NULL),
   (SELECT count(*) FROM scenario WHERE avance>180000),
   (SELECT count(*) FROM scenario WHERE avance>480000),
   (SELECT count(*)*2.75 FROM scenario),(SELECT count(*)*8 FROM scenario),0
 FROM arrivals`;


// Console Cloudflare : le premier passage prépare une base D1 dédiée et vide.
// Aucun autre objet utilisateur ne doit être présent au premier passage.
const DDL = [
  "CREATE TABLE phase (\n  id INTEGER PRIMARY KEY CHECK(id=1), premier_creneau INTEGER NOT NULL\n)",
  "CREATE TABLE mesures (\n  slot INTEGER PRIMARY KEY, reveil INTEGER NOT NULL, fin INTEGER NOT NULL,\n  etat TEXT NOT NULL, gp INTEGER, manifeste INTEGER, traitement INTEGER,\n  cycle INTEGER, empreinte TEXT, prix_frais_au_traitement INTEGER,\n  doublons INTEGER NOT NULL DEFAULT 0\n)",
  "CREATE INDEX date_gp ON mesures(gp,slot)",
  "CREATE TABLE simulations (\n  gp INTEGER PRIMARY KEY, slot INTEGER UNIQUE NOT NULL, instant INTEGER NOT NULL\n)",
  "CREATE INDEX date_simulation ON simulations(instant)",
  "CREATE TABLE bilans (\n  heures INTEGER PRIMARY KEY, debut INTEGER, fin INTEGER, produit INTEGER,\n  attendus INTEGER, recus INTEGER, manquants INTEGER, doublons INTEGER,\n  retard_mediane_ms INTEGER, retard_p95_ms INTEGER, retard_max_ms INTEGER,\n  moins_de_60s INTEGER, retards_120s INTEGER, controles_verifiables INTEGER,\n  incidents_gp INTEGER, incidents_live INTEGER, gp_age_max_min REAL,\n  occasions INTEGER, reprises_simulees INTEGER, non_concluantes INTEGER,\n  gain_de_temps_si_3min INTEGER, gain_de_temps_si_8min INTEGER,\n  minutes_estimees REAL, minutes_reservees INTEGER, minutes_reelles INTEGER\n)",
  "CREATE VIEW interruptions AS\n  WITH risques AS (\n    SELECT 'GP' AS flux,gp AS source,slot,reveil FROM mesures\n    WHERE reveil-gp>2700000\n    UNION ALL\n    SELECT 'LIVE',traitement,slot,reveil FROM mesures WHERE reveil-traitement>2700000\n  )\n  SELECT flux,source,source+2700000 AS seuil,MIN(reveil) AS detection,\n    MAX(reveil) AS derniere_detection,COUNT(*) AS constats,\n    ROUND((MAX(reveil)-source)/60000.0,1) AS age_max_min\n  FROM risques GROUP BY flux,source",
  "CREATE VIEW syntheses AS\n  SELECT heures, datetime(debut/1000,'unixepoch') AS debut_utc,\n    datetime(fin/1000,'unixepoch') AS fin_utc,datetime(produit/1000,'unixepoch') AS disponible_utc,\n    printf('%d sur %d contrôles, %d absents, %d doublons, %d vérifiables.',recus,attendus,manquants,doublons,controles_verifiables) AS couverture,\n    printf('Retard médian %d ms, p95 %d ms, maximum %d ms. %d sous 60 s.',retard_mediane_ms,retard_p95_ms,retard_max_ms,moins_de_60s) AS ponctualite,\n    printf('%d relevés GP et %d cycles LIVE de plus de 45 min. Âge GP maximal %s min.',incidents_gp,incidents_live,coalesce(gp_age_max_min,'indisponible')) AS interruptions,\n    printf('%d occasions, %d reprises simulées, %d sans conclusion. Avance possible pour %d si délai de 3 min et %d si délai de 8 min.',occasions,reprises_simulees,non_concluantes,gain_de_temps_si_3min,gain_de_temps_si_8min) AS scenario,\n    printf('%.2f min Slim estimées, %d min en hypothèse haute, 0 min Actions déclenchée.',minutes_estimees,minutes_reservees) AS quota\n  FROM bilans"
];
async function ready(db) {
  check(db && typeof db.prepare === 'function', 'DB manquante');
  const current = await db.prepare(
    "SELECT COUNT(*) AS n, sum(name='astra_observation_e7907c15' AND type='table') AS ok FROM sqlite_master WHERE name NOT GLOB 'sqlite_*' AND name NOT IN ('_cf_KV','_cf_METADATA')"
  ).first();
  if (current.ok === 1 && current.n === DDL.length+1) return;
  check(current.n===0,'Utiliser une nouvelle base vide exclusivement pour ASTRA');
  await db.batch([...DDL,'CREATE TABLE astra_observation_e7907c15 (version INTEGER)'].map(s=>db.prepare(s)));
}

// Cron selects a UTC minute. Keep the actual start and finish times for the
// latency calculation, including any seconds within the scheduled minute.
function scheduledSlot(controller, fired) {
  const {cron, scheduledTime} = controller;
  check(typeof cron === 'string' && cron.trim().replace(/\s+/g, ' ') === CRON, 'cron_expression');
  check(Number.isSafeInteger(scheduledTime) && scheduledTime > 0 &&
    scheduledTime <= fired, 'cron_timestamp');
  const slot = Math.floor(scheduledTime / MIN) * MIN;
  check(slot % PERIOD === 4 * MIN, 'cron_minute');
  return slot;
}

async function observe(controller, db) {
  const fired = Date.now(), slot = scheduledSlot(controller, fired);
  try {
    await ready(db);
  } catch (error) {
    if (error instanceof Stop) throw error;
    throw new Stop('d1_initialisation');
  }
  const query = (sql, ...args) => db.prepare(sql).bind(...args);
  let start = await db.prepare('SELECT premier_creneau FROM phase WHERE id=1').first('premier_creneau');
  if (start == null) {
    await query('INSERT OR IGNORE INTO phase VALUES(1,?)',slot).run();
    start = await db.prepare('SELECT premier_creneau FROM phase WHERE id=1').first('premier_creneau');
  }
  check(Number.isSafeInteger(start) && start<=slot,'anchor');
  let reportingError = false;
  if (slot>=start+DAY) {
    for (const hours of [24,168]) {
      const end = start+hours*60*MIN;
      if (slot<end) continue;
      try {
        if (!(await query('SELECT heures FROM bilans WHERE heures=?',hours).first())) {
          await query(REPORT,start,end,hours,fired).run();
        }
      } catch {
        reportingError = true; // Retry the report next slot, still record this sample.
      }
    }
  }
  if (slot>=start+7*DAY) { check(!reportingError, 'report'); return 'finished'; }
  let v;
  try {
    const snapshot = await Promise.all(FILES.map(read));
    v = inspect(snapshot, Date.now());
  } catch (e) {
    v = {reason:e instanceof Stop ? e.message : 'unverified'};
  }
  const done=Date.now();
  await db.batch([
    query(SAMPLE,slot,fired,done,v.reason,v.observed??null,v.generated??null,
      v.decision??null,v.sequence??null,v.head??null,v.fresh??null),
    query(SIMULATE,slot)
  ]);
  check(!reportingError, 'report');
  return v.reason;
}

export default {
  async scheduled(controller, env) {
    try {
      const status = await observe(controller,env.DB);
      console.log('NFL observation',status);
    } catch (error) {
      // Only fixed codes leave this module, never a remote error body.
      throw new Error('NFL observation: ' + (error instanceof Stop ? error.message : 'd1_operation'));
    }
  }
};
