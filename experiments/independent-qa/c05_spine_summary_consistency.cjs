function audit(j){const rows=Object.entries(j.pairs);return {pairs:rows.length,violations:rows.filter(([k,v])=>v.worst_deepening_mm+0.011< v.min_before-v.min_after).map(([k])=>k),newNegative:rows.reduce((s,[k,v])=>s+v.newly_negative_frames,0),sampled:Math.floor(336/j.sample_step)+1,missing:337-(Math.floor(336/j.sample_step)+1),worst:rows.sort((a,b)=>b[1].worst_deepening_mm-a[1].worst_deepening_mm).slice(0,3)}}
const j={
 "sample_step": 4,
 "pairs": {
  "sacrum-lumbar5": {
   "newly_negative_frames": 0,
   "min_before": -0.87,
   "min_after": -0.88,
   "worst_deepening_mm": 0.04
  },
  "lumbar5-lumbar4": {
   "newly_negative_frames": 0,
   "min_before": -0.56,
   "min_after": -0.56,
   "worst_deepening_mm": 0.0
  },
  "lumbar4-lumbar3": {
   "newly_negative_frames": 0,
   "min_before": -0.89,
   "min_after": -0.87,
   "worst_deepening_mm": 0.05
  },
  "lumbar3-lumbar2": {
   "newly_negative_frames": 0,
   "min_before": -0.71,
   "min_after": -0.72,
   "worst_deepening_mm": 0.05
  },
  "lumbar2-lumbar1": {
   "newly_negative_frames": 0,
   "min_before": -1.09,
   "min_after": -1.09,
   "worst_deepening_mm": 0.0
  },
  "lumbar1-thoracic12": {
   "newly_negative_frames": 0,
   "min_before": -0.76,
   "min_after": -0.75,
   "worst_deepening_mm": 0.1
  },
  "thoracic12-thoracic11": {
   "newly_negative_frames": 0,
   "min_before": 0.12,
   "min_after": 0.16,
   "worst_deepening_mm": -0.04
  },
  "thoracic11-thoracic10": {
   "newly_negative_frames": 0,
   "min_before": -1.05,
   "min_after": -1.05,
   "worst_deepening_mm": 0.01
  },
  "thoracic10-thoracic9": {
   "newly_negative_frames": 0,
   "min_before": -1.74,
   "min_after": -1.73,
   "worst_deepening_mm": -0.01
  },
  "thoracic9-thoracic8": {
   "newly_negative_frames": 0,
   "min_before": -0.75,
   "min_after": -0.75,
   "worst_deepening_mm": 0.03
  },
  "thoracic8-thoracic7": {
   "newly_negative_frames": 0,
   "min_before": -0.65,
   "min_after": -0.65,
   "worst_deepening_mm": 0.0
  },
  "thoracic7-thoracic6": {
   "newly_negative_frames": 0,
   "min_before": -0.69,
   "min_after": -0.72,
   "worst_deepening_mm": 0.07
  },
  "thoracic6-thoracic5": {
   "newly_negative_frames": 0,
   "min_before": -0.66,
   "min_after": -0.68,
   "worst_deepening_mm": 0.12
  },
  "thoracic5-thoracic4": {
   "newly_negative_frames": 0,
   "min_before": -0.57,
   "min_after": -0.62,
   "worst_deepening_mm": 0.17
  },
  "thoracic4-thoracic3": {
   "newly_negative_frames": 0,
   "min_before": -0.6,
   "min_after": -0.58,
   "worst_deepening_mm": -0.01
  },
  "thoracic3-thoracic2": {
   "newly_negative_frames": 0,
   "min_before": -0.53,
   "min_after": -0.54,
   "worst_deepening_mm": 0.01
  },
  "thoracic2-thoracic1": {
   "newly_negative_frames": 0,
   "min_before": 0.25,
   "min_after": 0.29,
   "worst_deepening_mm": -0.04
  },
  "thoracic1-cerv7": {
   "newly_negative_frames": 0,
   "min_before": 0.16,
   "min_after": 0.16,
   "worst_deepening_mm": 0.0
  },
  "cerv7-cerv6": {
   "newly_negative_frames": 0,
   "min_before": -0.69,
   "min_after": -0.72,
   "worst_deepening_mm": 0.08
  },
  "cerv6-cerv5": {
   "newly_negative_frames": 0,
   "min_before": 0.11,
   "min_after": 0.11,
   "worst_deepening_mm": 0.0
  },
  "cerv5-cerv4": {
   "newly_negative_frames": 0,
   "min_before": 0.21,
   "min_after": 0.27,
   "worst_deepening_mm": -0.05
  },
  "cerv4-cerv3": {
   "newly_negative_frames": 0,
   "min_before": 0.2,
   "min_after": 0.21,
   "worst_deepening_mm": 0.05
  },
  "cerv3-cerv2": {
   "newly_negative_frames": 0,
   "min_before": 0.13,
   "min_after": 0.13,
   "worst_deepening_mm": 0.0
  },
  "cerv2-cerv1": {
   "newly_negative_frames": 0,
   "min_before": 0.52,
   "min_after": 0.57,
   "worst_deepening_mm": -0.01
  },
  "cerv1-skull": {
   "newly_negative_frames": 0,
   "min_before": 0.1,
   "min_after": 0.1,
   "worst_deepening_mm": 0.07
  }
 }
};
const result=audit(j);const n=JSON.parse(JSON.stringify(j));n.pairs["cerv7-cerv6"].min_after-=1;const negative=audit(n);console.log(JSON.stringify({result,negative},null,2));if(result.violations.length||!negative.violations.includes("cerv7-cerv6"))process.exitCode=1;
