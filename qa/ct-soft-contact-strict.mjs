const sourceStarts = [
  'nominal-sampled-stance-10',
  'nominal-sampled-stance-11',
  'medial-thick-sampled-stance-9',
  'medial-thick-sampled-stance-12',
  'nominal-nominal-9',
  'medial-thick-nominal-9',
];

export function strictStanceStarts(previousTrials) {
  const starts = sourceStarts.map(id => {
    const row = previousTrials.find(candidate => candidate.id === id);
    if (!row) throw Error('Missing pinned strict-stance seed ' + id);
    if (row.calibrationModel === 'sampled-stance' && !row.passed)
      throw Error('Historical strict-stance seed did not pass its original checks ' + id);
    return row;
  });
  return starts.flatMap(seed => ['mt1','mt5'].flatMap(right => ['mt1','mt5'].map(left => ({
    seed,
    pads:['r-heel','r-'+right,'l-heel','l-'+left],
    method:seed.calibrationModel==='sampled-stance'?'continuation':'direct'
  }))));
}

export function tightenedSubtalarRanges(original, historical, method) {
  if (method === 'direct') return [original];
  return [.5,.8,1].map(fraction => Object.fromEntries(Object.keys(original).map(side => {
    const lower = fraction===1 ? original[side][0] :
      historical[side][0] + fraction*(original[side][0]-historical[side][0]);
    return [side,[lower,original[side][1]]];
  })));
}

/**
 * Optimizer margins are inside the existing pass limits. The caller still
 * applies the original geometry, support, heading and balance checks.
 */
export function strictStanceResidual({soft,geometry,pads,contactMarginMm,widthRangeMm,activeMarginMm,originalMarginMm}) {
  const {signedWidthMm,signedYawDeg} = geometry;
  const [minWidth,maxWidth] = widthRangeMm;
  const gaps = new Map(soft.intervals.map(({id},index) => [id,soft.residualMm[index]]));
  return [
    ...pads.map(id => 120*Math.max(0,gaps.get(id)-.35*contactMarginMm)),
    35*Math.max(0,minWidth+1-signedWidthMm),
    35*Math.max(0,signedWidthMm-maxWidth+1),
    ...signedYawDeg.flatMap(deg => [15*Math.max(0,1-deg),15*Math.max(0,deg-29)]),
    18*Math.max(0,2-activeMarginMm),
    18*Math.max(0,2-originalMarginMm),
  ];
}
