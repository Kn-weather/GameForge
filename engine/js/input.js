/* GameForge engine - polled input (RE2, plan v4: the world layer).
   Actions, not raw keys: the game binds names to keys once, then reads
   held state and press edges every frame. Touch works through the same
   actions - on-screen buttons call Input.set() - and the pointer is
   polled in virtual-stage coordinates.

       Input.init({ left: ['arrowleft', 'a'],
                    right: ['arrowright', 'd'],
                    jump: ['arrowup', 'w', ' '] });
       Input.right                // held?  (a getter per bound action)
       Input.pressed('jump')      // this frame's press edge
       Input.set('left', true)    // a touch button holding the action

   Press edges are recorded BY THE EVENT, not sampled at tick time: a
   tap shorter than one frame still reads as one press on the next tick
   (a 60 Hz frame is 16 ms - fast taps and fast test drivers happen).
   The edge is consumed by the tick that reports it.

   Call init BEFORE Loop.start(your update): init registers its own
   tick on Loop, and registration order is tick order - the edges are
   fresh when your update reads them. A window blur clears held keys,
   so an alt-tab can never leave a key stuck down. */
const Input = {
  _keys: {}, _actions: {}, _forced: {}, _held: {}, _prev: {},
  _edges: {}, _edgeOut: {},
  pointer: { x: 0, y: 0, down: false },

  init(actions) {
    this._actions = actions || {};
    for (const name of Object.keys(this._actions)) {
      if (!(name in this))                          // Input.left, Input.jump ...
        Object.defineProperty(this, name, { get: () => this.held(name), configurable: true });
    }
    addEventListener('keydown', e => {
      const k = e.key.toLowerCase();
      if (!this._keys[k])                           // a real press edge (repeats excluded)
        for (const name of Object.keys(this._actions))
          if (this._actions[name].includes(k)) this._edges[name] = true;
      this._keys[k] = true;
    });
    addEventListener('keyup',   e => { this._keys[e.key.toLowerCase()] = false; });
    addEventListener('blur',    () => { this._keys = {}; });
    const ptr = e => {
      const r = document.getElementById('frame').getBoundingClientRect();
      this.pointer.x = clamp((e.clientX - r.left) / r.width * Render.VW, 0, Render.VW);
      this.pointer.y = clamp((e.clientY - r.top) / r.height * Render.VH, 0, Render.VH);
    };
    addEventListener('pointerdown', e => { this.pointer.down = true; ptr(e); });
    addEventListener('pointermove', ptr);
    addEventListener('pointerup',   () => { this.pointer.down = false; });
    Loop.start(() => this.tick());
  },

  set(name, down) {                                 // touch buttons hold/release
    if (down && !this._forced[name]) this._edges[name] = true;
    this._forced[name] = !!down;
  },

  held(name) { return !!this._held[name]; },
  pressed(name) { return !!this._edgeOut[name]; },

  tick() {                                          // runs on Loop, before the game's update
    for (const name of Object.keys(this._actions)) {
      this._prev[name] = this._held[name];
      this._held[name] = this._actions[name].some(k => this._keys[k]) || !!this._forced[name];
      this._edgeOut[name] = this._edges[name] || (this._held[name] && !this._prev[name]);
    }
    this._edges = {};                               // consumed: one tick per press
  },
};
