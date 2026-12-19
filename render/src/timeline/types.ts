/* Generated from timeline.schema.json by 'npm run types'. Do not edit. */

export type Path = string;
export type PositiveFrames = number;
export type Frame = number;
export type Unit = number;
export type Color = string;

/**
 * Contract between the Python pipeline (decisions) and the Remotion renderer (drawing). All times are integer frames at `fps`. Media paths are relative to the job directory (work/<job>/), which is the renderer's public dir.
 */
export interface Timeline {
  version: 1;
  fps: 24 | 25 | 30 | 60;
  width: number;
  height: number;
  durationFrames: number;
  seed: number;
  media: {
    [k: string]: Media;
  };
  /**
   * @minItems 1
   */
  shots: [Shot, ...Shot[]];
  captions: Caption[];
  /**
   * @maxItems 2
   */
  interstitials: [] | [Interstitial] | [Interstitial, Interstitial];
  transitions: Transition[];
  audio: Audio;
  endCard: null | EndCard;
  style: Style;
}
export interface Media {
  path: Path;
  durationFrames: PositiveFrames;
  width: number;
  height: number;
}
export interface Shot {
  id: string;
  startFrame: Frame;
  durationFrames: PositiveFrames;
  mediaId: string;
  sourceStartFrame: Frame;
  kind: "main" | "broll" | "product";
  zoom: number;
  kenBurns: number;
  /**
   * Crop centre in the source frame, normalised 0..1 (e.g. the speaker's face). The renderer crops as close to it as the frame edges allow and punches in towards it.
   */
  focus: {
    x: Unit;
    y: Unit;
  };
}
export interface Caption {
  text: string;
  startFrame: Frame;
  endFrame: Frame;
  emphasis: boolean;
  confidence?: Unit;
}
export interface Interstitial {
  type: "timeline";
  startFrame: Frame;
  durationFrames: PositiveFrames;
  fromYear: number;
  toYear: number;
  /**
   * @minItems 3
   * @maxItems 6
   */
  cards:
    | [Path, Path, Path]
    | [Path, Path, Path, Path]
    | [Path, Path, Path, Path, Path]
    | [Path, Path, Path, Path, Path, Path];
}
export interface Transition {
  type: "whip";
  /**
   * The cut this transition is centred on.
   */
  atFrame: number;
  durationFrames: number;
  direction: "left" | "right" | "up" | "down";
}
export interface Audio {
  voice: {
    path: Path;
  };
  music: null | {
    path: Path;
    gainDb: number;
    duckDb: number;
    fadeOutFrames: Frame;
  };
  sfx: {
    kind: "whoosh" | "tick";
    path: Path;
    atFrame: Frame;
    gainDb: number;
  }[];
}
export interface EndCard {
  startFrame: Frame;
  durationFrames: PositiveFrames;
  background: Color;
  logo: null | Path;
  tagline: string;
}
export interface Style {
  vignette: boolean;
  captions: {
    font: Path;
    emphasisFont: Path;
    sizePx: number;
    emphasisScale: number;
    positionY: Unit;
    color: Color;
    shadow: boolean;
    /**
     * words: one popping word at a time (hooks). subtitles: 1-2 line cues at positionY = bottom edge (tutorials). Lines are pre-broken with \n.
     */
    mode: "words" | "subtitles";
    /**
     * subtitles: dark rounded box behind the text
     */
    background: boolean;
  };
}
