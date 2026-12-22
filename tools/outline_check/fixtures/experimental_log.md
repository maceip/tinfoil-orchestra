1. Experimental Setup

We conducted a comprehensive evaluation of the proposed TSAM method for the Referring

Audio-Visual Segmentation (Ref-AVS) task.

•Datasets:

–Ref-AVS Dataset:We utilized the Ref-AVS dataset containing 20,000 text expressions and

pixel-level annotations across 4,000 10-second videos.

–ObjectCategories:Thedatasetincludedaudibleobjects(20musicalinstruments, 8animals,

15 machines, 5 humans) and 3 categories of static, inaudible objects.

– Splits:

∗Training Set:2,908 videos.

∗Validation Set:276 videos.

∗Test Set:818 videos total, subdivided into:

·Seen:292 videos (categories present in training).

·Unseen:269 videos (categories not seen during training; tests generalization).

·Null:257 videos (text refers to non-existent/not visible objects; empty true masks).

•Evaluation Metrics:

–Standard Metrics:We employed the Jaccard Index (J) and F-score (F) for the Seen and

Unseen subsets.

–Null Subset Metric:We employed the metricS, which measures the ratio of the predicted

mask area to the background area (S=

√︁

predicted mask area/background area). A lower

Svalue indicates better performance (less incorrect segmentation).

•Baselines Compared:

–AVS Methods (Augmented with Text):AVSBench (PVT-v2 backbone), AVSegFormer

(PVT-v2 backbone), GAVS (SAM backbone), SAMA (SAM backbone).Note: We re-evaluated

SAMA by integrating text with audio/visual inputs.

–Ref-VOSMethods(AugmentedwithAudio):ReferFormer(Video-Swinbackbone), R2-VOS

(Video-Swin backbone).

– Ref-AVS Method:EEMC (Mask2Former backbone; previous state-of-the-art).

•Implementation Details:

–Model Initialization:We initialized TSAM using the pre-trained ViT-B variant of SAM

(𝑁=12, embedding dimension𝑑 𝑒𝑚𝑏 =256).

–Architecture Settings:The temporal branch consisted of𝑀= 4blocks. The number of

selected audio queries was set to𝑘=5.

– Hardware:Training was performed on eight AMD GPUs in a distributed setup.

– Optimizer:AdamW optimizer was used.

– Hyperparameters:Initial learning rate of1·10−4, batch size of 1.

– Training Duration:The model was trained for 15 epochs with periodic evaluations.

–Model Selection:We selected the best-performing model on the validation subset for

testing.

2. Raw Numeric Data

Table 1: Performance comparison on the Ref-AVS dataset

Note: Baselines marked with†had text integration added; baselines marked with‡had audio

integration added; * marks our re-implementation of SAMA with text added.

Method Task Visual Backbone Seen J(%) Seen F Unseen J(%) Unseen F Null S(↓)

AVSBench AVS†PVT-v2 23.20 0.511 32.36 0.547 0.

AVSegFormer AVS†PVT-v2 33.47 0.470 36.05 0.501 0.

GAVS AVS†SAM 28.93 0.498 29.82 0.497 0.

SAMA AVS* SAM 39.22 0.562 47.50 0.566 0.

ReferFormer Ref-VOS‡V-Swin 31.31 0.501 30.40 0.488 0.

R2-VOS Ref-VOS‡V-Swin 25.01 0.410 27.93 0.498 0.

EEMC Ref-AVS M2F 34.20 0.513 49.54 0.6480.

TSAM (Ours)Ref-AVS SAM43.43 0.568 54.58 0.6640.

Table 2: Ablation study on TSAM components and IoU loss

Legend: TB=Temporal Branch, TMFL=Temporal Modality Fusion Layer, DPM=Dense Prompting

Module, SPM=Sparse Prompting Module, CM=Cached Memory, AM=Adapter Module. Mix(S+U) is

the average of Seen and Unseen.

Setting Seen J(%) Seen F Unseen J(%) Unseen F Mix(S+U) J(%) Mix(S+U) F Null S(↓)

(1) TSAM (Full)43.430.56854.58 0.664 49.01 0.6160.

(2) - TB 33.05 0.507 50.48 0.657 41.77 0.582 0.

(3) - TMFL 40.35 0.579 45.54 0.627 42.95 0.603 0.

(4) - DPM 42.72 0.580 49.10 0.647 45.91 0.614 0.

(5) - SPM 43.04 0.580 49.75 0.652 46.400.6160.

(6) - SPM+DPM 42.60 0.602 40.58 0.604 41.59 0.603 0.

(7) - CM(a+v) 42.07 0.544 49.11 0.659 45.59 0.602 0.

(8) - CM(v) 42.75 0.549 51.18 0.660 46.97 0.605 0.

(9) - AM 43.130.60040.79 0.617 41.96 0.609 0.

(10) -LIoU 38.29 0.564 42.15 0.631 40.22 0.5980.

Table 3: Effect of audio queries (𝑘) and temporal branch depth (𝑀)

Variation Seen J(%) Seen F Unseen J(%) Unseen F Mix(S+U) J(%) Mix(S+U) F Null S(↓)

𝑘=343.580.57950.43 0.655 47.010.6170.

𝑘=543.43 0.56854.58 0.664 49.010.6160.

𝑘=743.24 0.573 46.95 0.630 45.10 0.601 0.

𝑀=242.04 0.566 53.51 0.651 47.76 0.609 0.

𝑀=443.430.56854.58 0.664 49.01 0.616 0.

𝑀=643.270.57549.86 0.640 46.57 0.608 0.

3. Qualitative Observations

Comparisons with State-of-the-Art:

• Backbone Analysis:We observed that methods utilizing prior segmentation visual backbones

(SAMandMask2Former)generallyoutperformedthosebasedonPVT-v2andV-Swinbackbones.

• SAM-Based Baseline Limitations:Although GAVS and SAMA are SAM-based, they performed

worse than EEMC. We noted that SAMA failed to leverage SAM’s flexible, promptable nature,

and GAVS lacked cohesive multimodal fusion.

• TSAM Performance:TSAM achieved the highest performance on both Seen and Unseen test

sets. Specifically, TSAM improved over EEMC by 9.23% in Jaccard Index on the Seen set and

5.04% on the Unseen set.
