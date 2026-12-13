'use strict';
/**
 * Rule-based Document Question Answering engine.
 * No NLP, no RAG: sentences -> facts (regex rules) -> forward chaining -> pattern-matched questions.
 */

const NUM = { no: 0, zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
const ORD = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth'];

const norm = s => s.toLowerCase().replace(/[^\w\s]/g, '').trim().replace(/^(the|a|an) /, '');
const sing = w => norm(w).replace(/ies$/, 'y').replace(/([^s])s$/, '$1');

// ---- Sentence -> fact extraction rules: [regex, (match) => [[relation, subject, object], ...]]
const EXTRACT = [
  [/^(.+?) and (.+?) are moons of (.+)$/i, m => [['moon_of', m[1], m[3]], ['moon_of', m[2], m[3]]]],
  [/^(.+?) is (?:a moon|a natural satellite) of (.+)$/i, m => [['moon_of', m[1], m[2]]]],
  [/^(.+?) is the (largest|smallest|hottest|coldest) ([\w ]+?)(?: in the .+)?$/i,
    m => [['is_a', m[1], m[3]], ['sup', m[1], m[2].toLowerCase() + '|' + norm(m[3])]]],
  [/^(.+?) is the (first|second|third|fourth|fifth|sixth|seventh|eighth|ninth) planet from the Sun$/i,
    m => [['pos', m[1], ORD.indexOf(m[2].toLowerCase()) + 1]]],
  [/^the ([\w ]+?) of (.+?) is (?:about |approximately )?([\d,.]+)\s*(\w+)?$/i,
    m => [['attr:' + norm(m[1]), m[2], m[3].replace(/,/g, '') + '|' + (m[4] || '')]]],
  [/^(.+?) is (?:also )?(?:called|known as|nicknamed) (.+)$/i, m => [['alias', m[1], m[2]]]],
  [/^(.+?) has (\d+|no|one|two|three|four|five|six|seven|eight|nine|ten) moons?$/i,
    m => [['moons', m[1], NUM[m[2].toLowerCase()] ?? +m[2]]]],
  [/^(\w+) has (?:(?:prominent|faint|thin|many) )?rings$/i, m => [['feat', m[1], 'rings']]],
  [/^(.+?) (?:orbits|revolves around) (.+)$/i, m => [['orbits', m[1], m[2]]]],
  [/^(.+?) was discovered in (\d{4})$/i, m => [['found', m[1], m[2]]]],
  [/^(.+?) is known for (.+)$/i, m => [['feat', m[1], m[2]]]],
  [/^(.+?) is made (?:mostly |mainly )?of (.+)$/i, m => [['made', m[1], m[2]]]],
  [/^(.+?) is (?:a|an) ([\w ]+)$/i, m => [['is_a', m[1], m[2]]]]
];

const UNKNOWN = ["I don't know. The knowledge base has no information to answer that.", []];

function createKB() {
  let F = new Map();   // facts: key "rel~subj~obj" -> {r, s, o, w (why)}
  let D = {};          // display names
  let sentences = [];

  const name = k => D[k] || k;
  const ent = r => {
    const k = norm(r);
    D[k] = D[k] || r.trim().replace(/^(the|a|an) /i, '');
    return k;
  };
  const has = (r, s, o) => F.has(r + '~' + s + '~' + o);
  const add = (r, s, o, w) => {
    if (has(r, s, o)) return false;
    F.set(r + '~' + s + '~' + o, { r, s, o, w });
    return true;
  };
  const subj = (r, o) => [...F.values()].filter(f => f.r == r && f.o == o).map(f => f.s).sort();
  const objs = (r, s) => [...F.values()].filter(f => f.r == r && f.s == s).map(f => f.o);
  const why = (r, s, o, d = 0) => {
    const f = F.get(r + '~' + s + '~' + o);
    if (!f || d > 4) return [];
    return typeof f.w == 'string' ? [f.w] : [f.w[0], ...f.w.slice(1).flatMap(p => why(...p, d + 1))];
  };

  // ---- Build knowledge base from raw document text
  function build(text) {
    F = new Map();
    D = {};
    sentences = String(text)
      .split(/\n\s*\n/)
      .flatMap(b => b.replace(/\n/g, ' ').split(/(?<=[.!?])\s+/))
      .map(s => s.trim())
      .filter(Boolean);

    sentences.forEach((t, i) => {
      const b = t.replace(/[.!? ]+$/, '');
      if (b.split(/\s+/).length < 3) return;
      for (const [rx, handler] of EXTRACT) {
        const m = b.match(rx);
        if (!m) continue;
        for (let [r, s, o] of handler(m)) {
          s = ent(s);
          if (r == 'is_a') o = sing(o);
          else if (['moon_of', 'orbits', 'alias'].includes(r)) o = ent(o);
          else if (r == 'feat' || r == 'made') o = norm(o);
          add(r, s, String(o), `Sentence ${i + 1}: "${t}"`);
        }
        break;
      }
    });

    const stated = F.size;
    if (D.sun) add('part_of', 'sun', 'solar system', ['Rule R4b']);

    // ---- Forward chaining until no new fact is inferred
    let changed = true;
    while (changed) {
      changed = false;
      for (const { r, s, o } of [...F.values()]) {
        const p = [r, s, o];
        if (r == 'moon_of') {
          changed = add('orbits', s, o, ['Rule R2', p]) || changed;
          changed = add('is_a', s, 'moon', ['Rule R2b', p]) || changed;
        }
        if (r == 'orbits') {
          changed = add('has_sat', o, s, ['Rule R3', p]) || changed;
          if (o == 'sun') changed = add('part_of', s, 'solar system', ['Rule R4', p]) || changed;
          if (has('part_of', o, 'solar system'))
            changed = add('part_of', s, 'solar system', ['Rule R5', p, ['part_of', o, 'solar system']]) || changed;
        }
        if (r == 'is_a')
          for (const z of objs('is_a', o))
            changed = add('is_a', s, z, ['Rule R1', p, ['is_a', o, z]]) || changed;
      }
    }
    return { stated, inferred: F.size - stated, sentences: sentences.length };
  }

  // ---- Helpers for question answering
  const res = t => {
    const k = norm(t);
    const a = [...F.values()].find(f => f.r == 'alias' && f.o == k);
    return a ? a.s : D[k] ? k : null;
  };
  const inst = c => {
    const classes = new Set([...F.values()].filter(f => f.r == 'is_a').map(f => f.o));
    return subj('is_a', c).filter(x => !classes.has(x));
  };
  const list = a => a.map(name).join(', ');
  const diam = e => {
    const v = objs('attr:diameter', e)[0];
    return v ? parseFloat(v) : null;
  };
  const yn = (r, s, o, t) =>
    has(r, s, o) ? ['Yes. ' + t + '.', why(r, s, o)] : ['No. The knowledge base does not support that.', ['Closed-world assumption']];

  // ---- Question patterns: [regex, handler -> [answer, reasons] | falsy]
  const QUESTIONS = [
    [/^is (.+?) part of (.+)$/, (e, c) => (e = res(e)) && yn('part_of', e, norm(c), name(e) + ' is part of the Solar System')],
    [/^is (.+?) (larger|bigger|smaller) than (.+)$/, (a, w, b) => {
      a = res(a); b = res(b);
      const x = diam(a), y = diam(b);
      return x && y && [((w == 'smaller' ? x < y : x > y) ? 'Yes. ' : 'No. ') + `${name(a)} (${x} km) vs ${name(b)} (${y} km).`, ['Comparison of diameters']];
    }],
    [/^does (.+?) orbit (.+)$/, (a, b) => { a = res(a); b = res(b); return a && b && yn('orbits', a, b, name(a) + ' orbits ' + name(b)); }],
    [/^is (.+?) (?:a|an) (.+)$/, (e, c) => (e = res(e)) && yn('is_a', e, sing(c), name(e) + ' is a ' + sing(c))],
    [/^which (?:\w+ )?is (larger|bigger|smaller),? (.+?) or (.+)$/, (w, a, b) => {
      a = res(a); b = res(b);
      const x = diam(a), y = diam(b);
      return x && y && [name((w == 'smaller' ? x < y : x > y) ? a : b) + ' is ' + w + '.', ['Comparison of diameters']];
    }],
    [/^how many moons (?:does|do) (.+?) have$/, e => {
      e = res(e);
      const n = e && objs('moons', e)[0];
      return n != null && [`${name(e)} has ${n} moon(s).`, why('moons', e, n)];
    }],
    [/^how many ([\w ]+?) are there$/, c => {
      c = sing(c);
      const x = inst(c);
      return x.length && [`There are ${x.length} ${c}s: ${list(x)}.`, ['Counted after inference']];
    }],
    [/^when was (.+?) discovered$/, e => {
      e = res(e);
      const y = e && objs('found', e)[0];
      return y && [`${name(e)} was discovered in ${y}.`, why('found', e, y)];
    }],
    [/^what is the position of (.+)$/, e => {
      e = res(e);
      const p = e && objs('pos', e)[0];
      return p && [`${name(e)} is the ${ORD[p - 1]} planet from the Sun.`, why('pos', e, p)];
    }],
    [/^what is the ([\w ]+?) of (.+)$/, (a, e) => {
      e = res(e);
      const v = e && objs('attr:' + a, e)[0];
      return v && [`The ${a} of ${name(e)} is ${v.replace('|', ' ')}.`, why('attr:' + a, e, v)];
    }],
    [/^which planet is (?:the )?(\w+) from the sun$/, n => {
      const p = String(ORD.indexOf(n) + 1), x = subj('pos', p)[0];
      return x && [`${name(x)} is the ${n} planet from the Sun.`, why('pos', x, p)];
    }],
    [/^(?:which|what) (?:is the )?(?:(\w+) is the )?(largest|smallest|hottest) ?(\w*)/, (c, s, d) => {
      const k = c || d, x = subj('sup', s + '|' + k)[0];
      return x && [`${name(x)} is the ${s} ${k}.`, why('sup', x, s + '|' + k)];
    }],
    [/^which \w+ is (?:called|known as) (.+)$/, a => { const e = res(a); return e && [`${name(e)} is called ${a}.`, []]; }],
    [/^which (\w+) (?:is known for|have) (.+)$/, (c, f) => {
      const x = subj('feat', norm(f)).filter(e => has('is_a', e, sing(c)));
      return x.length && [list(x) + ': ' + f + '.', x.flatMap(e => why('feat', e, norm(f)))];
    }],
    [/^what is (.+?) made of$/, e => {
      e = res(e);
      const m = e && objs('made', e)[0];
      return m && [`${name(e)} is made mostly of ${m}.`, why('made', e, m)];
    }],
    [/^(?:list the moons of|what are the moons of) (.+)$/, e => {
      e = res(e);
      const x = subj('moon_of', e);
      return x.length && ['Moons in the document: ' + list(x) + '.', []];
    }],
    [/^(?:which|what) (?:(\w+) )?orbits? (.+)$/, (c, e) => {
      e = res(e);
      const x = subj('orbits', e).filter(a => !c || has('is_a', a, sing(c)));
      return x.length && [list(x) + ' orbit(s) ' + name(e) + '.', []];
    }],
    [/^which \w+ are (.+)$/, c => { const x = inst(sing(c)); return x.length && [list(x) + ' are ' + c + '.', []]; }],
    [/^(?:what|who) (?:is|are) (.+)$/, e => {
      e = res(e);
      if (!e) return;
      const b = objs('is_a', e).map(c => 'a ' + c).concat(
        objs('moon_of', e).map(p => 'a moon of ' + name(p)),
        objs('alias', e).map(a => 'also called ' + name(a)),
        objs('orbits', e).map(p => 'orbiting ' + name(p)));
      return b.length && [name(e) + ' is ' + b.join('; ') + '.', []];
    }]
  ];

  function ask(question) {
    const q = String(question).trim().toLowerCase()
      .replace(/[?!.]+$/, '')
      .replace(/^what's\b/, 'what is')
      .replace(/^tell me about /, 'what is ');
    let out = UNKNOWN;
    for (const [rx, handler] of QUESTIONS) {
      const m = q.match(rx);
      if (m) { out = handler(...m.slice(1)) || UNKNOWN; break; }
    }
    return { answer: out[0], because: [...new Set(out[1])].slice(0, 4) };
  }

  return { build, ask };
}

module.exports = { createKB };
