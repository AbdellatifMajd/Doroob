from types import SimpleNamespace

import numpy as np
import pytest

from check_pipeline import CheckFailed, _rank_of, check_same_vector, s3_error

WRONG_REGION = (
    "<Error><Code>AuthorizationQueryParametersError</Code><Message>Error parsing the"
    " X-Amz-Credential parameter; the region 'us-east-1' is wrong; expecting 'eu-west-3'"
    "</Message></Error>"
)


def test_wrong_region_error_suggests_the_fix():
    response = SimpleNamespace(status_code=400, text=WRONG_REGION)

    message = s3_error(response, "us-east-1")

    assert "AuthorizationQueryParametersError" in message
    assert "expecting 'eu-west-3'" in message
    assert "AWS_DEFAULT_REGION" in message


def test_access_denied_error_is_reported_as_is():
    response = SimpleNamespace(status_code=403, text="<Error><Code>AccessDenied</Code></Error>")

    assert s3_error(response, "eu-west-3").startswith("S3 refuse l'URL signée : AccessDenied")


def test_rank_counts_ties_as_first():
    results = [(7, 0.99), (3, 0.99), (5, 0.40)]

    assert _rank_of(3, results) == 1
    assert _rank_of(5, results) == 3
    assert _rank_of(42, results) is None


class StoredVectors:
    """Index réduit à un vecteur enregistré par référence."""

    def __init__(self, vectors):
        self.vectors = vectors

    def stored_vector(self, reference_id):
        return np.asarray(self.vectors[reference_id], dtype=np.float32)


def test_same_vector_accepts_a_near_duplicate_ranked_first(capsys):
    engine = StoredVectors({7: [1.0, 0.0]})

    check_same_vector(engine, np.array([[0.99, 0.14]], dtype=np.float32), 7, rank=2)

    output = capsys.readouterr().out
    assert "similarité 0.9900" in output
    assert "rang 2" in output


def test_same_vector_detects_a_different_model_or_preprocessing():
    engine = StoredVectors({7: [1.0, 0.0]})

    with pytest.raises(CheckFailed, match="similarité 0.6000"):
        check_same_vector(engine, np.array([[0.6, 0.8]], dtype=np.float32), 7, rank=1)
