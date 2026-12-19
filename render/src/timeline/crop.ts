/**
 * Where to crop a source of mediaW x mediaH to fill outW x outH ("cover"), so that the crop
 * centre `focus` (normalised source coordinates) is as central as the edges allow.
 * Returns CSS object-position (0..1) and the punch-in origin in output-frame coordinates (0..1).
 */
export const cropGeometry = (
  mediaW: number, mediaH: number, outW: number, outH: number, focus: { x: number; y: number },
) => {
  const s = Math.max(outW / mediaW, outH / mediaH);
  const sw = mediaW * s;
  const sh = mediaH * s;
  const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
  const axis = (f: number, scaled: number, out: number) => {
    const spare = scaled - out;
    if (spare <= 0.5) return { pos: 0.5, origin: clamp(f, 0, 1) };
    const start = clamp(f * scaled - out / 2, 0, spare);
    return { pos: start / spare, origin: clamp((f * scaled - start) / out, 0, 1) };
  };
  const x = axis(focus.x, sw, outW);
  const y = axis(focus.y, sh, outH);
  return { posX: x.pos, posY: y.pos, originX: x.origin, originY: y.origin };
};
