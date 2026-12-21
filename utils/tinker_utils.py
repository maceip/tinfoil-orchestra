"""Tinker (Thinking Machines) backend that satisfies the utils.gemini_utils call surface.

The pipeline calls Gemini (or OpenAI) through
utils.gemini_utils.call_gemini_with_contents. This module answers the same call
signature on Tinker so the pipeline runs without Gemini credentials.

Routing: enabled when TINKER_API_KEY is set. If Gemini credentials are also present
(GEMINI_API_KEY, or VERTEX_AI_PROJECT + VERTEX_AI_LOCATION) only non-Gemini model
names are routed here; otherwise every call is routed here, which also covers the
agents that hard-code Gemini model names.

Environment:
  TINKER_API_KEY     required
  TINKER_MODEL       text model, default Qwen/Qwen3.5-397B-A17B:peft:262144
  TINKER_VL_MODEL    vision model for calls that carry images,
                     default nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-BF16:peft:262144
  TINKER_MAX_TOKENS  output cap, default 16384
"""
import os
import threading
import time
from typing import Any, Dict, List, Tuple

import tinker
from tinker.types import image_chunk as _image_chunk

DEFAULT_MODEL = "Qwen/Qwen3.5-397B-A17B:peft:262144"
DEFAULT_VL_MODEL = "nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-BF16:peft:262144"

_clients: Dict[str, Any] = {}
_lock = threading.Lock()
_warned = set()


def _gemini_available() -> bool:
    if os.getenv("GEMINI_API_KEY"):
        return True
    return bool(os.getenv("VERTEX_AI_PROJECT") and os.getenv("VERTEX_AI_LOCATION"))


def enabled(model_name: str) -> bool:
    """Route text and multimodal calls to Tinker.

    Every call that reaches utils.gemini_utils.call_gemini_with_contents goes to
    Tinker when TINKER_API_KEY is set, including the agents that hard-code Gemini
    model names. Image generation does not use that path:
    utils.gemini_utils.generate_image_with_gemini talks to the Gemini client
    directly, so figures still use Gemini.

    Set TINKER_TEXT=0 to send these calls back to Gemini.
    """
    if not os.getenv("TINKER_API_KEY"):
        return False
    return os.getenv("TINKER_TEXT", "1").lower() not in ("0", "false", "no")


def _client(model: str):
    with _lock:
        if model not in _clients:
            service = tinker.ServiceClient()
            _clients[model] = service.create_sampling_client(base_model=model).result()
        return _clients[model]


def _warn_once(key: str, message: str) -> None:
    if key not in _warned:
        _warned.add(key)
        print("  [tinker] " + message)


def _collect(part, texts: List[str], images: List[Tuple[bytes, str]]) -> None:
    if isinstance(part, str):
        texts.append(part)
        return
    text = getattr(part, "text", None)
    if text:
        texts.append(text)
    inline = getattr(part, "inline_data", None)
    if inline is not None and getattr(inline, "data", None):
        images.append((inline.data, getattr(inline, "mime_type", "image/png")))


def _split(contents) -> Tuple[str, List[Tuple[bytes, str]]]:
    texts: List[str] = []
    images: List[Tuple[bytes, str]] = []
    items = contents if isinstance(contents, (list, tuple)) else [contents]
    for item in items:
        parts = getattr(item, "parts", None)
        if parts:
            for p in parts:
                _collect(p, texts, images)
        else:
            _collect(item, texts, images)
    return "\n\n".join(t for t in texts if t), images


def _image_chunks(images):
    chunks = []
    for data, mime in images:
        lowered = str(mime).lower()
        if "png" in lowered:
            fmt = "png"
        elif "jp" in lowered:
            fmt = "jpeg"
        else:
            _warn_once("mime:" + lowered, "dropping image with unsupported mime type %s" % mime)
            continue
        chunks.append(_image_chunk.ImageChunk(data=data, format=fmt))
    return chunks


def _generate(system_instruction, user_text, images, temperature, max_tokens,
              max_retries, base_interval_sec) -> str:
    model = os.getenv("TINKER_VL_MODEL", DEFAULT_VL_MODEL) if images else os.getenv("TINKER_MODEL", DEFAULT_MODEL)
    client = _client(model)
    tokenizer = client.get_tokenizer()
    messages = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    messages.append({"role": "user", "content": user_text})
    try:
        rendered = tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        rendered = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    chunks = [tinker.EncodedTextChunk(tokens=tokenizer.encode(rendered))]
    chunks.extend(_image_chunks(images))
    prompt = tinker.ModelInput(chunks=chunks)
    params = tinker.SamplingParams(max_tokens=max_tokens, temperature=float(temperature))
    last = None
    for attempt in range(max_retries):
        try:
            response = client.sample(prompt=prompt, num_samples=1, sampling_params=params).result()
            sequence = response.sequences[0]
            tokens = getattr(sequence, "tokens", None)
            if tokens is None:
                tokens = list(sequence.tokens_np)
            try:
                # Strip chat control tokens such as <|im_end|>, which otherwise
                # end up inside the LaTeX or after the closing fence.
                return tokenizer.decode(tokens, skip_special_tokens=True)
            except TypeError:
                return tokenizer.decode(tokens)
        except Exception as exc:
            last = exc
            message = str(exc)
            print("  [tinker] call failed on attempt %d/%d: %s" % (attempt + 1, max_retries, message[:200]))
            if "400" in message or "maximum number of tokens" in message.lower():
                raise
            if attempt + 1 == max_retries:
                raise
            delay = base_interval_sec * (2 ** (attempt - 1)) if attempt > 0 else 0
            if delay:
                time.sleep(delay)
    raise last


def call_with_contents(contents, model_name, result_parsing_func, generation_configs=None,
                       check_parsed_response_not_none=True, max_retries=5, base_interval_sec=5):
    configs = dict(generation_configs or {})
    ignored = [k for k in ("tools", "response_modalities", "image_config", "candidate_count")
               if k in configs]
    if ignored:
        _warn_once("ignored:" + ",".join(sorted(ignored)),
                   "ignoring unsupported generation config keys: %s" % ", ".join(sorted(ignored)))
    system_instruction = configs.get("system_instruction")
    temperature = configs.get("temperature", 0.2)
    max_tokens = int(configs.get("max_output_tokens") or os.getenv("TINKER_MAX_TOKENS", "32768"))
    user_text, images = _split(contents)
    if not user_text.strip():
        raise ValueError("tinker backend received an empty prompt")
    raw = _generate(system_instruction, user_text, images, temperature, max_tokens,
                    max_retries, base_interval_sec)
    parsed = result_parsing_func(raw)
    if check_parsed_response_not_none:
        assert parsed is not None, "Parsed response is None, here is the raw response:\n%s" % raw
    return {"raw_response": raw, "parsed_response": parsed}
