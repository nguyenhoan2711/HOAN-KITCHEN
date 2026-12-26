from django.test import SimpleTestCase
from recipes.models import Recipe

class RecipeMediaV8Tests(SimpleTestCase):
    def test_youtube_watch(self):
        r = Recipe(video_url='https://www.youtube.com/watch?v=dQw4w9WgXcQ')
        self.assertEqual(r.video_embed_url, 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ')

    def test_youtube_short_link(self):
        r = Recipe(video_url='https://youtu.be/dQw4w9WgXcQ')
        self.assertEqual(r.video_embed_url, 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ')

    def test_disallow_untrusted_embed(self):
        r = Recipe(video_url='https://untrusted.example.com/embed/123')
        self.assertEqual(r.video_embed_url, '')

    def test_image_url_fallback(self):
        r = Recipe(image='https://example.com/photo.jpg')
        self.assertEqual(r.photo_url, 'https://example.com/photo.jpg')
