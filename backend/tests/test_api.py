from backend.app import models


class TestAuth:
    def test_signup_success(self, client, test_user_data):
        response = client.post("/signup", json=test_user_data)
        assert response.status_code == 200
        body = response.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"

    def test_signup_duplicate_email(self, client, test_user_data):
        client.post("/signup", json=test_user_data)
        response = client.post("/signup", json=test_user_data)
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"]

    def test_signup_invalid_password_too_short(self, client):
        response = client.post(
            "/signup",
            json={"email": "test@example.com", "password": "weak"},
        )
        assert response.status_code == 422

    def test_signup_invalid_password_missing_uppercase(self, client):
        response = client.post(
            "/signup",
            json={"email": "test@example.com", "password": "password123"},
        )
        assert response.status_code == 422

    def test_signup_invalid_password_missing_digit(self, client):
        response = client.post(
            "/signup",
            json={"email": "test@example.com", "password": "PasswordOnly"},
        )
        assert response.status_code == 422

    def test_signup_invalid_email(self, client):
        response = client.post(
            "/signup",
            json={"email": "notanemail", "password": "ValidPassword123"},
        )
        assert response.status_code == 422

    def test_login_success(self, client, test_user_data):
        client.post("/signup", json=test_user_data)
        response = client.post(
            "/login",
            data={
                "username": test_user_data["email"],
                "password": test_user_data["password"],
            },
        )
        assert response.status_code == 200
        assert "access_token" in response.json()

    def test_login_invalid_credentials(self, client, test_user_data):
        client.post("/signup", json=test_user_data)
        response = client.post(
            "/login",
            data={
                "username": test_user_data["email"],
                "password": "WrongPassword123",
            },
        )
        assert response.status_code == 401
        assert "Invalid credentials" in response.json()["detail"]

    def test_login_nonexistent_user(self, client):
        response = client.post(
            "/login",
            data={"username": "nouser@example.com", "password": "AnyPassword123"},
        )
        assert response.status_code == 401


