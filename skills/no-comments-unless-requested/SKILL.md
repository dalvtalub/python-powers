---
name: no-comments-unless-requested
description: Use when writing or editing any code, tests, or scripts. Add no new comments or docstrings unless the user asks; never narrate the code or explain the change in the file.
---

# No Comments Unless Requested

Do not add comments to code unless the user explicitly asks for them.

## Rule

- Write no new comments or docstrings by default, in any language, in application code, tests, and scripts.
- Never narrate the code: no "# get the data", no "# loop over items", no "# return result".
- Never explain the change itself: no "# added for TICKET-123", no "# was buggy before", no "# new logic".
- Do not add section banners, TODO markers, or type restatements the signature already carries.
- Keep existing comments intact. Update a comment only when the code it describes changes and the comment would
  otherwise become wrong.
- If something needs explanation, put it in the chat response, not in the file.
- If the code is hard to follow without a comment, simplify the code or improve the naming instead.

## When Comments Are Allowed

Only when the user asks for them, or when the file already relies on them as a contract, for example:

- prompt text, config files, or generated files where comments are part of the format
- a non-obvious external constraint that cannot be expressed in code (upstream API bug, protocol quirk, required
  ordering)

## Examples

```python
# ❌ BAD — restates the code, explains the edit
def build_payload(chat: Chat) -> Payload:
    # Convert the chat into a payload
    messages = [m.text for m in chat.messages]  # collect message texts
    # NEW: skip empty messages
    return Payload(messages=[m for m in messages if m])


# ✅ GOOD — no comments, clear names
def build_payload(chat: Chat) -> Payload:
    texts = [message.text for message in chat.messages if message.text]
    return Payload(messages=texts)


# ✅ GOOD — real external constraint, kept short
def fetch_rows(client: SheetsClient) -> list[Row]:
    # The Sheets API rejects batches larger than 100 rows.
    return client.batch_get(limit=100)
```
