"""Bổ sung món Việt tham khảo với nguyên liệu và cách nấu riêng cho từng món.
Không sửa hoặc xóa món đã lưu; không giả định thời gian/giá là số liệu thẩm định.
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify
from recipes.models import Recipe, Category, Ingredient, RecipeIngredient, Step

# title, category, region, season, diet, difficulty, minutes, budget,
# ingredient specifications: name|gram; steps separated by |.
DISHES = [
('Phở gà Hà Nội','Món nước','Miền Bắc','winter','high_protein','medium',90,110000,
 'Gà ta:450|Bánh phở:350|Gừng:20|Hành tây:70|Hành lá:20|Rau mùi:15|Hồi:3',
 'Nướng gừng và hành tây cho thơm, làm sạch gà.|Luộc gà cùng gừng, hành và gia vị đến khi thịt chín hoàn toàn; vớt gà, lọc nước dùng.|Chần bánh phở, xếp thịt gà đã xé, chan nước dùng nóng và thêm rau thơm.'),
('Bún bò Huế','Món nước','Miền Trung','all','high_protein','hard',130,165000,
 'Bắp bò:450|Giò heo:350|Bún tươi:500|Sả:45|Mắm ruốc:20|Ớt:15|Hành tây:70',
 'Rửa bắp bò và giò, chần nhanh rồi rửa sạch.|Hầm thịt và giò cùng sả đến khi mềm, vớt thịt ra thái mỏng.|Lọc mắm ruốc qua nước ấm, cho phần nước trong vào nồi và nêm vừa ăn.|Chần bún, xếp thịt và giò, chan nước dùng nóng.'),
('Bún chả Hà Nội','Món nướng','Miền Bắc','summer','high_protein','medium',65,125000,
 'Thịt ba chỉ:300|Thịt heo xay:250|Bún tươi:450|Nước mắm:45|Đu đủ xanh:120|Cà rốt:90|Tỏi:15',
 'Ướp thịt miếng và thịt xay với nước mắm, hành tỏi; nặn thịt xay thành viên.|Nướng thịt đến khi chín kỹ và mặt ngoài xém vàng.|Pha nước mắm chua ngọt, ngâm đu đủ và cà rốt thái mỏng.|Ăn cùng bún và rau sống đã rửa kỹ.'),
('Cá kho tộ','Món mặn','Miền Nam','all','high_protein','medium',55,120000,
 'Cá basa:500|Nước mắm:40|Đường:25|Tiêu:4|Hành tím:25|Ớt:10|Nước dừa:200',
 'Làm sạch cá, cắt khúc và để ráo.|Thắng đường thành màu cánh gián, cho hành tím vào thơm.|Cho cá cùng nước mắm, nước dừa vào kho lửa nhỏ đến khi chín hoàn toàn và nước sánh.|Rắc tiêu, dùng nóng với cơm.'),
('Thịt kho trứng','Món mặn','Miền Nam','all','high_protein','medium',85,145000,
 'Thịt ba chỉ:500|Trứng vịt:200|Nước dừa:550|Nước mắm:50|Đường:25|Hành tím:35',
 'Luộc trứng chín, bóc vỏ; thịt thái miếng và chần sạch.|Ướp thịt với nước mắm, hành tím và chút đường.|Đun thịt cùng nước dừa, hớt bọt và kho lửa nhỏ đến mềm.|Thêm trứng vào kho ngấm gia vị, dùng khi thịt chín hoàn toàn.'),
('Canh chua cá','Món canh','Miền Nam','summer','high_protein','easy',40,105000,
 'Cá lóc:450|Me:40|Cà chua:170|Dứa:150|Đậu bắp:120|Bạc hà dọc mùng:130|Rau ngổ:15',
 'Rửa cá và sơ chế rau, ngâm dọc mùng và xử lý đúng cách trước khi nấu.|Đun nước với me, lọc bỏ hạt, cho cá vào nấu chín.|Thêm dứa, cà chua, đậu bắp và dọc mùng, nấu đến chín.|Nêm vị chua ngọt, thêm rau ngổ rồi tắt bếp.'),
('Canh cua rau đay','Món canh','Miền Bắc','summer','high_protein','medium',35,85000,
 'Cua đồng xay:300|Rau đay:200|Mồng tơi:180|Mướp:150|Mắm:15',
 'Lọc cua xay với nước sạch qua rây nhiều lần, bỏ vỏ cứng.|Đun nước lọc cua lửa vừa, khuấy nhẹ ban đầu rồi để riêu nổi thành mảng.|Thêm rau đay, mồng tơi và mướp, nấu chín kỹ.|Nêm nhẹ, dùng nóng.'),
('Đậu hũ sốt cà chua','Món chay','Toàn quốc','all','vegetarian','easy',25,55000,
 'Đậu hũ:400|Cà chua:320|Hành lá:25|Dầu ăn:20|Hành tím:20',
 'Thái đậu thành miếng vuông, thấm ráo rồi áp chảo vàng các mặt.|Phi thơm hành tím, cho cà chua vào xào mềm thành sốt.|Thêm ít nước, cho đậu vào om nhẹ cho thấm.|Nêm vừa ăn và rắc hành lá.'),
('Rau muống xào tỏi','Món rau','Toàn quốc','summer','vegetarian','easy',15,25000,
 'Rau muống:450|Tỏi:35|Dầu ăn:22|Nước mắm chay:12',
 'Nhặt rau muống, rửa kỹ, để ráo.|Chần rau nhanh trong nước sôi rồi vớt ra để ráo.|Phi tỏi thơm trong chảo nóng, xào rau trên lửa lớn đến chín.|Nêm vừa ăn, bày ra đĩa ngay.'),
('Gỏi cuốn tôm thịt','Món cuốn','Miền Nam','summer','high_protein','easy',35,105000,
 'Bánh tráng:120|Tôm tươi:260|Thịt heo:230|Bún tươi:230|Xà lách:150|Hẹ:40|Dưa leo:160',
 'Luộc tôm và thịt chín hoàn toàn; tôm bóc vỏ, thịt thái mỏng.|Rửa kỹ rau và dưa leo; chuẩn bị bún và bánh tráng.|Làm mềm từng tấm bánh, xếp rau, bún, thịt, tôm và cuốn chặt.|Dùng ngay với nước chấm phù hợp.'),
('Bánh xèo miền Tây','Món bánh','Miền Nam','summer','normal','medium',65,125000,
 'Bột gạo:250|Nước cốt dừa:180|Tôm tươi:250|Thịt heo:170|Giá đỗ:220|Hành lá:40|Nghệ:5',
 'Pha bột gạo với nước cốt dừa, nước và nghệ; để bột nghỉ.|Sơ chế tôm thịt, làm chín trên chảo trước khi cho bột.|Đổ lớp bột mỏng vào chảo nóng, thêm giá và hành, đậy vung đến khi nhân chín.|Gập bánh, ăn kèm rau và nước chấm.'),
('Cơm tấm sườn nướng','Món cơm','Miền Nam','all','high_protein','medium',70,130000,
 'Gạo tấm:300|Sườn cốt lết:450|Nước mắm:35|Mật ong:25|Hành tím:30|Dưa leo:150|Cà chua:160',
 'Vo gạo tấm và nấu cơm tơi.|Ướp sườn với hành, nước mắm và mật ong; giữ lạnh khi ướp.|Nướng sườn đến khi chín hoàn toàn, trở đều để không cháy.|Bày cơm với sườn và rau dưa đã rửa sạch.'),
('Cháo gà xé','Món cháo','Miền Bắc','winter','high_protein','easy',60,80000,
 'Gạo tẻ:180|Gà ta:340|Gừng:16|Hành lá:20|Rau mùi:12|Hành tím:18',
 'Vo gạo và rang sơ trên chảo khô nếu muốn cháo thơm.|Luộc gà với gừng đến khi chín kỹ, vớt gà xé nhỏ, giữ lại nước luộc.|Nấu gạo với nước gà đến khi nhừ, khuấy thỉnh thoảng.|Cho thịt gà trở lại nồi, nêm nhẹ, rắc hành và rau mùi.'),
('Trứng chiên cà chua','Món trứng','Toàn quốc','all','normal','easy',15,38000,
 'Trứng gà:200|Cà chua:200|Hành lá:20|Dầu ăn:18|Nước mắm:8',
 'Rửa cà chua, bỏ cuống, thái hạt lựu; đập trứng vào bát sạch.|Đánh trứng với chút gia vị và hành lá, trộn cà chua.|Làm nóng chảo dầu, đổ trứng vào chiên lửa vừa.|Lật hoặc gập trứng, nấu đến khi trứng chín hoàn toàn.'),
('Cơm chiên Dương Châu','Món cơm','Toàn quốc','all','normal','medium',35,85000,
 'Cơm nguội bảo quản lạnh:400|Trứng gà:110|Tôm tươi:160|Cà rốt:100|Đậu Hà Lan:100|Hành lá:25|Dầu ăn:22',
 'Dùng cơm chín đã làm nguội nhanh và bảo quản lạnh đúng cách.|Làm chín tôm, xào cà rốt và đậu Hà Lan đến mềm.|Cho trứng vào đảo chín, thêm cơm và rang trên lửa vừa đến nóng đều.|Nêm vừa ăn, thêm hành lá và dùng ngay.'),
('Bánh mì trứng ốp la','Món bánh','Toàn quốc','all','normal','easy',12,32000,
 'Bánh mì:120|Trứng gà:110|Dưa leo:90|Cà chua:90|Dầu ăn:12|Tiêu:2',
 'Rửa dưa leo và cà chua, thái lát mỏng.|Làm nóng chảo và chiên trứng đến độ chín an toàn.|Rạch bánh mì, làm nóng bánh nhẹ.|Kẹp trứng và rau vào bánh, thêm chút tiêu, dùng ngay.'),
('Canh bí đỏ nấu thịt bằm','Món canh','Toàn quốc','autumn','high_protein','easy',30,63000,
 'Bí đỏ:380|Thịt heo xay:210|Hành tím:20|Hành lá:20|Nước mắm:12',
 'Gọt bí đỏ, bỏ hạt, cắt khối nhỏ; thịt bằm ướp nhẹ.|Phi hành tím rồi xào thịt đến khi săn.|Thêm nước và bí đỏ, nấu tới khi thịt chín kỹ, bí mềm.|Nêm nhẹ và rắc hành lá.'),
('Bánh cuốn nhân thịt','Món bánh','Miền Bắc','all','normal','hard',85,95000,
 'Bột gạo:250|Bột năng:55|Thịt heo xay:220|Mộc nhĩ:60|Hành tím:55|Dưa leo:90',
 'Ngâm mộc nhĩ, rửa kỹ rồi băm nhỏ; xào thịt với mộc nhĩ đến khi chín.|Pha bột gạo và bột năng với nước thành hỗn hợp lỏng.|Tráng từng lớp bột mỏng trên mặt hấp, hấp đến khi bánh chín.|Cho nhân vào cuốn lại, rắc hành phi, ăn với nước chấm.'),
('Gỏi ngó sen tôm thịt','Món gỏi','Miền Nam','summer','high_protein','medium',45,110000,
 'Ngó sen:250|Tôm tươi:210|Thịt heo:170|Cà rốt:100|Rau răm:30|Chanh:35|Đường:18',
 'Rửa ngó sen, thái đoạn và ngâm nước chanh loãng, để ráo.|Luộc tôm và thịt đến chín kỹ, tôm bóc vỏ, thịt thái miếng.|Pha nước trộn chua ngọt, trộn ngó sen, cà rốt và rau răm.|Cho tôm thịt vào trộn nhẹ, thưởng thức ngay.'),
('Bún riêu cua','Món nước','Miền Bắc','all','high_protein','hard',85,130000,
 'Cua đồng xay:380|Bún tươi:450|Cà chua:280|Đậu hũ:180|Trứng gà:100|Hành tím:35|Hành lá:25',
 'Lọc cua xay với nước sạch, loại bỏ toàn bộ xác vỏ cứng.|Đun nước cua lửa nhỏ để riêu nổi, vớt riêu để riêng.|Phi hành tím, xào cà chua, thêm vào nồi nước cua; nấu chín kỹ và nêm vừa ăn.|Chần bún, thêm đậu hũ đã làm chín, riêu cua, chan nước dùng nóng.'),
]

class Command(BaseCommand):
    help = 'Thêm 20 món Việt biên soạn riêng (không sửa món cũ) để dùng thay cho biến thể DEMO.'
    def handle(self,*args,**options):
        created = 0
        for title, group, region, season, diet, level, minutes, budget, raw_ingredients, raw_steps in DISHES:
            slug='hk-curated-'+slugify(title)
            with transaction.atomic():
                category,_=Category.objects.get_or_create(name=group,defaults={'slug':'hk-'+slugify(group)})
                if Recipe.objects.filter(slug=slug).exists():
                    continue
                recipe=Recipe.objects.create(title=title,slug=slug,summary='Công thức tham khảo: '+title+'. Hãy điều chỉnh gia vị và khẩu phần theo nhu cầu.',category=category,region=region,season=season,diet=diet,difficulty=level,minutes=minutes,budget=budget,servings=2,published=True)
                for entry in raw_ingredients.split('|'):
                    name, grams = entry.rsplit(':',1)
                    ingredient=Ingredient.objects.filter(name__iexact=name).first()
                    if ingredient is None:
                        ingredient=Ingredient.objects.create(name=name)
                    RecipeIngredient.objects.create(recipe=recipe,ingredient=ingredient,amount=int(grams),unit='g')
                for index, text in enumerate(raw_steps.split('|'),1):
                    Step.objects.create(recipe=recipe,number=index,instruction=text)
                created+=1
        self.stdout.write(self.style.SUCCESS(f'Đã thêm {created} món biên soạn riêng; các công thức cũ không đổi.'))
