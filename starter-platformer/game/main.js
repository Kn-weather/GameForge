/* The starter platformer - the working game a platformer project begins
   from (RE2: run, jump, land on tiles, hit a wall, fall into a pit and
   respawn, reach the flag). Jump feel, tile art, the level and every
   number live in the settings files. The systems to keep are at the
   bottom: read DATA, save via Save.init, run on Loop - plus the world
   layer's shape: Input.init, Tiles.load, Ent/Scene, Camera,
   Collide.moveAndCollide, and draw inside Loop. Everything above them
   is this starter's own gameplay. */

/* state + the save system (the key is permanent - a save-key, like an ID).
   window.STARTER exposes the live game for the suite (and the owner's
   debug): the state, the knight ent and the level object. */
const S = { face: 1, wins: 0 };
window.STARTER = S;

Save.init({
  key: 'gameforge_starter_platformer_v1',
  autosave: DATA.balance.autosave.seconds,
  defaults: () => ({ x: null, y: null, face: 1, wins: 0 }),
  collect: () => ({ x: Math.round(S.knight.x), y: Math.round(S.knight.y),
                    face: S.face, wins: S.wins }),
  apply(obj) {
    const num = v => (v == null || !isFinite(Number(v))) ? null : Number(v);
    S.saveX = num(obj.x);
    S.saveY = num(obj.y);
    S.face = Number(obj.face) === -1 ? -1 : 1;
    S.wins = Math.max(0, Math.floor(Number(obj.wins) || 0));
  },
});

/* the world: the level from levels.yaml (tiles.yaml is its vocabulary),
   the knight and the flag from entities.yaml - the build validated every
   sprite reference before this ran */
const K = DATA.entities.knight, F = DATA.entities.flag, B = DATA.balance.knight;
/* the start level: the file's FIRST entry — 'which level plays' is the
   game's pick, made data-addressable: the Level tab's Make start level
   writes that order, so a level built in GameForge plays the moment it
   is first. */
const level = Tiles.load(DATA.levels[Object.keys(DATA.levels)[0]]);
const knight = new Ent(K.x, K.y, B.size, B.size);
const flag = new Ent(F.x, F.y, DATA.balance.flag.size, DATA.balance.flag.size);

/* input: named actions (keys here; the touch buttons below call
   Input.set) - init BEFORE the Loop update so press edges are fresh */
Input.init({
  left:  ['arrowleft', 'a'],
  right: ['arrowright', 'd'],
  jump:  ['arrowup', 'w', ' '],
});

/* the spawn: a level's P letter wins; the entity sheet's x/y is the
   fallback. A saved position (mid-run) restores in place of both. */
function spawnPoint() {
  if (S.saveX !== null && S.saveX !== undefined) return { x: S.saveX, y: S.saveY };
  return level.spawn || { x: K.x, y: K.y };
}
function respawn() {
  const p = spawnPoint();
  knight.x = p.x; knight.y = p.y;
  knight.vx = 0; knight.vy = 0;
}

/* animation: the knight's clips (sprites.yaml - the same family/clip
   shape the Assets page manages; the build validated every frame key).
   Ent.play switches clips; anim.frame advances at the clip's fps. */
knight.anim = Anim('knight', DATA.sprites.families.knight);
knight.play('idle');
S.animFrame = knight.anim.key || K.sprite;      // the debug/test surface

knight.draw = r => r.drawSprite(knight.anim.key || K.sprite, knight.x, knight.y,
                                { w: knight.w, h: knight.h, flip: S.face < 0 });
flag.draw = r => r.drawSprite(F.sprite, flag.x, flag.y, { w: flag.w, h: flag.h });
Scene.add(flag);
Scene.add(knight);
S.knight = knight; S.level = level; S.flag = flag;   // the debug/test surface

/* the player is a body the game drives: team + health from the sheet
   (the wolf_hunter pack hunts 'players'; the game owns player death) */
knight.team = K.team || 'players';
knight.health = knight.max = K.health || 100;

/* the creatures: every entities.yaml row with an ai: field. This loop
   is the whole creature system - a NEW row (made in GameForge's editor:
   entity + pack + team + sprite) appears and thinks, zero code. */
AI.init();
for (const id of Object.keys(DATA.entities)) {
  const d = DATA.entities[id];
  if (!d.ai) continue;
  const size = d.size || 32;
  const e = new Ent(d.x, d.y, size, size);
  AI.drive(e, level, d);
  Scene.add(e);
  S[id] = e;                                         // the debug/test surface
}

/* the brains' drops become the game's gold (presentation is a game
   concern - the brain only declares the drop) */
AI.onDrop = g => { S.gold = (S.gold || 0) + g; showGold(); };
function showGold() {
  const el = document.getElementById('gold');
  el.hidden = false;
  document.getElementById('gold-n').textContent = S.gold || 0;
}

/* the camera follows the knight, clamped to the level - every world
   draw offsets by it; the DOM HUD stays put */
Camera.follow(knight, { bounds: level });
Render.setCamera(Camera);

/* the touch buttons hold the same actions the keys do */
function hold(id, action) {
  const b = document.getElementById(id);
  b.addEventListener('pointerdown', e => { e.preventDefault(); Input.set(action, true); });
  for (const ev of ('pointerup pointercancel pointerleave').split(' '))
    b.addEventListener(ev, () => Input.set(action, false));
}
hold('t-left', 'left'); hold('t-right', 'right'); hold('t-jump', 'jump');

/* the win: touch the flag */
const banner = document.getElementById('banner');
document.getElementById('again').addEventListener('click', () => {
  banner.hidden = true;
  S.won = false;
  S.saveX = null; S.saveY = null;          // the next run starts from the P spawn
  respawn();
});
function win() {
  if (S.won) return;                       // once per arrival - the overlap lasts many frames
  S.won = true;
  S.wins++;
  banner.hidden = false;
  S.saveX = null; S.saveY = null;
  Save.save();
}

/* the loop: input -> physics -> camera -> draw (the pattern every
   world-layer game keeps) */
const PIT_MARGIN = 128;                     // below the level + this = fell off
respawn();
Render.init(document.getElementById('world'));
Loop.start(dt => {
  const dir = (Input.right ? 1 : 0) - (Input.left ? 1 : 0);
  if (dir) S.face = dir;
  knight.vx = dir * B.speed;
  if (Input.pressed('jump') && knight.onGround) knight.vy = -B.jump;
  knight.vy += B.gravity * dt;
  Collide.moveAndCollide(knight, level, dt);

  if (knight.y > level.h + PIT_MARGIN) respawn();      // fell off the world
  if (knight.health <= 0) { knight.health = knight.max; respawn(); }   // slain
  if (Collide.aabb(knight, flag)) win();               // reached the flag

  knight.play(dir ? 'walk' : 'idle');
  knight.anim.frame(dt);
  S.x = knight.x; S.y = knight.y;                   // the live debug/test surface
  S.animFrame = knight.anim.key;
  Camera.update(dt);
  Scene.update(dt);
  Render.cls(DATA.theme.colors.sky);
  level.draw();
  Scene.draw();
});
Loop.start(Save.tick.bind(Save));
