"""Общие настройки тестов для учебной модели без сети"""
import os

os.environ["LLM_MODE"] = "fake"
os.environ["PROMPT_VERSION"] = "v2"