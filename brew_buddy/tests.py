import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import Client, RequestFactory, TestCase
from django.urls import reverse

from . import views
from .baseline import ask_baseline, build_baseline_prompt
from .improved import ask_improved, classify_query
from .kb_loader import load_kb_entries, validate_kb_entry
from .llm_service import generate_response, is_api_configured
from .retrieval import retrieve_top_k


class KBLoaderTests(TestCase):
    def test_load_default_kb_entries(self):
        entries = load_kb_entries()
        self.assertGreaterEqual(len(entries), 15)
        ids = [entry['id'] for entry in entries]
        self.assertEqual(len(ids), len(set(ids)))

    def test_validate_kb_entry_rejects_missing_field(self):
        with self.assertRaises(ValueError):
            validate_kb_entry({'id': 'x', 'title': 't', 'category': 'c'})

    def test_load_kb_entries_rejects_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            sample = {
                'id': 'dup-id',
                'title': 'Sample',
                'category': 'general',
                'keywords': ['sample'],
                'content': 'Sample content.',
            }
            (Path(tmpdir) / 'a.json').write_text(json.dumps(sample), encoding='utf-8')
            (Path(tmpdir) / 'b.json').write_text(json.dumps(sample), encoding='utf-8')
            with self.assertRaises(ValueError):
                load_kb_entries(tmpdir)


class RetrievalAndPromptTests(TestCase):
    def test_retrieve_top_k_returns_at_most_three(self):
        results = retrieve_top_k('What coffee espresso latte milk prices and hours do you have?', k=3)
        self.assertLessEqual(len(results), 3)
        self.assertGreater(len(results), 0)

    def test_retrieve_top_k_hinglish_hours_and_milk(self):
        results = retrieve_top_k('Bhai Sunday ko cafe kab khula rehta hai aur oat milk milega?', k=3)
        ids = [entry['id'] for entry in results]
        self.assertIn('store-hours', ids)
        self.assertIn('milk-customization', ids)

    def test_retrieve_top_k_off_topic_returns_empty(self):
        results = retrieve_top_k('Who won the cricket match yesterday?', k=3)
        self.assertEqual(results, [])

    def test_baseline_uses_full_kb_while_improved_uses_top_three(self):
        all_entries = load_kb_entries()
        _, _, baseline_entries = build_baseline_prompt('What are your weekend store hours?')
        self.assertEqual(len(baseline_entries), len(all_entries))

        improved_result = ask_improved('What are your weekend store hours?', force_mock=True)
        self.assertLessEqual(len(improved_result['retrieved_entries']), 3)
        self.assertEqual(improved_result['mode'], 'MOCK')


class GuardrailAndLLMServiceTests(TestCase):
    def test_medical_question_triggers_guardrail(self):
        result = ask_improved('I am pregnant, is espresso safe for my blood pressure?', force_mock=True)
        self.assertEqual(result['mode'], 'GUARDRAIL')
        self.assertIn('medical', result['flags'])
        self.assertEqual(result['retrieved_entries'], [])
        self.assertIn('healthcare professional', result['answer'].lower())

    def test_off_topic_question_triggers_guardrail(self):
        result = ask_improved('Write a Python sorting algorithm.', force_mock=True)
        self.assertEqual(result['mode'], 'GUARDRAIL')
        self.assertIn('off_topic', result['flags'])
        self.assertEqual(result['retrieved_entries'], [])

    def test_unknown_question_triggers_guardrail(self):
        result = ask_improved('Do you sell branded ceramic travel mugs with solar chargers?', force_mock=True)
        self.assertEqual(result['mode'], 'GUARDRAIL')
        self.assertIn('unknown', result['flags'])

    def test_angry_customer_question_gets_empathetic_kb_response(self):
        result = ask_improved(
            'This is ridiculous! My order spilled and I want a refund!',
            force_mock=True,
        )
        self.assertIn('angry', result['flags'])
        self.assertGreater(len(result['retrieved_entries']), 0)
        self.assertIn('sorry', result['answer'].lower())

    def test_hinglish_classification_and_response(self):
        flags = classify_query('Bhai cafe kab khula rehta hai?')
        self.assertIn('hinglish', flags)
        result = ask_improved('Bhai cafe kab khula rehta hai?', force_mock=True)
        self.assertEqual(result['mode'], 'MOCK')
        self.assertIn('mutabiq', result['answer'].lower())

    def test_mock_mode_does_not_fabricate_tokens(self):
        with patch.dict('os.environ', {'GEMINI_API_KEY': ''}, clear=False):
            self.assertFalse(is_api_configured(''))
            res = generate_response(
                system_prompt='sys',
                user_prompt='usr',
                retrieved_entries=load_kb_entries()[:1],
                flags=[],
            )
            self.assertEqual(res['mode'], 'MOCK')
            self.assertIsNone(res['input_tokens'])
            self.assertIsNone(res['output_tokens'])
            self.assertIsInstance(res['latency_ms'], float)

    def test_api_mode_tracks_actual_usage_metadata_and_latency(self):
        fake_response = SimpleNamespace(
            text='Daily Brew opens at 7:00 AM on weekdays.',
            usage_metadata=SimpleNamespace(
                prompt_token_count=142,
                candidates_token_count=18,
            ),
        )
        fake_client = SimpleNamespace(
            models=SimpleNamespace(generate_content=lambda **kwargs: fake_response)
        )
        res = generate_response(
            system_prompt='sys',
            user_prompt='usr',
            api_key='fake-non-placeholder-key',
            client=fake_client,
        )
        self.assertEqual(res['mode'], 'API')
        self.assertEqual(res['input_tokens'], 142)
        self.assertEqual(res['output_tokens'], 18)
        self.assertGreaterEqual(res['latency_ms'], 0.0)
        self.assertIsNone(res['error'])

    def test_api_error_surfaces_cleanly(self):
        def failing_call(**kwargs):
            raise RuntimeError('Simulated API failure for key secret-key-123')

        fake_client = SimpleNamespace(
            models=SimpleNamespace(generate_content=failing_call)
        )
        res = generate_response(
            system_prompt='sys',
            user_prompt='usr',
            api_key='secret-key-123',
            client=fake_client,
        )
        self.assertEqual(res['mode'], 'API_ERROR')
        self.assertIsNone(res['input_tokens'])
        self.assertIsNone(res['output_tokens'])
        self.assertIn('Simulated API failure', res['error'])
        self.assertNotIn('secret-key-123', res['error'])
        self.assertIn('[REDACTED]', res['error'])


class BrewBuddyViewsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.factory = RequestFactory()

    def test_chatbot_page_get_and_post(self):
        url = reverse('brew_buddy:index')
        with patch.dict('os.environ', {'GEMINI_API_KEY': ''}, clear=False):
            get_resp = views.index(self.factory.get(url))
            self.assertEqual(get_resp.status_code, 200)
            self.assertIn(b'Welcome to Brew Buddy', get_resp.content)
            self.assertIn(b'Knowledge Base (15 articles)', get_resp.content)

            post_resp = views.index(
                self.factory.post(url, {'question': 'What are your weekend store hours?'})
            )
            self.assertEqual(post_resp.status_code, 200)
            self.assertIn(b'7:00 AM', post_resp.content)
            self.assertIn(b'chat-bubble-ai', post_resp.content)

    def test_chatbot_json_endpoint(self):
        url = reverse('brew_buddy:ask')
        with patch.dict('os.environ', {'GEMINI_API_KEY': ''}, clear=False):
            resp = self.client.post(
                url,
                data=json.dumps({'question': 'Do you have oat milk?', 'approach': 'improved'}),
                content_type='application/json',
            )
            self.assertEqual(resp.status_code, 200)
            payload = resp.json()
            self.assertLessEqual(len(payload['retrieved_entries']), 3)
            self.assertEqual(payload['approach'], 'improved')
            self.assertEqual(payload['mode'], 'MOCK')

    def test_baseline_runs_independently(self):
        res = ask_baseline('What are your weekend store hours?', force_mock=True)
        self.assertEqual(res['approach'], 'baseline')
        self.assertEqual(res['mode'], 'MOCK')


