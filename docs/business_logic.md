# Business Logic

This document details the core business workflows.

## Current Workflow (CoT + CaP)
- **Input**: User natural language instructions involving movements, emotions, and physical attributes.
- **CoT Generation**: A Chain-of-Thought agent uses few-shot fine-tuned prompts to elaborate high-level instructions into detailed natural language keyframe sequences.
- **CaP Conversion**: The detailed keyframes are translated by Code as Policies (CaP) into executable structural code.
