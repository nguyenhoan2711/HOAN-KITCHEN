from django.conf import settings
from django.db import models
from recipes.models import Recipe, Ingredient

class MealPlan(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE)
    date = models.DateField()
    meal = models.CharField(max_length=12, choices=[('breakfast', 'Bữa sáng'), ('lunch', 'Bữa trưa'), ('dinner', 'Bữa tối')])
    servings = models.PositiveSmallIntegerField(default=2)

    class Meta:
        ordering = ['date', 'meal', 'id']

    def __str__(self):
        return f"{self.user.username} • {self.recipe.title} • {self.get_meal_display()} • {self.date:%d/%m/%Y}"

class ShoppingItem(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    unit = models.CharField(max_length=40)
    purchased = models.BooleanField(default=False)

    class Meta:
        unique_together = [('user', 'ingredient', 'unit')]

    def __str__(self):
        return f"{self.user.username} • {self.ingredient.name} • {self.amount} {self.unit}"
