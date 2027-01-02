/* GameForge engine - the canvas renderer (RE1, plan v4: the engine v2
   world layer). Render binds a <canvas> the game declares in its
   game/index.html and maps a fixed 16:9 virtual stage (1280x720 - the
   same aspect as the engine's #frame) onto it, DPR-safe: game code
   always draws in virtual coordinates, and the transform absorbs the
   window size and the device pixel ratio. DOM stays the UI layer -
   HUD, menus, buttons - exactly as in every v1 game.

       Render.init(document.getElementById('world'));   // once, from game code
       Render.cls();                                    // clear (or cls('#102030'))
       Render.rect(0, 640, 1280, 80, '#1a1a1a');        // a colored rect
       Render.drawSprite('knight', x, y, { w: 32, h: 32, flip: true, alpha: 0.5 });

   drawSprite keys are graphics-manifest keys (settings/graphics.yaml ->
   ASSETS.sprites). The BUILD has already validated every entity sprite;
   a key that is still missing at runtime throws - Loop logs it and the
   loop continues - the same fail-loudly rule as the builder. */

const Render = {
  VW: 1280, VH: 720,               // the virtual stage (16:9, like #frame)
  _cv: null, _ctx: null, _scale: 1, _imgs: {}, _cam: null,

  init(canvas) {
    if (!canvas || typeof canvas.getContext !== 'function')
      throw new Error('[Render] init needs the <canvas> element from game/index.html');
    this._cv = canvas;
    this._ctx = canvas.getContext('2d');
    const fit = () => {
      const r = this._cv.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      this._cv.width = Math.max(1, Math.round(r.width * dpr));
      this._cv.height = Math.max(1, Math.round(r.height * dpr));
      this._scale = this._cv.width / this.VW;      // the frame is 16:9: one scale fits both axes
    };
    fit();
    window.addEventListener('resize', fit);
    return this;
  },

  /* the camera (RE2): every world draw is offset by it; the DOM HUD is
     not. setCamera(null) draws in raw stage coordinates again. */
  setCamera(cam) { this._cam = cam; return this; },
  view() {                                          // the visible world window
    if (!this._cam) return { x: 0, y: 0, w: this.VW, h: this.VH };
    return { x: this._cam.x + (this._cam.sx || 0), y: this._cam.y + (this._cam.sy || 0),
             w: this.VW, h: this.VH };
  },
  _world(x, y) {                                    // stage -> world-offset translation
    if (!this._cam) return [x, y];
    return [x - (this._cam.x + (this._cam.sx || 0)), y - (this._cam.y + (this._cam.sy || 0))];
  },

  /* clear the whole virtual stage - to a color when given, to
     transparent otherwise (the #frame background shows through) */
  cls(color) {
    const c = this._ctx;
    c.setTransform(1, 0, 0, 1, 0, 0);
    if (color) { c.fillStyle = color; c.fillRect(0, 0, this._cv.width, this._cv.height); }
    else c.clearRect(0, 0, this._cv.width, this._cv.height);
  },

  rect(x, y, w, h, color) {
    const c = this._ctx;
    [x, y] = this._world(x, y);
    c.setTransform(this._scale, 0, 0, this._scale, 0, 0);
    c.fillStyle = color;
    c.fillRect(x, y, w, h);
  },

  _img(key) {
    let im = this._imgs[key];
    if (im === undefined) {
      const src = ASSETS.sprites[key];
      if (!src)
        throw new Error('[Render] no sprite \'' + key + '\' in ASSETS - ' +
                        'declare it under sprites: in settings/graphics.yaml');
      im = new Image();
      im.src = src;                 // a data: URI the build embedded
      this._imgs[key] = im;
    }
    return im;
  },

  /* draw one graphics-manifest sprite at x,y (top-left, virtual
     coordinates). opts: {w, h} the drawn size (default: the source
     size), flip (mirror horizontally - facing), alpha (0..1).
     Returns false while the image has not decoded yet (skip a frame). */
  drawSprite(key, x, y, opts) {
    const im = this._img(key);
    if (!im.complete || !im.naturalWidth) return false;
    const o = opts || {};
    const w = o.w || im.naturalWidth, h = o.h || im.naturalHeight;
    [x, y] = this._world(x, y);
    const c = this._ctx;
    c.setTransform(this._scale, 0, 0, this._scale, 0, 0);
    if (o.alpha != null) c.globalAlpha = o.alpha;
    if (o.flip) {
      c.translate(x + w, y);
      c.scale(-1, 1);
      c.drawImage(im, 0, 0, w, h);
    } else {
      c.drawImage(im, x, y, w, h);
    }
    if (o.alpha != null) c.globalAlpha = 1;
    return true;
  },
};
