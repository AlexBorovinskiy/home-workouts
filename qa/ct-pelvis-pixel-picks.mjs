import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';

const markerSides = {LASI: 'L', RASI: 'R', LPSI: 'L', RPSI: 'R'};
const nonempty = value => typeof value === 'string' && Boolean(value.trim());

export async function loadPelvisPixelPicks(inputFile) {
  const {manifestFile, manifestSha256, picks} = JSON.parse(await fs.readFile(inputFile, 'utf8'));
  if (!nonempty(manifestFile) || !/^[a-f0-9]{64}$/.test(manifestSha256)) {
    throw new Error('Expected an isolated view manifest path and SHA256');
  }
  if (!picks || Array.isArray(picks) || typeof picks !== 'object' || !Object.keys(picks).length) {
    throw new Error('Expected at least one named pelvis pixel pick');
  }
  const bytes = await fs.readFile(path.resolve(path.dirname(inputFile), manifestFile));
  if (createHash('sha256').update(bytes).digest('hex') !== manifestSha256) {
    throw new Error('Isolated view manifest SHA256 mismatch');
  }
  const {version, reference, views} = JSON.parse(bytes);
  if (version !== 1 || !nonempty(reference?.sequenceId) || reference.frameIndex !== 0 || !Array.isArray(views)) {
    throw new Error('Expected a registered rest-pose isolated view manifest');
  }
  const annotations = Object.entries(picks).map(([label, pick]) => {
    const {file, x, y, evidence} = pick ?? {};
    const view = views.find(entry => entry.file === file);
    if (!Object.hasOwn(markerSides, label) || !view || view.side !== markerSides[label] || !nonempty(evidence) ||
        !nonempty(view.meshId) || !/^[a-f0-9]{64}$/.test(view.source?.sha256)) {
      throw new Error('Expected a matching isolated view and anatomical rationale for ' + label);
    }
    const {left, top, width, height} = view.viewportPx ?? {};
    if (![left, top, width, height, x, y].every(Number.isInteger) ||
        x < left || y < top || x >= left + width || y >= top + height) {
      throw new Error('Expected an integer pixel inside the pickable view for ' + label);
    }
    return {label, view, pixel: {x, y}, evidence};
  });
  return {
    manifestSha256, reference, annotations,
    missingLabels: Object.keys(markerSides).filter(label => !Object.hasOwn(picks, label))
  };
}
