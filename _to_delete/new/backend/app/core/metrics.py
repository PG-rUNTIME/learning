"""Prometheus metrics, exposed at /metrics."""

from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram("http_request_seconds", "HTTP request latency", ["method", "route"])
LLM_CALLS = Counter("llm_calls_total", "AI model calls", ["role", "model", "outcome"])
LLM_LATENCY = Histogram("llm_call_seconds", "AI model latency", ["role", "model"],
                        buckets=(0.25, 0.5, 1, 2, 4, 8, 15, 30, 60))
LLM_TOKENS = Counter("llm_tokens_total", "AI model tokens", ["model", "kind"])
QUIZ_ANSWERS = Counter("quiz_answers_total", "Quiz answers", ["channel", "correct"])
WHATSAPP_MESSAGES = Counter("whatsapp_messages_total", "WhatsApp messages", ["direction", "kind"])
OTP_SENT = Counter("otp_sent_total", "One-time codes sent", ["provider", "outcome"])
