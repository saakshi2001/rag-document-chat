"""Chunking, retrieval, prompt and cache behaviour that the accuracy figure depends on."""
import numpy as np
import pytest

from backend.app import cache, citations, db, llm, models, rag, retrieval


def upload(client, headers, name, text):
    response = client.post("/upload", files={"file": (name, text.encode())}, headers=headers)
    assert response.status_code == 200
    return response.json()["document_id"]


class TestChunking:
    def test_chunks_fit_the_embedding_model(self):
        text = " ".join(f"Sentence number {i} describes a pump, a valve and a sensor." for i in range(200))
        chunks = rag.chunk_document(text)
        assert len(chunks) > 1
        for chunk in chunks:
            tokens = rag._embedder.tokenizer(rag.with_title("pump_manual.txt", chunk.content))["input_ids"]
            assert len(tokens) <= rag._embedder.max_seq_length

    def test_no_sentence_is_lost_and_neighbours_overlap(self):
        sentences = [f"Fact {i} is recorded here." for i in range(100)]
        chunks = rag.chunk_document(" ".join(sentences))
        joined = " ".join(chunk.content for chunk in chunks)
        assert all(sentence in joined for sentence in sentences)
        last_sentence = chunks[0].content.split(". ")[-1]
        assert last_sentence in chunks[1].content

    def test_text_without_punctuation_is_still_split(self):
        chunks = rag.chunk_document("word " * 1000)
        assert all(len(chunk.content.split()) <= rag.CHUNK_WORDS for chunk in chunks)

    def test_page_numbers(self):
        page = "This page talks about topic {}. " * 30
        chunks = rag.chunk_document(rag.PAGE_BREAK.join([page.replace("{}", "one"), page.replace("{}", "two")]))
        assert chunks[0].page == 1 and chunks[-1].page == 2
        assert rag.chunk_document("Plain text.")[0].page is None


class TestRetrieval:
    def test_exact_code_is_found_by_keyword(self, client, auth_headers):
        filler = [f"E{n}: general notice about part {n}." for n in range(200, 240)]
        for i, line in enumerate(filler):
            upload(client, auth_headers, f"note{i}.txt", line)
        upload(client, auth_headers, "codes.txt", "E133: brake test failed.")
        body = client.post("/query", json={"query": "What does E133 mean?"}, headers=auth_headers).json()
        assert "codes.txt" in {source["filename"] for source in body["sources"]}

    def test_other_users_documents_do_not_crowd_out_results(self, client, auth_headers, test_db):
        """The old shared index searched everyone's chunks first and filtered afterwards."""
        upload(client, auth_headers, "mine.txt", "My only document is about sailing.")
        other = client.post("/signup", json={"email": "other@example.com", "password": "OtherPass123"}).json()
        other_headers = {"Authorization": f"Bearer {other['access_token']}"}
        for i in range(30):
            upload(client, other_headers, f"theirs{i}.txt", "Sailing sailing sailing.")
        body = client.post("/query", json={"query": "sailing"}, headers=auth_headers).json()
        assert [source["filename"] for source in body["sources"]] == ["mine.txt"]

    def test_postgres_search_uses_a_typed_vector_parameter(self, monkeypatch):
        """A bare list is sent as ARRAY[...], which pgvector's operators reject."""
        from sqlalchemy.dialects import postgresql

        distance = models.DocumentChunk.embedding.cosine_distance(np.zeros(384, dtype=np.float32))
        compiled = distance.compile(dialect=postgresql.dialect())
        assert "<=>" in str(compiled)
        assert type(list(compiled.binds.values())[0].type).__name__.upper() == "VECTOR"


