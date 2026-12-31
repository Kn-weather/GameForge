/* The starter clicker - the working game a New Game project begins from.
   The AI (or the owner) turns this into the designed game; the systems to
   keep are the three at the bottom: read DATA, save via Save.init, and
   run on Loop. Everything above them is this starter's own gameplay. */

/* state + the save system (the key is permanent - a save-key, like an ID) */
const S = { gold: 0, levels: {} };

Save.init({
  key: 'gameforge_starter_clicker_v1',
  autosave: DATA.balance.autosave.seconds,
  defaults: () => ({ gold: DATA.balance.economy.start_gold, levels: {} }),
  collect: () => ({ gold: Math.floor(S.gold), levels: Object.assign({}, S.levels) }),
  apply(obj) {
    S.gold = Number(obj.gold) || 0;
    S.levels = {};
    for (const id of Object.keys(DATA.upgrades))        // only real ids survive
      S.levels[id] = clamp(Math.floor(Number(obj.levels && obj.levels[id]) || 0), 0, 1e9);
  },
});

/* derived numbers, all from DATA (the settings files, refs resolved) */
const UPGRADES = Object.keys(DATA.upgrades);
const cost = id => {
  const u = DATA.upgrades[id];
  return Math.round(u.base_cost * Math.pow(u.growth, S.levels[id] || 0));
};
const clickValue = () => {
  let v = DATA.balance.click.base;
  for (const id of UPGRADES)
    if (DATA.upgrades[id].kind === 'click') v += (S.levels[id] || 0) * DATA.upgrades[id].value;
  return v;
};
const gps = () => {
  let v = 0;
  for (const id of UPGRADES)
    if (DATA.upgrades[id].kind === 'auto') v += (S.levels[id] || 0) * DATA.upgrades[id].value;
  return v;
};

/* the DOM */
const el = id => document.getElementById(id);
const rockEl = el('rock'), hitEl = el('hit'), goldEl = el('gold'),
      gpsEl = el('gps'), upsEl = el('upgrades');

function renderGold() {
  goldEl.textContent = fmt(S.gold);
  const g = gps();
  gpsEl.textContent = g > 0 ? `+${fmt(g)}/s` : '';
}

function renderShop() {
  if (!upsEl.childNodes.length) {          // build once; only buttons refresh
    for (const id of UPGRADES) {
      const u = DATA.upgrades[id];
      const row = document.createElement('div');
      row.className = 'up';
      row.innerHTML = `${gi(u.icon)}<div class="body">
          <div class="nm">${u.name}<span class="lv" data-lv></span></div>
          <div class="ds">${u.desc}</div></div>
        <button data-buy="${id}"></button>`;
      upsEl.appendChild(row);
    }
    upsEl.addEventListener('click', e => {
      const b = e.target.closest('[data-buy]');
      if (!b) return;
      buy(b.dataset.buy);
    });
  }
  for (const id of UPGRADES) {
    const row = upsEl.querySelector(`[data-buy="${id}"]`).closest('.up');
    row.querySelector('[data-lv]').textContent = S.levels[id] ? ` lv ${S.levels[id]}` : '';
    const b = row.querySelector('[data-buy]');
    b.textContent = fmt(cost(id));
    b.disabled = S.gold < cost(id);
  }
}

function buy(id) {
  const c = cost(id);
  if (S.gold < c) return;
  S.gold -= c;
  S.levels[id] = (S.levels[id] || 0) + 1;
  renderGold(); renderShop(); saveSoon();
}

/* a click: pay the value, roll the crit (the starter's one bit of juice) */
rockEl.addEventListener('click', () => {
  const crit = rnd() < DATA.balance.click.crit_chance;
  const v = clickValue() * (crit ? DATA.balance.click.crit_mult : 1);
  S.gold += v;
  hitEl.textContent = (crit ? 'CRIT +' : '+') + fmt(v);
  hitEl.classList.remove('pop'); void hitEl.offsetWidth; hitEl.classList.add('pop');
  rockEl.classList.toggle('crit', crit);
  renderGold(); renderShop();
});
let _saveT = null;
function saveSoon() {                        // burst-safe: save 400 ms after
  clearTimeout(_saveT);                      // the last edit, plus autosave
  _saveT = setTimeout(() => Save.save(), 400);
}

/* the loop: auto income, autosave - the pattern every game keeps */
Loop.start(dt => {
  const g = gps();
  if (g > 0) { S.gold += g * dt; renderGold(); }
});
Loop.start(Save.tick.bind(Save));

/* boot */
renderGold(); renderShop();
