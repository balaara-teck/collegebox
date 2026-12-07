from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from .models import ActionResearchModel

class PostSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return ActionResearchModel.objects.all()

    def lastmod(self, obj):
        return obj.updated_at

class StaticViewSitemap(Sitemap):
    priority = 0.5
    changefreq = "monthly"

    def items(self):
        return ['home', 'about']

    def location(self, item):
        return reverse(item)
