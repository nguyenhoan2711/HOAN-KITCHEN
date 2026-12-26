import logging
import os

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .models import ChatMessage
from .services import answer
from recipes.vision import (
    analyze_food_image,
    check_vision_rate_limit,
    FoodVisionError,
    InvalidFoodImage,
    prepare_food_image,
    get_vision_provider,
    vision_is_configured,
)

logger = logging.getLogger(__name__)


def chef(request):
    history = []
    if request.user.is_authenticated:
        recent = list(
            ChatMessage.objects.filter(user=request.user).order_by('-created_at', '-pk')[:30]
        )
        history = list(reversed(recent))
    return render(
        request,
        'assistant_ai/chef.html',
        {
            'history': history,
            'openai_enabled': bool((os.getenv('OPENAI_API_KEY') or '').strip()),
        },
    )


@require_POST
def ask(request):
    q = (request.POST.get('question') or '').strip()
    if not 2 <= len(q) <= 600:
        return JsonResponse({'error': 'Câu hỏi phải dài từ 2 đến 600 ký tự.'}, status=400)
    try:
        result = answer(q, user=request.user)
        if request.user.is_authenticated:
            ChatMessage.objects.bulk_create([
                ChatMessage(user=request.user, role='user', content=q),
                ChatMessage(user=request.user, role='bot', content=result.get('answer', '')),
            ])
        return JsonResponse(result)
    except Exception:
        logger.exception('Lỗi tra cứu Bếp AI')
        return JsonResponse({'error': 'Chưa thể tra cứu công thức lúc này.'}, status=503)


@require_POST
def clear_history(request):
    if request.user.is_authenticated:
        ChatMessage.objects.filter(user=request.user).delete()
    return JsonResponse({'ok': True})


def vision(request):
    return render(request, 'assistant_ai/vision.html', {
        'enabled': vision_is_configured(),
        'provider': get_vision_provider(),
    })


@require_POST
def vision_analyze(request):
    try:
        image_bytes = prepare_food_image(request.FILES.get('image'))
    except InvalidFoodImage as exc:
        return JsonResponse({'error': str(exc)}, status=400)

    if check_vision_rate_limit(request, scope='assistant-food-vision'):
        return JsonResponse(
            {'error': 'Bạn đã gửi quá nhiều ảnh. Vui lòng đợi một phút rồi thử lại.'},
            status=429,
            headers={'Retry-After': '60'},
        )

    try:
        return JsonResponse(analyze_food_image(image_bytes))
    except FoodVisionError as exc:
        logger.warning('Food image analysis failed with HTTP status %s', exc.status_code)
        response = JsonResponse({'error': str(exc)}, status=exc.status_code)
        if exc.retry_after:
            response['Retry-After'] = exc.retry_after
        return response
