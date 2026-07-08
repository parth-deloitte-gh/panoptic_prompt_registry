from dotenv import load_dotenv
import os

from agentos_sdk.prompt_registry.prompt_management import PromptRegistry

load_dotenv("../../.env")

project = os.getenv("GCP_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")

registry = PromptRegistry(project_id=project, location=location)
items = registry.list_prompts()

print(f"PROJECT={project} LOCATION={location} TOTAL_PROMPTS={len(items)}")
print("prompt_id | version | prompt_name")
print("-" * 120)

for item in items[:20]:
    prompt_id = item.get("prompt_id", "")
    prompt_name = item.get("prompt_name", "")
    version = registry.get_prompt(prompt_id).version_id if prompt_id else ""
    print(f"{prompt_id} | {version} | {prompt_name}")
