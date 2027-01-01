/* The starter platformer - the working game a platformer project begins
   from (RE1: walk + draw; jump, tiles, camera and animation arrive with
   the engine's later world modules). The systems to keep are at the
   bottom: read DATA, save via Save.init, run on Loop - plus the world
   layer's trio: Render.init, Ent/Scene, draw inside Loop. Everything
   above them is this starter's own gameplay. */

/* state + the save system (the key is permanent - a save-key, like an ID).
   window.STARTER exposes the state so the suite (and the owner's debug)
   can observe the walk and the save round-trip. */
const S = { face: 1 };
window.STARTER = S;

Save.init({
  key: 'gameforge_starter_platformer_v1',
  autosave: DATA.balance.autosave.seconds,
  defaults: () => ({ x: DATA.entities.knight.x, face: 1 }),
  collect: () => ({ x: Math.round(knight.x), face: S.face }),
  apply(obj) {
    const spawn = DATA.entities.knight.x;
    const x = Number(obj.x);
    S.x = isFinite(x) ? clamp(x, 0, Render.VW - DATA.balance.knight.size) : spawn;
    S.face = Number(obj.face) === -1 ? -1 : 1;
  },
});

/* the knight: an Ent placed from entities.yaml (the build validated its
   sprite), drawn from the graphics manifest through drawSprite - every
   tunable number lives in the settings files */
const K = DATA.entities.knight, B = DATA.balance.knight;
const knight = new Ent(K.x, K.y, B.size, B.size);
knight.draw = r => r.drawSprite(K.sprite, knight.x, knight.y,
                                { w: knight.w, h: knight.h, flip: S.face < 0 });
Scene.add(knight);
if (S.x !== undefined) knight.x = S.x;          // the saved position, when present

/* raw keydown (RE1 - the polled input module arrives with RE2): the
   arrow keys and A/D set the walk direction; nothing else is read */
const keys = {};
addEventListener('keydown', e => { keys[e.key] = true; });
addEventListener('keyup',   e => { keys[e.key] = false; });

/* the floor, from balance - the virtual stage is 1280x720 (Render.VW/H) */
const FLOOR_Y = DATA.balance.floor.y;

function walk(dt) {
  let dir = 0;
  if (keys['ArrowLeft'] || keys['a'] || keys['A']) dir -= 1;
  if (keys['ArrowRight'] || keys['d'] || keys['D']) dir += 1;
  if (dir) S.face = dir;
  knight.x = clamp(knight.x + dir * B.speed * dt, 0, Render.VW - knight.w);
  S.x = knight.x;
}

/* the loop: update the world, then draw it - the pattern every
   world-layer game keeps (Scene.draw draws Scene's ents in z order) */
Render.init(document.getElementById('world'));
Loop.start(dt => {
  walk(dt);
  Scene.update(dt);
  Render.cls(DATA.theme.colors.sky);
  Render.rect(0, FLOOR_Y, Render.VW, Render.VH - FLOOR_Y, DATA.theme.colors.floor);
  Scene.draw();
});
Loop.start(Save.tick.bind(Save));
