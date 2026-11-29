import os

FLAG_THRESHOLD = 0.4
BLOCK_THRESHOLD = 0.8

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
CLASSIFIER_TIMEOUT_S = float(os.getenv("CLASSIFIER_TIMEOUT_S", "3.0"))
CLASSIFIER_SKIP_ABOVE = float(os.getenv("CLASSIFIER_SKIP_ABOVE", "0.8"))
CLASSIFIER_MAX_CHARS = int(os.getenv("CLASSIFIER_MAX_CHARS", "4000"))

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CACHE_TTL_S = 3600
CACHE_VERSION = "v1"   # bump whenever change rules, weights, or thresholds