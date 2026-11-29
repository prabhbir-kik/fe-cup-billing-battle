/* RelayCloud billing review engine.
 * Deterministic and dependency-free: the same file runs in the browser app (billing-review.html)
 * and headless (cli.js under macOS jsc or node). No AI runs inside the engine.
 *
 * Money is held as integer cents; rates as integer micro-USD. Rounding is half up, once, where
 * START_HERE says to round. Every result carries evidence: file name + CSV line number + key.
 */
(function (root) {
'use strict';

// ---------------------------------------------------------------- utilities
function parseCSV(text) {
  if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1);
  const rows = []; let row = [], f = '', q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += c; continue; }
    if (c === '"') q = true;
    else if (c === ',') { row.push(f); f = ''; }
    else if (c === '\n') { row.push(f); rows.push(row); row = []; f = ''; }
    else if (c !== '\r') f += c;
  }
  if (f !== '' || row.length) { row.push(f); rows.push(row); }
  const header = rows.shift() || [];
  const recs = [];
  rows.forEach((r, i) => {
    if (r.length === 1 && r[0] === '') return;
    const o = { _line: i + 2, _width: r.length };
    header.forEach((h, j) => { o[h] = r[j] === undefined ? '' : r[j]; });
    recs.push(o);
  });
  return { header, rows: recs };
}

// decimal string -> integer scaled by 10^scale (exact; extra digits round half up)
function scaled(s, scale) {
  s = String(s).trim(); if (s === '') return null;
  const neg = s[0] === '-'; if (neg || s[0] === '+') s = s.slice(1);
  let [ip, fp = ''] = s.split('.');
  let v;
  if (fp.length > scale) { v = Number((ip || '0') + fp.slice(0, scale)); if (fp[scale] >= '5') v += 1; }
  else v = Number((ip || '0') + fp.padEnd(scale, '0'));
  return neg ? -v : v;
}
const cents = s => scaled(s, 2);
const microUSD = s => scaled(s, 6);
// integer division rounded half up (half away from zero for negatives)
function divRound(n, d) { return n >= 0 ? Math.floor((2 * n + d) / (2 * d)) : -Math.floor((-2 * n + d) / (2 * d)); }
const fmtUSD = c => (c < 0 ? '-' : '') + '$' + (Math.abs(c) / 100).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmtRate = m => '$' + (m / 1e6).toFixed(m % 10000 === 0 ? 2 : 4);
const dayNo = d => Math.round(Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10)) / 864e5);
const dateFromNo = n => new Date(n * 864e5).toISOString().slice(0, 10);
const localDate = ts => String(ts).slice(0, 10);           // normalised service boundaries are local midnight
const epoch = ts => Date.parse(ts);
function addMonths(d, n) {
  const y = +d.slice(0, 4), m = +d.slice(5, 7) - 1 + n, day = +d.slice(8, 10);
  const yy = y + Math.floor(m / 12), mm = ((m % 12) + 12) % 12;
  const last = new Date(Date.UTC(yy, mm + 1, 0)).getUTCDate();
  return `${yy}-${String(mm + 1).padStart(2, '0')}-${String(Math.min(day, last)).padStart(2, '0')}`;
}
const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const periodLabel = ym => `${MON[+ym.slice(5, 7) - 1]} ${ym.slice(0, 4)}`;
const FULLMON = ['January','February','March','April','May','June','July','August','September','October','November','December'];
const monthName = ym => FULLMON[+ym.slice(5, 7) - 1];
const overlapDays = (a0, a1, b0, b1) => Math.max(0, Math.min(dayNo(a1), dayNo(b1)) - Math.max(dayNo(a0), dayNo(b0)));
const ev = (file, line, key, detail) => ({ file, line, key, detail });

// ---------------------------------------------------------------- input schema (START_HERE file dictionary)
const SCHEMA = {
  'contract_register.csv': ['document_id','contract_id','salesforce_account_id','document_type','document_filename','signed_at','effective_from','effective_to','supersedes_document_id','billing_loaded_at','approval_reference'],
  'netsuite_gl_detail.csv': ['Internal ID','Line ID','Transaction Type','Document Number','Date','Posting Period','Account Number','Customer Internal ID','Debit','Credit','Memo','External Source ID','Revenue Plan ID','Created At'],
  'netsuite_opening_balances.csv': ['Customer Internal ID','Account Number','Account Name','As Of Date','Debit Balance','Credit Balance','Source Reference'],
  'netsuite_revenue_plan_detail.csv': ['Revenue Plan ID','Revenue Element ID','Customer Internal ID','Source Document ID','Plan Type','Recognition Start','Recognition End Exclusive','Posting Period','Planned Amount','Recognized Amount','Journal Internal ID','Plan Updated At'],
  'product_account_mapping.csv': ['product_account_id','salesforce_account_id','account_label','effective_from','effective_to','mapping_updated_at'],
  'product_usage.csv': ['record_id','product_account_id','sku','service_date','units','ingested_at','record_status','replaces_record_id','batch_id'],
  'salesforce_accounts.csv': ['AccountId','AccountName','ParentId','BillingCountry','StripeCustomerId__c','NetSuiteCustomerInternalId__c','AccountOwner'],
  'stripe_credit_note_lines.csv': ['id','credit_note_id','invoice_line_item_id','description','amount','quantity','service_start','service_end_exclusive','service_period_source'],
  'stripe_credit_notes.csv': ['id','number','invoice_id','customer_id','status','created','voided_at','currency','amount','reason'],
  'stripe_invoice_lines.csv': ['id','invoice_id','description','product_id','price_id','quantity','unit_amount_decimal','amount','discount_amount','period_start','period_end','proration'],
  'stripe_invoices.csv': ['id','number','customer_id','status','created','finalized_at','currency','subtotal','total_discount_amount','total','source_system'],
  'usage_batch_controls.csv': ['service_date','batch_id','distinct_active_record_count','active_units_total','extracted_at'],
  'contract_terms.csv': ['term_line_id','contract_id','salesforce_account_id','document_id','term','value','unit','effective_from','effective_to_exclusive','billing_frequency','billing_anchor_day','source_page','source_quote','extracted_by','reviewed_by'],
  'approvals.csv': ['message_id','sent_at','sender','applies_to','event_type','amount_usd','service_start','service_end_exclusive','controller_approved','effect_in_review','source_quote','source_document','extracted_by','reviewed_by'],
};

// Optional reference file: the Controller's decision on each finding (review step R2). Missing means no decisions yet.
const OPTIONAL = {
  'decisions.csv': ['finding_key','period','customer_internal_id','customer','component','class','billing_correction_usd','rev_4010_adj_usd','rev_4000_adj_usd','reclass_1160_usd','decision','approver','decided_at','note'],
};
const DECISIONS = ['Pending', 'Approved', 'Rejected', 'Needs information'];
// Date and timestamp columns that must stay ISO (check C22).
const DATE_COLS = {
  'contract_register.csv': ['signed_at', 'effective_from', 'effective_to', 'billing_loaded_at'],
  'netsuite_gl_detail.csv': ['Date', 'Created At'],
  'netsuite_opening_balances.csv': ['As Of Date'],
  'netsuite_revenue_plan_detail.csv': ['Recognition Start', 'Recognition End Exclusive', 'Plan Updated At'],
  'product_account_mapping.csv': ['effective_from', 'effective_to', 'mapping_updated_at'],
  'product_usage.csv': ['service_date', 'ingested_at'],
  'stripe_credit_note_lines.csv': ['service_start', 'service_end_exclusive'],
  'stripe_credit_notes.csv': ['created', 'voided_at'],
  'stripe_invoice_lines.csv': ['period_start', 'period_end'],
  'stripe_invoices.csv': ['created', 'finalized_at'],
  'usage_batch_controls.csv': ['service_date', 'extracted_at'],
  'contract_terms.csv': ['effective_from', 'effective_to_exclusive'],
  'approvals.csv': ['sent_at', 'service_start', 'service_end_exclusive'],
  'decisions.csv': ['decided_at'],
};
// A decision is keyed to the finding, not to its amount; the amounts are stored beside it so a later change shows as Stale.
const findingKey = (period, f) => [period, f.ns || f.customer, f.component, f.class].join('|');
const AMT_COLS = [['billing_correction_usd', 'bill'], ['rev_4010_adj_usd', 'r4010'], ['rev_4000_adj_usd', 'r4000'], ['reclass_1160_usd', 'rc']];
const amountsOf = f => { const ra = f.revenueAdj || {}; return { bill: f.billingCorrection || 0, r4010: ra['4010'] || 0, r4000: ra['4000'] || 0, rc: f.reclass || 0 }; };
const initialsOf = s => String(s || '').trim().split(/\s+/)[0].toUpperCase();

