/* GameForge engine - the camera (RE2, plan v4: the world layer).
   Follows one entity (centered, with an optional deadzone), clamps to
   the level's bounds, and shakes on demand. Render consumes it through
   Render.setCamera(Camera) - every world draw is offset by the camera,
   while the DOM HUD stays put (the hybrid architecture).

       Camera.follow(knight, { bounds: level });   // level carries w/h
       Camera.shake(6, 0.25);                      // pixels, seconds
       // in the game's Loop update, BEFORE drawing:
       Camera.update(dt);

   The shake offsets (sx, sy) decay with the timer and ride along with
   x/y in the draw offset - clamping never sees them. */
const Camera = {
  x: 0, y: 0, sx: 0, sy: 0,
  _target: null, _dz: 0, _bounds: null,
  _shake: 0, _shakeMag: 0,

  follow(ent, opts) {
    this._target = ent;
    const o = opts || {};
    this._dz = o.deadzone || 0;
    this._bounds = o.bounds || null;                 // {w, h} in pixels (a loaded level)
    return this;
  },

  shake(mag, secs) { this._shakeMag = mag; this._shake = secs; },

  update(dt) {
    if (this._target) {
      const wantX = this._target.x + this._target.w / 2 - Render.VW / 2;
      const wantY = this._target.y + this._target.h / 2 - Render.VH / 2;
      if (this._dz) {                                // move only when the target leaves the zone
        if (wantX - this.x > this._dz) this.x = wantX - this._dz;
        else if (this.x - wantX > this._dz) this.x = wantX + this._dz;
      } else this.x = wantX;
      this.y = wantY;
    }
    if (this._bounds) {
      this.x = clamp(this.x, 0, Math.max(0, this._bounds.w - Render.VW));
      this.y = clamp(this.y, 0, Math.max(0, this._bounds.h - Render.VH));
    }
    if (this._shake > 0) {                           // offsets only - never the clamp math
      this._shake -= dt;
      this.sx = (rnd() * 2 - 1) * this._shakeMag;
      this.sy = (rnd() * 2 - 1) * this._shakeMag;
      if (this._shake <= 0) { this._shake = 0; this._shakeMag = 0; this.sx = 0; this.sy = 0; }
    }
  },
};
