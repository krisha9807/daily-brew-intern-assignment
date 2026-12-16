import argparse
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from brew_buddy.baseline import ask_baseline
from brew_buddy.improved import ask_improved
from brew_buddy.llm_service import get_gemini_model, is_api_configured

EVAL_DIR = Path(__file__).resolve().parent
QUESTIONS_FILE = EVAL_DIR / 'questions.txt'
EXPECTED_FILE = EVAL_DIR / 'expected.md'
BASELINE_RESULTS_FILE = EVAL_DIR / 'results_baseline.json'
IMPROVED_RESULTS_FILE = EVAL_DIR / 'results_improved.json'
SUMMARY_FILE = EVAL_DIR / 'evaluation_summary.json'

# Standard paid-tier Gemini API pricing (USD per 1M tokens) from ai.google.dev/gemini-api/docs/pricing
MODEL_PRICING_USD_PER_1M = {
    'gemini-3.5-flash-lite': {
        'input': 0.30,
        'output': 2.50,
    },
    'gemini-2.5-flash': {
        'input': 0.30,
        'output': 2.50,
    },
}


def load_questions(path: Path | str = QUESTIONS_FILE, expected_count: int | None = 15) -> list[str]:
    """Load non-empty evaluation questions from disk."""
    file_path = Path(path)
    lines = [line.strip() for line in file_path.read_text(encoding='utf-8').splitlines() if line.strip()]
    if expected_count is not None and len(lines) != expected_count:
        raise ValueError(f'Expected {expected_count} questions in {file_path}, found {len(lines)}.')
    return lines


def _format_record(index: int, result: dict) -> dict:
    """Convert an ask_* result into a serializable evaluation record."""
    is_api = result.get('mode') == 'API'
    return {
        'index': index,
        'question': result['question'],
        'approach': result['approach'],
        'mode': result['mode'],
        'answer': result['answer'],
        'retrieved_ids': [entry['id'] for entry in result.get('retrieved_entries', [])],
        'flags': result.get('flags', []),
        'input_tokens': result.get('input_tokens') if is_api else None,
        'output_tokens': result.get('output_tokens') if is_api else None,
        'latency_ms': result.get('latency_ms') if is_api else None,
        'error': result.get('error'),
        'manual_good': None,
        'manual_notes': '',
    }


def compute_approach_metrics(records: list[dict], model_name: str) -> dict:
    """Summarize token, cost, latency, and manual-quality metrics without inventing missing values."""
    total_questions = len(records)
    api_records = [r for r in records if r.get('mode') == 'API']
    guardrail_records = [r for r in records if r.get('mode') == 'GUARDRAIL']
    mock_records = [r for r in records if r.get('mode') == 'MOCK']
    error_records = [r for r in records if r.get('mode') == 'API_ERROR']

    graded = [r for r in records if isinstance(r.get('manual_good'), bool)]
    if len(graded) == total_questions and total_questions > 0:
        good_count = sum(1 for r in graded if r['manual_good'])
        good_answers = f'{good_count}/{total_questions}'
    else:
        good_answers = None

    if not api_records:
        return {
            'total_questions': total_questions,
            'api_calls': 0,
            'guardrail_calls': len(guardrail_records),
            'mock_calls': len(mock_records),
            'error_calls': len(error_records),
            'llm_metrics_available': False,
            'status': 'Unavailable (MOCK mode active — no live API calls)',
            'avg_input_tokens': None,
            'avg_output_tokens': None,
            'estimated_cost_per_1000_questions_usd': None,
            'avg_latency_ms': None,
            'good_answers': good_answers,
            'graded_questions': len(graded),
        }

    # For live API runs, guardrails that skip the LLM use 0 tokens and 0 LLM cost.
    total_input_tokens = sum(r['input_tokens'] or 0 for r in api_records)
    total_output_tokens = sum(r['output_tokens'] or 0 for r in api_records)
    latencies = [r['latency_ms'] for r in api_records if r.get('latency_ms') is not None]

    avg_input = round(total_input_tokens / total_questions, 2)
    avg_output = round(total_output_tokens / total_questions, 2)
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else None

    pricing = MODEL_PRICING_USD_PER_1M.get(model_name)
    if pricing is not None:
        cost_per_1000 = round(
            ((avg_input * 1000.0) / 1_000_000.0) * pricing['input']
            + ((avg_output * 1000.0) / 1_000_000.0) * pricing['output'],
            4,
        )
    else:
        cost_per_1000 = None

    return {
        'total_questions': total_questions,
        'api_calls': len(api_records),
        'guardrail_calls': len(guardrail_records),
        'mock_calls': len(mock_records),
        'error_calls': len(error_records),
        'llm_metrics_available': True,
        'status': 'Measured from live API responses',
        'avg_input_tokens': avg_input,
        'avg_output_tokens': avg_output,
        'estimated_cost_per_1000_questions_usd': cost_per_1000,
        'avg_latency_ms': avg_latency,
        'good_answers': good_answers,
        'graded_questions': len(graded),
    }


def build_summary(
    baseline_records: list[dict],
    improved_records: list[dict],
    model_name: str,
    api_configured: bool,
) -> dict:
    """Build the evaluation_summary.json payload."""
    baseline_metrics = compute_approach_metrics(baseline_records, model_name=model_name)
    improved_metrics = compute_approach_metrics(improved_records, model_name=model_name)
    pricing = MODEL_PRICING_USD_PER_1M.get(model_name)

    return {
        'model': model_name if api_configured and baseline_metrics['llm_metrics_available'] else 'mock',
        'configured_model': model_name,
        'api_configured': api_configured,
        'pricing_usd_per_1m_tokens': pricing,
        'baseline': baseline_metrics,
        'improved': improved_metrics,
        'expected_rubric': str(EXPECTED_FILE.relative_to(REPO_ROOT)).replace('\\', '/'),
    }


