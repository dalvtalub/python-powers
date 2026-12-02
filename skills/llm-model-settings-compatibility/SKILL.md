---
name: llm-model-settings-compatibility
description: Use when adding, copying, or changing an LLM model config or request settings (OpenAI, Anthropic, Gemini, or any provider SDK). Verify the target model family supports each parameter before you set it.
---

# LLM Model Settings Compatibility

Before adding or copying any model config, verify that the target model family supports each parameter.

Do not assume a setting that works for one model will work for another.

Check especially for:

- `temperature`
- `top_p`
- `presence_penalty`
- `frequency_penalty`
- `reasoning_effort` / thinking or effort settings
- `max_tokens` vs `max_completion_tokens`
- prompt caching or other provider-specific options

## Prefer

```python
# ✅ GOOD — confirm the model supports the setting first
ModelConfig(
    model="gpt-4.1",
    settings=ChatSettings(temperature=0),
)
```

```python
# ✅ GOOD — omit settings the model family does not support
ModelConfig(
    model="some-reasoning-model",
    settings=ChatSettings(max_tokens=256),
)
```

## Avoid

```python
# ❌ BAD — copied from another model without checking compatibility
ModelConfig(
    model="some-reasoning-model",
    settings=ChatSettings(temperature=0),
)
```

If compatibility is unclear, read the provider docs or the existing model configs in the codebase before editing.
