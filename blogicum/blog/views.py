from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.http import Http404

from django.contrib.auth import login
# from django.contrib.auth.forms import UserUpdateForm
from django.contrib.auth.models import User

from .forms import CommentForm, PostForm, UserRegistrationForm, UserEditForm
from .models import Category, Comment, Post


# Главная страница: лента публикаций
def index(request):
    posts = Post.objects.filter(
        is_published=True,
        pub_date__lte=timezone.now(),
        category__is_published=True
    ).select_related(
        'category', 'location', 'author'
    ).annotate(comment_count=Count('comments')
    ).order_by('-pub_date')
    paginator = Paginator(posts, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    context = {'page_obj': page_obj}
    return render(request, 'blog/index.html', context)


# Страница категории: публикации выбранной категории
def category_posts(request, category_slug):
    category = get_object_or_404(
        Category,
        slug=category_slug,
        is_published=True
    )
    posts = Post.objects.filter(
        is_published=True,
        pub_date__lte=timezone.now(),
        category=category
    ).select_related(
        'category', 'location', 'author'
    ).annotate(comment_count=Count('comments')
    ).order_by('-pub_date')
    paginator = Paginator(posts, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    context = {
        'category': category,
        'page_obj': page_obj,
    }
    return render(request, 'blog/category.html', context)


# Страница отдельной публикации
def post_detail(request, id):
    post = get_object_or_404(Post, pk=id)

    # Проверяем права доступа
    is_author = request.user == post.author

    # Если пост не опубликован или категория не опубликована — только автор может видеть
    if not post.is_published or not post.category.is_published:
        if not is_author:
            raise Http404

    # Если дата в будущем — только автор может видеть
    if post.pub_date > timezone.now() and not is_author:
        raise Http404

    comments = post.comments.select_related('author')
    form = CommentForm()

    context = {
        'post': post,
        'comments': comments,
        'form': form,
    }
    return render(request, 'blog/detail.html', context)


# Регистрация нового пользователя
# Если форма валидна — создаём пользователя, хешируем пароль,
# автоматически логиним (login) и редиректим на главную
# Иначе — показываем форму с ошибками
def register(request):
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('blog:index')
    else:
        form = UserRegistrationForm()
    return render(request, 'registration/registration_form.html', {'form': form})


# Страница профиля пользователя
# Пагинация: 10 постов на страницу
def profile(request, username):
    profile_user = get_object_or_404(User, username=username)

    # Если смотрит сам автор - показываем все его посты
    if request.user == profile_user:
        posts = Post.objects.filter(author=profile_user).select_related(
            'category', 'location', 'author'
        ).annotate(comment_count=Count('comments')
        ).order_by('-pub_date')
    else:
        # Иначе - только опубликованные с датой в прошлом
        posts = Post.objects.filter(
            author=profile_user,
            is_published=True,
            pub_date__lte=timezone.now(),
            category__is_published=True
        ).select_related(
            'category', 'location', 'author'
        ).annotate(comment_count=Count('comments')
        ).order_by('-pub_date')

    paginator = Paginator(posts, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    context = {
        'profile': profile_user,
        'page_obj': page_obj,
    }
    return render(request, 'blog/profile.html', context)


# Редактирование профиля (только для авторизованных)
@login_required
def edit_profile(request):
    if request.method == 'POST':
        form = UserEditForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect('blog:profile', username=request.user.username)
    else:
        form = UserEditForm(instance=request.user)

    context = {'form': form}
    return render(request, 'registration/edit_profile.html', context)


# Создание новой публикации (только для авторизованных)
@login_required
def create_post(request):
    form = PostForm(request.POST or None, files=request.FILES or None)
    if form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        return redirect('blog:profile', username=request.user.username)

    context = {'form': form}
    return render(request, 'blog/create.html', context)


# Редактирование публикации (только для автора)
@login_required
def edit_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)

    # Проверка прав: только автор может редактировать
    if request.user != post.author:
        return redirect('blog:post_detail', id=post_id)

    form = PostForm(request.POST or None, files=request.FILES or None, instance=post)
    if form.is_valid():
        post = form.save()
        return redirect('blog:post_detail', id=post_id)

    context = {'form': form}
    return render(request, 'blog/create.html', context)


# Удаление публикации (только для автора)
@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)

    # Только автор может удалять
    if request.user != post.author:
        return redirect('blog:post_detail', id=post_id)

    if request.method == 'POST':
        post.delete()
        return redirect('blog:profile', username=request.user.username)

    # GET — показываем форму подтверждения (тот же шаблон create.html)
    form = PostForm(instance=post)
    context = {'form': form}
    return render(request, 'blog/create.html', context)


# Добавление комментария к публикации (только для авторизованных)
@login_required
def add_comment(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.author = request.user
        comment.post = post
        comment.save()
    return redirect('blog:post_detail', id=post_id)


# Редактирование комментария (только для автора комментария)
@login_required
def edit_comment(request, post_id, comment_id):
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if request.user != comment.author:
        return redirect('blog:post_detail', id=post_id)
    form = CommentForm(request.POST or None, instance=comment)
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', id=post_id)
    context = {
        'form': form,
        'comment': comment,
        'post': comment.post,
    }
    return render(request, 'blog/comment.html', context)


# Удаление комментария (только для автора комментария)
@login_required
def delete_comment(request, post_id, comment_id):
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if request.user != comment.author:
        return redirect('blog:post_detail', id=post_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', id=post_id)
    context = {
        'comment': comment,
        'post': comment.post,
    }
    return render(request, 'blog/comment.html', context)
