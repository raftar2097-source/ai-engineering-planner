from app.core.caching import FileSystemPlanCache, compute_cache_key, hash_pdf
from app.core.schemas import Complexity, Plan, PlanMetadata, Task


def make_plan(model="anthropic/claude-sonnet-4-5"):
    return Plan(
        metadata=PlanMetadata(
            pdf_sha256="abc123",
            pdf_filename="prd.pdf",
            model=model,
            prompt_versions={"extract_requirements": "1.0.0"},
        ),
        requirements=[],
        tasks=[Task(id="TASK-1", title="t", description="d", complexity=Complexity.S)],
    )


def test_cache_key_stable_for_same_inputs():
    key1 = compute_cache_key(b"pdf-bytes", "model-a", {"p1": "1.0.0"})
    key2 = compute_cache_key(b"pdf-bytes", "model-a", {"p1": "1.0.0"})
    assert key1 == key2


def test_cache_key_changes_with_different_pdf():
    key1 = compute_cache_key(b"pdf-bytes-1", "model-a", {"p1": "1.0.0"})
    key2 = compute_cache_key(b"pdf-bytes-2", "model-a", {"p1": "1.0.0"})
    assert key1 != key2


def test_cache_key_changes_with_different_model():
    key1 = compute_cache_key(b"same-pdf", "model-a", {"p1": "1.0.0"})
    key2 = compute_cache_key(b"same-pdf", "model-b", {"p1": "1.0.0"})
    assert key1 != key2


def test_cache_key_changes_when_prompt_version_bumps():
    key1 = compute_cache_key(b"same-pdf", "model-a", {"p1": "1.0.0"})
    key2 = compute_cache_key(b"same-pdf", "model-a", {"p1": "1.1.0"})
    assert key1 != key2


def test_filesystem_cache_roundtrip(tmp_path):
    cache = FileSystemPlanCache(tmp_path)
    key = "some-key"
    assert cache.get(key) is None

    plan = make_plan()
    cache.set(key, plan)

    loaded = cache.get(key)
    assert loaded is not None
    assert loaded.tasks[0].id == "TASK-1"


def test_hash_pdf_is_deterministic():
    assert hash_pdf(b"content") == hash_pdf(b"content")
    assert hash_pdf(b"content-a") != hash_pdf(b"content-b")
