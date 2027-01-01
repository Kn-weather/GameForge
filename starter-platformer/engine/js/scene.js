/* GameForge engine - the scene core (RE1, plan v4: the engine v2 world
   layer). Scene owns the entities: update runs in insertion order, draw
   in z order (stable - insertion breaks ties), and dead entities are
   swept after update. Ent is the base body: a rectangle in the world
   plus update/draw hooks. No canvas here - drawing is render.js, and
   an Ent's draw hook receives the Render helper when Scene.draw runs.

   The world layer is opt-in: a project declares `format: 2` in
   project.yaml and the builder includes this module and render.js. A
   v1 game never loads either and builds byte-identical.

       const k = new Ent(x, y, 32, 32);     // x y w h vx vy z face - plain fields
       k.draw = r => r.drawSprite('knight', k.x, k.y, { w: k.w, h: k.h });
       Scene.add(k);
       Loop.start(dt => { Scene.update(dt); Render.cls(); Scene.draw(); }); */

class Ent {
  constructor(x = 0, y = 0, w = 0, h = 0) {
    this.x = x; this.y = y; this.w = w; this.h = h;
    this.vx = 0; this.vy = 0;
    this.z = 0;            // draw order: lower z draws first (behind)
    this.dead = false;     // Scene.remove() sets this; update sweeps it
  }
  update(dt) {}            // the body's per-frame behavior (override)
  draw(r) {}               // the body's look (override; r is Render)
}

const Scene = {
  _ents: [],

  add(ent) {
    if (ent && !this._ents.includes(ent)) this._ents.push(ent);
    return ent;
  },
  remove(ent) {                       // deferred: the sweep happens on update
    if (ent) ent.dead = true;
    return ent;
  },
  get ents() { return this._ents.slice(); },   // a snapshot (saving, debug)
  clear() { this._ents = []; },

  update(dt) {
    for (const e of this._ents) {
      if (e.dead) continue;
      e.update(dt);                   // a throwing update is logged by Loop, never fatal
    }
    this._ents = this._ents.filter(e => !e.dead);
  },

  draw() {
    const order = this._ents.slice().sort((a, b) => a.z - b.z);   // stable sort
    for (const e of order) e.draw(Render);
  },
};
