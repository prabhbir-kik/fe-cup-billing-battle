/* Headless runner. Same engine as the browser app.
 *   macOS:  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc app/engine.js app/cli.js -- source reference > outputs/results.json
 *   node:   node app/cli.js source reference > outputs/results.json
 *   CSV:    add a third argument, e.g. csv:findings.csv
 */
var __jscArgs = (typeof arguments !== 'undefined') ? Array.prototype.slice.call(arguments) : [];
(function () {
  const isNode = typeof process !== 'undefined' && process.versions && process.versions.node;
  const E = isNode ? require('./engine.js') : globalThis.BillingEngine;
  const args = isNode ? process.argv.slice(2) : __jscArgs;
  const read = isNode ? (p => require('fs').readFileSync(p, 'utf8')) : readFile;
  const out = isNode ? (s => process.stdout.write(s + '\n')) : print;
  const [exportsDir, refDir, mode = 'json'] = args;   // mode: json | csv:<file name>
  const files = {};
  Object.keys(E.SCHEMA).concat(Object.keys(E.OPTIONAL)).forEach(n => {
    const dir = (n === 'contract_terms.csv' || n === 'approvals.csv' || n in E.OPTIONAL) ? refDir : exportsDir;
    try { files[n] = read(dir + '/' + n); } catch (e) { /* missing file is reported by check C01 */ }
  });
  const results = E.run(files, JSON.parse(read(refDir + '/run_config.json')));
  if (mode === 'json') out(JSON.stringify(results, null, 1));
  // CSV outputs start with a UTF-8 byte-order mark so Windows Excel shows × − · correctly. JSON is unchanged.
  else out('\uFEFF' + E.exportsCSV(results)[mode.slice(4)].replace(/\n$/, ''));
})();
