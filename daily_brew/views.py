from django.shortcuts import render


def home(request):
    """Render the Daily Brew home page linking to both modules."""
    return render(request, 'home.html')
