/* GameForge engine - collision (RE2, plan v4: the world layer).
   The 90% platformer case: axis-separated movement against a tilemap's
   solid tiles. moveAndCollide moves an Ent (x y w h vx vy) by its
   velocity, resolves against every solid tile it overlaps - X first,
   then Y - zeroes the velocity on the axis it hit, and reports:

       const hit = Collide.moveAndCollide(knight, level, dt);
       knight.onGround      // true when it landed on a solid tile this frame
       hit.x                // true when it ran into a wall (either direction)
       hit.y                // true when it landed or bumped its head

   An entity with zero velocity on an axis is not pushed along it (a
   spawn overlapping a solid is the level's authoring error - the build
   validates letters, and P never sits inside G: one cell, one letter). */
const Collide = {
  aabb(a, b) {
    return a.x < b.x + b.w && a.x + a.w > b.x &&
           a.y < b.y + b.h && a.y + a.h > b.y;
  },

  moveAndCollide(e, level, dt) {
    const hit = { x: false, y: false };
    e.onGround = false;
    e.x += e.vx * dt;
    this._resolve(e, level, 'x', hit);
    e.y += e.vy * dt;
    this._resolve(e, level, 'y', hit);
    return hit;
  },

  _resolve(e, level, axis, hit) {
    const ts = level.ts;
    const c0 = Math.floor(e.x / ts), c1 = Math.floor((e.x + e.w - 0.001) / ts);
    const r0 = Math.floor(e.y / ts), r1 = Math.floor((e.y + e.h - 0.001) / ts);
    for (let r = r0; r <= r1; r++) {
      for (let c = c0; c <= c1; c++) {
        if (!level.solidAt(c, r)) continue;
        if (axis === 'x') {
          if (e.vx > 0) e.x = c * ts - e.w;
          else if (e.vx < 0) e.x = (c + 1) * ts;
          e.vx = 0; hit.x = true;
        } else {
          if (e.vy > 0) { e.y = r * ts - e.h; e.onGround = true; }
          else if (e.vy < 0) e.y = (r + 1) * ts;
          e.vy = 0; hit.y = true;
        }
      }
    }
  },
};
