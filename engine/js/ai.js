/* GameForge engine - the AI pack runtime (AP1, plan v4: the world layer).
   A creature's brain is DATA, never code - the Kenshi FCS idea: make a
   new animal, give it the *follow player* pack, and it is a pet. The
   engine implements a CLOSED vocabulary; the game configures brains in
   settings/ai_packs.yaml (+ teams.yaml), and the BUILD has already
   validated every phrase, team and reference - a surprise here throws,
   once, at drive time (fail-loudly, the engine's rule).

   The pack format (the strict dialect - behaviors are PHRASES, lists of
   single-quoted strings; the plan's 'conditions are phrases' made
   literal):

       # settings/ai_packs.yaml
       pet_follow:
         name: 'Loyal Pet'
         behaviors: ['flee enemies when health_below 30',
                      'follow players distance 2']     # list order IS priority
         events:
           on_death: ['drop gold 15']

   Behaviors (the closed set):  move_toward <team> [when <cond>]
     follow <team> [distance N] [when <cond>]           flee <team> [when <cond>]
     attack <team> [<team>...] [when <cond>]            wander [radius N] [pause S]
     guard                                               eat <team> [when <cond>]
     heal <team> [amount N] [when <cond>]
   Conditions: health_below N · health_above N · hunger_above N ·
     target_within N · every Ns · (absent = always)
   Events: on_death / on_touch / on_spawn -> effects:
     drop gold N · play_cue <cue> · spawn <entity_id>

   The runtime API (format: 2 games):

       AI.init();                                  // once: the 8 Hz think tick
       for (const id of Object.keys(DATA.entities)) {
         const d = DATA.entities[id];
         if (!d.ai) continue;                      // driven creatures come from
         const e = new Ent(d.x, d.y, d.size, d.size);   // the SHEET - a new row
         AI.drive(e, level, d);                    // appears and thinks, zero
         Scene.add(e);                             // game-code change
       }
       AI.onDrop = g => addGold(g);                // the game presents drops
                                                     // (currency is a game
                                                     // concern, not a brain one)

   AI.drive wires the body: stats from the sheet (health, damage, speed,
   hunger), the team, gravity + moveAndCollide against the level, the
   derived family's clips (walk while moving, idle at rest), and the
   brain. Thinks happen on a slow tick (~8 Hz, never per frame): walk
   the list, and the first behavior whose condition passes steers the
   entity until it finishes or a higher-priority condition starts
   passing - an interrupt (flee at low health) is just a row above. */
