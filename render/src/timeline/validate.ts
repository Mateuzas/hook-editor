// timeline.json validation: JSON Schema + structural rules a schema cannot express.
// Mirrors pipeline/hook_editor/schema.py. Keep the two in step.
import Ajv2020 from "ajv/dist/2020";
import schema from "../../../timeline.schema.json";
import type { Timeline } from "./types";

const ajv = new Ajv2020({ allErrors: true, strict: true });
const checkSchema = ajv.compile(schema);

export class TimelineError extends Error {}

export const semanticErrors = (t: Timeline): string[] => {
  const errs: string[] = [];
  const end = t.durationFrames;
  const card = t.endCard;
  const contentEnd = card ? card.startFrame : end;

  if (card && card.startFrame + card.durationFrames !== end) {
    errs.push("endCard must finish exactly at durationFrames");
  }

  let cursor = 0;
  t.shots.forEach((s, i) => {
    if (s.startFrame !== cursor) {
      const kind = s.startFrame > cursor ? "gap" : "overlap";
      errs.push(`shots[${i}] (${s.id}): ${kind} - starts at ${s.startFrame}, expected ${cursor}`);
    }
    cursor = s.startFrame + s.durationFrames;
    const media = t.media[s.mediaId];
    if (!media) {
      errs.push(`shots[${i}] (${s.id}): unknown mediaId '${s.mediaId}'`);
    } else if (s.sourceStartFrame + s.durationFrames > media.durationFrames) {
      errs.push(`shots[${i}] (${s.id}): runs past the end of media '${s.mediaId}'`);
    }
  });
  if (cursor !== contentEnd) errs.push(`shots end at frame ${cursor}, expected ${contentEnd}`);

  const ids = t.shots.map((s) => s.id);
  if (new Set(ids).size !== ids.length) errs.push("shot ids must be unique");

  let prevEnd = 0;
  t.captions.forEach((c, i) => {
    if (c.endFrame <= c.startFrame) errs.push(`captions[${i}] '${c.text}': endFrame must be after startFrame`);
    if (c.startFrame < prevEnd) errs.push(`captions[${i}] '${c.text}': overlaps the previous caption`);
    prevEnd = c.endFrame;
    if (c.endFrame > contentEnd) errs.push(`captions[${i}] '${c.text}': runs into the end card`);
  });

  t.interstitials.forEach((it, i) => {
    if (it.startFrame + it.durationFrames > contentEnd) errs.push(`interstitials[${i}]: runs past the content end`);
  });
  t.transitions.forEach((tr, i) => {
    if (!(tr.atFrame > 0 && tr.atFrame < contentEnd)) {
      errs.push(`transitions[${i}]: atFrame ${tr.atFrame} is outside the content`);
    }
  });
  t.audio.sfx.forEach((fx, i) => {
    if (fx.atFrame >= end) errs.push(`audio.sfx[${i}]: atFrame ${fx.atFrame} is past the end`);
  });
  return errs;
};

/** Throws TimelineError listing every problem; returns the typed timeline otherwise. */
export const validateTimeline = (input: unknown): Timeline => {
  if (!checkSchema(input)) {
    const msgs = (checkSchema.errors ?? []).map((e) => `${e.instancePath || "<root>"}: ${e.message}`);
    throw new TimelineError(`timeline.json fails the schema:\n  - ${msgs.join("\n  - ")}`);
  }
  const t = input as unknown as Timeline;
  const errs = semanticErrors(t);
  if (errs.length) throw new TimelineError(`timeline.json is inconsistent:\n  - ${errs.join("\n  - ")}`);
  return t;
};
