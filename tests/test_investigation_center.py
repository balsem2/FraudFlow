from unittest.mock import patch

from streamlit.testing.v1 import AppTest


SCRIPT = "from fraudflow.investigation_ui import render_investigation_center; render_investigation_center()"


def run_center(records=None, error=None):
    with patch.dict('os.environ', {'FRAUDFLOW_BACKEND': 'aws'}), patch(
        'fraudflow.investigation_ui.investigation_history'
    ) as history:
        history.return_value.recent.return_value = records or []
        history.return_value.recent.side_effect = error
        app = AppTest.from_string(SCRIPT).run()
        assert not app.exception
        return app


def test_completed_investigation_is_displayed():
    app = run_center([dict(transaction_id='alert-1', alert=True, risk_score=.9,
                           threshold=.5, amount=200, investigation=dict(
                               status='completed', probable_cause='Montant inhabituel',
                               explanation='Analyse terminée', recommendation='Examiner',
                               confidence='moyenne', backend='groq'))])
    assert app.selectbox[0].value == 'alert-1'
    assert any('Montant inhabituel' in item.value for item in app.markdown)
    assert app.text[0].value == 'Analyse terminée'


def test_pending_investigation_is_displayed():
    app = run_center([dict(transaction_id='pending-1', alert=True,
                           investigation_status='pending')])
    assert 'en attente' in app.info[0].value


def test_empty_history_is_distinct_from_connection_failure():
    app = run_center([dict(transaction_id='normal-1', alert=False)])
    assert 'Aucune alerte' in app.info[0].value
    app = run_center(error=RuntimeError('unavailable'))
    assert 'Impossible de charger' in app.error[0].value
