import json

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .baseline import ask_baseline
from .improved import ask_improved
from .kb_loader import load_kb_entries
from .llm_service import is_api_configured


def _run_chat(question: str, approach: str = 'improved', previous_question: str | None = None) -> dict:
    """Dispatch chatbot query to improved or baseline pipeline."""
    if approach == 'baseline':
        return ask_baseline(question)
    return ask_improved(question, previous_question=previous_question)


def index(request):
    """Render the Brew Buddy chatbot page and handle standard form submissions."""
    question = ''
    approach = 'improved'
    result = None

    if request.method == 'POST':
        question = request.POST.get('question', '').strip()
        approach = request.POST.get('approach', 'improved').strip() or 'improved'
        if approach not in ('improved', 'baseline'):
            approach = 'improved'
        result = _run_chat(question, approach=approach)

    try:
        kb_count = len(load_kb_entries())
    except (FileNotFoundError, ValueError):
        kb_count = 0

    return render(
        request,
        'brew_buddy/index.html',
        {
            'question': question,
            'approach': approach,
            'result': result,
            'api_configured': is_api_configured(),
            'kb_count': kb_count,
        },
    )


@require_POST
def ask_api(request):
    """JSON endpoint for vanilla JS chatbot requests."""
    if request.content_type and 'application/json' in request.content_type:
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)
        question = str(payload.get('question', '')).strip()
        approach = str(payload.get('approach', 'improved')).strip() or 'improved'
        previous_question = str(payload.get('previous_question', '')).strip() or None
    else:
        question = request.POST.get('question', '').strip()
        approach = request.POST.get('approach', 'improved').strip() or 'improved'
        previous_question = request.POST.get('previous_question', '').strip() or None

    if approach not in ('improved', 'baseline'):
        approach = 'improved'

    result = _run_chat(question, approach=approach, previous_question=previous_question)
    serialized = {
        'question': result['question'],
        'answer': result['answer'],
        'mode': result['mode'],
        'approach': result['approach'],
        'input_tokens': result['input_tokens'],
        'output_tokens': result['output_tokens'],
        'latency_ms': result['latency_ms'],
        'flags': result['flags'],
        'error': result.get('error'),
        'retrieved_entries': [
            {'id': item['id'], 'title': item['title'], 'category': item['category']}
            for item in result.get('retrieved_entries', [])
        ],
    }
    return JsonResponse(serialized)
