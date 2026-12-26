from django.core.management.base import BaseCommand
from django.utils.text import slugify
from recipes.models import Category,Ingredient,Recipe,RecipeIngredient,Step

DATA=[
 ('Phở bò Hà Nội','Món nước','Phở bò với nước dùng thơm quế hồi, bánh phở mềm và thịt bò tươi.','Miền Bắc','winter','normal','medium',90,95000,4,[('Bánh phở',600,'g'),('Thịt bò',400,'g'),('Hành tây',1,'củ'),('Gừng',40,'g')],['Nướng gừng và hành tây để dậy mùi.','Ninh xương hoặc dùng nước dùng đã chuẩn bị, thêm gừng hành nướng và gia vị phở.','Trụng bánh phở, xếp thịt bò, chan nước dùng đang sôi và dùng nóng.']),
 ('Gỏi cuốn tôm thịt','Món cuốn','Gỏi cuốn tươi mát với rau sống, bún, tôm và thịt luộc.','Miền Nam','summer','light','easy',30,75000,3,[('Bánh tráng',12,'cái'),('Tôm',250,'g'),('Thịt heo',200,'g'),('Bún tươi',300,'g'),('Xà lách',100,'g')],['Luộc chín tôm và thịt; để nguội và cắt lát.','Làm mềm bánh tráng bằng nước, xếp bún, rau, tôm và thịt.','Cuộn chặt tay, ăn cùng nước chấm phù hợp.']),
 ('Canh bí đỏ nấu nấm','Món canh','Món canh thanh nhẹ với bí đỏ ngọt tự nhiên và nấm tươi.','Toàn quốc','autumn','vegetarian','easy',25,45000,3,[('Bí đỏ',450,'g'),('Nấm',200,'g'),('Hành lá',20,'g')],['Gọt vỏ bí đỏ, cắt miếng vừa ăn; rửa sạch nấm.','Đun sôi nước, cho bí đỏ vào nấu đến khi vừa mềm.','Thêm nấm, nêm vừa ăn, rắc hành lá rồi tắt bếp.']),
 ('Cơm gà áp chảo','Món chính','Ức gà áp chảo vàng mặt dùng cùng cơm và rau củ.','Toàn quốc','all','high_protein','easy',35,80000,2,[('Ức gà',350,'g'),('Gạo',180,'g'),('Cà rốt',120,'g'),('Bông cải xanh',150,'g')],['Vo gạo và nấu cơm chín.','Ướp thịt gà với chút muối, tiêu và áp chảo chín hoàn toàn.','Hấp rau củ đến vừa chín, trình bày cùng cơm và thịt gà.']),
 ('Bún chả Hà Nội','Món chính','Chả nướng thơm ăn cùng bún, rau sống và nước mắm chua ngọt.','Miền Bắc','summer','normal','medium',50,85000,3,[('Bún tươi',500,'g'),('Thịt heo',400,'g'),('Xà lách',200,'g'),('Cà rốt',80,'g')],['Ướp thịt heo với gia vị trong 20 phút.','Nướng chả chín kỹ và có màu vàng thơm.','Pha nước chấm, dùng kèm bún và rau sống.']),
 ('Salad nấm và bơ','Món chay','Salad xanh với nấm áp chảo, bơ chín và rau giòn.','Toàn quốc','spring','vegetarian','easy',20,65000,2,[('Nấm',180,'g'),('Bơ',1,'quả'),('Xà lách',150,'g'),('Cà chua',100,'g')],['Rửa và để ráo rau; cắt bơ, cà chua vừa ăn.','Áp chảo nấm với một ít dầu đến chín.','Trộn rau, bơ và nấm với dầu ô liu cùng gia vị vừa ăn.']),
 ('Trứng chiên cà chua','Món chính','Bữa ăn nhanh gọn, màu sắc hấp dẫn và dễ thực hiện.','Toàn quốc','all','normal','easy',15,30000,2,[('Trứng gà',3,'quả'),('Cà chua',180,'g'),('Hành lá',15,'g')],['Rửa cà chua và cắt múi nhỏ, thái hành lá.','Đánh đều trứng với chút gia vị.','Xào mềm cà chua, đổ trứng vào và chiên chín hoàn toàn.']),
 ('Cháo nấm hạt sen','Món canh','Cháo mềm, dịu vị với hạt sen và nấm tươi.','Toàn quốc','autumn','vegetarian','easy',45,55000,3,[('Gạo',170,'g'),('Hạt sen',120,'g'),('Nấm',150,'g')],['Vo gạo và rửa sạch hạt sen, nấm.','Nấu gạo cùng hạt sen với đủ nước đến khi nhừ.','Thêm nấm, nấu chín và nêm vừa ăn.'])
]
class Command(BaseCommand):
 help='Tạo dữ liệu công thức minh họa tiếng Việt (idempotent)'
 def handle(self,*args,**kwargs):
  for title,cat,summary,region,season,diet,diff,minutes,budget,servings,items,steps in DATA:
   category,_=Category.objects.get_or_create(name=cat,defaults={'slug':slugify(cat,allow_unicode=False)})
   slug=slugify(title,allow_unicode=False)
   recipe,_=Recipe.objects.update_or_create(slug=slug,defaults={'title':title,'summary':summary,'category':category,'region':region,'season':season,'diet':diet,'difficulty':diff,'minutes':minutes,'budget':budget,'servings':servings})
   for name,amount,unit in items:
    ingredient,_=Ingredient.objects.get_or_create(name=name)
    RecipeIngredient.objects.update_or_create(recipe=recipe,ingredient=ingredient,defaults={'amount':amount,'unit':unit})
   for n,instruction in enumerate(steps,1):Step.objects.update_or_create(recipe=recipe,number=n,defaults={'instruction':instruction})
  self.stdout.write(self.style.SUCCESS(f'Đã nạp {len(DATA)} công thức mẫu.'))
