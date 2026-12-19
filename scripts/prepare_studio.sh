#!/usr/bin/env bash
# Fill render/public/ with fixture media matching render/fixtures/timeline.sample.json,
# so Remotion Studio previews and `make render-sample` have real footage to show.
set -euo pipefail
cd "$(dirname "$0")/.."
FX=tests/fixtures
PUB=render/public
scripts/make_fixture.sh
mkdir -p $PUB/media/broll $PUB/media/sfx $PUB/media/brand $PUB/stills
cp $FX/founder_story.mp4 $PUB/media/main_graded.mp4
cp $FX/broll/product-closeup_socks_grip.mp4 $FX/broll/office_team_desk.mp4 $PUB/media/broll/
cp $FX/music/beat_120bpm.wav $PUB/media/music.wav
cp $FX/sfx/whoosh.wav $FX/sfx/tick.wav $PUB/media/sfx/
cp $FX/voice.wav $PUB/voice_tight.wav
cp assets/brand/Inter-Medium.ttf assets/brand/Inter-Bold.ttf assets/brand/logo.png $PUB/media/brand/
i=1
for t in 2 7 11 15 20 24; do
  ffmpeg -nostdin -v error -y -ss $t -i $FX/founder_story.mp4 -frames:v 1 -q:v 3 "$PUB/stills/card_0$i.jpg"
  i=$((i + 1))
done
echo "render/public ready"
