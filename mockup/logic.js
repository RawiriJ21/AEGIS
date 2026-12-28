class Component extends DCLogic {
  state = { page: 'home', sym: 'PNMU', back: 'home', range: 'Today', h: null, span: '3 months', c: null, day: '12-23', month: 12, story: 'kauf', trades: 'open', still: false, tick: 0 };
  noise = {}; shapes = {};
  // Where prices come from. This mockup invents them, so it never says that you can enter.
  quotes = { real: false, fresh: 15 };
  seen = Date.now(); clock = () => Date.now();
  componentDidMount() {
    this.calm = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
    this.timer = setInterval(() => {
      if (this.state.still || this.calm.matches) { this.setState({}); return; }
      this.seen = this.clock();
      Object.keys(this.stocks).forEach((s) => { this.noise[s] = 0.8 * (this.noise[s] || 0) + (Math.random() - 0.5) * 0.0016; });
      this.setState({ tick: this.state.tick + 1 });
    }, 1600);
  }
  componentWillUnmount() { clearInterval(this.timer); }
  // Invented shares: name, yesterday's close, price now.
  stocks = {
    HRBT: ['Harbour Tools', 166.20, 168.68], KAUF: ['Kauri Freight', 67.85, 69.31], TIDW: ['Tidewater Media', 143.05, 142.14], LNTN: ['Lantern Health', 164.95, 164.33],
    PNMU: ['Pounamu Systems', 52.70, 53.05], BLFN: ['Bluefin Energy', 88.10, 87.60], SCWR: ['Southern Copper Wire', 90.10, 91.90], MRDF: ['Meridian Foods', 77.30, 76.70],
    TOTR: ['Totara Robotics', 96.40, 103.92], RIMU: ['Rimu Outdoor', 50.60, 52.97], SLTW: ['Saltwater Studios', 66.20, 68.45], MOAX: ['Moa Airlines', 98.70, 91.99], CPBY: ['Copper Bay', 73.40, 70.24], NLGT: ['Northlight Labs', 119.30, 115.96], EMBR: ['Ember Retail', 37.20, 36.49],
    CBLT: ['Cobalt Rail', 113.90, 114.60], FRST: ['Frostline Storage', 79.90, 80.35], WKTU: ['Wakatu Foods', 61.80, 62.05], FRNL: ['Fernleaf Paper', 80.10, 80.42], QRLN: ['Quarry Lane', 161.30, 160.85],
    GLCR: ['Glacier Water', 70.90, 70.24], KORU: ['Koru Airports', 118.40, 117.30]
  };
  open = [
    { sym: 'HRBT', side: 'Long', n: 6, inn: 164.80, stop: 160.06, target: 173.26, left: 2, k: 3, why: 'It dipped to its 20-day average while the market was climbing, on quiet volume, then turned back up.', change: 'A close below $160.06, or two more days without reaching the target.' },
    { sym: 'KAUF', side: 'Long', n: 15, inn: 68.01, stop: 66.28, target: 71.75, left: 2, k: 3, why: 'It is beating the market this month, and it has bounced from the same price three times.', change: 'A fall through $66.28. That price has held three times, so a break would matter.' },
    { sym: 'TIDW', side: 'Short', n: 7, inn: 141.57, stop: 146.63, target: 135.24, left: 1, k: 4, why: 'It turned back at its old high for the third time and closed lower. A short earns when the price falls.', change: 'It has one day left, so it ends tomorrow either way. A short has no upper limit on its loss if the price jumps overnight.' },
    { sym: 'LNTN', side: 'Long', n: 6, inn: 164.49, stop: 161.21, target: 174.51, left: 4, k: 2, why: 'It broke out of a tight range, and the target is three times as far away as the stop.', change: 'A close back inside the range, below $161.21.' }
  ];
  next = [
    { sym: 'PNMU', side: 'Long', n: 20, zone: [52.10, 52.60], stop: 50.40, target: 56.60, ready: true, short: 'Waiting for the price to come down into the entry zone.', why: 'It is dipping to its 20-day average in a rising market. The planned profit is almost twice the planned loss.', change: 'Above $54 the idea ends. If it never traded in the zone, nothing was missed.' },
    { sym: 'BLFN', side: 'Short', n: 11, zone: [88.20, 89.00], stop: 91.60, target: 81.80, ready: true, second: true, short: 'You have cash for one of the two. AEGIS puts PNMU first.', why: 'It keeps failing under $90 while other energy shares fall. A short earns when the price drops.', change: 'A close above $91.60. A short has no upper limit on its loss if the price jumps overnight.' },
    { sym: 'SCWR', side: 'Long', n: 11, zone: [90.20, 91.40], stop: 87.30, target: 98.90, skip: true, short: 'Too few of its shares trade each day.', why: 'The setup is good, but so few shares trade that getting out quickly could cost more than planned.', change: 'Twice as much trading for a week. AEGIS keeps following it, to learn what skipping costs you.' },
    { sym: 'MRDF', side: 'Short', n: 13, zone: [76.10, 77.00], stop: 79.40, target: 70.80, skip: true, short: 'It reports results tonight.', why: 'The price is weak, but tonight\'s results could make it jump far past the stop.', change: 'Look again on Thursday, when the results are known.' }
  ];
  // Ideas that were not traded. Only `skip` could really have been filled, so only those get an amount.
  gone = [
    { sym: 'SLTW', group: 'skip', side: 'Long', n: 14, zone: [63.10, 63.80], stop: 60.90, target: 68.20, k: 4, end: 68.20, say: 'AEGIS said skip, because the target was only one and a half times as far away as the stop.', then: 'It traded in the zone, and later reached its target.' },
    { sym: 'KORU', group: 'skip', side: 'Long', n: 8, zone: [121.20, 122.40], stop: 118.20, target: 129.80, k: 4, end: 118.20, say: 'AEGIS said skip, because results were due within days.', then: 'It traded in the zone, and later fell through its stop.' },
    { sym: 'RIMU', group: 'nofill', side: 'Long', n: 20, zone: [48.90, 49.40], stop: 47.10, target: 52.90, k: 6, say: 'It opened at $50.65, above the zone, and never came back to it.', then: 'No order at those prices could be filled. Nothing was missed.' },
    { sym: 'GLCR', group: 'nofill', side: 'Short', n: 14, zone: [74.90, 75.60], stop: 77.80, target: 70.60, k: 5, say: 'It dropped to $73.80 overnight, below the zone, and never came back up.', then: 'No order at those prices could be filled. Nothing was missed.' },
    { sym: 'FRST', group: 'unknown', side: 'Long', n: 12, zone: [78.10, 78.70], stop: 76.40, target: 83.20, k: 5, say: 'The prices of one hour are missing.', then: 'Nobody can say if it traded in the zone, so there is no amount.' },
    { sym: 'WKTU', group: 'capacity', side: 'Long', n: 16, zone: [60.40, 60.90], stop: 58.90, target: 65.10, k: 3, say: 'There was cash for one of two ideas, and KAUF went first.', then: 'Taking it would have meant no KAUF, so it gets no amount of its own.' }
  ];
  done = [
    ['12-24', 'QRLN', 'Long', 6, 160.24, 162.02, 'Time ran out'], ['12-23', 'EMBR', 'Short', 25, 39.60, 37.63, 'Reached its target'], ['12-23', 'NLGT', 'Long', 8, 124.78, 120.80, 'Hit its stop'], ['12-23', 'CPBY', 'Short', 14, 70.20, 73.05, 'Opened past its stop'],
    ['12-22', 'CBLT', 'Long', 9, 108.20, 114.24, 'Reached its target'], ['12-21', 'FRNL', 'Long', 12, 83.10, 80.55, 'Hit its stop'], ['12-18', 'HRBT', 'Long', 6, 151.20, 157.90, 'Reached its target'], ['12-17', 'SLTW', 'Long', 14, 61.40, 64.90, 'Reached its target'], ['12-17', 'MOAX', 'Short', 10, 94.00, 95.10, 'Time ran out'],
    ['12-15', 'QRLN', 'Short', 6, 168.10, 172.90, 'Hit its stop'], ['12-14', 'RIMU', 'Long', 20, 47.20, 49.60, 'Reached its target'], ['12-11', 'CBLT', 'Long', 10, 99.50, 101.20, 'Time ran out'], ['12-10', 'EMBR', 'Short', 22, 43.90, 45.20, 'Hit its stop'], ['12-10', 'TOTR', 'Long', 11, 88.30, 92.90, 'Reached its target'],
    ['12-08', 'NLGT', 'Long', 8, 117.00, 121.90, 'Reached its target'], ['12-07', 'FRNL', 'Short', 12, 86.00, 88.40, 'Hit its stop'], ['12-03', 'SLTW', 'Long', 15, 57.10, 59.80, 'Reached its target'], ['12-02', 'RIMU', 'Long', 21, 45.90, 44.70, 'Hit its stop'], ['12-01', 'CPBY', 'Short', 14, 74.60, 71.30, 'Reached its target'],
    ['11-30', 'HRBT', 'Long', 7, 146.10, 149.20, 'Time ran out'], ['11-25', 'KAUF', 'Long', 15, 62.30, 65.40, 'Reached its target'], ['11-24', 'BLFN', 'Short', 11, 92.40, 95.10, 'Hit its stop'], ['11-20', 'MRDF', 'Short', 12, 82.60, 79.20, 'Reached its target'], ['11-18', 'LNTN', 'Long', 6, 158.10, 154.60, 'Hit its stop'], ['11-17', 'TOTR', 'Long', 12, 80.20, 84.60, 'Reached its target'],
    ['11-13', 'SCWR', 'Long', 11, 86.40, 84.10, 'Hit its stop'], ['11-11', 'PNMU', 'Long', 20, 47.90, 48.60, 'Time ran out'], ['11-10', 'MOAX', 'Short', 10, 104.20, 99.10, 'Reached its target'], ['11-05', 'EMBR', 'Long', 22, 44.10, 42.80, 'Hit its stop'], ['11-03', 'CBLT', 'Long', 10, 94.30, 98.70, 'Reached its target']
  ].map(([day, sym, side, n, inn, out, end]) => ({ day, sym, side, n, inn, out, end }));
  news = [
    { id: 'kauf', sym: 'KAUF', ago: '18 min ago', head: 'Kauri Freight wins a five-year deal to run the southern shipping route', body: ['The company will move cargo between four ports from March. It says the deal is its largest so far.', 'The share rose in the first hour of trading, with about twice its usual volume.'], you: 'You own 15 shares. The stop stays where it is. AEGIS never moves it because of a headline.' },
    { id: 'totr', sym: 'TOTR', ago: '41 min ago', head: 'Totara Robotics jumps after its best quarter yet', body: ['Orders for its warehouse robots grew faster than the company had expected.', 'It is today\'s biggest climber among the shares AEGIS follows.'], you: 'You don\'t own it. After a jump this big there is no safe entry, so AEGIS leaves it alone.' },
    { id: 'market', ago: '1 hour ago', head: 'Shares climb for a fourth day, and most of the market is joining in', body: ['About two in three shares are up today. Transport and technology lead.', 'Energy is the only group that is falling.'], you: 'The market still counts as a bull market, so long trades get the first look.' },
    { id: 'mrdf', sym: 'MRDF', ago: '2 hours ago', head: 'Meridian Foods reports its results tonight after the close', body: ['The price has drifted down for two weeks ahead of the numbers.'], you: 'This is why AEGIS says skip. A surprise tonight could jump far past any stop.' },
    { id: 'moax', sym: 'MOAX', ago: '3 hours ago', head: 'Moa Airlines cuts its forecast as fuel gets dearer', body: ['The airline now expects a smaller profit next year. It is today\'s biggest faller.'], you: 'You don\'t own it, and AEGIS has no trade planned.' },
    { id: 'scwr', sym: 'SCWR', ago: '5 hours ago', head: 'Copper touches a three-month high', body: ['Cable and wire makers rose with the metal. Southern Copper Wire gained about 2%.'], you: 'AEGIS likes the chart but skips it, because too few of its shares trade each day.' }
  ];
  walk(seed, pts, vol) {
    let s = seed; const rnd = () => { s = (s * 1664525 + 1013904223) % 4294967296; return s / 4294967296 - 0.5; };
    const out = [];
    for (let j = 0; j < pts.length - 1; j++) {
      const [a, p] = pts[j], [b, q] = pts[j + 1], w = [0];
      for (let i = 1; i <= b - a; i++) w.push(w[i - 1] + rnd() * vol * 2);
      for (let i = j ? 1 : 0; i <= b - a; i++) { const t = i / (b - a); out.push((p + (q - p) * t) * (1 + w[i] - w[b - a] * t)); }
    }
    return out;
  }
  plan(sym) {
    const f = (l) => l.find((t) => t.sym === sym);
    if (f(this.open)) return { kind: 'open', ...f(this.open) };
    if (f(this.next)) return { kind: 'next', ...f(this.next) };
    if (f(this.gone)) return { kind: 'gone', ...f(this.gone) };
    if (f(this.done)) return { kind: 'done', ...f(this.done) };
    return { kind: 'none', side: 'Long', n: 0 };
  }
  // Sixty invented days for one share, which pass through the entry and exit of its trade.
  days(sym) {
    if (this.shapes[sym]) return this.shapes[sym];
    const [, prev, now] = this.stocks[sym], t = this.plan(sym), up = t.side === 'Long', seed = [...sym].reduce((a, c) => a * 31 + c.charCodeAt(0), 7);
    const mid = t.zone ? (t.zone[0] + t.zone[1]) / 2 : t.inn, first = prev * (up ? 0.9 : 1.1);
    const pts = { open: [[0, first], [59 - t.k, t.inn], [58, prev]], next: [[0, first], [44, prev * (up ? 1.05 : 0.94)], [58, prev]], gone: t.group === 'nofill' ? [[0, first], [58 - t.k, mid], [59 - t.k, mid * (up ? 1.03 : 0.976)], [58, prev]] : t.group === 'skip' ? [[0, first], [57 - t.k, mid * 0.985], [59 - t.k, mid], [58, prev]] : [[0, first], [58 - t.k, mid], [58, prev]], done: [[0, first], [50, t.inn], [55, t.out], [58, prev]], none: [[0, first], [58, prev]] }[t.kind];
    const c = [...this.walk(seed, pts, 0.017), now], w = this.walk(seed + 5, [[0, 1], [180, 1]], 0.006);
    // A trade still waiting for its entry has not touched the entry zone in the last weeks.
    const away = t.ready ? 26 : t.group === 'nofill' ? 58 - t.k : 99, wait = (p, i) => (i > away ? (up ? Math.max(p, t.zone[1] * 1.004 + 0.3 * Math.abs(p - t.zone[1])) : Math.min(p, t.zone[0] * 0.996 - 0.3 * Math.abs(p - t.zone[0]))) : p);
    const keep = (p, i) => (away < 99 ? wait(p, i) : t.kind === 'open' && i >= 59 - t.k ? Math.min(Math.max(t.stop, t.target) - prev * 0.004, Math.max(Math.min(t.stop, t.target) + prev * 0.004, p)) : p);
    const list = c.map((p, i) => {
      const close = keep(p, i), start = keep(i ? c[i - 1] * w[i] : p * 0.995, i), r = prev * (0.003 + 0.4 * Math.abs(w[60 + i] - 1));
      return { o: start, c: close, h: keep(Math.max(start, close) + r, i), l: keep(Math.min(start, close) - r, i) };
    });
    const today = this.walk(seed + 9, [[0, prev], [36, now]], 0.0022);
    return (this.shapes[sym] = { list, today });
  }
  // All money is counted in whole cents and only divided for display. Costs are 0.1% for each side: spread, slippage and fees.
  cents(x) { return Math.sign(x) * Math.round(Math.abs(x) * 100 + 1e-7); }
  cost(n, ...prices) { return Math.floor((n * prices.reduce((a, p) => a + this.cents(p), 0) + 500) / 1000) / 100; }
  net(t, out, inn = t.inn) { return ((t.side === 'Long' ? 1 : -1) * (this.cents(out) - this.cents(inn)) * t.n - this.cents(this.cost(t.n, out, inn))) / 100; }
  tileAmount(x) { return Math.abs(x) < 0.50 ? x : Math.sign(x) * Math.round(Math.abs(x)); }
  add(list) { return list.reduce((a, x) => a + this.cents(x), 0) / 100; }
  // One answer for the ticker, the cards and the page of a share. Only a real and fresh price inside the zone can say Enter.
  fresh(age) {
    return Number.isFinite(age) && age >= 0 && Number.isFinite(this.quotes.fresh) && this.quotes.fresh > 0 && age <= this.quotes.fresh;
  }
  judge(t, p, age) {
    if (t.skip) return { verdict: 'Skip', zoneWord: 'Reference zone', verdictInk: 'var(--soft)', zoneInk: 'var(--soft)' };
    const inside = Number.isFinite(p) && p > 0 && t.zone.every(Number.isFinite) && p >= t.zone[0] && p <= t.zone[1];
    const ok = inside && t.ready === true && !t.second && this.quotes.real === true && this.fresh(age);
    return { verdict: ok ? 'Enter' : 'Watch' + (t.second ? ', second in line' : inside ? ', price in the zone' : ''), zoneWord: 'Entry zone', verdictInk: 'var(--hot)', zoneInk: 'var(--hot)' };
  }
  // One book for the calendar, the trades and the account. The first two lines were invented once. Everything else follows from the trades.
  book = { start: 10000, earlier: 240.29, coreCost: 5180 };
  renderVals() {
    const s = this.state, set = (x) => () => this.setState(x);
    const go = (x) => () => { this.setState({ h: null, c: null, ...x }); try { (document.scrollingElement || document.documentElement).scrollTop = 0; } catch (e) {} };
    const see = (sym) => go({ page: 'stock', sym, back: s.page === 'stock' ? s.back : s.page });
    const num = (x, d = 2) => Math.abs(x).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
    const usd = (x, d = 2) => '$' + num(x, d), sign = (x) => (x < 0 ? '−' : x > 0 ? '+' : ''), plus = (x, d = 2) => sign(x) + usd(x, d), shown = (x, d) => Math.sign(x) * Math.round(Math.abs(x) * 10 ** d) / 10 ** d, pc = (x, d = 1) => sign(shown(x, d)) + num(x, d) + '%';   // A sign only for what the reader can see.
    const UP = 'var(--up)', DOWN = 'var(--down)', ink = (x) => (x < 0 ? DOWN : x > 0 ? UP : 'var(--ink)');
    const px = (sym) => Math.round(100 * this.stocks[sym][2] * (1 + (this.noise[sym] || 0))) / 100;
    const now = this.clock(), known = Number.isSafeInteger(now) && Number.isSafeInteger(this.seen) && this.seen >= 0 && now >= this.seen;
    const age = known ? (now - this.seen) / 1000 : NaN, old = !this.fresh(age), seconds = Math.ceil(age);
    const face = (sym, side) => ({ sym, name: this.stocks[sym][0], side, sideInk: side === 'Long' ? UP : DOWN, arrow: side === 'Long' ? 'M1 9 L5 2 L9 9 Z' : 'M1 2 L5 9 L9 2 Z', see: see(sym) });
    const months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
    const nice = (day) => +day.slice(3) + ' ' + months[+day.slice(0, 2) - 1].slice(0, 3);
    // A small chart: line, shaded result since the entry, entry zone and last price.
    const mini = (sym, t, color) => {
      const all = this.days(sym).list.slice(-30).map((d) => d.c); all[29] = px(sym);
      const marks = t.zone || (t.inn ? [t.inn] : []), hi = Math.max(...all, ...marks), lo = Math.min(...all, ...marks), y = (p) => 6 + 88 * (hi - p) / (hi - lo), x = (i) => (i * 300) / 29;
      const line = all.map((p, i) => (i ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(p).toFixed(2)).join(' '), from = 29 - (t.k || 0);
      const area = t.inn ? 'M' + x(from) + ' ' + y(t.inn) + ' ' + all.slice(from).map((p, i) => 'L' + x(from + i).toFixed(1) + ' ' + y(p).toFixed(2)).join(' ') + ' L300 ' + y(t.inn) + ' Z' : 'M0 0';
      return { line, area, color, entry: t.inn ? 'M0 ' + y(t.inn) + ' L300 ' + y(t.inn) : 'M0 0', bandTop: t.zone ? y(t.zone[1]) : 0, bandH: t.zone ? Math.max(3, y(t.zone[0]) - y(t.zone[1])) : 0, dot: y(all[29]) };
    };
    // The account.
    const B = this.book, add = (l) => this.add(l), ended0 = this.done.map((t) => ({ day: t.day, r: this.net(t, t.out) })), monthOf = (m) => add(ended0.filter((x) => +x.day.slice(0, 2) === m).map((x) => x.r));
    const core = this.cents(5421 * (1 + 0.5 * ((this.noise.CBLT || 0) + (this.noise.FRNL || 0)))) / 100, corePrev = 5402.6;
    const cash = add([B.start, B.earlier, ...ended0.map((x) => x.r), -B.coreCost, ...this.open.flatMap((t) => [-t.n * t.inn, -this.cost(t.n, t.inn)])]);
    const held = (t, p) => this.cents(t.n * (t.side === 'Long' ? p : 2 * t.inn - p)) / 100;
    const swing = add(this.open.map((t) => held(t, px(t.sym)))), swingPrev = add(this.open.map((t) => held(t, this.stocks[t.sym][1])));
    const total = add([cash, core, swing]), before = add([cash, corePrev, swingPrev]), today = add([total, -before]);
    const openNow = add(this.open.map((t) => this.net(t, px(t.sym)))), ifStopped = add(this.open.map((t) => this.net(t, t.stop))), limit = 0.02 * total;
    const unpaid = add(this.open.flatMap((t) => [this.cost(t.n, px(t.sym), t.inn), -this.cost(t.n, t.inn)]));
    const lines = [['Started with', B.start], ['Swing trades, January to October', B.earlier], ['Swing trades, November', monthOf(11)], ['Swing trades, December', monthOf(12)], ['Monthly winners, after costs', add([core, -B.coreCost])], ['Open trades, if they ended now', openNow], ['Their closing costs, not paid yet', unpaid]];
    // Everything opens 20% lower. Each part on its own, and then the short alone 20% higher.
    const fall = 0.2, legs = this.open.map((t) => ({ t, v: this.cents(t.n * px(t.sym)) / 100 })), longs = add([core, ...legs.filter((l) => l.t.side === 'Long').map((l) => l.v)]), shorts = add(legs.filter((l) => l.t.side === 'Short').map((l) => l.v));
    const gross = add([longs, shorts]), netted = add([longs, -shorts]), charge = (v) => this.cents(-0.001 * v) / 100;
    const hit = [['Monthly winners', -fall * core], ...legs.map((l) => [l.t.sym + (l.t.side === 'Long' ? ', long' : ', short, earns'), (l.t.side === 'Long' ? -1 : 1) * fall * l.v]), ['Costs of getting out', charge((1 - fall) * gross)]].map(([word, v]) => [word, this.cents(v) / 100]);
    const jump = legs.filter((l) => l.t.side === 'Short').map((l) => { const at = this.cents(px(l.t.sym) * (1 + fall)) / 100; return { sym: l.t.sym, at, loss: this.net(l.t, at), planned: this.net(l.t, l.t.stop) }; })[0];
    // The big line.
    const back20 = []; for (let d = new Date(2026, 11, 24); back20.length < 20; d.setDate(d.getDate() - 1)) if (d.getDay() % 6 && !(d.getMonth() === 10 && d.getDate() === 26)) back20.unshift(d.getDate() + ' ' + months[d.getMonth()].slice(0, 3));
    if (!this.lines) this.lines = { Today: this.walk(31, [[0, before], [20, before - 9], [36, before + 41]], 0.0009), Month: this.walk(12, [[0, 10596], [9, 10702], [20, before]], 0.004), Year: this.walk(77, [[0, 10000], [8, 10040], [17, 10480], [30, 10015], [41, 10560], [51, before]], 0.007), All: this.walk(41, [[0, 10000], [17, 10320], [30, 10040], [51, 10610]], 0.005) };
    const big = (key) => { const v = [...this.lines[key]]; v[v.length - 1] = key === 'All' ? 10610 : total; return v; };
    const labels = { Today: (i) => { const m = 210 + i * 2; return Math.floor(m / 60) + '.' + String(m % 60).padStart(2, '0') + ' am'; }, Month: (i) => back20[i] || 'Now', Year: (i) => { const d = new Date(2026, 0, 2 + i * 7); return i > 50 ? 'Now' : d.getDate() + ' ' + months[d.getMonth()].slice(0, 3); } };
    const chart = (key, h, extra) => {
      const v = big(key), o = extra ? big(extra) : v, lo = Math.min(...v, ...o), hi = Math.max(...v, ...o), y = (p) => 5 + 88 * (hi - p) / (hi - lo), x = (i, l) => (i * 1000) / (l - 1), i = h ?? v.length - 1;
      const path = (w) => w.map((p, j) => (j ? 'L' : 'M') + x(j, w.length).toFixed(1) + ' ' + y(p).toFixed(2)).join(' ');
      return { line: path(v), area: path(v) + ' L1000 100 L0 100 Z', other: path(o), base: 'M0 ' + y(v[0]) + ' L1000 ' + y(v[0]), left: x(i, v.length) / 10, top: y(v[i]), at: h == null ? 'Now' : labels[key](i), value: usd(v[i], 0), otherValue: usd(o[i], 0), gain: v[i] - v[0], pct: 100 * (v[i] / v[0] - 1), spots: v.map((_, j) => ({ show: set({ h: j }) })) };
    };
    const hero = chart(s.range, s.h), year = chart('Year', s.h, 'All');
    const open = this.open.map((t) => {
      const p = px(t.sym), r = this.net(t, p), at = (q) => 100 * (q - t.stop) / (t.target - t.stop), a = at(t.inn), b = at(p);
      return { ...face(t.sym, t.side), n: t.n, inn: usd(t.inn), now: usd(p), stop: usd(t.stop), target: usd(t.target), result: plus(r), pct: pc(100 * r / (t.inn * t.n)), ink: ink(r), loss: plus(this.net(t, t.stop)), win: plus(this.net(t, t.target)), left: t.left === 1 ? '1 day left' : t.left + ' days left', start: a, here: b, from: Math.min(a, b), span: Math.abs(a - b), m: mini(t.sym, t, ink(r)) };
    });
    const next = this.next.map((t) => {
      const p = px(t.sym), long = t.side === 'Long', worst = long ? t.zone[1] : t.zone[0], away = p > t.zone[1] ? p / t.zone[1] - 1 : p < t.zone[0] ? p / t.zone[0] - 1 : 0;
      return { ...face(t.sym, t.side), n: t.n, zone: num(t.zone[0]) + ' to ' + num(t.zone[1]), first: usd(long ? t.zone[1] : t.zone[0]), now: usd(p), away: away ? num(100 * away, 1) + '% ' + (away > 0 ? 'above' : 'below') + ' the entry zone' : 'In the entry zone now', stop: usd(t.stop), target: usd(t.target), loss: plus(this.net(t, t.stop, worst)), win: plus(this.net(t, t.target, worst)), ...this.judge(t, p, age), short: t.short, ready: !!t.ready, m: mini(t.sym, t, 'var(--ink)') };
    });
    const missed = this.gone.map((t) => { const worst = t.side === 'Long' ? t.zone[1] : t.zone[0], r = t.group === 'skip' ? this.net(t, t.end, worst) : null; return { ...face(t.sym, t.side), r, group: t.group, zone: num(t.zone[0]) + ' to ' + num(t.zone[1]), now: usd(px(t.sym)), say: t.say, then: t.then, would: r == null ? 'No amount' : plus(r), ink: r == null ? 'var(--soft)' : ink(r), word: { nofill: 'Could not be filled', unknown: 'Unknown', capacity: 'No room' }[t.group] || (r < 0 ? 'Loss avoided' : r > 0 ? 'Profit given up' : 'Flat after costs'), m: mini(t.sym, t, 'var(--soft)') }; });
    const skipped = missed.filter((m) => m.r != null), gaveUp = add(skipped.map((m) => Math.max(0, m.r))), spared = add(skipped.map((m) => Math.min(0, m.r)));
    const groups = [['skip', 'You could have bought these'], ['nofill', 'No price in the zone, so no trade'], ['unknown', 'Nobody knows'], ['capacity', 'No room for it']].map(([g, name]) => ({ name, list: missed.filter((m) => m.group === g) }));
    const moves = Object.keys(this.stocks).map((sym) => ({ sym, v: 100 * (px(sym) / this.stocks[sym][1] - 1) })).sort((a, b) => b.v - a.v);
    const move = (m) => ({ ...face(m.sym, 'Long'), pct: pc(m.v), price: usd(px(m.sym)), width: Math.min(100, Math.abs(m.v) * 12) });
    // Ended trades and the calendar.
    const done = this.done.map((t) => { const r = this.net(t, t.out); return { ...face(t.sym, t.side), day: t.day, when: nice(t.day), n: t.n, r, inn: usd(t.inn), out: usd(t.out), end: t.end, result: plus(r), ink: ink(r) }; });
    const sums = (l) => ({ total: plus(add(l.map((t) => t.r))), ink: ink(add(l.map((t) => t.r))), won: l.filter((t) => t.r > 0).length, lost: l.filter((t) => t.r < 0).length, flat: l.filter((t) => t.r === 0).length, best: l.length ? plus(Math.max(...l.map((t) => t.r))) : '', worst: l.length ? plus(Math.min(...l.map((t) => t.r))) : '' });
    const shut = { '11-26': 'Holiday', '12-25': 'Holiday' };
    const tileText = (x) => plus(x, Number.isInteger(x) ? 0 : 2);
    const cell = (day) => {
      const l = done.filter((t) => t.day === day), sum = add(l.map((t) => t.r)), now = day === '12-28', later = day > '12-28', on = s.day === day && l.length > 0, big = Math.abs(sum);
      const look = !l.length ? ['var(--lift)', 'var(--soft)'] : sum === 0 ? ['var(--lift2)', 'var(--ink)'] : sum > 0 ? (big > 40 ? ['#4FDB93', '#0E2419'] : big > 20 ? ['#27734F', '#F6F0F4'] : ['#1E4A37', '#F6F0F4']) : big > 40 ? ['#FF7566', '#34100C'] : big > 25 ? ['#9E3B38', '#F6F0F4'] : ['#5A2A2F', '#F6F0F4'];
      return { d: +day.slice(3), fill: later ? 'transparent' : look[0], ink: look[1], ring: on ? 'var(--ink)' : now ? 'var(--hot)' : 'transparent', money: l.length ? tileText(this.tileAmount(sum)) : now ? 'Open' : shut[day] || '', count: l.length ? (l.length === 1 ? '1 trade' : l.length + ' trades') : '', pick: l.length ? set({ day }) : undefined, off: !l.length, say: nice(day) + (l.length ? ', ' + plus(sum) + ', ' + l.length + ' ended' : ', no ended trades') };
    };
    const grid = []; for (let d = new Date(2026, s.month - 1, 1); d.getMonth() === s.month - 1; d.setDate(d.getDate() + 1)) { if (d.getDay() % 6 === 0) continue; if (!grid.length) for (let i = 1; i < d.getDay(); i++) grid.push({ d: '', fill: 'transparent', ring: 'transparent', off: true, ink: 'var(--soft)', money: '', count: '', say: 'Empty' }); grid.push(cell(String(s.month).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'))); }
    const strip = ['12-15', '12-16', '12-17', '12-18', '12-21', '12-22', '12-23', '12-24', '12-28'].map((day) => { const c = cell(day); return { ...c, name: nice(day), money: c.money || 'None', open: go({ page: 'calendar', month: 12, day: c.off ? s.day : day }) }; });
    // One share.
    const t = this.plan(s.sym), p = px(s.sym), prev = this.stocks[s.sym][1], sh = this.days(s.sym), D = this.days(s.sym).list, bars = D.map((d) => ({ ...d })), last = bars[59]; last.c = p; last.h = Math.max(last.h, p, last.o); last.l = Math.min(last.l, p, last.o);
    let show = s.span === 'Today' ? sh.today.slice(1).map((c, i) => ({ o: sh.today[i], c, h: Math.max(c, sh.today[i]) * 1.0006, l: Math.min(c, sh.today[i]) * 0.9994 })) : s.span === '1 month' ? bars.slice(-21) : bars;
    if (s.span === 'Today') { const e = show[show.length - 1]; e.c = p; e.h = Math.max(e.h, p); e.l = Math.min(e.l, p); }
    const worst = t.zone ? (t.side === 'Long' ? t.zone[1] : t.zone[0]) : t.inn;
    const marks = t.kind === 'none' ? [] : t.kind === 'done' ? [['In', t.inn, 'var(--hot)'], ['Out', t.out, 'var(--ink)']] : [['Target', t.target, UP], [t.zone ? (t.skip || t.kind === 'gone' ? 'Reference' : 'Entry zone') : 'You got in', worst, t.skip || t.kind === 'gone' ? 'var(--soft)' : 'var(--hot)'], ['Stop', t.stop, DOWN]];
    const hi = Math.max(...show.map((d) => d.h), ...marks.map((m) => m[1])), lo = Math.min(...show.map((d) => d.l), ...marks.map((m) => m[1])), Y = (q) => 4 + 92 * (hi - q) / (hi - lo), W = 1000 / show.length;
    const body = (up) => show.map((d, i) => (d.c >= d.o) === up ? 'M' + (i * W + W * 0.18).toFixed(1) + ' ' + Y(Math.max(d.o, d.c)).toFixed(2) + ' h' + (W * 0.64).toFixed(1) + ' v' + Math.max(0.5, Y(Math.min(d.o, d.c)) - Y(Math.max(d.o, d.c))).toFixed(2) + ' h-' + (W * 0.64).toFixed(1) + ' Z' : '').join(' ') || 'M0 0';
    const wick = (up) => show.map((d, i) => (d.c >= d.o) === up ? 'M' + (i * W + W / 2).toFixed(1) + ' ' + Y(d.h).toFixed(2) + ' V' + Y(d.l).toFixed(2) : '').join(' ') || 'M0 0';
    let below = -20; const levels = marks.slice().sort((a, b) => b[1] - a[1]).map(([word, q, color]) => { const top = Y(q), text = Math.max(top, below + 11); below = text; return { word, price: usd(q), color, top, text }; });
    const ci = s.c != null && s.c < show.length ? s.c : show.length - 1, cd = show[ci], move1 = 100 * (p / prev - 1);
    const result = t.kind === 'open' ? this.net(t, p) : t.kind === 'done' ? this.net(t, t.out) : null;
    const mine = done.filter((x) => x.sym === s.sym), told = this.news.filter((n) => n.sym === s.sym);
    const fact = (word, value, color = 'var(--ink)') => ({ word, value, color });
    const stock = { ...face(s.sym, t.side), price: usd(p), move: pc(move1) + ' today', moveInk: ink(shown(move1, 1)), hasPlan: t.kind !== 'none',
      head: { open: 'You\'re in this trade', next: (next.find((x) => x.sym === s.sym) || {}).verdict, gone: 'Not traded', done: 'Trade ended', none: 'No trade planned' }[t.kind],
      number: result != null ? plus(result) : t.zone ? usd(t.zone[0]) + ' to ' + num(t.zone[1]) : 'Watching', numberInk: result != null ? ink(result) : t.kind === 'next' && !t.skip ? 'var(--hot)' : 'var(--soft)', under: { open: 'result right now, after costs', next: t.skip ? 'Reference zone. AEGIS skips this one.' : 'Entry zone. Only to watch, because prices here are simulated.', gone: 'was the zone. It is over.', done: 'result after costs', none: 'AEGIS sees no good entry here.' }[t.kind],
      facts: t.kind === 'none' ? [] : t.kind === 'done' ? [fact('Got in at', usd(t.inn)), fact('Got out at', usd(t.out)), fact('Shares', t.n), fact('Ended', nice(t.day))] : t.kind === 'gone' ? [fact('Stop was', usd(t.stop)), fact('Target was', usd(t.target)), fact('Could it be filled', { skip: 'Yes', nofill: 'No', unknown: 'Unknown', capacity: 'Not beside KAUF' }[t.group]), fact(t.group === 'skip' ? missed.find((m) => m.sym === s.sym).word : 'Amount', missed.find((m) => m.sym === s.sym).would, missed.find((m) => m.sym === s.sym).ink)] : [fact('Stop', usd(t.stop)), fact('Target', usd(t.target)), fact('Planned loss', plus(this.net(t, t.stop, worst)), DOWN), fact('Planned profit', plus(this.net(t, t.target, worst)), UP), fact('Shares', t.n), fact(t.kind === 'open' ? 'Days left' : 'Price now', t.kind === 'open' ? t.left : usd(p))],
      why: t.why || t.say || (t.kind === 'done' ? t.end + '.' : 'It moved too fast, or its chart shows no clear place to get in or out.'), whyHead: { open: 'Why you\'re in it', next: 'Why it\'s here', gone: 'What happened', done: 'How it ended', none: 'Why nothing' }[t.kind], change: t.change || t.then || '', changeHead: t.kind === 'gone' ? 'And after that' : 'What would change it', hasChange: !!(t.change || t.then) };
    const story = this.news.find((n) => n.id === s.story), tell = (n) => ({ ...n, sym: n.sym || 'Whole market', read: go({ page: 'news', story: n.id }) });
    const ideas = next.filter((x) => x.ready), tape = this.news.flatMap((n, i) => [{ isNews: true, head: n.head, read: go({ page: 'news', story: n.id }) }, { isNews: false, ...ideas[i % ideas.length] }]);
    const pill = (on) => (on ? 'var(--ink)' : 'transparent'), word = (on) => (on ? 'var(--bg)' : 'var(--soft)');
    const pick = (list, key, more) => list.map((name) => ({ name, on: s[key] === name, fill: pill(s[key] === name), ink: word(s[key] === name), pick: set({ [key]: name, ...more }) }));
    const ended = sums(done.filter((x) => x.day >= '12-01')), monthTrades = done.filter((x) => +x.day.slice(0, 2) === s.month), dayTrades = done.filter((x) => x.day === s.day);
    return {
      nav: [['home', 'Home'], ['trades', 'Trades'], ['chances', 'Opportunities'], ['calendar', 'Calendar'], ['news', 'News'], ['money', 'Money']].map(([page, name]) => { const on = s.page === page || (s.page === 'stock' && s.back === page); return { name, on: on ? 'page' : undefined, ink: on ? 'var(--ink)' : 'var(--soft)', line: on ? 'var(--hot)' : 'transparent', go: go({ page }) }; }),
      isHome: s.page === 'home', isTrades: s.page === 'trades', isChances: s.page === 'chances', isCalendar: s.page === 'calendar', isNews: s.page === 'news', isMoney: s.page === 'money', isStock: s.page === 'stock',
      tape, tapeState: s.still ? 'paused' : 'running', stillWord: s.still ? 'Play' : 'Pause', flipStill: set({ still: !s.still }), liveInk: old ? 'var(--soft)' : UP, quoteAge: !known ? 'Price age unknown' : 'Prices ' + (seconds < 2 ? 'just now' : seconds < 120 ? seconds + ' seconds old' : Math.floor(age / 60) + ' minutes old') + (old ? ', delayed' : ''),
      hero, heroGain: plus(hero.gain), heroInk: ink(hero.gain), heroPct: pc(hero.pct, 2), heroWord: { Today: 'today', Month: 'this month', Year: 'this year' }[s.range], total: usd(total, 0), clear: set({ h: null, c: null }), ranges: pick(['Today', 'Month', 'Year'], 'range', { h: null }),
      open, openTotal: plus(openNow), openInk: ink(openNow), next, lead: next[0], others: next.slice(1), missed, groups, skips: { gaveUp: usd(gaveUp), spared: usd(-spared), net: usd(add([gaveUp, spared])), word: add([gaveUp, spared]) > 0 ? 'given up' : 'saved' },
      ups: moves.slice(0, 4).map(move), downs: moves.slice(-4).reverse().map(move), strip,
      top: tell(this.news[0]), more: this.news.slice(1, 4).map(tell), rest: this.news.filter((n) => n.id !== s.story).map(tell), story: { ...story, first: story.body[0], second: story.body[1] || '', topic: story.sym ? this.stocks[story.sym][0] : 'Whole market', hasStock: !!story.sym, see: story.sym ? see(story.sym) : undefined, isShip: story.id === 'kauf' },
      goTrades: go({ page: 'trades', trades: 'open' }), goChances: go({ page: 'chances' }), goNews: go({ page: 'news' }), goCalendar: go({ page: 'calendar' }), goBack: go({ page: s.back }), backWord: { home: 'Home', trades: 'Trades', chances: 'Opportunities', calendar: 'Calendar', news: 'News', money: 'Money' }[s.back],
      tradeTabs: [['open', 'Open now'], ['ended', 'Ended']].map(([k, name]) => ({ name, on: s.trades === k, fill: pill(s.trades === k), ink: word(s.trades === k), pick: set({ trades: k }) })), showOpen: s.trades === 'open', showEnded: s.trades === 'ended', done: done.filter((x) => x.day >= '12-01'), ended,
      ledger: [...lines.map(([word, v], i) => ({ word, value: i ? plus(v) : usd(v) })), { word: 'Your account now', value: usd(add(lines.map((l) => l[1]))) }], stress: { rows: hit.map(([word, v]) => ({ word, value: plus(v), ink: ink(v) })), total: plus(add(hit.map((h) => h[1]))), part: num(100 * -add(hit.map((h) => h[1])) / total, 1) + '%', gross: usd(gross, 0) + ', ' + num(100 * gross / total, 0) + '%', net: usd(netted, 0) + ', ' + num(100 * netted / total, 0) + '%', sym: jump.sym, at: usd(jump.at), jump: plus(jump.loss), planned: plus(jump.planned) },
      risk: { lost: plus(ifStopped), part: Math.min(100, 100 * -ifStopped / limit), limit: usd(limit, 0) },
      grid, monthName: months[s.month - 1] + ' 2026', monthSum: sums(monthTrades), rounded: tileText(add([...new Set(monthTrades.map((x) => x.day))].map((day) => this.tileAmount(add(monthTrades.filter((x) => x.day === day).map((x) => x.r)))))), prevMonth: set({ month: 11, day: '11-30' }), nextMonth: set({ month: 12, day: '12-23' }), noPrev: s.month === 11, noNext: s.month === 12, dayName: +s.day.slice(3) + ' ' + months[+s.day.slice(0, 2) - 1], dayTrades, daySum: sums(dayTrades),
      year, yearGain: tileText(this.tileAmount(add([total, -10000]))), money: { core: usd(core, 0), corePart: 100 * core / total, swing: usd(swing, 0), swingPart: 100 * swing / total, cash: usd(cash, 0) },
      stock, spans: pick(['Today', '1 month', '3 months'], 'span', { c: null }), k: { up: body(true), down: body(false), upWick: wick(true), downWick: wick(false), levels, hasBand: !!t.zone, bandTop: t.zone ? Y(t.zone[1]) : 0, bandH: t.zone ? Y(t.zone[0]) - Y(t.zone[1]) : 0, spots: show.map((_, i) => ({ show: set({ c: i }), fill: i === s.c ? 'rgba(246,240,244,0.08)' : 'transparent' })), read: { o: usd(cd.o), h: usd(cd.h), l: usd(cd.l), c: usd(cd.c), when: ci === show.length - 1 ? 'Latest' : s.span === 'Today' ? labels.Today(ci) : (show.length - 1 - ci) + ' trading days ago' } },
      hasPast: mine.length > 0, mine, hasTold: told.length > 0, told: told.map(tell)
    };
  }
}
