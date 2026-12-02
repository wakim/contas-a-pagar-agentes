"""P0-8: init_graph com lock e cache de modelos limitado (LRU)."""

import threading

from app.graph import runner
from app.llm import client


def test_concurrent_init_graph_returns_same_instance():
    runner.close_graph()
    results: list[int] = []
    barrier = threading.Barrier(8)

    def worker() -> None:
        barrier.wait(timeout=10)
        runner.init_graph()
        results.append(id(runner.graph))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert len(results) == 8
    assert len(set(results)) == 1
    assert runner.pool is not None


def test_model_cache_is_bounded():
    client._chat_models.clear()
    try:
        for index in range(client.MAX_CACHED_MODELS):
            client._cache_put(f"s{index}", object())
        assert len(client._chat_models) == client.MAX_CACHED_MODELS

        client._cache_put("extra", object())
        assert len(client._chat_models) == client.MAX_CACHED_MODELS
        assert "s0" not in client._chat_models  # o mais antigo saiu
        assert "extra" in client._chat_models
    finally:
        client._chat_models.clear()


def test_model_cache_get_refreshes_lru_order():
    client._chat_models.clear()
    try:
        for index in range(client.MAX_CACHED_MODELS):
            client._cache_put(f"s{index}", object())

        client._cache_get("s0")  # s0 passa a ser o mais recente
        client._cache_put("extra", object())

        assert "s0" in client._chat_models
        assert "s1" not in client._chat_models  # agora o mais antigo
    finally:
        client._chat_models.clear()
