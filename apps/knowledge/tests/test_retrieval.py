"""Retrieval tests: filters before scoring, isolation, versions, BM25 and vector modes. Owner: M1."""
import datetime as dt

from django.contrib.auth import get_user_model

from apps.knowledge.retrieval import build_query, retrieve, stem, visible_documents


def keys(docs):
    return {(d.doc_key, d.version) for d in docs}


def test_retrieval_filters(kb):
    """Scenario 16: only the policy version in force (2026.2) is used; 2025.3 is never scored."""
    rohan = kb.user["rohan"]
    visible = keys(visible_documents(rohan))
    assert ("meridian-procurement-policy", "2026.2") in visible
    assert ("meridian-procurement-policy", "2025.3") not in visible
    # On 15 March 2026 the older version was the one in force
    march = keys(visible_documents(rohan, as_of=dt.date(2026, 3, 15)))
    assert ("meridian-procurement-policy", "2025.3") in march
    assert ("meridian-procurement-policy", "2026.2") not in march

    result = retrieve(rohan, "Who needs to approve an order of INR 15 lakh?")
    assert result.mode == "bm25"
    top = result.chunks[0].chunk
    assert (top.document.version, top.section) == ("2026.2", "Approval matrix")
    assert all(sc.chunk.document.version != "2025.3" for sc in result.chunks)


def test_doc_type_filter(kb):
    docs = visible_documents(kb.user["rohan"], filters={"docType": "CONTRACT"})
    assert keys(docs) == {("trade-terms-meridian", "2026.1")}


def test_org_filter(kb):
    """Scenario 18: Meridian and Zenith users each retrieve only their own trade terms."""
    meridian = retrieve(kb.user["rohan"], "What are our payment terms?")
    zenith = retrieve(kb.user["anand"], "What are our payment terms?")
    assert meridian.chunks[0].chunk.document.doc_key == "trade-terms-meridian"
    assert "Net 30" in meridian.chunks[0].chunk.text
    assert zenith.chunks[0].chunk.document.doc_key == "trade-terms-zenith"
    assert "Net 45" in zenith.chunks[0].chunk.text
    assert all(sc.chunk.document.doc_key != "trade-terms-zenith" for sc in meridian.chunks)
    assert all(sc.chunk.document.organization_id in (None, kb.org["ZT-00207"].pk) for sc in zenith.chunks)
    # Zenith users never see Meridian's procurement policy either
    assert "meridian-procurement-policy" not in {d.doc_key for d in visible_documents(kb.user["anand"])}


def test_staff_only_hidden(kb):
    """The credit-limit procedure (STAFF) never reaches a company user, not even a company admin."""
    for key in ("rohan", "admin", "kavita", "anand"):
        assert "credit-limit-review" not in {d.doc_key for d in visible_documents(kb.user[key])}
    result = retrieve(kb.user["admin"], "How are credit limits reviewed and approved?")
    assert all(sc.chunk.document.doc_key != "credit-limit-review" for sc in result.chunks)
    staff = get_user_model().objects.create_superuser(email="ops@procurehub.example", password="Strong@2026")
    assert "credit-limit-review" in {d.doc_key for d in visible_documents(staff)}


def test_audience_filter(kb):
    """The procurement policy is for buyers, approvers and managers; finance users do not retrieve it."""
    assert "meridian-procurement-policy" not in {d.doc_key for d in visible_documents(kb.user["neeraj"])}
    assert "meridian-procurement-policy" in {d.doc_key for d in visible_documents(kb.user["kavita"])}


def test_follow_up_query_expansion():
    history = ["Who needs to approve an order of INR 15 lakh?"]
    assert build_query("and for orders above 25 lakh?", history).startswith("Who needs to approve")
    long_q = "What happens to an invoice when the unit price is higher than the purchase order price?"
    assert build_query(long_q, history) == long_q
    assert build_query("and above 25 lakh?", []) == "and above 25 lakh?"
    assert build_query("What are our payment terms?", ["Can we pay by letter of credit?"]) == "What are our payment terms?"


def test_previous_question_does_not_dilute_a_new_one(kb):
    """Regression: a new standalone question after an unanswered one is answered on its own."""
    result = retrieve(kb.user["rohan"], "What are our payment terms?", history=["Can we pay by letter of credit?"])
    assert result.query == "What are our payment terms?"
    assert result.chunks[0].chunk.document.doc_key == "trade-terms-meridian"


def test_follow_up_without_cue_uses_history_when_needed(kb):
    result = retrieve(kb.user["rohan"], "Who signs above 25 lakh?", history=["Who needs to approve an order of INR 15 lakh?"])
    assert result.chunks and result.chunks[0].chunk.section == "Approval matrix"


def test_stemmer():
    assert {stem(w) for w in ("approve", "approved", "approval", "approver", "approvers")} == {"approv"}
    assert stem("terms") == stem("term")


def test_vector_mode(kb_vectors):
    result = retrieve(kb_vectors.user["rohan"], "What are the payment terms and when is payment due?")
    assert result.mode == "vector"
    assert result.chunks[0].chunk.document.doc_key == "trade-terms-meridian"
    assert 0 < result.best_score <= 1


def test_vector_mode_falls_back_to_bm25_when_model_changes(kb_vectors, settings):
    settings.AI = {**settings.AI, "EMBED_MODEL": "another-model"}
    assert retrieve(kb_vectors.user["rohan"], "What are our payment terms?").mode == "bm25"
