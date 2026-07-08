


from agentos_sdk.prompt_registry.prompt_management import PromptRegistry

PROJECT_ID = "us-gcp-ame-con-3d2-npd-1"
LOCATION = "us-central1"


def registry() -> PromptRegistry:
    return PromptRegistry(project_id=PROJECT_ID, location=LOCATION)


bq_prompt= registry().get_prompt("7719750578330402816")

print(bq_prompt.prompt_id, bq_prompt.version_id, bq_prompt.prompt_name, bq_prompt.model_name, bq_prompt.system_instruction)
