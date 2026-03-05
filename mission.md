# Agent Mission

**Objective:** Build a multi-stage reasoning agent integrating CoT and CaP for physically and emotionally aware robotics or animations.

## Description
The agent bridges the semantic gap between high-level emotional instructions (e.g., "Angry robot picking up hot cup") and Code as Policies (CaP) keyframe generation. Using a Chain-of-Thought (CoT) pipeline mimicking a Senior Animator instructing a Junior Animator, the agent:
1. Parses natural language instructions + fine-tuned few-shot examples.
2. Expands the instruction into detailed keyframe steps (natural language).
3. Transmits the generated keyframes to the downstream CaP module to generate executable code.

## Success Criteria
- Accurately generates detailed CoT keyframes expressing object physics and abstract emotion.
- Valid integration flow connecting CoT output to downstream CaP system.
- Follows Antigravity Directives and strict architecture standards.