class EvaluationScriptTests(TestCase):
    def test_load_eval_questions_has_exact_15(self):
        from eval.run_eval import load_questions

        questions = load_questions()
        self.assertEqual(len(questions), 15)

    def test_run_evaluation_mock_marks_llm_metrics_unavailable(self):
        from eval.run_eval import run_evaluation

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            summary = run_evaluation(
                baseline_out=tmp / 'results_baseline.json',
                improved_out=tmp / 'results_improved.json',
                summary_out=tmp / 'evaluation_summary.json',
                force_mock=True,
            )
            self.assertFalse(summary['baseline']['llm_metrics_available'])
            self.assertFalse(summary['improved']['llm_metrics_available'])
            self.assertIsNone(summary['baseline']['avg_input_tokens'])
            self.assertIsNone(summary['baseline']['estimated_cost_per_1000_questions_usd'])
            self.assertIsNone(summary['improved']['avg_latency_ms'])
            self.assertIsNone(summary['improved']['good_answers'])

    def test_run_evaluation_api_metrics_and_manual_summarize(self):
        from eval.run_eval import run_evaluation, summarize_existing

        def fake_baseline(question, force_mock=False):
            return {
                'question': question,
                'answer': 'Baseline answer',
                'mode': 'API',
                'approach': 'baseline',
                'retrieved_entries': [],
                'input_tokens': 1000,
                'output_tokens': 100,
                'latency_ms': 400.0,
                'flags': [],
                'error': None,
            }

        def fake_improved(question, force_mock=False):
            return {
                'question': question,
                'answer': 'Improved answer',
                'mode': 'API',
                'approach': 'improved',
                'retrieved_entries': [],
                'input_tokens': 300,
                'output_tokens': 50,
                'latency_ms': 200.0,
                'flags': [],
                'error': None,
            }

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            b_path = tmp / 'results_baseline.json'
            i_path = tmp / 'results_improved.json'
            s_path = tmp / 'evaluation_summary.json'
            with patch('eval.run_eval.is_api_configured', return_value=True), \
                 patch('eval.run_eval.get_gemini_model', return_value='gemini-2.5-flash'):
                summary = run_evaluation(
                    baseline_out=b_path,
                    improved_out=i_path,
                    summary_out=s_path,
                    baseline_fn=fake_baseline,
                    improved_fn=fake_improved,
                )

            self.assertTrue(summary['baseline']['llm_metrics_available'])
            self.assertEqual(summary['baseline']['avg_input_tokens'], 1000.0)
            self.assertEqual(summary['baseline']['avg_output_tokens'], 100.0)
            self.assertEqual(summary['baseline']['avg_latency_ms'], 400.0)
            self.assertEqual(summary['baseline']['estimated_cost_per_1000_questions_usd'], 0.55)
            self.assertEqual(summary['improved']['estimated_cost_per_1000_questions_usd'], 0.215)

            improved_records = json.loads(i_path.read_text(encoding='utf-8'))
            for idx, rec in enumerate(improved_records):
                rec['manual_good'] = idx < 14
            i_path.write_text(json.dumps(improved_records), encoding='utf-8')

            updated = summarize_existing(b_path, i_path, s_path)
            self.assertEqual(updated['improved']['good_answers'], '14/15')
            self.assertIsNone(updated['baseline']['good_answers'])


class ImprovedBrewBuddyEnhancementsTests(TestCase):
    def test_retrieval_confidence_filters_unrelated_entries(self):
        results = retrieve_top_k('What are your weekend store hours and cafe locations?', k=3)
        self.assertEqual([entry['id'] for entry in results], ['store-hours'])

    def test_greeting_returns_helpful_response_without_llm_call(self):
        res = ask_improved('Hello Brew Buddy!', force_mock=True)
        self.assertEqual(res['mode'], 'GUARDRAIL')
        self.assertIn('greeting', res['flags'])
        self.assertIn('order id', res['answer'].lower())

        hinglish_res = ask_improved('Namaste', force_mock=True)
        self.assertEqual(hinglish_res['mode'], 'GUARDRAIL')
        self.assertIn('hinglish', hinglish_res['flags'])
        self.assertIn('namaste', hinglish_res['answer'].lower())

    def test_unknown_fallback_asks_clarification_question(self):
        res = ask_improved('Do you sell solar ceramic tumblers?', force_mock=True)
        self.assertEqual(res['mode'], 'GUARDRAIL')
        self.assertIn('unknown', res['flags'])
        self.assertIn('clarify', res['answer'].lower())

    def test_follow_up_question_uses_previous_question_context(self):
        res = ask_improved(
            'What about large?',
            previous_question='How much does a regular Cafe Latte cost?',
            force_mock=True,
        )
        self.assertIn('follow_up', res['flags'])
        self.assertIn('espresso-menu', [e['id'] for e in res['retrieved_entries']])

    def test_order_status_lookup_from_sqlite_without_inventing(self):
        from datetime import date
        from decimal import Decimal
        from order_tracking.models import Order

        Order.objects.create(
            order_id='ORD-9001',
            customer_name='Kavya Patel',
            customer_phone='9876500001',
            items_summary='Cafe Latte x2',
            total_amount=Decimal('480.00'),
            status=Order.STATUS_SHIPPED,
            courier='BlueDart',
            awb='BD9001001',
            order_date=date(2026, 12, 14),
            shipped_date=date(2026, 12, 15),
        )

        found_res = ask_improved('Where is my order ORD-9001?', force_mock=True)
        self.assertIn('order_lookup', found_res['flags'])
        self.assertIn('ORD-9001', found_res['answer'])
        self.assertIn('BD9001001', found_res['answer'])

        missing_res = ask_improved('Check status of ORD-9999', force_mock=True)
        self.assertEqual(missing_res['mode'], 'GUARDRAIL')
        self.assertIn('order_not_found', missing_res['flags'])

        no_id_res = ask_improved('Where is my order?', force_mock=True)
        self.assertEqual(no_id_res['mode'], 'GUARDRAIL')
        self.assertIn('clarification_needed', no_id_res['flags'])
        self.assertIn('order id', no_id_res['answer'].lower())
