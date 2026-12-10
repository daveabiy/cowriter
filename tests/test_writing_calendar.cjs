const assert = require('node:assert/strict');
const {localCandidates, serialize} = require('../cowriter/writing-calendar.js');

process.env.TZ = 'America/New_York';
assert.throws(() => localCandidates('2026-02-30','09:15'), /valid date/);
assert.throws(() => localCandidates('2026-03-08','02:30'), /does not exist/);
assert.deepEqual(localCandidates('2026-11-01','01:30').map(ms => new Date(ms).toISOString()),
  ['2026-11-01T05:30:00.000Z','2026-11-01T06:30:00.000Z']);
process.env.TZ = 'Australia/Lord_Howe';
assert.deepEqual(localCandidates('2026-04-05','01:45').map(ms => new Date(ms).toISOString()),
  ['2026-04-04T14:45:00.000Z','2026-04-04T15:15:00.000Z']);

const event = {id:'0123456789abcdef0123456789abcdef', start_ms:Date.parse('2026-11-01T05:30:00Z'),
  updated_at:'2026-10-30T12:45:12.000Z', minutes:90, title:'A comma, semicolon; slash\\ and\n' + 'λ📝'.repeat(45)};
const plain = serialize(event);
assert.ok(plain.endsWith('\r\n'));
assert.doesNotMatch(plain.replaceAll('\r\n',''), /[\n\r]/);
assert.ok(plain.split('\r\n').every(line => Buffer.byteLength(line) <= 75));

// Parse the raw export independently of the serializer, including continuation lines.
function parse(source) {
  const components = [];
  const root = {};
  for (const line of source.replace(/\r\n[ \t]/g,'').trimEnd().split('\r\n')) {
    const colon = line.indexOf(':'), name = line.slice(0,colon), value = line.slice(colon+1);
    const parent = components.at(-1)?.fields || root;
    if (name === 'BEGIN') {
      const fields = {};
      parent[value] = fields;
      components.push({name:value,fields});
    } else if (name === 'END') assert.equal(components.pop().name,value);
    else parent[name] = value;
  }
  assert.equal(components.length,0);
  return root.VCALENDAR;
}

const calendar = parse(plain);
const entry = calendar.VEVENT;
assert.equal(calendar.VERSION,'2.0');
assert.match(calendar.PRODID,/Cowriter/);
assert.equal(entry.DTSTAMP,'20261030T124512Z');
assert.equal(entry.DTSTART,'20261101T053000Z');
assert.equal(entry.DTEND,'20261101T070000Z');
assert.equal(entry.SUMMARY,'A comma\\, semicolon\\; slash\\\\ and\\n' + 'λ📝'.repeat(45));
assert.equal(entry.DESCRIPTION,undefined);
assert.equal(entry.VALARM,undefined);
const revised = parse(serialize({...event, minutes:30, description:'Notes;\r\nPassage file: chapter/file.tex', alarm:15})).VEVENT;
assert.equal(revised.UID,entry.UID);
assert.equal(revised.DESCRIPTION,'Notes\\;\\nPassage file: chapter/file.tex');
assert.equal(revised.VALARM.TRIGGER,'-PT15M');
assert.equal(revised.VALARM.ACTION,'DISPLAY');
assert.throws(() => serialize({...event, minutes:0}), /Duration/);
assert.throws(() => serialize({...event, alarm:1.5}), /Reminder/);
console.log('PASS RFC 5545 contents, privacy defaults, stable UID, UTF-8 folding, local gaps and 30/60-minute folds');