class TestAnswers:
    def test_context_names_each_document(self):
        chunks = [retrieval.RetrievedChunk(1, 1, "a.pdf", "Alpha.", page=3), retrieval.RetrievedChunk(2, 2, "b.txt", "Beta.")]
        assert llm.build_context(chunks) == "--- a.pdf, page 3 ---\nAlpha.\n\n--- b.txt ---\nBeta."

    @pytest.mark.parametrize("answer,answered", [("Paris [1].", True), (llm.NOT_FOUND, False)])
    def test_answered_flag(self, client, auth_headers, monkeypatch, answer, answered):
        upload(client, auth_headers, "facts.txt", "Paris is the capital of France.")
        monkeypatch.setattr("backend.app.llm.generate_answer", lambda query, context: answer)
        body = client.post("/query", json={"query": "capital?"}, headers=auth_headers).json()
        assert body["answered"] is answered

    def test_failed_llm_call_is_reported_and_not_cached(self, client, auth_headers, monkeypatch, mock_cache):
        monkeypatch.setenv("LLM_BASE_URL", "http://localhost:1/v1")
        monkeypatch.setattr("backend.app.llm.generate_answer", lambda query, context: None)
        upload(client, auth_headers, "facts.txt", "Paris is the capital of France.")
        body = client.post("/query", json={"query": "capital?"}, headers=auth_headers).json()
        assert "The LLM could not answer" in body["answer"]
        assert body["answered"] is False
        assert mock_cache == {}

    def test_provider_selection(self, monkeypatch):
        monkeypatch.delenv("LLM_BASE_URL")
        assert llm.get_config().base_url == llm.DEFAULT_BASE_URL
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        assert "openai.com" in llm.get_config().base_url
        monkeypatch.setenv("LLM_BASE_URL", "http://localhost:9/v1")
        assert llm.get_config().base_url == "http://localhost:9/v1"


class FakeRedis:
    def __init__(self, keys):
        self.data = dict.fromkeys(keys)

    def scan_iter(self, match):
        return [key for key in self.data if key.startswith(match.rstrip("*"))]

    def delete(self, *keys):
        for key in keys:
            del self.data[key]


def test_changing_documents_clears_only_that_users_cache(client, auth_headers, monkeypatch):
    fake = FakeRedis(["query:1:all:x", "query:1:4:y", "query:12:all:z"])
    monkeypatch.setattr(cache, "get_redis", lambda: fake)
    doc_id = upload(client, auth_headers, "a.txt", "Some text.")
    assert list(fake.data) == ["query:12:all:z"]
    fake.data["query:1:all:x"] = None
    client.delete(f"/documents/{doc_id}", headers=auth_headers)
    assert list(fake.data) == ["query:12:all:z"]


def test_older_database_gains_the_page_column(test_db):
    from sqlalchemy import inspect, text

    with db.engine.begin() as conn:
        conn.execute(text("DROP TABLE document_chunks"))
        conn.execute(text("CREATE TABLE document_chunks (id INTEGER PRIMARY KEY, document_id INTEGER, content TEXT)"))
    db.add_missing_columns()
    db.add_missing_columns()
    assert "page" in {column["name"] for column in inspect(db.engine).get_columns("document_chunks")}


class TestCitations:
    CHUNKS = [
        retrieval.RetrievedChunk(1, 1, "hr220_manual.txt", "Maximum payload is 6 kg. Reach is 920 mm."),
        retrieval.RetrievedChunk(2, 2, "hr340_manual.txt", "Maximum payload is 14 kg. Reach is 1,350 mm."),
    ]

    def test_each_sentence_cites_the_passage_with_its_figures(self):
        answer = "The HR-220 has a reach of 920 mm. The HR-340 has a reach of 1350 mm."
        assert citations.add_citations(answer, self.CHUNKS) == (
            "The HR-220 has a reach of 920 mm [1]. The HR-340 has a reach of 1350 mm [2].")

    def test_sibling_documents_are_told_apart_by_title_and_number_words(self):
        chunks = [
            retrieval.RetrievedChunk(1, 1, "hr340_manual.txt", "Calibration takes about eleven minutes."),
            retrieval.RetrievedChunk(2, 2, "hr220_manual.txt", "Calibration takes about seven minutes."),
        ]
        answer = "Calibration for the HR-220 takes about 7 minutes. Calibration for the HR-340 takes about eleven minutes."
        cited = citations.add_citations(answer, chunks)
        assert "7 minutes [2]" in cited and "eleven minutes [1]" in cited

    def test_unsupported_sentence_gets_no_citation(self):
        answer = "Canberra became the capital of Australia in 1913."
        assert citations.add_citations(answer, self.CHUNKS) == answer

    def test_split_decimal_is_repaired_only_when_a_passage_has_it(self):
        chunks = [retrieval.RetrievedChunk(1, 1, "sla.txt", "Availability of 97.5 percent.")]
        assert citations.repair_decimals("It is 97. 5 percent.", chunks) == "It is 97.5 percent."
        assert citations.repair_decimals("Opened in 2024. 5 people came.", chunks) == "Opened in 2024. 5 people came."

    def test_numbers_invented_by_the_model_are_dropped(self):
        assert "[9]" not in citations.add_citations("Payload is 6 kg [9].", self.CHUNKS)
