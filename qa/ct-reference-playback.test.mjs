import assert from 'node:assert/strict';
import test from 'node:test';
import {
  createReferencePlaybackPage, createVisualSquatPlaybackPage, referencePlaybackPrefix,
  summarizeReferenceCycle, visualSquatPlaybackPrefix
} from './ct-reference-playback.mjs';

const frames = ['standing', 'descent', 'bottom', 'ascent', 'return'].map((phase, i) =>
  ({phase, t: [0, .12, .35, .61, .9][i]}));
const accepted = frames.map(frame => ({...frame, accepted: true}));

test('requires the original timestamps, ordered phases and all accepted frames', () => {
  assert.deepEqual(summarizeReferenceCycle(frames, accepted), {
    complete: true, orderedCycle: true, acceptedFrames: 5, sourceFrames: 5, firstIncomplete: null
  });
  const interrupted = [...accepted.slice(0, 2), {...frames[2], accepted: false, reason: 'balance'}];
  assert.deepEqual(summarizeReferenceCycle(frames, interrupted).firstIncomplete, {t: .35, reason: 'balance'});
  assert.equal(summarizeReferenceCycle(frames, interrupted).acceptedFrames, 2);
  assert.equal(summarizeReferenceCycle(frames, accepted.map((row, i) => i === 3 ? {...row, t: .6} : row)).complete, false);
  assert.equal(summarizeReferenceCycle(frames.slice(0, 3), accepted.slice(0, 3)).complete, false);
  assert.equal(summarizeReferenceCycle(frames, [...accepted, accepted.at(-1)]).complete, false);
});

test('embeds the exact playback timeline and safely renders the trial label', () => {
  const trialId = 'trial</script><img>';
  const html = createReferencePlaybackPage(trialId, frames);
  const track = html.match(/<script type="application\/json" id="track">([^<]+)<\/script>/);
  const data = JSON.parse(track[1]);
  assert.equal(data.trialId, trialId);
  assert.deepEqual(data.timestamps, [0, .12, .35, .61, .9]);
  assert.deepEqual(data.views.map(view => view.name), ['front', 'side', 'oblique']);
  assert.equal(referencePlaybackPrefix(4), 'reference-frame-00004');
});

test('labels the visual approximation and exposes its playable frame paths', () => {
  const visual = createVisualSquatPlaybackPage('VISUAL-SQUAT', frames);
  assert.match(visual, /Модель 182 см · процедурная анимация, визуальная аппроксимация/);
  assert.match(visual, /id="restart"/);
  assert.match(visual, /id="repeat"/);
  assert.match(visual, /const framePrefix = "visual-squat-";/);
  assert.equal(visualSquatPlaybackPrefix(4), 'visual-squat-00004');
  const reference = createReferencePlaybackPage('MEASURED-SQUAT', frames);
  assert.match(reference, /проверены покадровые ограничения рига/);
  assert.match(reference, /const framePrefix = "reference-frame-";/);
});