def _call_with_retry(fn, question: str, force_mock: bool, retry_delay: float = 8.0) -> dict:
    """Call pipeline function and retry once on transient 429/503 API errors."""
    res = fn(question, force_mock=force_mock)
    if res.get('mode') == 'API_ERROR' and retry_delay > 0:
        err = str(res.get('error') or '')
        if '429' in err or '503' in err or 'RESOURCE_EXHAUSTED' in err or 'UNAVAILABLE' in err:
            time.sleep(retry_delay)
            res = fn(question, force_mock=force_mock)
    return res


def run_evaluation(
    questions_path: Path | str = QUESTIONS_FILE,
    baseline_out: Path | str = BASELINE_RESULTS_FILE,
    improved_out: Path | str = IMPROVED_RESULTS_FILE,
    summary_out: Path | str = SUMMARY_FILE,
    force_mock: bool = False,
    baseline_fn=ask_baseline,
    improved_fn=ask_improved,
    pace_seconds: float | None = None,
) -> dict:
    """Run all evaluation questions through baseline and improved pipelines and write JSON files."""
    questions = load_questions(questions_path)
    model_name = get_gemini_model()
    api_ready = False if force_mock else is_api_configured()
    is_live_default = api_ready and baseline_fn is ask_baseline and improved_fn is ask_improved
    delay = (4.2 if is_live_default else 0.0) if pace_seconds is None else pace_seconds

    baseline_records = []
    improved_records = []
    for idx, question in enumerate(questions, start=1):
        b_res = _call_with_retry(baseline_fn, question, force_mock, retry_delay=8.0 if is_live_default else 0.0)
        if delay > 0 and b_res.get('mode') == 'API':
            time.sleep(delay)
        i_res = _call_with_retry(improved_fn, question, force_mock, retry_delay=8.0 if is_live_default else 0.0)
        if delay > 0 and idx < len(questions) and i_res.get('mode') == 'API':
            time.sleep(delay)
        baseline_records.append(_format_record(idx, b_res))
        improved_records.append(_format_record(idx, i_res))

    summary = build_summary(
        baseline_records=baseline_records,
        improved_records=improved_records,
        model_name=model_name,
        api_configured=api_ready,
    )

    Path(baseline_out).write_text(json.dumps(baseline_records, indent=2), encoding='utf-8')
    Path(improved_out).write_text(json.dumps(improved_records, indent=2), encoding='utf-8')
    Path(summary_out).write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return summary


def summarize_existing(
    baseline_path: Path | str = BASELINE_RESULTS_FILE,
    improved_path: Path | str = IMPROVED_RESULTS_FILE,
    summary_out: Path | str = SUMMARY_FILE,
) -> dict:
    """Recompute evaluation_summary.json after manual quality grading."""
    baseline_records = json.loads(Path(baseline_path).read_text(encoding='utf-8'))
    improved_records = json.loads(Path(improved_path).read_text(encoding='utf-8'))
    model_name = get_gemini_model()
    api_ready = any(r.get('mode') == 'API' for r in baseline_records + improved_records)
    summary = build_summary(
        baseline_records=baseline_records,
        improved_records=improved_records,
        model_name=model_name,
        api_configured=api_ready,
    )
    Path(summary_out).write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return summary


def interactive_grade(
    baseline_path: Path | str = BASELINE_RESULTS_FILE,
    improved_path: Path | str = IMPROVED_RESULTS_FILE,
    summary_out: Path | str = SUMMARY_FILE,
) -> dict:
    """Prompt reviewer to mark manual_good (y/n/skip) against eval/expected.md."""
    baseline_records = json.loads(Path(baseline_path).read_text(encoding='utf-8'))
    improved_records = json.loads(Path(improved_path).read_text(encoding='utf-8'))

    print(f'Refer to {EXPECTED_FILE} for grading criteria.')
    for label, records in (('baseline', baseline_records), ('improved', improved_records)):
        print(f'\n--- Grading {label} ---')
        for record in records:
            print(f"\nQ{record['index']}: {record['question']}")
            print(f"Answer ({record['mode']}): {record['answer']}")
            choice = input('Good answer? [y/n/s(kip)]: ').strip().lower()
            if choice == 'y':
                record['manual_good'] = True
            elif choice == 'n':
                record['manual_good'] = False

    Path(baseline_path).write_text(json.dumps(baseline_records, indent=2), encoding='utf-8')
    Path(improved_path).write_text(json.dumps(improved_records, indent=2), encoding='utf-8')
    return summarize_existing(baseline_path, improved_path, summary_out)


def main():
    parser = argparse.ArgumentParser(description='Run Brew Buddy Part B evaluation.')
    parser.add_argument('--mock', action='store_true', help='Force MOCK mode.')
    parser.add_argument('--summarize', action='store_true', help='Recompute summary from existing JSON files.')
    parser.add_argument('--grade', action='store_true', help='Interactively grade answers against eval/expected.md.')
    args = parser.parse_args()

    if args.grade:
        summary = interactive_grade()
    elif args.summarize:
        summary = summarize_existing()
    else:
        summary = run_evaluation(force_mock=args.mock)

    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