// ---------------------------------------------------------------- main
function run(files, config) {
  const C = Object.assign({ accounts: { ar: '1100', unbilled: '1150', contractAsset: '1160', deferred: '2200', platformRev: '4000', usageRev: '4010' },
                            products: { platform: 'prod_platform', usage: 'prod_workflow_run' } }, config);
  const A = C.accounts;
  const checks = [], findings = [], followups = [];
  const check = (id, group, name, status, detail, evidence = []) => checks.push({ id, group, name, status, detail, evidence });

  // ---- load + schema + row counts
  const T = {};
  Object.keys(SCHEMA).forEach(name => {
    if (!(name in files)) { check('C01', 'Completeness', `File present: ${name}`, 'FAIL', 'File not supplied'); T[name] = { header: [], rows: [] }; return; }
    T[name] = parseCSV(files[name]);
    const want = SCHEMA[name], got = T[name].header;
    const same = want.length === got.length && want.every((h, i) => h === got[i]);
    const ragged = T[name].rows.filter(r => r._width !== got.length);
    check('C01', 'Completeness', `Header and shape: ${name}`, same && !ragged.length ? 'PASS' : 'FAIL',
      same ? (ragged.length ? `${ragged.length} rows have the wrong number of fields` : `${got.length} columns as documented`) : `Header differs from the file dictionary: ${got.join(', ')}`);
    const exp = C.expected_row_counts && C.expected_row_counts[name];
    if (exp != null) check('C02', 'Completeness', `Row count: ${name}`, T[name].rows.length === exp ? 'PASS' : 'FAIL',
      `${T[name].rows.length} rows in file; START_HERE states ${exp} (set in run_config.json)`);
  });
  Object.keys(OPTIONAL).forEach(name => {
    if (!(name in files)) { T[name] = { header: OPTIONAL[name], rows: [] }; return; }
    T[name] = parseCSV(files[name]);
    const want = OPTIONAL[name], got = T[name].header, same = want.length === got.length && want.every((h, i) => h === got[i]);
    check('C01', 'Completeness', `Header and shape: ${name}`, same ? 'PASS' : 'FAIL', same ? `${got.length} columns as documented; ${T[name].rows.length} decision row(s)` : `Header differs from the documented columns: ${got.join(', ')}`);
    if (!same) T[name].rows = [];
  });
  // ---- formats: a reference or export file saved by Excel turns 2026-10-16 into 10/16/2026 and breaks every date comparison
  const ISO = /^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$/, PLAIN = /^-?\d+(\.\d+)?$/;
  const badFmt = []; let nFmt = 0;
  Object.entries(DATE_COLS).forEach(([name, cols]) => (T[name] ? T[name].rows : []).forEach(r => cols.forEach(col => {
    const v = r[col]; if (v === undefined || v === '') return; nFmt++;
    if (!ISO.test(v)) badFmt.push(ev(name, r._line, col, `"${v}" is not YYYY-MM-DD`));
  })));
  (T['contract_terms.csv'] ? T['contract_terms.csv'].rows : []).forEach(r => { if (r.value === undefined || r.value === '') return; nFmt++;
    if (!PLAIN.test(r.value)) badFmt.push(ev('contract_terms.csv', r._line, 'value', `"${r.value}" is not a plain number`)); });
  check('C22', 'Completeness', 'Dates and numbers keep their format', badFmt.length ? 'FAIL' : 'PASS',
    badFmt.length ? `${badFmt.length} value(s) are not in their expected format, e.g. ${badFmt[0].file} line ${badFmt[0].line} ${badFmt[0].key} ${badFmt[0].detail}. This usually means the file was opened and saved in Excel. Restore it from the app download or from git; do not save reference files in Excel.`
      : `${nFmt} date and term values checked: all dates are YYYY-MM-DD and all term values are plain numbers`, badFmt.slice(0, 5));
  const R = n => T[n].rows;
  const cutoff = epoch(C.cutoff), cutoffDate = localDate(C.cutoff);
  const ms = C.period + '-01', me = addMonths(ms, 1), pms = addMonths(ms, -1);
  const DAYS = dayNo(me) - dayNo(ms);
  const PL = periodLabel(C.period);
  // month words in titles, actions and bookings come from the period, so another month needs no code change
  const MN = monthName(C.period), NXm = monthName(me.slice(0, 7)), NX = `${NXm} ${me.slice(0, 4)}`, NXa = MON[+me.slice(5, 7) - 1];
  // Who does what once the Controller approves: one step per proposed billing document and per JE.
  const ownerActions = f => f.billingDocs.map(b => `Billing Ops: after Controller approval, issue the ${b.type.toLowerCase()} for ${fmtUSD(Math.abs(b.amount))} (${b.issue} issue date)${b.linked && !b.linked.startsWith('(') ? `, linked to ${b.linked}` : ''}.`)
    .concat(f.jes.map(j => `Revenue Accounting: after Controller approval, post the ${MN} JE: Dr ${j.lines[0].account} / Cr ${j.lines[1].account} ${fmtUSD(j.lines[0].debit)}${/reclass/i.test(j.memo) ? ' (contract asset reclass)' : ''}.`));

  // ---- customers and identifiers
  const cust = [], bySf = {}, byStripe = {}, byNs = {};
  R('salesforce_accounts.csv').forEach(r => {
    const c = { sf: r.AccountId, name: r.AccountName, stripe: r.StripeCustomerId__c, ns: r.NetSuiteCustomerInternalId__c, line: r._line };
    cust.push(c); bySf[c.sf] = c; byStripe[c.stripe] = c; byNs[c.ns] = c;
  });
  const dupIds = ['sf', 'stripe', 'ns'].filter(k => new Set(cust.map(c => c[k])).size !== cust.length || cust.some(c => !c[k]));
  check('C03', 'Identity', 'Each Salesforce account has unique Stripe and NetSuite IDs', dupIds.length ? 'FAIL' : 'PASS',
    dupIds.length ? `Blank or duplicate: ${dupIds.join(', ')}` : `${cust.length} customers, all three IDs unique`);

  // ---- product accounts (verified = mapped to a known Salesforce account)
  const pas = {};
  R('product_account_mapping.csv').forEach(r => {
    pas[r.product_account_id] = { pa: r.product_account_id, sf: r.salesforce_account_id, verified: !!bySf[r.salesforce_account_id],
      label: r.account_label, from: r.effective_from, to: r.effective_to || '9999-12-31', line: r._line };
  });
  const unverifiedPAs = Object.values(pas).filter(p => !p.verified);
  check('C04', 'Identity', 'Product accounts map to a verified customer', unverifiedPAs.length ? 'WARN' : 'PASS',
    unverifiedPAs.length ? `${unverifiedPAs.length} product account(s) with no verified owner are kept apart: ${unverifiedPAs.map(p => p.pa).join(', ')}` : 'All product accounts verified',
    unverifiedPAs.map(p => ev('product_account_mapping.csv', p.line, p.pa, `salesforce_account_id is blank; label "${p.label}" is display text only`)));
  const noPA = cust.filter(c => !Object.values(pas).some(p => p.sf === c.sf));
  if (noPA.length) check('C05', 'Identity', 'Customers with no verified product account', 'WARN',
    `${noPA.map(c => c.name).join(', ')}: usage cannot be measured. It is not treated as zero.`, noPA.map(c => ev('salesforce_accounts.csv', c.line, c.sf, 'no row in product_account_mapping.csv')));

  // ---- usage: de-duplicate, apply cutoff, reconcile to independent batch controls
  const recs = R('product_usage.csv'), seen = new Map(), exactDups = [], conflictDups = [];
  recs.forEach(r => {
    const k = r.record_id, prev = seen.get(k);
    if (!prev) { seen.set(k, r); return; }
    const same = SCHEMA['product_usage.csv'].every(h => prev[h] === r[h]);
    (same ? exactDups : conflictDups).push(r);
  });
  const replaced = new Set(recs.filter(r => r.replaces_record_id).map(r => r.replaces_record_id));
  const uniq = [...seen.values()];
  const lateCut = uniq.filter(r => epoch(r.ingested_at) > cutoff);
  const usable = uniq.filter(r => r.record_status === 'active' && !replaced.has(r.record_id) && epoch(r.ingested_at) <= cutoff);
  check('C06', 'Usage', 'Usage export de-duplicated by record_id', conflictDups.length ? 'FAIL' : 'PASS',
    `${recs.length} physical rows, ${uniq.length} unique records; ${exactDups.length} exact repeat(s) excluded` + (conflictDups.length ? `; ${conflictDups.length} conflicting repeat(s) need review` : ''),
    exactDups.concat(conflictDups).map(r => ev('product_usage.csv', r._line, r.record_id, `repeat of record ${r.record_id} (${r.units} runs, ${r.service_date})`)));
  if (C.expected_usage && C.expected_usage.unique_records != null)
    check('C07', 'Usage', 'Unique usage records equal the stated population', uniq.length === C.expected_usage.unique_records ? 'PASS' : 'FAIL', `${uniq.length} unique; START_HERE states ${C.expected_usage.unique_records}`);
  check('C08', 'Usage', 'Usage available by the close cutoff', 'PASS', `${lateCut.length} record(s) ingested after ${C.cutoff} excluded`);
  const ctl = {};
  usable.forEach(r => { const d = ctl[r.service_date] || (ctl[r.service_date] = { n: 0, u: 0 }); d.n++; d.u += +r.units; });
  const badDays = [];
  R('usage_batch_controls.csv').forEach(b => {
    const d = ctl[b.service_date] || { n: 0, u: 0 };
    if (d.n !== +b.distinct_active_record_count || d.u !== +b.active_units_total)
      badDays.push(ev('usage_batch_controls.csv', b._line, b.service_date, `file ${d.n} records / ${d.u} runs vs control ${b.distinct_active_record_count} / ${b.active_units_total}`));
  });
  const ctlDays = R('usage_batch_controls.csv').length;
  check('C09', 'Usage', 'De-duplicated usage agrees to independent batch controls (count and units, every day, all accounts)', badDays.length ? 'FAIL' : 'PASS',
    badDays.length ? `${badDays.length} of ${ctlDays} days differ` : `${ctlDays} of ${ctlDays} days agree`, badDays);

  // ---- contract register + reviewed terms
  const reg = {}; R('contract_register.csv').forEach(r => reg[r.document_id] = r);
  const terms = R('contract_terms.csv').map(t => Object.assign({}, t, { prec: (reg[t.document_id] || {}).signed_at || '' }));
  const missingTerms = Object.keys(reg).filter(d => !terms.some(t => t.document_id === d));
  check('C10', 'Contracts', 'Every executed document in the register has term lines', missingTerms.length ? 'FAIL' : 'PASS',
    missingTerms.length ? `No terms for ${missingTerms.join(', ')}` : `${Object.keys(reg).length} documents, ${terms.length} term lines with page and quote`);
  const termRows = (sf, term) => terms.filter(t => t.salesforce_account_id === sf && t.term === term).sort((a, b) => a.prec < b.prec ? -1 : 1);
  const onDay = (rows, d) => { let v = null; rows.forEach(r => { if (r.effective_from <= d && d < r.effective_to_exclusive) v = r; }); return v; };
  const monthDays = []; for (let n = dayNo(ms); n < dayNo(me); n++) monthDays.push(dateFromNo(n));

  // ---- approvals register (messages)
  const appr = R('approvals.csv');
  const apprFor = (key, type) => appr.filter(a => a.applies_to.split(';').includes(key) && a.event_type === type);

  // ---- Stripe
  const inv = {}; R('stripe_invoices.csv').forEach(i => inv[i.id] = i);
  const lineTot = {};
  const lines = R('stripe_invoice_lines.csv').map(l => {
    const i = inv[l.invoice_id] || {};
    lineTot[l.invoice_id] = (lineTot[l.invoice_id] || 0) + (+l.amount);
    return Object.assign({}, l, { inv: i, cust: byStripe[i.customer_id], ps: localDate(l.period_start), pe: localDate(l.period_end),
      issued: i.created && epoch(i.created) <= cutoff, unitMicro: scaled(l.unit_amount_decimal, 4) });
  });
  const hdrBad = R('stripe_invoices.csv').filter(i => (+i.subtotal) - (+i.total_discount_amount) !== (+i.total) || lineTot[i.id] !== (+i.subtotal));
  check('C12', 'Billing', 'Invoice headers agree to their lines', hdrBad.length ? 'FAIL' : 'PASS',
    hdrBad.length ? `${hdrBad.length} invoice(s) differ` : `${R('stripe_invoices.csv').length} invoices; subtotal − discount = total and lines sum to subtotal`,
    hdrBad.map(i => ev('stripe_invoices.csv', i._line, i.number, 'header does not agree to lines')));
  const orphanInv = R('stripe_invoices.csv').filter(i => !byStripe[i.customer_id]);
  check('C13', 'Identity', 'Every Stripe invoice maps to a Salesforce customer', orphanInv.length ? 'FAIL' : 'PASS', orphanInv.length ? `${orphanInv.length} unmapped` : 'All mapped');
  const cnLines = {}; R('stripe_credit_note_lines.csv').forEach(l => (cnLines[l.credit_note_id] = cnLines[l.credit_note_id] || []).push(l));
  const lineById = {}; lines.forEach(l => lineById[l.id] = l);
  const credits = R('stripe_credit_notes.csv').map(n => Object.assign({}, n, { cust: byStripe[n.customer_id], lines: (cnLines[n.id] || []).map(l => Object.assign({}, l, { orig: lineById[l.invoice_line_item_id] })),
    effective: n.status === 'issued' && epoch(n.created) <= cutoff }));

  // ---- NetSuite GL: keep lines created by cutoff; classify journals by the accounts they touch
  const gl = R('netsuite_gl_detail.csv');
  const glAfter = gl.filter(g => epoch(g['Created At']) > cutoff);
  const glIn = gl.filter(g => epoch(g['Created At']) <= cutoff);
  const jr = {}; glIn.forEach(g => (jr[g['Internal ID']] = jr[g['Internal ID']] || []).push(g));
  const unbal = Object.entries(jr).filter(([, ls]) => ls.reduce((s, g) => s + cents(g.Debit) - cents(g.Credit), 0) !== 0);
  check('C14', 'Ledger', 'Every GL transaction balances', unbal.length ? 'FAIL' : 'PASS',
    unbal.length ? `${unbal.length} unbalanced: ${unbal.map(([id, ls]) => `${id} (${ls[0]['Document Number']}, debits − credits = ${fmtUSD(ls.reduce((s, g) => s + cents(g.Debit) - cents(g.Credit), 0))})`).join('; ')}` : `${Object.keys(jr).length} transactions, debits = credits`,
    unbal.flatMap(([id, ls]) => ls.map(g => ev('netsuite_gl_detail.csv', g._line, `${id} ${g['Document Number']}`, `${g['Account Number']} Dr ${g.Debit || 0} Cr ${g.Credit || 0}`))));
  check('C15', 'Ledger', 'GL lines available by the close cutoff', 'PASS', `${glAfter.length} line(s) created after cutoff excluded`);
  // C23: the Stripe ↔ NetSuite leg, document by document. Each invoice and issued credit note created this month (by cutoff) posts to AR
  // once, for the same customer and amount; a void credit note posts nothing; no GL line points to a Stripe document missing from the export.
  const ext = {}; glIn.forEach(g => { const x = g['External Source ID']; if (x) (ext[x] = ext[x] || []).push(g); });
  const stripeDocs = R('stripe_invoices.csv').filter(i => localDate(i.created) >= ms && epoch(i.created) <= cutoff)
    .map(i => ({ id: i.id, number: i.number, line: i._line, file: 'stripe_invoices.csv', cust: byStripe[i.customer_id], amt: +i.total, isVoid: false }))
    .concat(credits.filter(n => localDate(n.created) >= ms && epoch(n.created) <= cutoff)
    .map(n => ({ id: n.id, number: n.number, line: n._line, file: 'stripe_credit_notes.csv', cust: n.cust, amt: -(+n.amount), isVoid: n.status !== 'issued' })));
  const tieBad = [];
  stripeDocs.forEach(d => {
    const gs = ext[d.id] || [], ar = gs.filter(g => g['Account Number'] === A.ar), txns = new Set(gs.map(g => g['Internal ID']));
    const arAmt = ar.reduce((t, g) => t + cents(g.Debit) - cents(g.Credit), 0);
    const why = d.isVoid ? (gs.length ? 'void credit note has NetSuite postings' : '')
      : !gs.length ? 'no NetSuite posting' : txns.size > 1 ? `${txns.size} NetSuite transactions` : arAmt !== d.amt ? `${A.ar} ${fmtUSD(arAmt)}; Stripe ${fmtUSD(d.amt)}`
      : d.cust && ar.some(g => g['Customer Internal ID'] !== d.cust.ns) ? 'posted to a different customer' : '';
    if (why) tieBad.push(ev(d.file, d.line, d.number, why));
  });
  const knownDocs = new Set(R('stripe_invoices.csv').map(i => i.id).concat(credits.map(n => n.id)));
  Object.keys(ext).filter(x => /^(in|cn)_/.test(x) && !knownDocs.has(x)).forEach(x => tieBad.push(ev('netsuite_gl_detail.csv', ext[x][0]._line, x, 'GL line points to a Stripe document that is not in the export')));
  check('C23', 'Ledger', 'Each Stripe invoice and credit note posts to NetSuite AR once, at the same amount', tieBad.length ? 'FAIL' : 'PASS',
    tieBad.length ? `${tieBad.length} document(s) do not tie` : `${stripeDocs.filter(d => !d.isVoid).length} Stripe documents created ${ms} to cutoff each post to ${A.ar} once, for the same customer and amount; ${stripeDocs.filter(d => d.isVoid).length} void credit note(s) post nothing`, tieBad);
  const kind = ls => { const a = new Set(ls.map(g => g['Account Number'])), t = ls[0]['Transaction Type'];
    if (a.has(A.contractAsset)) return 'reclass';
    if (a.has(A.platformRev)) return 'platform_recognition';
    if (a.has(A.usageRev) && t === 'Journal') return 'usage_accrual';
    if (a.has(A.usageRev)) return 'usage_revenue_credit';
    if (t === 'Invoice' && a.has(A.deferred)) return 'platform_billing';
    if (t === 'Invoice' && a.has(A.unbilled)) return 'usage_billing_release';
    if (t === 'Credit Memo' && a.has(A.unbilled)) return 'usage_credit_to_unbilled';
    return 'other'; };
  glIn.forEach(g => { g._kind = kind(jr[g['Internal ID']]); g._amt = cents(g.Debit) - cents(g.Credit); });
  const glSum = (ns, acct, period, kinds) => glIn.filter(g => g['Customer Internal ID'] === ns && g['Account Number'] === acct && g['Posting Period'] === period && (!kinds || kinds.includes(g._kind))).reduce((s, g) => s + g._amt, 0);
  const glLines = (ns, acct, period, kinds) => glIn.filter(g => g['Customer Internal ID'] === ns && g['Account Number'] === acct && g['Posting Period'] === period && (!kinds || kinds.includes(g._kind)));
  const nextPL = periodLabel(me.slice(0, 7));

  // ---- opening balances
  const ob = {}; R('netsuite_opening_balances.csv').forEach(o => { ob[o['Customer Internal ID'] + '|' + o['Account Number']] = { amt: cents(o['Debit Balance']) - cents(o['Credit Balance']), line: o._line, both: cents(o['Debit Balance']) !== 0 && cents(o['Credit Balance']) !== 0 }; });
  const obMissing = []; cust.forEach(c => [A.ar, A.unbilled, A.contractAsset, A.deferred].forEach(a => { if (!ob[c.ns + '|' + a]) obMissing.push(`${c.name} ${a}`); }));
  const obBoth = Object.values(ob).filter(o => o.both).length;
  check('C16', 'Ledger', 'Opening balances: one row per customer for 1100, 1150, 1160 and 2200', obMissing.length || obBoth ? 'FAIL' : 'PASS',
    obMissing.length ? `Missing: ${obMissing.join('; ')}` : `${Object.keys(ob).length} rows; ${obBoth} with both sides nonzero`);
  const OB = (ns, a) => (ob[ns + '|' + a] || { amt: 0 }).amt;

  // ---- revenue plans: period rows must join posted journals and agree
  const plans = R('netsuite_revenue_plan_detail.csv');
  const planRows = plans.filter(p => p['Posting Period'] === PL);
  const planBad = planRows.filter(p => { const ls = jr[p['Journal Internal ID']] || []; const rev = ls.filter(g => g['Account Number'] === A.platformRev).reduce((s, g) => s - g._amt, 0);
    return !ls.length || rev !== cents(p['Recognized Amount']); });
  check('C17', 'Ledger', `${PL} recognised plan rows join posted GL journals and agree`, planBad.length ? 'FAIL' : 'PASS',
    planBad.length ? `${planBad.length} plan rows do not join or agree` : `${planRows.length} plan rows agree to GL`,
    planBad.map(p => ev('netsuite_revenue_plan_detail.csv', p._line, p['Revenue Plan ID'], 'no matching posted journal')));

  // ---- prior-month usage accrual fully released by this month's usage invoices
  const priorResid = [];
  cust.forEach(c => {
    const rel = glSum(c.ns, A.unbilled, PL, ['usage_billing_release']);
    const r = OB(c.ns, A.unbilled) + rel;
    if (r !== 0) priorResid.push(ev('netsuite_opening_balances.csv', (ob[c.ns + '|' + A.unbilled] || {}).line, c.name, `opening 1150 ${fmtUSD(OB(c.ns, A.unbilled))} less releases ${fmtUSD(-rel)} leaves ${fmtUSD(r)}`));
  });
  check('C18', 'Ledger', 'Prior-month usage accruals fully released by this month\'s invoices', priorResid.length ? 'WARN' : 'PASS',
    priorResid.length ? `${priorResid.length} customer(s) carry a prior-month residual` : 'All customers: opening 1150 equals the usage invoices issued on the 1st', priorResid);

  // ======================================================================= per-customer four-way match
  const maxRate = Math.max(...terms.filter(t => t.term === 'overage_rate' && t.effective_from < me && ms < t.effective_to_exclusive).map(t => microUSD(t.value)));
  const grid = [];
  let fseq = 0; const fid = () => 'F-' + String(++fseq).padStart(2, '0');
  const amendNotLoaded = Object.values(reg).filter(d => d.document_type === 'amendment' && d.signed_at && epoch(d.signed_at) <= cutoff &&
    (!d.billing_loaded_at || localDate(d.billing_loaded_at) > d.effective_from) && d.effective_from < me);

  cust.forEach(c => {
    const g = { customer: c.name, sf: c.sf, ns: c.ns, stripe: c.stripe, usage: {}, platform: {}, status: {} };
    const myPAs = Object.values(pas).filter(p => p.sf === c.sf && p.verified);
    const amendHere = amendNotLoaded.filter(d => d.salesforce_account_id === c.sf);

    // ---------- USAGE: contract × metering
    const allowRows = termRows(c.sf, 'usage_allowance'), rateRows = termRows(c.sf, 'overage_rate');
    let allowSum = 0; const rates = new Set(); const allowDocs = new Set();
    monthDays.forEach(d => { const a = onDay(allowRows, d); if (a) { allowSum += +a.value; allowDocs.add(a.document_id); } const r = onDay(rateRows, d); if (r) rates.add(r.value); });
    const allowance = divRound(allowSum, DAYS);
    const rateStr = [...rates].pop(); const rate = rateStr ? microUSD(rateStr) : 0;
    const myRecs = usable.filter(r => r.service_date >= ms && r.service_date < me && myPAs.some(p => p.pa === r.product_account_id && p.from <= r.service_date && r.service_date < p.to));
    const units = myRecs.reduce((s, r) => s + (+r.units), 0);
    const overUnits = Math.max(0, units - allowance);
    const grossC = divRound(overUnits * rate, 10000);
    const concessions = apprFor(c.sf, 'concession_approval').filter(a => a.controller_approved === 'Y' && a.service_start < me && ms < a.service_end_exclusive);
    const concC = concessions.reduce((s, a) => s + cents(a.amount_usd), 0);
    const expNet = grossC - concC;

    // ---------- USAGE: Stripe
    const uLines = lines.filter(l => l.cust === c && l.product_id === C.products.usage && l.ps === ms && l.pe === me && l.issued);
    const uPrior = lines.filter(l => l.cust === c && l.product_id === C.products.usage && l.ps === pms && l.pe === ms && l.issued);
    const billedQty = uLines.reduce((s, l) => s + (+l.quantity), 0), billedC = uLines.reduce((s, l) => s + (+l.amount), 0);
    const myCredits = credits.filter(n => n.cust === c);
    const credC = myCredits.filter(n => n.effective).reduce((s, n) => s + n.lines.filter(l => l.orig && l.orig.product_id === C.products.usage && localDate(l.service_start) < me && ms < localDate(l.service_end_exclusive)).reduce((t, l) => t + (+l.amount), 0), 0);
    const billedNet = billedC - credC;
    const invCreated = uLines.length ? Math.min(...uLines.map(l => epoch(l.inv.created))) : null;
    const lateRecs = invCreated ? myRecs.filter(r => epoch(r.ingested_at) > invCreated) : [];
    const lateUnits = lateRecs.reduce((s, r) => s + (+r.units), 0);

    // ---------- USAGE: NetSuite
    const accrC = glSum(c.ns, A.usageRev, PL, ['usage_accrual', 'usage_revenue_credit']) * -1;
    const nov1150 = glIn.filter(x => x['Customer Internal ID'] === c.ns && x['Account Number'] === A.unbilled && x['Posting Period'] === nextPL);
    g.usage = { allowance, rate, units, overUnits, grossC, concC, expNet, billedQty, billedC, credC, billedNet, accrC, lateUnits, accounts: myPAs.length,
                unit: uLines[0] ? uLines[0].unitMicro : null, invoice: uLines[0] ? uLines[0].inv.number : null };
    const dBill = expNet - billedNet, dBooks = expNet - accrC;

    const uEv = [];
    allowRows.concat(rateRows).filter(t => t.effective_from < me && ms < t.effective_to_exclusive).forEach(t => uEv.push(ev('contract_terms.csv', t._line, `${t.document_id} ${t.term} = ${t.value}`, `p.${t.source_page}: "${t.source_quote}"`)));
    uEv.push(ev('product_usage.csv', null, `${myRecs.length} records, ${units.toLocaleString()} runs${myPAs.length ? ` (${myPAs.map(p => p.pa).join(', ')})` : ''}`, `product accounts ${myPAs.map(p => p.pa).join(' + ')}, service dates ${ms} to ${monthDays[monthDays.length - 1]}, de-duplicated`));
    uLines.forEach(l => uEv.push(ev('stripe_invoice_lines.csv', l._line, `${l.inv.number} ${l.id}`, `${(+l.quantity).toLocaleString()} runs × ${fmtRate(l.unitMicro)} = ${fmtUSD(+l.amount)}`)));
    glLines(c.ns, A.usageRev, PL).forEach(x => uEv.push(ev('netsuite_gl_detail.csv', x._line, `${x['Internal ID']} ${x['Document Number']}`, `4010 ${x.Memo}: ${fmtUSD(-x._amt)}`)));

    // causes (why the four witnesses disagree)
    const why = [];
    amendHere.filter(d => terms.some(t => t.document_id === d.document_id && ['usage_allowance', 'overage_rate'].includes(t.term))).forEach(d =>
      why.push({ test: 'T01', text: `Signed amendment ${d.document_id} (effective ${d.effective_from}) has no billing load date`, evidence: [ev('contract_register.csv', d._line, d.document_id, `signed ${d.signed_at}; billing_loaded_at blank`)] }));
    if (uLines.length && billedQty !== overUnits) {
      const impliedAllow = units - lateUnits - billedQty;
      why.push({ test: 'T02', text: `Billed ${billedQty.toLocaleString()} overage runs; contract and metering give ${overUnits.toLocaleString()}` +
        (lateUnits ? '' : ` (billing applied an allowance of ${impliedAllow.toLocaleString()}; contract allowance is ${allowance.toLocaleString()})`) });
    }
    if (uLines.length && uLines.some(l => l.unitMicro !== rate)) why.push({ test: 'T03', text: `Billed ${fmtRate(uLines[0].unitMicro)}/run; contract rate is ${fmtRate(rate)}/run` });
    if (uLines.length && uPrior.length && uPrior[0].unitMicro !== uLines[0].unitMicro && !rateRows.some(t => t.effective_from > pms && t.effective_from < me))
      why.push({ test: 'T04', text: `Price changed from ${fmtRate(uPrior[0].unitMicro)} last month to ${fmtRate(uLines[0].unitMicro)} with no contract document changing the rate`,
        evidence: [ev('stripe_invoice_lines.csv', uPrior[0]._line, uPrior[0].inv.number, `prior month at ${fmtRate(uPrior[0].unitMicro)} on price ${uPrior[0].price_id}`), ev('stripe_invoice_lines.csv', uLines[0]._line, uLines[0].inv.number, `this month at ${fmtRate(uLines[0].unitMicro)} on price ${uLines[0].price_id}`)] });
    if (uLines.length && uLines.some(l => l.unitMicro !== rate)) followups.push({ customer: c.name, period: 'Next billing run', text: `Correct Stripe price ${uLines[0].price_id} from ${fmtRate(uLines[0].unitMicro)} to the contract rate ${fmtRate(rate)} so ${NXa} service bills correctly.`,
      evidence: [ev('stripe_invoice_lines.csv', uLines[0]._line, uLines[0].inv.number, `${fmtRate(uLines[0].unitMicro)}/run on price ${uLines[0].price_id}`)] });
    if (!uLines.length && grossC > 0) why.push({ test: 'T05', text: `No usage invoice was issued, but ${overUnits.toLocaleString()} runs exceed the allowance` });
    if (lateUnits) why.push({ test: 'T06', text: `${lateUnits.toLocaleString()} runs were ingested after the usage invoice was created (${lateRecs.map(r => r.service_date + ' ingested ' + r.ingested_at).join('; ')})`,
      evidence: lateRecs.map(r => ev('product_usage.csv', r._line, r.record_id, `${r.units} runs for ${r.service_date}, ingested ${r.ingested_at}; invoice created ${uLines[0].inv.created}`)) });
    if (dBooks) why.push({ test: 'T07', text: `${MN} accrual in 4010 is ${fmtUSD(accrC)}; contract × metering gives ${fmtUSD(expNet)}` });

    if (!myPAs.length && (billedNet || accrC)) {
      // Missing attribution is not zero usage: do not call the billing wrong; say it cannot be measured.
      findings.push({ id: fid(), customer: c.name, ns: c.ns, sf: c.sf, component: 'Usage', period: C.period, class: 'Open',
        title: `Usage cannot be measured: no verified product account, but ${fmtUSD(billedNet)} billed and ${fmtUSD(accrC)} accrued`,
        why: [{ test: 'T12', text: 'Billing and the accrual cannot be checked against metering until a product account is verified to this customer' }],
        evidence: uEv, billingCorrection: 0, revenueAdj: {}, jes: [], billingDocs: [], actions: ['Product Operations: verify which product account(s) belong to this customer.'] });
      g.status.usage = 'Not measurable';
    } else if (!myPAs.length) {
      g.status.usage = 'Not measurable';
    } else if (dBill || dBooks) {
      const f = { id: fid(), customer: c.name, ns: c.ns, sf: c.sf, component: 'Usage', period: C.period, class: 'Error', why,
        billingCorrection: dBill, revenueAdj: { [A.usageRev]: dBooks }, evidence: uEv, jes: [], billingDocs: [], actions: [] };
      f.calc = `Allowance ${allowance.toLocaleString()} (${allowDocs.size > 1 ? 'day-weighted across ' + [...allowDocs].join(' and ') : [...allowDocs].join('')}); ` +
        `${units.toLocaleString()} − ${allowance.toLocaleString()} = ${overUnits.toLocaleString()} runs × ${fmtRate(rate)} = ${fmtUSD(grossC)}` + (concC ? `, less approved concession ${fmtUSD(concC)} = ${fmtUSD(expNet)}` : '') +
        ` expected. Billed ${fmtUSD(billedNet)}, so ${dBill > 0 ? `supplemental invoice ${fmtUSD(dBill)}` : dBill < 0 ? `credit note ${fmtUSD(-dBill)}` : 'no billing fix'}.` +
        (dBooks ? ` Posted accrual ${fmtUSD(accrC)}, so ${MN} JE ${fmtUSD(Math.abs(dBooks))}.` : ` Posted accrual equals expected, so no ${MN} JE.`);
      f.title = [dBill > 0 ? `Underbilled ${fmtUSD(dBill)}` : dBill < 0 ? `Overbilled ${fmtUSD(-dBill)}` : 'Billing agrees',
                 dBooks ? `${MN} usage revenue ${dBooks > 0 ? 'understated' : 'overstated'} ${fmtUSD(Math.abs(dBooks))}` : `${MN} books already correct`].join(' · ');
      if (dBill > 0) f.billingDocs.push({ type: uLines.length ? 'Supplemental invoice' : 'Late usage invoice', customer: c.name, stripe: c.stripe, linked: g.usage.invoice || '(none issued)', service: `${ms} to ${me} (end-exclusive)`, issue: NX, amount: dBill,
        detail: !uLines.length ? `${overUnits.toLocaleString()} runs × ${fmtRate(rate)}` : (why.some(w => w.test === 'T03') ? `${billedQty.toLocaleString()} runs × (${fmtRate(rate)} − ${fmtRate(uLines[0].unitMicro)})` : `${(overUnits - billedQty).toLocaleString()} runs × ${fmtRate(rate)}`),
        booking: `${NXa}: Dr ${A.ar} / Cr ${A.unbilled} ${fmtUSD(dBill)} (releases the ${MN} accrual; no new revenue)` });
      if (dBill < 0) f.billingDocs.push({ type: 'Credit note', customer: c.name, stripe: c.stripe, linked: g.usage.invoice, service: `${ms} to ${me} (end-exclusive)`, issue: NX, amount: dBill,
        detail: `${(billedQty - overUnits).toLocaleString()} runs × ${fmtRate(rate)}`, booking: `${NXa}: Dr ${A.unbilled} / Cr ${A.ar} ${fmtUSD(-dBill)} (reverses the excess release; no second revenue reduction)` });
      if (dBooks) f.jes.push(je(dBooks > 0 ? A.unbilled : A.usageRev, dBooks > 0 ? A.usageRev : A.unbilled, Math.abs(dBooks), c, PL, `${C.period} usage accrual correction`, f.calc));
      // Cause in billing setup (amendment not loaded, wrong price): the next run repeats the error. Size it at this month's volume.
      if (uLines.length && why.some(w => w.test === 'T01' || w.test === 'T03')) {
        const aN = onDay(allowRows, me), rN = onDay(rateRows, me);
        if (aN && rN) f.monthly = divRound(Math.max(0, units - (+aN.value)) * microUSD(rN.value), 10000) - divRound(Math.max(0, units - (units - lateUnits - billedQty)) * uLines[0].unitMicro, 10000);
      }
      if (!dBooks) f.actions.push(`No ${MN} JE. The ${MN} accrual already equals contract × metering, so the ${fmtUSD(dBill)} left in ${A.unbilled} after the ${NXa} 1 release clears when the supplemental invoice posts.`);
      amendHere.forEach(d => f.actions.push(`Billing Ops: load ${d.document_id} into Stripe before the next usage run.`));
      if (why.some(w => w.test === 'T03')) f.actions.push(`Billing Ops: correct the Stripe price for ${c.name} to ${fmtRate(rate)}/run before the next usage run.`);
      if (why.some(w => w.test === 'T05')) f.actions.push('Billing Ops: find why the usage invoice was not generated.');
      if (why.some(w => w.test === 'T06')) f.actions.push('Billing Ops: re-run the usage check at cutoff, or hold usage invoicing until late batches post.');
      f.actions.unshift(...ownerActions(f));
      findings.push(f);
      g.status.usage = dBill && dBooks ? 'Billing + books' : dBill ? 'Billing only' : 'Books only';
    } else g.status.usage = 'Agrees';

    // explained usage items
    if (concessions.length) {
      const cn = myCredits.filter(n => n.effective);
      const glCM = glIn.filter(x => x['Customer Internal ID'] === c.ns && x._kind === 'usage_credit_to_unbilled');
      const glRevCM = glIn.filter(x => x['Customer Internal ID'] === c.ns && x._kind === 'usage_revenue_credit');
      const ok = cn.length === concessions.length && credC === concC && !glRevCM.length && accrC === expNet;
      findings.push({ id: fid(), customer: c.name, ns: c.ns, sf: c.sf, component: 'Usage', period: C.period, class: ok ? 'Explained' : 'Error',
        title: ok ? `Approved ${fmtUSD(concC)} concession applied once` : 'Approved concession not applied exactly once',
        why: [{ test: 'T08', text: `Controller approval ${concessions.map(a => a.message_id).join(', ')}; ${cn.length} issued credit note(s) for ${fmtUSD(credC)}; accrual already net; credit posted to ${A.unbilled}/${A.ar}, not revenue` }],
        evidence: concessions.map(a => ev('approvals.csv', a._line, a.message_id, `"${a.source_quote}"`)).concat(cn.map(n => ev('stripe_credit_notes.csv', null, n.number, `${n.status}, ${fmtUSD(+n.amount)}, created ${n.created}`)), glCM.map(x => ev('netsuite_gl_detail.csv', x._line, x['Internal ID'], `${x['Account Number']} ${x.Memo} ${fmtUSD(x._amt)}`))),
        billingCorrection: 0, revenueAdj: {}, jes: [], billingDocs: [], actions: ['No action. Do not issue a second concession.'] });
    }
    myCredits.filter(n => n.status === 'void').forEach(n => {
      const conf = apprFor(c.sf, 'credit_void_confirmation');
      findings.push({ id: fid(), customer: c.name, ns: c.ns, sf: c.sf, component: 'Usage', period: C.period, class: 'Explained', title: `Void credit note ${n.number} has no effect`,
        why: [{ test: 'T08', text: `Status void (voided ${n.voided_at}); no GL posting${conf.length ? '; confirmed in ' + conf.map(a => a.message_id).join(', ') : ''}` }],
        evidence: [ev('stripe_credit_notes.csv', null, n.number, `status ${n.status}, voided_at ${n.voided_at}`)].concat(conf.map(a => ev('approvals.csv', a._line, a.message_id, `"${a.source_quote}"`))),
        billingCorrection: 0, revenueAdj: {}, jes: [], billingDocs: [], actions: ['No action.'] });
    });
    const dupHere = exactDups.filter(r => myPAs.some(p => p.pa === r.product_account_id) && r.service_date >= ms && r.service_date < me);
    if (dupHere.length) findings.push({ id: fid(), customer: c.name, ns: c.ns, sf: c.sf, component: 'Usage', period: C.period, class: 'Explained',
      title: `Duplicate usage row excluded (${dupHere.reduce((s, r) => s + (+r.units), 0).toLocaleString()} runs); billing and accrual already exclude it`,
      why: [{ test: 'C06', text: `record_id ${dupHere.map(r => r.record_id).join(', ')} appears twice with identical values` }],
      evidence: dupHere.map(r => ev('product_usage.csv', r._line, r.record_id, `repeat row, ${r.units} runs on ${r.service_date}`)), billingCorrection: 0, revenueAdj: {}, jes: [], billingDocs: [],
      actions: ['Product Operations: remove the repeated row from the metering export.'] });
    if (!uLines.length && grossC === 0 && myPAs.length) findings.push({ id: fid(), customer: c.name, ns: c.ns, sf: c.sf, component: 'Usage', period: C.period, class: 'Explained',
      title: 'No usage invoice, and none is due', why: [{ test: 'T05', text: `${units.toLocaleString()} runs are within the ${allowance.toLocaleString()} allowance` }], evidence: uEv,
      billingCorrection: 0, revenueAdj: {}, jes: [], billingDocs: [], actions: ['No action.'] });
    if (myPAs.length > 1 && !dBill && !dBooks) {
      const per = myPAs.map(p => `${p.label}: ${myRecs.filter(r => r.product_account_id === p.pa).reduce((s, r) => s + (+r.units), 0).toLocaleString()}`).join('; ');
      findings.push({ id: fid(), customer: c.name, ns: c.ns, sf: c.sf, component: 'Usage', period: C.period, class: 'Explained',
        title: `${myPAs.length} product accounts added up before one allowance; billing agrees`,
        why: [{ test: 'T02', text: `${per}. Total ${units.toLocaleString()} − ${allowance.toLocaleString()} = ${overUnits.toLocaleString()} runs, as billed. Applying the allowance to each account separately would have billed ${myPAs.reduce((s, p) => s + Math.max(0, myRecs.filter(r => r.product_account_id === p.pa).reduce((t, r) => t + (+r.units), 0) - allowance), 0).toLocaleString()} runs.` }],
        evidence: myPAs.map(p => ev('product_account_mapping.csv', p.line, p.pa, `verified to ${c.sf}`)).concat(uEv), billingCorrection: 0, revenueAdj: {}, jes: [], billingDocs: [], actions: ['No action.'] });
    }
    if (!myPAs.length) g.status.usage = 'Not measurable';

    // ---------- PLATFORM: contract
    const invRows = termRows(c.sf, 'platform_invoice');
    const start = invRows.length ? invRows.map(t => t.effective_from).sort()[0] : null;
    const end = invRows.length ? invRows.map(t => t.effective_to_exclusive).sort().pop() : null;
    const expPeriods = [];
    if (start) {
      const base = invRows[0];
      const step = base.billing_frequency === 'annual' ? 12 : 1;
      for (let p0 = start, k = 0; p0 < end && k < 60; p0 = addMonths(start, step * ++k)) {
        const p1 = addMonths(start, step * (k + 1)) < end ? addMonths(start, step * (k + 1)) : end;
        const t = onDay(invRows, p0);
        expPeriods.push({ p0, p1, amt: cents(t.value), doc: t.document_id, line: t._line, freq: t.billing_frequency });
      }
    }
    const oneTime = termRows(c.sf, 'platform_one_time_charge');
    const pLines = lines.filter(l => l.cust === c && l.product_id === C.products.platform && l.issued);
    const covering = expPeriods.filter(p => p.p0 < me && ms < p.p1 && p.p0 <= cutoffDate);
    let expBillC = 0, billC = 0; const pWhy = [], pEv = [];
    covering.forEach(p => {
      expBillC += p.amt;
      const hit = pLines.filter(l => l.ps === p.p0 && l.pe === p.p1);
      const amt = hit.reduce((s, l) => s + (+l.amount), 0); billC += amt;
      pEv.push(ev('contract_terms.csv', p.line, `${p.doc} platform_invoice`, `${p.freq} invoice ${fmtUSD(p.amt)} for ${p.p0} to ${p.p1}`));
      hit.forEach(l => pEv.push(ev('stripe_invoice_lines.csv', l._line, l.inv.number, `${fmtUSD(+l.amount)} for ${l.ps} to ${l.pe}`)));
      if (!hit.length) pWhy.push({ test: 'T09', text: `No platform invoice for ${p.p0} to ${p.p1} (${fmtUSD(p.amt)} due)` });
      else if (amt !== p.amt) pWhy.push({ test: 'T09', text: `Platform invoice for ${p.p0} to ${p.p1} is ${fmtUSD(amt)}; contract gives ${fmtUSD(p.amt)}` });
    });
    oneTime.filter(t => t.effective_from < me && ms < t.effective_to_exclusive).forEach(t => {
      const amt = cents(t.value); expBillC += amt;
      const hit = pLines.filter(l => +l.amount === amt && l.ps < t.effective_to_exclusive && t.effective_from < l.pe);
      billC += hit.reduce((s, l) => s + (+l.amount), 0);
      pEv.push(ev('contract_terms.csv', t._line, `${t.document_id} one-time charge`, `p.${t.source_page}: "${t.source_quote}"`));
      if (!hit.length) pWhy.push({ test: 'T09', text: `${t.document_id} one-time charge ${fmtUSD(amt)} for ${t.effective_from} to ${t.effective_to_exclusive} has not been invoiced` });
    });
    const unexpected = pLines.filter(l => l.ps < me && ms < l.pe && !covering.some(p => p.p0 === l.ps && p.p1 === l.pe) && !oneTime.some(t => +l.amount === cents(t.value)));
    unexpected.forEach(l => { billC += +l.amount; pWhy.push({ test: 'T09', text: `Platform invoice ${l.inv.number} (${l.ps} to ${l.pe}) does not match any contract billing period` }); });

    // ---------- PLATFORM: expected revenue = actual service days / 365, base preserved, increments added
    const feeRows = termRows(c.sf, 'platform_annual_fee'), incRows = termRows(c.sf, 'platform_annual_fee_increment');
    const comps = [];
    const seg = {}; monthDays.forEach(d => { const r = onDay(feeRows, d); if (r) { const k = r.term_line_id; (seg[k] = seg[k] || { r, days: 0 }).days++; } });
    Object.values(seg).forEach(s => comps.push({ label: `base ${fmtUSD(cents(s.r.value))}/yr × ${s.days}/365`, c: divRound(cents(s.r.value) * s.days, 365), t: s.r }));
    incRows.forEach(r => { const d = overlapDays(r.effective_from, r.effective_to_exclusive, ms, me); if (d) comps.push({ label: `increment ${fmtUSD(cents(r.value))}/yr × ${d}/365`, c: divRound(cents(r.value) * d, 365), t: r }); });
    const expRev = comps.reduce((s, x) => s + x.c, 0);
    const glRev = -glSum(c.ns, A.platformRev, PL);
    const dRev = expRev - glRev;
    const planRow = planRows.find(p => p['Customer Internal ID'] === c.ns);

    // ---------- contract asset: reverse prior reclass, recompute, propose only the increment
    const d2200 = glIn.filter(x => x['Customer Internal ID'] === c.ns && x['Account Number'] === A.deferred && x['Posting Period'] === PL && x._kind !== 'reclass').reduce((s, x) => s + x._amt, 0);
    const underlying = OB(c.ns, A.deferred) + OB(c.ns, A.contractAsset) + d2200 + dRev;   // dRev is a Dr 2200 when positive
    const target1160 = Math.max(0, underlying);
    const existing1160 = OB(c.ns, A.contractAsset) + glSum(c.ns, A.contractAsset, PL, ['reclass']);
    const dReclass = target1160 - existing1160;
    const dBillP = expBillC - billC;
    const billPeriods = covering.map(p => `${p.p0} to ${p.p1}`).concat(oneTime.filter(t => t.effective_from < me && ms < t.effective_to_exclusive).map(t => `one-time ${t.document_id}`)).join(' + ');
    g.platform = { expBillC, billC, billPeriods, expRev, glRev, comps: comps.map(x => `${x.label} = ${fmtUSD(x.c)}`), target1160, existing1160, plan: planRow ? cents(planRow['Recognized Amount']) : null,
                   freq: invRows[0] ? invRows[0].billing_frequency : '', annual: feeRows[0] ? cents(feeRows[0].value) : 0 };

    if (dBillP || dRev || dReclass) {
      amendHere.filter(d => terms.some(t => t.document_id === d.document_id && t.term.startsWith('platform'))).forEach(d =>
        pWhy.unshift({ test: 'T01', text: `Signed amendment ${d.document_id} (effective ${d.effective_from}) has no billing load date`, evidence: [ev('contract_register.csv', d._line, d.document_id, `signed ${d.signed_at}; billing_loaded_at blank`)] }));
      if (dRev) pWhy.push({ test: 'T10', text: `${MN} platform revenue in 4000 is ${fmtUSD(glRev)}; days/365 gives ${fmtUSD(expRev)} (${comps.map(x => x.label + ' = ' + fmtUSD(x.c)).join(' + ')})` });
      if (dRev && planRow && cents(planRow['Recognized Amount']) !== expRev) pWhy.push({ test: 'T10', text: `Revenue plan ${planRow['Revenue Plan ID']} has no element for the increment`,
        evidence: [ev('netsuite_revenue_plan_detail.csv', planRow._line, planRow['Revenue Plan ID'], `${PL} recognised ${fmtUSD(cents(planRow['Recognized Amount']))}`)] });
      if (dReclass) pWhy.push({ test: 'T11', text: `After the revenue correction, 2200 is a net debit of ${fmtUSD(target1160)}; 1160 holds ${fmtUSD(existing1160)}` });
      glLines(c.ns, A.platformRev, PL).forEach(x => pEv.push(ev('netsuite_gl_detail.csv', x._line, x['Internal ID'], `4000 ${x.Memo}: ${fmtUSD(-x._amt)}`)));
      incRows.forEach(r => pEv.push(ev('contract_terms.csv', r._line, `${r.document_id} increment`, `p.${r.source_page}: "${r.source_quote}"`)));
      const f = { id: fid(), customer: c.name, ns: c.ns, sf: c.sf, component: 'Platform', period: C.period, class: 'Error', why: pWhy,
        billingCorrection: dBillP, revenueAdj: { [A.platformRev]: dRev }, reclass: dReclass, evidence: pEv, jes: [], billingDocs: [], actions: [],
        calc: comps.map(x => `${x.label} = ${fmtUSD(x.c)}`).join(' + ') + ` = ${fmtUSD(expRev)}` };
      f._relyTerms = Object.values(seg).map(x => x.r);
      f.calc += ` expected revenue. Billing due ${fmtUSD(expBillC)}, billed ${fmtUSD(billC)}, so ${dBillP > 0 ? `supplemental invoice ${fmtUSD(dBillP)}` : dBillP < 0 ? `credit note ${fmtUSD(-dBillP)}` : 'no billing fix'}.` +
        (dRev ? ` Posted 4000 ${fmtUSD(glRev)}, so ${MN} JE ${fmtUSD(Math.abs(dRev))}.` : ` Posted 4000 equals expected, so no ${MN} revenue JE.`);
      f.title = [dBillP > 0 ? `Underbilled ${fmtUSD(dBillP)}` : dBillP < 0 ? `Overbilled ${fmtUSD(-dBillP)}` : 'Billing agrees',
                 dRev ? `${MN} platform revenue ${dRev > 0 ? 'understated' : 'overstated'} ${fmtUSD(Math.abs(dRev))}` : 'Revenue agrees'].join(' · ');
      if (dBillP > 0) f.billingDocs.push({ type: 'Supplemental invoice', customer: c.name, stripe: c.stripe, linked: '(new line)', service: oneTime.filter(t => t.effective_from < me && ms < t.effective_to_exclusive).map(t => `${t.effective_from} to ${t.effective_to_exclusive}`).join(', ') || `${ms} to ${me}`,
        issue: NX, amount: dBillP, detail: 'Amendment one-time charge', booking: `${NXa}: Dr ${A.ar} / Cr ${A.deferred} ${fmtUSD(dBillP)}` });
      if (dBillP < 0) f.billingDocs.push({ type: 'Credit note', customer: c.name, stripe: c.stripe, linked: '', service: `${ms} to ${me}`, issue: NX, amount: dBillP, detail: 'Platform overbilling', booking: `${NXa}: Dr ${A.deferred} / Cr ${A.ar}` });
      const nextP = expPeriods.find(p => p.p0 >= me);
      if (amendHere.length && nextP) {
        const sumL = ls => ls.reduce((t, l) => t + (+l.amount), 0), hitN = pLines.filter(l => l.ps === nextP.p0 && l.pe === nextP.p1), last = covering[covering.length - 1];
        f.monthly = nextP.amt - (hitN.length ? sumL(hitN) : last ? sumL(pLines.filter(l => l.ps === last.p0 && l.pe === last.p1)) : 0);
      }
      if (dRev) f.jes.push(je(dRev > 0 ? A.deferred : A.platformRev, dRev > 0 ? A.platformRev : A.deferred, Math.abs(dRev), c, PL, `${C.period} platform recognition correction`, f.calc));
      if (dReclass) f.jes.push(je(dReclass > 0 ? A.contractAsset : A.deferred, dReclass > 0 ? A.deferred : A.contractAsset, Math.abs(dReclass), c, PL, 'Incremental contract asset reclass',
        `Underlying 2200 after correction ${fmtUSD(underlying)} debit → target 1160 ${fmtUSD(target1160)}; existing 1160 ${fmtUSD(existing1160)}; increment ${fmtUSD(dReclass)}`));
      amendHere.forEach(d => f.actions.push(`Billing Ops: load ${d.document_id} into Stripe before the next platform run.`));
      if (planRow && dRev) incRows.forEach(r => {
        const days = overlapDays(r.effective_from, r.effective_to_exclusive, r.effective_from, r.effective_to_exclusive), amt = divRound(cents(r.value) * days, 365);
        const text = `Add an increment element of ${fmtUSD(amt)} (${fmtUSD(cents(r.value))}/yr × ${days}/365, ${r.effective_from} to ${r.effective_to_exclusive}) to revenue plan ${planRow['Revenue Plan ID']}; the base schedule is unchanged.`;
        f.actions.push(`Revenue Accounting: ${text.charAt(0).toLowerCase() + text.slice(1)}`);
        followups.push({ customer: c.name, period: `${r.effective_from} to ${r.effective_to_exclusive}`, text, evidence: [ev('contract_terms.csv', r._line, r.document_id, `increment ${fmtUSD(cents(r.value))}/yr`), ev('netsuite_revenue_plan_detail.csv', planRow._line, planRow['Revenue Plan ID'], 'no increment element')] });
      });
      f.actions.unshift(...ownerActions(f));
      findings.push(f);
      g.status.platform = dBillP && dRev ? 'Billing + books' : dBillP ? 'Billing only' : 'Books only';
    } else g.status.platform = 'Agrees';

    // ---------- follow-ups: later-service billing already issued by cutoff vs contract
    expPeriods.filter(p => p.p0 >= me && p.p0 <= cutoffDate).forEach(p => {
      const hit = pLines.filter(l => l.ps === p.p0 && l.pe === p.p1); const amt = hit.reduce((s, l) => s + (+l.amount), 0);
      if (amt !== p.amt) followups.push({ customer: c.name, period: `${p.p0} to ${p.p1}`, text: `Platform invoice ${hit.map(l => l.inv.number).join(', ') || '(none)'} is ${fmtUSD(amt)}; contract ${p.doc} gives ${fmtUSD(p.amt)}. Difference ${fmtUSD(p.amt - amt)} for later service.`,
        evidence: hit.map(l => ev('stripe_invoice_lines.csv', l._line, l.inv.number, `${fmtUSD(+l.amount)}`)).concat([ev('contract_terms.csv', p.line, p.doc, `platform_invoice ${fmtUSD(p.amt)}`)]) });
    });
    grid.push(g);
  });

  // ---- unverified usage (open) and unapproved requests (no effect)
  unverifiedPAs.forEach(p => {
    const rs = usable.filter(r => r.product_account_id === p.pa && r.service_date >= ms && r.service_date < me);
    const u = rs.reduce((s, r) => s + (+r.units), 0);
    const hold = apprFor(p.pa, 'ownership_hold');
    if (!u && !hold.length) return;
    // If Product Operations verifies the owner, Billing needs that customer's charge at once. Compute it the same way for EVERY
    // customer, listed in name order, so no customer is singled out: the table never suggests an owner (no identification by elimination).
    const scenarios = grid.map(g => { const own = g.usage.accounts ? g.usage.units : 0, al = g.usage.allowance, rt = g.usage.rate;
      return { customer: g.customer, ns: g.ns, allowance: al, rate: rt, ownRuns: g.usage.accounts ? own : null,
               added: divRound(Math.max(0, own + u - al) * rt, 10000) - divRound(Math.max(0, own - al) * rt, 10000) }; })
      .sort((a, b) => a.customer < b.customer ? -1 : 1);
    const lo = Math.min(...scenarios.map(x => x.added)), hi = Math.max(...scenarios.map(x => x.added));
    const prior = usable.filter(r => r.product_account_id === p.pa && r.service_date >= pms && r.service_date < ms).reduce((t, r) => t + (+r.units), 0);
    const days = [...new Set(rs.map(r => r.service_date))].sort();
    findings.push({ id: fid(), customer: `Unverified workspace ${p.pa}`, ns: '', sf: '', component: 'Usage', period: C.period, class: 'Open',
      title: `${u.toLocaleString()} runs with no verified owner. Conditional exposure only: $0.00 to ${fmtUSD(divRound(u * maxRate, 10000))}`,
      why: [{ test: 'T12', text: `${rs.length} usage records on a product account with no verified Salesforce owner. Not assigned to any customer and not treated as zero.` }],
      evidence: [ev('product_account_mapping.csv', p.line, p.pa, `salesforce_account_id blank; label "${p.label}"`)].concat(hold.map(a => ev('approvals.csv', a._line, a.message_id, `"${a.source_quote}"`))),
      billingCorrection: 0, revenueAdj: {}, exposure: [0, divRound(u * maxRate, 10000)], jes: [], billingDocs: [],
      calc: `Upper bound = ${u.toLocaleString()} runs × highest contract overage rate ${fmtRate(maxRate)} (the owner, and so its rate and allowance, are unknown; the bound does not point to any customer); lower bound $0 if the workspace is internal. ` +
        `If Product Operations verifies a customer as the owner, the added ${MN} charge is that customer's contract applied to its total runs: ${fmtUSD(lo)} to ${fmtUSD(hi)} across the ${scenarios.length} customers (unverified_usage_scenarios.csv, every customer in name order). The table does not suggest an owner. Nothing is booked.`,
      scenarios,
      actions: [`Product Operations: verify the owner. Start from the workspace's own facts: product account ${p.pa}, labelled "${p.label}", mapping row effective from ${p.from}, ${prior.toLocaleString()} runs in ${monthName(pms.slice(0, 7))}, ${u.toLocaleString()} runs on ${days.length} days in ${MN} (${days[0] || '—'} to ${days[days.length - 1] || '—'}). Billing may assign the usage only after that.`,
                'No JE, no invoice and no credit until ownership is verified. Then take the charge for the verified customer from unverified_usage_scenarios.csv and rerun.'] });
  });
  // A customer with no verified product account: its own usage is unknown. Listed on its own, never next to an unverified workspace.
  noPA.forEach(c => followups.push({ customer: c.name, period: C.period, text: `No verified product account, so ${MN} usage cannot be measured (check C05). It is not treated as zero. Product Operations: confirm the customer's product account.`,
    evidence: [ev('salesforce_accounts.csv', c.line, c.sf, 'no row in product_account_mapping.csv')] }));
  appr.filter(a => a.event_type === 'concession_request' && a.controller_approved !== 'Y').forEach(a => {
    const sf = a.applies_to; const approved = apprFor(sf, 'concession_approval').some(x => x.controller_approved === 'Y');
    if (approved) return;
    const c = bySf[sf];
    findings.push({ id: fid(), customer: c ? c.name : sf, ns: c ? c.ns : '', sf, component: 'Usage', period: C.period, class: 'Explained',
      title: `Concession request ${a.amount_usd ? fmtUSD(cents(a.amount_usd)) : ''} has no Controller approval. No effect`,
      why: [{ test: 'T08', text: 'A request alone does not authorise a credit or a revenue reduction' }], evidence: [ev('approvals.csv', a._line, a.message_id, `"${a.source_quote}"`)],
      billingCorrection: 0, revenueAdj: {}, jes: [], billingDocs: [], actions: ['No action unless the Controller approves it.'] });
  });

  // ---- order findings: errors by priority, then by size; then open, then explained.
  // Priority 1: the cause is billing setup that repeats on the next run (amendment not loaded, T01; billed price differs from the contract, T03).
  // Within priority 1, the larger monthly cost of leaving it unfixed comes first.
  // Priority 2: the books are wrong (it has a JE) and the cause is not a known billing setting, so find it before the next run.
  // Priority 3: a billing fix only; the books are already right.
  const rank = { Error: 0, Open: 1, Explained: 2 }, PRIO = { 1: 'Recurs until fixed', 2: 'Books wrong, cause to find', 3: 'Billing only, books right' };
  const prio = f => f.class !== 'Error' ? 9 : f.why.some(w => w.test === 'T01' || w.test === 'T03') ? 1 : f.jes.length ? 2 : 3;
  findings.forEach(f => { const n = prio(f); f.priority = f.class === 'Error' ? `${n} · ${PRIO[n]}` : f.class === 'Open' ? 'Needs information' : 'No action'; });
  findings.sort((a, b) => rank[a.class] - rank[b.class] || prio(a) - prio(b) || Math.abs(b.monthly || 0) - Math.abs(a.monthly || 0) || Math.abs(b.billingCorrection) + sumAdj(b) - (Math.abs(a.billingCorrection) + sumAdj(a)));
  findings.forEach((f, i) => f.id = 'F-' + String(i + 1).padStart(2, '0'));

  // ======================================================================= human review: R1 (reference lines signed off), R2 (Controller decision)
  // Code enforces the review; it never performs it. An approval counts only when the finding's reference lines are reviewed,
  // the approver did not review them, and the amounts are the ones that were approved.
  const termAt = {}; terms.forEach(t => termAt[t._line] = t);
  const apprAt = {}; appr.forEach(a => apprAt[a._line] = a);
  const decRows = R('decisions.csv'), usedDec = new Set();
  const notReady = checks.some(c => c.status === 'FAIL');   // a failed input check: the numbers are provisional, so nothing can be approved or posted
  findings.forEach(f => {
    const rel = [], seenRel = new Set();
    const add = (file, row) => { if (!row || seenRel.has(file + row._line)) return; seenRel.add(file + row._line);
      rel.push({ file, line: row._line, key: file === 'contract_terms.csv' ? row.term_line_id : row.message_id, reviewed_by: (row.reviewed_by || '').trim() }); };
    f.evidence.forEach(e => { if (e.file === 'contract_terms.csv') add(e.file, termAt[e.line]); if (e.file === 'approvals.csv') add(e.file, apprAt[e.line]); });
    (f._relyTerms || []).forEach(t => add('contract_terms.csv', t)); delete f._relyTerms;
    const unrev = rel.filter(x => !x.reviewed_by), key = findingKey(C.period, f), amt = amountsOf(f);
    const rv = { key, relies: rel, unreviewed: unrev.map(x => x.key), terms: !rel.length ? 'n/a' : unrev.length ? 'Provisional' : 'Reviewed',
                 decision: 'Pending', approver: '', decided_at: '', note: '', state: f.class === 'Explained' ? 'n/a' : 'Pending', reason: '', line: null };
    const d = f.class === 'Explained' ? null : decRows.find(x => x.finding_key === key);
    if (d) {
      usedDec.add(d);
      Object.assign(rv, { decision: DECISIONS.includes(d.decision) ? d.decision : 'Pending', approver: d.approver, decided_at: d.decided_at, note: d.note, line: d._line });
      const stale = rv.decision !== 'Pending' && AMT_COLS.some(([col, k]) => (cents(d[col]) || 0) !== amt[k]);
      if (stale) Object.assign(rv, { state: 'Stale', reason: 'The amounts changed after this decision was recorded. Decide again.' });
      else if (rv.decision === 'Approved') {
        const reviewers = new Set(rel.map(x => initialsOf(x.reviewed_by)).filter(Boolean));
        if (notReady) Object.assign(rv, { state: 'Blocked', reason: 'The run is Not ready: a check failed, so the amounts are provisional. Fix the inputs and rerun before approving.' });
        else if (!initialsOf(d.approver)) Object.assign(rv, { state: 'Blocked', reason: 'The approval has no approver initials.' });
        else if (unrev.length) Object.assign(rv, { state: 'Blocked', reason: `${unrev.length} reference line(s) behind this finding are not reviewed yet (R1).` });
        else if (reviewers.has(initialsOf(d.approver))) Object.assign(rv, { state: 'Blocked', reason: 'The approver also reviewed the reference lines behind this finding. Another person must approve.' });
        else rv.state = 'Approved';
      } else rv.state = rv.decision;
    }
    f.review = rv;
    const status = notReady ? 'Not ready: do not post (a check failed)' : rv.state === 'Approved' ? `Approved by ${initialsOf(rv.approver)} on ${rv.decided_at || '(no date)'}` : 'Proposed: needs Controller approval';
    f.jes.forEach(j => j.status = status); f.billingDocs.forEach(b => b.status = status);
  });
  // R1 scope: every line a finding relies on, and every line Claude read (amendments and messages).
  // The other lines are parser-read terms of customers whose four sources agree; Gate 1 checks their quote and value,
  // and Gate 3 recomputes from the contract text, so a person's sign-off adds little there.
  const relied = new Set(findings.flatMap(f => f.review.relies.map(x => x.file + '|' + x.key)));
  const byClaude = x => /Claude/.test(x.extracted_by || '');
  const needT = terms.filter(t => relied.has('contract_terms.csv|' + t.term_line_id) || byClaude(t));
  const needM = appr.filter(a => relied.has('approvals.csv|' + a.message_id) || byClaude(a));
  const todoT = needT.filter(t => !(t.reviewed_by || '').trim()), todoM = needM.filter(a => !(a.reviewed_by || '').trim());
  const signoff = { required: needT.map(t => 'contract_terms.csv|' + t.term_line_id).concat(needM.map(a => 'approvals.csv|' + a.message_id)),
                    todo: todoT.length + todoM.length, total: terms.length + appr.length };
  signoff.reviewed = signoff.required.length - signoff.todo;
  check('C11', 'Review', 'Reference lines that need sign-off are signed off by a reviewer (R1)', signoff.todo ? 'WARN' : 'PASS',
    (signoff.todo ? `${signoff.todo} of ${signoff.required.length} lines that need sign-off have no reviewer initials. Findings that rely on them are Provisional and cannot be approved.`
                  : `All ${signoff.required.length} lines that need sign-off are reviewed.`) +
    ` Lines that need sign-off: every line a finding relies on, and every line Claude read. The other ${signoff.total - signoff.required.length} lines are parser-read terms of customers whose four sources agree; Gate 1 and Gate 3 cover them.`,
    todoT.map(t => ev('contract_terms.csv', t._line, t.term_line_id, `${t.document_id} ${t.term}`)).concat(todoM.map(a => ev('approvals.csv', a._line, a.message_id, a.event_type))));
  const act = findings.filter(f => f.class !== 'Explained'), nState = st => act.filter(f => f.review.state === st).length;
  const blocked = act.filter(f => f.review.state === 'Blocked'), staleF = act.filter(f => f.review.state === 'Stale');
  const provisional = findings.filter(f => f.review.terms === 'Provisional');
  const decEv = f => ev('decisions.csv', f.review.line, f.id, `${f.review.state}: ${f.review.reason}`);
  check('C19', 'Review', 'Every finding that needs action has a Controller decision (R2)', act.every(f => ['Approved', 'Rejected', 'Needs information'].includes(f.review.state)) ? 'PASS' : 'WARN',
    `${nState('Approved')} approved · ${nState('Rejected')} rejected · ${nState('Needs information')} need information · ${nState('Pending')} pending · ${blocked.length} blocked · ${staleF.length} stale. ${provisional.length} finding(s) rest on unreviewed reference lines.`,
    blocked.concat(staleF).map(decEv));
  const sod = blocked.filter(f => f.review.reason.startsWith('The approver also'));
  check('C20', 'Review', 'Approver is not the person who reviewed the reference lines (segregation of duties)', sod.length ? 'WARN' : 'PASS',
    sod.length ? `${sod.length} approval(s) blocked: ${sod.map(f => f.id).join(', ')}` : nState('Approved') ? `${nState('Approved')} approval(s); none by a reviewer of the lines behind them` : 'No approvals recorded yet', sod.map(decEv));
  const orphanDec = decRows.filter(x => x.period === C.period && !usedDec.has(x)), oddDec = decRows.filter(x => x.period === C.period && x.decision && !DECISIONS.includes(x.decision));
  check('C21', 'Review', 'Decisions match this run (no stale, unknown or orphan decisions)', orphanDec.length || oddDec.length || staleF.length ? 'WARN' : 'PASS',
    orphanDec.length || oddDec.length || staleF.length ? `${staleF.length} stale · ${oddDec.length} with an unknown decision value · ${orphanDec.length} for a finding not in this run` : `${decRows.filter(x => x.period === C.period).length} decision row(s) for ${C.period}, all matched`,
    orphanDec.concat(oddDec).map(x => ev('decisions.csv', x._line, x.finding_key, `decision "${x.decision}" has no matching finding or is not one of: ${DECISIONS.join(', ')}`)));

  // ---- summary and bridges
  amendNotLoaded.forEach(d => followups.push({ customer: (bySf[d.salesforce_account_id] || {}).name, period: 'Next billing run', text: `Load ${d.document_id} into Stripe so ${MON[+me.slice(5, 7) - 1]} service bills on the amended terms.`, evidence: [ev('contract_register.csv', d._line, d.document_id, 'billing_loaded_at blank')] }));
  const sum = (k) => grid.reduce((s, g) => s + k(g), 0);
  const errs = findings.filter(f => f.class === 'Error');
  const summary = {
    period: C.period, cutoff: C.cutoff, month: MN, nextMonth: NXm,
    underbilled: errs.filter(f => f.billingCorrection > 0).reduce((s, f) => s + f.billingCorrection, 0),
    overbilled: -errs.filter(f => f.billingCorrection < 0).reduce((s, f) => s + f.billingCorrection, 0),
    usageRevAdj: errs.reduce((s, f) => s + (f.revenueAdj[A.usageRev] || 0), 0),
    platformRevAdj: errs.reduce((s, f) => s + (f.revenueAdj[A.platformRev] || 0), 0),
    reclassAdj: errs.reduce((s, f) => s + (f.reclass || 0), 0),
    exposure: findings.filter(f => f.exposure).reduce((s, f) => [s[0] + f.exposure[0], s[1] + f.exposure[1]], [0, 0]),
    gl4010: sum(g => g.usage.accrC), exp4010: sum(g => g.usage.expNet), billed4010: sum(g => g.usage.billedNet),
    gl4000: sum(g => g.platform.glRev), exp4000: sum(g => g.platform.expRev),
    counts: { Error: errs.length, Open: findings.filter(f => f.class === 'Open').length, Explained: findings.filter(f => f.class === 'Explained').length, Followup: followups.length },
    ready: !checks.some(c => c.status === 'FAIL'),
    review: { approved: nState('Approved'), pending: nState('Pending'), blocked: blocked.length, stale: staleF.length, rejected: nState('Rejected'), needsInfo: nState('Needs information'), provisional: provisional.length },
  };
  return { config: C, summary, signoff, checks, findings, followups, grid, jes: findings.flatMap(f => f.jes.map(j => Object.assign({ finding: f.id }, j))),
           billingDocs: findings.flatMap(f => f.billingDocs.map(b => Object.assign({ finding: f.id }, b))) };

  function sumAdj(f) { return Object.values(f.revenueAdj || {}).reduce((s, v) => s + Math.abs(v), 0); }
  function je(dr, cr, amt, c, period, memo, calc) {
    return { period, customer: c.name, ns: c.ns, memo, calc, status: 'Proposed: needs Controller approval',
      lines: [{ account: dr, debit: amt, credit: 0 }, { account: cr, debit: 0, credit: amt }] };
  }
}