const AI = {
  THINK_HZ: 8,
  drops: { gold: 0 },          // what the brains dropped (the game reads/presents)
  onDrop: null,                // the game's presentation hook: onDrop(gold, ent)
  _acc: 0,

  init() {
    Loop.start(dt => {
      this._acc += dt;
      const step = 1 / this.THINK_HZ;
      while (this._acc >= step) { this._acc -= step; this._think(); }
    });
    return this;
  },

  /* teams (settings/teams.yaml): a team declares its allies and enemies */
  isEnemy(a, b) {
    const ta = DATA.teams && DATA.teams[a.team], tb = DATA.teams && DATA.teams[b.team];
    if (!ta || !tb) return false;
    const list = t => Array.isArray(t) ? t : [];
    return list(ta.enemies).includes(b.team) || list(tb.enemies).includes(a.team);
  },

  nearest(from, team) {
    let best = null, bd = Infinity;
    for (const e of Scene.ents) {
      if (e === from || e.team !== team || e.dead) continue;
      const d = Math.abs(e.x - from.x) + Math.abs(e.y - from.y);
      if (d < bd) { bd = d; best = e; }
    }
    return best;
  },

  /* wire a body from the entity sheet: stats, team, physics, clips, brain */
  drive(ent, level, def) {
    const ts = level ? level.ts : 32;
    ent.def = def;
    ent.team = def.team || 'neutral';
    ent.health = ent.max = Number(def.health) || 30;
    ent.damage = Number(def.damage) || 0;
    ent.speed = Number(def.speed) || 100;
    ent.hunger = Number(def.hunger) || 0;
    ent.hitCd = 0;                     // (never undefined: Math.max(0, NaN) stays NaN)
    ent.pack = def.ai;
    ent.home = { x: ent.x, y: ent.y };
    ent._level = level;                                     // spawns drive against it too
    ent._brain = { pack: this._parsePack(def.ai), current: null, timers: {},
                   wander: null, pause: 0, hitCd: 0 };
    if (!ent._brain.pack)
      throw new Error('[AI] no pack \'' + def.ai + '\' - settings/ai_packs.yaml ' +
                      'must declare it (the build validates this; was DATA hand-built?)');

    /* the derived family's clips (sprite 'slime_idle_1' -> family 'slime'),
       when the catalog declares one - walk while moving, idle at rest */
    const fam = String(def.sprite || '').replace(/_(?:idle|walk|attack)_\d+$/, '');
    const famBlock = DATA.sprites && DATA.sprites.families && DATA.sprites.families[fam];
    if (famBlock) {
      ent.anim = Anim(fam, famBlock);
      ent.play('idle');
    }
    const spr = def.sprite;
    ent.draw = r => r.drawSprite(ent.anim ? ent.anim.key : spr, ent.x, ent.y,
                                 { w: ent.w, h: ent.h, flip: ent.face < 0 });
    ent.face = 1;

    /* the body's frame: gravity, the brain's steering, tile physics */
    ent.update = dt => {
      ent.hitCd = Math.max(0, ent.hitCd - dt);
      ent.vy += 1500 * dt;                                   // the platformer gravity
      if (level) Collide.moveAndCollide(ent, level, dt);
      else { ent.x += ent.vx * dt; ent.y += ent.vy * dt; }
      this._steer(ent, dt, ts);
      if (level && ent.y > level.h + 128) {                  // fell off the world:
        ent.x = ent.home.x; ent.y = ent.home.y;              // back to the sheet spawn
        ent.vx = ent.vy = 0;
      }
      if (ent.health <= 0) this.kill(ent);
      if (ent.anim) {
        ent.play(Math.abs(ent.vx) > 1 ? 'walk' : 'idle');
        ent.anim.frame(dt);
      }
    };
    this._run(ent, 'on_spawn', ent);
    return ent;
  },

  hurt(ent, dmg) {
    ent.health -= dmg;
    if (ent._brain && ent.health <= 0 && !ent.dead) this.kill(ent);
    /* a brainless body (the player) is the game's business: the game
       reads health and decides - a creature dies by brain rules */
  },

  kill(ent) {
    this._run(ent, 'on_death', ent);
    Scene.remove(ent);
  },

  /* ═════════════════ the phrase grammar (mirrors the build's) ══════════ */

  BEHAVIORS: ['move_toward', 'follow', 'flee', 'attack', 'wander', 'guard', 'eat', 'heal'],
  CONDITIONS: ['health_below', 'health_above', 'hunger_above', 'target_within', 'every'],

  _parsePack(packId) {
    const packs = DATA.ai_packs;
    const raw = packs && packs[packId];
    if (!raw) return null;
    const behaviors = (raw.behaviors || []).map(ph => this._parsePhrase(ph, packId));
    const events = {};
    for (const k of ('on_death on_touch on_spawn').split(' '))
      events[k] = ((raw.events && raw.events[k]) || []).map(ph => this._parseEffect(ph, packId, k));
    return { id: packId, behaviors, events };
  },

  _parsePhrase(phrase, packId) {
    const t = String(phrase).trim().split(/\s+/);
    const id = t[0];
    if (!this.BEHAVIORS.includes(id))
      throw new Error('[AI] ' + packId + ': \'' + phrase + '\' - \'' + id +
                      '\' is not a behavior (' + this.BEHAVIORS.join(', ') + ')');
    const b = { id, phrase, teams: [], when: null };
    for (let i = 1; i < t.length; i++) {
      const w = t[i];
      if (w === 'when') { b.when = this._parseCond(t.slice(i + 1).join(' '), packId, phrase); break; }
      if (w === 'distance' || w === 'radius' || w === 'pause' || w === 'amount') {
        b[w] = this._num(t[++i], packId, phrase, w); continue;
      }
      b.teams.push(w);
    }
    if (['move_toward', 'follow', 'flee', 'eat', 'heal'].includes(id) && !b.teams.length)
      throw new Error('[AI] ' + packId + ': \'' + phrase + '\' needs a team (' + id + ' <team>)');
    return b;
  },

  _parseCond(cond, packId, phrase) {
    const t = String(cond).trim().split(/\s+/);
    const id = t[0];
    if (!this.CONDITIONS.includes(id))
      throw new Error('[AI] ' + packId + ': \'' + phrase + '\' - condition \'' + id +
                      '\' is not one (' + this.CONDITIONS.join(', ') + ')');
    const arg = t[1] || '';
    if (id === 'every') {
      if (!/^\d+s$/.test(arg))
        throw new Error('[AI] ' + packId + ': every needs seconds (every 5s)');
      return { id, s: parseInt(arg) };
    }
    return { id, n: this._num(arg, packId, phrase, id) };
  },

  _parseEffect(phrase, packId, ev) {
    const t = String(phrase).trim().split(/\s+/);
    if (t[0] === 'drop' && t[1] === 'gold')
      return { id: 'drop', gold: this._num(t[2], packId, phrase, 'gold') };
    if (t[0] === 'play_cue')
      return { id: 'play_cue', cue: t[1] };
    if (t[0] === 'spawn')
      return { id: 'spawn', ent: t[1] };
    throw new Error('[AI] ' + packId + '.' + ev + ': \'' + phrase +
                    '\' - effects are drop gold N / play_cue <cue> / spawn <id>');
  },

  _num(v, packId, phrase, what) {
    const n = Number(v);
    if (!isFinite(n) || n < 0)
      throw new Error('[AI] ' + packId + ': \'' + phrase + '\' - ' + what + ' needs a bare number');
    return n;
  },

  /* ═════════════════ think (8 Hz) + steer (per frame) ═════════════════ */

  _think() {
    for (const ent of Scene.ents) {
      if (!ent._brain || ent.dead) continue;
      const brain = ent._brain;
      brain.current = null;
      for (const b of brain.pack.behaviors) {          // priority: first match wins
        if (this._cond(ent, b, brain)) { brain.current = b; break; }
      }
      /* on_touch: overlapping driven bodies run their touch effects */
      for (const o of Scene.ents) {
        if (o === ent || !o._brain || o.dead || ent.dead) continue;
        if (Collide.aabb(ent, o)) this._run(ent, 'on_touch', o);
      }
    }
  },

  _cond(ent, b, brain) {
    const c = b.when;
    if (!c) return true;
    switch (c.id) {
      case 'health_below':  return ent.health < c.n;
      case 'health_above':  return ent.health > c.n;
      case 'hunger_above':  return ent.hunger > c.n;
      case 'target_within': {
        const t = b.teams.length ? this.nearest(ent, b.teams[0]) : null;
        return t && Math.abs(t.x - ent.x) <= c.n * (ent._ts || 32);
      }
      case 'every': {
        brain.timers[b.phrase] = (brain.timers[b.phrase] || 0) + 1 / this.THINK_HZ;
        if (brain.timers[b.phrase] >= c.s) { brain.timers[b.phrase] = 0; return true; }
        return false;
      }
    }
    return false;
  },

  _steer(ent, dt, ts) {
    ent._ts = ts;
    const b = ent._brain.current;
    if (!b) { ent.vx = 0; return; }
    const toward = (target, holdTiles) => {
      if (!target) { ent.vx = 0; return; }
      const dx = target.x - ent.x;
      if (Math.abs(dx) > holdTiles * ts) ent.vx = Math.sign(dx) * ent.speed;
      else ent.vx = 0;
    };
    switch (b.id) {
      case 'move_toward': toward(this.nearest(ent, b.teams[0]), 0.4); break;
      case 'follow':      toward(this.nearest(ent, b.teams[0]), b.distance || 2); break;
      case 'flee': {
        const threat = this.nearest(ent, b.teams[0]);
        if (threat) ent.vx = -Math.sign(threat.x - ent.x) * ent.speed;
        else ent.vx = 0;
        break;
      }
      case 'attack': {
        let target = null, bd = Infinity;
        for (const team of b.teams) {
          const t = this.nearest(ent, team);
          if (t) { const d = Math.abs(t.x - ent.x); if (d < bd) { bd = d; target = t; } }
        }
        toward(target, 0.8);
        if (target && Collide.aabb(ent, target) && ent.hitCd <= 0) {
          ent.hitCd = 0.75;
          this.hurt(target, ent.damage);
        }
        break;
      }
      case 'wander': {
        const brain = ent._brain, r = (b.radius || 5) * ts;
        if (!brain.wander || Math.abs(ent.x - brain.wander) < 0.5 * ts) {
          if (brain.pause > 0) { brain.pause -= dt; ent.vx = 0; break; }
          brain.pause = b.pause || 0;
          brain.wander = ent.home.x + (rnd() * 2 - 1) * r;
        }
        ent.vx = Math.sign(brain.wander - ent.x) * ent.speed * 0.6;
        break;
      }
      case 'guard': {
        const dx = ent.home.x - ent.x;
        ent.vx = Math.abs(dx) > ts ? Math.sign(dx) * ent.speed * 0.6 : 0;
        break;
      }
      case 'eat': {
        const food = this.nearest(ent, b.teams[0]);
        toward(food, 0.4);
        if (food && Collide.aabb(ent, food)) ent.hunger = 0;
        break;
      }
      case 'heal': {
        let target = null;
        for (const e of Scene.ents)
          if (e !== ent && e.team === b.teams[0] && !e.dead && e.health < e.max)
            target = target || e;
        toward(target, 0.4);
        if (target && Collide.aabb(ent, target) && ent.hitCd <= 0) {
          ent.hitCd = 0.75;
          target.health = Math.min(target.max, target.health + (b.amount || 5));
        }
        break;
      }
    }
    if (ent.vx) ent.face = Math.sign(ent.vx);
  },

  /* the effects: drop (recorded + the game's hook), play_cue, spawn */
  _run(ent, ev, other) {
    const brain = ent._brain;
    if (!brain || !brain.pack.events[ev]) return;
    for (const fx of brain.pack.events[ev]) {
      if (fx.id === 'drop') {
        this.drops.gold += fx.gold;
        if (typeof this.onDrop === 'function') this.onDrop(fx.gold, ent);
      } else if (fx.id === 'play_cue') {
        AudioSys.play(fx.cue);
      } else if (fx.id === 'spawn') {
        const def = DATA.entities[fx.ent];
        if (!def) throw new Error('[AI] spawn \'' + fx.ent +
                                  '\' - no such entity in entities.yaml');
        const size = Number(def.size) || 32;
        const e = new Ent(ent.x, ent.y - size, size, size);
        if (def.ai) { Scene.add(e); this.drive(e, ent._level || null, def); }
        else Scene.add(e);
      }
    }
  },
};
