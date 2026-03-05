import json
import dataclasses
from typing import List, Optional

@dataclasses.dataclass
class EmotionCoTResult:
    emotion: str
    target_object: str
    object_properties: str
    keyframes: List[str]
    raw_response: str


def load_few_shot_examples(filepath: str) -> str:
    """Loads few-shot examples from the given JSON filepath for the prompt."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
            examples_text = ""
            for ex in data.get("examples", []):
                examples_text += f"\nInput: {ex['input']}\n"
                examples_text += f"Reasoning: {ex['reasoning']}\n"
                examples_text += "Keyframes:\n"
                for i, kf in enumerate(ex['keyframes'], 1):
                    examples_text += f"{i}. {kf}\n"
            return examples_text
    except FileNotFoundError:
        return "No few-shot examples found."
    except json.JSONDecodeError:
        return "Error parsing few-shot examples JSON."


def generate_emotion_cot_keyframes(agent, instruction: str, few_shot_filepath: str = "assets/few_shot_examples.json", prompt_filepath: str = "assets/emotion_cot_prompt.txt", previous_context: str = "") -> Optional[EmotionCoTResult]:
    """
    Generates detailed keyframes using a Chain-of-Thought approach.
    Mimics a Senior Animator giving detailed instructions to a Junior Animator (CaP).
    If previous_context is provided, it acts as a revision request based on user comments.
    """
    
    few_shot_text = load_few_shot_examples(few_shot_filepath)
    
    try:
        with open(prompt_filepath, 'r', encoding='utf-8') as f:
            base_prompt_template = f.read()
    except FileNotFoundError:
        print(f"⚠️ Prompt file {prompt_filepath} not found. Using minimal fallback.")
        base_prompt_template = "Translate this instruction into detailed physical keyframes:\nInput: {instruction}\n{few_shot_text}"

    prompt = base_prompt_template.format(few_shot_text=few_shot_text, instruction=instruction)
    
    if previous_context:
        prompt += f"\n\n--- REVISION REQUEST ---\nThe user has provided feedback on a previous motion plan. Please read the history below and generate a REVISED motion plan based on their comments.\nHistory:\n{previous_context}\n\n"
        prompt += "Please generate the NEW revised keyframes based on the user's feedback.\n"
        
    prompt += "Please format your response exactly like the examples, starting with \"Reasoning:\" followed by \"Keyframes:\" as a numbered list.\n"
    
    response_text = agent._call_gemini(prompt)

    # Simple parsing logic for demonstration
    # In a production scenario, you might enforce structured JSON output from Gemini.
    keyframes = []
    reasoning = ""
    
    try:
        if "Reasoning:" in response_text and "Keyframes:" in response_text:
            parts = response_text.split("Keyframes:")
            reasoning = parts[0].replace("Reasoning:", "").strip()
            keyframes_block = parts[1].strip()
            
            for line in keyframes_block.split('\n'):
                line = line.strip()
                if line and line[0].isdigit() and '. ' in line:
                    keyframes.append(line.split('. ', 1)[1])
        else:
            reasoning = response_text
    except Exception as e:
         print(f"Error parsing CoT response: {e}")
         return None

    return EmotionCoTResult(
        emotion="extracted_emotion", # Placeholder, can use structure output
        target_object="extracted_object", # Placeholder
        object_properties="extracted_properties", # Placeholder
        keyframes=keyframes,
        raw_response=response_text
    )

