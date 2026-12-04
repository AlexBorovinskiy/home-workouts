# Original donor serial ankle and subtalar CT sections

Extract either archive and open its index.html in your browser. The stacks include original-donor CT intensities resliced on the five LPS grids prescribed by Anatomy, explicit crop masks, switchable bone contours and a coordinate picker. In each stack native-signal.npz includes float32 resampled intensity, native support coverage and signed offsets. The source manifest defines the precise pixel-to-LPS map.

Review the serial slices in anatomical context before naming landmarks or evaluating functional axes. See the [anatomical prescription](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7409359879).

CT source [BoneHub Educational Atlas, Visible Human Male CT](https://huggingface.co/datasets/BoneHub/visible-human-3d-models), CC BY 4.0. The output reslices actual donor voxels and overlays the registered donor-zero mesh contours.

Rendering source 2f1f92ce5b54cdd083056b697e46cd1376362c42. [Workflow run](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47342599580)
