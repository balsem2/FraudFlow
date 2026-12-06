import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from fraudflow.groq_chat import GroqAlertChat, GroqChatError, alert_context, chat_session_key


RECORD = {
    "id": "alert-123",
    "transaction_id": "alert-123",
    "customer": "private-customer-id",
    "merchant": "private-merchant-id",
    "amount": 900.0,
    "step": 144,
    "category": "es_travel",
    "risk_score": 0.9,
    "threshold": 0.45,
    "model_version": "xgb-v1",
    "alert": True,
    "investigation": {
        "status": "completed",
        "backend": "groq",
        "probable_cause": "montant inhabituel",
        "confidence": "modérée",
        "explanation": "Montant supérieur à l'historique disponible.",
        "recommendation": "Faire examiner la transaction.",
        "indicators": {
            "amount_ratio": 4.5,
            "new_category": True,
            "customer": "must-not-be-sent",
        },
    },
}


def provider_response(content):
    return {
        "choices": [{
            "finish_reason": "stop",
            "message": {"role": "assistant", "content": content},
        }]
    }


class Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self, limit):
        return json.dumps(self.payload).encode()[:limit]


class GroqAlertChatTests(unittest.TestCase):
    def test_sends_selected_alert_without_identifiers_or_tools(self):
        with patch("urllib.request.urlopen", return_value=Response(provider_response("Le ratio est élevé."))) as mocked:
            chat = GroqAlertChat("test-model", "gsk_test-key")
            answer = chat.reply(RECORD, [{"role": "user", "content": "Pourquoi cette alerte ?"}])

        request = mocked.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(answer, "Le ratio est élevé.")
        self.assertEqual(payload["model"], "test-model")
        self.assertNotIn("tools", payload)
        self.assertNotIn("tool_choice", payload)
        dossier = payload["messages"][0]["content"]
        self.assertIn('"risk_score": 0.9', dossier)
        self.assertIn("amount_ratio", dossier)
        self.assertNotIn("private-customer-id", dossier)
        self.assertNotIn("private-merchant-id", dossier)
        self.assertNotIn("must-not-be-sent", dossier)
        self.assertNotIn("gsk_test-key", request.data.decode())

    def test_chat_requires_a_completed_alert_investigation(self):
        pending = dict(RECORD, investigation=dict(RECORD["investigation"], status="pending"))
        with self.assertRaises(ValueError):
            alert_context(pending)
        with self.assertRaises(ValueError):
            alert_context(dict(RECORD, alert=False))

    def test_chat_session_key_is_stable_and_does_not_expose_transaction_id(self):
        key = chat_session_key(RECORD)
        self.assertEqual(key, chat_session_key(RECORD))
        self.assertNotIn(RECORD["transaction_id"], key)

    def test_rejects_oversized_prompt_before_calling_groq(self):
        with patch("urllib.request.urlopen") as mocked:
            chat = GroqAlertChat("test-model", "gsk_test-key")
            with self.assertRaises(ValueError):
                chat.reply(RECORD, [{"role": "user", "content": "x" * 1201}])
        mocked.assert_not_called()

    def test_provider_errors_are_reported_without_leaking_credentials(self):
        error = HTTPError(
            "https://api.groq.com",
            401,
            "private-key",
            {},
            io.BytesIO(b'{"error":{"message":"private-key"}}'),
        )
        with patch("urllib.request.urlopen", side_effect=error):
            chat = GroqAlertChat("test-model", "gsk_private-key")
            with self.assertRaises(GroqChatError) as caught:
                chat.reply(RECORD, [{"role": "user", "content": "Explique."}])
        self.assertNotIn("private-key", str(caught.exception))

    def test_requires_valid_groq_key_and_model(self):
        with self.assertRaises(ValueError):
            GroqAlertChat("test-model", "invalid-key")
        with self.assertRaises(ValueError):
            GroqAlertChat("", "gsk_test-key")

    def test_alert_context_contains_valid_json(self):
        context = json.loads(alert_context(RECORD))
        self.assertEqual(context["investigation"]["indicators"]["new_category"], True)
        self.assertNotIn("customer", context)


if __name__ == "__main__":
    unittest.main()
