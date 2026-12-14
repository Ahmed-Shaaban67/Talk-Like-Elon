"""Unscored GPU smoke test. Importing this module never starts inference."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", type=Path, required=True)
    args = parser.parse_args()
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel

    experiment = json.loads(
        (ROOT / "experiments/m3/experiment.json")
        .read_text(encoding="utf-8")
    )

    BASE_MODEL = experiment["training_model"]
    SYSTEM_PROMPT = experiment["system_prompt"]
    SEED = experiment["seed"]

    MAX_NEW_TOKENS = 256

    assert torch.cuda.is_available(), "CUDA is not available"

    torch.manual_seed(SEED)

    print("GPU:", torch.cuda.get_device_name(0))
    print("Base model:", BASE_MODEL)

    # Load the tokenizer delivered by M3
    print("\nLoading tokenizer...")

    tokenizer = AutoTokenizer.from_pretrained(
        str(args.adapter)
    )

    # Load the same 4-bit model used during training
    print("\nLoading base model...")

    base_model = AutoModelForCausalLM.from_pretrained(
        BASE_MODEL,
        device_map={"": 0},
        dtype="auto"
    )

    # Load the trained LoRA adapter
    print("\nLoading LoRA adapter...")

    model = PeftModel.from_pretrained(
        base_model,
        str(args.adapter),
        is_trainable=False
    )

    model.eval()

    print("Model and adapter loaded successfully!")


    def generate_answer(question):
        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": question
            }
        ]

        prompt = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True
        )

        inputs = tokenizer(
            prompt,
            return_tensors="pt",
            add_special_tokens=False
        ).to("cuda")

        torch.manual_seed(SEED)

        with torch.inference_mode():
            outputs = model.generate(
                **inputs,
                max_new_tokens=MAX_NEW_TOKENS,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id
            )

        generated_tokens = outputs[
            0, inputs["input_ids"].shape[1]:
        ]

        return tokenizer.decode(
            generated_tokens,
            skip_special_tokens=True
        ).strip()


    # Smoke test question — not a scored test case
    question = "Why is space exploration important?"

    print("\nQuestion:", question)

    # Base model without LoRA
    print("\n========== BASE MODEL ==========")

    with model.disable_adapter():
        base_answer = generate_answer(question)

    print(base_answer)

    # Fine-tuned model with LoRA
    print("\n======= FINE-TUNED MODEL =======")

    fine_tuned_answer = generate_answer(question)

    print(fine_tuned_answer)

    print("\n========== GPU MEMORY ==========")

    print(
        "Allocated:",
        round(torch.cuda.memory_allocated() / 1024**3, 2),
        "GB"
    )

    print(
        "Peak:",
        round(torch.cuda.max_memory_allocated() / 1024**3, 2),
        "GB"
    )

    print("\nSmoke test completed successfully!")


if __name__ == "__main__":
    main()
