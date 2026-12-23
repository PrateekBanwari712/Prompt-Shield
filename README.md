# Prompt Shield

## Playground

Run the API and open the interactive playground:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`.

The playground supports:

- Prompt input screening across Regex, heuristics, LLM, and cache routes
- Model-output screening with redaction and system-prompt leak checks
- Cache namespace controls
- Verdict, score, latency, active detector reasons, cache/LLM flags, and raw JSON
- Keyboard shortcut: `Ctrl+Enter` / `Cmd+Enter`
