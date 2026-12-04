import os

# Tests never need a real secret or a live AI provider.
os.environ.setdefault("ALLOW_INSECURE_DEV_SECRET", "true")
os.environ["DEEPSEEK_API_KEY"] = ""
