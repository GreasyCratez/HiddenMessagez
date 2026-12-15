# Hidden Messagez design notes
- Ring buffer (>= 2.15 s, power of two); a voice starts every (chunk - fade) samples and reads the newest chunk backwards, so no latency. Fades are smoothstep (complementary, so overlaps sum to 1).
- Chaos per chunk: one of random length (0.25-1.5x), pitch jump (+-1..Jump st), skip, forward. Chaos Mode: independent rolls for each.
- Feedback path: soft clip, DC block (about 40 Hz). Fixed 0.95 maximum.
- BENT (own RNG): Xtal = playback rate sag with a random walk; Rot = bit flips on read; Addr XOR = XOR of the read address; Stick = 40 ms replay; Ghosts = half-speed second head; Howl = extra feedback with a limiter; RAM = word size on write. Sources: general circuit-bending practice (circuitbenders.co.uk), no code copied.
- Q-Links: columns. Knob FX: parameters 1-3 and 4-6.

Skin (0.4.0): the PEDAL page is a Blender-baked 3D pedal plus a control deck. `tools/face_geom.py` (positions), `face_paint.py` (the print), `render_pedal.py` (Blender bake: `tools/chassis/pedal.png`, `anchors.json`, `tog_sync_0/1.png`) and `make_skin.py` (live parts, deck, card). Q-Links.json byte-identical to 0.3.1; BENT page (`fs_bent.py`) untouched; old PEDAL script in `tools/legacy/make_skin_0.3.1.py`.
