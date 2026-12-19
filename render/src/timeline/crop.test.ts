import { describe, expect, it } from "vitest";
import { cropGeometry } from "./crop";

describe("cropGeometry: 1920x1080 source into a 1080x1920 frame", () => {
  it("centred focus is a centre crop", () => {
    const g = cropGeometry(1920, 1080, 1080, 1920, { x: 0.5, y: 0.4 });
    expect(g.posX).toBeCloseTo(0.5);
    expect(g.originX).toBeCloseTo(0.5);
    expect(g.originY).toBeCloseTo(0.4); // no vertical crop: origin follows the face height
  });
  it("a face at 30% from the left moves the crop left and keeps the face centred", () => {
    const g = cropGeometry(1920, 1080, 1080, 1920, { x: 0.3, y: 0.4 });
    // scaled width 3413; face at 1024 px; crop starts at 1024-540=484 of 2333 spare
    expect(g.posX).toBeCloseTo(484 / 2333, 2);
    expect(g.originX).toBeCloseTo(0.5, 2);
  });
  it("a face at the very edge clamps the crop to the frame edge", () => {
    const g = cropGeometry(1920, 1080, 1080, 1920, { x: 0.02, y: 0.4 });
    expect(g.posX).toBe(0);
    expect(g.originX).toBeLessThan(0.5);
  });
});
