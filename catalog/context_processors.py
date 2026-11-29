"""
Контекстный процессор: добавляет список категорий во все шаблоны.
Используется в меню для dropdown "Категории".
"""
from catalog.models import Category


def categories_menu(request):
    """Возвращает список категорий для отображения в меню."""
    return {
        'categories_menu': Category.objects.all().order_by('name')
    }