// ---------------------------------------------------------------- CSV exports (shared by the app and the CLI)
function toCSV(rows, eol = '\n') { return rows.map(r => r.map(x => { const s = String(x == null ? '' : x); return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }).join(',')).join(eol) + eol; }
// Reference files (written by Python's csv module) use CRLF. Rewriting one with these helpers changes only the cells that were edited.
const writeRef = (header, rows) => toCSV([header].concat(rows.map(o => header.map(h => o[h]))), '\r\n');
function setColumn(text, keyCol, col, values) {
  const t = parseCSV(text);
  t.rows.forEach(r => { if (Object.prototype.hasOwnProperty.call(values, r[keyCol])) r[col] = values[r[keyCol]]; });
  return writeRef(t.header, t.rows);
}
// decisions.csv for download: one row per finding that needs action, edits applied, rows from other periods and orphan rows kept.
function decisionsCSV(r, baseText, edits) {
  const H = OPTIONAL['decisions.csv'], period = r.summary.period;
  const base = baseText ? parseCSV(baseText).rows : [], mine = base.filter(x => x.period === period);
  const out = base.filter(x => x.period !== period);
  const usdAmts = f => { const a = amountsOf(f), o = {}; AMT_COLS.forEach(([col, k]) => o[col] = usd(a[k])); return o; };
  r.findings.filter(f => f.class !== 'Explained').forEach(f => {
    const k = f.review.key, e = edits && edits[k], old = mine.find(x => x.finding_key === k);
    const head = { finding_key: k, period, customer_internal_id: f.ns, customer: f.customer, component: f.component, class: f.class };
    if (e) out.push(Object.assign(head, usdAmts(f), { decision: e.decision || 'Pending', approver: e.approver || '', decided_at: e.decided_at || '', note: e.note || '' }));
    else if (old) out.push(old);
    else out.push(Object.assign(head, usdAmts(f), { decision: 'Pending', approver: '', decided_at: '', note: '' }));
  });
  mine.filter(x => !r.findings.some(f => f.review.key === x.finding_key)).forEach(x => out.push(x));
  return writeRef(H, out);
}
const usd = c => (c / 100).toFixed(2);
function exportsCSV(r) {
  return {
    'findings.csv': toCSV([['finding','class','priority','customer','netsuite_id','component','period','title','billing_correction_usd','rev_4010_adj_usd','rev_4000_adj_usd','reclass_1160_usd','exposure_max_usd','repeats_each_month_if_not_fixed_usd','tests','reasons','calculation','actions','evidence','review_status','approver','review_note','decided_at','terms_review','unreviewed_lines']]
      .concat(r.findings.map(f => [f.id, f.class, f.priority, f.customer, f.ns, f.component, f.period, f.title, usd(f.billingCorrection), usd((f.revenueAdj || {})['4010'] || 0), usd((f.revenueAdj || {})['4000'] || 0), usd(f.reclass || 0),
        f.exposure ? usd(f.exposure[1]) : '', f.monthly != null ? usd(f.monthly) : '', [...new Set(f.why.map(w => w.test))].join(' '), f.why.map(w => `${w.test}: ${w.text}`).join(' | '), f.calc || '', f.actions.join(' | '),
        [...new Set(f.evidence.concat(f.why.flatMap(w => w.evidence || [])).map(e => `${e.file}${e.line ? ':' + e.line : ''} ${e.key}`))].join(' | '),
        f.review.state, f.review.approver, f.review.note, f.review.decided_at, f.review.terms, f.review.unreviewed.join(' | ')]))),
    'proposed_jes.csv': toCSV([['finding','posting_period','customer_internal_id','customer','account','debit','credit','memo','calculation','status']]
      .concat(r.jes.flatMap(j => j.lines.map(l => [j.finding, j.period, j.ns, j.customer, l.account, l.debit ? usd(l.debit) : '', l.credit ? usd(l.credit) : '', j.memo, j.calc, j.status])))),
    'proposed_billing_corrections.csv': toCSV([['finding','document','customer','stripe_customer','linked_invoice','service_period','issue','amount_usd','basis','booking_when_issued','status']]
      .concat(r.billingDocs.map(b => [b.finding, b.type, b.customer, b.stripe, b.linked, b.service, b.issue, usd(Math.abs(b.amount)), b.detail, b.booking, b.status]))),
    'four_way_match.csv': toCSV([['customer','netsuite_id','allowance','rate_usd','metered_runs','expected_usage_usd','stripe_usage_net_usd','gl_4010_usd','usage_status','platform_billing_periods','expected_platform_billing_usd','stripe_platform_billed_usd','expected_platform_rev_usd','gl_4000_usd','target_1160_usd','platform_status']]
      .concat(r.grid.map(g => [g.customer, g.ns, g.usage.allowance, (g.usage.rate / 1e6).toFixed(4), g.usage.accounts ? g.usage.units : '', g.usage.accounts ? usd(g.usage.expNet) : '', usd(g.usage.billedNet), usd(g.usage.accrC), g.status.usage, g.platform.billPeriods, usd(g.platform.expBillC), usd(g.platform.billC), usd(g.platform.expRev), usd(g.platform.glRev), usd(g.platform.target1160), g.status.platform]))),
    'checks.csv': toCSV([['id','group','check','result','detail','evidence']].concat(r.checks.map(c => [c.id, c.group, c.name, c.status, c.detail,
      (c.evidence || []).slice(0, 5).map(e => `${e.file}${e.line ? ':' + e.line : ''} ${e.key}`).join(' | ')]))),
    'unverified_usage_scenarios.csv': toCSV([['workspace','customer','netsuite_id','allowance','rate_usd','own_runs','added_charge_if_verified_owner_usd','note']]
      .concat(r.findings.filter(f => f.scenarios).flatMap(f => f.scenarios.map(x => [f.customer.replace('Unverified workspace ', ''), x.customer, x.ns, x.allowance, (x.rate / 1e6).toFixed(4),
        x.ownRuns == null ? '' : x.ownRuns, usd(x.added), x.ownRuns == null ? 'own usage not measurable (no verified product account); computed as if this were its only usage' : ''])))),
    'followups.csv': toCSV([['customer','period','follow_up']].concat(r.followups.map(x => [x.customer, x.period, x.text]))),
    'summary.csv': toCSV([['measure','usd']].concat([[`Underbilled (${r.summary.month} service)`, usd(r.summary.underbilled)], [`Overbilled (${r.summary.month} service)`, usd(r.summary.overbilled)],
      [`${r.summary.month} 4010 usage revenue change`, usd(r.summary.usageRevAdj)], [`${r.summary.month} 4000 platform revenue change`, usd(r.summary.platformRevAdj)], ['Incremental 1160 reclass', usd(r.summary.reclassAdj)],
      ['GL 4010 posted', usd(r.summary.gl4010)], ['4010 expected', usd(r.summary.exp4010)], ['GL 4000 posted', usd(r.summary.gl4000)], ['4000 expected', usd(r.summary.exp4000)],
      ['Conditional exposure, low (not booked)', usd(r.summary.exposure[0])], ['Conditional exposure, high (not booked)', usd(r.summary.exposure[1])], ['Run ready (no failing checks)', r.summary.ready ? 'yes' : 'NO']])),
  };
}

const api = { run, parseCSV, SCHEMA, OPTIONAL, DECISIONS, fmtUSD, fmtRate, divRound, scaled, exportsCSV, findingKey, decisionsCSV, setColumn, monthName };
if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.BillingEngine = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
