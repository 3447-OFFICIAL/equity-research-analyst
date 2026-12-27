"""QLoRA fine-tuning scaffold for Llama-3-8B-Instruct using HuggingFace PEFT and TRL.

Requires optional GPU dependencies:
    pip install transformers trl peft bitsandbytes datasets
"""


def train() -> None:
    output_dir = "./finance-llama3-8b-lora"
    print("QLoRA fine-tuning scaffold is optional and not wired into the core pipeline.")
    print(f"Configure dataset loading and Trainer before saving adapters to {output_dir}.")


if __name__ == "__main__":
    train()
