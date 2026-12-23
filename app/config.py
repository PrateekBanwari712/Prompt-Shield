import os

FLAG_THRESHOLD = 0.4
BLOCK_THRESHOLD = 0.8

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_TIMEOUT_S = float(os.getenv("OLLAMA_TIMEOUT_S", "60"))
CLASSIFIER_TIMEOUT_S = float(os.getenv("CLASSIFIER_TIMEOUT_S", "3.0"))
CLASSIFIER_SKIP_ABOVE = float(os.getenv("CLASSIFIER_SKIP_ABOVE", "0.8"))
CLASSIFIER_MAX_CHARS = int(os.getenv("CLASSIFIER_MAX_CHARS", "4000"))
LOG_LLM_RAW_RESPONSE = os.getenv("LOG_LLM_RAW_RESPONSE", "1").lower() in {
	"1",
	"true",
	"yes",
}

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CACHE_TTL_S = 3600
CACHE_VERSION = "v4"   # bump whenever change rules, weights, or thresholds
EVAL_MODE = os.getenv("PROMPT_SHIELD_EVAL_MODE", "0").lower() in {"1", "true", "yes"}