import pytest

from app.prompts.schema import PromptRegistry, registry


def test_default_registry_loads_all_expected_prompts():
    ids = {p.id for p in registry.all()}
    assert ids == {"extract_requirements", "generate_tasks", "generate_agent_prompt"}


def test_every_prompt_has_a_version():
    for prompt in registry.all():
        assert prompt.version, f"{prompt.id} is missing a version"


def test_render_raises_on_missing_variable():
    prompt = registry.get("extract_requirements")
    with pytest.raises(ValueError):
        prompt.render()  # missing required prd_text


def test_versions_map_used_for_cache_key():
    versions = registry.versions()
    assert versions["extract_requirements"] == "1.0.0"


def test_registry_rejects_duplicate_prompt_ids(tmp_path):
    (tmp_path / "a.yaml").write_text(
        "id: dup\nversion: '1.0.0'\ndescription: x\ntemplate: 'hi'\noutput_schema: RequirementList\n"
    )
    (tmp_path / "b.yaml").write_text(
        "id: dup\nversion: '1.0.0'\ndescription: x\ntemplate: 'hi'\noutput_schema: RequirementList\n"
    )
    with pytest.raises(ValueError):
        PromptRegistry(tmp_path)