class TestUpload:
    def test_upload_without_auth(self, client):
        response = client.post("/upload", files={"file": ("test.pdf", b"content")})
        assert response.status_code == 401

    def test_upload_with_invalid_token(self, client):
        headers = {"Authorization": "Bearer invalid-token"}
        response = client.post(
            "/upload",
            files={"file": ("test.pdf", b"content")},
            headers=headers,
        )
        assert response.status_code == 401

    def test_upload_pdf_success(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(
            "backend.app.rag.extract_text_from_pdf",
            lambda path: "PDF content about machine learning and retrieval.",
        )
        response = client.post(
            "/upload",
            files={"file": ("notes.pdf", b"%PDF-1.4\nfake pdf content")},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert "document_id" in response.json()

    def test_upload_txt_success(self, client, auth_headers):
        content = b"The capital of France is Paris. Paris is known for the Eiffel Tower."
        response = client.post(
            "/upload",
            files={"file": ("facts.txt", content)},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert isinstance(response.json()["document_id"], int)

    def test_upload_invalid_file_type(self, client, auth_headers):
        response = client.post(
            "/upload",
            files={"file": ("test.doc", b"content")},
            headers=auth_headers,
        )
        assert response.status_code == 400
        assert "Only PDF and TXT files allowed" in response.json()["detail"]

    def test_upload_stores_an_embedding_for_each_chunk(self, client, auth_headers, test_db):
        response = client.post(
            "/upload",
            files={"file": ("notes.txt", b"alpha beta gamma delta epsilon")},
            headers=auth_headers,
        )
        assert response.status_code == 200
        chunks = test_db().query(models.DocumentChunk).all()
        assert len(chunks) == response.json()["chunk_count"] == 1
        assert len(chunks[0].embedding) == 384


class TestDocuments:
    def test_list_documents_without_auth(self, client):
        response = client.get("/documents")
        assert response.status_code == 401

    def test_list_documents_with_invalid_token(self, client):
        headers = {"Authorization": "Bearer not-a-valid-jwt"}
        response = client.get("/documents", headers=headers)
        assert response.status_code == 401

    def test_list_documents_empty(self, client, auth_headers):
        response = client.get("/documents", headers=auth_headers)
        assert response.status_code == 200
        assert response.json() == []

    def test_list_documents_after_upload(self, client, auth_headers):
        client.post(
            "/upload",
            files={"file": ("report.txt", b"Quarterly revenue increased.")},
            headers=auth_headers,
        )
        response = client.get("/documents", headers=auth_headers)
        assert response.status_code == 200
        docs = response.json()
        assert len(docs) == 1
        assert docs[0]["filename"] == "report.txt"
        assert "id" in docs[0]
        assert "created_at" in docs[0]

    def test_list_documents_user_isolation(self, client, test_user_data):
        first = client.post("/signup", json=test_user_data)
        first_headers = {"Authorization": f"Bearer {first.json()['access_token']}"}
        client.post(
            "/upload",
            files={"file": ("private.txt", b"User one private data.")},
            headers=first_headers,
        )

        second = client.post(
            "/signup",
            json={"email": "other@example.com", "password": "OtherPass123"},
        )
        second_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}

        response = client.get("/documents", headers=second_headers)
        assert response.status_code == 200
        assert response.json() == []


class TestQuery:
    def test_query_without_auth(self, client):
        response = client.post("/query", json={"query": "What is test?"})
        assert response.status_code == 401

    def test_query_with_invalid_token(self, client):
        headers = {"Authorization": "Bearer invalid-token"}
        response = client.post(
            "/query",
            json={"query": "What is this?"},
            headers=headers,
        )
        assert response.status_code == 401

    def test_query_with_auth_no_documents(self, client, auth_headers):
        response = client.post(
            "/query",
            json={"query": "What is this?"},
            headers=auth_headers,
        )
        assert response.status_code == 400
        assert "No documents indexed yet" in response.json()["detail"]

    def test_query_empty_query(self, client, auth_headers):
        response = client.post(
            "/query",
            json={"query": ""},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_query_whitespace_only(self, client, auth_headers):
        response = client.post(
            "/query",
            json={"query": "   "},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_query_too_long(self, client, auth_headers):
        response = client.post(
            "/query",
            json={"query": "x" * 2001},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_query_success_without_openai(self, client, auth_headers):
        client.post(
            "/upload",
            files={
                "file": (
                    "facts.txt",
                    b"The capital of France is Paris. Paris has the Eiffel Tower.",
                )
            },
            headers=auth_headers,
        )
        response = client.post(
            "/query",
            json={"query": "What is the capital of France?"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert "answer" in body
        assert "LLM is not configured" in body["answer"]
        assert len(body["sources"]) >= 1
        assert body["sources"][0]["filename"] == "facts.txt"

    def test_query_with_document_id_filter(self, client, auth_headers):
        upload_one = client.post(
            "/upload",
            files={"file": ("one.txt", b"Document one mentions apples.")},
            headers=auth_headers,
        )
        doc_one_id = upload_one.json()["document_id"]
        client.post(
            "/upload",
            files={"file": ("two.txt", b"Document two mentions oranges.")},
            headers=auth_headers,
        )

        response = client.post(
            "/query",
            json={"query": "apples", "document_id": doc_one_id},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert "answer" in response.json()

    def test_query_with_multiple_document_ids(self, client, auth_headers):
        upload_one = client.post(
            "/upload",
            files={"file": ("alpha.txt", b"Alpha document about cats.")},
            headers=auth_headers,
        )
        doc_one_id = upload_one.json()["document_id"]
        upload_two = client.post(
            "/upload",
            files={"file": ("beta.txt", b"Beta document about dogs.")},
            headers=auth_headers,
        )
        doc_two_id = upload_two.json()["document_id"]
        client.post(
            "/upload",
            files={"file": ("gamma.txt", b"Gamma document about birds.")},
            headers=auth_headers,
        )

        response = client.post(
            "/query",
            json={"query": "cats and dogs", "document_ids": [doc_one_id, doc_two_id]},
            headers=auth_headers,
        )
        assert response.status_code == 200
        filenames = {source["filename"] for source in response.json()["sources"]}
        assert "gamma.txt" not in filenames

    def test_query_cache_hit(self, client, auth_headers, mock_cache):
        client.post(
            "/upload",
            files={"file": ("cached.txt", b"Cached document content.")},
            headers=auth_headers,
        )

        import hashlib

        query_text = "What is cached?"
        cache_key = (
            f"query:1:all:{hashlib.sha256(query_text.encode()).hexdigest()}"
        )
        mock_cache[cache_key] = {
            "answer": "Cached answer",
            "sources": [
                {
                    "chunk_id": 1,
                    "document_id": 1,
                    "filename": "cached.txt",
                    "excerpt": "Cached document content.",
                    "score": 0.1,
                }
            ],
        }

        response = client.post(
            "/query",
            json={"query": query_text},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.json()["answer"] == "Cached answer"
        assert response.json()["sources"][0]["filename"] == "cached.txt"

    def test_query_openai_success(self, client, auth_headers, monkeypatch):
        client.post(
            "/upload",
            files={"file": ("facts.txt", b"Paris is the capital of France.")},
            headers=auth_headers,
        )

        def fake_generate(query, context):
            return "Paris is the capital."

        monkeypatch.setattr("backend.app.llm.generate_answer", fake_generate)

        response = client.post(
            "/query",
            json={"query": "What is the capital of France?"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.json()["answer"] == "Paris is the capital [1]."
        assert len(response.json()["sources"]) >= 1


class TestHealth:
    def test_health_endpoint(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] in {"healthy", "unhealthy"}
        assert "database" in body
        assert "redis" in body


class TestDeleteDocument:
    def test_delete_document_success(self, client, auth_headers):
        upload = client.post(
            "/upload",
            files={"file": ("remove-me.txt", b"Temporary content.")},
            headers=auth_headers,
        )
        doc_id = upload.json()["document_id"]
        response = client.delete(f"/documents/{doc_id}", headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["status"] == "deleted"

        docs = client.get("/documents", headers=auth_headers).json()
        assert all(doc["id"] != doc_id for doc in docs)

    def test_delete_document_not_found(self, client, auth_headers):
        response = client.delete("/documents/99999", headers=auth_headers)
        assert response.status_code == 404

    def test_delete_document_without_auth(self, client):
        response = client.delete("/documents/1")
        assert response.status_code == 401
