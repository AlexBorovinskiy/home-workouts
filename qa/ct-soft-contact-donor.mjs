export const donorMorphologyId='vhm-donor-median';

const strictSeeds=[
  'medial-thick-nominal-strict-10',
  'medial-thick-nominal-strict-14',
  'medial-thick-nominal-strict-22',
];
const donorPatchIds=['r-heel','r-mt1','r-mt5','l-heel','l-mt1','l-mt5'];

export function donorThicknessProfile(report) {
  if(report?.status!=='native-patch-rays-sampled'||!report.scope?.includes('unknown loading'))
    throw Error('Missing unknown-load native donor report');
  return Object.fromEntries(donorPatchIds.map(id=>{
    const row=report.regions?.[id]?.summary;
    const value=row?.thickness?.medianMm;
    if(!row?.usableRays||!Number.isFinite(value)||value<=0)throw Error('Missing donor median for '+id);
    return [id,value];
  }));
}

export function donorStanceStarts(previousTrials) {
  return strictSeeds.flatMap(id=>{
    const seed=previousTrials.find(row=>row.id===id);
    if(!seed?.passed||seed.calibrationModel!=='nominal')
      throw Error('Missing qualified original-limit donor seed '+id);
    return [0,2,4,6].flatMap(reserve=>['mt1','mt5'].map(left=>({
      seed, reserve, pads:['r-heel','r-mt1','l-heel','l-'+left]
    })));
  });
}

export function donorMotionStarts(qualified) {
  const starts=new Map();
  for(const trial of qualified){
    if(!starts.has(trial.row.sourceTrialId))starts.set(trial.row.sourceTrialId,trial);
  }
  return [...starts.values()];
}
