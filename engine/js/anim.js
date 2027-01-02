/* GameForge engine - sprite animation playback (RE3, plan v4: the world
   layer). Clips live in settings/sprites.yaml in EXACTLY the shape the
   GameForge Assets page manages - one format, three consumers: the
   Assets page previews a clip, the editor authors it, this module plays
   it. A family block's sub-maps are its clips (scalars like name are
   not clips - the editor's own rule); each clip declares first (the
   starting frame number, default 1), frames (the count) and fps
   (default 4); the frame KEYS are computed the editor's way -
   family_clip_N (the one exception: a clip named 'flick' numbers bare,
   family_N). The BUILD has already validated that every computed key
   exists in the graphics manifest; a surprise here throws - once, at
   construction (fail-loudly, the engine's rule).

       knight.anim = Anim('knight', DATA.sprites.knight);
       knight.anim.play('walk');          // or the Ent-level hook:
       knight.play('walk');               // (forwards to knight.anim)
       // each frame, advance and draw:
       knight.anim.frame(dt);             // -> the current frame KEY
       knight.draw = r => r.drawSprite(knight.anim.key, x, y, {...});

   Semantics (the Assets previewer's, made precise): frame() advances
   at the clip's fps and loops; play() switches clips (a same-clip call
   is a no-op, a new clip restarts at frame 0); the current key is also
   kept on .key for draw hooks. A one-frame clip shows as a still. */
function Anim(fam, block) {
  if (!block || typeof block !== 'object')
    throw new Error('[Anim] family \'' + fam + '\' has no block - settings/sprites.yaml');
  const clips = {};
  for (const name of Object.keys(block)) {
    const meta = block[name];
    if (!meta || typeof meta !== 'object') continue;     // scalars are not clips
    const first = meta.first || 1;
    const n = meta.frames || 0;
    const fps = Math.max(1, meta.fps || 4);
    const keys = [];
    for (let k = first; k < first + n; k++)
      keys.push(name === 'flick' ? fam + '_' + k : fam + '_' + name + '_' + k);
    clips[name] = { keys, fps };
  }
  return {
    fam, clips,
    cur: null, i: 0, t: 0, key: null,

    play(name) {
      if (!this.clips[name])
        throw new Error('[Anim] no clip \'' + name + '\' in family \'' + fam +
                        '\' - sprites.yaml declares: ' + Object.keys(clips).join(', '));
      if (this.cur !== name) {
        this.cur = name; this.i = 0; this.t = 0;
        const c = this.clips[name];                       // frame 0 shows immediately -
        this.key = c.keys.length ? c.keys[0] : null;      // not only after a full step
      }
      return this;
    },

    frame(dt) {                                          // advance + report the key
      const c = this.clips[this.cur];
      if (!c || c.keys.length === 0) { this.key = null; return null; }
      this.t += dt;
      const step = 1 / c.fps;
      while (this.t >= step) { this.t -= step; this.i = (this.i + 1) % c.keys.length; }
      this.key = c.keys[this.i];
      return this.key;
    },
  };
}

/* The Ent-level hook (the plan's "Ent-level play(clip)"): anim.js rides
   only with format: 2, after scene.js - so Ent exists here. A game that
   never animates pays nothing. */
Ent.prototype.play = function (clip) {
  if (this.anim) this.anim.play(clip);
  return this;
};
