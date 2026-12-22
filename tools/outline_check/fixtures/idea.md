Problem Statement

Referring Audio-Visual Segmentation (Ref-AVS) presents a complex challenge: segmenting ob-

jects in dynamic video scenes based on multimodal cues (audio, visual, and textual). Existing

approaches, such as Video Object Segmentation (VOS) or Audio-Visual Segmentation (AVS),

are limited by their reliance on single-modality cues or labor-intensive frame-level annotations.

While Large Visual Foundation Models, specifically the Segment Anything Model (SAM), have

revolutionized static image segmentation, they are fundamentally ill-suited for Ref-AVS in their

current form. SAM lacks temporal awareness necessary for processing video frames and relies

heavily on explicit user-interactive prompts (points, boxes) rather than interpreting the nuanced

semantic interactions between audio, text, and visual data. There is currently no architecture

that effectively adapts SAM’s zero-shot capabilities to the temporal and multimodal requirements

of Ref-AVS without requiring explicit user guidance.

Core Hypothesis

We proposeTSAM (Temporal SAM), a novel architecture designed to extend SAM for dynamic

audio-visualscenes. WehypothesizethatbyfreezingthecoreSAMimageencoderandaugmenting

it with a parallelTemporal Modeling Branch, we can inject spatio-temporal awareness into

the model while preserving pre-trained knowledge. Furthermore, we propose replacing SAM’s

manual prompting mechanism withdata-driven multimodal prompts. By synthesizing sparse

queries (from audio-text alignment) and dense embeddings (from cross-modal attention), we

can automate the prompting process, effectively guiding the mask decoder to segment targets

defined by complex multimodal expressions.

Proposed Methodology (Detailed Technical Approach)

1. Input Formulation and Feature Extraction

We will process a sequence of inputs consisting of video frames, aligned audio, and reference text.

• Visual Input: 𝑛 frames sampled at 1-second intervals, where each frame has a resolution of

1024×1024.

• Audio Input:Encoded offline using a pre-trained VGGish model to produce representations

𝑭𝑎 ∈ℝ 𝑛×128.

• Text Input:Extracted using a pre-trained RoBERTa model to generate representation𝐹𝑡 ∈

ℝ𝑙×768, where𝑙is the sequence length.

To align these modalities with SAM, we will project both audio and text representations into the

SAM visual embedding space with dimensionality𝑑𝑒𝑚𝑏. This yields audio cues𝐹𝑎 ∈ℝ 𝑛×1×𝑑 𝑒𝑚𝑏 and

text cues𝐹 𝑡 ∈ℝ 𝑛×𝑙×𝑑 𝑒𝑚𝑏 (temporally expanded along𝑛).

2. Temporal Modality Fusion and Cached Memory

We will implement aTemporal Modality Fusion Layer (TMFL)to synthesize expression-related

multimodal cues. We define the fused cues as:

𝐹′

𝑎, 𝐹 ′

𝑡 =SA(Concat(𝐹 𝑎, 𝐹𝑡))

whereSA(·)applies temporal self-attention.

We will also utilize aCached Memory (CM)mechanism. This will storeˆ𝐹𝑎, an accumulated

summary of 𝐹′

𝑎 over time, capturing the mean modality cues and evolving audio context. Text

cues are enriched via summation:ˆ𝐹𝑡 =𝐹 𝑡 +𝐹 ′

𝑡.

3. Temporal Modeling Branch

To address SAM’s lack of temporal dynamics, we will introduce a trainable temporal modeling

branch parallel to the final𝑀blocks of the frozen SAM image encoder.

•Structure:The branch consists of blocks initialized with SAM’s pre-trained weights.

• Data Flow:Each 𝑚-th temporal block (𝑚= 1, . . . , 𝑀) integrates the output of the previous

temporal block 𝑦𝑚−1, the output of the corresponding frozen SAM block𝑦SAM

(𝑁−𝑀)+(𝑚−1) , and the

enriched audio cuesˆ𝐹𝑎 via an Adapter Module (AM).

•Formulation:

𝑥𝑚 =𝑦 𝑚−1 +CM 𝑚 (𝑦 SAM

(𝑁−𝑀)+(𝑚−1) ) +AM 𝑚 ( ˆ𝐹𝑎)

Here, CM𝑚 is a cached memory applied to the SAM block output, andAM𝑚 is a bottleneck

adapter block facilitating deep interaction between audio, visual, and text modalities.

The final video cues𝐹𝑣 are derived by summing the output of the temporal branch (𝑌𝑀) and the

final SAM encoder output (𝑌𝑆 𝐴𝑀

𝑁 ):

𝐹𝑣 =𝑌 𝑀 +𝑌 𝑆 𝐴𝑀

𝑁

4. Multimodal Prompting Modules

We will replace SAM’s manual prompts with two specific modules designed to query the mask

decoder:

A. Sparse Prompting Module (SPM)

This module acts as a global context guide. We will employ a language-guided query selection

mechanism to identify the𝑘 most relevant audio cues associated with the text expression. The

indices of these cues,𝐴𝑘, are selected via:

𝐴𝑘 =Top 𝑘



max f( ˆ𝐹𝑎 ˆ𝐹⊤

𝑡 )



where Top𝑘 selects the top𝑘 indices andmaxf computes the maximum along the cue dimension.

These selected cues are fused with visual cues via cross-attention and mapped to sparse prompt

embeddings.

B. Dense Prompting Module (DPM)

This module operates at a fine granularity. It generates spatially comprehensive embeddings

through a sequence of cross-attention mechanisms:

1.Audio Cross-Attention:Aligns audio cues with visual cues.

2. Text Cross-Attention:Refines the result with text cues to focus on the specific target object.

3. Refinement:A feed-forward network processes the output to create dense embeddings for

the SAM mask decoder.

5. Training Objective

The model will be trained end-to-end using a weighted sum of Binary Cross-Entropy (LBCE) and

Intersection over Union (LIoU) losses to compare predicted masks against ground truth:

Ltotal =L BCE +𝜆· L IoU

We will set𝜆=1.0to balance the contributions of both loss components.

Expected Contribution

1. Architecture:Anovelend-to-endframework(TSAM)thatrepurposestheSegmentAnything

Model for Referring Audio-Visual Segmentation without requiring extensive retraining of

the image backbone.

2. Temporal Adaptation:The introduction of a lightweight Temporal Modeling Branch

that enables SAM to capture intricate spatio-temporal interactions across video frames,

overcoming its static-image limitation.

3. Automated Multimodal Prompting:A theoretical framework for converting audio-visual-

text correlations into the sparse and dense prompts required by SAM, effectively replacing

human interaction with data-driven multimodal guidance.
