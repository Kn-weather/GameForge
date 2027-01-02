/* GameForge engine - tilemaps (RE2, plan v4: the world layer).
   A level is data (settings/levels.yaml + settings/tiles.yaml - the
   dialect, validated by the build); Tiles.load turns one level entry
   into a runtime level object: the grid, the pixel size, the P spawn,
   solid lookups for Collide, and a camera-aware draw that only touches
   the visible tiles.

       const level = Tiles.load(DATA.levels.first_steps);
       level.spawn                          // {x, y} - the P letter's cell
       level.solidAt(col, row)              // the collision grid
       Collide.moveAndCollide(knight, level, dt);
       level.draw();                        // inside the game's draw phase

   '.' is empty and 'P' is the player spawn; every other letter is a
   tiles.yaml id (the build already refused unknown letters, so a
   surprise here throws - fail-loudly, once, at load). */
const Tiles = {
  load(def) {
    const vocab = DATA.tiles;
    if (!vocab) throw new Error('[Tiles] no settings/tiles.yaml - a level needs the tile vocabulary');
    const byLetter = {};
    for (const id of Object.keys(vocab)) byLetter[vocab[id].letter] = id;
    const ts = def.tile_size;
    const rows = def.rows.map(row => {
      return [...row].map(ch => {
        if (ch === '.' || ch === 'P') return '';
        const id = byLetter[ch];
        if (!id) throw new Error('[Tiles] unknown letter ' + JSON.stringify(ch) +
                                 ' in level - the build validates this; was DATA hand-built?');
        return id;
      });
    });
    let spawn = null;
    def.rows.forEach((row, r) => {
      const c = row.indexOf('P');
      if (c >= 0 && !spawn) spawn = { x: c * ts, y: r * ts };
    });
    return {
      def, ts, grid: rows,
      cols: rows[0].length, rowCount: rows.length,
      w: rows[0].length * ts, h: rows.length * ts,
      spawn,

      solidAt(c, r) {
        if (r < 0 || r >= rows.length || c < 0 || c >= rows[0].length) return false;
        const id = rows[r][c];
        return !!id && !!(vocab[id] && vocab[id].solid);
      },
      solidPx(x, y) { return this.solidAt(Math.floor(x / ts), Math.floor(y / ts)); },

      draw() {
        const v = Render.view();                     // the camera window (or the whole stage)
        const c0 = Math.max(0, Math.floor(v.x / ts));
        const c1 = Math.min(this.cols - 1, Math.floor((v.x + v.w) / ts));
        const r0 = Math.max(0, Math.floor(v.y / ts));
        const r1 = Math.min(this.rowCount - 1, Math.floor((v.y + v.h) / ts));
        for (let r = r0; r <= r1; r++)
          for (let c = c0; c <= c1; c++) {
            const id = rows[r][c];
            if (id) Render.drawSprite(vocab[id].sprite, c * ts, r * ts, { w: ts, h: ts });
          }
      },
    };
  },
};
