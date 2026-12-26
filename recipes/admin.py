from django.contrib import admin
from .models import Category,Ingredient,Recipe,RecipeIngredient,Step,Favorite,Review,Activity
class ItemInline(admin.TabularInline):model=RecipeIngredient;extra=1
class StepInline(admin.TabularInline):model=Step;extra=1
@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
 list_display=['title','category','season','minutes','published','image_file','video_file'];list_filter=['category','season','diet','published'];search_fields=['title'];prepopulated_fields={'slug':('title',)};inlines=[ItemInline,StepInline];exclude=['media_credit','video_url']
@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):list_display=['recipe','user','rating','approved'];list_filter=['approved'];actions=['approve']
@admin.action(description='Duyệt đánh giá đã chọn')
def approve(modeladmin,request,queryset):queryset.update(approved=True)
ReviewAdmin.approve=approve
ReviewAdmin.actions=['approve']
for model in [Category,Ingredient,Favorite,Activity]:admin.site.register(model)
