import os

from langchain_core.language_models.chat_models import BaseChatModel


def get_local_financial_llm() -> BaseChatModel:
    """Return a ChatOpenAI client pointing at a locally hosted vLLM server.

    Defaults to port 8001 so it does not collide with the FastAPI server on port 8000.
    """
    from langchain_openai import ChatOpenAI

    vllm_url = os.getenv("VLLM_API_BASE", "http://localhost:8001/v1")
    return ChatOpenAI(
        model="finance-llama3-8b-lora",
        api_key="EMPTY",
        base_url=vllm_url,
        max_tokens=4096,
        temperature=0.1,
    )
