from django.views.generic import ListView, TemplateView, DetailView, CreateView, UpdateView, DeleteView, View
from django.urls import reverse_lazy
from django.shortcuts import get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page  # ✅ Задание 2
from django.contrib import messages

from catalog.models import Product, Contact, Category
from catalog.forms import ProductForm
from catalog.services import (
    get_products_by_category,
    get_published_products,
    invalidate_product_cache,
)


class HomeView(ListView):
    model = Product
    template_name = 'catalog/home.html'
    context_object_name = 'products'

    def get_queryset(self):
        return get_published_products(limit=5)


class ContactsView(TemplateView):
    template_name = 'catalog/contacts.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['contacts'] = Contact.objects.all()
        return context


# =====================================================
# ✅ ЗАДАНИЕ 2: КЕШИРОВАНИЕ СТРАНИЦЫ ОДНОГО ПРОДУКТА
# =====================================================
@method_decorator(
    cache_page(600, key_prefix='product_detail'),  # 600 секунд = 10 минут
    name='dispatch'
)
class ProductDetailView(DetailView):
    """Страница одного продукта с кешированием."""
    model = Product
    template_name = 'catalog/product_detail.html'
    context_object_name = 'product'

    def get_queryset(self):
        if self.request.user.is_authenticated:
            return Product.objects.all()
        return Product.objects.filter(is_published=True)

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        obj.view_count += 1
        obj.save(update_fields=['view_count'])

        if obj.view_count == 100:
            from django.core.mail import send_mail
            from django.conf import settings
            send_mail(
                subject='🎉 Статья набрала 100 просмотров!',
                message=f'Статья "{obj.title}" достигла 100 просмотров.',
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[settings.ADMIN_EMAIL],
                fail_silently=False,
            )
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        product = self.object
        user = self.request.user

        is_owner = product.owner == user
        is_moderator = user.groups.filter(name='Модератор продуктов').exists()
        can_edit = is_owner or is_moderator
        can_unpublish = is_moderator and user.has_perm('catalog.can_unpublish_product')

        context['can_edit'] = can_edit
        context['can_delete'] = can_edit
        context['can_unpublish'] = can_unpublish
        context['is_owner'] = is_owner
        return context


# =====================================================
# ✅ ЗАДАНИЕ 3: СПИСОК ПРОДУКТОВ ПО КАТЕГОРИИ
# =====================================================
class ProductByCategoryView(ListView):
    """Представление списка продуктов в категории."""
    template_name = 'catalog/product_list_by_category.html'
    context_object_name = 'products'

    def dispatch(self, request, *args, **kwargs):
        self.category = get_object_or_404(Category, pk=kwargs['category_id'])
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        # ✅ Используем сервисную функцию (Задание 3)
        # Внутри — низкоуровневое кеширование (Задание 4)
        return get_products_by_category(self.category.pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['category'] = self.category
        return context


class ProductListView(ListView):
    model = Product
    template_name = 'catalog/product_list.html'
    context_object_name = 'products'

    def get_queryset(self):
        return get_published_products()


@method_decorator(login_required, name='dispatch')
class ProductCreateView(CreateView):
    model = Product
    form_class = ProductForm
    template_name = 'catalog/product_form.html'
    success_url = reverse_lazy('catalog:product_list')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        form.instance.is_published = False

        response = super().form_valid(form)
        invalidate_product_cache()
        messages.success(self.request, 'Продукт создан и отправлен на модерацию.')
        return response


@method_decorator(login_required, name='dispatch')
class ProductUpdateView(UpdateView):
    model = Product
    form_class = ProductForm
    template_name = 'catalog/product_form.html'

    def get_success_url(self):
        return reverse_lazy('catalog:product_detail', kwargs={'pk': self.object.pk})

    def dispatch(self, request, *args, **kwargs):
        product = self.get_object()
        is_owner = product.owner == request.user
        is_moderator = request.user.groups.filter(name='Модератор продуктов').exists()

        if not (is_owner or is_moderator):
            messages.error(request, 'У вас нет прав для редактирования.')
            return redirect('catalog:product_detail', pk=product.pk)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        invalidate_product_cache(
            product_id=self.object.pk,
            category_id=self.object.category_id
        )
        return response


@method_decorator(login_required, name='dispatch')
class ProductDeleteView(DeleteView):
    model = Product
    template_name = 'catalog/product_confirm_delete.html'
    success_url = reverse_lazy('catalog:product_list')

    def dispatch(self, request, *args, **kwargs):
        product = self.get_object()
        is_owner = product.owner == request.user
        is_moderator = request.user.groups.filter(name='Модератор продуктов').exists()

        if not (is_owner or is_moderator):
            messages.error(request, 'У вас нет прав для удаления.')
            return redirect('catalog:product_detail', pk=product.pk)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        product = self.get_object()
        response = super().form_valid(form)
        invalidate_product_cache(
            product_id=product.pk,
            category_id=product.category_id
        )
        return response


@method_decorator(login_required, name='dispatch')
class ProductUnpublishView(View):
    def post(self, request, pk):
        product = get_object_or_404(Product, pk=pk)

        if not request.user.has_perm('catalog.can_unpublish_product'):
            messages.error(request, 'У вас нет прав для отмены публикации.')
            return redirect('catalog:product_detail', pk=product.pk)

        product.is_published = False
        product.save()

        invalidate_product_cache(
            product_id=product.pk,
            category_id=product.category_id
        )

        messages.success(request, f'Публикация продукта "{product.name}" отменена.')
        return redirect('catalog:product_detail', pk=product.pk)